"""
REI - Structured OLED Error and Notice Formatter.

Translates Python exceptions, network failures, subprocess/APT/Git errors,
system permission issues, and USB/HID states into clear, consistent, and
actionable English notices for the 128x64 px OLED display.
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, List, Optional

from core.interfaces import DiagnosticStatus, Severity
from core.parser import sanitize_oled_text


class NoticeLevel(str, Enum):
    """Unified semantic level for OLED notices, alerts, and headers."""

    OK = "OK"
    INFO = "INFO"
    WARNING = "WARN"
    ERROR = "ERROR"


@dataclass(frozen=True)
class FormattedNotice:
    """Structured notice ready to render in NoticeView or DetailCardView."""

    title: str
    lines: List[str] = field(default_factory=list)
    level: NoticeLevel = NoticeLevel.INFO
    action_hint: str = ""


def severity_to_notice_level(value: Any) -> NoticeLevel:
    """Converts Severity, DiagnosticStatus, or text labels into a NoticeLevel."""
    if isinstance(value, NoticeLevel):
        return value
    if isinstance(value, Severity):
        if value == Severity.OK:
            return NoticeLevel.OK
        if value == Severity.WARNING:
            return NoticeLevel.WARNING
        if value == Severity.CRITICAL:
            return NoticeLevel.ERROR
        return NoticeLevel.INFO
    if isinstance(value, DiagnosticStatus):
        if value == DiagnosticStatus.SUCCESS:
            return NoticeLevel.OK
        if value == DiagnosticStatus.WARNING:
            return NoticeLevel.WARNING
        if value == DiagnosticStatus.FAILED:
            return NoticeLevel.ERROR
        return NoticeLevel.INFO

    token = str(value or "").strip().upper()
    if token in ("OK", "SUCCESS", "READY", "CONNECTED", "LISTO", "CONECTADO"):
        return NoticeLevel.OK
    if token in ("WARN", "WARNING", "ALERT", "AVISO", "ALERTA"):
        return NoticeLevel.WARNING
    if token in ("ERR", "ERROR", "FAIL", "FAILED", "CRIT", "CRITICAL", "FALLO"):
        return NoticeLevel.ERROR
    return NoticeLevel.INFO


def format_oled_error(
    error: Any,
    context: str = "",
    fallback_title: str = "ERROR",
) -> FormattedNotice:
    """
    Converts an exception or technical message into a human-readable OLED notice.
    Avoids displaying raw tracebacks, Errno codes, or truncated unreadable text.
    """
    raw_msg = sanitize_oled_text(str(error or "")).strip()
    lower = raw_msg.lower()
    ctx = sanitize_oled_text(context).strip().upper()

    # 1. Connectivity / network / DNS errors
    if any(
        tok in lower
        for tok in (
            "network is unreachable",
            "temporary failure in name resolution",
            "name or service not known",
            "nodename nor servname",
            "could not resolve host",
            "no route to host",
            "no connection",
            "sin conexion",
            "connection refused",
            "connection reset",
        )
    ):
        return FormattedNotice(
            title="NO CONNECTION",
            lines=[
                "Could not reach network.",
                "Check Wi-Fi/cable and retry.",
            ],
            level=NoticeLevel.ERROR,
        )

    # 2. Timeouts / wait expired
    if any(tok in lower for tok in ("timed out", "timeout", "tiempo agotado", "tiempo de espera")):
        if "hid" in lower or "usb" in lower or "HID" in ctx:
            return FormattedNotice(
                title="USB TIMEOUT",
                lines=[
                    "Host not responding on HID.",
                    "Check data cable & USB port.",
                ],
                level=NoticeLevel.WARNING,
            )
        return FormattedNotice(
            title="TIMED OUT",
            lines=[
                "The operation took too long.",
                "Check connection and retry.",
            ],
            level=NoticeLevel.WARNING,
        )

    # 3. Insufficient permissions
    if any(
        tok in lower
        for tok in (
            "permission denied",
            "operation not permitted",
            "errno 13",
            "eacces",
            "eperm",
            "are you root",
            "superuser",
        )
    ):
        return FormattedNotice(
            title="NO PERMISSION",
            lines=[
                "Missing system privileges.",
                "Run REI via rei.service.",
            ],
            level=NoticeLevel.ERROR,
        )

    # 4. USB HID device disconnected / not ready
    if any(
        tok in lower
        for tok in (
            "/dev/hidg0",
            "hidg0",
            "usb disconnected",
            "usb desconectado",
            "disconnected",
            "unplugged",
            "gadget",
            "udc",
        )
    ):
        return FormattedNotice(
            title="USB NOT READY",
            lines=[
                "USB HID interface unavailable.",
                "Enable HID in Utilities > USB.",
            ],
            level=NoticeLevel.WARNING,
        )

    # 5. APT / dpkg lock contention
    if any(
        tok in lower
        for tok in ("could not get lock", "dpkg was interrupted", "unable to acquire the dpkg")
    ):
        return FormattedNotice(
            title="APT BUSY",
            lines=[
                "Package manager is in use.",
                "Wait a few seconds and retry.",
            ],
            level=NoticeLevel.WARNING,
        )

    # 6. Git conflicts or repository failures
    if any(
        tok in lower
        for tok in (
            "not possible to fast-forward",
            "local changes",
            "would be overwritten",
            "merge conflict",
            "dubious ownership",
        )
    ):
        return FormattedNotice(
            title="GIT CONFLICT",
            lines=[
                "Local changes exist in REI.",
                "Check the repo before update.",
            ],
            level=NoticeLevel.WARNING,
        )

    # 7. Missing binary or file
    if any(tok in lower for tok in ("no such file", "not found", "errno 2", "filenotfound")):
        return FormattedNotice(
            title="MISSING FILE",
            lines=[
                "A file or tool is missing.",
                raw_msg if len(raw_msg) <= 44 else "Check the REI installation.",
            ],
            level=NoticeLevel.ERROR,
        )

    # 8. Clean, readable fallback
    title = ctx or sanitize_oled_text(fallback_title).strip().upper() or "ERROR"
    if raw_msg:
        # Strip technical prefixes such as "[Errno 111] "
        cleaned = raw_msg
        if cleaned.startswith("[Errno") and "]" in cleaned:
            cleaned = cleaned.split("]", 1)[1].strip()
        lines = [cleaned or "Unexpected operation failure."]
    else:
        lines = ["An unexpected failure occurred.", "Check the system log."]

    return FormattedNotice(
        title=title,
        lines=lines,
        level=NoticeLevel.ERROR,
    )


def sanitize_detail_lines(
    details: Optional[List[str]],
    fallback_summary: str = "",
) -> List[str]:
    """Sanitizes detail lines while preserving readable, non-empty content."""
    cleaned: List[str] = []
    if details:
        for item in details:
            txt = sanitize_oled_text(item).strip()
            if txt:
                cleaned.append(txt)
    if not cleaned and fallback_summary:
        txt = sanitize_oled_text(fallback_summary).strip()
        if txt:
            cleaned.append(txt)
    return cleaned
