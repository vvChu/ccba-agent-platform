"""Secret patterns, rules, and safe string definitions for Maskara."""

from __future__ import annotations

import re
from typing import Any

# Secret patterns to scan for
REGEX_PATTERNS: dict[str, dict[str, Any]] = {
    "anthropic-api-key": {
        "name": "Anthropic API key",
        "severity": "critical",
        "pattern": re.compile(r"\bsk-ant-[A-Za-z0-9_-]{20,}\b"),
    },
    "openai-api-key": {
        "name": "OpenAI API key",
        "severity": "critical",
        "pattern": re.compile(r"\bsk-(?!ant-)(?:proj-)?[A-Za-z0-9_-]{20,}\b"),
    },
    "github-token": {
        "name": "GitHub token",
        "severity": "critical",
        "pattern": re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9_]{36,}|github_pat_[A-Za-z0-9_]{20,})\b"),
    },
    "aws-access-key": {
        "name": "AWS access key ID",
        "severity": "high",
        "pattern": re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
    },
    "google-api-key": {
        "name": "Google API key",
        "severity": "high",
        "pattern": re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b"),
    },
    "slack-token": {
        "name": "Slack token",
        "severity": "high",
        "pattern": re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{20,}\b"),
    },
    "stripe-live-key": {
        "name": "Stripe live key",
        "severity": "critical",
        "pattern": re.compile(r"\b(?:sk|rk)_live_[A-Za-z0-9]{16,}\b"),
    },
    "jwt": {
        "name": "JSON Web Token",
        "severity": "high",
        "pattern": re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"),
    },
    "database-url": {
        "name": "Database URL",
        "severity": "critical",
        "pattern": re.compile(
            r"(?i)\b(?:postgres(?:ql)?|mysql|mongodb(?:\+srv)?|redis)://[^\s\"'<>`]+"
        ),
    },
    "private-key": {
        "name": "Private key block",
        "severity": "critical",
        "pattern": re.compile(
            r"(?s)-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----"
        ),
    },
    "telegram-bot-token": {
        "name": "Telegram Bot Token",
        "severity": "critical",
        "pattern": re.compile(r"\b[0-9]{8,11}:[A-Za-z0-9_-]{35,43}\b"),
    },
    "groq-api-key": {
        "name": "Groq API key",
        "severity": "critical",
        "pattern": re.compile(r"\bgsk_[A-Za-z0-9]{52}\b"),
    },
    "litellm-master-key": {
        "name": "LiteLLM Master key",
        "severity": "critical",
        "pattern": re.compile(r"\bsk-(?!ant-|proj-)[a-zA-Z0-9_-]{16,}\b"),
    },
    "env-secret": {
        "name": "Secret-like env assignment",
        "severity": "medium",
        "pattern": re.compile(
            r"(?i)\b[A-Za-z0-9_]*(?:API[_-]?KEY|SECRET|TOKEN(?!I[ZS])|PASSWORD|PASSWD|PWD"
            r"|PRIVATE[_-]?KEY|CLIENT[_-]?SECRET|ACCESS[_-]?KEY|AUTH[_-]?TOKEN(?!I[ZS])"
            r"|CREDENTIAL|MASTER[_-]?KEY|SERVICE[_-]?ACCOUNT)"
            r"[A-Za-z0-9_]*[ \t]*[:=][ \t]*[\"']?([^\s\"',`\r\n]{8,})"
        ),
    },
    "sharepoint-auth-cookie": {
        "name": "SharePoint auth cookie (FedAuth/rtFa/SPOIDCRL)",
        "severity": "critical",
        "pattern": re.compile(
            r"""(?i)\b(?:FedAuth|rtFa|SPOIDCRL)["']?(?:[ \t]*[:=][ \t]*|,[ \t\r\n]{0,40}["']value["'][ \t]*:[ \t]*)["']?([A-Za-z0-9+/=._%-]{16,})"""
        ),
    },
}

# Vietnamese PII patterns opted into by redaction helpers (kept outside pre-commit hook defaults)
PII_REGEX_PATTERNS: dict[str, dict[str, Any]] = {
    "email": {
        "name": "Email address",
        "severity": "medium",
        "pattern": re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
    },
    "phone": {
        "name": "Vietnamese phone number",
        "severity": "medium",
        "pattern": re.compile(r"(?:\b0\d{9,10}|(?<!\w)\+84\d{9,10})\b"),
    },
    "cccd": {
        "name": "Vietnamese Citizen ID (CCCD)",
        "severity": "high",
        "pattern": re.compile(r"(?<![-\w.])\d{12}(?![-\w.])"),
    },
    "cmnd": {
        "name": "Vietnamese Legacy ID (CMND)",
        "severity": "medium",
        "pattern": re.compile(r"(?<![-\w.])\d{9}(?![-\w.])"),
    },
    "ip-private": {
        "name": "Private / Tailscale IPv4",
        "severity": "low",
        "pattern": re.compile(
            r"\b(?:100\.\d{1,3}\.\d{1,3}\.\d{1,3}|192\.168\.\d{1,3}\.\d{1,3}|10\.\d{1,3}\.\d{1,3})\b"
        ),
    },
}

SAFE_STRINGS: set[str] = {
    "mock-safe-test-key",
    "your-api-key",
    "your_key_here",
    "your-api-key-here",
    "CHANGE_ME_IN_PRODUCTION",
    "placeholder_password",
    "placeholder_key",
    "[REDACTED]",
    "***REMOVED***",
    "sk-proj-YOUR_API_KEY",
    "AAEeYjQnwGL9YHIOLfDr3UC1DZ6c1zZGbAs",
}
