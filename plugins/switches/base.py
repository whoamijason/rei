"""
REI - Base Contract for Switch Profiles and Issue Categories (plugins/switches/base.py)

Defines the ISwitchProfile abstraction (Strategy + Template Method pattern),
canonical troubleshooting categories, CLI command execution tracking with
fallback and serial-console bounds, and the normalized `switch_audit` v2
schema factory (additive and backward-compatible).
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
import logging
import re
from typing import (
    Any,
    Callable,
    Dict,
    Final,
    List,
    Optional,
    Protocol,
    Sequence,
    Tuple,
    Union,
    runtime_checkable,
)

logger = logging.getLogger("REI.Switches.Base")

SWITCH_AUDIT_SCHEMA_VERSION: Final[int] = 2

_SEVERITY_RANK: Final[Dict[str, int]] = {
    "OK": 0,
    "INFO": 0,
    "WARN": 1,
    "CRIT": 2,
}

_GENERIC_CLI_ERROR_TOKENS: Final[Tuple[str, ...]] = (
    "% invalid input detected",
    "% incomplete command",
    "% ambiguous command",
    "command authorization failed",
    "invalid input",
    "unknown command",
    "unrecognized command",
    "error: bad command",
    "invalid parameter",
    "[error executing",
)


class SwitchCategory(str, Enum):
    """Canonical troubleshooting categories for managed switches."""

    GENERAL = "GENERAL"
    VLANS_TRUNKS = "VLANS_TRUNKS"
    MAC_TABLE = "MAC_TABLE"
    STP = "STP"
    INTERFACES = "INTERFACES"
    POE = "POE"
    DHCP_L3 = "DHCP_L3"


class CommandExecStatus(str, Enum):
    """Execution status of a read-only CLI command over the serial console."""

    OK = "ok"
    PREFETCHED = "prefetched"
    UNSUPPORTED = "unsupported"
    SKIPPED_PRIVILEGED = "skipped_privileged"
    ERROR = "error"


@runtime_checkable
class SerialConnectionProtocol(Protocol):
    """Minimal structural contract expected from a CLI connection (Netmiko or mock)."""

    def send_command(self, command_string: str, **kwargs: Any) -> str:
        """Sends a read-only command and returns its text output."""
        ...


# Categories exposed in the OLED ISSUE TYPE menu (all 7 Phase 1 + Phase 2 categories).
SWITCH_MENU_CATEGORIES: Tuple[Tuple[str, str, str], ...] = (
    (SwitchCategory.GENERAL.value, "GENERAL ISSUES", "SWITCH"),
    (SwitchCategory.VLANS_TRUNKS.value, "VLANS & TRUNKS", "NETWORK"),
    (SwitchCategory.MAC_TABLE.value, "MAC TABLE / SEC.", "LOCK"),
    (SwitchCategory.STP.value, "LOOPS & STP", "UPDATE"),
    (SwitchCategory.INTERFACES.value, "PORTS & LINKS", "SERIAL"),
    (SwitchCategory.POE.value, "POE & POWER", "POWER"),
    (SwitchCategory.DHCP_L3.value, "DHCP, ARP & L3", "IP"),
)

_CATEGORY_LABELS: Dict[str, str] = {
    SwitchCategory.GENERAL.value: "GENERAL ISSUES",
    SwitchCategory.VLANS_TRUNKS.value: "VLANS & TRUNKS",
    SwitchCategory.MAC_TABLE.value: "MAC TABLE / SEC.",
    SwitchCategory.STP.value: "LOOPS & STP",
    SwitchCategory.INTERFACES.value: "PORTS & LINKS",
    SwitchCategory.POE.value: "POE & POWER",
    SwitchCategory.DHCP_L3.value: "DHCP, ARP & L3",
}


def normalize_switch_category(category: Optional[Union[str, SwitchCategory]]) -> str:
    """
    Normalizes any switch issue category string or enum to its canonical key.
    Defaults to 'GENERAL' (GENERAL ISSUES).
    """
    if isinstance(category, SwitchCategory):
        return category.value

    token = (category or "").strip().upper()
    if not token:
        return SwitchCategory.GENERAL.value
    if "VLAN" in token or "TRUNK" in token or "VTP" in token:
        return SwitchCategory.VLANS_TRUNKS.value
    if (
        "MAC" in token
        or "CAM" in token
        or "PORT_SEC" in token
        or "PORT-SEC" in token
        or "PORT SEC" in token
        or "PORTSEC" in token
    ):
        return SwitchCategory.MAC_TABLE.value
    if "STP" in token or "BUCLE" in token or "LOOP" in token or "SPANNING" in token:
        return SwitchCategory.STP.value
    if "POE" in token or "ENERGIA" in token or "POWER" in token:
        return SwitchCategory.POE.value
    if (
        "DHCP" in token
        or "ARP" in token
        or "SNOOP" in token
        or "L3" in token
        or "DAI" in token
    ):
        return SwitchCategory.DHCP_L3.value
    if (
        "PUERTO" in token
        or "PORT" in token
        or "LINK" in token
        or "INTERFA" in token
        or "CRC" in token
        or "LACP" in token
        or "SFP" in token
        or "ENLACE" in token
    ):
        return SwitchCategory.INTERFACES.value
    if "GENERAL" in token or "COMPLETO" in token:
        return SwitchCategory.GENERAL.value
    return SwitchCategory.GENERAL.value


def get_switch_category_label(category: Optional[Union[str, SwitchCategory]]) -> str:
    """Returns the human-readable display label for a canonical category."""
    norm = normalize_switch_category(category)
    return _CATEGORY_LABELS.get(norm, "GENERAL ISSUES")


def sanitize_credentials_from_text(text: str, secrets: Sequence[Optional[str]]) -> str:
    """
    Strips any accidental occurrence of passwords or secrets from captured
    console output before storing reports or querying AI.
    """
    cleaned = text or ""
    for secret in secrets:
        if secret and len(secret) >= 2:
            cleaned = cleaned.replace(secret, "***")
    return cleaned


def truncate_command_output(
    text: str,
    max_lines: Optional[int] = None,
    max_bytes: int = 32768,
) -> Tuple[str, bool]:
    """
    Caps raw console output by line count and UTF-8 bytes to protect Raspberry Pi
    Zero 2 W memory and report payloads over 9600 bps serial links.
    Returns (bounded_text, was_truncated).
    """
    cleaned = text or ""
    truncated = False

    if max_lines is not None and max_lines > 0:
        lines = cleaned.splitlines()
        if len(lines) > max_lines:
            cleaned = "\n".join(lines[:max_lines])
            truncated = True

    if max_bytes > 0:
        encoded = cleaned.encode("utf-8", errors="ignore")
        if len(encoded) > max_bytes:
            cleaned = encoded[:max_bytes].decode("utf-8", errors="ignore")
            truncated = True

    return cleaned, truncated


@dataclass(frozen=True)
class SwitchCommand:
    """Immutable definition of a read-only command executed on a switch."""

    key: str
    command: str
    label: str
    requires_privileged: bool = False
    timeout_seconds: float = 12.0
    optional: bool = False
    fallback_commands: Tuple[str, ...] = ()
    max_lines: Optional[int] = None
    max_output_bytes: int = 32768


@dataclass(frozen=True)
class CommandExecutionRecord:
    """Structured execution trace for a SwitchCommand."""

    key: str
    command_requested: str
    command_used: str
    status: CommandExecStatus
    truncated: bool = False
    used_fallback: bool = False
    error_detail: str = ""

    def to_dict(self) -> Dict[str, Any]:
        """Serializes the execution record for inclusion in switch_audit."""
        return {
            "key": self.key,
            "command_requested": self.command_requested,
            "command_used": self.command_used,
            "status": self.status.value,
            "truncated": self.truncated,
            "used_fallback": self.used_fallback,
            "error_detail": self.error_detail,
        }


@dataclass(frozen=True)
class Finding:
    """Normalized structured finding across all switch vendors."""

    severity: str  # "INFO" | "WARN" | "CRIT"
    area: str
    message: str
    recommendation: str = ""

    def to_dict(self) -> Dict[str, str]:
        """Serializes the finding in the format expected by reports and AI."""
        payload: Dict[str, str] = {
            "severity": self.severity,
            "area": self.area,
            "message": self.message,
        }
        if self.recommendation:
            payload["recommendation"] = self.recommendation
        return payload


class FindingsCollector:
    """
    Reusable finding accumulator that uniformly computes the overall severity
    ('OK' | 'WARN' | 'CRIT') across all vendor profiles.
    """

    def __init__(self) -> None:
        self._findings: List[Finding] = []
        self._overall_status: str = "OK"

    @staticmethod
    def _normalize_severity(severity: str) -> str:
        token = (severity or "INFO").strip().upper()
        if token in ("CRIT", "CRITICAL", "ERROR"):
            return "CRIT"
        if token in ("WARN", "WARNING"):
            return "WARN"
        return "INFO"

    def add(
        self,
        severity: str,
        area: str,
        message: str,
        recommendation: str = "",
    ) -> None:
        """Appends a finding and escalates overall status when appropriate."""
        norm_sev = self._normalize_severity(severity)
        finding = Finding(
            severity=norm_sev,
            area=area.strip() or "Switch",
            message=message.strip(),
            recommendation=recommendation.strip(),
        )
        self._findings.append(finding)
        if _SEVERITY_RANK.get(norm_sev, 0) > _SEVERITY_RANK.get(self._overall_status, 0):
            self._overall_status = norm_sev

    @property
    def overall_status(self) -> str:
        """Resulting overall status ('OK', 'WARN', or 'CRIT')."""
        return self._overall_status

    @property
    def findings(self) -> Tuple[Finding, ...]:
        """Immutable tuple of recorded findings."""
        return tuple(self._findings)

    def to_list(self) -> List[Dict[str, str]]:
        """Returns the list of serializable dicts for switch_audit."""
        return [item.to_dict() for item in self._findings]

    def __len__(self) -> int:
        return len(self._findings)


def build_empty_switch_audit(
    *,
    vendor_id: str,
    vendor_name: str,
    category: str,
    hostname: str,
    context: Optional[Dict[str, Any]] = None,
    raw_commands: Optional[Dict[str, str]] = None,
    support_level: Optional[str] = None,
    support_notice: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Builds the normalized base `switch_audit` (version 2) dictionary, ensuring
    identical structural keys across all profiles and additive compatibility.
    """
    ctx = context or {}
    norm_cat = normalize_switch_category(category)
    resolved_support = str(support_level or ctx.get("support_level") or "full")
    resolved_notice = str(
        support_notice if support_notice is not None else ctx.get("support_notice", "")
    )
    port_dev = str(ctx.get("port_device", "/dev/ttyUSB0"))
    baudrate = int(ctx.get("baudrate", 9600))
    is_priv = bool(ctx.get("is_privileged", False))
    raw_cmd_meta = ctx.get("command_meta", {})
    command_meta = dict(raw_cmd_meta) if isinstance(raw_cmd_meta, dict) else {}

    return {
        "schema_version": SWITCH_AUDIT_SCHEMA_VERSION,
        "vendor_id": vendor_id,
        "vendor_name": vendor_name,
        "category": norm_cat,
        "category_label": get_switch_category_label(norm_cat),
        "support_level": resolved_support,
        "support_notice": resolved_notice,
        "connection": {
            "port": port_dev,
            "port_kind": str(ctx.get("port_kind", "USB_RJ45")),
            "baudrate": baudrate,
            "privileged": is_priv,
            "signals": dict(ctx.get("signals", {})) if isinstance(ctx.get("signals"), dict) else {},
        },
        "identity": {
            "hostname": hostname,
            "model": "",
            "serial_number": "",
            "os_version": "",
            "uptime": "",
            "reload_reason": "",
            "stack_count": 1,
            "management_ip": "N/A",
            "management_interfaces": [],
        },
        "health": {
            "cpu": {},
            "memory": {},
            "environment": {},
        },
        "poe": {
            "supported": False,
        },
        "interfaces": {
            "counts": {},
            "uplinks_10g": [],
            "half_duplex_ports": [],
            "speed_degraded_ports": [],
            "err_disabled": [],
            "error_counters": [],
            "lag": [],
            "transceivers": [],
        },
        "switching": {
            "vlans": {"count": 0, "vlans": []},
            "trunks": {},
            "mac_table": {},
            "stp": {},
            "l2_security": {},
            "neighbors": [],
        },
        "l3": {},
        "logging": {
            "recent_lines": [],
            "critical_events": [],
            "total_captured": 0,
        },
        "findings": [],
        "skipped_privileged": list(ctx.get("skipped_privileged", [])),
        "command_meta": command_meta,
        "raw_commands": dict(raw_commands or {}),
    }


@dataclass
class SwitchAuditOutcome:
    """Normalized outcome returned by a switch profile after auditing a switch."""

    vendor_id: str
    vendor_name: str
    category: str
    hostname: str
    overall_status: str  # "OK" | "WARN" | "CRIT"
    summary: str
    details: List[str] = field(default_factory=list)
    detail_pages: List[Dict[str, Any]] = field(default_factory=list)
    switch_audit: Dict[str, Any] = field(default_factory=dict)
    raw_commands: Dict[str, str] = field(default_factory=dict)


class ISwitchProfile(ABC):
    """
    Base interface for managed switch vendor profiles.
    Each vendor implements identification regexes, per-category read-only
    command batteries, and structured output parsers.
    """

    @property
    @abstractmethod
    def vendor_id(self) -> str:
        """Internal profile identifier (e.g. 'cisco_ios', 'tplink_jetstream')."""
        pass

    @property
    @abstractmethod
    def display_name(self) -> str:
        """Short display name for OLED UI and reports (e.g. 'CISCO IOS / XE')."""
        pass

    @property
    @abstractmethod
    def netmiko_device_type(self) -> str:
        """Netmiko device_type used for serial connections."""
        pass

    @property
    def preferred_baudrates(self) -> Tuple[int, ...]:
        """Preferred baudrate probe order for this vendor."""
        return (9600, 115200, 38400)

    @property
    def probe_commands(self) -> Tuple[str, ...]:
        """Safe read-only commands used for active vendor identification (Phase 3)."""
        return ("show version",)

    @property
    def supported_categories(self) -> Tuple[str, ...]:
        """Categories with a command battery declared by this profile."""
        return (SwitchCategory.GENERAL.value,)

    def supports_category(self, category: Optional[Union[str, SwitchCategory]]) -> bool:
        """Returns True if the profile declares support (full or partial) for the category."""
        norm = normalize_switch_category(category)
        return norm in self.supported_categories

    def get_category_support_level(self, category: Optional[Union[str, SwitchCategory]]) -> str:
        """
        Profile support level for the requested category:
        'full' (dedicated parsers), 'partial' (CLI commands + partial/AI analysis),
        or 'fallback' (degraded generic battery).
        """
        return "full" if self.supports_category(category) else "fallback"

    def is_cli_error(self, output: str) -> bool:
        """
        Determines whether the text returned by the switch is a CLI command
        rejection due to syntax, authorization, or unsupported model feature.
        """
        low = (output or "").strip().lower()
        if not low:
            return False
        return any(token in low for token in _GENERIC_CLI_ERROR_TOKENS)

    @abstractmethod
    def match_passive(self, banner: str, prompt: str = "") -> float:
        """Passive match confidence score [0.0..1.0] using banner and prompt."""
        pass

    @abstractmethod
    def match_probe_output(self, output: str) -> float:
        """Confidence score [0.0..1.0] after evaluating safe probe output."""
        pass

    def get_identity_commands(self) -> List[SwitchCommand]:
        """Minimal identity commands reused across every category."""
        return []

    def get_category_commands(
        self,
        category: str = SwitchCategory.GENERAL.value,
        is_privileged: bool = True,
    ) -> List[SwitchCommand]:
        """Category-specific read-only commands."""
        return []

    def get_commands(
        self,
        category: str = SwitchCategory.GENERAL.value,
        is_privileged: bool = True,
    ) -> List[SwitchCommand]:
        """
        Returns the ordered, deduplicated list of read-only commands combining
        minimal identity commands and the category-specific battery.
        """
        norm = normalize_switch_category(category)
        combined: List[SwitchCommand] = []
        seen_keys: set[str] = set()
        for cmd in (*self.get_identity_commands(), *self.get_category_commands(norm, is_privileged=is_privileged)):
            if cmd.key not in seen_keys:
                combined.append(cmd)
                seen_keys.add(cmd.key)
        return combined

    def get_mock_outputs(self, category: str = SwitchCategory.GENERAL.value) -> Dict[str, str]:
        """Returns simulated per-category outputs for REI_DRY_RUN=1 and tests."""
        return {}

    @abstractmethod
    def parse_outputs(
        self,
        command_outputs: Dict[str, str],
        context: Optional[Dict[str, Any]] = None,
    ) -> SwitchAuditOutcome:
        """Converts raw command outputs into structured telemetry."""
        pass

    def prepare_session(self, connection: Any) -> None:
        """Safely disables CLI pagination on the active session when supported."""
        if not isinstance(connection, SerialConnectionProtocol):
            return
        try:
            connection.send_command("terminal length 0", read_timeout=5)
        except (TimeoutError, OSError, RuntimeError, ValueError) as ex:
            logger.debug(f"[{self.vendor_id}] Could not disable CLI pagination: {ex}")
        except Exception as ex:
            logger.debug(f"[{self.vendor_id}] Driver error preparing CLI session: {type(ex).__name__}: {ex}")

    def _execute_single_command(
        self,
        connection: Any,
        cmd: SwitchCommand,
        secrets_to_scrub: Sequence[Optional[str]],
        prefetched: Dict[str, str],
    ) -> Tuple[str, CommandExecutionRecord]:
        """
        Executes a SwitchCommand respecting prefetched_outputs, CLI fallbacks,
        optional commands, safe truncation, and credential scrubbing.
        """
        candidates: Tuple[str, ...] = (cmd.command, *cmd.fallback_commands)

        # 1. Reuse output already captured during vendor identification probe
        for idx, candidate in enumerate(candidates):
            cached = prefetched.get(candidate)
            if cached and cached.strip():
                scrubbed = sanitize_credentials_from_text(cached, secrets_to_scrub).strip()
                if not self.is_cli_error(scrubbed):
                    bounded, was_trunc = truncate_command_output(
                        scrubbed,
                        max_lines=cmd.max_lines,
                        max_bytes=cmd.max_output_bytes,
                    )
                    return bounded, CommandExecutionRecord(
                        key=cmd.key,
                        command_requested=cmd.command,
                        command_used=candidate,
                        status=CommandExecStatus.PREFETCHED,
                        truncated=was_trunc,
                        used_fallback=(idx > 0),
                    )

        if not isinstance(connection, SerialConnectionProtocol):
            return "", CommandExecutionRecord(
                key=cmd.key,
                command_requested=cmd.command,
                command_used=cmd.command,
                status=CommandExecStatus.ERROR,
                error_detail="CLI connection lacks send_command method",
            )

        last_output = ""
        last_cmd_used = cmd.command
        last_err_detail = ""
        had_transport_error = False

        # 2. Try primary command and its fallbacks in order
        for idx, candidate in enumerate(candidates):
            last_cmd_used = candidate
            try:
                raw_out = connection.send_command(
                    candidate,
                    read_timeout=cmd.timeout_seconds,
                )
            except TimeoutError as ex:
                had_transport_error = True
                last_err_detail = f"TimeoutError: {ex}"
                last_output = f"[ERROR executing '{candidate}': TimeoutError]"
                logger.warning(f"[{self.vendor_id}] Timeout executing '{candidate}' ({cmd.timeout_seconds}s)")
                continue
            except OSError as ex:
                had_transport_error = True
                last_err_detail = f"OSError: {ex}"
                last_output = f"[ERROR executing '{candidate}': OSError]"
                logger.warning(f"[{self.vendor_id}] I/O error executing '{candidate}': {ex}")
                break
            except Exception as ex:
                had_transport_error = True
                err_name = type(ex).__name__
                last_err_detail = f"{err_name}: {ex}"
                last_output = f"[ERROR executing '{candidate}': {err_name}]"
                logger.warning(f"[{self.vendor_id}] Failed executing '{candidate}' ({err_name}): {ex}")
                continue

            scrubbed = sanitize_credentials_from_text(str(raw_out or ""), secrets_to_scrub).strip()
            if not self.is_cli_error(scrubbed):
                bounded, was_trunc = truncate_command_output(
                    scrubbed,
                    max_lines=cmd.max_lines,
                    max_bytes=cmd.max_output_bytes,
                )
                return bounded, CommandExecutionRecord(
                    key=cmd.key,
                    command_requested=cmd.command,
                    command_used=candidate,
                    status=CommandExecStatus.OK,
                    truncated=was_trunc,
                    used_fallback=(idx > 0),
                )

            # Command rejected by CLI syntax/support -> try fallback if available
            last_output = scrubbed
            last_err_detail = scrubbed.splitlines()[0][:120] if scrubbed else "CLI rejected command"
            logger.debug(
                f"[{self.vendor_id}] Command '{candidate}' rejected by CLI "
                f"(attempt {idx + 1}/{len(candidates)}): {last_err_detail}"
            )

        # 3. No candidate produced valid output
        if cmd.optional and not had_transport_error:
            return "", CommandExecutionRecord(
                key=cmd.key,
                command_requested=cmd.command,
                command_used=last_cmd_used,
                status=CommandExecStatus.UNSUPPORTED,
                used_fallback=(last_cmd_used != cmd.command),
                error_detail=last_err_detail,
            )

        bounded_err, was_trunc = truncate_command_output(
            last_output,
            max_lines=cmd.max_lines,
            max_bytes=cmd.max_output_bytes,
        )
        final_status = CommandExecStatus.ERROR if had_transport_error else CommandExecStatus.UNSUPPORTED
        return bounded_err, CommandExecutionRecord(
            key=cmd.key,
            command_requested=cmd.command,
            command_used=last_cmd_used,
            status=final_status,
            truncated=was_trunc,
            used_fallback=(last_cmd_used != cmd.command),
            error_detail=last_err_detail,
        )

    def collect_audit(
        self,
        connection: Any,
        category: str = SwitchCategory.GENERAL.value,
        is_privileged: bool = True,
        progress_cb: Optional[Callable[[str, float], None]] = None,
        context: Optional[Dict[str, Any]] = None,
        secrets_to_scrub: Sequence[Optional[str]] = (),
        prefetched_outputs: Optional[Dict[str, str]] = None,
    ) -> SwitchAuditOutcome:
        """
        Sequentially executes the profile's read-only commands over the given
        Netmiko/serial connection with progress updates, fallbacks, output
        bounds, and credential scrubbing.
        """
        norm_cat = normalize_switch_category(category)
        commands = self.get_commands(category=norm_cat, is_privileged=is_privileged)
        prefetched = prefetched_outputs or {}
        outputs: Dict[str, str] = {}
        skipped_privileged: List[str] = []
        command_meta: Dict[str, Dict[str, Any]] = {}

        self.prepare_session(connection)

        total = max(1, len(commands))
        for idx, cmd in enumerate(commands):
            if cmd.requires_privileged and not is_privileged:
                skipped_privileged.append(cmd.command)
                command_meta[cmd.key] = CommandExecutionRecord(
                    key=cmd.key,
                    command_requested=cmd.command,
                    command_used=cmd.command,
                    status=CommandExecStatus.SKIPPED_PRIVILEGED,
                    error_detail="Requires privileged mode (#)",
                ).to_dict()
                continue

            if progress_cb:
                pct = 0.35 + (0.50 * (idx / float(total)))
                progress_cb(cmd.label, pct)

            cleaned_out, record = self._execute_single_command(
                connection=connection,
                cmd=cmd,
                secrets_to_scrub=secrets_to_scrub,
                prefetched=prefetched,
            )
            outputs[cmd.key] = cleaned_out
            command_meta[cmd.key] = record.to_dict()

        support_level = self.get_category_support_level(norm_cat)
        merged_ctx = dict(context or {})
        merged_ctx["category"] = norm_cat
        merged_ctx["is_privileged"] = is_privileged
        merged_ctx["skipped_privileged"] = skipped_privileged
        merged_ctx["command_meta"] = command_meta
        merged_ctx.setdefault("support_level", support_level)
        if not merged_ctx.get("support_notice"):
            if support_level == "partial":
                merged_ctx["support_notice"] = (
                    f"Profile {self.display_name} has partial support for {get_switch_category_label(norm_cat)}: "
                    "CLI output was captured for mobile report and AI analysis."
                )
            elif support_level == "fallback":
                merged_ctx["support_notice"] = (
                    f"Profile {self.display_name} has no dedicated battery for {get_switch_category_label(norm_cat)}: "
                    "safe basic collection was applied."
                )

        if progress_cb:
            progress_cb("Processing data...", 0.90)

        return self.parse_outputs(outputs, context=merged_ctx)


def regex_first_group(pattern: str, text: str, flags: int = 0, default: str = "") -> str:
    """Helper to extract the first capture group from a regular expression."""
    match = re.search(pattern, text or "", flags)
    if match and match.groups():
        return (match.group(1) or "").strip()
    return default
