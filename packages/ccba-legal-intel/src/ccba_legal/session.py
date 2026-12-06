"""session.py - Authentication, persistent profile, session mutex, rate limiting, and audit logging."""

from __future__ import annotations

import base64
import json
import math
import os
import random
import time
from pathlib import Path
from typing import Any

import requests
from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

from ccba_harness import FileMutexLock
from ccba_legal.registry import resolve_project_root

_VAULT_MAGIC_ENV = b"CCBA_CV1:"
_VAULT_MAGIC_LOCAL = b"CCBA_CVL:"
_VAULT_SALT_BYTES = 16
_VAULT_KDF_ITERATIONS = 600_000
_CDP_COOKIE_FIELDS = (
    "name",
    "value",
    "domain",
    "path",
    "secure",
    "httpOnly",
    "sameSite",
    "expires",
    "url",
)


def _default_cookie_vault_path() -> Path:
    """Return out-of-repo XDG state path for encrypted TVPL cookies."""
    state_home = os.environ.get("XDG_STATE_HOME")
    base = Path(state_home) if state_home else (Path.home() / ".local" / "state")
    return base / "ccba-legal" / "cookies.enc"


def _default_vault_key_path() -> Path:
    """Return out-of-repo XDG config path for local Fernet fallback key."""
    config_home = os.environ.get("XDG_CONFIG_HOME")
    base = Path(config_home) if config_home else (Path.home() / ".config")
    return base / "ccba-legal" / "vault.key"


def _write_private_bytes(path: Path, data: bytes) -> None:
    """Atomically write sensitive bytes with 0700 parent dir and 0600 file permissions."""
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(path.parent, 0o700)
    except OSError:
        pass
    tmp_path = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    fd = os.open(tmp_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
    except BaseException:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise
    try:
        os.chmod(tmp_path, 0o600)
    except OSError:
        pass
    try:
        os.replace(tmp_path, path)
    except OSError:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def _sanitize_cdp_cookie(item: dict[str, Any]) -> dict[str, Any] | None:
    """Normalize a stored cookie dict for CDP Network.setCookies."""
    if "name" not in item or "value" not in item:
        return None
    has_domain = isinstance(item.get("domain"), str) and bool(item["domain"].strip())
    has_url = isinstance(item.get("url"), str) and bool(item["url"].strip())
    if not (has_domain or has_url):
        return None
    entry: dict[str, Any] = {}
    for key in _CDP_COOKIE_FIELDS:
        val = item.get(key)
        if val is None:
            continue
        if key == "expires":
            if isinstance(val, bool) or not isinstance(val, (int, float)):
                continue
            if not (math.isfinite(val) and val > 0):
                continue
        entry[key] = val
    return entry


def _derive_fernet_from_passphrase(passphrase: str, salt: bytes) -> Fernet:
    """Derive a Fernet cipher from passphrase and random salt via PBKDF2-SHA256."""
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        iterations=_VAULT_KDF_ITERATIONS,
    )
    key = base64.urlsafe_b64encode(kdf.derive(passphrase.encode("utf-8")))
    return Fernet(key)


def _load_or_create_local_key(key_path: Path) -> bytes:
    """Load existing local Fernet key or generate and persist a new 0600 key."""
    if key_path.exists():
        return key_path.read_bytes().strip()
    key = Fernet.generate_key()
    _write_private_bytes(key_path, key)
    return key


def _decrypt_vault_blob(blob: bytes, key_path: Path) -> bytes:
    """Decrypt a CookieVault blob using env passphrase or local key file."""
    if blob.startswith(_VAULT_MAGIC_ENV):
        passphrase = os.environ.get("CCBA_COOKIE_VAULT_KEY", "")
        if not passphrase:
            raise ValueError("CCBA_COOKIE_VAULT_KEY is required to decrypt env-protected vault.")
        payload = blob[len(_VAULT_MAGIC_ENV) :]
        if len(payload) <= _VAULT_SALT_BYTES:
            raise ValueError("Corrupted env-protected cookie vault payload.")
        salt = payload[:_VAULT_SALT_BYTES]
        ciphertext = payload[_VAULT_SALT_BYTES:]
        return _derive_fernet_from_passphrase(passphrase, salt).decrypt(ciphertext)
    if blob.startswith(_VAULT_MAGIC_LOCAL):
        if not key_path.exists():
            raise FileNotFoundError(f"Missing local vault key: {key_path}")
        ciphertext = blob[len(_VAULT_MAGIC_LOCAL) :]
        return Fernet(key_path.read_bytes().strip()).decrypt(ciphertext)
    raise ValueError("Unsupported or plaintext cookie vault format.")


class TVPLCrawlFailedException(Exception):
    """Raised when TVPLCrawlerEngine fails to fetch or parse a legal document."""

    pass


class TVPLSessionMutex(FileMutexLock):
    """Context manager for TVPL VIP session mutex lock to prevent concurrent sessions."""

    def __init__(
        self, lock_path: Path | None = None, timeout: int = 180, retry_interval: float = 5.0
    ) -> None:
        lock_path_resolved = lock_path or (
            resolve_project_root() / ".md" / "data" / "tvpl_vip_session.lock"
        )
        super().__init__(
            lock_path=lock_path_resolved,
            timeout=timeout,
            retry_interval=retry_interval,
            expire_seconds=300.0,
        )


def sleep_with_jitter(base_sec: float, jitter_min: float = 0.5, jitter_max: float = 2.0) -> float:
    """Sleep for base_sec + uniform random jitter to prevent static bot timing fingerprint."""
    jitter = random.uniform(jitter_min, jitter_max)
    total = max(0.1, base_sec + jitter)
    time.sleep(total)
    return total


class TVPLRateLimiter:
    """Rate limiter with request cap, randomized delays, and session quotas to protect TVPL VIP access."""

    def __init__(
        self,
        max_requests_per_session: int = 10,
        min_request_interval_sec: float = 3.0,
    ) -> None:
        self.max_requests_per_session = max_requests_per_session
        self.min_request_interval_sec = min_request_interval_sec
        self.session_request_count = 0
        self.last_request_time = 0.0

    def check_and_throttle(self) -> None:
        """Enforce rate limits, interval spacing, and session caps before each request."""
        if self.session_request_count >= self.max_requests_per_session:
            raise TVPLCrawlFailedException(
                f"Rate limit exceeded: Session request cap ({self.max_requests_per_session}) reached. "
                "Please wait or restart session to prevent TVPL VIP account throttling."
            )

        elapsed = time.time() - self.last_request_time
        if self.last_request_time > 0 and elapsed < self.min_request_interval_sec:
            wait_time = self.min_request_interval_sec - elapsed + random.uniform(0.5, 2.0)
            time.sleep(wait_time)

        self.session_request_count += 1
        self.last_request_time = time.time()
        log_session_audit(
            "RateLimiter",
            f"Request #{self.session_request_count}/{self.max_requests_per_session} dispatched.",
        )

    def reset_session(self) -> None:
        """Reset session request counter."""
        self.session_request_count = 0
        self.last_request_time = 0.0


class CookieVault:
    """Manages persistent VIP session cookies with encrypted storage and CDP integration."""

    def __init__(self, vault_path: Path | None = None, key_path: Path | None = None) -> None:
        self.vault_path = vault_path or _default_cookie_vault_path()
        self.key_path = key_path or _default_vault_key_path()
        self.vault_dir = self.vault_path.parent
        self.cookie_file = self.vault_path

    def save_cookies(self, cookies: list[dict[str, Any]]) -> None:
        """Encrypt and save cookies atomically with 0600 permissions."""
        raw = json.dumps(cookies, ensure_ascii=False).encode("utf-8")
        passphrase = os.environ.get("CCBA_COOKIE_VAULT_KEY", "")
        if passphrase:
            salt = os.urandom(_VAULT_SALT_BYTES)
            ciphertext = _derive_fernet_from_passphrase(passphrase, salt).encrypt(raw)
            blob = _VAULT_MAGIC_ENV + salt + ciphertext
        else:
            local_key = _load_or_create_local_key(self.key_path)
            blob = _VAULT_MAGIC_LOCAL + Fernet(local_key).encrypt(raw)
        _write_private_bytes(self.vault_path, blob)

    def load_cookies(self) -> list[dict[str, Any]]:
        """Decrypt and load cookies from vault; fail safe to [] on error."""
        if not self.vault_path.exists():
            return []
        try:
            blob = self.vault_path.read_bytes()
            raw = _decrypt_vault_blob(blob, self.key_path)
            loaded: Any = json.loads(raw.decode("utf-8"))
            if isinstance(loaded, list):
                return [c for c in loaded if isinstance(c, dict)]
        except (InvalidToken, ValueError, json.JSONDecodeError, OSError) as e:
            log_session_audit("CookieVault", f"Failed to decrypt/load cookies: {e}")
        return []

    def get_cookie_dict(self) -> dict[str, str]:
        """Return dict mapping cookie name to value for thuvienphapluat.vn."""
        cookies = self.load_cookies()
        return {
            c["name"]: c["value"] for c in cookies if "thuvienphapluat.vn" in c.get("domain", "")
        }

    def save_cookies_from_cdp(self, cdp: Any) -> bool:
        """Extract cookies from Chrome CDP and persist to vault."""
        try:
            res = cdp.send_command("Network.getAllCookies", {})
            cookies = res.get("result", {}).get("cookies", [])
            if cookies:
                self.save_cookies(cookies)
                log_session_audit("CookieVault", f"Saved {len(cookies)} cookies to vault.")
                return True
        except (OSError, RuntimeError, ValueError, KeyError, TypeError) as e:
            log_session_audit("CookieVault", f"Error saving cookies: {e}")
        return False

    def restore_cookies_to_cdp(self, cdp: Any) -> bool:
        """Restore encrypted vault cookies into Chrome CDP via Network.setCookies."""
        cookies = self.load_cookies()
        if not cookies:
            return False
        sanitized = [c for item in cookies if (c := _sanitize_cdp_cookie(item)) is not None]
        if not sanitized:
            return False
        try:
            cdp.send_command("Network.setCookies", {"cookies": sanitized})
            log_session_audit("CookieVault", f"Restored {len(sanitized)} cookies to CDP.")
            return True
        except (OSError, RuntimeError, ValueError, KeyError, TypeError) as e:
            log_session_audit("CookieVault", f"Error restoring cookies to CDP: {e}")
        return False

    def load_cookies_into_session(self, session: requests.Session) -> bool:
        """Inject vault cookies into a requests.Session object."""
        if not self.vault_path.exists():
            return False
        try:
            cookies_data = self.load_cookies()
            if not cookies_data:
                return False
            for c in cookies_data:
                session.cookies.set(
                    c["name"], c["value"], domain=c.get("domain", "thuvienphapluat.vn")
                )
            return True
        except (OSError, ValueError, KeyError, TypeError) as e:
            log_session_audit("CookieVault", f"Error loading cookies into session: {e}")
        return False


def log_session_audit(event_type: str, message: str) -> None:
    """Append-only logging for VIP session audit trail."""
    project_root = resolve_project_root()
    log_file = project_root / ".md" / "data" / "tvpl_session_audit.log"
    log_file.parent.mkdir(parents=True, exist_ok=True)

    timestamp = time.strftime("%Y-%m-%dT%H:%M:%SZ")
    entry = f"[{timestamp}] [{event_type}] {message}\n"
    try:
        with open(log_file, "a", encoding="utf-8") as f:
            f.write(entry)
    except Exception:
        pass


def check_vip_session_health(session: requests.Session) -> bool:
    """Send a micro-probe HEAD request to TVPL to verify active VIP session."""
    probe_url = "https://thuvienphapluat.vn/thong-tin-ca-nhan.aspx"
    try:
        resp = session.head(probe_url, allow_redirects=False, timeout=5)
        if resp.status_code == 200:
            log_session_audit("VIPHealthCheck", "Session status: ACTIVE (200 OK)")
            return True
        elif resp.status_code in (301, 302):
            loc = resp.headers.get("Location", "")
            if "dang-nhap" in loc:
                log_session_audit("VIPHealthCheck", "Session status: EXPIRED (Redirected to login)")
                return False
    except Exception as e:
        log_session_audit("VIPHealthCheck", f"Probe failed: {e}")
    return False


def get_tvpl_credentials() -> tuple[str, str]:
    """Retrieve TVPL credentials from environment variables, local .env, or Hub root .env."""
    tvpl_user = os.getenv("TVPL_USERNAME")
    tvpl_pass = os.getenv("TVPL_PASSWORD")

    if tvpl_user and tvpl_pass:
        return tvpl_user, tvpl_pass

    candidate_dirs = [Path.cwd(), resolve_project_root(), *resolve_project_root().parents]

    ws_ctx = Path.cwd() / ".md" / "workspace_context.yaml"
    if ws_ctx.exists():
        try:
            import yaml

            with open(ws_ctx, encoding="utf-8") as f:
                ctx_data = yaml.safe_load(f) or {}
            hub_path_str = ctx_data.get("hub_path")
            if hub_path_str:
                candidate_dirs.append(Path(hub_path_str))
        except Exception:
            pass

    for directory in candidate_dirs:
        env_file = directory / ".env"
        if env_file.exists():
            try:
                for line in env_file.read_text(encoding="utf-8").splitlines():
                    line = line.strip()
                    if line.startswith("TVPL_USERNAME=") and not tvpl_user:
                        tvpl_user = line.split("=", 1)[1].strip().strip('"').strip("'")
                    elif line.startswith("TVPL_PASSWORD=") and not tvpl_pass:
                        tvpl_pass = line.split("=", 1)[1].strip().strip('"').strip("'")
                if tvpl_user and tvpl_pass:
                    os.environ["TVPL_USERNAME"] = tvpl_user
                    os.environ["TVPL_PASSWORD"] = tvpl_pass
                    return tvpl_user, tvpl_pass
            except Exception:
                continue

    if not tvpl_user or not tvpl_pass:
        raise OSError(
            "TVPL VIP credentials not configured. Please set TVPL_USERNAME and "
            "TVPL_PASSWORD in environment variables or .env file."
        )

    return tvpl_user, tvpl_pass


def verify_tvpl_vip_status(cdp: Any) -> bool:
    """Verify if the connected Chrome CDP session has an active TVPL VIP Pro login."""
    from ccba_legal.crawler.selectors import TVPLSelectors

    labels_check = f"{TVPLSelectors.get_user_js_query()} !== null"
    js = f"""
    (() => {{
        let txt = document.body ? document.body.innerText : '';
        let has_user = txt.includes('Tài khoản :') ||
                       {labels_check};
        return has_user ? 'VIP_PRO_ACTIVE' : 'GUEST';
    }})()
    """
    try:
        status = cdp.evaluate_js(js)
        is_vip = bool(status == "VIP_PRO_ACTIVE")
        log_session_audit("VIPStatusCheck", f"Status: {status} (VIP: {is_vip})")
        return is_vip
    except Exception as e:
        log_session_audit("VIPStatusCheck", f"Error evaluating status: {e}")
        return False


def get_browser_executable_path() -> str | None:
    """Discover browser executable path across common Windows, macOS, and Linux locations."""
    import shutil

    # 1. Check environment variables
    env_browser = os.environ.get("CHROME_PATH") or os.environ.get("BROWSER_PATH")
    if env_browser and os.path.exists(env_browser):
        return env_browser

    # 2. Check PATH
    for cmd in ["google-chrome", "chrome", "chromium", "brave", "msedge"]:
        path = shutil.which(cmd)
        if path:
            return path

    # 3. Standard Windows locations
    candidates = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",  # ccba:allow-machine-path
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",  # ccba:allow-machine-path
        os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",  # ccba:allow-machine-path
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",  # ccba:allow-machine-path
        r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe",  # ccba:allow-machine-path
        os.path.expandvars(r"%LOCALAPPDATA%\BraveSoftware\Brave-Browser\Application\brave.exe"),
    ]

    for p in candidates:
        if os.path.exists(p):
            return p

    # 4. Standard macOS locations
    mac_candidates = [
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
        "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
        "/Applications/Chromium.app/Contents/MacOS/Chromium",
    ]
    for p in mac_candidates:
        if os.path.exists(p):
            return p

    return None


DEFAULT_DOWNLOAD_TIMEOUT = 60.0
DEFAULT_DOWNLOAD_MAX_TIMEOUT = 300.0
_PARTIAL_DOWNLOAD_SUFFIXES = (".crdownload", ".tmp", ".part")


def _pick_timeout(override: float | None, env_var: str, fallback: float) -> float:
    if override is not None and override > 0:
        return float(override)
    try:
        val = float(os.environ.get(env_var, ""))
        return val if val > 0 else fallback
    except (TypeError, ValueError):
        return fallback


def resolve_download_timeouts(
    timeout: float | None = None, max_timeout: float | None = None
) -> tuple[float, float]:
    """Resolve initial and hard-cap download timeouts from args or environment."""
    eff_t = _pick_timeout(timeout, "CCBA_LEGAL_DOWNLOAD_TIMEOUT", DEFAULT_DOWNLOAD_TIMEOUT)
    eff_m = _pick_timeout(
        max_timeout, "CCBA_LEGAL_DOWNLOAD_MAX_TIMEOUT", DEFAULT_DOWNLOAD_MAX_TIMEOUT
    )
    return eff_t, max(eff_t, eff_m)


def snapshot_in_progress_downloads(watch_dirs: list[Path]) -> dict[str, int]:
    """Capture current byte sizes of partial downloads (.crdownload/.tmp/.part)."""
    sizes: dict[str, int] = {}
    for d in watch_dirs:
        if not d.exists():
            continue
        for f in d.glob("*"):
            try:
                if f.is_file() and f.name.lower().endswith(_PARTIAL_DOWNLOAD_SUFFIXES):
                    sizes[str(f.resolve())] = f.stat().st_size
            except OSError:
                continue
    return sizes


def has_active_download_progress(watch_dirs: list[Path], prev_sizes: dict[str, int]) -> bool:
    """Return True if any partial download was newly created (>0B) or grew since prev_sizes."""
    current = snapshot_in_progress_downloads(watch_dirs)
    progressed = any(
        (size > 0 if key not in prev_sizes else size > prev_sizes[key])
        for key, size in current.items()
    )
    prev_sizes.clear()
    prev_sizes.update(current)
    return progressed


def find_stable_completed_file(
    watch_dirs: list[Path],
    expected_exts: list[str],
    existing_files: set[str],
    start_time: float,
) -> Path | None:
    """Return a newly stabilized completed file matching expected_exts with size > 0."""
    for d in watch_dirs:
        if not d.exists():
            continue
        try:
            for f in d.glob("*"):
                lname = f.name.lower()
                if (
                    not f.is_file()
                    or lname.endswith(_PARTIAL_DOWNLOAD_SUFFIXES)
                    or not any(lname.endswith(ext) for ext in expected_exts)
                ):
                    continue
                st = f.stat()
                if str(f.resolve()) in existing_files and st.st_mtime < (start_time - 1.0):
                    continue
                if st.st_size > 0 and st.st_mtime >= (start_time - 2.0):
                    sz1 = st.st_size
                    time.sleep(0.5)
                    if sz1 == f.stat().st_size and sz1 > 0:
                        return f
        except OSError:
            continue
    return None
