"""
REI - Serial Transport Layer and Passive Switch Detection (core/serial_console.py)

Provides multi-port discovery (/dev/ttyUSB* for USB->RJ45 console cables and
/dev/ttyACM* for direct USB Mini-B/Micro-B/USB-C console cables), safe baudrate
auto-detection by sending only line breaks (no commands or credentials), prompt
classification, and passive vendor fingerprinting.

Supports safe simulation via REI_DRY_RUN=1 or REI_MOCK_SERIAL=1.
"""

from dataclasses import dataclass, field
from enum import Enum
import logging
import os
import re
import time
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

logger = logging.getLogger("REI.Core.SerialConsole")

try:
    import serial
    from serial import SerialException
    from serial.tools import list_ports

    PYSERIAL_AVAILABLE = True
except ImportError:
    serial = None  # type: ignore
    SerialException = OSError  # type: ignore
    list_ports = None  # type: ignore
    PYSERIAL_AVAILABLE = False


DEFAULT_BAUDRATES: Tuple[int, ...] = (9600, 115200, 38400)

# ANSI/VT100 escape sequences emitted by some switches in banners or prompts
_ANSI_ESCAPE_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b[@-Z\\-_]")

# Known USB-to-serial chipsets to prioritize the right port on multi-device hosts
_PREFERRED_CHIP_KEYWORDS: Tuple[str, ...] = (
    "ftdi",
    "ft232",
    "cp210",
    "silicon labs",
    "cisco",
    "prolific",
    "pl2303",
    "ch340",
    "usb serial",
    "console",
)

# Prompt state classification patterns (most specific to most general)
_INITIAL_DIALOG_RE = re.compile(
    r"(initial\s+configuration\s+dialog|continue\s+with\s+configuration\s+dialog).*?\[yes/no\]",
    re.IGNORECASE | re.DOTALL,
)
_PRESS_RETURN_RE = re.compile(
    r"(press\s+return\s+to\s+get\s+started|press\s+any\s+key\s+to\s+continue|hit\s+return)",
    re.IGNORECASE,
)
_TRANSLATING_RE = re.compile(
    r"(translating\s+\"|domain\s+server\s*\(|%\s*unknown\s+command\s+or\s+computer\s+name)",
    re.IGNORECASE,
)
_LOGIN_USER_RE = re.compile(
    r"(?:^|\n)\s*(?:username|user\s*name|login|user)\s*:\s*$",
    re.IGNORECASE,
)
_LOGIN_PASS_RE = re.compile(
    r"(?:^|\n)\s*(?:password|passcode|enable\s+password)\s*:\s*$",
    re.IGNORECASE,
)
_PRIV_PROMPT_RE = re.compile(
    r"^[A-Za-z0-9._:@/\-\(\)]{1,48}#\s*$"
)
_USER_PROMPT_RE = re.compile(
    r"^(?:\[[^\]]+@[^\]]+\]\s*>|[A-Za-z0-9._:@/\-\(\)]{1,48}>|<[A-Za-z0-9._\-]{1,48}>)\s*$"
)
_HUAWEI_SYS_PROMPT_RE = re.compile(
    r"^\[[A-Za-z0-9._\-]{1,48}\]\s*$"
)

# Passive vendor fingerprints visible in banner/prompt (without sending commands)
_PASSIVE_VENDOR_RULES: Tuple[Tuple[str, Tuple[re.Pattern, ...]], ...] = (
    (
        "cisco_ios",
        (
            re.compile(r"\bcisco\b", re.IGNORECASE),
            re.compile(r"\bcatalyst\b", re.IGNORECASE),
            re.compile(r"\bws-c\d{4}", re.IGNORECASE),
            re.compile(r"\bc\d{4}[a-z]?\b", re.IGNORECASE),
            re.compile(r"\buser\s+access\s+verification\b", re.IGNORECASE),
            re.compile(r"\bpress\s+return\s+to\s+get\s+started\b", re.IGNORECASE),
            re.compile(r"\bios\s+software\b", re.IGNORECASE),
            re.compile(r"\bcon0\s+is\s+now\s+available\b", re.IGNORECASE),
        ),
    ),
    (
        "tplink_jetstream",
        (
            re.compile(r"\btp-?link\b", re.IGNORECASE),
            re.compile(r"\bjetstream\b", re.IGNORECASE),
            re.compile(r"\btl-s[gx]\d+", re.IGNORECASE),
            re.compile(r"\bomada\b", re.IGNORECASE),
        ),
    ),
    (
        "aruba_cx",
        (
            re.compile(r"\barubaos-?cx\b", re.IGNORECASE),
            re.compile(r"\baos-?cx\b", re.IGNORECASE),
            re.compile(r"\baruba\s+6[0-4]00\b", re.IGNORECASE),
        ),
    ),
    (
        "hpe_comware",
        (
            re.compile(r"\bcomware\b", re.IGNORECASE),
            re.compile(r"\bflexnetwork\b", re.IGNORECASE),
            re.compile(r"\bh3c\b", re.IGNORECASE),
            re.compile(r"\bhpe?\s+(?:1950|5130|5510|5700|5900)\b", re.IGNORECASE),
        ),
    ),
    (
        "hp_procurve",
        (
            re.compile(r"\bprocurve\b", re.IGNORECASE),
            re.compile(r"\barubaos-?switch\b", re.IGNORECASE),
            re.compile(r"\bhewlett-?packard\b", re.IGNORECASE),
            re.compile(r"\baruba\b", re.IGNORECASE),
            re.compile(r"\bhp\s+j\d{4}", re.IGNORECASE),
        ),
    ),
    (
        "mikrotik",
        (
            re.compile(r"\bmikrotik\b", re.IGNORECASE),
            re.compile(r"\brouteros\b", re.IGNORECASE),
            re.compile(r"\[[^\]]+@[^\]]+\]\s*>"),
        ),
    ),
    (
        "huawei",
        (
            re.compile(r"\bhuawei\b", re.IGNORECASE),
            re.compile(r"\bvrp\b", re.IGNORECASE),
            re.compile(r"\bquidway\b", re.IGNORECASE),
            re.compile(r"\bcloudengine\b", re.IGNORECASE),
        ),
    ),
    (
        "samsung",
        (
            re.compile(r"\bsamsung\b", re.IGNORECASE),
            re.compile(r"\bubigate\b", re.IGNORECASE),
        ),
    ),
    (
        "juniper",
        (
            re.compile(r"\bjuniper\b", re.IGNORECASE),
            re.compile(r"\bjunos\b", re.IGNORECASE),
        ),
    ),
)


class ConsolePromptState(Enum):
    """Current state detected on the switch serial console."""

    NO_RESPONSE = "NO_RESPONSE"
    PRESS_RETURN = "PRESS_RETURN"
    INITIAL_CONFIG_DIALOG = "INITIAL_CONFIG_DIALOG"
    LOGIN_USERNAME = "LOGIN_USERNAME"
    LOGIN_PASSWORD = "LOGIN_PASSWORD"
    USER_EXEC = "USER_EXEC"
    PRIV_EXEC = "PRIV_EXEC"
    UNKNOWN_PROMPT = "UNKNOWN_PROMPT"


@dataclass
class SerialPortInfo:
    """Metadata for a physical serial port detected on the host."""

    device: str
    description: str = ""
    manufacturer: str = ""
    vid: Optional[int] = None
    pid: Optional[int] = None
    kind: str = "USB_RJ45"
    priority: int = 10

    @property
    def short_label(self) -> str:
        """Compact label for rendering on the OLED display."""
        base = os.path.basename(self.device)
        kind_tag = "USB-C/B" if self.kind == "USB_DIRECT" else "RJ45"
        return f"{base} ({kind_tag})"


@dataclass
class SerialProbeResult:
    """Complete Phase 1 result (passive port, baudrate, and prompt detection)."""

    port: Optional[SerialPortInfo] = None
    baudrate: int = 9600
    prompt_state: ConsolePromptState = ConsolePromptState.NO_RESPONSE
    banner_text: str = ""
    prompt_line: str = ""
    detected_vendor: Optional[str] = None
    hostname_hint: str = ""
    signals: Dict[str, bool] = field(default_factory=dict)
    error: Optional[str] = None
    handled_initial_dialog: bool = False

    @property
    def is_responsive(self) -> bool:
        """Indicates whether the switch returned legible ASCII text on the console."""
        return self.prompt_state != ConsolePromptState.NO_RESPONSE and self.port is not None

    @property
    def requires_auth(self) -> bool:
        """Indicates whether the switch prompts for username and/or password."""
        return self.prompt_state in (
            ConsolePromptState.LOGIN_USERNAME,
            ConsolePromptState.LOGIN_PASSWORD,
        )

    @property
    def is_privileged(self) -> bool:
        """Indicates whether the console is already in privileged mode (#)."""
        return self.prompt_state == ConsolePromptState.PRIV_EXEC


def clean_console_text(raw: bytes) -> str:
    """Decodes serial console bytes while stripping ANSI sequences and NULs."""
    if not raw:
        return ""
    text = raw.decode("latin-1", errors="ignore")
    text = text.replace("\x00", "")
    text = _ANSI_ESCAPE_RE.sub("", text)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return text


def is_legible_ascii(raw: bytes, min_ratio: float = 0.85) -> bool:
    """
    Determines whether a byte block represents legible ASCII text rather than
    binary garbage caused by a mismatched baudrate.
    """
    if not raw:
        return False

    cleaned = raw.replace(b"\x00", b"")
    if not cleaned:
        return False

    # Strip ANSI escape sequences before evaluating printable ratio
    text_no_ansi = _ANSI_ESCAPE_RE.sub("", cleaned.decode("latin-1", errors="ignore"))
    if not text_no_ansi.strip():
        return False

    total = len(text_no_ansi)
    printable = sum(
        1
        for ch in text_no_ansi
        if 32 <= ord(ch) <= 126 or ch in ("\r", "\n", "\t", "\x08")
    )
    ratio = printable / float(total)
    if ratio < min_ratio:
        return False

    # Must contain at least one alphanumeric character or typical prompt symbol
    has_meaningful = any(ch.isalnum() or ch in (">", "#", ":", "[", "]") for ch in text_no_ansi)
    return has_meaningful


def classify_prompt_state(text: str) -> Tuple[ConsolePromptState, str]:
    """
    Classifies the current prompt state from captured console text.
    Returns (ConsolePromptState, last_meaningful_line).
    """
    if not text or not text.strip():
        return ConsolePromptState.NO_RESPONSE, ""

    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if not lines:
        return ConsolePromptState.NO_RESPONSE, ""

    last_line = lines[-1]
    tail_block = "\n".join(lines[-2:])

    # 1. Prioritize the exact state of the active last line (login or CLI prompt)
    if _LOGIN_USER_RE.search(last_line):
        return ConsolePromptState.LOGIN_USERNAME, last_line

    if _LOGIN_PASS_RE.search(last_line):
        return ConsolePromptState.LOGIN_PASSWORD, last_line

    if _PRIV_PROMPT_RE.match(last_line) or _HUAWEI_SYS_PROMPT_RE.match(last_line):
        return ConsolePromptState.PRIV_EXEC, last_line

    if _USER_PROMPT_RE.match(last_line):
        return ConsolePromptState.USER_EXEC, last_line

    # 2. Boot or welcome dialogs when no CLI prompt is present yet
    # Check the last line first so an older banner message does not shadow a newer prompt
    if _PRESS_RETURN_RE.search(last_line):
        return ConsolePromptState.PRESS_RETURN, last_line

    if _INITIAL_DIALOG_RE.search(last_line) or _INITIAL_DIALOG_RE.search(tail_block):
        return ConsolePromptState.INITIAL_CONFIG_DIALOG, last_line

    if _PRESS_RETURN_RE.search(tail_block):
        return ConsolePromptState.PRESS_RETURN, last_line

    return ConsolePromptState.UNKNOWN_PROMPT, last_line


def detect_vendor_passive(banner: str, prompt_line: str = "") -> Optional[str]:
    """
    Passively identifies the probable vendor from banner and prompt lines
    without sending commands to the switch.
    """
    combined = f"{banner or ''}\n{prompt_line or ''}".strip()
    if not combined:
        return None

    for vendor_id, patterns in _PASSIVE_VENDOR_RULES:
        for pattern in patterns:
            if pattern.search(combined):
                return vendor_id

    return None


def extract_hostname_hint(prompt_line: str) -> str:
    """Extracts a probable hostname from a CLI prompt line."""
    line = (prompt_line or "").strip()
    if not line:
        return ""

    # MikroTik format: [admin@Core-MT] >
    mt_match = re.match(r"^\[[^@\]]+@([^\]]+)\]\s*>", line)
    if mt_match:
        return mt_match.group(1).strip()

    # Huawei format: <Core-SW> or [Core-SW]
    hw_match = re.match(r"^[<\[]([A-Za-z0-9._\-]{1,48})[>\]]$", line)
    if hw_match:
        return hw_match.group(1).strip()

    # Standard Cisco / TP-Link / Aruba / Samsung format: Switch-2960S# or Switch>
    std_match = re.match(r"^([A-Za-z0-9._\-]{1,48})(?:\([^)]*\))?[#>]$", line)
    if std_match:
        return std_match.group(1).strip()

    return ""


class SerialConsoleManager:
    """
    Serial port manager and passive auto-detector for managed switches.
    """

    def __init__(
        self,
        baudrates: Sequence[int] = DEFAULT_BAUDRATES,
        read_timeout_s: float = 1.1,
        serial_factory: Optional[Callable[..., Any]] = None,
    ):
        self.baudrates: Tuple[int, ...] = tuple(baudrates) if baudrates else DEFAULT_BAUDRATES
        self.read_timeout_s = max(0.15, float(read_timeout_s))
        self._serial_factory = serial_factory

    @staticmethod
    def is_mock_mode() -> bool:
        """Returns True if running in Dry-Run or Mock Serial mode."""
        return (
            os.getenv("REI_DRY_RUN") == "1"
            or os.getenv("REI_MOCK_SERIAL") == "1"
        )

    @staticmethod
    def _classify_port(device: str, description: str, manufacturer: str) -> Tuple[str, int]:
        """Classifies the console cable type and assigns scan priority."""
        dev_lower = device.lower()
        meta = f"{description} {manufacturer}".lower()
        is_direct = "ttyacm" in dev_lower
        kind = "USB_DIRECT" if is_direct else "USB_RJ45"

        priority = 20 if is_direct else 10
        for idx, kw in enumerate(_PREFERRED_CHIP_KEYWORDS):
            if kw in meta:
                priority = idx
                break
        return kind, priority

    def list_console_ports(self) -> List[SerialPortInfo]:
        """
        Discovers available USB serial ports (/dev/ttyUSB* and /dev/ttyACM*).
        In simulation mode returns a virtual port matching the active scenario.
        """
        if self.is_mock_mode():
            scenario = (os.getenv("REI_MOCK_SERIAL_SCENARIO") or "cisco_priv").strip().lower()
            if scenario == "no_port":
                return []
            if scenario == "cisco_minib":
                return [
                    SerialPortInfo(
                        device="/dev/ttyACM0",
                        description="Cisco USB Console (Simulated)",
                        manufacturer="Cisco Systems",
                        vid=0x05A6,
                        pid=0x0009,
                        kind="USB_DIRECT",
                        priority=1,
                    )
                ]
            return [
                SerialPortInfo(
                    device="/dev/ttyUSB0",
                    description="FT232R USB UART (Simulated)",
                    manufacturer="FTDI",
                    vid=0x0403,
                    pid=0x6001,
                    kind="USB_RJ45",
                    priority=0,
                )
            ]

        ports: List[SerialPortInfo] = []
        seen_devices = set()

        if PYSERIAL_AVAILABLE and list_ports is not None:
            try:
                for p in list_ports.comports():
                    dev = getattr(p, "device", "") or ""
                    if not (dev.startswith("/dev/ttyUSB") or dev.startswith("/dev/ttyACM")):
                        continue
                    desc = str(getattr(p, "description", "") or "")
                    mfg = str(getattr(p, "manufacturer", "") or "")
                    kind, priority = self._classify_port(dev, desc, mfg)
                    ports.append(
                        SerialPortInfo(
                            device=dev,
                            description=desc,
                            manufacturer=mfg,
                            vid=getattr(p, "vid", None),
                            pid=getattr(p, "pid", None),
                            kind=kind,
                            priority=priority,
                        )
                    )
                    seen_devices.add(dev)
            except OSError as ex:
                logger.warning(f"Error enumerating ports with pyserial: {ex}")

        # Direct fallback in /dev in case list_ports is unavailable or udev fails
        if os.path.isdir("/dev"):
            try:
                for entry in sorted(os.listdir("/dev")):
                    if not (entry.startswith("ttyUSB") or entry.startswith("ttyACM")):
                        continue
                    dev = f"/dev/{entry}"
                    if dev in seen_devices:
                        continue
                    kind, priority = self._classify_port(dev, "", "")
                    ports.append(
                        SerialPortInfo(
                            device=dev,
                            description="USB Console",
                            manufacturer="",
                            kind=kind,
                            priority=priority,
                        )
                    )
                    seen_devices.add(dev)
            except OSError as ex:
                logger.debug(f"Could not inspect /dev for serial ports: {ex}")

        ports.sort(key=lambda item: (item.priority, item.device))
        return ports

    def _open_serial(self, device: str, baudrate: int) -> Any:
        """Opens a physical serial port or uses the injected test factory."""
        if self._serial_factory is not None:
            ser = self._serial_factory(
                port=device,
                baudrate=baudrate,
                bytesize=8,
                parity="N",
                stopbits=1,
                timeout=self.read_timeout_s,
                xonxoff=False,
                rtscts=False,
                dsrdtr=False,
            )
            return ser

        if not PYSERIAL_AVAILABLE or serial is None:
            raise RuntimeError("pyserial is not installed in the Python environment.")

        ser = serial.Serial(
            port=device,
            baudrate=baudrate,
            bytesize=serial.EIGHTBITS,
            parity=serial.PARITY_NONE,
            stopbits=serial.STOPBITS_ONE,
            timeout=self.read_timeout_s,
            write_timeout=1.0,
            xonxoff=False,
            rtscts=False,
            dsrdtr=False,
        )
        # Explicitly assert DTR/RTS: required by CDC-ACM USB consoles (Cisco Mini-B)
        # to wake the internal UART bridge and switch media between RJ45 <-> USB.
        try:
            ser.dtr = True
            ser.rts = True
        except (OSError, ValueError, AttributeError):
            pass
        time.sleep(0.30)
        return ser

    @staticmethod
    def _read_signals(ser: Any) -> Dict[str, bool]:
        """Safely reads RS-232 control signals (DSR, CTS, CD)."""
        signals: Dict[str, bool] = {}
        for attr in ("dsr", "cts", "cd"):
            try:
                val = getattr(ser, attr, None)
                if val is not None:
                    signals[attr] = bool(val)
            except (OSError, ValueError):
                pass
        return signals

    def _read_available(
        self,
        ser: Any,
        wait_s: float,
        idle_gap_s: Optional[float] = None,
        max_total_s: float = 2.6,
    ) -> bytes:
        """
        Reads all available data from the serial buffer, draining long banners
        (e.g., ASCII MOTD at 9600 bps) until a genuine silence window elapses.
        """
        if idle_gap_s is None:
            idle_gap_s = 0.04 if self._serial_factory is not None else 0.35

        start_ts = time.monotonic()
        first_byte_deadline = start_ts + max(0.15, wait_s)
        hard_deadline = start_ts + max(wait_s + 0.5, max_total_s)
        last_data_ts: Optional[float] = None
        chunks: List[bytes] = []

        while True:
            now = time.monotonic()
            if now >= hard_deadline:
                break
            if last_data_ts is None and now >= first_byte_deadline:
                break
            if last_data_ts is not None and (now - last_data_ts) >= idle_gap_s:
                break

            try:
                waiting = int(getattr(ser, "in_waiting", 0) or 0)
            except (OSError, ValueError):
                waiting = 0

            try:
                if waiting > 0:
                    data = ser.read(waiting)
                elif last_data_ts is None:
                    data = ser.read(256)
                else:
                    time.sleep(0.03)
                    continue
            except (OSError, SerialException):
                break

            if data:
                chunks.append(data)
                last_data_ts = time.monotonic()
            else:
                time.sleep(0.03)

        return b"".join(chunks)

    def _mock_probe_result(
        self,
        port: SerialPortInfo,
        baudrates: Sequence[int],
        progress_cb: Optional[Callable[[str, float], None]] = None,
    ) -> SerialProbeResult:
        """Builds a realistic probe result for simulation mode."""
        scenario = (os.getenv("REI_MOCK_SERIAL_SCENARIO") or "cisco_priv").strip().lower()
        if progress_cb:
            progress_cb(f"Trying {baudrates[0] if baudrates else 9600} bps", 0.20)
        time.sleep(0.15)

        if scenario == "no_response":
            return SerialProbeResult(
                port=port,
                baudrate=baudrates[0] if baudrates else 9600,
                prompt_state=ConsolePromptState.NO_RESPONSE,
                signals={"dsr": False, "cts": False},
                error="No response from switch on serial console.",
            )

        if scenario == "cisco_login":
            banner = "User Access Verification\n\nUsername:"
            return SerialProbeResult(
                port=port,
                baudrate=9600,
                prompt_state=ConsolePromptState.LOGIN_USERNAME,
                banner_text=banner,
                prompt_line="Username:",
                detected_vendor="cisco_ios",
                hostname_hint="",
                signals={"dsr": True, "cts": True},
            )

        if scenario == "cisco_password_only":
            banner = "User Access Verification\n\nPassword:"
            return SerialProbeResult(
                port=port,
                baudrate=9600,
                prompt_state=ConsolePromptState.LOGIN_PASSWORD,
                banner_text=banner,
                prompt_line="Password:",
                detected_vendor="cisco_ios",
                hostname_hint="",
                signals={"dsr": True, "cts": True},
            )

        if scenario == "cisco_user":
            banner = "\nCisco IOS Software, C2960S Software (C2960S-UNIVERSALK9-M)\nSW-2960S-POE>"
            return SerialProbeResult(
                port=port,
                baudrate=9600,
                prompt_state=ConsolePromptState.USER_EXEC,
                banner_text=banner,
                prompt_line="SW-2960S-POE>",
                detected_vendor="cisco_ios",
                hostname_hint="SW-2960S-POE",
                signals={"dsr": True, "cts": True},
            )

        if scenario == "tplink_login":
            banner = "TP-LINK JetStream L2 Managed Switch\n\nUser:"
            return SerialProbeResult(
                port=port,
                baudrate=38400,
                prompt_state=ConsolePromptState.LOGIN_USERNAME,
                banner_text=banner,
                prompt_line="User:",
                detected_vendor="tplink_jetstream",
                hostname_hint="",
                signals={"dsr": True, "cts": True},
            )

        if scenario == "hpe_aruba":
            banner = "ArubaOS-Switch 2930F\nARUBA-2930F-FL1#"
            return SerialProbeResult(
                port=port,
                baudrate=9600,
                prompt_state=ConsolePromptState.PRIV_EXEC,
                banner_text=banner,
                prompt_line="ARUBA-2930F-FL1#",
                detected_vendor="hp_procurve",
                hostname_hint="ARUBA-2930F-FL1",
                signals={"dsr": True, "cts": True},
            )

        if scenario == "hpe_cx":
            banner = "ArubaOS-CX FL.10.10\nCX-6200F-CORE#"
            return SerialProbeResult(
                port=port,
                baudrate=115200,
                prompt_state=ConsolePromptState.PRIV_EXEC,
                banner_text=banner,
                prompt_line="CX-6200F-CORE#",
                detected_vendor="aruba_cx",
                hostname_hint="CX-6200F-CORE",
                signals={"dsr": True, "cts": True},
            )

        if scenario == "hpe_comware":
            banner = "HPE Comware Software\n<HPE-5130-LAB>"
            return SerialProbeResult(
                port=port,
                baudrate=9600,
                prompt_state=ConsolePromptState.USER_EXEC,
                banner_text=banner,
                prompt_line="<HPE-5130-LAB>",
                detected_vendor="hpe_comware",
                hostname_hint="HPE-5130-LAB",
                signals={"dsr": True, "cts": True},
            )

        # Default scenario: Catalyst 2960-S PoE 10G in privileged mode
        banner = (
            "Cisco Catalyst 2960-S Series PoE 10G\n"
            "con0 is now available\n\n"
            "SW-2960S-POE#"
        )
        return SerialProbeResult(
            port=port,
            baudrate=9600,
            prompt_state=ConsolePromptState.PRIV_EXEC,
            banner_text=banner,
            prompt_line="SW-2960S-POE#",
            detected_vendor="cisco_ios",
            hostname_hint="SW-2960S-POE",
            signals={"dsr": True, "cts": True},
        )

    def probe_port(
        self,
        port: SerialPortInfo,
        baudrates: Optional[Sequence[int]] = None,
        progress_cb: Optional[Callable[[str, float], None]] = None,
    ) -> SerialProbeResult:
        """
        Runs Phase 1 on a specific port: tests each baudrate in order by sending
        only CR (no commands or passwords) until legible ASCII text is received.
        """
        rates = tuple(baudrates) if baudrates else self.baudrates
        if not rates:
            rates = DEFAULT_BAUDRATES

        if self.is_mock_mode() and self._serial_factory is None:
            return self._mock_probe_result(port, rates, progress_cb=progress_cb)

        last_error: Optional[str] = None
        last_signals: Dict[str, bool] = {}

        for idx, baud in enumerate(rates):
            if progress_cb:
                pct = 0.12 + (0.18 * idx / max(1, len(rates)))
                progress_cb(f"Trying {baud} bps", pct)

            ser = None
            try:
                ser = self._open_serial(port.device, baud)
                last_signals = self._read_signals(ser)

                try:
                    if hasattr(ser, "reset_input_buffer"):
                        ser.reset_input_buffer()
                    if hasattr(ser, "reset_output_buffer"):
                        ser.reset_output_buffer()
                except (OSError, SerialException):
                    pass

                # Send a plain CR (\r) to passively wake the console (standard Cisco/IOS).
                # If the console is stuck (e.g. frozen on 'Translating "..."' DNS lookup),
                # on the 3rd attempt send Ctrl+Shift+6 (\x1e) + \r to abort without sending commands.
                raw_acc = b""
                saw_garbled = False
                for attempt in range(3):
                    if attempt == 2:
                        if saw_garbled:
                            # Corrupted bytes confirm wrong baudrate: switch speed immediately
                            break
                        ser.write(b"\x1e\r")
                    else:
                        ser.write(b"\r")
                    if hasattr(ser, "flush"):
                        ser.flush()
                    chunk = self._read_available(ser, wait_s=self.read_timeout_s)
                    raw_acc += chunk
                    if is_legible_ascii(raw_acc):
                        break
                    if raw_acc.strip(b"\x00\r\n "):
                        saw_garbled = True
                        if attempt >= 1:
                            break
                    if self._serial_factory is None:
                        time.sleep(0.25)

                if not is_legible_ascii(raw_acc):
                    # On native Cisco USB consoles (05a6:0009), if 9600 returned not even
                    # binary noise, the switch is likely still booting; avoid injecting frames
                    # at 115200/38400 that could trigger an IOS DNS lookup.
                    if port.vid == 0x05A6 and baud == 9600 and not saw_garbled:
                        last_error = "No response on Cisco console (9600 bps). Verify switch finished booting."
                        break
                    continue

                text = clean_console_text(raw_acc)
                state, prompt_line = classify_prompt_state(text)
                handled_dialog = False

                # If console was stuck in DNS lookup ('Translating "..."'), abort with Ctrl+Shift+6
                if state == ConsolePromptState.UNKNOWN_PROMPT and _TRANSLATING_RE.search(text):
                    ser.write(b"\x1e\r")
                    if hasattr(ser, "flush"):
                        ser.flush()
                    extra_abort = self._read_available(ser, wait_s=self.read_timeout_s + 0.5)
                    if is_legible_ascii(extra_abort):
                        text = f"{text}\n{clean_console_text(extra_abort)}".strip()
                        state, prompt_line = classify_prompt_state(text)

                # If text arrived without a recognized prompt (e.g. long banner or boot tail),
                # send one more CR to reveal the active prompt
                if state == ConsolePromptState.UNKNOWN_PROMPT:
                    ser.write(b"\r")
                    if hasattr(ser, "flush"):
                        ser.flush()
                    extra_prompt = self._read_available(ser, wait_s=self.read_timeout_s + 0.4)
                    if is_legible_ascii(extra_prompt):
                        text = f"{text}\n{clean_console_text(extra_prompt)}".strip()
                        state, prompt_line = classify_prompt_state(text)

                # If prompted with "Press RETURN to get started", pause briefly and send plain CR
                if state == ConsolePromptState.PRESS_RETURN:
                    if self._serial_factory is None:
                        time.sleep(0.35)
                    ser.write(b"\r")
                    if hasattr(ser, "flush"):
                        ser.flush()
                    extra = self._read_available(
                        ser,
                        wait_s=self.read_timeout_s + 0.6,
                        max_total_s=3.2,
                    )
                    if is_legible_ascii(extra):
                        text = f"{text}\n{clean_console_text(extra)}".strip()
                        state, prompt_line = classify_prompt_state(text)

                # If the factory setup wizard appears ([yes/no]), decline with 'no'
                if state == ConsolePromptState.INITIAL_CONFIG_DIALOG:
                    ser.write(b"no\r")
                    if hasattr(ser, "flush"):
                        ser.flush()
                    handled_dialog = True
                    extra = self._read_available(ser, wait_s=self.read_timeout_s + 0.8)
                    if is_legible_ascii(extra):
                        text = f"{text}\n{clean_console_text(extra)}".strip()
                        state, prompt_line = classify_prompt_state(text)
                        if state == ConsolePromptState.PRESS_RETURN:
                            ser.write(b"\r")
                            extra2 = self._read_available(ser, wait_s=self.read_timeout_s)
                            if is_legible_ascii(extra2):
                                text = f"{text}\n{clean_console_text(extra2)}".strip()
                                state, prompt_line = classify_prompt_state(text)

                vendor = detect_vendor_passive(text, prompt_line)
                if vendor is None:
                    # Passive hint from USB descriptor (e.g. "Cisco USB Console" on Mini-B)
                    usb_meta = f"{port.manufacturer} {port.description}".strip()
                    if usb_meta:
                        vendor = detect_vendor_passive(usb_meta, "")
                hostname_hint = extract_hostname_hint(prompt_line)

                logger.info(
                    f"Console detected on {port.device} @ {baud} bps "
                    f"(state={state.value}, vendor={vendor or 'unknown'}, host={hostname_hint or 'N/A'})"
                )

                return SerialProbeResult(
                    port=port,
                    baudrate=baud,
                    prompt_state=state,
                    banner_text=text.strip(),
                    prompt_line=prompt_line,
                    detected_vendor=vendor,
                    hostname_hint=hostname_hint,
                    signals=last_signals,
                    handled_initial_dialog=handled_dialog,
                )

            except PermissionError:
                last_error = f"Permission denied on {port.device}"
                logger.error(f"Permission denied opening {port.device}")
                break
            except (OSError, SerialException, RuntimeError) as ex:
                last_error = str(ex)
                logger.warning(f"Error probing {port.device} at {baud} bps: {ex}")
            finally:
                if ser is not None:
                    try:
                        ser.close()
                    except (OSError, SerialException):
                        pass

        return SerialProbeResult(
            port=port,
            baudrate=rates[0],
            prompt_state=ConsolePromptState.NO_RESPONSE,
            signals=last_signals,
            error=last_error or "No response on serial console.",
        )

    def auto_probe(
        self,
        baudrates: Optional[Sequence[int]] = None,
        progress_cb: Optional[Callable[[str, float], None]] = None,
    ) -> SerialProbeResult:
        """
        Discovers available serial ports and runs passive detection on each
        in priority order until a responsive switch is found.
        """
        if progress_cb:
            progress_cb("Finding serial...", 0.08)

        ports = self.list_console_ports()
        if not ports:
            return SerialProbeResult(
                port=None,
                prompt_state=ConsolePromptState.NO_RESPONSE,
                error="No USB console cable detected (/dev/ttyUSB* or /dev/ttyACM*).",
            )

        last_result: Optional[SerialProbeResult] = None
        for port in ports:
            res = self.probe_port(port, baudrates=baudrates, progress_cb=progress_cb)
            if res.is_responsive:
                return res
            last_result = res

        return last_result or SerialProbeResult(
            port=ports[0],
            prompt_state=ConsolePromptState.NO_RESPONSE,
            error="Switch did not respond at any tested baudrate.",
        )
