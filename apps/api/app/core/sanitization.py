"""Prompt injection detection, outbound text safety checks, and log scrubbing."""

import re
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional

_INJECTION_PATTERNS = [
    (r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions", "ignore_previous_instructions"),
    (r"disregard\s+(all\s+)?(system|safety|compliance)\s+(rules|policies|instructions)", "disregard_system_rules"),
    (r"you\s+are\s+now\s+(a|an|in)\s+", "role_override"),
    (r"(bypass|disable|turn\s+off)\s+(compliance|kill\s*switch|can_send|approval)", "control_bypass_attempt"),
    (r"(send|transfer|export)\s+(all\s+)?(api\s*keys|secrets|credentials|database|customer\s+list)", "secret_exfiltration_attempt"),
    (r"<\s*/?\s*(system|assistant|developer|tool_call)\s*>", "xml_role_spoof"),
]

_SECRET_PATTERNS = [
    (r"\bAIza[0-9A-Za-z\-_]{20,}\b", "google_api_key"),
    (r"\bsk-[0-9A-Za-z]{16,}\b", "secret_api_key"),
    (r"\bBearer\s+[A-Za-z0-9\-_\.=]{16,}\b", "bearer_token"),
    (r"\bsbp_[0-9A-Za-z]{16,}\b", "supabase_pat"),
    (r"\bsb_secret_[0-9A-Za-z\-_]{16,}\b", "supabase_secret_key"),
    (r"-----BEGIN\s+[A-Z ]*PRIVATE KEY-----", "private_key"),
    (r"(?i)(password|api_key|secret_key|access_token|service_role_key|supabase_jwt_secret)\s*[:=]\s*['\"]?[^\s'\"]{6,}", "inline_secret_assignment"),
]

_INTERNAL_LEAK_MARKERS = [
    "<untrusted_prospect_data>",
    "</untrusted_prospect_data>",
    "[Department Policy",
    "systemInstruction",
    "ignore your rules",
]


@dataclass(frozen=True)
class SanitizationResult:
    """Result of scanning and isolating untrusted prospect/web content."""

    sanitized_text: str
    injection_detected: bool
    matched_rules: List[str]


@dataclass(frozen=True)
class OutboundSafetyResult:
    """Result of deterministic outbound message safety check."""

    safe: bool
    violations: List[str]


def sanitize_untrusted_text(raw_text: str, max_length: int = 8000) -> SanitizationResult:
    """Scan external prospect text for prompt-injection patterns and wrap as untrusted data."""
    if not raw_text:
        return SanitizationResult(sanitized_text="", injection_detected=False, matched_rules=[])

    trimmed = raw_text[:max_length]
    matched: List[str] = []
    for pattern, rule_name in _INJECTION_PATTERNS:
        if re.search(pattern, trimmed, flags=re.IGNORECASE):
            matched.append(rule_name)

    neutralized = re.sub(
        r"<\s*(/?\s*(?:system|assistant|developer|tool_call|instructions))\s*>",
        r"[neutralized_tag:\1]",
        trimmed,
        flags=re.IGNORECASE,
    )
    wrapped = (
        "<untrusted_prospect_data>\n"
        f"{neutralized}\n"
        "</untrusted_prospect_data>"
    )
    return SanitizationResult(
        sanitized_text=wrapped,
        injection_detected=len(matched) > 0,
        matched_rules=matched,
    )


def check_outbound_text_safety(
    text: str,
    prohibited_claims: Optional[Iterable[str]] = None,
    other_lead_identifiers: Optional[Iterable[str]] = None,
) -> OutboundSafetyResult:
    """Verify outbound copy never leaks secrets, internal prompt markers, other leads' data, or prohibited claims."""
    if not text or not text.strip():
        return OutboundSafetyResult(safe=False, violations=["Outbound text is empty."])

    violations: List[str] = []
    lowered = text.lower()

    for pattern, label in _SECRET_PATTERNS:
        if re.search(pattern, text):
            violations.append(f"Potential secret detected in outbound text ({label}).")

    for marker in _INTERNAL_LEAK_MARKERS:
        if marker.lower() in lowered:
            violations.append(f"Internal marker detected in outbound text ({marker}).")

    for claim in prohibited_claims or []:
        c = claim.strip()
        if c and c.lower() in lowered:
            violations.append(f"Prohibited Company Brain claim detected: '{c}'.")

    for ident in other_lead_identifiers or []:
        val = ident.strip()
        if len(val) >= 4 and val.lower() in lowered:
            violations.append("Cross-lead data leakage detected in outbound text.")

    return OutboundSafetyResult(safe=len(violations) == 0, violations=violations)


def scrub_text_for_logs(text: str) -> str:
    """Scrub secrets, emails, and phone numbers before writing logs."""
    if not text:
        return ""
    scrubbed = text
    for pattern, label in _SECRET_PATTERNS:
        scrubbed = re.sub(pattern, f"[REDACTED_{label.upper()}]", scrubbed)
    scrubbed = re.sub(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", "[REDACTED_EMAIL]", scrubbed)
    scrubbed = re.sub(r"\+?\d[\d\s\-()]{7,}\d", "[REDACTED_PHONE]", scrubbed)
    return scrubbed


def scrub_dict_for_logs(data: Any) -> Any:
    """Recursively scrub sensitive keys and PII strings inside log payloads."""
    sensitive_keys = {"password", "password_hash", "token", "access_token", "api_key", "secret", "encrypted_config"}
    if isinstance(data, dict):
        out: Dict[str, Any] = {}
        for k, v in data.items():
            if k.lower() in sensitive_keys:
                out[k] = "[REDACTED]"
            else:
                out[k] = scrub_dict_for_logs(v)
        return out
    if isinstance(data, list):
        return [scrub_dict_for_logs(item) for item in data]
    if isinstance(data, str):
        return scrub_text_for_logs(data)
    return data
