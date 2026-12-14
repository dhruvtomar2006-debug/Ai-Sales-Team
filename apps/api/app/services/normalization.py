"""Canonical normalization, validation, and content hashing helpers."""

import hashlib
import re
from typing import Optional
from urllib.parse import urlparse

_EMAIL_RE = re.compile(r"^[a-z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-z0-9-]+(?:\.[a-z0-9-]+)+$")
_DOMAIN_RE = re.compile(r"^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")
_FREE_OR_ROLE_PREFIXES = ("info@", "sales@", "contact@", "hello@", "support@", "admin@", "office@")


def normalize_email(raw: Optional[str]) -> Optional[str]:
    """Trim and lowercase email; return None for blank/empty inputs."""
    if raw is None:
        return None
    cleaned = raw.strip().lower()
    if not cleaned:
        return None
    return cleaned


def validate_email_syntax(email: str) -> bool:
    """Reject malformed emails, header injection characters, and double dots."""
    if not email or len(email) > 320:
        return False
    if any(ch in email for ch in ("\r", "\n", " ", "\t")):
        return False
    if ".." in email:
        return False
    return bool(_EMAIL_RE.match(email.lower()))


def classify_email_type(email: Optional[str]) -> str:
    """Distinguish general role inboxes from individual business addresses."""
    if not email:
        return "unknown"
    norm = email.strip().lower()
    if norm.startswith(_FREE_OR_ROLE_PREFIXES):
        return "general"
    return "individual"


def normalize_domain(raw_domain: Optional[str] = None, website: Optional[str] = None) -> Optional[str]:
    """Normalize a company domain or extract canonical lowercase host from a website URL."""
    candidate = (raw_domain or "").strip()
    if not candidate and website:
        candidate = website.strip()
    if not candidate:
        return None

    if "://" in candidate:
        parsed = urlparse(candidate)
        host = parsed.netloc or parsed.path
    else:
        host = candidate.split("/", 1)[0].split("?", 1)[0]

    host = host.strip().lower()
    if "@" in host:
        host = host.split("@", 1)[-1]
    if ":" in host:
        host = host.split(":", 1)[0]
    if host.startswith("www."):
        host = host[4:]
    host = host.rstrip(".")
    if not host or not _DOMAIN_RE.match(host):
        return None
    return host


def normalize_phone(raw: Optional[str]) -> Optional[str]:
    """Normalize phone keeping optional leading '+' and digits only."""
    if raw is None:
        return None
    cleaned = raw.strip()
    if not cleaned:
        return None
    has_plus = cleaned.startswith("+")
    digits = re.sub(r"[^0-9]", "", cleaned)
    if not digits:
        return None
    return f"+{digits}" if has_plus else digits


def compute_email_content_sha256(subject: str, body_text: str) -> str:
    """Compute canonical SHA-256 checksum over draft subject and body."""
    canonical = f"{subject.strip()}\n---\n{body_text.strip()}".encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()
