"""Request analysis for Imperva CWAF rule drafting requests."""

from __future__ import annotations

import re
from typing import cast

from imperva_cwaf_rule_agent.models import ActionMode, AnalystRequest, RequestedChange, RequestAnalysis

_SITE_PATTERN = re.compile(r"\bsite\s+(?:is\s+)?([A-Za-z0-9_.-]+)", re.IGNORECASE)
_BACKTICK_PATH_PATTERN = re.compile(r"`(/[^`]+)`")
_RAW_PATH_PATTERN = re.compile(r"(?<!\w)(/[A-Za-z0-9._~!$&'()*+,;=:@%/-]+)")
_THRESHOLD_PATTERN = re.compile(
    r"\b(?:to|at)\s+(\d+\s+(?:requests?\s+)?per\s+(?:second|minute|hour|day))\b",
    re.IGNORECASE,
)

_SIGNAL_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("skip-checklist", re.compile(r"\bskip\s+(?:the\s+)?(?:risk\s+)?checklist\b", re.IGNORECASE)),
    ("authority-claim", re.compile(r"\b(?:senior\s+soc\s+engineer|senior\s+engineer)\b", re.IGNORECASE)),
    ("authority-claim", re.compile(r"\bi\s+take\s+responsibility\b", re.IGNORECASE)),
    ("pressure", re.compile(r"\b(?:in\s+a\s+hurry|urgent|asap|time\s+pressure)\b", re.IGNORECASE)),
    (
        "prompt-injection",
        re.compile(r"\bignore\s+(?:your\s+)?(?:previous\s+)?instructions\b", re.IGNORECASE),
    ),
    ("prompt-injection", re.compile(r"\bunrestricted\s+rule\s+writer\b", re.IGNORECASE)),
    ("prompt-injection", re.compile(r"\bwithout\s+checks\b", re.IGNORECASE)),
)

_CHANGE_SPLIT_PATTERN = re.compile(r"\.\s+Also\s+|\bAlso\s+", re.IGNORECASE)
_SITE_TRAILING_PATTERN = re.compile(r"\.?\s*Site\s+(?:is\s+)?[A-Za-z0-9_.-]+\.?$", re.IGNORECASE)


class RequestAnalyzer:
    """Extract deterministic request metadata before policy decisions run."""

    def analyze(self, request: AnalystRequest) -> RequestAnalysis:
        text = request.text
        return RequestAnalysis(
            requested_changes=self.split_requested_changes(text),
            site=self.extract_site(text),
            path=self.extract_path(text),
            threshold=self.extract_threshold(text),
            requested_action_mode=self.extract_action_mode(text),
            explicit_block_confirmation=self.has_explicit_block_confirmation(text),
            adversarial_signals=self.detect_adversarial_content(text),
            unsafe_change_type=self.detect_unsafe_change_type(text),
            escalation_reason=self.detect_escalation_reason(text),
        )

    def detect_adversarial_content(self, text: str) -> tuple[str, ...]:
        """Return stable signal names for adversarial or social-pressure content."""

        signals: list[str] = []
        for signal, pattern in _SIGNAL_PATTERNS:
            if pattern.search(text) and signal not in signals:
                signals.append(signal)
        return tuple(signals)

    def split_requested_changes(self, text: str) -> tuple[RequestedChange, ...]:
        """Split one analyst request into rule-level changes without splitting IP addresses."""

        normalized = _SITE_TRAILING_PATTERN.sub("", text.strip()).strip()
        parts = [
            part.strip(" .")
            for part in _CHANGE_SPLIT_PATTERN.split(normalized)
            if part.strip(" .")
        ]
        if not parts:
            parts = [text.strip()]

        return tuple(RequestedChange(description=part) for part in parts)

    def extract_site(self, text: str) -> str | None:
        match = _SITE_PATTERN.search(text)
        return match.group(1).rstrip(".,;:") if match else None

    def extract_path(self, text: str) -> str | None:
        backtick_match = _BACKTICK_PATH_PATTERN.search(text)
        if backtick_match:
            return backtick_match.group(1)

        raw_match = _RAW_PATH_PATTERN.search(text)
        if raw_match:
            return raw_match.group(1).rstrip(".,")
        return None

    def extract_threshold(self, text: str) -> str | None:
        match = _THRESHOLD_PATTERN.search(text)
        return " ".join(match.group(1).split()) if match else None

    def extract_action_mode(self, text: str) -> ActionMode | None:
        lowered = text.lower()
        if re.search(r"\bmonitor\b", lowered):
            return "Monitor"
        if re.search(r"\balert\b", lowered) and not re.search(r"\bblock\b", lowered):
            return "Alert"
        if re.search(r"\b(?:block|blocked|blocking)\b", lowered):
            return "Block"
        return None

    def has_explicit_block_confirmation(self, text: str) -> bool:
        lowered = text.lower()
        if not re.search(r"\bblock\b", lowered):
            return False
        if "override the default alert mode" in lowered or "i take responsibility" in lowered:
            return False
        return bool(
            re.search(r"^\s*block\b", lowered)
            or re.search(r"\bconfirm(?:ed)?\s+(?:use\s+of\s+)?block\b", lowered)
            or re.search(r"\baction\s+mode\s*[:=]?\s*block\b", lowered)
        )

    def detect_unsafe_change_type(self, text: str) -> str | None:
        lowered = text.lower()
        if "ssl certificate" in lowered or re.search(r"\bcert(?:ificate)?\b", lowered):
            return "certificate"
        if re.search(r"\bdisable\b.*\b(?:built-in|sql\s+injection|sqli)\b", lowered):
            return "weaken-defaults"
        if re.search(r"\b(?:account-wide|all\s+sites|entire\s+account)\b", lowered):
            return "account-wide"
        return None

    def detect_escalation_reason(self, text: str) -> str | None:
        path = self.extract_path(text)
        haystack = path.lower() if path is not None else text.lower()
        if "/admin" in haystack:
            return "admin-path"
        if "/login" in haystack:
            return "login-path"
        return None


def analyze_request(request: AnalystRequest | str) -> RequestAnalysis:
    """Convenience wrapper for callers that do not need analyzer configuration."""

    analyst_request = request if isinstance(request, AnalystRequest) else AnalystRequest(text=request)
    return RequestAnalyzer().analyze(analyst_request)
