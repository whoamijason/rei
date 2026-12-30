"""
REI - Results Portal HTML Renderer (core/report_renderer.py)
Generates technical reports optimized for mobile and desktop with zero external
dependencies (100% functional on isolated local networks), featuring inline
vector SVG iconography, light/dark theme switching, and print stylesheet.
"""

from __future__ import annotations

import datetime
import html
import json
from typing import Any, Dict, List, Optional, Tuple


_MONTHS_EN: Tuple[str, ...] = (
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "May",
    "Jun",
    "Jul",
    "Aug",
    "Sep",
    "Oct",
    "Nov",
    "Dec",
)

_SVG_PATHS: Dict[str, str] = {
    "brand": (
        '<rect x="3" y="3" width="18" height="18" rx="4"/>'
        '<path d="M7 12h2.2l1.8-4 2.2 8 1.6-4H17"/>'
    ),
    "check": (
        '<circle cx="12" cy="12" r="9"/>'
        '<path d="m9 12 2 2 4-4"/>'
    ),
    "warn": (
        '<path d="M10.29 3.86 1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/>'
        '<line x1="12" y1="9" x2="12" y2="13"/>'
        '<line x1="12" y1="17" x2="12.01" y2="17"/>'
    ),
    "crit": (
        '<circle cx="12" cy="12" r="9"/>'
        '<line x1="15" y1="9" x2="9" y2="15"/>'
        '<line x1="9" y1="9" x2="15" y2="15"/>'
    ),
    "info": (
        '<circle cx="12" cy="12" r="9"/>'
        '<line x1="12" y1="16" x2="12" y2="12"/>'
        '<line x1="12" y1="8" x2="12.01" y2="8"/>'
    ),
    "diagnosis": (
        '<path d="M3 12h4l2.5-6 4.5 12 2.5-6H21"/>'
    ),
    "layers": (
        '<polygon points="12 2 2 7 12 12 22 7 12 2"/>'
        '<polyline points="2 12 12 17 22 12"/>'
        '<polyline points="2 17 12 22 22 17"/>'
    ),
    "cpu": (
        '<rect x="6" y="6" width="12" height="12" rx="2"/>'
        '<rect x="9.5" y="9.5" width="5" height="5" rx="0.5"/>'
        '<path d="M9 2v4M15 2v4M9 18v4M15 18v4M2 9h4M2 15h4M18 9h4M18 15h4"/>'
    ),
    "memory": (
        '<rect x="3" y="7" width="18" height="10" rx="1.5"/>'
        '<path d="M7 11v2M11 11v2M15 11v2M7 17v2M12 17v2M17 17v2"/>'
    ),
    "drive": (
        '<rect x="3" y="5" width="18" height="14" rx="2"/>'
        '<line x1="3" y1="13" x2="21" y2="13"/>'
        '<circle cx="17" cy="16" r="0.8" fill="currentColor" stroke="none"/>'
        '<line x1="7" y1="16" x2="11" y2="16"/>'
    ),
    "monitor": (
        '<rect x="2" y="3" width="20" height="14" rx="2"/>'
        '<line x1="8" y1="21" x2="16" y2="21"/>'
        '<line x1="12" y1="17" x2="12" y2="21"/>'
    ),
    "battery": (
        '<rect x="2" y="7" width="17" height="10" rx="2"/>'
        '<line x1="22" y1="10.5" x2="22" y2="13.5"/>'
        '<line x1="6" y1="10" x2="6" y2="14"/>'
        '<line x1="10" y1="10" x2="10" y2="14"/>'
    ),
    "thermometer": (
        '<path d="M14 14.76V5a2 2 0 0 0-4 0v9.76a4 4 0 1 0 4 0z"/>'
    ),
    "shield": (
        '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/>'
        '<path d="m9 12 2 2 4-4"/>'
    ),
    "shield-alert": (
        '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/>'
        '<line x1="12" y1="8.5" x2="12" y2="12.5"/>'
        '<line x1="12" y1="16" x2="12.01" y2="16"/>'
    ),
    "wifi": (
        '<path d="M5 12.55a11 11 0 0 1 14.08 0"/>'
        '<path d="M8.53 16.11a6 6 0 0 1 6.95 0"/>'
        '<circle cx="12" cy="19.5" r="0.9" fill="currentColor" stroke="none"/>'
    ),
    "globe": (
        '<circle cx="12" cy="12" r="9"/>'
        '<line x1="3" y1="12" x2="21" y2="12"/>'
        '<path d="M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18"/>'
    ),
    "terminal": (
        '<polyline points="4 17 10 11 4 5"/>'
        '<line x1="12" y1="19" x2="20" y2="19"/>'
    ),
    "clock": (
        '<circle cx="12" cy="12" r="9"/>'
        '<polyline points="12 7 12 12 15.5 14"/>'
    ),
    "file-code": (
        '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/>'
        '<polyline points="14 2 14 8 20 8"/>'
        '<polyline points="10 13 8 15 10 17"/>'
        '<polyline points="14 13 16 15 14 17"/>'
    ),
    "printer": (
        '<polyline points="6 9 6 2 18 2 18 9"/>'
        '<path d="M6 18H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2"/>'
        '<rect x="6" y="14" width="12" height="8"/>'
    ),
    "copy": (
        '<rect x="9" y="9" width="12" height="12" rx="2"/>'
        '<path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/>'
    ),
    "sun": (
        '<circle cx="12" cy="12" r="4"/>'
        '<path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41"/>'
    ),
    "moon": (
        '<path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/>'
    ),
    "chevron": (
        '<polyline points="6 9 12 15 18 9"/>'
    ),
    "inbox": (
        '<polyline points="22 12 16 12 14 15 10 15 8 12 2 12"/>'
        '<path d="M5.45 5.11 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z"/>'
    ),
    "search-x": (
        '<circle cx="11" cy="11" r="7"/>'
        '<line x1="21" y1="21" x2="16.65" y2="16.65"/>'
        '<line x1="8.5" y1="8.5" x2="13.5" y2="13.5"/>'
        '<line x1="13.5" y1="8.5" x2="8.5" y2="13.5"/>'
    ),
    "arrow-left": (
        '<line x1="19" y1="12" x2="5" y2="12"/>'
        '<polyline points="12 19 5 12 12 5"/>'
    ),
    "gauge": (
        '<path d="M12 14l4-4"/>'
        '<path d="M3.34 19a10 10 0 1 1 17.32 0"/>'
    ),
    "usb": (
        '<circle cx="10" cy="7" r="1"/>'
        '<circle cx="4" cy="20" r="1"/>'
        '<path d="M4.7 19.3 19 5"/>'
        '<path d="m21 3-3 1 2 2Z"/>'
        '<path d="M9.26 7.68 5 12l2 5"/>'
        '<path d="m10 14 5 2 3.5-3.5"/>'
        '<path d="m18 12 1-1 1 1-1 1Z"/>'
    ),
    "users": (
        '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/>'
        '<circle cx="9" cy="7" r="4"/>'
        '<path d="M22 21v-2a4 4 0 0 0-3-3.87"/>'
        '<path d="M16 3.13a4 4 0 0 1 0 7.75"/>'
    ),
}


def svg_icon(name: str, size: int = 16, extra_class: str = "") -> str:
    """Return an inline vector SVG icon with zero external dependencies."""
    paths = _SVG_PATHS.get(name, _SVG_PATHS["info"])
    cls = f' class="icon {extra_class}"' if extra_class else ' class="icon"'
    return (
        f'<svg{cls} width="{size}" height="{size}" viewBox="0 0 24 24" '
        f'fill="none" stroke="currentColor" stroke-width="1.75" '
        f'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
        f"{paths}</svg>"
    )


def _esc(value: Any) -> str:
    """Safely HTML-escape a value."""
    return html.escape(str(value))


def _safe_float(value: Any) -> Optional[float]:
    """Convert a numeric value (or percentage string) to float if possible."""
    if value is None or isinstance(value, bool):
        return None
    try:
        if isinstance(value, str):
            cleaned = value.strip().rstrip("%").replace(",", ".")
            return float(cleaned)
        return float(value)
    except (ValueError, TypeError):
        return None


def _clamp_pct(value: Optional[float]) -> float:
    """Clamp a percentage to the [0.0, 100.0] range."""
    if value is None:
        return 0.0
    return max(0.0, min(100.0, value))


def _format_timestamp(ts: float) -> str:
    """Format a Unix timestamp as a readable English date string."""
    dt = datetime.datetime.fromtimestamp(ts)
    month = _MONTHS_EN[dt.month - 1]
    return f"{dt.day:02d} {month} {dt.year}, {dt.strftime('%H:%M:%S')}"


def _status_meta(raw_status: Any) -> Tuple[str, str, str]:
    """Map raw report status to (css_tone, english_label, icon_name)."""
    token = str(raw_status or "OK").strip().upper()
    if token in ("OK", "PASS", "HEALTHY", "LOW", "BAJO"):
        return ("ok", "Operational", "check")
    if token in ("WARN", "WARNING", "MEDIUM", "MEDIO", "ALERTA"):
        return ("warn", "Attention needed", "warn")
    if token in ("CRIT", "CRITICAL", "CRITICO", "CRÍTICO", "FAIL", "ERROR", "HIGH", "ALTO"):
        return ("crit", "Critical state", "crit")
    return ("info", str(raw_status or "Informational"), "info")


def _format_category(raw_category: str) -> str:
    """Convert a diagnostic category token to a readable natural-case label."""
    mapping = {
        "GENERAL": "General analysis",
        "GENERAL ANALYSIS": "General analysis",
        "ANALISIS GENERAL": "General analysis",
        "COMPLETO": "General analysis",
        "ANALISIS COMPLETO": "General analysis",
        "RED": "Network diagnostics",
        "RED / CONEXION": "Network diagnostics",
        "NETWORK / CONN.": "Network diagnostics",
        "RENDIMIENTO": "Performance & resources",
        "PERFORMANCE": "Performance & resources",
        "ESTABILIDAD": "Stability & faults",
        "ESTAB. / FALLOS": "Stability & faults",
        "STABILITY / FAULTS": "Stability & faults",
        "HARDWARE": "Hardware audit",
        "HARDWARE AUDIT": "Hardware audit",
        "ANALISIS HARDWARE": "Hardware audit",
        "ALMACENAMIENTO": "Storage & disk",
        "STORAGE": "Storage & disk",
        "PERIFERICOS": "Peripherals & printing",
        "PERIPHERALS": "Peripherals & printing",
        "DOMINIO": "Domain & session",
        "DOMINIO Y SESION": "Domain & session",
        "DOMAIN & SESSION": "Domain & session",
        "MALWARE": "Security & threats",
        "MALWARE ANALYSIS": "Security & threats",
        "ANALISIS MALWARE": "Security & threats",
        "GENERAL ISSUES": "General issues",
        "PROBLEMAS GENERALES": "General issues",
        "VLANS_TRUNKS": "VLANs & Trunks",
        "VLANS & TRUNKS": "VLANs & Trunks",
        "VLANS Y TRUNKS": "VLANs & Trunks",
        "MAC_TABLE": "MAC Table & Security",
        "MAC TABLE / SEC.": "MAC Table & Security",
        "TABLA MAC / SEG.": "MAC Table & Security",
        "STP": "Spanning Tree / Loops",
        "LOOPS & STP": "Spanning Tree / Loops",
        "BUCLES Y STP": "Spanning Tree / Loops",
        "INTERFACES": "Ports & Links",
        "PORTS & LINKS": "Ports & Links",
        "PUERTOS Y ENLACES": "Ports & Links",
        "POE": "PoE & Power",
        "POE & POWER": "PoE & Power",
        "POE Y ENERGIA": "PoE & Power",
        "DHCP_L3": "DHCP, ARP & L3",
        "DHCP, ARP & L3": "DHCP, ARP & L3",
        "DHCP, ARP Y L3": "DHCP, ARP & L3",
    }
    key = str(raw_category or "GENERAL").strip().upper()
    return mapping.get(key, key.capitalize())


def _format_os(raw_os: str) -> str:
    """Normalize the OS or switch platform label."""
    key = str(raw_os or "Unknown").strip().upper()
    mapping = {
        "WINDOWS": "Windows",
        "LINUX": "Linux",
        "SWITCH_CISCO_IOS": "Cisco IOS / XE",
        "SWITCH_TPLINK_JETSTREAM": "TP-Link JetStream",
        "SWITCH_HPE_ARUBA_CX": "HPE ArubaOS-CX",
        "SWITCH_HPE_ARUBA_SWITCH": "HPE ArubaOS-Switch",
        "SWITCH_HPE_COMWARE": "HPE Comware",
        "SWITCH_GENERIC": "Serial Switch",
    }
    return mapping.get(key, str(raw_os or "Unknown"))


def _pill(text: str, tone: str = "neutral", icon: Optional[str] = None) -> str:
    """Render a compact status badge with optional icon."""
    ico = svg_icon(icon, 13) if icon else ""
    return f'<span class="pill pill-{tone}">{ico}<span>{_esc(text)}</span></span>'


def _copy_code(value: Any, empty_label: str = "Unavailable") -> str:
    """Display a technical identifier in monospace with a one-click copy button."""
    raw = str(value).strip() if value is not None else ""
    if not raw or raw.upper() in ("N/A", "NONE", "NULL"):
        return f'<span class="muted">{_esc(empty_label)}</span>'
    escaped = _esc(raw)
    return (
        f'<button type="button" class="code-copy" data-copy="{escaped}" '
        f'title="Copy value" aria-label="Copy {escaped}">'
        f'<code>{escaped}</code>'
        f'<span class="copy-glyph">{svg_icon("copy", 13)}</span>'
        f"</button>"
    )


def _meter(pct: Optional[float], tone: str = "brand") -> str:
    """Render a clean horizontal progress meter."""
    width = _clamp_pct(pct)
    return (
        f'<div class="meter" role="progressbar" aria-valuenow="{width:.0f}" '
        f'aria-valuemin="0" aria-valuemax="100">'
        f'<span class="meter-fill meter-{tone}" style="width:{width:.1f}%"></span>'
        f"</div>"
    )


def _kv_row(label: str, value_html: str) -> str:
    """Render a readable key-value row."""
    return (
        '<div class="kv-row">'
        f'<dt class="kv-key">{_esc(label)}</dt>'
        f'<dd class="kv-val">{value_html}</dd>'
        "</div>"
    )


def _extract_section_dict(report: Any, attr_name: str, *telemetry_keys: str) -> Dict[str, Any]:
    """Retrieve a report sub-dict tolerating flat or nested telemetry structures."""
    direct = getattr(report, attr_name, None)
    if isinstance(direct, dict) and direct:
        return direct
    telemetry = getattr(report, "telemetry", None)
    if isinstance(telemetry, dict):
        for key in telemetry_keys:
            candidate = telemetry.get(key)
            if isinstance(candidate, dict) and candidate:
                return candidate
    return {}


def _build_switch_vitals(switch_audit: Dict[str, Any]) -> List[str]:
    """Build up to 4 vital tiles tailored to the switch diagnostic category."""
    tiles: List[str] = []
    category = str(switch_audit.get("category") or "GENERAL").upper()
    ifaces = switch_audit.get("interfaces", {}) if isinstance(switch_audit.get("interfaces"), dict) else {}
    counts = ifaces.get("counts", {}) if isinstance(ifaces.get("counts"), dict) else {}
    err_dis = ifaces.get("err_disabled", []) if isinstance(ifaces.get("err_disabled"), list) else []
    poe = switch_audit.get("poe", {}) if isinstance(switch_audit.get("poe"), dict) else {}
    health = switch_audit.get("health", {}) if isinstance(switch_audit.get("health"), dict) else {}
    cpu = health.get("cpu", {}) if isinstance(health.get("cpu"), dict) else {}
    env = health.get("environment", {}) if isinstance(health.get("environment"), dict) else {}
    switching = switch_audit.get("switching", {}) if isinstance(switch_audit.get("switching"), dict) else {}
    vlans = switching.get("vlans", {}) if isinstance(switching.get("vlans"), dict) else {}
    trunks = switching.get("trunks", {}) if isinstance(switching.get("trunks"), dict) else {}
    mac_tbl = switching.get("mac_table", {}) if isinstance(switching.get("mac_table"), dict) else {}
    l2_sec = switching.get("l2_security", {}) if isinstance(switching.get("l2_security"), dict) else {}
    psec = l2_sec.get("port_security", {}) if isinstance(l2_sec.get("port_security"), dict) else {}
    stp = switching.get("stp", {}) if isinstance(switching.get("stp"), dict) else {}

    # Category-specific vitals (Phase 1: VLANS_TRUNKS, MAC_TABLE, STP)
    if category == "VLANS_TRUNKS":
        susp = vlans.get("suspended_vlans", []) if isinstance(vlans.get("suspended_vlans"), list) else []
        v_tone = "warn" if susp else "ok"
        v_badge = _pill(f"{len(susp)} susp.", "warn") if susp else _pill("Active", "ok")
        tiles.append(
            '<div class="vital-tile">'
            f'<div class="vital-head"><span class="vital-label">{svg_icon("layers", 15)} VLANs</span>{v_badge}</div>'
            f'<div class="vital-primary"><span class="vital-score tone-{v_tone}">{_esc(vlans.get("count", 0))}</span> <span class="vital-unit">defined</span></div>'
            f'<div class="vital-sub">{_esc(f"{len(trunks.get('vlan1_active_ports', []))} active port(s) in VLAN 1")}</div>'
            "</div>"
        )
        trk_cnt = trunks.get("count", 0)
        nm_ev = trunks.get("native_mismatch_events", []) if isinstance(trunks.get("native_mismatch_events"), list) else []
        miss_trk = trunks.get("missing_on_trunks", []) if isinstance(trunks.get("missing_on_trunks"), list) else []
        t_tone = "crit" if nm_ev else ("warn" if miss_trk else "ok")
        t_badge = (
            _pill("Native Mismatch", "crit")
            if nm_ev
            else (_pill(f"{len(miss_trk)} missing", "warn") if miss_trk else _pill("Consistent", "ok"))
        )
        natives_txt = ", ".join(str(n) for n in trunks.get("native_vlans", [])) or "N/A"
        tiles.append(
            '<div class="vital-tile">'
            f'<div class="vital-head"><span class="vital-label">{svg_icon("globe", 15)} Trunks</span>{t_badge}</div>'
            f'<div class="vital-primary"><span class="vital-score tone-{t_tone}">{_esc(trk_cnt)}</span> <span class="vital-unit">links</span></div>'
            f'<div class="vital-sub">{_esc(f"Native VLAN: {natives_txt}")}</div>'
            "</div>"
        )

    if category == "MAC_TABLE":
        total_macs = mac_tbl.get("total_macs", 0)
        flaps = mac_tbl.get("macflap_events", []) if isinstance(mac_tbl.get("macflap_events"), list) else []
        dups = mac_tbl.get("duplicate_macs", []) if isinstance(mac_tbl.get("duplicate_macs"), list) else []
        multi = mac_tbl.get("multi_mac_access_ports", []) if isinstance(mac_tbl.get("multi_mac_access_ports"), list) else []
        m_tone = "crit" if (flaps or dups) else ("warn" if multi else "ok")
        m_badge = (
            _pill("MAC Flap", "crit")
            if (flaps or dups)
            else (_pill(f"{len(multi)} multi-MAC", "warn") if multi else _pill("Stable", "ok"))
        )
        cap_txt = (
            f"CAM usage: {mac_tbl.get('usage_pct')}% ({total_macs}/{mac_tbl.get('capacity')})"
            if mac_tbl.get("capacity")
            else f"{mac_tbl.get('entries_parsed', 0)} parsed entries"
        )
        tiles.append(
            '<div class="vital-tile">'
            f'<div class="vital-head"><span class="vital-label">{svg_icon("layers", 15)} MAC Table</span>{m_badge}</div>'
            f'<div class="vital-primary"><span class="vital-score tone-{m_tone}">{_esc(total_macs)}</span> <span class="vital-unit">MACs</span></div>'
            f'<div class="vital-sub">{_esc(cap_txt)}</div>'
            "</div>"
        )
        viol_ports = psec.get("violation_ports", []) if isinstance(psec.get("violation_ports"), list) else []
        tot_viol = int(psec.get("total_violations", 0) or 0)
        p_tone = "crit" if viol_ports else "ok"
        p_badge = _pill(f"{len(viol_ports)} ports", "crit") if viol_ports else _pill("No violations", "ok")
        tiles.append(
            '<div class="vital-tile">'
            f'<div class="vital-head"><span class="vital-label">{svg_icon("shield", 15)} Port-Security</span>{p_badge}</div>'
            f'<div class="vital-primary"><span class="vital-score tone-{p_tone}">{_esc(tot_viol)}</span> <span class="vital-unit">violations</span></div>'
            f'<div class="vital-sub">{_esc(f"{len(psec.get('secured_ports', []))} secured ports")}</div>'
            "</div>"
        )

    if category == "STP":
        inc_ports = stp.get("inconsistent_ports", []) if isinstance(stp.get("inconsistent_ports"), list) else []
        tcn = stp.get("tcn", {}) if isinstance(stp.get("tcn"), dict) else {}
        unstable = tcn.get("unstable_vlans", []) if isinstance(tcn.get("unstable_vlans"), list) else []
        s_tone = "crit" if (inc_ports or err_dis) else ("warn" if unstable else "ok")
        s_badge = (
            _pill(f"{len(inc_ports)} incons.", "crit")
            if inc_ports
            else (_pill(f"{len(unstable)} TCN!", "warn") if unstable else _pill("Converged", "ok"))
        )
        tiles.append(
            '<div class="vital-tile">'
            f'<div class="vital-head"><span class="vital-label">{svg_icon("layers", 15)} Spanning Tree</span>{s_badge}</div>'
            f'<div class="vital-primary"><span class="vital-score tone-{s_tone}">{_esc(stp.get("mode") or "N/A")}</span></div>'
            f'<div class="vital-sub">{_esc(f"Fwd: {stp.get('forwarding', 0)} — Blk: {stp.get('blocking', 0)}")}</div>'
            "</div>"
        )
        t_tone = "warn" if unstable else "ok"
        recent_age = tcn.get("most_recent_change") or "No changes"
        tiles.append(
            '<div class="vital-tile">'
            f'<div class="vital-head"><span class="vital-label">{svg_icon("diagnosis", 15)} TCN Changes</span>'
            f'{_pill("Unstable", "warn") if unstable else _pill("Normal", "ok")}</div>'
            f'<div class="vital-primary"><span class="vital-score tone-{t_tone}">{_esc(tcn.get("max_topology_changes", 0))}</span> <span class="vital-unit">max</span></div>'
            f'<div class="vital-sub">{_esc(f"Last change: {recent_age}")}</div>'
            "</div>"
        )

    if category == "INTERFACES":
        lag_list = ifaces.get("lag", []) if isinstance(ifaces.get("lag"), list) else []
        deg_lag = [ch for ch in lag_list if isinstance(ch, dict) and ch.get("degraded")]
        lag_tone = "crit" if any(ch.get("status") != "up" for ch in deg_lag) else ("warn" if deg_lag else "ok")
        lag_badge = _pill(f"{len(deg_lag)} degrad.", lag_tone) if deg_lag else _pill("Nominal", "ok")
        tiles.append(
            '<div class="vital-tile">'
            f'<div class="vital-head"><span class="vital-label">{svg_icon("globe", 15)} EtherChannel</span>{lag_badge}</div>'
            f'<div class="vital-primary"><span class="vital-score tone-{lag_tone}">{_esc(len(lag_list))}</span> <span class="vital-unit">groups</span></div>'
            f'<div class="vital-sub">{_esc(f"{len(deg_lag)} degraded" if lag_list else "No LAG groups configured")}</div>'
            "</div>"
        )
        sfps = ifaces.get("transceivers", []) if isinstance(ifaces.get("transceivers"), list) else []
        sfp_crit = sum(1 for t in sfps if isinstance(t, dict) and t.get("status") == "CRIT")
        sfp_warn = sum(1 for t in sfps if isinstance(t, dict) and t.get("status") == "WARN")
        sfp_tone = "crit" if sfp_crit else ("warn" if sfp_warn else "ok")
        sfp_badge = (
            _pill(f"{sfp_crit + sfp_warn} alert", sfp_tone)
            if (sfp_crit or sfp_warn)
            else _pill("Optics OK", "ok")
        )
        tiles.append(
            '<div class="vital-tile">'
            f'<div class="vital-head"><span class="vital-label">{svg_icon("diagnosis", 15)} SFP Optics</span>{sfp_badge}</div>'
            f'<div class="vital-primary"><span class="vital-score tone-{sfp_tone}">{_esc(len(sfps))}</span> <span class="vital-unit">modules</span></div>'
            f'<div class="vital-sub">{_esc(f"{sfp_crit} critical · {sfp_warn} warnings")}</div>'
            "</div>"
        )

    if category == "POE":
        poe_police = poe.get("police", {}) if isinstance(poe.get("police"), dict) else {}
        overdrawn = poe_police.get("overdrawn_ports", []) if isinstance(poe_police.get("overdrawn_ports"), list) else []
        faulty_n = len(poe.get("faulty_ports", [])) if isinstance(poe.get("faulty_ports"), list) else 0
        total_bad = faulty_n + len(overdrawn)
        p_tone = "crit" if total_bad else "ok"
        p_badge = _pill("PoE Fault", "crit") if total_bad else _pill("No faults", "ok")
        tiles.append(
            '<div class="vital-tile">'
            f'<div class="vital-head"><span class="vital-label">{svg_icon("shield", 15)} PoE Faults</span>{p_badge}</div>'
            f'<div class="vital-primary"><span class="vital-score tone-{p_tone}">{_esc(total_bad)}</span> <span class="vital-unit">ports</span></div>'
            f'<div class="vital-sub">{_esc(f"Faulty: {faulty_n} — Overdrawn: {len(overdrawn)}")}</div>'
            "</div>"
        )

    if category == "DHCP_L3":
        l3 = switch_audit.get("l3", {}) if isinstance(switch_audit.get("l3"), dict) else {}
        snoop = l2_sec.get("dhcp_snooping", {}) if isinstance(l2_sec.get("dhcp_snooping"), dict) else {}
        dai = l2_sec.get("dai", {}) if isinstance(l2_sec.get("dai"), dict) else {}
        arp = l3.get("arp", {}) if isinstance(l3.get("arp"), dict) else {}
        snoop_on = bool(snoop.get("enabled"))
        trust_list = snoop.get("trusted_ports", []) if isinstance(snoop.get("trusted_ports"), list) else []
        snoop_drops = int((snoop.get("stats", {}) if isinstance(snoop.get("stats"), dict) else {}).get("dropped", 0) or 0)
        no_trust_crit = snoop_on and bool(snoop.get("operational_vlans") or snoop.get("configured_vlans")) and not trust_list
        sn_tone = "crit" if no_trust_crit else ("warn" if snoop_drops > 0 else "ok")
        sn_badge = (
            _pill("No Trusted!", "crit")
            if no_trust_crit
            else (_pill(f"{snoop_drops} drops", "warn") if snoop_drops > 0 else _pill("Active" if snoop_on else "Inactive", "ok"))
        )
        tiles.append(
            '<div class="vital-tile">'
            f'<div class="vital-head"><span class="vital-label">{svg_icon("shield", 15)} DHCP Snooping</span>{sn_badge}</div>'
            f'<div class="vital-primary"><span class="vital-score tone-{sn_tone}">{"ON" if snoop_on else "OFF"}</span></div>'
            f'<div class="vital-sub">{_esc(f"{len(trust_list)} trusted port(s) · {snoop_drops} drops")}</div>'
            "</div>"
        )
        dai_drops = int(dai.get("total_dropped", 0) or 0)
        arp_tot = int(arp.get("total_entries", 0) or 0)
        dai_tone = "warn" if dai_drops > 0 else "ok"
        dai_badge = _pill(f"{dai_drops} DAI drops", "warn") if dai_drops > 0 else _pill("No drops", "ok")
        tiles.append(
            '<div class="vital-tile">'
            f'<div class="vital-head"><span class="vital-label">{svg_icon("globe", 15)} ARP / DAI</span>{dai_badge}</div>'
            f'<div class="vital-primary"><span class="vital-score tone-{dai_tone}">{_esc(arp_tot)}</span> <span class="vital-unit">ARP</span></div>'
            f'<div class="vital-sub">{_esc(f"Gateway: {l3.get('default_gateway') or 'Not configured'}")}</div>'
            "</div>"
        )

    # 1. Active / err-disabled ports
    total_ports = counts.get("total")
    conn_ports = counts.get("connected")
    if total_ports is not None and conn_ports is not None:
        tone = "crit" if err_dis else "ok"
        badge = _pill(f"{len(err_dis)} err-disabled", "crit") if err_dis else _pill("No blocks", "ok")
        notconn = counts.get("notconnect", 0)
        disabled = counts.get("disabled", 0)
        tiles.append(
            '<div class="vital-tile">'
            f'<div class="vital-head"><span class="vital-label">{svg_icon("layers", 15)} Ports</span>{badge}</div>'
            f'<div class="vital-primary"><span class="vital-score tone-{tone}">{_esc(conn_ports)}/{_esc(total_ports)}</span> <span class="vital-unit">active</span></div>'
            f'<div class="vital-sub">{_esc(f"{notconn} free — {disabled} admin down")}</div>'
            "</div>"
        )

    # 2. PoE budget
    if poe.get("supported") and poe.get("budget_watts"):
        poe_pct = _safe_float(poe.get("usage_pct")) or 0.0
        faulty = poe.get("faulty_ports", [])
        tone = "crit" if faulty else ("warn" if poe_pct >= 85 else "ok")
        used_w = poe.get("used_watts", 0.0)
        bud_w = poe.get("budget_watts", 0.0)
        sub = (
            f"{len(faulty)} faulty PoE port(s)"
            if faulty
            else f"{used_w} W / {bud_w} W ({poe.get('active_ports', 0)} devices)"
        )
        tiles.append(
            '<div class="vital-tile">'
            f'<div class="vital-head"><span class="vital-label">{svg_icon("battery", 15)} PoE Power</span>'
            f'<span class="vital-num tone-{tone}">{poe_pct:g}%</span></div>'
            f"{_meter(poe_pct, tone)}"
            f'<div class="vital-sub">{_esc(sub)}</div>'
            "</div>"
        )

    # 3. Switch CPU
    cpu_5m = _safe_float(cpu.get("cpu_5m"))
    if cpu_5m is not None:
        tone = "crit" if cpu_5m >= 85 else ("warn" if cpu_5m >= 70 else "ok")
        sub = f"5s: {cpu.get('cpu_5s', '-')}% | 1m: {cpu.get('cpu_1m', '-')}% | 5m: {cpu.get('cpu_5m', '-')}%"
        tiles.append(
            '<div class="vital-tile">'
            f'<div class="vital-head"><span class="vital-label">{svg_icon("cpu", 15)} Switch CPU</span>'
            f'<span class="vital-num tone-{tone}">{cpu_5m:g}%</span></div>'
            f"{_meter(cpu_5m, tone)}"
            f'<div class="vital-sub">{_esc(sub)}</div>'
            "</div>"
        )

    # 4. Physical health / Temperature
    temp_c = env.get("temperature_c")
    env_issues = env.get("issues", []) if isinstance(env.get("issues"), list) else []
    if temp_c is not None or env.get("fan_status"):
        tone = "crit" if env_issues else "ok"
        label = "Check chassis" if env_issues else "Nominal"
        primary_val = f"{temp_c} °C" if temp_c is not None else str(env.get("temperature_status") or "OK")
        sub = f"FAN: {env.get('fan_status', 'N/A')} — PSU: {env.get('psu_status', 'N/A')}"
        tiles.append(
            '<div class="vital-tile">'
            f'<div class="vital-head"><span class="vital-label">{svg_icon("thermometer", 15)} Chassis</span>'
            f'{_pill(label, tone)}</div>'
            f'<div class="vital-primary"><span class="vital-score tone-{tone}">{_esc(primary_val)}</span></div>'
            f'<div class="vital-sub">{_esc(sub)}</div>'
            "</div>"
        )

    return tiles[:4]


def _build_vitals(
    hw_audit: Dict[str, Any],
    osi: Dict[str, Any],
    malware_audit: Dict[str, Any],
    telemetry: Dict[str, Any],
    switch_audit: Optional[Dict[str, Any]] = None,
    performance_audit: Optional[Dict[str, Any]] = None,
    stability_audit: Optional[Dict[str, Any]] = None,
    storage_audit: Optional[Dict[str, Any]] = None,
    peripherals_audit: Optional[Dict[str, Any]] = None,
    domain_audit: Optional[Dict[str, Any]] = None,
) -> List[str]:
    """Build up to 4 key vital tiles based on available report data."""
    if isinstance(switch_audit, dict) and switch_audit:
        sw_tiles = _build_switch_vitals(switch_audit)
        if sw_tiles:
            return sw_tiles

    tiles: List[str] = []

    # 0. Specialized vital tiles for endpoint categories
    if isinstance(performance_audit, dict) and performance_audit:
        cpu_p = _safe_float(performance_audit.get("cpu_percent"))
        ram_p = _safe_float(performance_audit.get("ram_percent"))
        swp_p = _safe_float(performance_audit.get("swap_percent"))
        up_h = _safe_float(performance_audit.get("uptime_hours"))
        if cpu_p is not None:
            tone = "crit" if cpu_p > 90 else ("warn" if cpu_p > 75 else "ok")
            cores_lbl = performance_audit.get("cpu_cores", "?")
            plan_lbl = performance_audit.get("power_plan", "N/A")
            tiles.append(
                '<div class="vital-tile">'
                f'<div class="vital-head"><span class="vital-label">{svg_icon("gauge", 15)} CPU Load</span>'
                f'<span class="vital-num tone-{tone}">{cpu_p:g}%</span></div>'
                f"{_meter(cpu_p, tone)}"
                f'<div class="vital-sub">{_esc(f"{cores_lbl} cores · Plan: {plan_lbl}")}</div>'
                "</div>"
            )
        if ram_p is not None:
            tone = "crit" if ram_p > 90 else ("warn" if ram_p > 80 else "ok")
            r_used = performance_audit.get("ram_used_gb", "?")
            r_tot = performance_audit.get("ram_total_gb", "?")
            tiles.append(
                '<div class="vital-tile">'
                f'<div class="vital-head"><span class="vital-label">{svg_icon("memory", 15)} RAM Memory</span>'
                f'<span class="vital-num tone-{tone}">{ram_p:g}%</span></div>'
                f"{_meter(ram_p, tone)}"
                f'<div class="vital-sub">{_esc(f"{r_used} / {r_tot} GB")}</div>'
                "</div>"
            )
        if swp_p is not None:
            tone = "crit" if swp_p > 85 else ("warn" if swp_p > 50 else "ok")
            s_used = performance_audit.get("swap_used_mb", 0)
            s_tot = performance_audit.get("swap_total_mb", 0)
            tiles.append(
                '<div class="vital-tile">'
                f'<div class="vital-head"><span class="vital-label">{svg_icon("drive", 15)} Swap / PageFile</span>'
                f'<span class="vital-num tone-{tone}">{swp_p:g}%</span></div>'
                f"{_meter(swp_p, tone)}"
                f'<div class="vital-sub">{_esc(f"{s_used} / {s_tot} MB")}</div>'
                "</div>"
            )
        if up_h is not None:
            up_tone = "warn" if up_h > 336 else "ok"
            st_cnt = performance_audit.get("startup_count", 0)
            tiles.append(
                '<div class="vital-tile">'
                f'<div class="vital-head"><span class="vital-label">{svg_icon("clock", 15)} Uptime</span>'
                f'{_pill("Reboot" if up_h > 336 else "Normal", up_tone)}</div>'
                f'<div class="vital-primary">{up_h:g} h</div>'
                f'<div class="vital-sub">{_esc(f"Auto startup: {st_cnt} items")}</div>'
                "</div>"
            )
        return tiles[:4]

    if isinstance(stability_audit, dict) and stability_audit:
        bsod = int(_safe_float(stability_audit.get("bsod_count")) or 0)
        unexp = int(_safe_float(stability_audit.get("unexpected_shutdowns")) or 0)
        crashes = len(stability_audit.get("app_crashes") or []) + len(stability_audit.get("coredumps") or [])
        drvs = len(stability_audit.get("driver_errors") or [])
        svcs = len(stability_audit.get("failed_services") or [])
        reb = bool(stability_audit.get("reboot_pending", False))
        tiles.append(
            '<div class="vital-tile">'
            f'<div class="vital-head"><span class="vital-label">{svg_icon("diagnosis", 15)} BSOD / Shutdowns</span>'
            f'{_pill("Critical" if (bsod + unexp) > 0 else "Clean", "crit" if (bsod + unexp) > 0 else "ok")}</div>'
            f'<div class="vital-primary">{bsod + unexp}</div>'
            f'<div class="vital-sub">Last 7 days / current boot</div>'
            "</div>"
        )
        tiles.append(
            '<div class="vital-tile">'
            f'<div class="vital-head"><span class="vital-label">{svg_icon("warn", 15)} App Crashes</span>'
            f'{_pill("Attention" if crashes > 0 else "Stable", "warn" if crashes > 0 else "ok")}</div>'
            f'<div class="vital-primary">{crashes}</div>'
            f'<div class="vital-sub">Forced exits and coredumps</div>'
            "</div>"
        )
        tiles.append(
            '<div class="vital-tile">'
            f'<div class="vital-head"><span class="vital-label">{svg_icon("terminal", 15)} Svcs / Drivers</span>'
            f'{_pill("Inspect" if (svcs + drvs) > 0 else "OK", "warn" if (svcs + drvs) > 0 else "ok")}</div>'
            f'<div class="vital-primary">{svcs} / {drvs}</div>'
            f'<div class="vital-sub">Failed services / PnP errors</div>'
            "</div>"
        )
        tiles.append(
            '<div class="vital-tile">'
            f'<div class="vital-head"><span class="vital-label">{svg_icon("clock", 15)} Reboot</span>'
            f'{_pill("Pending" if reb else "Up to date", "warn" if reb else "ok")}</div>'
            f'<div class="vital-primary">{"Required" if reb else "Not required"}</div>'
            f'<div class="vital-sub">OS update state</div>'
            "</div>"
        )
        return tiles[:4]

    if isinstance(storage_audit, dict) and storage_audit:
        vols = storage_audit.get("volumes") if isinstance(storage_audit.get("volumes"), list) else []
        inodes = storage_audit.get("inodes") if isinstance(storage_audit.get("inodes"), list) else []
        heavy = storage_audit.get("heavy_folders") if isinstance(storage_audit.get("heavy_folders"), list) else []
        d_errs = storage_audit.get("disk_errors") if isinstance(storage_audit.get("disk_errors"), list) else []
        if vols and isinstance(vols[0], dict):
            v0 = vols[0]
            u_pct = _safe_float(v0.get("use_pct"))
            if u_pct is None and v0.get("free_pct") is not None:
                u_pct = max(0.0, 100.0 - (_safe_float(v0.get("free_pct")) or 0.0))
            u_pct = u_pct or 0.0
            v_tone = "crit" if u_pct >= 95 else ("warn" if u_pct >= 85 else "ok")
            v_lbl = v0.get("mount") or v0.get("drive") or "/"
            v_free = v0.get("free_gb", "?")
            v_size = v0.get("size_gb", "?")
            tiles.append(
                '<div class="vital-tile">'
                f'<div class="vital-head"><span class="vital-label">{svg_icon("drive", 15)} Vol. {_esc(v_lbl)}</span>'
                f'<span class="vital-num tone-{v_tone}">{u_pct:g}%</span></div>'
                f"{_meter(u_pct, v_tone)}"
                f'<div class="vital-sub">{_esc(f"Free: {v_free} GB of {v_size} GB")}</div>'
                "</div>"
            )
        if heavy and isinstance(heavy[0], dict):
            h0 = heavy[0]
            h0_mb = h0.get("size_mb", 0)
            h0_lbl = h0.get("label") or h0.get("path") or "Folder"
            tiles.append(
                '<div class="vital-tile">'
                f'<div class="vital-head"><span class="vital-label">{svg_icon("inbox", 15)} Largest folder</span>'
                f'{_pill(f"{h0_mb} MB", "info")}</div>'
                f'<div class="vital-primary">{_esc(h0_lbl)}</div>'
                f'<div class="vital-sub">{_esc(f"{len(heavy)} heavy folder(s) detected")}</div>'
                "</div>"
            )
        if inodes and isinstance(inodes[0], dict):
            i_max = max((_safe_float(i.get("iuse_pct")) or 0.0) for i in inodes if isinstance(i, dict))
            i_tone = "crit" if i_max >= 95 else ("warn" if i_max >= 85 else "ok")
            tiles.append(
                '<div class="vital-tile">'
                f'<div class="vital-head"><span class="vital-label">{svg_icon("layers", 15)} Max inodes</span>'
                f'<span class="vital-num tone-{i_tone}">{i_max:g}%</span></div>'
                f"{_meter(i_max, i_tone)}"
                f'<div class="vital-sub">Inode table saturation</div>'
                "</div>"
            )
        tiles.append(
            '<div class="vital-tile">'
            f'<div class="vital-head"><span class="vital-label">{svg_icon("warn", 15)} FS / I/O Health</span>'
            f'{_pill("Errors" if d_errs else "Healthy", "crit" if d_errs else "ok")}</div>'
            f'<div class="vital-primary">{len(d_errs)} event(s)</div>'
            f'<div class="vital-sub">Disk and filesystem errors</div>'
            "</div>"
        )
        return tiles[:4]

    if isinstance(peripherals_audit, dict) and peripherals_audit:
        sp_ok = bool(peripherals_audit.get("spooler_running", False))
        printers = peripherals_audit.get("printers") if isinstance(peripherals_audit.get("printers"), list) else []
        jobs = peripherals_audit.get("print_jobs") if isinstance(peripherals_audit.get("print_jobs"), list) else []
        usbs = peripherals_audit.get("usb_devices") if isinstance(peripherals_audit.get("usb_devices"), list) else []
        pnp_e = peripherals_audit.get("pnp_errors") if isinstance(peripherals_audit.get("pnp_errors"), list) else []
        sp_svc = peripherals_audit.get("spooler_service", "Spooler")
        tiles.append(
            '<div class="vital-tile">'
            f'<div class="vital-head"><span class="vital-label">{svg_icon("printer", 15)} Printing</span>'
            f'{_pill("Active" if sp_ok else "Stopped", "ok" if sp_ok else ("crit" if printers else "info"))}</div>'
            f'<div class="vital-primary">{len(printers)} printer(s)</div>'
            f'<div class="vital-sub">{_esc(f"Service: {sp_svc} · {len(jobs)} queued")}</div>'
            "</div>"
        )
        tiles.append(
            '<div class="vital-tile">'
            f'<div class="vital-head"><span class="vital-label">{svg_icon("usb", 15)} USB Devices</span>'
            f'{_pill(f"{len(pnp_e)} err" if pnp_e else "OK", "warn" if pnp_e else "ok")}</div>'
            f'<div class="vital-primary">{len(usbs)} connected</div>'
            f'<div class="vital-sub">USB bus / PnP enumeration</div>'
            "</div>"
        )
        aud = peripherals_audit.get("audio_devices") if isinstance(peripherals_audit.get("audio_devices"), list) else []
        cams = peripherals_audit.get("cameras") if isinstance(peripherals_audit.get("cameras"), list) else []
        disps = peripherals_audit.get("displays") if isinstance(peripherals_audit.get("displays"), list) else []
        tiles.append(
            '<div class="vital-tile">'
            f'<div class="vital-head"><span class="vital-label">{svg_icon("monitor", 15)} Multimedia</span>'
            f'{_pill("Detected" if (aud or disps) else "Inspect", "ok" if (aud or disps) else "warn")}</div>'
            f'<div class="vital-primary">{len(aud)} Aud · {len(cams)} Cam</div>'
            f'<div class="vital-sub">{_esc(f"{len(disps)} active display(s)")}</div>'
            "</div>"
        )
        return tiles[:4]

    if isinstance(domain_audit, dict) and domain_audit:
        ident = domain_audit.get("identity") if isinstance(domain_audit.get("identity"), dict) else {}
        direc = domain_audit.get("directory") if isinstance(domain_audit.get("directory"), dict) else {}
        tsync = domain_audit.get("time_sync") if isinstance(domain_audit.get("time_sync"), dict) else {}
        drives = domain_audit.get("mapped_drives") if isinstance(domain_audit.get("mapped_drives"), list) else []
        certs = domain_audit.get("expiring_certs") if isinstance(domain_audit.get("expiring_certs"), list) else []
        tmp_p = bool(ident.get("temp_profile", False))
        ntp_ok = bool(tsync.get("synchronized", False))
        tiles.append(
            '<div class="vital-tile">'
            f'<div class="vital-head"><span class="vital-label">{svg_icon("users", 15)} Session</span>'
            f'{_pill("TEMP Profile" if tmp_p else "Normal", "crit" if tmp_p else "ok")}</div>'
            f'<div class="vital-primary">{_esc(ident.get("username") or "User")}</div>'
            f'<div class="vital-sub">{_esc(direc.get("domain_name") or "Workgroup")}</div>'
            "</div>"
        )
        ntp_src = tsync.get("source", "N/A")
        tiles.append(
            '<div class="vital-tile">'
            f'<div class="vital-head"><span class="vital-label">{svg_icon("clock", 15)} NTP Clock</span>'
            f'{_pill("Synced" if ntp_ok else "Unsynced", "ok" if ntp_ok else ("crit" if direc.get("domain_joined") else "warn"))}</div>'
            f'<div class="vital-primary">{_esc(tsync.get("timezone") or "N/A")}</div>'
            f'<div class="vital-sub">{_esc(f"Source: {ntp_src}")}</div>'
            "</div>"
        )
        disc_d = [d for d in drives if isinstance(d, dict) and d.get("accessible") is False]
        tiles.append(
            '<div class="vital-tile">'
            f'<div class="vital-head"><span class="vital-label">{svg_icon("drive", 15)} Net Drives</span>'
            f'{_pill(f"{len(disc_d)} down" if disc_d else "OK", "warn" if disc_d else "ok")}</div>'
            f'<div class="vital-primary">{len(drives)} mapped</div>'
            f'<div class="vital-sub">{_esc(f"Expiring certificates: {len(certs)}")}</div>'
            "</div>"
        )
        return tiles[:4]

    # 1. CPU
    cpu_info = hw_audit.get("cpu", {}) if isinstance(hw_audit.get("cpu"), dict) else {}
    cpu_pct = _safe_float(cpu_info.get("load_pct"))
    if cpu_pct is None and isinstance(telemetry, dict):
        cpu_pct = _safe_float(telemetry.get("cpu_percent"))
    if cpu_pct is not None:
        tone = "crit" if cpu_pct > 90 else ("warn" if cpu_pct > 75 else "ok")
        temp = _safe_float(cpu_info.get("temp_c"))
        sub_parts: List[str] = []
        if cpu_info.get("cores"):
            threads = cpu_info.get("threads")
            sub_parts.append(
                f"{cpu_info['cores']} cores / {threads} threads"
                if threads
                else f"{cpu_info['cores']} cores"
            )
        if temp is not None and temp > 0:
            sub_parts.append(f"{temp:g} °C")
        sub = " — ".join(sub_parts) if sub_parts else "Instant load"
        tiles.append(
            '<div class="vital-tile">'
            f'<div class="vital-head"><span class="vital-label">{svg_icon("cpu", 15)} Processor</span>'
            f'<span class="vital-num tone-{tone}">{cpu_pct:g}%</span></div>'
            f"{_meter(cpu_pct, tone)}"
            f'<div class="vital-sub">{_esc(sub)}</div>'
            "</div>"
        )

    # 2. RAM Memory
    mem_info = hw_audit.get("memory", {}) if isinstance(hw_audit.get("memory"), dict) else {}
    mem_pct = _safe_float(mem_info.get("usage_pct"))
    if mem_pct is None and isinstance(telemetry, dict):
        mem_pct = _safe_float(telemetry.get("ram_percent"))
    if mem_pct is not None:
        tone = "crit" if mem_pct > 90 else ("warn" if mem_pct > 80 else "ok")
        m_used = mem_info.get("used_gb")
        m_tot = mem_info.get("total_gb")
        sub = (
            f"{m_used} GB of {m_tot} GB used"
            if m_used is not None and m_tot is not None
            else "Physical memory usage"
        )
        tiles.append(
            '<div class="vital-tile">'
            f'<div class="vital-head"><span class="vital-label">{svg_icon("memory", 15)} RAM Memory</span>'
            f'<span class="vital-num tone-{tone}">{mem_pct:g}%</span></div>'
            f"{_meter(mem_pct, tone)}"
            f'<div class="vital-sub">{_esc(sub)}</div>'
            "</div>"
        )

    # 3. Connectivity / Network
    l3 = osi.get("l3_network", {}) if isinstance(osi.get("l3_network"), dict) else {}
    l7 = osi.get("l7_application", {}) if isinstance(osi.get("l7_application"), dict) else {}
    ip_addr = l3.get("ip") or l3.get("ipv4_address") or (telemetry.get("ip") if isinstance(telemetry, dict) else None)
    gw_ok = l3.get("ping_gateway") if "ping_gateway" in l3 else l3.get("gateway_ping_ok")
    if gw_ok is None and isinstance(telemetry, dict):
        gw_ok = telemetry.get("ping_gateway")
    ext_ok = l3.get("ping_internet") if "ping_internet" in l3 else l3.get("internet_ping_ok")
    if ext_ok is None and isinstance(telemetry, dict):
        ext_ok = telemetry.get("ping_internet")
    dns_ok = l7.get("dns_ok") if "dns_ok" in l7 else l7.get("dns_resolution_ok")

    if ip_addr or gw_ok is not None or ext_ok is not None:
        if gw_ok is False:
            net_state, net_tone = "No default gateway", "crit"
        elif ext_ok is False:
            net_state, net_tone = "Local network only", "warn"
        elif dns_ok is False:
            net_state, net_tone = "DNS failure", "warn"
        elif ext_ok is True or gw_ok is True:
            net_state, net_tone = "Connected", "ok"
        else:
            net_state, net_tone = "Detected", "info"

        ip_display = f'<code class="vital-code">{_esc(ip_addr)}</code>' if ip_addr else "IP address not reported"
        tiles.append(
            '<div class="vital-tile">'
            f'<div class="vital-head"><span class="vital-label">{svg_icon("globe", 15)} Network</span>'
            f'{_pill(net_state, net_tone)}</div>'
            f'<div class="vital-primary">{ip_display}</div>'
            f'<div class="vital-sub">{_esc("External access verified" if ext_ok else ("Local link active" if gw_ok else "Inspect OSI stack"))}</div>'
            "</div>"
        )

    # 4. Security / Threats
    if malware_audit and any(
        k in malware_audit
        for k in ("threat_level", "threat_score", "defenses", "suspicious_processes")
    ):
        th_raw = str(malware_audit.get("threat_level") or "LOW").upper()
        th_score = malware_audit.get("threat_score", 0)
        if th_raw in ("CRITICAL", "HIGH", "CRITICO", "CRÍTICO", "ALTO"):
            th_label, th_tone, th_ico = "Critical risk", "crit", "shield-alert"
        elif th_raw in ("MEDIUM", "MEDIO", "WARN", "WARNING"):
            th_label, th_tone, th_ico = "Medium risk", "warn", "shield-alert"
        else:
            th_label, th_tone, th_ico = "Low risk", "ok", "shield"
        susp_count = len(malware_audit.get("suspicious_processes") or [])
        sub = (
            f"{susp_count} anomalous process(es)"
            if susp_count > 0
            else "No active suspicious processes"
        )
        tiles.append(
            '<div class="vital-tile">'
            f'<div class="vital-head"><span class="vital-label">{svg_icon(th_ico, 15)} Security</span>'
            f'{_pill(th_label, th_tone)}</div>'
            f'<div class="vital-primary"><span class="vital-score">{_esc(th_score)}</span> <span class="vital-unit">heuristic pts</span></div>'
            f'<div class="vital-sub">{_esc(sub)}</div>'
            "</div>"
        )

    # 5. If this is a network-only report with spare tile slots, add DNS latency and physical link
    if len(tiles) < 3 and osi:
        dns_ms = l7.get("dns_ms") or l7.get("dns_response_time_ms")
        if dns_ms is not None or dns_ok is not None:
            d_tone = "ok" if dns_ok else "crit"
            d_val = f"{dns_ms} ms" if dns_ms is not None else ("Resolves" if dns_ok else "No response")
            tiles.append(
                '<div class="vital-tile">'
                f'<div class="vital-head"><span class="vital-label">{svg_icon("layers", 15)} DNS Resolution</span>'
                f'{_pill("Active" if dns_ok else "Failed", d_tone)}</div>'
                f'<div class="vital-primary">{_esc(d_val)}</div>'
                '<div class="vital-sub">Application Layer 7</div>'
                "</div>"
            )

        l1 = osi.get("l1_physical", {}) if isinstance(osi.get("l1_physical"), dict) else {}
        l2 = osi.get("l2_datalink", {}) if isinstance(osi.get("l2_datalink"), dict) else {}
        spd = l1.get("link_speed") or l2.get("speed") or l2.get("link_speed")
        carrier = l1.get("carrier") if "carrier" in l1 else l1.get("link_carrier", "1")
        carrier_ok = str(carrier).lower() in ("1", "true", "up")
        if spd or l1:
            tiles.append(
                '<div class="vital-tile">'
                f'<div class="vital-head"><span class="vital-label">{svg_icon("wifi", 15)} Physical Link</span>'
                f'{_pill("Carrier active" if carrier_ok else "Disconnected", "ok" if carrier_ok else "crit")}</div>'
                f'<div class="vital-primary">{_esc(spd or "Standard link")}</div>'
                f'<div class="vital-sub">{_esc(l2.get("adapter") or l2.get("interface_name") or l2.get("interface") or "Network interface")}</div>'
                "</div>"
            )

    return tiles[:4]


def _render_ai_section(ai_analysis: Optional[Dict[str, Any]], overall_status: str) -> str:
    """Render the executive diagnosis and action plan block."""
    if not ai_analysis or not isinstance(ai_analysis, dict):
        return ""

    tone, _, _ = _status_meta(ai_analysis.get("overall_status") or overall_status)
    summary = _esc(ai_analysis.get("summary") or "No summary available.")
    causes = ai_analysis.get("root_causes") if isinstance(ai_analysis.get("root_causes"), list) else []
    plan = ai_analysis.get("action_plan") if isinstance(ai_analysis.get("action_plan"), list) else []

    if causes:
        causes_html = "".join(
            f'<li><span class="list-icon tone-{tone}">{svg_icon("warn" if tone != "ok" else "check", 15)}</span>'
            f"<span>{_esc(c)}</span></li>"
            for c in causes
        )
    else:
        causes_html = (
            f'<li><span class="list-icon tone-ok">{svg_icon("check", 15)}</span>'
            "<span>No critical anomalies were identified in the collected telemetry.</span></li>"
        )

    if plan:
        plan_html = "".join(
            f'<li><span class="step-num">{idx}</span><span>{_esc(step)}</span></li>'
            for idx, step in enumerate(plan, start=1)
        )
    else:
        plan_html = (
            '<li><span class="step-num">1</span>'
            "<span>No immediate corrective actions are required.</span></li>"
        )

    return f"""
    <section id="sec-diagnosis" class="section diagnosis-section diagnosis-{tone}">
        <div class="section-head">
            <div class="section-title-group">
                <span class="section-icon">{svg_icon("diagnosis", 18)}</span>
                <div>
                    <h2>Diagnosis &amp; Action Plan</h2>
                    <p class="section-desc">Technical summary generated from host telemetry</p>
                </div>
            </div>
        </div>
        <p class="diagnosis-summary">{summary}</p>
        <div class="diagnosis-grid">
            <div class="diagnosis-col">
                <h3>Findings &amp; Root Causes</h3>
                <ul class="finding-list">{causes_html}</ul>
            </div>
            <div class="diagnosis-col">
                <h3>Recommended Steps</h3>
                <ol class="step-list">{plan_html}</ol>
            </div>
        </div>
    </section>
    """


def _render_osi_section(osi: Dict[str, Any]) -> str:
    """Render the top-down OSI network diagnostic ladder (Layer 7 to Layer 1)."""
    if not osi:
        return ""

    l7 = osi.get("l7_application", {}) if isinstance(osi.get("l7_application"), dict) else {}
    l6_l5 = osi.get("l6_l5_session", {}) if isinstance(osi.get("l6_l5_session"), dict) else {}
    l4 = osi.get("l4_transport", {}) if isinstance(osi.get("l4_transport"), dict) else {}
    l3 = osi.get("l3_network", {}) if isinstance(osi.get("l3_network"), dict) else {}
    l2 = osi.get("l2_datalink", {}) if isinstance(osi.get("l2_datalink"), dict) else {}
    l1 = osi.get("l1_physical", {}) if isinstance(osi.get("l1_physical"), dict) else {}

    # --- Layer 7: Application ---
    dns_srv = l7.get("dns_servers")
    if isinstance(dns_srv, list):
        dns_srv_html = " ".join(_copy_code(s) for s in dns_srv) if dns_srv else '<span class="muted">Not reported</span>'
    else:
        dns_srv_html = _copy_code(dns_srv)
    dns_ok = bool(l7.get("dns_ok") or l7.get("dns_resolution_ok"))
    dns_ms = l7.get("dns_ms") or l7.get("dns_response_time_ms")
    dns_time = f' <span class="muted">({ _esc(dns_ms) } ms)</span>' if dns_ms is not None else ""

    captive = bool(l7.get("captive_portal") or l7.get("captive_portal_detected"))
    captive_banner = ""
    if captive:
        captive_banner = (
            '<div class="callout callout-warn">'
            f'<span class="callout-icon">{svg_icon("warn", 18)}</span>'
            "<div><strong>Captive portal detected</strong>"
            "<p>Outbound traffic is being redirected. Sign in to the network via a web browser before re-running external checks.</p></div>"
            "</div>"
        )

    http_st = l7.get("http_status") or l7.get("http_outbound_status")
    http_num = _safe_float(http_st)
    if http_num is not None:
        http_tone = "ok" if 200 <= http_num < 400 else "warn"
        http_html = _pill(f"HTTP {int(http_num)}", http_tone)
    elif http_st:
        http_html = _esc(http_st)
    else:
        http_html = '<span class="muted">No HTTP test</span>'

    if not dns_ok:
        l7_tone, l7_label = "crit", "DNS Failure"
    elif captive or (http_num is not None and http_num >= 400):
        l7_tone, l7_label = "warn", "Captive portal" if captive else "HTTP restricted"
    else:
        l7_tone, l7_label = "ok", "Operational"

    # --- Layers 6 & 5: Presentation and Session ---
    dom_name = l6_l5.get("domain_name") or "Not reported"
    tcp_conns = l6_l5.get("active_tcp_conns")
    if tcp_conns is None:
        tcp_conns = l6_l5.get("active_established_tcp_conns", 0)
    l65_tone, l65_label = "neutral", f"{tcp_conns} sockets"

    # --- Layer 4: Transport ---
    p53 = bool(l4.get("gateway_port53_open") or l4.get("gateway_dns_port_53_open"))
    p443 = bool(l4.get("internet_port443_open") or l4.get("internet_https_port_443_open"))
    if p53 and p443:
        l4_tone, l4_label = "ok", "Ports open"
    elif p53 or p443:
        l4_tone, l4_label = "warn", "Partial access"
    else:
        l4_tone, l4_label = "crit", "Blocked"

    # --- Layer 3: Network ---
    ip_addr = l3.get("ip") or l3.get("ipv4_address")
    mask = l3.get("subnet") or "Not reported"
    gw_ip = l3.get("gateway") or l3.get("default_gateway")
    gw_ping = bool(l3.get("ping_gateway") or l3.get("gateway_ping_ok"))
    ext_ping = bool(l3.get("ping_internet") or l3.get("internet_ping_ok"))
    mtu_val = l3.get("mtu") or 1500

    hops = l3.get("traceroute_hops") or []
    hop_chips: List[str] = []
    if isinstance(hops, list):
        for h in hops:
            if isinstance(h, list) and len(h) >= 2:
                hop_chips.append(f'<span class="hop-chip"><b>{h[0]}</b> {_esc(h[1])}</span>')
            elif isinstance(h, dict):
                hop_chips.append(f'<span class="hop-chip"><b>{_esc(h.get("hop", "?"))}</b> {_esc(h.get("ip", "*"))}</span>')
            else:
                hop_chips.append(f'<span class="hop-chip">{_esc(h)}</span>')
    elif isinstance(hops, str) and hops.strip():
        for idx, part in enumerate(hops.split(";"), start=1):
            hop_chips.append(f'<span class="hop-chip"><b>{idx}</b> {_esc(part.strip())}</span>')
    hops_html = f'<div class="hop-trail">{"".join(hop_chips)}</div>' if hop_chips else ""

    if not gw_ping:
        l3_tone, l3_label = "crit", "No default gateway"
    elif not ext_ping:
        l3_tone, l3_label = "warn", "No external access"
    else:
        l3_tone, l3_label = "ok", "Routing OK"

    # --- Layer 2: Data Link ---
    adapter = l2.get("adapter") or l2.get("interface_name") or l2.get("interface") or "Not reported"
    mac = l2.get("mac") or l2.get("mac_address")
    dhcp_raw = l2.get("dhcp_enabled") if "dhcp_enabled" in l2 else l2.get("is_dhcp")
    dhcp_str = "Automatic DHCP" if dhcp_raw else ("Static IP" if dhcp_raw is False else "Not reported")
    dhcp_srv = l2.get("dhcp_server")
    arp_gw = l2.get("gateway_arp") or l2.get("gateway_mac_arp") or l2.get("gateway_mac_resolved_arp")

    wifi = l2.get("wifi", {}) if isinstance(l2.get("wifi"), dict) else {}
    wifi_ssid = wifi.get("ssid") or l2.get("wifi_ssid")
    wifi_sig = wifi.get("signal_pct") or wifi.get("signal") or l2.get("wifi_signal")
    wifi_ch = wifi.get("channel") or l2.get("wifi_channel")
    wifi_sig_num = _safe_float(wifi_sig)

    wifi_row = ""
    if wifi_ssid or wifi.get("is_wifi"):
        sig_badge = ""
        if wifi_sig_num is not None:
            sig_tone = "crit" if wifi_sig_num < 30 else ("warn" if wifi_sig_num < 50 else "ok")
            sig_badge = f" {_pill(f'{wifi_sig_num:g}%', sig_tone, 'wifi')}"
        ch_part = f' <span class="muted">Channel {_esc(wifi_ch)}</span>' if wifi_ch else ""
        wifi_row = _kv_row("Wi-Fi Link", f"<strong>{_esc(wifi_ssid or 'Wireless network')}</strong>{sig_badge}{ch_part}")

    if wifi_sig_num is not None and wifi_sig_num < 40:
        l2_tone, l2_label = "warn", "Weak Wi-Fi signal"
    elif arp_gw and str(arp_gw).upper() != "N/A":
        l2_tone, l2_label = "ok", "ARP resolved"
    else:
        l2_tone, l2_label = "neutral", "Verified"

    # --- Layer 1: Physical ---
    link_spd = l1.get("link_speed") or l2.get("speed") or l2.get("link_speed") or "Not reported"
    carrier = l1.get("carrier") if "carrier" in l1 else l1.get("link_carrier", "1")
    oper_st = l1.get("status") or l1.get("operstate") or "Up"
    carrier_ok = str(carrier).lower() in ("1", "true", "up")
    l1_tone = "ok" if carrier_ok else "crit"
    l1_label = "Carrier active" if carrier_ok else "No carrier"

    def _layer_block(
        code: str,
        title: str,
        tone: str,
        badge_text: str,
        rows_html: str,
    ) -> str:
        return f"""
        <div class="osi-layer osi-{tone}">
            <div class="osi-rail" aria-hidden="true">
                <span class="osi-tag">{_esc(code)}</span>
                <span class="osi-line"></span>
            </div>
            <div class="osi-body">
                <div class="osi-head">
                    <h3>{_esc(title)}</h3>
                    {_pill(badge_text, tone)}
                </div>
                <dl class="kv-grid">{rows_html}</dl>
            </div>
        </div>
        """

    layers_html = "".join(
        [
            _layer_block(
                "L7",
                "Application — DNS & Outbound HTTP",
                l7_tone,
                l7_label,
                _kv_row("DNS Resolution", f"{_pill('Resolved' if dns_ok else 'Failed', 'ok' if dns_ok else 'crit', 'check' if dns_ok else 'crit')}{dns_time}")
                + _kv_row("DNS Servers", dns_srv_html)
                + _kv_row("Outbound HTTP test", http_html),
            ),
            _layer_block(
                "L6–5",
                "Presentation & Session",
                l65_tone,
                l65_label,
                _kv_row("Domain / Workgroup", _esc(dom_name))
                + _kv_row("Active TCP sockets", f"<strong>{_esc(tcp_conns)}</strong> established connections"),
            ),
            _layer_block(
                "L4",
                "Transport — Service Ports",
                l4_tone,
                l4_label,
                _kv_row(
                    "Port 53 (Gateway DNS)",
                    _pill("Open", "ok", "check") if p53 else _pill("Closed or unresponsive", "warn", "warn"),
                )
                + _kv_row(
                    "Port 443 (Internet HTTPS)",
                    _pill("Open", "ok", "check") if p443 else _pill("Closed or unresponsive", "warn", "warn"),
                ),
            ),
            _layer_block(
                "L3",
                "Network — Addressing & Routing",
                l3_tone,
                l3_label,
                _kv_row("IPv4 Address", f'{_copy_code(ip_addr)} <span class="muted">Mask {_esc(mask)} / MTU {_esc(mtu_val)}</span>')
                + _kv_row(
                    "Default Gateway",
                    f'{_copy_code(gw_ip)} {_pill("Ping OK" if gw_ping else "No response", "ok" if gw_ping else "crit")}',
                )
                + _kv_row(
                    "Internet Reachability (8.8.8.8)",
                    _pill("Reachable", "ok", "check") if ext_ping else _pill("Unreachable", "crit", "crit"),
                )
                + (_kv_row("Route (Traceroute)", hops_html) if hops_html else ""),
            ),
            _layer_block(
                "L2",
                "Data Link — Interface & ARP Table",
                l2_tone,
                l2_label,
                _kv_row("Adapter & MAC", f"<strong>{_esc(adapter)}</strong> {_copy_code(mac)}")
                + _kv_row(
                    "IP Assignment",
                    f"{_esc(dhcp_str)}" + (f' <span class="muted">Server:</span> {_copy_code(dhcp_srv)}' if dhcp_srv and str(dhcp_srv).upper() != "N/A" else ""),
                )
                + _kv_row("Gateway MAC (ARP)", _copy_code(arp_gw))
                + wifi_row,
            ),
            _layer_block(
                "L1",
                "Physical — Link & Media",
                l1_tone,
                l1_label,
                _kv_row("Operational state", f"<strong>{_esc(oper_st)}</strong> <span class=\"muted\">Speed: {_esc(link_spd)}</span>")
                + _kv_row(
                    "Carrier detection",
                    _pill("Connected", "ok", "check") if carrier_ok else _pill("Disconnected", "crit", "crit"),
                ),
            ),
        ]
    )

    return f"""
    <section id="sec-network" class="section">
        <div class="section-head">
            <div class="section-title-group">
                <span class="section-icon">{svg_icon("layers", 18)}</span>
                <div>
                    <h2>Network Stack (OSI Model)</h2>
                    <p class="section-desc">Top-down Layer 7 to Layer 1 inspection to isolate the exact fault domain</p>
                </div>
            </div>
        </div>
        {captive_banner}
        <div class="osi-ladder">
            {layers_html}
        </div>
    </section>
    """


def _render_hardware_section(hw: Dict[str, Any], hw_audit: Dict[str, Any], os_type: str) -> str:
    """Render host identity and deep subsystem hardware audit."""
    has_hw = bool(hw)
    has_audit = bool(
        hw_audit
        and any(k in hw_audit for k in ("system", "cpu", "memory", "storage", "graphics", "battery"))
    )
    if not has_hw and not has_audit:
        return ""

    sys_info = hw_audit.get("system", {}) if isinstance(hw_audit.get("system"), dict) else {}
    cpu_info = hw_audit.get("cpu", {}) if isinstance(hw_audit.get("cpu"), dict) else {}
    mem_info = hw_audit.get("memory", {}) if isinstance(hw_audit.get("memory"), dict) else {}
    storage_info = hw_audit.get("storage", {}) if isinstance(hw_audit.get("storage"), dict) else {}
    graphics_info = hw_audit.get("graphics", []) if isinstance(hw_audit.get("graphics"), list) else []
    battery_info = hw_audit.get("battery") if isinstance(hw_audit.get("battery"), dict) else None

    # Unified identity (prefers hardware_audit.system, falls back to hardware)
    mfr = sys_info.get("manufacturer") or hw.get("manufacturer") or hw.get("mfr") or ""
    model = sys_info.get("model") or hw.get("model") or ""
    equip_str = f"{mfr} {model}".strip() or "Unidentified host"
    serial = sys_info.get("serial") or hw.get("serial") or hw.get("serial_number")
    os_name = sys_info.get("os_name") or hw.get("os_name") or hw.get("os") or _format_os(os_type)
    os_ver = sys_info.get("os_build") or sys_info.get("kernel") or hw.get("os_version") or hw.get("ver") or hw.get("kernel") or hw.get("os_build") or ""
    os_full = f"{os_name} {os_ver}".strip()

    b_mfr = sys_info.get("board_mfr") or ""
    b_prod = sys_info.get("board_product") or ""
    board_str = f"{b_mfr} {b_prod}".strip()
    bios_v = sys_info.get("bios_version")
    bios_d = sys_info.get("bios_date")
    bios_str = f"{bios_v} ({bios_d})" if bios_v and bios_d else (str(bios_v) if bios_v else "")

    identity_rows = [
        _kv_row("Device", f"<strong>{_esc(equip_str)}</strong>"),
        _kv_row("Serial Number", _copy_code(serial)),
        _kv_row("Operating System", _esc(os_full)),
    ]
    if board_str:
        identity_rows.append(_kv_row("Motherboard", _esc(board_str)))
    if bios_str:
        identity_rows.append(_kv_row("BIOS / UEFI Firmware", f"<code>{_esc(bios_str)}</code>"))

    if not has_audit:
        # Only summarized hardware info available
        cpu_m = hw.get("cpu_model") or hw.get("cpu") or "Not reported"
        ram_tot = hw.get("ram_total_gb") or hw.get("ram_gb")
        ram_free = hw.get("ram_free_gb")
        ram_str = (
            f"{ram_tot} GB total ({ram_free} GB free)"
            if ram_tot is not None and ram_free is not None
            else (f"{ram_tot} GB" if ram_tot is not None else "Not reported")
        )
        identity_rows.append(_kv_row("Processor", _esc(cpu_m)))
        identity_rows.append(_kv_row("RAM Memory", _esc(ram_str)))

    if battery_info and battery_info.get("present"):
        ch = _safe_float(battery_info.get("charge_pct")) or 0.0
        st = str(battery_info.get("status") or "Connected")
        b_tone = "ok" if ch > 30 else ("warn" if ch > 15 else "crit")
        identity_rows.append(
            _kv_row(
                "Battery",
                f'<div class="inline-meter">{_pill(f"{ch:g}%", b_tone, "battery")} <span class="muted">{_esc(st)}</span></div>',
            )
        )

    subsystems_html = ""
    if has_audit:
        # CPU
        c_name = cpu_info.get("name") or hw.get("cpu_model") or "Not reported"
        c_cores = cpu_info.get("cores")
        c_threads = cpu_info.get("threads")
        c_load = _safe_float(cpu_info.get("load_pct")) or 0.0
        c_tone = "crit" if c_load > 90 else ("warn" if c_load > 75 else "ok")
        c_mhz = cpu_info.get("current_mhz") or cpu_info.get("max_mhz")
        c_max = cpu_info.get("max_mhz")
        c_freq_parts: List[str] = []
        if c_cores is not None:
            c_freq_parts.append(f"{c_cores} cores" + (f" / {c_threads} threads" if c_threads else ""))
        if c_mhz:
            if c_max and c_max != c_mhz:
                c_freq_parts.append(f"{c_mhz} MHz (max {c_max} MHz)")
            else:
                c_freq_parts.append(f"{c_mhz} MHz")

        c_temp = _safe_float(cpu_info.get("temp_c"))
        temp_row = ""
        if c_temp is not None and c_temp > 0:
            t_tone = "crit" if c_temp > 85 else ("warn" if c_temp > 75 else "ok")
            throttle_note = (
                ' <span class="tone-crit">Thermal throttling risk</span>'
                if c_temp > 85
                else ""
            )
            temp_row = _kv_row(
                "Temperature",
                f'{_pill(f"{c_temp:g} °C", t_tone, "thermometer")}{throttle_note}',
            )

        cpu_block = f"""
        <div class="subpanel">
            <div class="subpanel-head">
                <span class="subpanel-icon">{svg_icon("cpu", 16)}</span>
                <h3>Processor &amp; Thermals</h3>
            </div>
            <dl class="kv-grid">
                {_kv_row("Model", f"<strong>{_esc(c_name)}</strong>")}
                {_kv_row("Architecture & Clock", _esc(" — ".join(c_freq_parts) if c_freq_parts else "Not reported"))}
                {_kv_row("Current Load", f'<div class="bar-value"><span>{_pill(f"{c_load:g}%", c_tone)}</span>{_meter(c_load, c_tone)}</div>')}
                {temp_row}
            </dl>
        </div>
        """

        # RAM Memory
        m_tot = mem_info.get("total_gb", 0)
        m_used = mem_info.get("used_gb", 0)
        m_free = mem_info.get("free_gb", 0)
        m_pct = _safe_float(mem_info.get("usage_pct")) or 0.0
        m_tone = "crit" if m_pct > 90 else ("warn" if m_pct > 80 else "ok")
        slots_used = mem_info.get("slots_used")
        slots_tot = mem_info.get("slots_total")
        slots_row = (
            _kv_row("Populated Slots", f"{slots_used} of {slots_tot} available")
            if slots_tot
            else ""
        )

        dimms = mem_info.get("dimms", [])
        dimms_row = ""
        if isinstance(dimms, list) and dimms:
            dimm_items: List[str] = []
            for d in dimms:
                if isinstance(d, dict):
                    d_slot = _esc(d.get("slot") or "DIMM")
                    d_sz = _esc(d.get("size_gb") or "?")
                    d_spd = f" @ {_esc(d.get('speed_mhz'))} MHz" if d.get("speed_mhz") else ""
                    d_mfr = f" ({_esc(d.get('mfr'))})" if d.get("mfr") else ""
                    dimm_items.append(
                        f'<li><code>{d_slot}</code> <strong>{d_sz} GB</strong>{d_spd}<span class="muted">{d_mfr}</span></li>'
                    )
            if dimm_items:
                dimms_row = _kv_row("Installed Modules", f'<ul class="compact-list">{"".join(dimm_items)}</ul>')

        mem_block = f"""
        <div class="subpanel">
            <div class="subpanel-head">
                <span class="subpanel-icon">{svg_icon("memory", 16)}</span>
                <h3>RAM Memory</h3>
            </div>
            <dl class="kv-grid">
                {_kv_row("Capacity", f"<strong>{_esc(m_used)} GB used</strong> of {_esc(m_tot)} GB ({_esc(m_free)} GB free)")}
                {_kv_row("Utilization", f'<div class="bar-value"><span>{_pill(f"{m_pct:g}%", m_tone)}</span>{_meter(m_pct, m_tone)}</div>')}
                {slots_row}
                {dimms_row}
            </dl>
        </div>
        """

        # Storage & SMART
        p_drives = storage_info.get("physical_drives", [])
        drives_html = ""
        if isinstance(p_drives, list) and p_drives:
            drive_items: List[str] = []
            for pd in p_drives:
                if isinstance(pd, dict):
                    pd_name = _esc(pd.get("model") or pd.get("name") or "Physical drive")
                    pd_sz = pd.get("size_gb") or pd.get("size") or "N/A"
                    sz_str = f"{pd_sz} GB" if isinstance(pd_sz, (int, float)) else str(pd_sz)
                    pd_bus = pd.get("bus") or ""
                    rot = pd.get("rotational")
                    media = "HDD" if rot is True else ("SSD / NVMe" if rot is False else "")
                    meta_bits = [b for b in (sz_str, pd_bus, media) if b]
                    smart = pd.get("smart_fail")
                    smart_badge = ""
                    if smart is True:
                        smart_badge = _pill("SMART Failure", "crit", "crit")
                    elif smart is False:
                        smart_badge = _pill("SMART Healthy", "ok", "check")
                    drive_items.append(
                        '<li class="drive-item">'
                        f'<div><strong>{pd_name}</strong><div class="muted">{_esc(" / ".join(meta_bits))}</div></div>'
                        f"<div>{smart_badge}</div>"
                        "</li>"
                    )
            drives_html = f'<ul class="drive-list">{"".join(drive_items)}</ul>'

        vols = storage_info.get("volumes", [])
        vol_rows: List[str] = []
        if isinstance(vols, list) and vols:
            for v in vols:
                if isinstance(v, dict):
                    v_drv = _esc(v.get("drive") or v.get("mount") or "Volume")
                    v_fs = _esc(v.get("fs") or "")
                    v_sz = v.get("size_gb") or v.get("size") or "?"
                    v_free = v.get("free_gb") or v.get("free") or "?"
                    free_pct = _safe_float(v.get("free_pct"))
                    use_pct = _safe_float(v.get("use_pct"))

                    if free_pct is not None:
                        used_pct = max(0.0, min(100.0, 100.0 - free_pct))
                        v_tone = "crit" if free_pct < 5 else ("warn" if free_pct < 10 else "ok")
                        v_label = "Critical" if free_pct < 5 else ("Low space" if free_pct < 10 else f"{free_pct:g}% free")
                        cap_text = f"{v_free} GB free of {v_sz} GB"
                    elif use_pct is not None:
                        used_pct = max(0.0, min(100.0, use_pct))
                        rem = 100.0 - used_pct
                        v_tone = "crit" if rem < 5 else ("warn" if rem < 10 else "ok")
                        v_label = f"{used_pct:g}% used"
                        cap_text = f"{v_free} free of {v_sz}"
                    else:
                        used_pct = 0.0
                        v_tone = "neutral"
                        v_label = "Mounted"
                        cap_text = f"{v_free} free of {v_sz}"

                    fs_badge = f' <span class="muted">({v_fs})</span>' if v_fs else ""
                    vol_rows.append(
                        '<div class="volume-row">'
                        f'<div class="volume-top"><span><code>{v_drv}</code>{fs_badge}</span>{_pill(v_label, v_tone)}</div>'
                        f"{_meter(used_pct, v_tone)}"
                        f'<div class="volume-sub">{_esc(cap_text)}</div>'
                        "</div>"
                    )

        storage_block = ""
        if drives_html or vol_rows:
            storage_block = f"""
            <div class="subpanel">
                <div class="subpanel-head">
                    <span class="subpanel-icon">{svg_icon("drive", 16)}</span>
                    <h3>Storage &amp; SMART Health</h3>
                </div>
                {drives_html}
                {f'<div class="volume-list">{"".join(vol_rows)}</div>' if vol_rows else ''}
            </div>
            """

        # Graphics
        gpu_block = ""
        if graphics_info:
            gpu_items: List[str] = []
            for g in graphics_info:
                if isinstance(g, dict):
                    g_name = _esc(g.get("name") or "Video adapter")
                    details: List[str] = []
                    if g.get("vram_mb"):
                        details.append(f"VRAM {g['vram_mb']} MB")
                    if g.get("driver"):
                        details.append(f"Driver {g['driver']}")
                    if g.get("res"):
                        details.append(str(g["res"]))
                    gpu_items.append(
                        f'<li><strong>{g_name}</strong>'
                        + (f'<div class="muted">{_esc(" — ".join(details))}</div>' if details else "")
                        + "</li>"
                    )
            if gpu_items:
                gpu_block = f"""
                <div class="subpanel">
                    <div class="subpanel-head">
                        <span class="subpanel-icon">{svg_icon("monitor", 16)}</span>
                        <h3>Graphics &amp; Display</h3>
                    </div>
                    <ul class="compact-list">{"".join(gpu_items)}</ul>
                </div>
                """

        subsystems_html = f'<div class="subsystem-grid">{cpu_block}{mem_block}{storage_block}{gpu_block}</div>'

    return f"""
    <section id="sec-hardware" class="section">
        <div class="section-head">
            <div class="section-title-group">
                <span class="section-icon">{svg_icon("cpu", 18)}</span>
                <div>
                    <h2>Host &amp; Hardware</h2>
                    <p class="section-desc">Physical host identity, firmware, and core subsystem status</p>
                </div>
            </div>
        </div>
        <div class="identity-box">
            <dl class="kv-grid kv-two-col">
                {"".join(identity_rows)}
            </dl>
        </div>
        {subsystems_html}
    </section>
    """


def _render_security_section(malware_audit: Dict[str, Any]) -> str:
    """Render security triage: defenses, processes, persistence, and sockets."""
    if not malware_audit or not any(
        k in malware_audit
        for k in ("defenses", "suspicious_processes", "persistence", "network_c2", "recent_artifacts", "threat_score", "threat_level")
    ):
        return ""

    th_lvl = str(malware_audit.get("threat_level") or "LOW").upper()
    th_score = malware_audit.get("threat_score", 0)
    if th_lvl in ("CRITICAL", "HIGH", "CRITICO", "CRÍTICO", "ALTO"):
        th_tone, th_text, sec_icon = "crit", "Critical level", "shield-alert"
    elif th_lvl in ("MEDIUM", "MEDIO", "WARN", "WARNING"):
        th_tone, th_text, sec_icon = "warn", "Medium level", "shield-alert"
    else:
        th_tone, th_text, sec_icon = "ok", "Low level", "shield"

    defs = malware_audit.get("defenses", {}) if isinstance(malware_audit.get("defenses"), dict) else {}
    av_name = str(defs.get("antivirus_name") or "None detected")
    av_act = bool(defs.get("antivirus_active", False))
    fw = defs.get("firewall_enabled")
    sec_mod = defs.get("security_module")

    net_c2 = malware_audit.get("network_c2", {}) if isinstance(malware_audit.get("network_c2"), dict) else {}
    hosts_hijack = bool(net_c2.get("hosts_file_hijack", False))

    defense_rows = [
        _kv_row("Heuristic Assessment", f'{_pill(th_text, th_tone, sec_icon)} <span class="muted">Score: <strong>{_esc(th_score)} pts</strong></span>'),
        _kv_row("Antivirus", f"<strong>{_esc(av_name)}</strong> {_pill('Active', 'ok', 'check') if av_act else _pill('Inactive', 'crit', 'crit')}"),
        _kv_row(
            "Firewall",
            (_pill("Enabled", "ok", "check") if fw else _pill("Disabled", "crit", "crit"))
            if fw is not None
            else _pill("Not reported", "warn"),
        ),
        _kv_row(
            "Hosts File Integrity",
            _pill("Altered or hijacked", "crit", "crit") if hosts_hijack else _pill("Clean", "ok", "check"),
        ),
    ]
    if sec_mod:
        defense_rows.append(_kv_row("Security Module", f"<strong>{_esc(sec_mod)}</strong>"))

    # Suspicious processes
    susp_procs = malware_audit.get("suspicious_processes", []) if isinstance(malware_audit.get("suspicious_processes"), list) else []
    if susp_procs:
        proc_cards: List[str] = []
        for p in susp_procs:
            if isinstance(p, dict):
                p_pid = p.get("pid", "?")
                p_n = _esc(p.get("name") or "process")
                p_path = p.get("path") or ""
                p_rsn = _esc(p.get("reason") or "Anomalous behavior")
                proc_cards.append(
                    '<li class="alert-item">'
                    f'<div class="alert-item-head">{_pill(f"PID {p_pid}", "crit")} <strong>{p_n}</strong></div>'
                    f'<div class="alert-item-path">{_copy_code(p_path)}</div>'
                    f'<div class="alert-item-reason">Reason: {p_rsn}</div>'
                    "</li>"
                )
        procs_html = f'<ul class="alert-list">{"".join(proc_cards)}</ul>'
    else:
        procs_html = f'<div class="clean-state">{svg_icon("check", 16)} <span>No suspicious processes or execution from temporary folders.</span></div>'

    # Persistence
    persist = malware_audit.get("persistence", []) if isinstance(malware_audit.get("persistence"), list) else []
    if persist:
        p_items: List[str] = []
        for pr in persist:
            if isinstance(pr, dict):
                pr_t = _esc(pr.get("type") or "Startup")
                pr_n = _esc(pr.get("name") or "Entry")
                pr_p = pr.get("path") or ""
                pr_loc = f' <span class="muted">({_esc(pr.get("location"))})</span>' if pr.get("location") else ""
                p_items.append(
                    '<li class="entry-item">'
                    f'<div>{_pill(pr_t, "neutral")} <strong>{pr_n}</strong>{pr_loc}</div>'
                    f'<div class="entry-path">{_copy_code(pr_p)}</div>'
                    "</li>"
                )
        persist_html = f'<ul class="entry-list">{"".join(p_items)}</ul>'
    else:
        persist_html = f'<div class="clean-state">{svg_icon("check", 16)} <span>No automatic persistence entries recorded.</span></div>'

    # Established connections and listening ports
    conns = net_c2.get("established_connections", []) if isinstance(net_c2.get("established_connections"), list) else []
    if conns:
        c_items: List[str] = []
        for c in conns:
            if isinstance(c, dict):
                rip = c.get("remote_ip") or ""
                rport = c.get("remote_port", 0)
                proc = _esc(c.get("process") or "unknown")
                is_susp = bool(c.get("suspicious", False))
                badge = _pill("Suspicious", "crit", "crit") if is_susp else _pill("Active", "neutral")
                c_items.append(
                    f'<li class="entry-item"><div>{badge} {_copy_code(f"{rip}:{rport}")} '
                    f'<span class="muted">Process: {proc}</span></div></li>'
                )
        conns_html = f'<ul class="entry-list">{"".join(c_items)}</ul>'
    else:
        conns_html = f'<div class="clean-state">{svg_icon("check", 16)} <span>No active external outbound connections captured.</span></div>'

    l_ports = net_c2.get("listening_ports", []) if isinstance(net_c2.get("listening_ports"), list) else []
    ports_html = ""
    if l_ports:
        port_chips: List[str] = []
        for lp in l_ports:
            if isinstance(lp, dict):
                port_num = lp.get("port", "?")
                proc_lbl = f" ({_esc(lp['process'])})" if lp.get("process") else ""
                port_chips.append(f'<span class="port-chip"><code>:{_esc(port_num)}</code>{proc_lbl}</span>')
            else:
                port_chips.append(f'<span class="port-chip"><code>:{_esc(lp)}</code></span>')
        ports_html = (
            '<div class="sub-block">'
            "<h4>Listening Ports</h4>"
            f'<div class="chip-wrap">{"".join(port_chips)}</div>'
            "</div>"
        )

    # Recent temporary artifacts
    recent_art = malware_audit.get("recent_artifacts", []) if isinstance(malware_audit.get("recent_artifacts"), list) else []
    if recent_art:
        art_items: List[str] = []
        for a in recent_art:
            if isinstance(a, dict):
                a_n = _esc(a.get("name") or "file")
                a_p = a.get("path") or ""
                a_sz = _esc(a.get("size_kb", 0))
                a_dt = _esc(a.get("date") or "")
                art_items.append(
                    '<li class="entry-item">'
                    f'<div><strong>{a_n}</strong> <span class="muted">{a_sz} KB — {a_dt}</span></div>'
                    f'<div class="entry-path">{_copy_code(a_p)}</div>'
                    "</li>"
                )
        art_html = f'<ul class="entry-list">{"".join(art_items)}</ul>'
    else:
        art_html = f'<div class="clean-state">{svg_icon("check", 16)} <span>No recent binaries found in temporary folders (&lt; 7 days).</span></div>'

    return f"""
    <section id="sec-security" class="section">
        <div class="section-head">
            <div class="section-title-group">
                <span class="section-icon">{svg_icon(sec_icon, 18)}</span>
                <div>
                    <h2>Security &amp; Threat Analysis</h2>
                    <p class="section-desc">Active defenses, in-memory processes, persistence, and network activity</p>
                </div>
            </div>
        </div>
        <div class="identity-box">
            <dl class="kv-grid kv-two-col">
                {"".join(defense_rows)}
            </dl>
        </div>
        <div class="subsystem-grid">
            <div class="subpanel">
                <div class="subpanel-head">
                    <span class="subpanel-icon">{svg_icon("terminal", 16)}</span>
                    <h3>In-Memory Processes</h3>
                </div>
                {procs_html}
            </div>
            <div class="subpanel">
                <div class="subpanel-head">
                    <span class="subpanel-icon">{svg_icon("clock", 16)}</span>
                    <h3>Persistence &amp; Startup</h3>
                </div>
                {persist_html}
            </div>
            <div class="subpanel">
                <div class="subpanel-head">
                    <span class="subpanel-icon">{svg_icon("globe", 16)}</span>
                    <h3>Sockets &amp; Network Connections</h3>
                </div>
                {conns_html}
                {ports_html}
            </div>
            <div class="subpanel">
                <div class="subpanel-head">
                    <span class="subpanel-icon">{svg_icon("file-code", 16)}</span>
                    <h3>Recent Temporary Artifacts</h3>
                </div>
                {art_html}
            </div>
        </div>
    </section>
    """


def _render_limited_banner(limited_checks: Any) -> str:
    """Display a subtle notice if certain probes required elevated privileges or timed out."""
    items = [str(x).strip() for x in (limited_checks or []) if str(x).strip()] if isinstance(limited_checks, list) else []
    if not items:
        return ""
    joined = ", ".join(items)
    return (
        '<div class="clean-state" style="margin-top:10px">'
        f'{svg_icon("info", 15)} <span>Probes limited by permissions/time: {_esc(joined)}</span>'
        "</div>"
    )


def _render_performance_section(perf_audit: Dict[str, Any]) -> str:
    """Render detailed performance report: processes, startup, and paging."""
    if not isinstance(perf_audit, dict) or not perf_audit:
        return ""

    cpu_pct = _safe_float(perf_audit.get("cpu_percent")) or 0.0
    ram_pct = _safe_float(perf_audit.get("ram_percent")) or 0.0
    swp_pct = _safe_float(perf_audit.get("swap_percent")) or 0.0
    up_h = _safe_float(perf_audit.get("uptime_hours")) or 0.0
    l1 = perf_audit.get("load_1m")
    l5 = perf_audit.get("load_5m")
    l15 = perf_audit.get("load_15m")

    summary_rows = [
        _kv_row("Uptime", f"<strong>{up_h:g} hours</strong> ({_esc(perf_audit.get('last_boot') or 'N/A')})"),
        _kv_row("CPU Load / Cores", f"<strong>{cpu_pct:g}%</strong> ({_esc(perf_audit.get('cpu_cores') or '?')} cores)"),
        _kv_row("RAM Memory", f"<strong>{ram_pct:g}%</strong> ({_esc(perf_audit.get('ram_used_gb', '?'))} / {_esc(perf_audit.get('ram_total_gb', '?'))} GB)"),
        _kv_row("Swap / PageFile", f"<strong>{swp_pct:g}%</strong> ({_esc(perf_audit.get('swap_used_mb', 0))} / {_esc(perf_audit.get('swap_total_mb', 0))} MB)"),
        _kv_row("Power Plan", f"<strong>{_esc(perf_audit.get('power_plan') or 'N/A')}</strong>"),
        _kv_row("Startup Items", f"<strong>{_esc(perf_audit.get('startup_count', 0))}</strong>"),
    ]
    if l1 is not None:
        summary_rows.append(_kv_row("Load Average (1/5/15m)", f"<code>{_esc(l1)} / {_esc(l5)} / {_esc(l15)}</code>"))
    boot_t = str(perf_audit.get("boot_time") or "")
    if boot_t and boot_t != "N/A":
        summary_rows.append(_kv_row("Boot Time", f"<strong>{_esc(boot_t)}</strong>"))

    def _proc_list_html(items: Any, empty_msg: str) -> str:
        if not isinstance(items, list) or not items:
            return f'<div class="clean-state">{svg_icon("info", 15)} <span>{_esc(empty_msg)}</span></div>'
        rows: List[str] = []
        for p in items:
            if not isinstance(p, dict):
                continue
            p_nm = _esc(p.get("name") or "proc")
            p_pid = _esc(p.get("pid", "?"))
            p_cpu = _esc(p.get("cpu", 0))
            p_ram = _esc(p.get("ram_mb", 0))
            rows.append(
                '<li class="entry-item">'
                f'<div><strong>{p_nm}</strong> {_pill(f"PID {p_pid}", "neutral")}</div>'
                f'<div class="muted">CPU: <strong>{p_cpu}</strong> · RAM: <strong>{p_ram} MB</strong></div>'
                "</li>"
            )
        return f'<ul class="entry-list">{"".join(rows)}</ul>' if rows else f'<div class="clean-state">{_esc(empty_msg)}</div>'

    top_cpu_html = _proc_list_html(perf_audit.get("top_cpu_procs"), "No CPU process data available.")
    top_ram_html = _proc_list_html(perf_audit.get("top_ram_procs"), "No RAM process data available.")

    startup_items = perf_audit.get("startup_items") if isinstance(perf_audit.get("startup_items"), list) else []
    if startup_items:
        st_rows: List[str] = []
        for it in startup_items:
            if not isinstance(it, dict):
                continue
            st_rows.append(
                '<li class="entry-item">'
                f'<div><strong>{_esc(it.get("name") or "Startup")}</strong></div>'
                f'<div class="entry-path">{_copy_code(it.get("command") or "")}</div>'
                "</li>"
            )
        startup_html = f'<ul class="entry-list">{"".join(st_rows)}</ul>'
    else:
        startup_html = f'<div class="clean-state">{svg_icon("check", 15)} <span>No heavy startup programs recorded.</span></div>'

    slow_units = perf_audit.get("slow_boot_units") if isinstance(perf_audit.get("slow_boot_units"), list) else []
    zomb = int(_safe_float(perf_audit.get("zombie_procs")) or 0)
    iow = int(_safe_float(perf_audit.get("io_wait_procs")) or 0)
    oom = int(_safe_float(perf_audit.get("oom_kills_recent")) or 0)
    health_rows = [
        _kv_row("Zombie Processes (Z)", _pill(str(zomb), "warn" if zomb > 0 else "ok")),
        _kv_row("I/O Blocked (D)", _pill(str(iow), "warn" if iow >= 3 else "ok")),
        _kv_row("OOM-Killer Events", _pill(str(oom), "crit" if oom > 0 else "ok")),
    ]
    if slow_units:
        joined_u = ", ".join(str(u) for u in slow_units[:5])
        health_rows.append(_kv_row("Slow Boot Services", f"<code>{_esc(joined_u)}</code>"))

    return f"""
    <section id="sec-performance" class="section">
        <div class="section-head">
            <div class="section-title-group">
                <span class="section-icon">{svg_icon("gauge", 18)}</span>
                <div>
                    <h2>Performance &amp; Bottlenecks</h2>
                    <p class="section-desc">Top resource consumers, paging, startup load, and system pressure</p>
                </div>
            </div>
        </div>
        <div class="identity-box">
            <dl class="kv-grid kv-two-col">
                {"".join(summary_rows)}
            </dl>
            {_render_limited_banner(perf_audit.get("limited_checks"))}
        </div>
        <div class="subsystem-grid">
            <div class="subpanel">
                <div class="subpanel-head">
                    <span class="subpanel-icon">{svg_icon("cpu", 16)}</span>
                    <h3>Top Processes by CPU</h3>
                </div>
                {top_cpu_html}
            </div>
            <div class="subpanel">
                <div class="subpanel-head">
                    <span class="subpanel-icon">{svg_icon("memory", 16)}</span>
                    <h3>Top Processes by RAM</h3>
                </div>
                {top_ram_html}
            </div>
            <div class="subpanel">
                <div class="subpanel-head">
                    <span class="subpanel-icon">{svg_icon("clock", 16)}</span>
                    <h3>Auto Startup</h3>
                </div>
                {startup_html}
            </div>
            <div class="subpanel">
                <div class="subpanel-head">
                    <span class="subpanel-icon">{svg_icon("diagnosis", 16)}</span>
                    <h3>Process &amp; Boot Health</h3>
                </div>
                <dl class="kv-grid">{"".join(health_rows)}</dl>
            </div>
        </div>
    </section>
    """


def _render_stability_section(stab_audit: Dict[str, Any]) -> str:
    """Render stability report: BSODs, unexpected shutdowns, crashes, drivers, and services."""
    if not isinstance(stab_audit, dict) or not stab_audit:
        return ""

    bsod = int(_safe_float(stab_audit.get("bsod_count")) or 0)
    unexp = int(_safe_float(stab_audit.get("unexpected_shutdowns")) or 0)
    reb = bool(stab_audit.get("reboot_pending", False))
    ro_mounts = stab_audit.get("readonly_mounts") if isinstance(stab_audit.get("readonly_mounts"), list) else []
    failed_svcs = stab_audit.get("failed_services") if isinstance(stab_audit.get("failed_services"), list) else []
    drv_errs = stab_audit.get("driver_errors") if isinstance(stab_audit.get("driver_errors"), list) else []
    sys_ev = stab_audit.get("critical_system_events") if isinstance(stab_audit.get("critical_system_events"), list) else []
    dumps = stab_audit.get("minidumps") if isinstance(stab_audit.get("minidumps"), list) else []
    app_cr = stab_audit.get("app_crashes") if isinstance(stab_audit.get("app_crashes"), list) else []
    cdumps = stab_audit.get("coredumps") if isinstance(stab_audit.get("coredumps"), list) else []
    k_errs = stab_audit.get("kernel_errors") if isinstance(stab_audit.get("kernel_errors"), list) else []

    summary_rows = [
        _kv_row("Blue Screens (BSOD)", _pill(str(bsod), "crit" if bsod > 0 else "ok")),
        _kv_row("Unexpected Shutdowns", _pill(str(unexp), "crit" if unexp > 0 else "ok")),
        _kv_row("Failed / Stopped Services", _pill(str(len(failed_svcs)), "warn" if failed_svcs else "ok")),
        _kv_row("Devices with Errors", _pill(str(len(drv_errs)), "warn" if drv_errs else "ok")),
        _kv_row("Pending Reboot", _pill("Required" if reb else "No", "warn" if reb else "ok")),
        _kv_row("Read-Only Mounts (ro)", _pill(", ".join(str(m) for m in ro_mounts) if ro_mounts else "None", "crit" if ro_mounts else "ok")),
    ]

    crash_items: List[str] = []
    for d in dumps:
        if isinstance(d, dict):
            crash_items.append(
                f'<li class="alert-item"><div class="alert-item-head">{_pill("Minidump", "crit")} <strong>{_esc(d.get("name"))}</strong></div>'
                f'<div class="muted">Date: {_esc(d.get("date"))}</div></li>'
            )
    for ev in sys_ev:
        if isinstance(ev, dict):
            ev_id = ev.get("id", "?")
            crash_items.append(
                f'<li class="alert-item"><div class="alert-item-head">{_pill(f"Event {ev_id}", "crit")} <strong>{_esc(ev.get("source"))}</strong></div>'
                f'<div class="alert-item-reason">{_esc(ev.get("date"))} — {_esc(ev.get("message"))}</div></li>'
            )
    for ac in app_cr:
        if isinstance(ac, dict):
            crash_items.append(
                f'<li class="entry-item"><div>{_pill("App Crash", "warn")} <strong>{_esc(ac.get("app"))}</strong> <span class="muted">{_esc(ac.get("date"))}</span></div>'
                f'<div class="muted">{_esc(ac.get("detail"))}</div></li>'
            )
    for cd in cdumps:
        if isinstance(cd, dict):
            sig = cd.get("signal", "?")
            crash_items.append(
                f'<li class="entry-item"><div>{_pill(f"Signal {sig}", "warn")} <strong>{_esc(cd.get("app"))}</strong></div>'
                f'<div class="muted">{_esc(cd.get("date"))}</div></li>'
            )
    crashes_html = (
        f'<ul class="alert-list">{"".join(crash_items)}</ul>'
        if crash_items
        else f'<div class="clean-state">{svg_icon("check", 15)} <span>No BSODs, abrupt shutdowns, or critical crashes recorded recently.</span></div>'
    )

    svc_items: List[str] = []
    for s in failed_svcs:
        svc_items.append(f'<li class="entry-item"><div>{_pill("Service", "warn")} <code>{_esc(s)}</code></div></li>')
    for de in drv_errs:
        if isinstance(de, dict):
            code = de.get("code", "?")
            svc_items.append(
                f'<li class="alert-item"><div class="alert-item-head">{_pill(f"Code {code}", "warn")} <strong>{_esc(de.get("name"))}</strong></div>'
                f'<div class="entry-path">{_copy_code(de.get("device_id") or "")}</div></li>'
            )
    svcs_html = (
        f'<ul class="entry-list">{"".join(svc_items)}</ul>'
        if svc_items
        else f'<div class="clean-state">{svg_icon("check", 15)} <span>All evaluated services and drivers are operating without errors.</span></div>'
    )

    k_html = (
        '<ul class="entry-list">' + "".join(f'<li class="entry-item"><code>{_esc(line)}</code></li>' for line in k_errs[:8]) + "</ul>"
        if k_errs
        else f'<div class="clean-state">{svg_icon("check", 15)} <span>No critical kernel errors in the current boot.</span></div>'
    )

    return f"""
    <section id="sec-stability" class="section">
        <div class="section-head">
            <div class="section-title-group">
                <span class="section-icon">{svg_icon("diagnosis", 18)}</span>
                <div>
                    <h2>Stability, Faults &amp; Critical Logs</h2>
                    <p class="section-desc">BSODs, unexpected reboots, app crashes, drivers, and failed services</p>
                </div>
            </div>
        </div>
        <div class="identity-box">
            <dl class="kv-grid kv-two-col">
                {"".join(summary_rows)}
            </dl>
            {_render_limited_banner(stab_audit.get("limited_checks"))}
        </div>
        <div class="subsystem-grid">
            <div class="subpanel">
                <div class="subpanel-head">
                    <span class="subpanel-icon">{svg_icon("warn", 16)}</span>
                    <h3>System &amp; Application Faults</h3>
                </div>
                {crashes_html}
            </div>
            <div class="subpanel">
                <div class="subpanel-head">
                    <span class="subpanel-icon">{svg_icon("terminal", 16)}</span>
                    <h3>Services &amp; Drivers</h3>
                </div>
                {svcs_html}
            </div>
            <div class="subpanel">
                <div class="subpanel-head">
                    <span class="subpanel-icon">{svg_icon("file-code", 16)}</span>
                    <h3>Kernel / Boot Events</h3>
                </div>
                {k_html}
            </div>
        </div>
    </section>
    """


def _render_storage_section(stor_audit: Dict[str, Any]) -> str:
    """Render logical storage analysis: volumes, heavy folders, inodes, and FS health."""
    if not isinstance(stor_audit, dict) or not stor_audit:
        return ""

    vols = stor_audit.get("volumes") if isinstance(stor_audit.get("volumes"), list) else []
    inodes = stor_audit.get("inodes") if isinstance(stor_audit.get("inodes"), list) else []
    heavy = stor_audit.get("heavy_folders") if isinstance(stor_audit.get("heavy_folders"), list) else []
    del_open = stor_audit.get("deleted_open_files") if isinstance(stor_audit.get("deleted_open_files"), list) else []
    bl = stor_audit.get("bitlocker") if isinstance(stor_audit.get("bitlocker"), list) else []
    d_errs = stor_audit.get("disk_errors") if isinstance(stor_audit.get("disk_errors"), list) else []
    rb_mb = _safe_float(stor_audit.get("recycle_bin_mb")) or 0.0

    vol_items: List[str] = []
    for v in vols:
        if not isinstance(v, dict):
            continue
        u_pct = _safe_float(v.get("use_pct"))
        if u_pct is None and v.get("free_pct") is not None:
            u_pct = max(0.0, 100.0 - (_safe_float(v.get("free_pct")) or 0.0))
        u_pct = u_pct or 0.0
        tone = "crit" if u_pct >= 95 else ("warn" if u_pct >= 85 else "ok")
        v_name = _esc(v.get("mount") or v.get("drive") or "Volume")
        v_fs = _esc(v.get("fs") or "FS")
        ro_badge = _pill("READ-ONLY", "crit") if v.get("readonly") else ""
        vol_items.append(
            '<li class="entry-item">'
            f'<div><strong>{v_name}</strong> {_pill(v_fs, "neutral")} {_pill(f"{u_pct:g}% used", tone)} {ro_badge}</div>'
            f"{_meter(u_pct, tone)}"
            f'<div class="muted">Free: <strong>{_esc(v.get("free_gb", "?"))} GB</strong> / Total: {_esc(v.get("size_gb", "?"))} GB</div>'
            "</li>"
        )
    vols_html = f'<ul class="entry-list">{"".join(vol_items)}</ul>' if vol_items else '<div class="clean-state">No volumes reported.</div>'

    heavy_items: List[str] = []
    for h in heavy:
        if not isinstance(h, dict):
            continue
        sz = _safe_float(h.get("size_mb")) or 0.0
        sz_str = f"{sz / 1024:.2f} GB" if sz >= 1024 else f"{sz:g} MB"
        heavy_items.append(
            '<li class="entry-item">'
            f'<div><strong>{_esc(h.get("label") or "Folder")}</strong> {_pill(sz_str, "warn" if sz >= 5120 else "info")}</div>'
            f'<div class="entry-path">{_copy_code(h.get("path") or "")}</div>'
            "</li>"
        )
    if rb_mb > 0:
        heavy_items.append(f'<li class="entry-item"><div><strong>Recycle Bin</strong> {_pill(f"{rb_mb:g} MB", "info")}</div></li>')
    heavy_html = (
        f'<ul class="entry-list">{"".join(heavy_items)}</ul>'
        if heavy_items
        else f'<div class="clean-state">{svg_icon("check", 15)} <span>No heavy folders detected in the profile.</span></div>'
    )

    extra_rows: List[str] = []
    for ino in inodes:
        if isinstance(ino, dict):
            ipct = _safe_float(ino.get("iuse_pct")) or 0.0
            i_tone = "crit" if ipct >= 95 else ("warn" if ipct >= 85 else "ok")
            extra_rows.append(_kv_row(f"Inodes {ino.get('mount', '/')}", _pill(f"{ipct:g}% ({ino.get('used', 0)}/{ino.get('total', 0)})", i_tone)))
    for b in bl:
        if isinstance(b, dict):
            b_st = str(b.get("status") or "N/A")
            extra_rows.append(_kv_row(f"BitLocker {b.get('drive', '')}", f"<strong>{_esc(b_st)}</strong> ({_esc(b.get('method') or 'N/A')})"))
    for df_it in del_open:
        if isinstance(df_it, dict):
            df_mb = df_it.get("size_mb", 0)
            extra_rows.append(
                _kv_row(
                    f"Deleted open ({df_it.get('proc', 'proc')})",
                    f'{_pill(f"{df_mb} MB", "warn")} <code>{_esc(df_it.get("path") or "")}</code>',
                )
            )
    extra_html = (
        f'<dl class="kv-grid">{"".join(extra_rows)}</dl>'
        if extra_rows
        else f'<div class="clean-state">{svg_icon("check", 15)} <span>No inode saturation or deleted files holding space open.</span></div>'
    )

    errs_html = (
        '<ul class="alert-list">' + "".join(f'<li class="alert-item"><code>{_esc(e)}</code></li>' for e in d_errs[:6]) + "</ul>"
        if d_errs
        else f'<div class="clean-state">{svg_icon("check", 15)} <span>No disk or filesystem errors in recent logs.</span></div>'
    )

    return f"""
    <section id="sec-storage" class="section">
        <div class="section-head">
            <div class="section-title-group">
                <span class="section-icon">{svg_icon("drive", 18)}</span>
                <div>
                    <h2>Storage &amp; Logical Usage</h2>
                    <p class="section-desc">Volumes, heaviest folders, inodes, encryption, and filesystem health</p>
                </div>
            </div>
        </div>
        <div class="identity-box">
            {_render_limited_banner(stor_audit.get("limited_checks")) or f'<div class="clean-state">{svg_icon("drive", 15)} <span>Evaluated volumes: {len(vols)} · Top folders analyzed: {len(heavy)}</span></div>'}
        </div>
        <div class="subsystem-grid">
            <div class="subpanel">
                <div class="subpanel-head">
                    <span class="subpanel-icon">{svg_icon("drive", 16)}</span>
                    <h3>Partitions &amp; Volumes</h3>
                </div>
                {vols_html}
            </div>
            <div class="subpanel">
                <div class="subpanel-head">
                    <span class="subpanel-icon">{svg_icon("inbox", 16)}</span>
                    <h3>Largest Folders</h3>
                </div>
                {heavy_html}
            </div>
            <div class="subpanel">
                <div class="subpanel-head">
                    <span class="subpanel-icon">{svg_icon("layers", 16)}</span>
                    <h3>Inodes, Encryption &amp; Open Files</h3>
                </div>
                {extra_html}
            </div>
            <div class="subpanel">
                <div class="subpanel-head">
                    <span class="subpanel-icon">{svg_icon("warn", 16)}</span>
                    <h3>Disk &amp; FS Errors</h3>
                </div>
                {errs_html}
            </div>
        </div>
    </section>
    """


def _render_peripherals_section(periph_audit: Dict[str, Any]) -> str:
    """Render printers, print queues, USB devices, audio, cameras, and displays."""
    if not isinstance(periph_audit, dict) or not periph_audit:
        return ""

    sp_svc = str(periph_audit.get("spooler_service") or "Spooler")
    sp_ok = bool(periph_audit.get("spooler_running", False))
    printers = periph_audit.get("printers") if isinstance(periph_audit.get("printers"), list) else []
    jobs = periph_audit.get("print_jobs") if isinstance(periph_audit.get("print_jobs"), list) else []
    usbs = periph_audit.get("usb_devices") if isinstance(periph_audit.get("usb_devices"), list) else []
    pnp_e = periph_audit.get("pnp_errors") if isinstance(periph_audit.get("pnp_errors"), list) else []
    usb_ke = periph_audit.get("usb_kernel_errors") if isinstance(periph_audit.get("usb_kernel_errors"), list) else []
    aud = periph_audit.get("audio_devices") if isinstance(periph_audit.get("audio_devices"), list) else []
    cams = periph_audit.get("cameras") if isinstance(periph_audit.get("cameras"), list) else []
    disps = periph_audit.get("displays") if isinstance(periph_audit.get("displays"), list) else []

    pr_rows: List[str] = []
    for p in printers:
        if not isinstance(p, dict):
            continue
        st = str(p.get("status") or "Normal")
        tone = "crit" if "error" in st.lower() else ("warn" if "offline" in st.lower() else "ok")
        def_tag = _pill("Default", "info") if p.get("default") else ""
        pr_rows.append(
            '<li class="entry-item">'
            f'<div><strong>{_esc(p.get("name"))}</strong> {_pill(st, tone)} {def_tag}</div>'
            f'<div class="entry-path">{_copy_code(p.get("port") or "Local port")}</div>'
            "</li>"
        )
    pr_html = (
        f'<ul class="entry-list">{"".join(pr_rows)}</ul>'
        if pr_rows
        else f'<div class="clean-state">{svg_icon("info", 15)} <span>No printers configured on this host.</span></div>'
    )

    if jobs:
        jb_rows = [
            f'<li class="alert-item"><div class="alert-item-head">{_pill(str(j.get("status") or "Queued"), "warn")} <strong>{_esc(j.get("printer"))}</strong></div>'
            f'<div class="muted">Doc: {_esc(j.get("document"))} (ID: {_esc(j.get("id"))})</div></li>'
            for j in jobs if isinstance(j, dict)
        ]
        jobs_html = f'<ul class="alert-list">{"".join(jb_rows)}</ul>'
    else:
        jobs_html = f'<div class="clean-state">{svg_icon("check", 15)} <span>Print queue clear (no stuck jobs).</span></div>'

    usb_rows: List[str] = []
    for pe in pnp_e:
        if isinstance(pe, dict):
            pe_code = pe.get("code", "?")
            usb_rows.append(
                f'<li class="alert-item"><div class="alert-item-head">{_pill(f"PnP Error {pe_code}", "warn")} <strong>{_esc(pe.get("name"))}</strong></div></li>'
            )
    for ke in usb_ke:
        usb_rows.append(f'<li class="alert-item"><code>{_esc(ke)}</code></li>')
    for u in usbs:
        if isinstance(u, dict):
            usb_rows.append(
                f'<li class="entry-item"><div>{_pill(str(u.get("id") or "USB"), "neutral")} <strong>{_esc(u.get("name"))}</strong></div></li>'
            )
    usb_html = (
        f'<ul class="entry-list">{"".join(usb_rows)}</ul>'
        if usb_rows
        else f'<div class="clean-state">{svg_icon("info", 15)} <span>No additional USB devices detected.</span></div>'
    )

    mm_rows = [
        _kv_row("Print Service", f"<strong>{_esc(sp_svc)}</strong> {_pill('Active', 'ok') if sp_ok else _pill('Stopped', 'crit' if printers else 'info')}"),
        _kv_row("Audio", ", ".join(_esc(a) for a in aud) if aud else '<span class="muted">None detected</span>'),
        _kv_row("Cameras", ", ".join(_esc(c) for c in cams) if cams else '<span class="muted">None detected</span>'),
        _kv_row("Displays", ", ".join(_esc(d) for d in disps) if disps else '<span class="muted">No data</span>'),
    ]

    return f"""
    <section id="sec-peripherals" class="section">
        <div class="section-head">
            <div class="section-title-group">
                <span class="section-icon">{svg_icon("printer", 18)}</span>
                <div>
                    <h2>Peripherals, Printing &amp; Multimedia</h2>
                    <p class="section-desc">Print queues, USB/PnP devices, audio, cameras, and connected displays</p>
                </div>
            </div>
        </div>
        <div class="identity-box">
            <dl class="kv-grid kv-two-col">
                {"".join(mm_rows)}
            </dl>
            {_render_limited_banner(periph_audit.get("limited_checks"))}
        </div>
        <div class="subsystem-grid">
            <div class="subpanel">
                <div class="subpanel-head">
                    <span class="subpanel-icon">{svg_icon("printer", 16)}</span>
                    <h3>Configured Printers</h3>
                </div>
                {pr_html}
            </div>
            <div class="subpanel">
                <div class="subpanel-head">
                    <span class="subpanel-icon">{svg_icon("inbox", 16)}</span>
                    <h3>Print Queue</h3>
                </div>
                {jobs_html}
            </div>
            <div class="subpanel">
                <div class="subpanel-head">
                    <span class="subpanel-icon">{svg_icon("usb", 16)}</span>
                    <h3>USB Devices &amp; PnP Errors</h3>
                </div>
                {usb_html}
            </div>
        </div>
    </section>
    """


def _render_domain_section(dom_audit: Dict[str, Any]) -> str:
    """Render corporate domain status, identity, NTP, network drives, VPN, and certificates."""
    if not isinstance(dom_audit, dict) or not dom_audit:
        return ""

    ident = dom_audit.get("identity") if isinstance(dom_audit.get("identity"), dict) else {}
    direc = dom_audit.get("directory") if isinstance(dom_audit.get("directory"), dict) else {}
    tsync = dom_audit.get("time_sync") if isinstance(dom_audit.get("time_sync"), dict) else {}
    proxy = dom_audit.get("proxy") if isinstance(dom_audit.get("proxy"), dict) else {}
    drives = dom_audit.get("mapped_drives") if isinstance(dom_audit.get("mapped_drives"), list) else []
    vpns = dom_audit.get("vpn_connections") if isinstance(dom_audit.get("vpn_connections"), list) else []
    certs = dom_audit.get("expiring_certs") if isinstance(dom_audit.get("expiring_certs"), list) else []

    tmp_p = bool(ident.get("temp_profile", False))
    dom_j = bool(direc.get("domain_joined", False))
    entra_j = bool(direc.get("entra_joined", False))
    ntp_ok = bool(tsync.get("synchronized", False))
    off_s = _safe_float(tsync.get("offset_seconds")) or 0.0

    id_rows = [
        _kv_row("Active User", f"<strong>{_esc(ident.get('username') or 'N/A')}</strong> {_pill('Admin', 'info') if ident.get('is_admin') else _pill('Standard', 'neutral')}"),
        _kv_row("Local Profile", f"{_copy_code(ident.get('profile_path') or '')} {_pill('TEMP PROFILE', 'crit') if tmp_p else _pill('OK', 'ok')}"),
        _kv_row("Active Directory / Domain", f"<strong>{_esc(direc.get('domain_name') or 'Workgroup')}</strong> {_pill('Joined', 'ok') if dom_j else _pill('Local', 'neutral')}"),
        _kv_row("Entra ID / Cloud", _pill("Joined (SSO/PRT)" if direc.get("sso_prt") else "Joined", "ok") if entra_j else _pill("Not joined", "neutral")),
        _kv_row("Clock & NTP", f"{_pill('Synced', 'ok') if ntp_ok else _pill('Drifted / Unsynced', 'crit' if dom_j else 'warn')} <span class=\"muted\">Source: {_esc(tsync.get('source') or 'N/A')} ({off_s:g}s)</span>"),
        _kv_row("Time Zone", f"<strong>{_esc(tsync.get('timezone') or 'N/A')}</strong>"),
        _kv_row("Corporate Proxy", f"{_pill('Enabled', 'info')} {_copy_code(proxy.get('server') or proxy.get('pac_url') or '')}" if proxy.get("enabled") else _pill("Direct (no proxy)", "ok")),
    ]
    if direc.get("kerberos_principal"):
        k_ok = bool(direc.get("kerberos_valid", False))
        id_rows.append(_kv_row("Kerberos Ticket", f"{_pill('Valid', 'ok') if k_ok else _pill('Expired/Missing', 'warn')} <code>{_esc(direc.get('kerberos_principal'))}</code>"))

    if drives:
        drv_items = []
        for d in drives:
            if not isinstance(d, dict):
                continue
            acc = d.get("accessible")
            drv_items.append(
                '<li class="entry-item">'
                f'<div><strong>{_esc(d.get("name"))}</strong> {_pill(str(d.get("fs") or "NET"), "neutral")} {_pill("Accessible", "ok") if acc else _pill("Unreachable", "warn")}</div>'
                f'<div class="entry-path">{_copy_code(d.get("target") or "")}</div>'
                "</li>"
            )
        drives_html = f'<ul class="entry-list">{"".join(drv_items)}</ul>'
    else:
        drives_html = f'<div class="clean-state">{svg_icon("info", 15)} <span>No mapped network drives or SMB/NFS mounts.</span></div>'

    if vpns:
        vpn_items = [
            f'<li class="entry-item"><div><strong>{_esc(v.get("name"))}</strong> {_pill(str(v.get("type") or "VPN"), "neutral")} {_pill(str(v.get("status") or ""), "ok" if "conn" in str(v.get("status", "")).lower() or "activ" in str(v.get("status", "")).lower() else "info")}</div></li>'
            for v in vpns if isinstance(v, dict)
        ]
        vpn_html = f'<ul class="entry-list">{"".join(vpn_items)}</ul>'
    else:
        vpn_html = f'<div class="clean-state">{svg_icon("info", 15)} <span>No active VPN profiles or tunnels detected.</span></div>'

    if certs:
        cert_items = []
        for c in certs:
            if not isinstance(c, dict):
                continue
            dl = int(_safe_float(c.get("days_left")) or 0)
            c_tone = "crit" if dl <= 0 else "warn"
            c_lbl = "Expired" if dl <= 0 else f"Expires in {dl} days"
            cert_items.append(
                '<li class="alert-item">'
                f'<div class="alert-item-head">{_pill(c_lbl, c_tone)} <strong>{_esc(c.get("expires"))}</strong></div>'
                f'<div class="muted">{_esc(c.get("subject"))}</div>'
                "</li>"
            )
        certs_html = f'<ul class="alert-list">{"".join(cert_items)}</ul>'
    else:
        certs_html = f'<div class="clean-state">{svg_icon("check", 15)} <span>No personal certificates expired or expiring in the next 30 days.</span></div>'

    return f"""
    <section id="sec-domain" class="section">
        <div class="section-head">
            <div class="section-title-group">
                <span class="section-icon">{svg_icon("users", 18)}</span>
                <div>
                    <h2>Domain, Session &amp; Corporate Identity</h2>
                    <p class="section-desc">Active Directory / Entra ID, NTP sync, network shares, VPN, proxy, and certificates</p>
                </div>
            </div>
        </div>
        <div class="identity-box">
            <dl class="kv-grid kv-two-col">
                {"".join(id_rows)}
            </dl>
            {_render_limited_banner(dom_audit.get("limited_checks"))}
        </div>
        <div class="subsystem-grid">
            <div class="subpanel">
                <div class="subpanel-head">
                    <span class="subpanel-icon">{svg_icon("drive", 16)}</span>
                    <h3>Network Drives &amp; Shares</h3>
                </div>
                {drives_html}
            </div>
            <div class="subpanel">
                <div class="subpanel-head">
                    <span class="subpanel-icon">{svg_icon("shield", 16)}</span>
                    <h3>VPN Connections</h3>
                </div>
                {vpn_html}
            </div>
            <div class="subpanel">
                <div class="subpanel-head">
                    <span class="subpanel-icon">{svg_icon("clock", 16)}</span>
                    <h3>Expiring Certificates</h3>
                </div>
                {certs_html}
            </div>
        </div>
    </section>
    """


def _render_switch_section(switch_audit: Dict[str, Any]) -> str:
    """Render dedicated technical panel for managed switches audited via serial console."""
    if not isinstance(switch_audit, dict) or not switch_audit:
        return ""

    category = str(switch_audit.get("category") or "GENERAL").upper()
    category_label = str(switch_audit.get("category_label") or "GENERAL ISSUES")
    support_level = str(switch_audit.get("support_level") or "full").lower()
    support_notice = str(switch_audit.get("support_notice") or "").strip()

    ident = switch_audit.get("identity", {}) if isinstance(switch_audit.get("identity"), dict) else {}
    conn = switch_audit.get("connection", {}) if isinstance(switch_audit.get("connection"), dict) else {}
    health = switch_audit.get("health", {}) if isinstance(switch_audit.get("health"), dict) else {}
    env = health.get("environment", {}) if isinstance(health.get("environment"), dict) else {}
    cpu = health.get("cpu", {}) if isinstance(health.get("cpu"), dict) else {}
    mem = health.get("memory", {}) if isinstance(health.get("memory"), dict) else {}
    poe = switch_audit.get("poe", {}) if isinstance(switch_audit.get("poe"), dict) else {}
    ifaces = switch_audit.get("interfaces", {}) if isinstance(switch_audit.get("interfaces"), dict) else {}
    switching = switch_audit.get("switching", {}) if isinstance(switch_audit.get("switching"), dict) else {}
    logs = switch_audit.get("logging", {}) if isinstance(switch_audit.get("logging"), dict) else {}
    cmd_meta = switch_audit.get("command_meta", {}) if isinstance(switch_audit.get("command_meta"), dict) else {}
    raw_cmds = switch_audit.get("raw_commands", {}) if isinstance(switch_audit.get("raw_commands"), dict) else {}

    priv_pill = (
        _pill("Privileged (#)", "ok", "check")
        if conn.get("privileged")
        else _pill("Read-only (>)", "warn", "warn")
    )
    support_pill = ""
    if support_level == "partial":
        support_pill = f" {_pill('Partial support', 'info')}"
    elif support_level == "fallback":
        support_pill = f" {_pill('Generic mode', 'warn')}"

    conn_desc = f"{conn.get('port', '/dev/ttyUSB0')} @ {conn.get('baudrate', 9600)} bps"

    identity_rows = [
        _kv_row("Vendor / Profile", f"<strong>{_esc(switch_audit.get('vendor_name') or 'Switch')}</strong>{support_pill}"),
        _kv_row("Diagnostic", f"<strong>{_esc(category_label)}</strong>"),
        _kv_row("Model", f"<strong>{_esc(ident.get('model') or 'Not reported')}</strong>"),
        _kv_row("Serial Number", _copy_code(ident.get("serial_number"))),
        _kv_row("OS Version", _copy_code(ident.get("os_version"))),
        _kv_row("Management IP", _copy_code(ident.get("management_ip"))),
        _kv_row("Uptime", _esc(ident.get("uptime") or "Unavailable")),
        _kv_row("Console Link", f"<code>{_esc(conn_desc)}</code> {priv_pill}"),
    ]
    if ident.get("reload_reason"):
        identity_rows.append(_kv_row("Last Reload", _esc(ident["reload_reason"])))

    notice_html = ""
    if support_notice:
        notice_html = (
            f'<div class="clean-state" style="margin-top:0.75rem">'
            f'{svg_icon("info", 16)} <span>{_esc(support_notice)}</span></div>'
        )

    subpanels: List[str] = []

    # --- Conditional subpanel: VLANS & TRUNKS ---
    vlans = switching.get("vlans", {}) if isinstance(switching.get("vlans"), dict) else {}
    trunks = switching.get("trunks", {}) if isinstance(switching.get("trunks"), dict) else {}
    if category == "VLANS_TRUNKS" or trunks.get("trunks") or trunks.get("missing_on_trunks"):
        trk_blocks: List[str] = []
        nm_events = trunks.get("native_mismatch_events", []) if isinstance(trunks.get("native_mismatch_events"), list) else []
        if nm_events:
            trk_blocks.append(
                '<ul class="alert-list"><li class="alert-item">'
                f'<div class="alert-item-head">{_pill("NATIVE VLAN MISMATCH", "crit", "crit")} '
                f'<strong>{len(nm_events)} syslog event(s)</strong></div>'
                f'<div class="alert-item-reason"><code>{_esc(nm_events[0])}</code></div>'
                "</li></ul>"
            )
        suspended = vlans.get("suspended_vlans", []) if isinstance(vlans.get("suspended_vlans"), list) else []
        if suspended:
            s_txt = ", ".join(f"VLAN {v.get('id')} ({v.get('name')})" for v in suspended if isinstance(v, dict))
            trk_blocks.append(f'<div class="sub-block">{_pill("Suspended VLANs", "warn")} <span>{_esc(s_txt)}</span></div>')

        miss_trk = trunks.get("missing_on_trunks", []) if isinstance(trunks.get("missing_on_trunks"), list) else []
        if miss_trk:
            m_items = [
                f'<li class="entry-item"><div>{_pill("Missing", "warn")} <strong>VLAN {_esc(m.get("vlan_id"))} ({_esc(m.get("vlan_name"))})</strong> '
                f'<span class="muted">not allowed on: {_esc(", ".join(m.get("trunks", [])))}</span></div></li>'
                for m in miss_trk[:8]
                if isinstance(m, dict)
            ]
            trk_blocks.append(f'<div class="sub-block"><h4>VLANs Missing on Trunks</h4><ul class="entry-list">{"".join(m_items)}</ul></div>')

        trk_list = trunks.get("trunks", []) if isinstance(trunks.get("trunks"), list) else []
        if trk_list:
            t_items: List[str] = []
            for t in trk_list[:10]:
                if not isinstance(t, dict):
                    continue
                nat_lbl = f"Native {t.get('native_vlan', '?')}"
                t_items.append(
                    '<li class="entry-item">'
                    f'<div><strong>{_esc(t.get("port"))}</strong> {_pill(nat_lbl, "info")} '
                    f'<span class="muted">Mode: {_esc(t.get("mode"))} · {_esc(t.get("encapsulation"))}</span></div>'
                    f'<div class="muted">Allowed: <code>{_esc(t.get("allowed_vlans") or "N/A")}</code></div>'
                    "</li>"
                )
            trk_blocks.append(f'<div class="sub-block"><h4>Detected Trunk Links ({len(trk_list)})</h4><ul class="entry-list">{"".join(t_items)}</ul></div>')

        v1_ports = trunks.get("vlan1_active_ports", []) if isinstance(trunks.get("vlan1_active_ports"), list) else []
        if v1_ports:
            trk_blocks.append(
                f'<div class="sub-block">{_pill("Active VLAN 1", "warn")} <code>{_esc(", ".join(str(p) for p in v1_ports[:8]))}</code></div>'
            )

        vtp = trunks.get("vtp", {}) if isinstance(trunks.get("vtp"), dict) else {}
        if vtp:
            vtp_txt = f"Mode: {vtp.get('mode', 'N/A')} · Domain: {vtp.get('domain') or 'N/A'} · Rev: {vtp.get('revision', 0)}"
            trk_blocks.append(f'<div class="sub-block"><h4>VTP Status</h4><div class="muted">{_esc(vtp_txt)}</div></div>')

        if not trk_blocks:
            trk_blocks.append(
                f'<div class="clean-state">{svg_icon("info", 16)} <span>No structured 802.1Q trunks captured.</span></div>'
            )

        subpanels.append(
            '<div class="subpanel">'
            f'<div class="subpanel-head"><span class="subpanel-icon">{svg_icon("layers", 16)}</span><h3>Trunks &amp; VLAN Segmentation</h3></div>'
            f'{"".join(trk_blocks)}'
            "</div>"
        )

    # --- Conditional subpanel: MAC TABLE & PORT-SECURITY ---
    mac_tbl = switching.get("mac_table", {}) if isinstance(switching.get("mac_table"), dict) else {}
    l2_sec = switching.get("l2_security", {}) if isinstance(switching.get("l2_security"), dict) else {}
    psec = l2_sec.get("port_security", {}) if isinstance(l2_sec.get("port_security"), dict) else {}
    if category == "MAC_TABLE" or mac_tbl.get("total_macs") or psec.get("secured_ports"):
        mac_blocks: List[str] = []
        mac_rows = [
            _kv_row("Learned MACs", f"<strong>{_esc(mac_tbl.get('total_macs', 0))}</strong>"),
            _kv_row(
                "CAM Table Capacity",
                f"{_esc(mac_tbl.get('usage_pct'))}% ({_esc(mac_tbl.get('total_macs', 0))}/{_esc(mac_tbl.get('capacity'))})"
                if mac_tbl.get("capacity")
                else "Not reported",
            ),
            _kv_row("Port-Security Ports", str(len(psec.get("secured_ports", [])))),
            _kv_row("Port-Sec Violations", str(psec.get("total_violations", 0))),
        ]
        mac_blocks.append(f'<dl class="kv-grid">{"".join(mac_rows)}</dl>')

        flaps = mac_tbl.get("macflap_events", []) if isinstance(mac_tbl.get("macflap_events"), list) else []
        if flaps:
            f_items = [
                f'<li class="alert-item"><div class="alert-item-head">{_pill("MAC FLAP", "crit", "crit")} <span>L2 flapping event</span></div>'
                f'<div class="alert-item-reason"><code>{_esc(ev)}</code></div></li>'
                for ev in flaps[:4]
            ]
            mac_blocks.append(f'<ul class="alert-list">{"".join(f_items)}</ul>')

        dups = mac_tbl.get("duplicate_macs", []) if isinstance(mac_tbl.get("duplicate_macs"), list) else []
        if dups:
            d_items = [
                f'<li class="alert-item"><div class="alert-item-head">{_pill("DUPLICATE MAC", "crit")} <code>{_esc(d.get("mac"))}</code></div>'
                f'<div class="alert-item-reason">VLAN {_esc(d.get("vlan"))} on ports: <code>{_esc(", ".join(d.get("ports", [])))}</code></div></li>'
                for d in dups[:5]
                if isinstance(d, dict)
            ]
            mac_blocks.append(f'<ul class="alert-list">{"".join(d_items)}</ul>')

        multi_ports = mac_tbl.get("multi_mac_access_ports", []) if isinstance(mac_tbl.get("multi_mac_access_ports"), list) else []
        if multi_ports:
            mp_items: List[str] = []
            for mp in multi_ports[:6]:
                if not isinstance(mp, dict):
                    continue
                mp_lbl = f"{mp.get('count', 0)} MACs"
                mp_items.append(
                    f'<li class="entry-item"><div>{_pill(mp_lbl, "warn")} <strong>{_esc(mp.get("port"))}</strong> '
                    f'<span class="muted">Possible mini-switch/hub on access port</span></div></li>'
                )
            mac_blocks.append(f'<div class="sub-block"><h4>Access Ports with Multiple MACs</h4><ul class="entry-list">{"".join(mp_items)}</ul></div>')

        viol_ports = psec.get("violation_ports", []) if isinstance(psec.get("violation_ports"), list) else []
        if viol_ports:
            vp_items = [
                f'<li class="alert-item"><div class="alert-item-head">{_pill("VIOLATION", "crit")} <strong>{_esc(vp.get("port"))}</strong></div>'
                f'<div class="alert-item-reason">Count: {_esc(vp.get("violations"))} · Action: <code>{_esc(vp.get("action"))}</code></div></li>'
                for vp in viol_ports[:6]
                if isinstance(vp, dict)
            ]
            mac_blocks.append(f'<div class="sub-block"><h4>Port-Security Violations</h4><ul class="alert-list">{"".join(vp_items)}</ul></div>')

        subpanels.append(
            '<div class="subpanel">'
            f'<div class="subpanel-head"><span class="subpanel-icon">{svg_icon("shield", 16)}</span><h3>MAC Table &amp; Port-Security</h3></div>'
            f'{"".join(mac_blocks)}'
            "</div>"
        )

    # --- Conditional subpanel: SPANNING TREE & L2 LOOPS ---
    stp = switching.get("stp", {}) if isinstance(switching.get("stp"), dict) else {}
    if category == "STP" or stp.get("inconsistent_ports") or stp.get("roots"):
        stp_blocks: List[str] = []
        tcn = stp.get("tcn", {}) if isinstance(stp.get("tcn"), dict) else {}
        stp_rows = [
            _kv_row("STP Mode", _esc(stp.get("mode") or "N/A")),
            _kv_row("Fwd / Blk Ports", f"{_esc(stp.get('forwarding', 0))} / {_esc(stp.get('blocking', 0))}"),
            _kv_row("Max TCN Changes", str(tcn.get("max_topology_changes", 0))),
            _kv_row("Last TCN Change", _esc(tcn.get("most_recent_change") or "None recorded")),
        ]
        stp_blocks.append(f'<dl class="kv-grid">{"".join(stp_rows)}</dl>')

        inc_ports = stp.get("inconsistent_ports", []) if isinstance(stp.get("inconsistent_ports"), list) else []
        if inc_ports:
            i_items = [
                f'<li class="alert-item"><div class="alert-item-head">{_pill("INCONSISTENT", "crit", "crit")} <strong>{_esc(ip.get("port"))}</strong></div>'
                f'<div class="alert-item-reason">{_esc(ip.get("vlan"))} — <code>{_esc(ip.get("reason"))}</code></div></li>'
                for ip in inc_ports[:8]
                if isinstance(ip, dict)
            ]
            stp_blocks.append(f'<ul class="alert-list">{"".join(i_items)}</ul>')

        unstable = tcn.get("unstable_vlans", []) if isinstance(tcn.get("unstable_vlans"), list) else []
        if unstable:
            u_items: List[str] = []
            for u in unstable[:6]:
                if not isinstance(u, dict):
                    continue
                tcn_lbl = f"{u.get('topology_changes', 0)} TCN"
                u_items.append(
                    f'<li class="entry-item"><div>{_pill(tcn_lbl, "warn")} <strong>{_esc(u.get("vlan"))}</strong> '
                    f'<span class="muted">Last {_esc(u.get("last_change"))} ago from <code>{_esc(u.get("last_change_from") or "N/A")}</code></span></div></li>'
                )
            stp_blocks.append(f'<div class="sub-block"><h4>VLANs with TCN Instability</h4><ul class="entry-list">{"".join(u_items)}</ul></div>')

        roots = stp.get("roots", []) if isinstance(stp.get("roots"), list) else []
        if roots:
            r_items: List[str] = []
            for r in roots[:8]:
                if not isinstance(r, dict):
                    continue
                port_lbl = f"Port {r.get('root_port', 'N/A')}"
                role_pill = _pill("LOCAL ROOT", "info") if r.get("is_local_root") else _pill(port_lbl, "ok")
                r_items.append(
                    f'<li class="entry-item"><div><strong>{_esc(r.get("vlan"))}</strong> {role_pill} '
                    f'<span class="muted">ID: <code>{_esc(r.get("priority"))}/{_esc(r.get("root_mac"))}</code> · Cost: {_esc(r.get("cost"))}</span></div></li>'
                )
            stp_blocks.append(f'<div class="sub-block"><h4>Root Bridge per VLAN</h4><ul class="entry-list">{"".join(r_items)}</ul></div>')

        subpanels.append(
            '<div class="subpanel">'
            f'<div class="subpanel-head"><span class="subpanel-icon">{svg_icon("diagnosis", 16)}</span><h3>Spanning Tree &amp; L2 Loops</h3></div>'
            f'{"".join(stp_blocks)}'
            "</div>"
        )

    # Base panel 1: err-disabled ports, CRC/FCS errors, and 10G uplinks
    err_dis = ifaces.get("err_disabled", []) if isinstance(ifaces.get("err_disabled"), list) else []
    err_counters = ifaces.get("error_counters", []) if isinstance(ifaces.get("error_counters"), list) else []
    uplinks = ifaces.get("uplinks_10g", []) if isinstance(ifaces.get("uplinks_10g"), list) else []
    hd_ports = ifaces.get("half_duplex_ports", []) if isinstance(ifaces.get("half_duplex_ports"), list) else []

    if category == "GENERAL" or err_dis or err_counters or uplinks or hd_ports:
        iface_blocks: List[str] = []
        if err_dis:
            items = [
                '<li class="alert-item">'
                f'<div class="alert-item-head">{_pill("ERR-DISABLED", "crit", "crit")} '
                f'<strong>{_esc(e.get("port"))}</strong></div>'
                f'<div class="alert-item-reason">Reason: <code>{_esc(e.get("reason"))}</code></div>'
                "</li>"
                for e in err_dis
                if isinstance(e, dict)
            ]
            iface_blocks.append(f'<ul class="alert-list">{"".join(items)}</ul>')
        else:
            iface_blocks.append(
                f'<div class="clean-state">{svg_icon("check", 16)} <span>No ports blocked in err-disabled state.</span></div>'
            )

        if err_counters:
            err_items: List[str] = []
            for ec in err_counters[:8]:
                if not isinstance(ec, dict):
                    continue
                err_lbl = f"{ec.get('total', 0)} err"
                err_items.append(
                    '<li class="entry-item">'
                    f'<div>{_pill(err_lbl, "warn")} <strong>{_esc(ec.get("port"))}</strong> '
                    f'<span class="muted">FCS/CRC: {_esc(ec.get("fcs", 0))} · Rcv: {_esc(ec.get("rcv", 0))} · Align: {_esc(ec.get("align", 0))}</span></div>'
                    "</li>"
                )
            iface_blocks.append(f'<div class="sub-block"><h4>L1/L2 Frame Errors</h4><ul class="entry-list">{"".join(err_items)}</ul></div>')

        if uplinks:
            up_chips = [
                f'<span class="port-chip"><code>{_esc(u.get("port"))}</code> {_esc(u.get("status"))} ({_esc(u.get("speed"))})</span>'
                for u in uplinks
                if isinstance(u, dict)
            ]
            iface_blocks.append(f'<div class="sub-block"><h4>10G / SFP+ Uplinks</h4><div class="chip-wrap">{"".join(up_chips)}</div></div>')

        if hd_ports:
            hd_txt = ", ".join(str(p.get("port", "")) for p in hd_ports if isinstance(p, dict))
            iface_blocks.append(f'<div class="sub-block">{_pill("Half-Duplex", "warn")} <code>{_esc(hd_txt)}</code></div>')

        speed_deg = ifaces.get("speed_degraded_ports", []) if isinstance(ifaces.get("speed_degraded_ports"), list) else []
        if speed_deg:
            sd_txt = ", ".join(
                f"{p.get('port')} ({p.get('speed')})" for p in speed_deg[:6] if isinstance(p, dict)
            )
            sd_tone = "warn" if any(p.get("severity") == "WARN" for p in speed_deg if isinstance(p, dict)) else "info"
            iface_blocks.append(f'<div class="sub-block">{_pill("Reduced speed", sd_tone)} <code>{_esc(sd_txt)}</code></div>')

        subpanels.append(
            '<div class="subpanel">'
            f'<div class="subpanel-head"><span class="subpanel-icon">{svg_icon("globe", 16)}</span><h3>Interfaces &amp; Layer 1/2</h3></div>'
            f'{"".join(iface_blocks)}'
            "</div>"
        )

    # --- Conditional subpanel: ETHERCHANNEL / LACP & SFP OPTICS (DOM) ---
    lag_list = ifaces.get("lag", []) if isinstance(ifaces.get("lag"), list) else []
    transceivers = ifaces.get("transceivers", []) if isinstance(ifaces.get("transceivers"), list) else []
    if category == "INTERFACES" or lag_list or transceivers:
        opt_blocks: List[str] = []
        if lag_list:
            lag_items: List[str] = []
            for ch in lag_list[:8]:
                if not isinstance(ch, dict):
                    continue
                deg = bool(ch.get("degraded"))
                ch_tone = "crit" if ch.get("status") != "up" else ("warn" if deg else "ok")
                ch_badge = _pill("Degraded" if deg else "Active", ch_tone)
                mem_txt = ", ".join(
                    f"{m.get('port')}({m.get('flag')})"
                    for m in (ch.get("members") or [])
                    if isinstance(m, dict)
                )
                lag_items.append(
                    '<li class="entry-item">'
                    f'<div><strong>{_esc(ch.get("port_channel"))}</strong> {ch_badge} '
                    f'<span class="muted">{_esc(ch.get("protocol"))} ({_esc(ch.get("flags"))})</span></div>'
                    f'<div class="muted">Members: <code>{_esc(mem_txt or "No members")}</code></div>'
                    "</li>"
                )
            opt_blocks.append(f'<div class="sub-block"><h4>EtherChannel / LACP ({len(lag_list)})</h4><ul class="entry-list">{"".join(lag_items)}</ul></div>')
        else:
            opt_blocks.append(
                f'<div class="clean-state">{svg_icon("info", 16)} <span>No active EtherChannel / LACP groups.</span></div>'
            )

        if transceivers:
            tr_items: List[str] = []
            for tr in transceivers[:10]:
                if not isinstance(tr, dict):
                    continue
                st_tr = str(tr.get("status") or "OK").upper()
                tr_tone = "crit" if st_tr == "CRIT" else ("warn" if st_tr == "WARN" else "ok")
                alerts_txt = " · ".join(str(a) for a in (tr.get("alerts") or [])[:2])
                metrics_txt = (
                    f"Temp: {tr.get('temp_c', '-')}°C · TX: {tr.get('tx_dbm', '-')} dBm · RX: {tr.get('rx_dbm', '-')} dBm"
                )
                tr_items.append(
                    '<li class="entry-item">'
                    f'<div><strong>{_esc(tr.get("port"))}</strong> {_pill(st_tr, tr_tone)} '
                    f'<span class="muted">{_esc(metrics_txt)}</span></div>'
                    + (f'<div class="muted">{_esc(alerts_txt)}</div>' if alerts_txt else "")
                    + "</li>"
                )
            opt_blocks.append(f'<div class="sub-block"><h4>SFP / SFP+ Optics (DOM)</h4><ul class="entry-list">{"".join(tr_items)}</ul></div>')

        subpanels.append(
            '<div class="subpanel">'
            f'<div class="subpanel-head"><span class="subpanel-icon">{svg_icon("diagnosis", 16)}</span><h3>EtherChannel / LACP &amp; SFP Optics</h3></div>'
            f'{"".join(opt_blocks)}'
            "</div>"
        )

    # --- Conditional subpanel: DHCP SNOOPING, DAI & L3 MANAGEMENT ---
    l3_data = switch_audit.get("l3", {}) if isinstance(switch_audit.get("l3"), dict) else {}
    snoop = l2_sec.get("dhcp_snooping", {}) if isinstance(l2_sec.get("dhcp_snooping"), dict) else {}
    dai = l2_sec.get("dai", {}) if isinstance(l2_sec.get("dai"), dict) else {}
    if category == "DHCP_L3" or l3_data or snoop.get("supported") or dai.get("enabled"):
        l3_blocks: List[str] = []
        snoop_stats = snoop.get("stats", {}) if isinstance(snoop.get("stats"), dict) else {}
        arp_data = l3_data.get("arp", {}) if isinstance(l3_data.get("arp"), dict) else {}
        trust_ports = snoop.get("trusted_ports", []) if isinstance(snoop.get("trusted_ports"), list) else []
        snoop_on = bool(snoop.get("enabled"))
        no_trust = snoop_on and bool(snoop.get("operational_vlans") or snoop.get("configured_vlans")) and not trust_ports

        if no_trust:
            l3_blocks.append(
                '<ul class="alert-list"><li class="alert-item">'
                f'<div class="alert-item-head">{_pill("CRITICAL", "crit", "crit")} '
                "<strong>DHCP Snooping with no trusted port</strong></div>"
                '<div class="alert-item-reason">DHCP server replies will be dropped until <code>ip dhcp snooping trust</code> is configured on the uplink.</div>'
                "</li></ul>"
            )

        l3_rows = [
            _kv_row("Default Gateway", _copy_code(l3_data.get("default_gateway") or "Not configured")),
            _kv_row("DHCP Snooping", "Active" if snoop_on else "Disabled"),
            _kv_row("Snooping VLANs", _esc(snoop.get("operational_vlans") or snoop.get("configured_vlans") or "None")),
            _kv_row("Trusted Ports", _esc(", ".join(trust_ports) if trust_ports else "None")),
            _kv_row("DHCP Snooping Drops", str(snoop_stats.get("dropped", 0))),
            _kv_row("DAI Drops (ARP Insp.)", str(dai.get("total_dropped", 0))),
            _kv_row(
                "ARP Entries",
                f"{_esc(arp_data.get('total_entries', 0))} (incomplete: {_esc(arp_data.get('incomplete_count', 0))})",
            ),
        ]
        l3_blocks.append(f'<dl class="kv-grid">{"".join(l3_rows)}</dl>')

        multi_ip = arp_data.get("multi_ip_macs", []) if isinstance(arp_data.get("multi_ip_macs"), list) else []
        if multi_ip:
            mi_items = [
                f'<li class="entry-item"><div><code>{_esc(m.get("mac"))}</code> — '
                f'<span class="muted">{_esc(", ".join(m.get("ips", [])))}</span></div></li>'
                for m in multi_ip[:6]
                if isinstance(m, dict)
            ]
            l3_blocks.append(f'<div class="sub-block"><h4>MACs with Multiple IPs in ARP</h4><ul class="entry-list">{"".join(mi_items)}</ul></div>')

        subpanels.append(
            '<div class="subpanel">'
            f'<div class="subpanel-head"><span class="subpanel-icon">{svg_icon("shield", 16)}</span><h3>DHCP Snooping, DAI &amp; L3 Management</h3></div>'
            f'{"".join(l3_blocks)}'
            "</div>"
        )

    # Base panel 2: PoE (always in GENERAL, POE, or whenever PoE telemetry exists)
    if category in ("GENERAL", "POE") or poe.get("supported"):
        if poe.get("supported"):
            poe_rows = [
                _kv_row("Total Budget", f"<strong>{_esc(poe.get('budget_watts', 'N/A'))} W</strong>"),
                _kv_row("Current Draw", f"<strong>{_esc(poe.get('used_watts', 'N/A'))} W</strong> ({_esc(poe.get('usage_pct', 0))}%)"),
                _kv_row("Available", f"{_esc(poe.get('remaining_watts', 'N/A'))} W"),
                _kv_row("Powered Ports", str(poe.get("active_ports", 0))),
            ]
            poe_inner = f'<dl class="kv-grid">{"".join(poe_rows)}</dl>'
            faulty_poe = poe.get("faulty_ports", [])
            if faulty_poe:
                f_items = [
                    f'<li class="alert-item"><div class="alert-item-head">{_pill(str(fp.get("oper", "FAULT")), "crit")} <strong>{_esc(fp.get("port"))}</strong></div></li>'
                    for fp in faulty_poe
                    if isinstance(fp, dict)
                ]
                poe_inner += f'<ul class="alert-list">{"".join(f_items)}</ul>'
            poe_police = poe.get("police", {}) if isinstance(poe.get("police"), dict) else {}
            overdrawn = poe_police.get("overdrawn_ports", []) if isinstance(poe_police.get("overdrawn_ports"), list) else []
            if overdrawn:
                ov_items = [
                    f'<li class="alert-item"><div class="alert-item-head">{_pill("OVERDRAWN", "crit")} <strong>{_esc(op.get("port"))}</strong></div>'
                    f'<div class="alert-item-reason">Draw: {_esc(op.get("oper_watts"))} W / Cutoff: {_esc(op.get("cutoff_watts"))} W · Action: <code>{_esc(op.get("action"))}</code></div></li>'
                    for op in overdrawn[:6]
                    if isinstance(op, dict)
                ]
                poe_inner += f'<div class="sub-block"><h4>PoE Police Overdraw</h4><ul class="alert-list">{"".join(ov_items)}</ul></div>'
            admin_off = poe.get("admin_off_ports", []) if isinstance(poe.get("admin_off_ports"), list) else []
            if admin_off:
                poe_inner += f'<div class="sub-block">{_pill("PoE disabled (off)", "info")} <code>{_esc(", ".join(str(p) for p in admin_off[:8]))}</code></div>'
            powered = poe.get("powered_ports", [])
            if powered:
                p_items = [
                    f'<li class="entry-item"><div><strong>{_esc(pp.get("port"))}</strong> — {_esc(pp.get("watts"))} W <span class="muted">{_esc(pp.get("device"))}</span></div></li>'
                    for pp in powered[:8]
                    if isinstance(pp, dict)
                ]
                poe_inner += f'<div class="sub-block"><h4>Active PoE Devices</h4><ul class="entry-list">{"".join(p_items)}</ul></div>'
        else:
            poe_inner = f'<div class="clean-state">{svg_icon("info", 16)} <span>No PoE telemetry or switch lacks PoE support.</span></div>'

        subpanels.append(
            '<div class="subpanel">'
            f'<div class="subpanel-head"><span class="subpanel-icon">{svg_icon("battery", 16)}</span><h3>PoE Power</h3></div>'
            f"{poe_inner}"
            "</div>"
        )

    # Base panel 3: Physical health & resources (in GENERAL or when sensor/CPU data exists)
    if category == "GENERAL" or env.get("fan_status") or cpu.get("cpu_5m") is not None:
        health_rows = [
            _kv_row("Fans", _esc(env.get("fan_status") or "N/A")),
            _kv_row(
                "Temperature",
                f"{_esc(env.get('temperature_c'))} °C ({_esc(env.get('temperature_status') or 'OK')})"
                if env.get("temperature_c") is not None
                else _esc(env.get("temperature_status") or "N/A"),
            ),
            _kv_row("Power Supply (PSU)", _esc(env.get("psu_status") or "N/A")),
            _kv_row(
                "CPU (5s / 1m / 5m)",
                f"{_esc(cpu.get('cpu_5s', '-'))}% / {_esc(cpu.get('cpu_1m', '-'))}% / {_esc(cpu.get('cpu_5m', '-'))}%",
            ),
            _kv_row(
                "RAM Memory",
                f"{_esc(mem.get('usage_pct'))}%" if mem.get("usage_pct") is not None else "N/A",
            ),
        ]
        subpanels.append(
            '<div class="subpanel">'
            f'<div class="subpanel-head"><span class="subpanel-icon">{svg_icon("thermometer", 16)}</span><h3>Physical Health &amp; Resources</h3></div>'
            f'<dl class="kv-grid">{"".join(health_rows)}</dl>'
            "</div>"
        )

    # Base panel 4: VLANs, Spanning Tree & CDP/LLDP Neighbors (in GENERAL or when neighbors exist)
    neighbors = switching.get("neighbors", []) if isinstance(switching.get("neighbors"), list) else []
    if category == "GENERAL" or neighbors:
        sw_rows = [
            _kv_row("Active VLANs", str(vlans.get("count", 0))),
            _kv_row("STP Mode", _esc(stp.get("mode") or "N/A")),
            _kv_row(
                "STP Ports",
                f"Fwd: {_esc(stp.get('forwarding', 0))} · Blk: {_esc(stp.get('blocking', 0))} · Active: {_esc(stp.get('active', 0))}",
            ),
        ]
        sw_inner = f'<dl class="kv-grid">{"".join(sw_rows)}</dl>'
        if neighbors:
            n_items = [
                '<li class="entry-item">'
                f'<div><strong>{_esc(nb.get("device_id"))}</strong> <span class="muted">({_esc(nb.get("platform"))})</span></div>'
                f'<div class="muted">Local: <code>{_esc(nb.get("local_intf"))}</code> → Remote: <code>{_esc(nb.get("port_id"))}</code></div>'
                "</li>"
                for nb in neighbors[:8]
                if isinstance(nb, dict)
            ]
            sw_inner += f'<div class="sub-block"><h4>CDP / LLDP Neighbors</h4><ul class="entry-list">{"".join(n_items)}</ul></div>'
        subpanels.append(
            '<div class="subpanel">'
            f'<div class="subpanel-head"><span class="subpanel-icon">{svg_icon("layers", 16)}</span><h3>VLANs, STP &amp; Neighbors</h3></div>'
            f"{sw_inner}"
            "</div>"
        )

    # Collapsible appendix for critical logs and raw CLI output
    recent_logs = logs.get("recent_lines", []) if isinstance(logs.get("recent_lines"), list) else []
    logs_html = ""
    if recent_logs:
        logs_blob = "\n".join(str(line) for line in recent_logs)
        logs_html = (
            '<details class="collapsible" style="margin-top:1rem">'
            f'<summary class="collapsible-summary">{svg_icon("terminal", 15)} '
            f'<span>Recent Syslog Events ({len(recent_logs)} lines)</span></summary>'
            f'<div class="collapsible-body"><pre>{_esc(logs_blob)}</pre></div>'
            "</details>"
        )

    raw_html = ""
    if raw_cmds:
        raw_parts: List[str] = []
        for k, v in raw_cmds.items():
            if not v:
                continue
            meta = cmd_meta.get(k, {}) if isinstance(cmd_meta.get(k), dict) else {}
            badges = ""
            if meta.get("used_fallback"):
                badges += f" {_pill('fallback', 'info')}"
            if meta.get("truncated"):
                badges += f" {_pill('truncated', 'warn')}"
            raw_parts.append(f'<div class="sub-block"><h4>{_copy_code(k)}{badges}</h4><pre>{_esc(v)}</pre></div>')
        if raw_parts:
            raw_html = (
                '<details class="collapsible" style="margin-top:0.75rem">'
                f'<summary class="collapsible-summary">{svg_icon("file-code", 15)} '
                f'<span>Captured CLI Output ({len(raw_parts)} commands)</span></summary>'
                f'<div class="collapsible-body">{"".join(raw_parts)}</div>'
                "</details>"
            )

    return f"""
    <section id="sec-switch" class="section">
        <div class="section-head">
            <div class="section-title-group">
                <span class="section-icon">{svg_icon("layers", 18)}</span>
                <div>
                    <h2>Switch Audit — {_esc(category_label)}</h2>
                    <p class="section-desc">Serial console telemetry ({_esc(switch_audit.get("vendor_name") or "Switch")})</p>
                </div>
            </div>
        </div>
        <div class="identity-box">
            <dl class="kv-grid kv-two-col">
                {"".join(identity_rows)}
            </dl>
            {notice_html}
        </div>
        <div class="subsystem-grid">
            {"".join(subpanels)}
        </div>
        {logs_html}
        {raw_html}
    </section>
    """


def _render_telemetry_section(telemetry: Dict[str, Any], default_open: bool = False) -> str:
    """Render additional telemetry metrics in a clean collapsible appendix."""
    if not isinstance(telemetry, dict):
        return ""

    ignored = {"hardware", "hardware_audit", "malware_audit", "osi_network", "osi", "switch_audit"}
    extra_items = [(k, v) for k, v in telemetry.items() if k not in ignored]
    if not extra_items:
        return ""

    rows: List[str] = []
    for k, v in extra_items:
        label = str(k).replace("_", " ").strip().capitalize()
        if isinstance(v, bool):
            val_html = _pill("Yes", "ok") if v else _pill("No", "neutral")
        elif isinstance(v, (dict, list)):
            pretty = json.dumps(v, indent=2, ensure_ascii=False)
            val_html = f"<pre>{_esc(pretty)}</pre>"
        else:
            val_html = _esc(v)
        rows.append(_kv_row(label, val_html))

    open_attr = " open" if default_open else ""
    count = len(extra_items)
    return f"""
    <section id="sec-telemetry" class="section">
        <details class="collapsible"{open_attr}>
            <summary class="collapsible-summary">
                <div class="section-title-group">
                    <span class="section-icon">{svg_icon("terminal", 18)}</span>
                    <div>
                        <h2>Additional Telemetry</h2>
                        <p class="section-desc">{count} complementary field(s) reported by the host</p>
                    </div>
                </div>
                <span class="chevron">{svg_icon("chevron", 18)}</span>
            </summary>
            <div class="collapsible-body">
                <dl class="kv-grid kv-two-col">
                    {"".join(rows)}
                </dl>
            </div>
        </details>
    </section>
    """


_BASE_CSS = """
:root {
    --surface-canvas: #F2F4F7;
    --surface-sheet: #FFFFFF;
    --surface-subtle: #E9EEF3;
    --surface-hover: #E1E8F0;
    --border: #D5DCE4;
    --border-strong: #BAC5D2;
    --ink-primary: #111820;
    --ink-secondary: #4B5563;
    --ink-muted: #667384;
    --accent-brand: #1D4ED8;
    --accent-soft: rgba(29, 78, 216, 0.09);

    --ok-ink: #0F766E;
    --ok-bg: #E6F4F1;
    --ok-border: #99D5C9;

    --warn-ink: #B45309;
    --warn-bg: #FEF3C7;
    --warn-border: #F5C26B;

    --crit-ink: #B91C1C;
    --crit-bg: #FEE2E2;
    --crit-border: #F5A3A3;

    --info-ink: #1D4ED8;
    --info-bg: #E8F0FE;
    --info-border: #B3CBF9;

    --neutral-ink: #334155;
    --neutral-bg: #EDF1F6;
    --neutral-border: #D5DCE4;

    --font-sans: "Inter", "IBM Plex Sans", -apple-system, BlinkMacSystemFont, "Segoe UI", system-ui, sans-serif;
    --font-mono: "JetBrains Mono", "IBM Plex Mono", ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
    --radius-sm: 6px;
    --radius-md: 10px;
    --radius-lg: 14px;
}

[data-theme="dark"] {
    --surface-canvas: #12161B;
    --surface-sheet: #1A2028;
    --surface-subtle: #232B35;
    --surface-hover: #2B3542;
    --border: #2C3643;
    --border-strong: #3E4B5B;
    --ink-primary: #EDF1F5;
    --ink-secondary: #A6B2C1;
    --ink-muted: #7F8C9D;
    --accent-brand: #60A5FA;
    --accent-soft: rgba(96, 165, 250, 0.13);

    --ok-ink: #5EEAD4;
    --ok-bg: rgba(20, 184, 166, 0.14);
    --ok-border: rgba(94, 234, 212, 0.30);

    --warn-ink: #FCD34D;
    --warn-bg: rgba(245, 158, 11, 0.14);
    --warn-border: rgba(252, 211, 77, 0.30);

    --crit-ink: #FCA5A5;
    --crit-bg: rgba(239, 68, 68, 0.16);
    --crit-border: rgba(252, 165, 165, 0.32);

    --info-ink: #93C5FD;
    --info-bg: rgba(59, 130, 246, 0.15);
    --info-border: rgba(147, 197, 253, 0.30);

    --neutral-ink: #CBD5E1;
    --neutral-bg: #252E39;
    --neutral-border: #364252;
}

*, *::before, *::after {
    box-sizing: border-box;
    margin: 0;
    padding: 0;
}

html {
    scroll-behavior: smooth;
    -webkit-text-size-adjust: 100%;
}

body {
    background: var(--surface-canvas);
    color: var(--ink-primary);
    font-family: var(--font-sans);
    font-size: 15px;
    line-height: 1.55;
    font-variant-numeric: tabular-nums;
    min-height: 100vh;
}

a {
    color: var(--accent-brand);
    text-decoration: none;
}

a:hover {
    text-decoration: underline;
}

:focus-visible {
    outline: 2px solid var(--accent-brand);
    outline-offset: 2px;
}

.icon {
    flex-shrink: 0;
    display: inline-block;
    vertical-align: middle;
}

/* Utility top bar */
.topbar {
    background: var(--surface-sheet);
    border-bottom: 1px solid var(--border);
    position: relative;
    z-index: 20;
}

.topbar-inner {
    max-width: 920px;
    margin: 0 auto;
    padding: 0.7rem 1rem;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 0.75rem;
    flex-wrap: wrap;
}

.brand {
    display: inline-flex;
    align-items: center;
    gap: 0.55rem;
    color: var(--ink-primary);
    font-weight: 700;
    font-size: 0.95rem;
    letter-spacing: -0.01em;
}

.brand:hover {
    text-decoration: none;
}

.brand-mark {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    width: 30px;
    height: 30px;
    border-radius: 8px;
    background: var(--accent-soft);
    color: var(--accent-brand);
}

.brand-sep {
    color: var(--border-strong);
    font-weight: 400;
}

.report-ref {
    font-family: var(--font-mono);
    font-size: 0.82rem;
    font-weight: 500;
    color: var(--ink-secondary);
}

.topbar-actions {
    display: flex;
    align-items: center;
    gap: 0.45rem;
    flex-wrap: wrap;
}

.tool-btn {
    display: inline-flex;
    align-items: center;
    gap: 0.38rem;
    padding: 0.4rem 0.7rem;
    border-radius: var(--radius-sm);
    border: 1px solid var(--border);
    background: var(--surface-sheet);
    color: var(--ink-primary);
    font-family: var(--font-sans);
    font-size: 0.82rem;
    font-weight: 500;
    cursor: pointer;
    transition: background 140ms ease, border-color 140ms ease;
    text-decoration: none;
}

.tool-btn:hover {
    background: var(--surface-subtle);
    border-color: var(--border-strong);
    text-decoration: none;
}

.tool-btn-primary {
    background: var(--accent-brand);
    border-color: var(--accent-brand);
    color: #FFFFFF;
}

.tool-btn-primary:hover {
    filter: brightness(1.06);
    background: var(--accent-brand);
    border-color: var(--accent-brand);
}

/* Main container */
.page {
    max-width: 920px;
    margin: 0 auto;
    padding: 1.25rem 1rem 3rem;
}

/* Hero / Primary verdict */
.hero {
    background: var(--surface-sheet);
    border: 1px solid var(--border);
    border-radius: var(--radius-lg);
    padding: 1.35rem 1.35rem 1.25rem;
    margin-bottom: 1rem;
}

.hero-top {
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: 0.9rem;
    flex-wrap: wrap;
}

.hero-host {
    font-size: clamp(1.4rem, 3.8vw, 1.95rem);
    font-weight: 700;
    letter-spacing: -0.025em;
    line-height: 1.18;
    color: var(--ink-primary);
    overflow-wrap: anywhere;
}

.hero-facts {
    display: flex;
    flex-wrap: wrap;
    gap: 0.45rem 1.35rem;
    margin-top: 0.75rem;
    padding-top: 0.75rem;
    border-top: 1px solid var(--border);
    font-size: 0.86rem;
    color: var(--ink-secondary);
}

.hero-fact {
    display: inline-flex;
    align-items: baseline;
    gap: 0.4rem;
}

.hero-fact-label {
    color: var(--ink-muted);
    font-size: 0.8rem;
}

.hero-fact strong {
    color: var(--ink-primary);
    font-weight: 600;
}

/* Primary status stamp */
.verdict-stamp {
    display: inline-flex;
    align-items: center;
    gap: 0.45rem;
    padding: 0.42rem 0.8rem;
    border-radius: 999px;
    font-size: 0.86rem;
    font-weight: 600;
    border: 1px solid transparent;
    white-space: nowrap;
}

.verdict-ok { background: var(--ok-bg); color: var(--ok-ink); border-color: var(--ok-border); }
.verdict-warn { background: var(--warn-bg); color: var(--warn-ink); border-color: var(--warn-border); }
.verdict-crit { background: var(--crit-bg); color: var(--crit-ink); border-color: var(--crit-border); }
.verdict-info { background: var(--info-bg); color: var(--info-ink); border-color: var(--info-border); }

/* Vital signs strip */
.vitals-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(185px, 1fr));
    gap: 0.75rem;
    margin-top: 1.05rem;
}

.vital-tile {
    background: var(--surface-canvas);
    border: 1px solid var(--border);
    border-radius: var(--radius-md);
    padding: 0.8rem 0.9rem;
    display: flex;
    flex-direction: column;
    gap: 0.45rem;
}

.vital-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 0.5rem;
}

.vital-label {
    display: inline-flex;
    align-items: center;
    gap: 0.4rem;
    font-size: 0.82rem;
    font-weight: 500;
    color: var(--ink-secondary);
}

.vital-num {
    font-size: 1.08rem;
    font-weight: 700;
}

.vital-primary {
    font-size: 1.02rem;
    font-weight: 600;
    color: var(--ink-primary);
    overflow-wrap: anywhere;
}

.vital-code {
    font-family: var(--font-mono);
    font-size: 0.95rem;
    font-weight: 600;
    background: transparent;
    padding: 0;
}

.vital-score {
    font-size: 1.15rem;
    font-weight: 700;
}

.vital-unit {
    font-size: 0.8rem;
    font-weight: 400;
    color: var(--ink-secondary);
}

.vital-sub {
    font-size: 0.78rem;
    color: var(--ink-muted);
    line-height: 1.35;
}

/* Sticky quick navigation */
.section-nav {
    position: sticky;
    top: 0;
    z-index: 15;
    background: var(--surface-canvas);
    padding: 0.55rem 0;
    margin-bottom: 0.85rem;
    border-bottom: 1px solid var(--border);
}

.section-nav-inner {
    display: flex;
    align-items: center;
    gap: 0.4rem;
    overflow-x: auto;
    scrollbar-width: none;
    padding-bottom: 2px;
}

.section-nav-inner::-webkit-scrollbar {
    display: none;
}

.nav-pill {
    display: inline-flex;
    align-items: center;
    gap: 0.4rem;
    padding: 0.42rem 0.8rem;
    border-radius: 999px;
    border: 1px solid var(--border);
    background: var(--surface-sheet);
    color: var(--ink-secondary);
    font-size: 0.84rem;
    font-weight: 500;
    white-space: nowrap;
    transition: color 140ms ease, border-color 140ms ease, background 140ms ease;
}

.nav-pill:hover {
    color: var(--ink-primary);
    border-color: var(--border-strong);
    text-decoration: none;
}

.nav-pill.is-active {
    background: var(--accent-soft);
    border-color: var(--accent-brand);
    color: var(--accent-brand);
    font-weight: 600;
}

/* Primary sections */
.section {
    background: var(--surface-sheet);
    border: 1px solid var(--border);
    border-radius: var(--radius-lg);
    padding: 1.3rem 1.35rem;
    margin-bottom: 1rem;
    scroll-margin-top: 3.8rem;
}

.section-head {
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: 0.75rem;
    margin-bottom: 1.05rem;
    padding-bottom: 0.8rem;
    border-bottom: 1px solid var(--border);
}

.section-title-group {
    display: flex;
    align-items: flex-start;
    gap: 0.7rem;
}

.section-icon {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    width: 34px;
    height: 34px;
    border-radius: 8px;
    background: var(--surface-subtle);
    color: var(--ink-primary);
    flex-shrink: 0;
    margin-top: 1px;
}

.section h2 {
    font-size: 1.08rem;
    font-weight: 700;
    letter-spacing: -0.015em;
    color: var(--ink-primary);
    line-height: 1.3;
}

.section-desc {
    font-size: 0.84rem;
    color: var(--ink-secondary);
    margin-top: 0.15rem;
}

.section h3 {
    font-size: 0.94rem;
    font-weight: 600;
    color: var(--ink-primary);
    line-height: 1.35;
}

.section h4 {
    font-size: 0.84rem;
    font-weight: 600;
    color: var(--ink-secondary);
    margin-bottom: 0.5rem;
}

/* Diagnosis section */
.diagnosis-section {
    border-left: 4px solid var(--accent-brand);
}
.diagnosis-ok { border-left-color: var(--ok-ink); }
.diagnosis-warn { border-left-color: var(--warn-ink); }
.diagnosis-crit { border-left-color: var(--crit-ink); }

.diagnosis-summary {
    font-size: 0.97rem;
    line-height: 1.65;
    color: var(--ink-primary);
    max-width: 70ch;
    margin-bottom: 1.15rem;
}

.diagnosis-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
    gap: 1.15rem;
    padding-top: 0.95rem;
    border-top: 1px solid var(--border);
}

.diagnosis-col h3 {
    margin-bottom: 0.65rem;
}

.finding-list, .step-list {
    list-style: none;
    display: flex;
    flex-direction: column;
    gap: 0.6rem;
}

.finding-list li, .step-list li {
    display: flex;
    align-items: flex-start;
    gap: 0.6rem;
    font-size: 0.9rem;
    line-height: 1.5;
    color: var(--ink-primary);
}

.list-icon {
    margin-top: 2px;
    flex-shrink: 0;
}

.step-num {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    min-width: 22px;
    height: 22px;
    border-radius: 999px;
    background: var(--accent-soft);
    color: var(--accent-brand);
    font-size: 0.76rem;
    font-weight: 700;
    margin-top: 1px;
    flex-shrink: 0;
}

/* OSI ladder */
.osi-ladder {
    display: flex;
    flex-direction: column;
}

.osi-layer {
    display: grid;
    grid-template-columns: 54px 1fr;
    gap: 0.85rem;
}

.osi-rail {
    display: flex;
    flex-direction: column;
    align-items: center;
}

.osi-tag {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    width: 48px;
    height: 28px;
    border-radius: var(--radius-sm);
    font-family: var(--font-mono);
    font-size: 0.78rem;
    font-weight: 700;
    border: 1px solid var(--neutral-border);
    background: var(--neutral-bg);
    color: var(--neutral-ink);
    flex-shrink: 0;
}

.osi-line {
    width: 2px;
    flex: 1;
    min-height: 14px;
    background: var(--border);
    margin: 4px 0;
}

.osi-layer:last-child .osi-line {
    display: none;
}

.osi-ok .osi-tag { background: var(--ok-bg); color: var(--ok-ink); border-color: var(--ok-border); }
.osi-ok .osi-line { background: var(--ok-border); }

.osi-warn .osi-tag { background: var(--warn-bg); color: var(--warn-ink); border-color: var(--warn-border); }
.osi-warn .osi-line { background: var(--warn-border); }

.osi-crit .osi-tag { background: var(--crit-bg); color: var(--crit-ink); border-color: var(--crit-border); }
.osi-crit .osi-line { background: var(--crit-border); }

.osi-body {
    padding-bottom: 1.15rem;
    margin-bottom: 0.35rem;
    border-bottom: 1px solid var(--border);
    min-width: 0;
}

.osi-layer:last-child .osi-body {
    padding-bottom: 0;
    margin-bottom: 0;
    border-bottom: none;
}

.osi-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 0.6rem;
    flex-wrap: wrap;
    margin-bottom: 0.6rem;
}

.hop-trail {
    display: flex;
    flex-wrap: wrap;
    gap: 0.35rem;
}

.hop-chip {
    display: inline-flex;
    align-items: center;
    gap: 0.3rem;
    padding: 0.16rem 0.48rem;
    border-radius: var(--radius-sm);
    background: var(--surface-subtle);
    font-family: var(--font-mono);
    font-size: 0.78rem;
    color: var(--ink-primary);
}

.hop-chip b {
    color: var(--ink-muted);
    font-weight: 600;
}

/* Key-value grids */
.kv-grid {
    display: flex;
    flex-direction: column;
    gap: 0.5rem;
}

.kv-two-col {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
    gap: 0.65rem 1.5rem;
}

.kv-row {
    display: grid;
    grid-template-columns: minmax(118px, 38%) 1fr;
    gap: 0.35rem 0.85rem;
    align-items: baseline;
    font-size: 0.88rem;
    min-width: 0;
}

.kv-key {
    color: var(--ink-secondary);
    font-weight: 500;
    line-height: 1.45;
}

.kv-val {
    color: var(--ink-primary);
    min-width: 0;
    overflow-wrap: anywhere;
    line-height: 1.45;
}

/* Identity and subpanels */
.identity-box {
    background: var(--surface-canvas);
    border: 1px solid var(--border);
    border-radius: var(--radius-md);
    padding: 0.95rem 1.05rem;
    margin-bottom: 1rem;
}

.subsystem-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(290px, 1fr));
    gap: 0.9rem;
}

.subpanel {
    border: 1px solid var(--border);
    border-radius: var(--radius-md);
    padding: 1rem 1.05rem;
    background: var(--surface-sheet);
    min-width: 0;
}

.subpanel-head {
    display: flex;
    align-items: center;
    gap: 0.5rem;
    margin-bottom: 0.8rem;
    padding-bottom: 0.55rem;
    border-bottom: 1px solid var(--border);
}

.subpanel-icon {
    color: var(--ink-secondary);
    display: inline-flex;
}

/* Meters */
.meter {
    width: 100%;
    height: 7px;
    background: var(--surface-subtle);
    border-radius: 999px;
    overflow: hidden;
}

.meter-fill {
    display: block;
    height: 100%;
    border-radius: 999px;
}

.meter-ok { background: var(--ok-ink); }
.meter-warn { background: var(--warn-ink); }
.meter-crit { background: var(--crit-ink); }
.meter-brand { background: var(--accent-brand); }
.meter-neutral { background: var(--ink-muted); }

.bar-value {
    display: flex;
    align-items: center;
    gap: 0.65rem;
}

.bar-value .meter {
    flex: 1;
    min-width: 80px;
}

.inline-meter {
    display: inline-flex;
    align-items: center;
    gap: 0.5rem;
    flex-wrap: wrap;
}

/* Drives and volumes */
.drive-list, .compact-list, .alert-list, .entry-list {
    list-style: none;
    display: flex;
    flex-direction: column;
    gap: 0.55rem;
}

.drive-item {
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: 0.6rem;
    padding: 0.6rem 0.75rem;
    border-radius: var(--radius-sm);
    background: var(--surface-canvas);
    border: 1px solid var(--border);
    font-size: 0.86rem;
}

.volume-list {
    display: flex;
    flex-direction: column;
    gap: 0.7rem;
    margin-top: 0.75rem;
}

.volume-row {
    display: flex;
    flex-direction: column;
    gap: 0.35rem;
}

.volume-top {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 0.5rem;
    font-size: 0.86rem;
}

.volume-sub {
    font-size: 0.78rem;
    color: var(--ink-muted);
}

/* Security: clean states and alerts */
.clean-state {
    display: flex;
    align-items: flex-start;
    gap: 0.5rem;
    padding: 0.7rem 0.8rem;
    border-radius: var(--radius-sm);
    background: var(--ok-bg);
    color: var(--ok-ink);
    font-size: 0.86rem;
    line-height: 1.45;
}

.alert-item {
    padding: 0.7rem 0.85rem;
    border-radius: var(--radius-sm);
    background: var(--crit-bg);
    border: 1px solid var(--crit-border);
    font-size: 0.86rem;
}

.alert-item-head {
    display: flex;
    align-items: center;
    gap: 0.45rem;
    flex-wrap: wrap;
    margin-bottom: 0.35rem;
}

.alert-item-path {
    margin-bottom: 0.3rem;
}

.alert-item-reason {
    color: var(--crit-ink);
    font-size: 0.82rem;
    font-weight: 500;
}

.entry-item {
    padding: 0.55rem 0.7rem;
    border-radius: var(--radius-sm);
    background: var(--surface-canvas);
    border: 1px solid var(--border);
    font-size: 0.85rem;
}

.entry-path {
    margin-top: 0.3rem;
}

.sub-block {
    margin-top: 0.85rem;
    padding-top: 0.75rem;
    border-top: 1px solid var(--border);
}

.chip-wrap {
    display: flex;
    flex-wrap: wrap;
    gap: 0.38rem;
}

.port-chip {
    display: inline-flex;
    align-items: center;
    gap: 0.25rem;
    padding: 0.18rem 0.5rem;
    border-radius: var(--radius-sm);
    background: var(--surface-subtle);
    font-size: 0.8rem;
    color: var(--ink-secondary);
}

/* Alert callout */
.callout {
    display: flex;
    align-items: flex-start;
    gap: 0.7rem;
    padding: 0.85rem 1rem;
    border-radius: var(--radius-md);
    margin-bottom: 1rem;
    font-size: 0.88rem;
}

.callout-warn {
    background: var(--warn-bg);
    border: 1px solid var(--warn-border);
    color: var(--warn-ink);
}

.callout p {
    margin-top: 0.2rem;
    color: var(--ink-primary);
    font-size: 0.85rem;
}

/* Badges and tones */
.pill {
    display: inline-flex;
    align-items: center;
    gap: 0.3rem;
    padding: 0.14rem 0.52rem;
    border-radius: 999px;
    font-size: 0.76rem;
    font-weight: 600;
    line-height: 1.4;
    border: 1px solid transparent;
    white-space: nowrap;
}

.pill-ok { background: var(--ok-bg); color: var(--ok-ink); border-color: var(--ok-border); }
.pill-warn { background: var(--warn-bg); color: var(--warn-ink); border-color: var(--warn-border); }
.pill-crit { background: var(--crit-bg); color: var(--crit-ink); border-color: var(--crit-border); }
.pill-info { background: var(--info-bg); color: var(--info-ink); border-color: var(--info-border); }
.pill-neutral { background: var(--neutral-bg); color: var(--neutral-ink); border-color: var(--neutral-border); }

.tone-ok { color: var(--ok-ink); }
.tone-warn { color: var(--warn-ink); }
.tone-crit { color: var(--crit-ink); }
.tone-info { color: var(--info-ink); }
.muted { color: var(--ink-muted); font-size: 0.84em; }

/* Code and one-click copy */
code {
    font-family: var(--font-mono);
    font-size: 0.82em;
    background: var(--surface-subtle);
    color: var(--ink-primary);
    padding: 0.12rem 0.38rem;
    border-radius: 4px;
    overflow-wrap: anywhere;
}

.code-copy {
    display: inline-flex;
    align-items: center;
    gap: 0.32rem;
    padding: 0.12rem 0.42rem;
    border-radius: 5px;
    border: 1px solid transparent;
    background: var(--surface-subtle);
    color: var(--ink-primary);
    font-family: var(--font-mono);
    font-size: 0.8rem;
    cursor: pointer;
    max-width: 100%;
    text-align: left;
    transition: border-color 140ms ease, background 140ms ease;
}

.code-copy code {
    background: transparent;
    padding: 0;
    font-size: inherit;
}

.code-copy:hover {
    border-color: var(--border-strong);
    background: var(--surface-hover);
}

.copy-glyph {
    color: var(--ink-muted);
    display: inline-flex;
    flex-shrink: 0;
}

.code-copy.copied {
    border-color: var(--ok-border);
    background: var(--ok-bg);
    color: var(--ok-ink);
}

.code-copy.copied .copy-glyph {
    color: var(--ok-ink);
}

pre {
    background: var(--surface-canvas);
    border: 1px solid var(--border);
    border-radius: var(--radius-sm);
    padding: 0.7rem 0.8rem;
    overflow-x: auto;
    font-family: var(--font-mono);
    font-size: 0.78rem;
    line-height: 1.5;
    color: var(--ink-primary);
}

/* Native collapsible */
.collapsible-summary {
    list-style: none;
    cursor: pointer;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 0.75rem;
}

.collapsible-summary::-webkit-details-marker {
    display: none;
}

.collapsible .chevron {
    color: var(--ink-muted);
    transition: transform 160ms ease;
}

.collapsible[open] .chevron {
    transform: rotate(180deg);
}

.collapsible-body {
    margin-top: 1rem;
    padding-top: 0.9rem;
    border-top: 1px solid var(--border);
}

/* Report index list and empty / 404 state */
.report-list {
    display: flex;
    flex-direction: column;
    gap: 0.6rem;
}

.report-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 0.9rem;
    padding: 0.95rem 1.05rem;
    border-radius: var(--radius-md);
    border: 1px solid var(--border);
    background: var(--surface-sheet);
    color: var(--ink-primary);
    transition: border-color 140ms ease, background 140ms ease;
}

.report-row:hover {
    border-color: var(--accent-brand);
    background: var(--surface-canvas);
    text-decoration: none;
}

.report-row-title {
    font-weight: 600;
    font-size: 0.98rem;
}

.report-row-meta {
    font-size: 0.82rem;
    color: var(--ink-secondary);
    margin-top: 0.2rem;
    display: flex;
    flex-wrap: wrap;
    gap: 0.35rem 1rem;
}

.empty-panel {
    background: var(--surface-sheet);
    border: 1px solid var(--border);
    border-radius: var(--radius-lg);
    padding: 2rem 1.5rem;
    max-width: 560px;
    margin: 2rem auto;
}

.empty-icon {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    width: 44px;
    height: 44px;
    border-radius: 10px;
    background: var(--surface-subtle);
    color: var(--ink-secondary);
    margin-bottom: 1rem;
}

.empty-panel h1 {
    font-size: 1.25rem;
    font-weight: 700;
    margin-bottom: 0.5rem;
}

.empty-panel p {
    color: var(--ink-secondary);
    font-size: 0.92rem;
    line-height: 1.6;
    margin-bottom: 1.15rem;
}

.empty-actions {
    display: flex;
    flex-wrap: wrap;
    gap: 0.6rem;
}

/* Footer */
.footer {
    margin-top: 1.75rem;
    padding-top: 1rem;
    border-top: 1px solid var(--border);
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 0.5rem;
    font-size: 0.8rem;
    color: var(--ink-muted);
}

/* Floating copy toast */
.toast {
    position: fixed;
    bottom: 1.25rem;
    right: 1.25rem;
    background: var(--ink-primary);
    color: var(--surface-sheet);
    padding: 0.55rem 0.9rem;
    border-radius: var(--radius-sm);
    font-size: 0.84rem;
    font-weight: 500;
    opacity: 0;
    pointer-events: none;
    transform: translateY(6px);
    transition: opacity 150ms ease, transform 150ms ease;
    z-index: 50;
}

.toast.show {
    opacity: 1;
    transform: translateY(0);
}

/* Mobile layout */
@media (max-width: 600px) {
    .page { padding: 0.85rem 0.75rem 2.5rem; }
    .hero, .section { padding: 1rem 0.95rem; }
    .kv-row { grid-template-columns: 1fr; gap: 0.15rem; }
    .osi-layer { grid-template-columns: 42px 1fr; gap: 0.6rem; }
    .osi-tag { width: 40px; height: 26px; font-size: 0.74rem; }
    .topbar-inner { padding: 0.6rem 0.75rem; }
    .btn-label-sm { display: none; }
}

/* Respect reduced motion preference */
@media (prefers-reduced-motion: reduce) {
    html { scroll-behavior: auto; }
    *, *::before, *::after { transition: none !important; animation: none !important; }
}

/* Print and PDF export */
@media print {
    :root, [data-theme="dark"] {
        --surface-canvas: #FFFFFF;
        --surface-sheet: #FFFFFF;
        --surface-subtle: #F3F4F6;
        --border: #D1D5DB;
        --ink-primary: #000000;
        --ink-secondary: #374151;
        --ink-muted: #4B5563;
    }
    body { background: #FFFFFF; font-size: 11pt; }
    .topbar-actions, .section-nav, .toast, .copy-glyph { display: none !important; }
    .page { max-width: 100%; padding: 0.5rem 0; }
    .hero, .section, .subpanel { break-inside: avoid; box-shadow: none; }
    .code-copy { border: none; background: transparent; padding: 0; }
}
"""

_THEME_INIT_JS = """
(function(){
  try {
    var saved = localStorage.getItem('rei-theme');
    if (saved === 'dark' || saved === 'light') {
      document.documentElement.setAttribute('data-theme', saved);
    } else if (window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches) {
      document.documentElement.setAttribute('data-theme', 'dark');
    }
  } catch (e) {}
})();
"""

_INTERACTION_JS = """
(function(){
  var themeBtn = document.getElementById('theme-toggle');
  function syncThemeBtn() {
    if (!themeBtn) return;
    var isDark = document.documentElement.getAttribute('data-theme') === 'dark';
    var lbl = themeBtn.querySelector('.theme-label');
    var sun = themeBtn.querySelector('.ico-sun');
    var moon = themeBtn.querySelector('.ico-moon');
    if (lbl) lbl.textContent = isDark ? 'Light' : 'Dark';
    if (sun) sun.style.display = isDark ? 'inline-flex' : 'none';
    if (moon) moon.style.display = isDark ? 'none' : 'inline-flex';
  }
  syncThemeBtn();
  if (themeBtn) {
    themeBtn.addEventListener('click', function(){
      var next = document.documentElement.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
      document.documentElement.setAttribute('data-theme', next);
      try { localStorage.setItem('rei-theme', next); } catch (e) {}
      syncThemeBtn();
    });
  }

  var toast = document.getElementById('copy-toast');
  var toastTimer = null;
  function showToast(msg) {
    if (!toast) return;
    toast.textContent = msg;
    toast.classList.add('show');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function(){ toast.classList.remove('show'); }, 1800);
  }

  function copyValue(text, btn) {
    function markDone() {
      btn.classList.add('copied');
      showToast('Copied to clipboard');
      setTimeout(function(){ btn.classList.remove('copied'); }, 1400);
    }
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(markDone).catch(function(){ fallbackCopy(text, markDone); });
    } else {
      fallbackCopy(text, markDone);
    }
  }

  function fallbackCopy(text, done) {
    var ta = document.createElement('textarea');
    ta.value = text;
    ta.setAttribute('readonly', '');
    ta.style.position = 'fixed';
    ta.style.opacity = '0';
    document.body.appendChild(ta);
    ta.select();
    try { document.execCommand('copy'); done(); } catch (e) {}
    document.body.removeChild(ta);
  }

  document.addEventListener('click', function(ev){
    var target = ev.target.closest ? ev.target.closest('[data-copy]') : null;
    if (target) {
      copyValue(target.getAttribute('data-copy') || '', target);
    }
  });

  var printBtn = document.getElementById('print-btn');
  if (printBtn) {
    printBtn.addEventListener('click', function(){
      document.querySelectorAll('details.collapsible').forEach(function(d){ d.open = true; });
      window.print();
    });
  }

  var navLinks = Array.prototype.slice.call(document.querySelectorAll('.nav-pill'));
  if (navLinks.length && 'IntersectionObserver' in window) {
    var byId = {};
    navLinks.forEach(function(a){
      var id = (a.getAttribute('href') || '').replace(/^#/, '');
      if (id) byId[id] = a;
    });
    var observer = new IntersectionObserver(function(entries){
      entries.forEach(function(entry){
        if (entry.isIntersecting && byId[entry.target.id]) {
          navLinks.forEach(function(a){ a.classList.remove('is-active'); });
          byId[entry.target.id].classList.add('is-active');
        }
      });
    }, { rootMargin: '-18% 0px -68% 0px', threshold: 0 });
    Object.keys(byId).forEach(function(id){
      var el = document.getElementById(id);
      if (el) observer.observe(el);
    });
  }
})();
"""


def _render_topbar(report_id: Optional[str] = None, show_report_actions: bool = False) -> str:
    """Render the shared top bar with REI branding and utility controls."""
    ref_html = (
        f'<span class="brand-sep">/</span><span class="report-ref">#{_esc(report_id)}</span>'
        if report_id
        else ""
    )
    report_actions = ""
    if show_report_actions and report_id:
        report_actions = (
            f'<a class="tool-btn" href="/api/v1/report/{_esc(report_id)}" target="_blank" rel="noopener">'
            f'{svg_icon("file-code", 15)}<span class="btn-label-sm">JSON</span></a>'
            '<button type="button" id="print-btn" class="tool-btn">'
            f'{svg_icon("printer", 15)}<span class="btn-label-sm">Print</span></button>'
        )

    theme_btn = (
        '<button type="button" id="theme-toggle" class="tool-btn" aria-label="Toggle color theme">'
        f'<span class="ico-sun" style="display:none">{svg_icon("sun", 15)}</span>'
        f'<span class="ico-moon">{svg_icon("moon", 15)}</span>'
        '<span class="theme-label">Dark</span>'
        "</button>"
    )

    return f"""
    <header class="topbar">
        <div class="topbar-inner">
            <a class="brand" href="/">
                <span class="brand-mark">{svg_icon("brand", 18)}</span>
                <span>REI Diagnostics</span>
                {ref_html}
            </a>
            <div class="topbar-actions">
                {report_actions}
                {theme_btn}
            </div>
        </div>
    </header>
    """


def render_report_html(report: Any) -> str:
    """Render the full self-contained HTML diagnostic report for REI."""
    dt_str = _format_timestamp(getattr(report, "created_at", 0.0) or 0.0)
    status_tone, status_label, status_icon = _status_meta(getattr(report, "overall_status", "OK"))

    hw = _extract_section_dict(report, "hardware", "hardware")
    hw_audit = _extract_section_dict(report, "hardware_audit", "hardware_audit")
    malware_audit = _extract_section_dict(report, "malware_audit", "malware_audit")
    osi = _extract_section_dict(report, "osi_network", "osi_network", "osi")
    perf_audit = _extract_section_dict(report, "performance_audit", "performance_audit")
    stab_audit = _extract_section_dict(report, "stability_audit", "stability_audit")
    stor_audit = _extract_section_dict(report, "storage_audit", "storage_audit")
    periph_audit = _extract_section_dict(report, "peripherals_audit", "peripherals_audit")
    dom_audit = _extract_section_dict(report, "domain_audit", "domain_audit")
    switch_audit = _extract_section_dict(report, "switch_audit", "switch_audit")
    telemetry = getattr(report, "telemetry", {}) if isinstance(getattr(report, "telemetry", {}), dict) else {}
    ai_analysis = getattr(report, "ai_analysis", None)

    ai_html = _render_ai_section(ai_analysis, getattr(report, "overall_status", "OK"))
    switch_html = _render_switch_section(switch_audit)
    perf_html = _render_performance_section(perf_audit)
    stab_html = _render_stability_section(stab_audit)
    stor_html = _render_storage_section(stor_audit)
    periph_html = _render_peripherals_section(periph_audit)
    dom_html = _render_domain_section(dom_audit)
    osi_html = _render_osi_section(osi)
    hw_html = _render_hardware_section(hw, hw_audit, getattr(report, "os_type", "Unknown"))
    sec_html = _render_security_section(malware_audit)

    has_structured = any(
        (ai_html, switch_html, perf_html, stab_html, stor_html, periph_html, dom_html, osi_html, hw_html, sec_html)
    )
    telemetry_html = _render_telemetry_section(telemetry, default_open=not has_structured)

    # Quick navigation links only for present sections
    nav_items: List[Tuple[str, str, str]] = []
    if ai_html:
        nav_items.append(("sec-diagnosis", "Diagnosis", "diagnosis"))
    if switch_html:
        nav_items.append(("sec-switch", "Switch", "layers"))
    if perf_html:
        nav_items.append(("sec-performance", "Performance", "gauge"))
    if stab_html:
        nav_items.append(("sec-stability", "Stability", "diagnosis"))
    if stor_html:
        nav_items.append(("sec-storage", "Storage", "drive"))
    if periph_html:
        nav_items.append(("sec-peripherals", "Peripherals", "printer"))
    if dom_html:
        nav_items.append(("sec-domain", "Domain", "users"))
    if osi_html:
        nav_items.append(("sec-network", "OSI Network", "layers"))
    if hw_html:
        nav_items.append(("sec-hardware", "Hardware", "cpu"))
    if sec_html:
        nav_items.append(("sec-security", "Security", "shield"))
    if telemetry_html:
        nav_items.append(("sec-telemetry", "Telemetry", "terminal"))

    nav_html = ""
    if len(nav_items) > 1:
        pills = "".join(
            f'<a class="nav-pill{" is-active" if idx == 0 else ""}" href="#{sec_id}">'
            f"{svg_icon(icon_name, 14)}<span>{_esc(label)}</span></a>"
            for idx, (sec_id, label, icon_name) in enumerate(nav_items)
        )
        nav_html = f'<nav class="section-nav" aria-label="Report sections"><div class="section-nav-inner">{pills}</div></nav>'

    # Vital signs
    vital_tiles = _build_vitals(
        hw_audit,
        osi,
        malware_audit,
        telemetry,
        switch_audit=switch_audit,
        performance_audit=perf_audit,
        stability_audit=stab_audit,
        storage_audit=stor_audit,
        peripherals_audit=periph_audit,
        domain_audit=dom_audit,
    )
    vitals_html = f'<div class="vitals-grid">{"".join(vital_tiles)}</div>' if vital_tiles else ""

    # Header metadata
    sys_info = hw_audit.get("system", {}) if isinstance(hw_audit.get("system"), dict) else {}
    sw_ident = switch_audit.get("identity", {}) if isinstance(switch_audit.get("identity"), dict) else {}
    os_display = (
        sys_info.get("os_name")
        or hw.get("os_name")
        or (f"{switch_audit.get('vendor_name')} ({sw_ident.get('model')})" if switch_audit and sw_ident.get("model") else None)
        or _format_os(getattr(report, "os_type", ""))
    )
    cat_display = _format_category(getattr(report, "category", "GENERAL"))
    hostname = str(getattr(report, "hostname", "Remote host"))
    report_id = str(getattr(report, "report_id", "latest"))

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>REI — {_esc(hostname)}</title>
    <script>{_THEME_INIT_JS}</script>
    <style>{_BASE_CSS}</style>
</head>
<body>
    {_render_topbar(report_id=report_id, show_report_actions=True)}
    <main class="page">
        <section class="hero" aria-label="Host summary">
            <div class="hero-top">
                <h1 class="hero-host">{_esc(hostname)}</h1>
                <div class="verdict-stamp verdict-{status_tone}">
                    {svg_icon(status_icon, 16)}
                    <span>{_esc(status_label)}</span>
                </div>
            </div>
            <div class="hero-facts">
                <div class="hero-fact"><span class="hero-fact-label">System</span><strong>{_esc(os_display)}</strong></div>
                <div class="hero-fact"><span class="hero-fact-label">Scope</span><strong>{_esc(cat_display)}</strong></div>
                <div class="hero-fact"><span class="hero-fact-label">Captured</span><strong>{_esc(dt_str)}</strong></div>
                <div class="hero-fact"><span class="hero-fact-label">Report</span>{_copy_code(report_id)}</div>
            </div>
            {vitals_html}
        </section>

        {nav_html}
        {ai_html}
        {switch_html}
        {perf_html}
        {stab_html}
        {stor_html}
        {periph_html}
        {dom_html}
        {osi_html}
        {hw_html}
        {sec_html}
        {telemetry_html}

        <footer class="footer">
            <span>REI — Pocket Field Diagnostic Hub</span>
            <span>In-memory local report</span>
        </footer>
    </main>
    <div id="copy-toast" class="toast" role="status" aria-live="polite"></div>
    <script>{_INTERACTION_JS}</script>
</body>
</html>"""


def render_index_html(reports: List[Any]) -> str:
    """Render the local index of diagnostic reports currently held in memory."""
    if reports:
        ordered = sorted(reports, key=lambda r: getattr(r, "created_at", 0.0), reverse=True)
        rows: List[str] = []
        for rep in ordered:
            rep_id = str(getattr(rep, "report_id", ""))
            host = str(getattr(rep, "hostname", "Remote host"))
            os_lbl = _format_os(getattr(rep, "os_type", ""))
            cat_lbl = _format_category(getattr(rep, "category", "GENERAL"))
            dt_str = _format_timestamp(getattr(rep, "created_at", 0.0) or 0.0)
            tone, st_lbl, st_ico = _status_meta(getattr(rep, "overall_status", "OK"))
            rows.append(
                f'<a class="report-row" href="/r/{_esc(rep_id)}">'
                "<div>"
                f'<div class="report-row-title">{_esc(host)}</div>'
                '<div class="report-row-meta">'
                f"<span>{_esc(os_lbl)}</span>"
                f"<span>{_esc(cat_lbl)}</span>"
                f"<span>{_esc(dt_str)}</span>"
                f"<span><code>#{_esc(rep_id)}</code></span>"
                "</div>"
                "</div>"
                f"{_pill(st_lbl, tone, st_ico)}"
                "</a>"
            )
        body_html = f"""
        <section class="section">
            <div class="section-head">
                <div class="section-title-group">
                    <span class="section-icon">{svg_icon("inbox", 18)}</span>
                    <div>
                        <h2>Reports captured in this session</h2>
                        <p class="section-desc">{len(ordered)} report(s) available in REI local memory</p>
                    </div>
                </div>
            </div>
            <div class="report-list">
                {"".join(rows)}
            </div>
        </section>
        """
    else:
        body_html = f"""
        <div class="empty-panel">
            <div class="empty-icon">{svg_icon("inbox", 22)}</div>
            <h1>No reports in memory yet</h1>
            <p>
                REI keeps diagnostic results in memory during the active session.
                Run an endpoint or switch audit from the device OLED screen to generate the first report.
            </p>
            <div class="empty-actions">
                <a class="tool-btn tool-btn-primary" href="/health">Check server health</a>
            </div>
        </div>
        """

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>REI — Diagnostics Portal</title>
    <script>{_THEME_INIT_JS}</script>
    <style>{_BASE_CSS}</style>
</head>
<body>
    {_render_topbar(report_id=None, show_report_actions=False)}
    <main class="page">
        {body_html}
        <footer class="footer">
            <span>REI — Pocket Field Diagnostic Hub</span>
            <span>Local telemetry server</span>
        </footer>
    </main>
    <script>{_INTERACTION_JS}</script>
</body>
</html>"""


def render_not_found_html(report_id: str, has_latest: bool = False) -> str:
    """Render a clear 404 page with guidance for the field technician."""
    actions: List[str] = []
    if has_latest:
        actions.append(
            f'<a class="tool-btn tool-btn-primary" href="/r/latest">'
            f'{svg_icon("diagnosis", 15)}<span>Open latest report</span></a>'
        )
    actions.append(
        f'<a class="tool-btn" href="/">'
        f'{svg_icon("arrow-left", 15)}<span>View report list</span></a>'
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>REI — Report Unavailable</title>
    <script>{_THEME_INIT_JS}</script>
    <style>{_BASE_CSS}</style>
</head>
<body>
    {_render_topbar(report_id=report_id, show_report_actions=False)}
    <main class="page">
        <div class="empty-panel">
            <div class="empty-icon">{svg_icon("search-x", 22)}</div>
            <h1>The requested report is no longer in memory</h1>
            <p>
                Identifier <code>{_esc(report_id)}</code> was not found.
                REI stores reports in RAM only, and they are cleared when the device reboots.
                Re-run the diagnostic from REI or open the most recent available report.
            </p>
            <div class="empty-actions">
                {"".join(actions)}
            </div>
        </div>
    </main>
    <script>{_INTERACTION_JS}</script>
</body>
</html>"""

