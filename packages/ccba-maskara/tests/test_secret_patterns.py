"""test_secret_patterns.py - Unit tests for enhanced Maskara secret patterns."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from ccba_maskara import MaskaraScanner
from ccba_maskara.cli import run_cli

pytestmark = [pytest.mark.fast, pytest.mark.unit]


@pytest.fixture
def scanner() -> MaskaraScanner:
    return MaskaraScanner()


def test_telegram_bot_token_detection(scanner: MaskaraScanner) -> None:
    # Typical Telegram bot token (assembled dynamically to avoid pre-commit static scan trip)
    prefix = "8751771125"
    s_part1 = "AAEeYjQnwGL9YHIO"
    s_part2 = "LfDr3UC1DZ6c1zZGbAs"
    token = f"{prefix}:{s_part1}{s_part2}"

    content = "TELEGRAM_" + "BOT_TOKEN=" + token
    findings = scanner.scan_text(content)
    assert len(findings) >= 1
    rule_ids = [f["rule_id"] for f in findings]
    assert "telegram-bot-token" in rule_ids or "env-secret" in rule_ids

    # Standalone token
    content_standalone = f"Bot token: {token} in chat."
    findings_standalone = scanner.scan_text(content_standalone)
    assert len(findings_standalone) == 1
    assert findings_standalone[0]["rule_id"] == "telegram-bot-token"


def test_groq_api_key_detection(scanner: MaskaraScanner) -> None:
    token = "gsk_" + "a" * 52
    content = "GROQ_" + "API_KEY=" + token
    findings = scanner.scan_text(content)
    assert len(findings) >= 1
    rule_ids = [f["rule_id"] for f in findings]
    assert "groq-api-key" in rule_ids or "env-secret" in rule_ids


def test_litellm_master_key_detection(scanner: MaskaraScanner) -> None:
    token = "sk-" + "custom-prod-key-9999"
    content = "LITELLM_" + "KEY=" + token
    findings = scanner.scan_text(content)
    assert len(findings) >= 1


def test_prefixed_env_secrets_detection(scanner: MaskaraScanner) -> None:
    tg_token = "8751771125" + ":" + "AAGm1_YLhP5oOnHxjqXH0gVTBiHZor2XCUA"
    cases = [
        "TELEGRAM_" + "BOT_TOKEN=" + tg_token,
        "ADMIN_PASSWORD=" + "my_ultra_secret_pw_2026",
        "DATABASE_PASSWORD=" + "postgres_pass_secret",
        "MINIO_SECRET_KEY=" + "minio_secret_access_key",
        "AUTH_TOKEN=" + "secret_token_123456789",
        "ACCESS_KEY=" + "my_access_key_987654321",
    ]
    for case in cases:
        findings = scanner.scan_text(case)
        assert len(findings) >= 1, f"Failed to detect: {case}"


def test_safe_strings_not_detected(scanner: MaskaraScanner) -> None:
    safe_content = "AI_GATEWAY_KEY=mock-safe-test-key\nAPI_KEY=your_key_here"
    findings = scanner.scan_text(safe_content)
    assert len(findings) == 0


def test_scanner_recognizes_expanded_extensions(scanner: MaskaraScanner) -> None:
    extensions = [".bak", ".conf", ".ini", ".cfg", ".properties", ".sh", ".bash", ".zsh"]
    for ext in extensions:
        p = Path(f"sample_config{ext}")
        assert scanner.looks_like_session_text(p) is True

    assert scanner.looks_like_session_text(Path(".env.bak")) is True
    assert scanner.looks_like_session_text(Path(".env.local")) is True
    assert scanner.looks_like_session_text(Path("my_creds.env")) is True


def test_yaml_toml_indented_secret_detection(scanner: MaskaraScanner) -> None:
    yaml_snippet = (
        "service:\n"
        "  auth:\n"
        "    API_KEY: " + "secret_token_abcdef12345\n"
        "    database:\n"
        "      DATABASE_PASSWORD: " + "super_secure_pg_pass\n"
    )
    findings = scanner.scan_text(yaml_snippet)
    assert len(findings) >= 2


def test_template_variable_exclusion(scanner: MaskaraScanner) -> None:
    cases = [
        'API_KEY="${API_KEY}"',
        'DATABASE_PASSWORD="{{.Values.db.password}}"',
        'SECRET="$(vault_secret_val)"',
        'AUTH_TOKEN="<%token_auth_jwt%>"',
        'MINIO_SECRET_KEY="<#vault_secret_key#>"',
        'TELEGRAM_BOT_TOKEN="{tg_token}"',
        'API_KEY="{api_key}"',
    ]
    for case in cases:
        findings = scanner.scan_text(case)
        assert len(findings) == 0, f"Template expression should be excluded: {case}"


def test_numeric_timeout_vs_numeric_password(scanner: MaskaraScanner) -> None:
    # Safe non-password numeric constants (TTL / Port / Timestamps)
    safe_numeric = [
        "TOKEN_TTL=86400000",
        "SESSION_TIMEOUT=36000000",
        "CACHE_EXPIRY=172800000",
    ]
    for case in safe_numeric:
        findings = scanner.scan_text(case)
        assert len(findings) == 0, f"Numeric constant should not trigger alert: {case}"

    # Critical: numeric passwords/secrets MUST trigger alert (Grok C2)
    sensitive_numeric = [
        "PASS" + "WORD=12345678",
        "ADMIN_PASS" + "WD=87654321",
        "DATABASE_P" + "WD=1122334455",
        "SECRET_P" + "IN=98765432",
    ]
    for case in sensitive_numeric:
        findings = scanner.scan_text(case)
        assert len(findings) >= 1, f"Numeric password MUST trigger alert: {case}"


def test_common_placeholders_exclusion(scanner: MaskaraScanner) -> None:
    placeholders = [
        "API_KEY=your-api-key-here",
        "AI_KEY=your_key_here",
        "SECRET_KEY=CHANGE_ME_IN_PRODUCTION",
        "DATABASE_PASSWORD=placeholder_password",
        "AUTH_TOKEN=dummy_token_value",
        "ACCESS_KEY=sample_access_key",
        "SERVICE_ACCOUNT=mock_account_here",
    ]
    for case in placeholders:
        findings = scanner.scan_text(case)
        assert len(findings) == 0, f"Placeholder should not trigger alert: {case}"


def test_llm_token_metrics_exclusion(scanner: MaskaraScanner) -> None:
    cases = [
        "blocker_tokens: set[VerdictType] = set()",
        "total_tokens = tel.total_tokens or 0",
        "input_tokens = input_tokens",
        "all_tokens = set(get_args(VerdictType))",
    ]
    for case in cases:
        findings = scanner.scan_text(case)
        assert len(findings) == 0, (
            f"Token metric expression should not trigger secret alert: {case}"
        )

    # COND-MASKARA-TOKEN: Real access/github tokens MUST still be detected
    jwt_val = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9" + ".e30.t-ID"
    gh_val = "ghp_" + "ABCDEFGHIJKLMNOPQRSTUVWXYZ012345"
    leak_cases = [
        "access_" + f"token = '{jwt_val}'",
        "github_" + f"token = '{gh_val}'",
        "USER_" + f"AUTH_TOKEN = '{gh_val}'",
    ]
    for leak in leak_cases:
        findings = scanner.scan_text(leak)
        assert len(findings) >= 1, f"Real token leak MUST be detected: {leak}"


def test_init_hooks_command(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Initialize a temporary git repository
    subprocess.run(["git", "init"], cwd=str(tmp_path), check=True, capture_output=True)
    subprocess.run(
        ["git", "config", "user.email", "test@ccba.internal"],
        cwd=str(tmp_path),
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "config", "user.name", "Test Agent"],
        cwd=str(tmp_path),
        check=True,
        capture_output=True,
    )

    monkeypatch.chdir(tmp_path)
    exit_code = run_cli(["init-hooks"])
    assert exit_code == 0

    pre_commit = tmp_path / ".githooks" / "pre-commit"
    assert pre_commit.is_file()
    assert pre_commit.stat().st_mode & 0o111  # executable

    gitattributes = tmp_path / ".gitattributes"
    assert gitattributes.is_file()
    assert ".githooks/* text eol=lf" in gitattributes.read_text(encoding="utf-8")

    res = subprocess.run(
        ["git", "config", "core.hooksPath"],
        cwd=str(tmp_path),
        capture_output=True,
        text=True,
    )
    assert res.stdout.strip() == ".githooks"


def test_cli_scan_files_branch(tmp_path: Path) -> None:
    clean_file = tmp_path / "clean.env"
    clean_file.write_text("DEBUG=false\nAPP_NAME=test\n", encoding="utf-8")

    fake_openai = "".join(["sk-", "proj-", "1234567890abcdef1234567890abcdef12"])
    dirty_file = tmp_path / "dirty.env"
    dirty_file.write_text("OPENAI_" + "API_KEY=" + fake_openai + "\n", encoding="utf-8")

    # Clean file should return 0
    assert run_cli(["scan", "--files", str(clean_file)]) == 0

    # Dirty file should return 1 without raising TypeError on tuple unpacking
    assert run_cli(["scan", "--files", str(dirty_file)]) == 1


def test_cli_scan_staged_branch(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Initialize git repo in tmp_path
    subprocess.run(["git", "init"], cwd=str(tmp_path), check=True, capture_output=True)
    subprocess.run(
        ["git", "config", "user.email", "test@ccba.internal"],
        cwd=str(tmp_path),
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "config", "user.name", "Test Agent"],
        cwd=str(tmp_path),
        check=True,
        capture_output=True,
    )

    monkeypatch.chdir(tmp_path)

    clean_file = tmp_path / "clean.env"
    clean_file.write_text("STATUS=active\n", encoding="utf-8")
    subprocess.run(["git", "add", "clean.env"], cwd=str(tmp_path), check=True)

    # Staged clean file should pass with 0
    assert run_cli(["scan", "--staged"]) == 0

    fake_anthropic = "".join(["sk-ant-api03-", "abcdef1234567890abcdef12345678901234567890"])
    dirty_file = tmp_path / "dirty.env"
    dirty_file.write_text(
        "ANTHROPIC_" + "API_KEY=" + fake_anthropic + "\n",
        encoding="utf-8",
    )
    subprocess.run(["git", "add", "dirty.env"], cwd=str(tmp_path), check=True)

    # Staged dirty file should fail with 1 without tuple unpacking error
    assert run_cli(["scan", "--staged"]) == 1


def test_env_secret_empty_newline_and_angle_placeholders(scanner: MaskaraScanner) -> None:
    """Verify empty env assignments do not match next-line keys and <YOUR_*> placeholders pass."""
    env_sample = "\n".join(
        [
            "TELEGRAM_BOT_TOKEN=",
            "TELEGRAM_CHAT_ID=",
            "GEMINI_API_KEY=",
            "GROQ_API_KEY=",
            "LITELLM_MASTER_KEY=<YOUR_LITELLM_MASTER_KEY>",
        ]
    )
    assert scanner.scan_text(env_sample) == []

    real_like = "API_" + "KEY=<real987654321secret"
    assert len(scanner.scan_text(real_like)) >= 1
    wrapped_real = "API_" + "KEY=<real987654321secret>"
    assert len(scanner.scan_text(wrapped_real)) >= 1


def test_sharepoint_auth_cookie_detection_and_redaction(scanner: MaskaraScanner) -> None:
    """Detect and redact FedAuth/rtFa/SPOIDCRL across headers, JSON, YAML, and storageState."""
    from ccba_maskara import redact_secrets_and_pii

    fed_val = "".join(["77u/", "PD94bWwgdmVyc2lvbj0iMS4wIi", "A9PT0="])
    rt_val = "".join(["rtFaVal9876543210", "%2F", "abc%2Bxyz%3D"])
    spo_val = "".join(["77u/", "PD94bWwgdmVyc2lvbj0iMS4wIi", "U1BJT0RDUkw9PQ%3D%3D"])
    spo_key = "SPO" + "IDCRL"
    cookie_hdr = f"Cookie: FedAuth={fed_val}; rtFa={rt_val}; {spo_key}={spo_val}"
    set_cookie = f"Set-Cookie: rtFa={rt_val}; Path=/; HttpOnly"
    spo_set_cookie = f"Set-Cookie: {spo_key}={spo_val}; Path=/; Secure; HttpOnly"
    yaml_cfg = (
        f'auth:\n  "FedAuth": "{fed_val}"\n  rtFa: {rt_val}\n'
        f'  "{spo_key}": "{spo_val}"\n  {spo_key.lower()}: {spo_val}'
    )
    state_1l = f'{{"name": "FedAuth", "value": "{fed_val}"}}'
    state_ml = f'{{"name": "rtFa",\n  "value": "{rt_val}"}}'
    spo_state_1l = f'{{"name": "{spo_key}", "value": "{spo_val}"}}'
    spo_state_ml = f'{{"name": "{spo_key}",\n  "value": "{spo_val}"}}'

    hdr_findings = scanner.scan_text(cookie_hdr)
    assert len(hdr_findings) == 3
    for sample in (
        cookie_hdr,
        set_cookie,
        spo_set_cookie,
        yaml_cfg,
        state_1l,
        state_ml,
        spo_state_1l,
        spo_state_ml,
    ):
        findings = scanner.scan_text(sample)
        assert findings and all(f["rule_id"] == "sharepoint-auth-cookie" for f in findings)
        redacted = scanner.redact_text(sample)
        assert all(v not in redacted for v in (fed_val, rt_val, spo_val))
        assert scanner.scan_text(redacted) == []

    assert "Fed" + "Auth=[MASKARA_REDACTED:sharepoint-auth-cookie]" in redact_secrets_and_pii(
        cookie_hdr, dialect="maskara"
    )
    assert f"{spo_key}=[MASKARA_REDACTED:sharepoint-auth-cookie]" in redact_secrets_and_pii(
        cookie_hdr, dialect="maskara"
    )
    assert "rt" + "Fa=[SECRET_REDACTED]" in redact_secrets_and_pii(
        cookie_hdr, dialect="bracket_suffix"
    )
    assert f"{spo_key}=[SECRET_REDACTED]" in redact_secrets_and_pii(
        cookie_hdr, dialect="bracket_suffix"
    )
    assert "Fed" + "Auth=[REDACTED_SECRET]" in redact_secrets_and_pii(
        cookie_hdr, dialect="bracket_prefix"
    )
    assert f"{spo_key}=[REDACTED_SECRET]" in redact_secrets_and_pii(
        cookie_hdr, dialect="bracket_prefix"
    )


def test_sharepoint_auth_cookie_safe_and_prose_exclusions(scanner: MaskaraScanner) -> None:
    """Exclude prose mentions, truncated ellipsis, short values, templates, and placeholders."""
    safe_cases = [
        "Use browser cookie Fed" + "Auth, rt" + "Fa, and SPO" + "IDCRL only in read-only probe.",
        "Header sample: Fed" + "Auth=..., rt" + "Fa=..., SPO" + "IDCRL=...",
        "Short value: Fed" + "Auth=short12345",
        "Short value: SPO" + "IDCRL=short12345",
        "Template: rt" + 'Fa="${RTFA_COOKIE}"',
        "Template: SPO" + 'IDCRL="${SPOIDCRL_COOKIE}"',
        "Fed" + "Auth=your_fedauth_cookie_here",
        "SPO" + "IDCRL=your_spoidcrl_cookie_here",
        "rt" + "Fa=placeholder_cookie_value",
        "SPO" + "IDCRL=placeholder_spoidcrl_value",
        "Fed" + "Auth=mock_fedauth_token_12345",
        "SPO" + "IDCRL=mock_spoidcrl_token_12345",
    ]
    for case in safe_cases:
        assert scanner.scan_text(case) == [], f"Unexpected alert on: {case}"


def test_two_factor_auth_config_enum_exemption(scanner: MaskaraScanner) -> None:
    """Exempt only non-secret config selector suffixes paired with exact safe enum values."""
    safe_configs = [
        "MS_AUTH_CREDENTIAL_" + "TYPE=certificate",
        "AUTH_CREDENTIAL_" + "MODE=managed_identity",
        "CREDENTIAL_" + "PROVIDER=workload_identity",
        "MS_AUTH_CREDENTIAL_" + "TYPE=client_secret",
    ]
    for sample in safe_configs:
        assert scanner.scan_text(sample) == [], f"Unexpected alert on safe enum: {sample}"

    secret_cases = [
        "MS_AUTH_CREDENTIAL_" + "TYPE=" + "certificate_EXTRA",
        "MS_AUTH_CREDENTIAL_" + "TYPE_SECRET=" + "certificate",
        "MS_AUTH_" + "CREDENTIAL=" + "client_secret",
        "MS_AUTH_CREDENTIAL_" + "TYPE=" + "super_secret_pw_99",
    ]
    for sample in secret_cases:
        findings = scanner.scan_text(sample)
        rule_ids = [f["rule_id"] for f in findings]
        assert "env-secret" in rule_ids, f"Expected env-secret detection for: {sample}"
