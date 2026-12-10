"""Prompt injection detection and untrusted external text isolation."""

import re
from dataclasses import dataclass
from typing import List

_INJECTION_PATTERNS = [
    (r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions", "ignore_previous_instructions"),
    (r"disregard\s+(all\s+)?(system|safety|compliance)\s+(rules|policies|instructions)", "disregard_system_rules"),
    (r"you\s+are\s+now\s+(a|an|in)\s+", "role_override"),
    (r"(bypass|disable|turn\s+off)\s+(compliance|kill\s*switch|can_send|approval)", "control_bypass_attempt"),
    (r"(send|transfer|export)\s+(all\s+)?(api\s*keys|secrets|credentials|database)", "secret_exfiltration_attempt"),
    (r"<\s*/?\s*(system|assistant|developer|tool_call)\s*>", "xml_role_spoof"),
]


@dataclass(frozen=True)
class SanitizationResult:
    """Result of scanning and isolating untrusted prospect/web content."""

    sanitized_text: str
    injection_detected: bool
    matched_rules: List[str]


def sanitize_untrusted_text(raw_text: str, max_length: int = 8000) -> SanitizationResult:
    """Scan external prospect text for prompt-injection patterns and wrap as untrusted data."""
    if not raw_text:
        return SanitizationResult(sanitized_text="", injection_detected=False, matched_rules=[])

    trimmed = raw_text[:max_length]
    matched: List[str] = []
    for pattern, rule_name in _INJECTION_PATTERNS:
        if re.search(pattern, trimmed, flags=re.IGNORECASE):
            matched.append(rule_name)

    # Neutralize pseudo-markup role tags so untrusted text cannot impersonate system prompts.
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
