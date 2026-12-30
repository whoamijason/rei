"""
REI - Base Contract for PC Endpoint HID Diagnostics (plugins/endpoints/base.py)

Centralizes the canonical diagnostic categories for Windows and Linux hosts,
their OLED menu/report/timeout metadata, backward-compatible normalization,
and the common HID plugin orchestration (hardware readiness check, watermark
race guard, OLED metric construction, and result packaging).
"""

from __future__ import annotations

from abc import abstractmethod
from dataclasses import dataclass
from enum import Enum
import json
import logging
import time
from typing import Any, Callable, Dict, Final, List, Optional, Tuple, Union

from core.ducky import DuckyInjector
from core.errors import format_oled_error
from core.interfaces import (
    DiagnosticMetric,
    DiagnosticResult,
    DiagnosticStatus,
    IDiagnosticPlugin,
    Severity,
)

logger = logging.getLogger("REI.Plugins.Endpoints.Base")

DEFAULT_ENDPOINT_TIMEOUT_S: Final[float] = 25.0
EXTENDED_ENDPOINT_TIMEOUT_S: Final[float] = 30.0

_SEVERITY_ORDER: Final[Dict[Severity, int]] = {
    Severity.INFO: 0,
    Severity.OK: 1,
    Severity.WARNING: 2,
    Severity.CRITICAL: 3,
}


class EndpointCategory(str, Enum):
    """Canonical non-destructive diagnostic categories for Windows and Linux endpoints."""

    GENERAL = "GENERAL"
    RED = "RED"
    RENDIMIENTO = "RENDIMIENTO"
    ESTABILIDAD = "ESTABILIDAD"
    HARDWARE = "HARDWARE"
    ALMACENAMIENTO = "ALMACENAMIENTO"
    PERIFERICOS = "PERIFERICOS"
    DOMINIO = "DOMINIO"
    MALWARE = "MALWARE"


@dataclass(frozen=True)
class EndpointCategorySpec:
    """Immutable specification for an endpoint diagnostic category."""

    category: EndpointCategory
    menu_title: str
    report_label: str
    icon_name: str
    audit_key: Optional[str]
    default_timeout_s: float = DEFAULT_ENDPOINT_TIMEOUT_S


# Canonical OLED menu order: PC ENDPOINTS -> HOST -> KEYBOARD -> ISSUE TYPE (9 cards).
ENDPOINT_CATEGORY_SPECS: Final[Tuple[EndpointCategorySpec, ...]] = (
    EndpointCategorySpec(
        category=EndpointCategory.GENERAL,
        menu_title="GENERAL ANALYSIS",
        report_label="General analysis",
        icon_name="GENERAL",
        audit_key=None,
        default_timeout_s=DEFAULT_ENDPOINT_TIMEOUT_S,
    ),
    EndpointCategorySpec(
        category=EndpointCategory.RED,
        menu_title="NETWORK / CONN.",
        report_label="Network diagnostics",
        icon_name="NETWORK",
        audit_key="osi_network",
        default_timeout_s=DEFAULT_ENDPOINT_TIMEOUT_S,
    ),
    EndpointCategorySpec(
        category=EndpointCategory.RENDIMIENTO,
        menu_title="PERFORMANCE",
        report_label="Performance & resources",
        icon_name="PERFORMANCE",
        audit_key="performance_audit",
        default_timeout_s=DEFAULT_ENDPOINT_TIMEOUT_S,
    ),
    EndpointCategorySpec(
        category=EndpointCategory.ESTABILIDAD,
        menu_title="STABILITY / FAULTS",
        report_label="Stability & faults",
        icon_name="STABILITY",
        audit_key="stability_audit",
        default_timeout_s=EXTENDED_ENDPOINT_TIMEOUT_S,
    ),
    EndpointCategorySpec(
        category=EndpointCategory.HARDWARE,
        menu_title="HARDWARE AUDIT",
        report_label="Hardware audit",
        icon_name="HARDWARE",
        audit_key="hardware_audit",
        default_timeout_s=DEFAULT_ENDPOINT_TIMEOUT_S,
    ),
    EndpointCategorySpec(
        category=EndpointCategory.ALMACENAMIENTO,
        menu_title="STORAGE",
        report_label="Storage & disk",
        icon_name="STORAGE",
        audit_key="storage_audit",
        default_timeout_s=EXTENDED_ENDPOINT_TIMEOUT_S,
    ),
    EndpointCategorySpec(
        category=EndpointCategory.PERIFERICOS,
        menu_title="PERIPHERALS",
        report_label="Peripherals & printing",
        icon_name="PERIPHERALS",
        audit_key="peripherals_audit",
        default_timeout_s=DEFAULT_ENDPOINT_TIMEOUT_S,
    ),
    EndpointCategorySpec(
        category=EndpointCategory.DOMINIO,
        menu_title="DOMAIN & SESSION",
        report_label="Domain & session",
        icon_name="DOMAIN",
        audit_key="domain_audit",
        default_timeout_s=DEFAULT_ENDPOINT_TIMEOUT_S,
    ),
    EndpointCategorySpec(
        category=EndpointCategory.MALWARE,
        menu_title="MALWARE ANALYSIS",
        report_label="Security & threats",
        icon_name="MALWARE",
        audit_key="malware_audit",
        default_timeout_s=DEFAULT_ENDPOINT_TIMEOUT_S,
    ),
)

_SPECS_BY_CATEGORY: Final[Dict[EndpointCategory, EndpointCategorySpec]] = {
    spec.category: spec for spec in ENDPOINT_CATEGORY_SPECS
}

# Tuple (canonical_token, oled_title, oled_icon) consumed by main.py::_build_menu_hierarchy().
ENDPOINT_MENU_CATEGORIES: Final[Tuple[Tuple[str, str, str], ...]] = tuple(
    (spec.category.value, spec.menu_title, spec.icon_name)
    for spec in ENDPOINT_CATEGORY_SPECS
)

# Structured endpoint audit keys stored in StoredReport and forwarded to AI analysis.
ENDPOINT_AUDIT_KEYS: Final[Tuple[str, ...]] = (
    "hardware",
    "osi_network",
    "hardware_audit",
    "malware_audit",
    "performance_audit",
    "stability_audit",
    "storage_audit",
    "peripherals_audit",
    "domain_audit",
)

_EXACT_CATEGORY_ALIASES: Final[Dict[str, EndpointCategory]] = {
    "GENERAL": EndpointCategory.GENERAL,
    "GENERAL ANALYSIS": EndpointCategory.GENERAL,
    "ANALISIS GENERAL": EndpointCategory.GENERAL,
    "COMPLETO": EndpointCategory.GENERAL,
    "ANALISIS COMPLETO": EndpointCategory.GENERAL,
    "RED": EndpointCategory.RED,
    "RED / CONEXION": EndpointCategory.RED,
    "NETWORK": EndpointCategory.RED,
    "NETWORK / CONN.": EndpointCategory.RED,
    "RENDIMIENTO": EndpointCategory.RENDIMIENTO,
    "PERFORMANCE": EndpointCategory.RENDIMIENTO,
    "ESTABILIDAD": EndpointCategory.ESTABILIDAD,
    "ESTAB. / FALLOS": EndpointCategory.ESTABILIDAD,
    "ESTABILIDAD / FALLOS": EndpointCategory.ESTABILIDAD,
    "STABILITY": EndpointCategory.ESTABILIDAD,
    "STABILITY / FAULTS": EndpointCategory.ESTABILIDAD,
    "HARDWARE": EndpointCategory.HARDWARE,
    "HARDWARE AUDIT": EndpointCategory.HARDWARE,
    "ANALISIS HARDWARE": EndpointCategory.HARDWARE,
    "ALMACENAMIENTO": EndpointCategory.ALMACENAMIENTO,
    "STORAGE": EndpointCategory.ALMACENAMIENTO,
    "DISCO": EndpointCategory.ALMACENAMIENTO,
    "DISK": EndpointCategory.ALMACENAMIENTO,
    "PERIFERICOS": EndpointCategory.PERIFERICOS,
    "PERIPHERALS": EndpointCategory.PERIFERICOS,
    "IMPRESORAS": EndpointCategory.PERIFERICOS,
    "PRINTERS": EndpointCategory.PERIFERICOS,
    "DOMINIO": EndpointCategory.DOMINIO,
    "DOMINIO Y SESION": EndpointCategory.DOMINIO,
    "DOMAIN": EndpointCategory.DOMINIO,
    "DOMAIN & SESSION": EndpointCategory.DOMINIO,
    "MALWARE": EndpointCategory.MALWARE,
    "MALWARE ANALYSIS": EndpointCategory.MALWARE,
    "ANALISIS MALWARE": EndpointCategory.MALWARE,
}


def normalize_endpoint_category(category: Union[str, EndpointCategory, None]) -> EndpointCategory:
    """
    Normalize any menu label, HTTP path slug, or legacy alias to its canonical
    EndpointCategory. Unknown or legacy tokens ('COMPLETO') safely collapse to
    EndpointCategory.GENERAL.
    """
    if isinstance(category, EndpointCategory):
        return category

    raw = str(category or "").upper().strip()
    if not raw:
        return EndpointCategory.GENERAL

    # Basic accent stripping for manual input or legacy URL paths
    cleaned = (
        raw.replace("Á", "A")
        .replace("É", "E")
        .replace("Í", "I")
        .replace("Ó", "O")
        .replace("Ú", "U")
    )

    if cleaned in _EXACT_CATEGORY_ALIASES:
        return _EXACT_CATEGORY_ALIASES[cleaned]

    if any(k in cleaned for k in ("RENDIMIENTO", "PERFORMANCE", "LENTITUD", "LENTO", "SLOW")):
        return EndpointCategory.RENDIMIENTO
    if any(k in cleaned for k in ("ESTAB", "STAB", "FALLO", "FAULT", "CRASH", "BSOD", "REINICIO", "REBOOT")):
        return EndpointCategory.ESTABILIDAD
    if any(k in cleaned for k in ("ALMACENAMIENTO", "STORAGE", "DISCO", "DISK", "ESPACIO", "SPACE", "INODO", "INODE")):
        return EndpointCategory.ALMACENAMIENTO
    if any(k in cleaned for k in ("PERIFERICO", "PERIPHERAL", "IMPRESORA", "PRINTER", "AUDIO", "CAMARA", "CAMERA")):
        return EndpointCategory.PERIFERICOS
    if any(k in cleaned for k in ("DOMINIO", "DOMAIN", "SESION", "SESSION", "ENTRA", "KERBEROS", "NTP", "VPN")):
        return EndpointCategory.DOMINIO
    if any(k in cleaned for k in ("MALWARE", "VIRUS", "AMENAZA", "THREAT", "DFIR")):
        return EndpointCategory.MALWARE
    if any(k in cleaned for k in ("HARDWARE", "BIOS", "SMART", "DIMM")):
        return EndpointCategory.HARDWARE
    if any(k in cleaned for k in ("CONEXION", "CONN", "NETWORK", "WIFI", "DNS", "OSI")) or cleaned.startswith("RED"):
        return EndpointCategory.RED
    return EndpointCategory.GENERAL


def get_category_spec(category: Union[str, EndpointCategory, None]) -> EndpointCategorySpec:
    """Return the immutable specification associated with the given category."""
    return _SPECS_BY_CATEGORY[normalize_endpoint_category(category)]


def get_category_timeout(
    category: Union[str, EndpointCategory, None],
    fallback: float = DEFAULT_ENDPOINT_TIMEOUT_S,
) -> float:
    """Return the recommended timeout in seconds for the given category."""
    spec = get_category_spec(category)
    return spec.default_timeout_s if spec else fallback


def get_category_report_label(category: Union[str, EndpointCategory, None]) -> str:
    """Return the human-readable English label for report headers and HTML views."""
    return get_category_spec(category).report_label


def promote_severity(current: Severity, candidate: Severity) -> Severity:
    """Raise the accumulated severity if candidate represents a more severe state."""
    if _SEVERITY_ORDER.get(candidate, 0) > _SEVERITY_ORDER.get(current, 0):
        return candidate
    return current


def safe_float(value: Any, default: float = 0.0) -> float:
    """Convert an arbitrary value (including strings with '%') to a safe float."""
    if value is None or isinstance(value, bool):
        return default
    try:
        cleaned = str(value).strip().replace("%", "").replace(",", ".")
        return float(cleaned)
    except (ValueError, TypeError):
        return default


def safe_int(value: Any, default: int = 0) -> int:
    """Convert an arbitrary value to an integer without raising exceptions."""
    if value is None or isinstance(value, bool):
        return default
    try:
        return int(float(str(value).strip()))
    except (ValueError, TypeError):
        return default


def as_dict_list(value: Any) -> List[Dict[str, Any]]:
    """Normalize a list (or single PowerShell ConvertTo-Json dict) to a list of dicts."""
    if isinstance(value, dict):
        return [value]
    if isinstance(value, list):
        return [item for item in value if isinstance(item, dict)]
    return []


def as_str_list(value: Any) -> List[str]:
    """Normalize a value or list into a list of non-empty strings."""
    if isinstance(value, str):
        items = [part.strip() for part in value.split(",") if part.strip()]
        return items
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    return []


def extract_report_section(report: Any, key: str, *fallback_keys: str) -> Dict[str, Any]:
    """Extract an audit block from a StoredReport or from report.telemetry."""
    direct = getattr(report, key, None)
    if isinstance(direct, dict) and direct:
        return direct
    telemetry = getattr(report, "telemetry", None)
    if isinstance(telemetry, dict):
        for candidate_key in (key, *fallback_keys):
            candidate = telemetry.get(candidate_key)
            if isinstance(candidate, dict) and candidate:
                return candidate
    return {}


def build_specialized_endpoint_metrics(
    category: EndpointCategory,
    hostname: str,
    audit: Dict[str, Any],
    telemetry: Dict[str, Any],
) -> Tuple[List[DiagnosticMetric], List[str], Severity]:
    """
    Build structured metrics, compact OLED summary (4 lines), and overall severity
    for the 5 specialized categories (RENDIMIENTO, ESTABILIDAD, ALMACENAMIENTO,
    PERIFERICOS, and DOMINIO) uniformly across Windows and Linux.
    """
    metrics: List[DiagnosticMetric] = []
    details: List[str] = [f"Host: {hostname[:14]}"]
    overall = Severity.OK

    if category == EndpointCategory.RENDIMIENTO:
        cpu_pct = safe_float(audit.get("cpu_percent", telemetry.get("cpu_percent")), 0.0)
        ram_pct = safe_float(audit.get("ram_percent", telemetry.get("ram_percent")), 0.0)
        swap_pct = safe_float(audit.get("swap_percent", audit.get("pagefile_percent")), 0.0)
        uptime_h = safe_float(audit.get("uptime_hours"), 0.0)
        load_1m = audit.get("load_1m")
        cores = max(1, safe_int(audit.get("cpu_cores"), 1))
        startup_cnt = safe_int(audit.get("startup_count"), len(as_dict_list(audit.get("startup_items"))))
        oom_cnt = safe_int(audit.get("oom_kills_recent"), 0)
        d_procs = safe_int(audit.get("io_wait_procs"), 0)

        cpu_sev = Severity.CRITICAL if cpu_pct > 90 else (Severity.WARNING if cpu_pct > 75 else Severity.OK)
        ram_sev = Severity.CRITICAL if ram_pct > 90 else (Severity.WARNING if ram_pct > 80 else Severity.OK)
        swap_sev = Severity.CRITICAL if swap_pct > 85 else (Severity.WARNING if swap_pct > 50 else Severity.OK)
        up_sev = Severity.WARNING if uptime_h > 336 else Severity.OK

        for sev in (cpu_sev, ram_sev, swap_sev, up_sev):
            overall = promote_severity(overall, sev)

        metrics.append(DiagnosticMetric(name="CPU", value=f"{cpu_pct:.1f}%", status=cpu_sev))
        metrics.append(DiagnosticMetric(name="RAM", value=f"{ram_pct:.1f}%", status=ram_sev))
        if swap_pct > 0:
            metrics.append(DiagnosticMetric(name="Swap/PageFile", value=f"{swap_pct:.1f}%", status=swap_sev))
        if load_1m is not None:
            load_val = safe_float(load_1m)
            ratio = load_val / float(cores)
            l_sev = Severity.CRITICAL if ratio > 3.0 else (Severity.WARNING if ratio > 1.5 else Severity.OK)
            overall = promote_severity(overall, l_sev)
            metrics.append(DiagnosticMetric(name="Load 1m", value=f"{load_val:.2f} ({cores}C)", status=l_sev))
        metrics.append(DiagnosticMetric(name="Uptime", value=f"{uptime_h:.1f}h", status=up_sev))
        if startup_cnt > 0:
            st_sev = Severity.WARNING if startup_cnt > 12 else Severity.INFO
            overall = promote_severity(overall, st_sev)
            metrics.append(DiagnosticMetric(name="Auto Startup", value=str(startup_cnt), status=st_sev))
        if oom_cnt > 0:
            overall = promote_severity(overall, Severity.CRITICAL)
            metrics.append(DiagnosticMetric(name="OOM Kills", value=str(oom_cnt), status=Severity.CRITICAL))
        if d_procs >= 3:
            overall = promote_severity(overall, Severity.WARNING)
            metrics.append(DiagnosticMetric(name="I/O Blocked (D)", value=str(d_procs), status=Severity.WARNING))

        details.extend([
            f"CPU:{cpu_pct:.0f}% RAM:{ram_pct:.0f}%"[:16],
            f"UP:{uptime_h:.0f}h SWP:{swap_pct:.0f}%"[:16],
            f"STR:{startup_cnt} OOM:{oom_cnt}"[:16],
        ])
        return metrics, details[:4], overall

    if category == EndpointCategory.ESTABILIDAD:
        bsod_cnt = safe_int(audit.get("bsod_count"), len(as_dict_list(audit.get("minidumps"))))
        unexp_cnt = safe_int(audit.get("unexpected_shutdowns"), 0)
        crash_cnt = len(as_dict_list(audit.get("app_crashes"))) + len(as_dict_list(audit.get("coredumps")))
        drv_err_cnt = len(as_dict_list(audit.get("driver_errors")))
        failed_svcs = as_str_list(audit.get("failed_services")) or as_str_list(audit.get("stopped_auto_services"))
        ro_mounts = as_str_list(audit.get("readonly_mounts"))
        kernel_errs = as_str_list(audit.get("kernel_errors"))
        reboot_req = bool(audit.get("reboot_pending", False))

        if bsod_cnt > 0 or unexp_cnt > 0 or ro_mounts:
            overall = promote_severity(overall, Severity.CRITICAL)
        if crash_cnt > 0 or drv_err_cnt > 0 or failed_svcs or reboot_req or kernel_errs:
            overall = promote_severity(overall, Severity.WARNING)

        metrics.append(DiagnosticMetric(name="BSOD/Shutdowns", value=str(bsod_cnt + unexp_cnt), status=Severity.CRITICAL if (bsod_cnt + unexp_cnt) > 0 else Severity.OK))
        metrics.append(DiagnosticMetric(name="App Crashes", value=str(crash_cnt), status=Severity.WARNING if crash_cnt > 0 else Severity.OK))
        metrics.append(DiagnosticMetric(name="Failed Svcs", value=str(len(failed_svcs)), status=Severity.WARNING if failed_svcs else Severity.OK))
        if drv_err_cnt > 0:
            metrics.append(DiagnosticMetric(name="Driver Errors", value=str(drv_err_cnt), status=Severity.WARNING))
        if ro_mounts:
            metrics.append(DiagnosticMetric(name="Read-Only FS", value=",".join(ro_mounts)[:15], status=Severity.CRITICAL))
        if reboot_req:
            metrics.append(DiagnosticMetric(name="Reboot Pending", value="YES", status=Severity.WARNING))

        details.extend([
            f"BSOD:{bsod_cnt} SHT:{unexp_cnt}"[:16],
            f"APP:{crash_cnt} DRV:{drv_err_cnt}"[:16],
            f"SVC:{len(failed_svcs)} REB:{'YES' if reboot_req else 'NO'}"[:16],
        ])
        return metrics, details[:4], overall

    if category == EndpointCategory.ALMACENAMIENTO:
        vols = as_dict_list(audit.get("volumes"))
        inodes = as_dict_list(audit.get("inodes"))
        heavy_dirs = as_dict_list(audit.get("heavy_folders"))
        disk_errs = as_str_list(audit.get("disk_errors"))
        deleted_open = as_dict_list(audit.get("deleted_open_files"))
        ro_mounts = as_str_list(audit.get("readonly_mounts"))

        worst_use = 0.0
        worst_label = "N/A"
        for v in vols:
            lbl = str(v.get("mount") or v.get("drive") or "Vol")
            if "use_pct" in v and v.get("use_pct") is not None:
                u_pct = safe_float(v.get("use_pct"))
            elif "free_pct" in v and v.get("free_pct") is not None:
                u_pct = max(0.0, 100.0 - safe_float(v.get("free_pct"), 100.0))
            else:
                u_pct = 0.0
            if u_pct >= worst_use:
                worst_use = u_pct
                worst_label = lbl
            v_sev = Severity.CRITICAL if u_pct >= 95 else (Severity.WARNING if u_pct >= 85 else Severity.OK)
            overall = promote_severity(overall, v_sev)
            metrics.append(DiagnosticMetric(name=f"Vol {lbl[:8]}", value=f"{u_pct:.0f}% used", status=v_sev))

        max_inode = 0.0
        for ino in inodes:
            i_pct = safe_float(ino.get("iuse_pct"))
            max_inode = max(max_inode, i_pct)
            if i_pct >= 85:
                i_sev = Severity.CRITICAL if i_pct >= 95 else Severity.WARNING
                overall = promote_severity(overall, i_sev)
                metrics.append(DiagnosticMetric(name=f"Inodes {str(ino.get('mount', '/'))[:6]}", value=f"{i_pct:.0f}%", status=i_sev))

        if disk_errs or ro_mounts:
            overall = promote_severity(overall, Severity.CRITICAL)
            metrics.append(DiagnosticMetric(name="Disk/FS Errors", value=str(len(disk_errs) + len(ro_mounts)), status=Severity.CRITICAL))
        if deleted_open:
            overall = promote_severity(overall, Severity.WARNING)
            metrics.append(DiagnosticMetric(name="Deleted Open", value=str(len(deleted_open)), status=Severity.WARNING))

        details.extend([
            f"Max:{worst_label[:6]} {worst_use:.0f}%"[:16],
            f"Vol:{len(vols)} Top:{len(heavy_dirs)}"[:16],
            f"Err:{len(disk_errs)} Ino:{max_inode:.0f}%"[:16],
        ])
        return metrics, details[:4], overall

    if category == EndpointCategory.PERIFERICOS:
        spooler_ok = audit.get("spooler_running")
        printers = as_dict_list(audit.get("printers"))
        stuck_jobs = as_dict_list(audit.get("print_jobs"))
        pnp_errors = as_dict_list(audit.get("pnp_errors"))
        usb_devices = as_dict_list(audit.get("usb_devices"))
        audio_devs = as_str_list(audit.get("audio_devices"))
        cameras = as_str_list(audit.get("cameras"))
        displays = as_str_list(audit.get("displays"))

        if spooler_ok is False and printers:
            overall = promote_severity(overall, Severity.CRITICAL)
            metrics.append(DiagnosticMetric(name="Print Service", value="STOPPED", status=Severity.CRITICAL))
        elif spooler_ok is not None:
            metrics.append(DiagnosticMetric(name="Print Service", value="ACTIVE" if spooler_ok else "INACTIVE", status=Severity.OK if spooler_ok else Severity.INFO))

        err_printers = [
            p for p in printers
            if any(tok in str(p.get("status", "")).lower() for tok in ("error", "offline", "jam", "paper", "stopped", "disabled"))
        ]
        if err_printers or stuck_jobs:
            overall = promote_severity(overall, Severity.WARNING)
        metrics.append(DiagnosticMetric(name="Printers", value=f"{len(printers)} ({len(err_printers)} err)", status=Severity.WARNING if err_printers else Severity.OK))
        if stuck_jobs:
            metrics.append(DiagnosticMetric(name="Print Queue", value=f"{len(stuck_jobs)} jobs", status=Severity.WARNING))

        if pnp_errors:
            overall = promote_severity(overall, Severity.WARNING)
            metrics.append(DiagnosticMetric(name="PnP/USB Errors", value=str(len(pnp_errors)), status=Severity.WARNING))
        metrics.append(DiagnosticMetric(name="USB / Audio", value=f"{len(usb_devices)} USB / {len(audio_devs)} Aud", status=Severity.INFO))
        if cameras or displays:
            metrics.append(DiagnosticMetric(name="Cam / Displays", value=f"{len(cameras)} Cam / {len(displays)} Mon", status=Severity.INFO))

        details.extend([
            f"PRN:{len(printers)} Q:{len(stuck_jobs)}"[:16],
            f"USB:{len(usb_devices)} ERR:{len(pnp_errors)}"[:16],
            f"AUD:{len(audio_devs)} CAM:{len(cameras)}"[:16],
        ])
        return metrics, details[:4], overall

    if category == EndpointCategory.DOMINIO:
        identity = audit.get("identity", {}) if isinstance(audit.get("identity"), dict) else {}
        directory = audit.get("directory", {}) if isinstance(audit.get("directory"), dict) else {}
        time_sync = audit.get("time_sync", {}) if isinstance(audit.get("time_sync"), dict) else {}
        proxy = audit.get("proxy", {}) if isinstance(audit.get("proxy"), dict) else {}
        drives = as_dict_list(audit.get("mapped_drives"))
        vpns = as_dict_list(audit.get("vpn_connections"))
        certs = as_dict_list(audit.get("expiring_certs"))

        temp_profile = bool(identity.get("temp_profile", False))
        domain_joined = bool(directory.get("domain_joined", False))
        entra_joined = bool(directory.get("entra_joined", False))
        domain_name = str(directory.get("domain_name") or "Workgroup")
        ntp_synced = time_sync.get("synchronized")
        offset_s = abs(safe_float(time_sync.get("offset_seconds"), 0.0))
        sssd_ok = directory.get("directory_service_ok")

        if temp_profile:
            overall = promote_severity(overall, Severity.CRITICAL)
            metrics.append(DiagnosticMetric(name="User Profile", value="TEMPORARY", status=Severity.CRITICAL))
        else:
            user_str = str(identity.get("username") or "User")[:14]
            metrics.append(DiagnosticMetric(name="Session", value=user_str, status=Severity.INFO))

        dom_label = domain_name[:12]
        if entra_joined and domain_joined:
            dom_label = f"Hybrid:{domain_name[:7]}"
        elif entra_joined:
            dom_label = "Entra ID"
        metrics.append(DiagnosticMetric(name="Domain", value=dom_label, status=Severity.INFO))

        if domain_joined and sssd_ok is False:
            overall = promote_severity(overall, Severity.CRITICAL)
            metrics.append(DiagnosticMetric(name="Domain Service", value="DOWN", status=Severity.CRITICAL))

        if ntp_synced is False or offset_s > 300:
            ntp_sev = Severity.CRITICAL if domain_joined else Severity.WARNING
            overall = promote_severity(overall, ntp_sev)
            metrics.append(DiagnosticMetric(name="NTP Clock", value=f"DRIFT ({offset_s:.0f}s)" if offset_s > 0 else "UNSYNCED", status=ntp_sev))
        elif ntp_synced is True:
            metrics.append(DiagnosticMetric(name="NTP Clock", value="Synced", status=Severity.OK))

        disconnected_drives = [d for d in drives if d.get("accessible") is False]
        if disconnected_drives:
            overall = promote_severity(overall, Severity.WARNING)
            metrics.append(DiagnosticMetric(name="Net Drives", value=f"{len(disconnected_drives)}/{len(drives)} down", status=Severity.WARNING))
        elif drives:
            metrics.append(DiagnosticMetric(name="Net Drives", value=f"{len(drives)} OK", status=Severity.OK))

        if certs:
            overall = promote_severity(overall, Severity.WARNING)
            metrics.append(DiagnosticMetric(name="Expiring Certs", value=str(len(certs)), status=Severity.WARNING))
        if proxy.get("enabled"):
            metrics.append(DiagnosticMetric(name="Proxy", value=str(proxy.get("server") or "Active")[:15], status=Severity.INFO))
        if vpns:
            metrics.append(DiagnosticMetric(name="VPN", value=f"{len(vpns)} conf.", status=Severity.INFO))

        details.extend([
            f"Dom:{domain_name[:11]}"[:16],
            f"NTP:{'OK' if ntp_synced else 'WARN'} PRF:{'TMP' if temp_profile else 'OK'}"[:16],
            f"NET:{len(drives)} VPN:{len(vpns)} CRT:{len(certs)}"[:16],
        ])
        return metrics, details[:4], overall

    return metrics, details[:4], overall


class BaseEndpointHIDPlugin(IDiagnosticPlugin):
    """
    Decoupled base class centralizing the common flow for Windows and Linux USB HID
    plugins, avoiding duplication in hardware checks, anti-race watermark handling,
    per-category timeouts, and result packaging.
    """

    _os_key: str = "ENDPOINT"
    _os_label: str = "Endpoint"
    _name_prefix: str = "HOST"
    _network_hint: str = "Check USB cable and network"

    def __init__(
        self,
        category: str = "GENERAL ANALYSIS",
        keyboard_layout: str = "es",
        server_url: str = "http://10.0.0.1:8000",
        timeout_seconds: Optional[float] = None,
        injector: Optional[DuckyInjector] = None,
        web_server: Optional[Any] = None,
    ):
        self._category = str(category or "GENERAL ANALYSIS").upper()
        self._layout = str(keyboard_layout or "es").lower()
        self._server_url = server_url
        self._custom_timeout: Optional[float] = timeout_seconds
        self._timeout_seconds: float = (
            timeout_seconds
            if timeout_seconds is not None
            else get_category_timeout(self._category)
        )
        self._injector = injector or DuckyInjector()
        self._web_server = web_server

    @property
    def name(self) -> str:
        """Preserve the view routing format expected by main.py."""
        return f"{self._name_prefix} {self._category[:12]} ({self._layout.upper()})"

    @property
    def category(self) -> str:
        return "ENDPOINTS"

    @property
    def canonical_category(self) -> EndpointCategory:
        """Return the active canonical category token for this plugin."""
        return normalize_endpoint_category(self._category)

    @property
    def effective_timeout_seconds(self) -> float:
        """Return the active timeout (explicit or per-category default)."""
        if self._custom_timeout is not None:
            return self._custom_timeout
        return get_category_timeout(self._category)

    def set_context(self, category: str, layout: str, web_server: Optional[Any] = None) -> None:
        """Dynamically update category, keyboard layout, and web server reference."""
        self._category = str(category or "GENERAL ANALYSIS").upper()
        self._layout = str(layout or "es").lower()
        if self._custom_timeout is None:
            self._timeout_seconds = get_category_timeout(self._category)
        if web_server:
            self._web_server = web_server
            if hasattr(web_server, "base_url") and web_server.base_url:
                self._server_url = web_server.base_url

    @abstractmethod
    def _build_stager_payload(self, category: EndpointCategory) -> str:
        """Build the micro-stager command to be typed over HID."""

    @abstractmethod
    def _inject_stager(self, payload_cmd: str) -> None:
        """Execute target-OS-specific keyboard shortcuts to launch the stager."""

    @abstractmethod
    def _build_dry_run_payload(self, category: EndpointCategory) -> Dict[str, Any]:
        """Build a realistic simulated report matching the requested category."""

    @abstractmethod
    def _extract_legacy_category_metrics(
        self,
        category: EndpointCategory,
        report: Any,
        hw_data: Dict[str, Any],
        osi_data: Dict[str, Any],
        hw_audit: Dict[str, Any],
        malware_audit: Dict[str, Any],
        telemetry: Dict[str, Any],
        metrics: List[DiagnosticMetric],
        details: List[str],
    ) -> Tuple[List[DiagnosticMetric], List[str], Severity]:
        """Process OLED metrics for GENERAL, RED, HARDWARE, and MALWARE."""

    def _store_dry_run_report(self, category: EndpointCategory) -> Any:
        """Store a simulated report in REIWebServer when REI_DRY_RUN=1."""
        data = self._build_dry_run_payload(category)
        hostname = str(data.get("hostname") or f"{self._os_key.lower()}-mock")
        telemetry = data.get("telemetry", {})
        kwargs_audits = {k: data.get(k) for k in ENDPOINT_AUDIT_KEYS if data.get(k)}

        if self._web_server:
            rep_id = self._web_server.store_local_report(
                os_type=self._os_key,
                category=category.value,
                hostname=hostname,
                telemetry=telemetry,
                **kwargs_audits,
            )
        else:
            rep_id = f"mock-{self._os_key.lower()}"

        attrs: Dict[str, Any] = {
            "report_id": rep_id,
            "hostname": hostname,
            "os_type": self._os_key,
            "category": category.value,
            "telemetry": telemetry,
            "overall_status": "OK",
            "ai_analysis": None,
        }
        for key in ENDPOINT_AUDIT_KEYS:
            attrs[key] = data.get(key) or {}
        return type("StoredReportMock", (), attrs)()

    def run(self, progress_callback: Optional[Callable[[str, float], None]] = None, **kwargs: Any) -> DiagnosticResult:
        """Run the full cycle: HID check -> injection -> HTTP wait -> result packaging."""
        progress_cb = progress_callback or kwargs.get("progress_callback")
        start_time = time.monotonic()
        cat_enum = self.canonical_category
        cat_spec = get_category_spec(cat_enum)

        # Step 0: Verify USB gadget hardware readiness
        is_ready, not_ready_details = self._injector.check_ready()
        if not is_ready:
            return DiagnosticResult(
                plugin_name=self.name,
                target_identifier=f"{self._os_label} ({self._layout.upper()})",
                status=DiagnosticStatus.FAILED,
                overall_status=Severity.WARNING,
                summary=not_ready_details[0] if not_ready_details else "USB not ready",
                details=not_ready_details,
            )

        # Step 1: Generate micro-stager
        if progress_cb:
            progress_cb("Generating payload...", 0.1)

        payload_cmd = self._build_stager_payload(cat_enum)

        # Capture watermark before typing to prevent race conditions
        watermark = self._web_server.get_report_watermark() if self._web_server else 0

        # Step 2: USB HID injection
        if progress_cb:
            progress_cb("Injecting HID...", 0.3)

        try:
            self._inject_stager(payload_cmd)
        except Exception as inj_ex:
            logger.error(f"HID injection failed ({self._os_key}): {inj_ex}")
            if not self._injector.dry_run:
                err_str = str(inj_ex).lower()
                if "timeout" in err_str or "not responding" in err_str or "no responde" in err_str:
                    details = ["Host rejects HID", "Check data cable", "Use USB port (not PWR)"]
                    summary = "USB HID timeout"
                elif "disconnected" in err_str or "desconectado" in err_str:
                    details = ["Cable disconnected", "Plug USB into PC", "Use data cable"]
                    summary = "USB disconnected"
                else:
                    formatted = format_oled_error(inj_ex, context="HID", fallback_title="INJECTION FAILED")
                    details = formatted.lines
                    summary = formatted.title

                return DiagnosticResult(
                    plugin_name=self.name,
                    target_identifier=f"{self._os_label} ({self._layout.upper()})",
                    status=DiagnosticStatus.FAILED,
                    overall_status=Severity.CRITICAL,
                    summary=summary,
                    details=details,
                )

        # Step 3: Wait for HTTP telemetry
        if progress_cb:
            progress_cb("Waiting telemetry...", 0.6)

        report = None
        if self._web_server:
            wait_s = min(self.effective_timeout_seconds, 0.2) if self._injector.dry_run else self.effective_timeout_seconds
            report = self._web_server.wait_for_report(
                watermark=watermark,
                timeout_seconds=wait_s,
            )

        if not report and self._injector.dry_run:
            if progress_cb:
                progress_cb("Simulating report...", 0.85)
            time.sleep(0.15)
            report = self._store_dry_run_report(cat_enum)

        if not report:
            return DiagnosticResult(
                plugin_name=self.name,
                target_identifier=f"{self._os_label} ({self._layout.upper()})",
                status=DiagnosticStatus.FAILED,
                overall_status=Severity.WARNING,
                summary="Timeout waiting report",
                details=["No HTTP POST received", self._network_hint],
            )

        # Step 4: Process metrics and severity
        if progress_cb:
            progress_cb("Processing metrics...", 0.95)

        hostname = str(getattr(report, "hostname", self._os_label))
        t_data = getattr(report, "telemetry", {})
        if not isinstance(t_data, dict):
            t_data = {}

        hw_data = extract_report_section(report, "hardware")
        osi_data = extract_report_section(report, "osi_network", "osi")
        hw_audit = extract_report_section(report, "hardware_audit")
        malware_audit = extract_report_section(report, "malware_audit")

        metrics: List[DiagnosticMetric] = []
        details: List[str] = [
            f"Host: {hostname[:14]}",
            f"Cat:  {cat_spec.menu_title[:14]}",
        ]

        if hw_data:
            mfr = hw_data.get("manufacturer") or ""
            model = hw_data.get("model") or "PC"
            hw_str = f"{mfr} {model}".strip()[:18]
            if hw_str:
                metrics.append(DiagnosticMetric(name="Host", value=hw_str, status=Severity.INFO))
                details.append(f"Dev:  {hw_str[:14]}")

        if cat_spec.audit_key in (
            "performance_audit",
            "stability_audit",
            "storage_audit",
            "peripherals_audit",
            "domain_audit",
        ):
            specialized_audit = extract_report_section(report, cat_spec.audit_key)
            spec_metrics, spec_details, overall_severity = build_specialized_endpoint_metrics(
                category=cat_enum,
                hostname=hostname,
                audit=specialized_audit,
                telemetry=t_data,
            )
            metrics.extend(spec_metrics)
            details = spec_details
        else:
            metrics, details, overall_severity = self._extract_legacy_category_metrics(
                category=cat_enum,
                report=report,
                hw_data=hw_data,
                osi_data=osi_data,
                hw_audit=hw_audit,
                malware_audit=malware_audit,
                telemetry=t_data,
                metrics=metrics,
                details=details,
            )

        elapsed_ms = int((time.monotonic() - start_time) * 1000)

        return DiagnosticResult(
            plugin_name=self.name,
            target_identifier=f"{self._os_label} ({hostname})",
            execution_time_ms=elapsed_ms,
            status=DiagnosticStatus.SUCCESS,
            overall_status=overall_severity,
            summary=(
                f"{cat_spec.menu_title} diagnostic OK"
                if overall_severity != Severity.CRITICAL
                else f"{cat_spec.menu_title} diagnostic ALERTS"
            ),
            details=details[:4],
            metrics=metrics,
            raw_output=json.dumps(t_data, ensure_ascii=False),
            metadata={
                "device_kind": "ENDPOINT",
                "report_id": getattr(report, "report_id", "latest"),
                "os_type": self._os_key,
                "category": cat_enum.value,
                "category_label": cat_spec.menu_title,
                "hostname": hostname,
            },
        )

