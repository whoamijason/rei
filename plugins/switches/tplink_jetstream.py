"""
REI - Multi-Category Profile for TP-Link JetStream / Omada Switches (plugins/switches/tplink_jetstream.py)

Read-only implementation covering all 7 diagnostic categories using preferred
38400 8-N-1 baudrate, pagination disable (`no clipaging`), and
`support_level="partial"` so the HTML report and Gemini AI also analyze full
CLI command outputs.
"""

from collections import defaultdict
import logging
import re
from typing import Any, Dict, Final, List, Optional, Set, Tuple

from .base import (
    FindingsCollector,
    ISwitchProfile,
    SerialConnectionProtocol,
    SwitchAuditOutcome,
    SwitchCategory,
    SwitchCommand,
    build_empty_switch_audit,
    normalize_switch_category,
    regex_first_group,
)

logger = logging.getLogger("REI.Switches.TPLink")

_TPLINK_CLI_ERROR_TOKENS: Final[Tuple[str, ...]] = (
    "error: bad command",
    "invalid parameter",
    "invalid input",
    "ambiguous command",
    "incomplete command",
    "unknown command",
    "command not found",
    "[error executing",
)

_TPLINK_IFACE_RE = re.compile(
    r"^((?:Gi|Te|Tw|Fa|Po)\d+(?:/\d+)*)\s+.*?\b(LinkUp|LinkDown|Up|Down|Disabled)\b(.*)$",
    re.IGNORECASE,
)
_TPLINK_VLAN_RE = re.compile(r"^(\d{1,4})\s+(\S+)\s+(active|inactive|suspend)\b", re.IGNORECASE)
_TPLINK_TRUNK_RE = re.compile(
    r"(?:Port\s+)?((?:Gi|Te|Tw|Fa|Po)\d+(?:/\d+)*)\s+.*?Trunk\b.*?(?:Native-VLAN|PVID)\s*:?\s*(\d+)(?:.*?(?:Allowed|Tagged)\s*:?\s*([\d,\-]+))?",
    re.IGNORECASE,
)
_TPLINK_MAC_RE = re.compile(
    r"([0-9a-fA-F]{2}(?:[:-][0-9a-fA-F]{2}){5}|[0-9a-fA-F]{4}\.[0-9a-fA-F]{4}\.[0-9a-fA-F]{4})\s+"
    r"(\d{1,4})\s+((?:Gi|Te|Tw|Fa|Po)\d+(?:/\d+)*)",
    re.IGNORECASE,
)
_TPLINK_LAG_RE = re.compile(
    r"Group\s+(\d+)\s+(LACP|Static|PAgP)\s+(.*)$",
    re.IGNORECASE,
)
_TPLINK_LAG_MEMBER_RE = re.compile(r"((?:Gi|Te|Tw|Fa)\d+(?:/\d+)*)\(([^)]+)\)", re.IGNORECASE)
_TPLINK_POE_PORT_RE = re.compile(
    r"^((?:Gi|Te|Tw|Fa)\d+(?:/\d+)*)\s+(Enable|Disable)\s+(On|Off|Fault|Overload|Power-Deny|Short)\s+(\d+(?:\.\d+)?)\s*W?",
    re.IGNORECASE,
)
_TPLINK_LLDP_RE = re.compile(r"^((?:Gi|Te|Tw|Fa)\d+(?:/\d+)*)\s+(\S+)(?:\s+(\S+))?", re.IGNORECASE)
_TPLINK_ARP_RE = re.compile(
    r"(\d{1,3}(?:\.\d{1,3}){3})\s+([0-9a-fA-F]{2}(?:[:-][0-9a-fA-F]{2}){5})",
    re.IGNORECASE,
)

_TPLINK_IDENTITY_COMMANDS: Tuple[SwitchCommand, ...] = (
    SwitchCommand(
        "version",
        "show system-info",
        "Reading TP-Link info...",
        timeout_seconds=15.0,
        fallback_commands=("show version",),
    ),
)

_TPLINK_CATEGORY_MAP: Dict[str, Tuple[SwitchCommand, ...]] = {
    SwitchCategory.GENERAL.value: (
        SwitchCommand("interfaces_status", "show interface status", "Reading interfaces...", timeout_seconds=20.0),
        SwitchCommand("vlans", "show vlan brief", "Reading VLANs...", timeout_seconds=18.0, fallback_commands=("show vlan",)),
        SwitchCommand("stp", "show spanning-tree summary", "Checking STP...", timeout_seconds=15.0, optional=True),
        SwitchCommand(
            "lldp",
            "show lldp neighbor-information",
            "Finding LLDP peers...",
            timeout_seconds=15.0,
            optional=True,
            fallback_commands=("show lldp neighbors",),
        ),
        SwitchCommand(
            "logging",
            "show logging buffer",
            "Checking logs...",
            requires_privileged=True,
            timeout_seconds=20.0,
            optional=True,
            max_lines=150,
        ),
    ),
    SwitchCategory.VLANS_TRUNKS.value: (
        SwitchCommand("vlans", "show vlan", "Reading VLAN table...", timeout_seconds=20.0, fallback_commands=("show vlan brief",)),
        SwitchCommand(
            "trunks",
            "show interface switchport",
            "Auditing switchports...",
            timeout_seconds=22.0,
            optional=True,
            max_lines=250,
        ),
        SwitchCommand("interfaces_status", "show interface status", "Checking ports...", timeout_seconds=20.0),
    ),
    SwitchCategory.MAC_TABLE.value: (
        SwitchCommand(
            "mac_count",
            "show mac address-table count",
            "Counting MAC table...",
            timeout_seconds=15.0,
            optional=True,
        ),
        SwitchCommand(
            "mac_dynamic",
            "show mac address-table dynamic",
            "Reading MAC table...",
            timeout_seconds=25.0,
            fallback_commands=("show mac address-table",),
            max_lines=350,
            max_output_bytes=36864,
        ),
        SwitchCommand(
            "port_security",
            "show port-security",
            "Checking Port-Security...",
            timeout_seconds=15.0,
            optional=True,
        ),
    ),
    SwitchCategory.STP.value: (
        SwitchCommand("stp", "show spanning-tree summary", "Reading STP summary...", timeout_seconds=15.0),
        SwitchCommand(
            "stp_active",
            "show spanning-tree active",
            "Checking STP ports...",
            timeout_seconds=20.0,
            optional=True,
            max_lines=200,
        ),
        SwitchCommand(
            "loopback_detection",
            "show loopback-detection global",
            "Checking Loopback Det...",
            timeout_seconds=15.0,
            optional=True,
            fallback_commands=("show loopback-detection interface",),
        ),
    ),
    SwitchCategory.INTERFACES.value: (
        SwitchCommand("interfaces_status", "show interface status", "Reading interfaces...", timeout_seconds=20.0),
        SwitchCommand(
            "interface_errors",
            "show interface counters",
            "Analyzing counters...",
            timeout_seconds=22.0,
            optional=True,
            max_lines=250,
        ),
        SwitchCommand(
            "etherchannel",
            "show etherchannel summary",
            "Checking LAG/LACP...",
            timeout_seconds=15.0,
            optional=True,
            fallback_commands=("show lacp",),
        ),
        SwitchCommand(
            "transceivers",
            "show interface transceiver",
            "Checking SFP/DOM...",
            timeout_seconds=18.0,
            optional=True,
            fallback_commands=("show ddm status",),
        ),
        SwitchCommand(
            "lldp",
            "show lldp neighbor-information",
            "Finding LLDP peers...",
            timeout_seconds=15.0,
            optional=True,
            fallback_commands=("show lldp neighbors",),
        ),
    ),
    SwitchCategory.POE.value: (
        SwitchCommand(
            "poe",
            "show power inline global",
            "Checking PoE budget...",
            timeout_seconds=18.0,
            optional=True,
            fallback_commands=("show power inline",),
        ),
        SwitchCommand(
            "poe_ports",
            "show power inline information interface",
            "Reading PoE ports...",
            timeout_seconds=22.0,
            optional=True,
            fallback_commands=("show power inline configuration interface",),
            max_lines=220,
        ),
    ),
    SwitchCategory.DHCP_L3.value: (
        SwitchCommand("ip_int_brief", "show ip interface", "Checking mgmt IP...", timeout_seconds=18.0, optional=True),
        SwitchCommand("default_gw", "show ip route", "Querying L3 routes...", timeout_seconds=18.0, optional=True, max_lines=120),
        SwitchCommand("dhcp_snooping", "show ip dhcp snooping", "Auditing DHCP Snoop...", timeout_seconds=18.0, optional=True),
        SwitchCommand("arp", "show arp", "Reading ARP table...", timeout_seconds=18.0, optional=True, max_lines=200),
    ),
}


class TPLinkJetStreamProfile(ISwitchProfile):
    """Read-only profile for TP-Link JetStream / Omada switches."""

    @property
    def vendor_id(self) -> str:
        return "tplink_jetstream"

    @property
    def display_name(self) -> str:
        return "TP-LINK"

    @property
    def netmiko_device_type(self) -> str:
        return "tplink_jetstream_serial"

    @property
    def preferred_baudrates(self) -> Tuple[int, ...]:
        return (38400, 115200, 9600)

    @property
    def probe_commands(self) -> Tuple[str, ...]:
        return ("show system-info", "show version")

    @property
    def supported_categories(self) -> Tuple[str, ...]:
        return (
            SwitchCategory.GENERAL.value,
            SwitchCategory.VLANS_TRUNKS.value,
            SwitchCategory.MAC_TABLE.value,
            SwitchCategory.STP.value,
            SwitchCategory.INTERFACES.value,
            SwitchCategory.POE.value,
            SwitchCategory.DHCP_L3.value,
        )

    def get_category_support_level(self, category: Optional[str]) -> str:
        norm = normalize_switch_category(category)
        if norm in self.supported_categories:
            return "partial"
        return "fallback"

    def is_cli_error(self, output: str) -> bool:
        low = (output or "").strip().lower()
        if not low:
            return False
        return any(tok in low for tok in _TPLINK_CLI_ERROR_TOKENS)

    def match_passive(self, banner: str, prompt: str = "") -> float:
        text = f"{banner or ''}\n{prompt or ''}"
        if re.search(r"\btp-?link\b|\bjetstream\b|\btl-s[gx]\d+|\bomada\b", text, re.IGNORECASE):
            return 0.90
        return 0.0

    def match_probe_output(self, output: str) -> float:
        text = output or ""
        if re.search(r"TP-?LINK|JetStream|TL-S[GX]\d+", text, re.IGNORECASE):
            return 0.95
        return 0.0

    def get_identity_commands(self) -> List[SwitchCommand]:
        return list(_TPLINK_IDENTITY_COMMANDS)

    def get_category_commands(
        self,
        category: str = SwitchCategory.GENERAL.value,
        is_privileged: bool = True,
    ) -> List[SwitchCommand]:
        norm = normalize_switch_category(category)
        return list(_TPLINK_CATEGORY_MAP.get(norm, _TPLINK_CATEGORY_MAP[SwitchCategory.GENERAL.value]))

    def prepare_session(self, connection: Any) -> None:
        if not isinstance(connection, SerialConnectionProtocol):
            return
        for cmd in ("no clipaging", "terminal length 0"):
            try:
                out = str(connection.send_command(cmd, read_timeout=4) or "")
                if not self.is_cli_error(out):
                    return
            except (TimeoutError, OSError, RuntimeError, ValueError) as ex:
                logger.debug(f"[tplink_jetstream] Error applying '{cmd}': {ex}")
            except Exception as ex:
                logger.debug(f"[tplink_jetstream] Driver error on '{cmd}': {type(ex).__name__}: {ex}")

    def get_mock_outputs(self, category: str = SwitchCategory.GENERAL.value) -> Dict[str, str]:
        norm = normalize_switch_category(category)
        sys_info = (
            "System Name: SW-TPLINK-LAB\n"
            "Hardware Version: TL-SG3428MP 2.0\n"
            "Firmware Version: 2.0.5 Build 20230510\n"
            "Running Time: 12 days 04:15:22\n"
        )
        if norm == SwitchCategory.VLANS_TRUNKS.value:
            return {
                "version": sys_info,
                "vlans": "1 default active\n10 DATA active\n20 VOICE active\n",
                "trunks": "Port Gi1/0/24 Mode Trunk Native-VLAN 1 Allowed 1,10,20\n",
                "interfaces_status": "Gi1/0/1 LinkUp 1000M Full\nGi1/0/24 LinkUp 1000M Full\n",
            }
        if norm == SwitchCategory.MAC_TABLE.value:
            return {
                "version": sys_info,
                "mac_count": "Total MAC Addresses: 8\n",
                "mac_dynamic": (
                    "00-1A-2B-3C-4D-01  10  Gi1/0/1  dynamic\n"
                    "00-1A-2B-3C-4D-02  10  Gi1/0/2  dynamic\n"
                ),
                "port_security": "Port Security disabled\n",
            }
        if norm == SwitchCategory.STP.value:
            return {
                "version": sys_info,
                "stp": "Spanning Tree enabled (RSTP)\n",
                "stp_active": "Gi1/0/24 Root Forwarding\n",
                "loopback_detection": "Loopback Detection: Enabled\n",
            }
        if norm == SwitchCategory.INTERFACES.value:
            return {
                "version": sys_info,
                "interfaces_status": "Gi1/0/1 LinkUp 1000M Full\nGi1/0/24 LinkUp 1000M Full\n",
                "interface_errors": "Gi1/0/1 RxErr: 0 TxErr: 0\n",
                "etherchannel": "Group 1 LACP Gi1/0/23(P) Gi1/0/24(P)\n",
                "lldp": "Gi1/0/24 CORE-SW\n",
            }
        if norm == SwitchCategory.POE.value:
            return {
                "version": sys_info,
                "poe": "System Power Limit: 384.0 W\nSystem Power Consumption: 64.5 W\nRemain Power: 319.5 W\n",
                "poe_ports": "Gi1/0/1 Enable On 15.4W Class3\n",
            }
        if norm == SwitchCategory.DHCP_L3.value:
            return {
                "version": sys_info,
                "ip_int_brief": "VLAN1 192.168.1.254/24 UP\n",
                "default_gw": "0.0.0.0/0 via 192.168.1.1\n",
                "dhcp_snooping": "DHCP Snooping: Enabled\nTrusted Port: Gi1/0/24\n",
                "arp": "192.168.1.1 aa-bb-cc-dd-ee-01 VLAN1\n",
            }
        return {
            "version": sys_info,
            "interfaces_status": "Gi1/0/1 LinkUp 1000M Full\nGi1/0/2 LinkDown Auto\n",
            "vlans": "1 default active\n10 DATA active\n",
            "stp": "Spanning Tree enabled (RSTP)\n",
        }

    def parse_outputs(
        self,
        command_outputs: Dict[str, str],
        context: Optional[Dict[str, Any]] = None,
    ) -> SwitchAuditOutcome:
        ctx = context or {}
        norm_cat = normalize_switch_category(ctx.get("category"))
        sys_out = command_outputs.get("version", "")

        hostname = (
            regex_first_group(r"System\s+Name[ \t]*:[ \t]*([^\r\n]+)", sys_out, re.IGNORECASE)
            or str(ctx.get("hostname_hint") or "")
            or "Switch-TPLink"
        )
        model = (
            regex_first_group(r"Hardware\s+Version[ \t]*:[ \t]*([^\r\n]+)", sys_out, re.IGNORECASE)
            or regex_first_group(r"(TL-S[GX][A-Za-z0-9\-]+)", sys_out, re.IGNORECASE)
            or "TP-Link JetStream"
        )
        fw = regex_first_group(r"Firmware\s+Version[ \t]*:[ \t]*([^\r\n]+)", sys_out, re.IGNORECASE)
        uptime = regex_first_group(r"Running\s+Time[ \t]*:[ \t]*([^\r\n]+)", sys_out, re.IGNORECASE)

        support_level = str(ctx.get("support_level") or self.get_category_support_level(norm_cat))
        audit = build_empty_switch_audit(
            vendor_id=self.vendor_id,
            vendor_name=self.display_name,
            category=norm_cat,
            hostname=hostname,
            context=ctx,
            raw_commands=command_outputs,
            support_level=support_level,
        )
        audit["identity"].update(
            {
                "hostname": hostname,
                "model": model,
                "os_version": fw,
                "uptime": uptime,
            }
        )

        collector = FindingsCollector()

        # Interface parsing (link states, half-duplex, and 10M degradation)
        if_out = command_outputs.get("interfaces_status", "")
        if if_out:
            connected = 0
            down = 0
            disabled = 0
            hd_ports: List[Dict[str, str]] = []
            speed_deg: List[Dict[str, str]] = []
            for ln in if_out.splitlines():
                m = _TPLINK_IFACE_RE.match(ln.strip())
                if not m:
                    continue
                port = m.group(1)
                st = m.group(2).lower()
                tail = (m.group(3) or "").strip()
                if st in ("linkup", "up"):
                    connected += 1
                    if "half" in tail.lower():
                        hd_ports.append({"port": port, "duplex": "Half", "speed": tail[:10], "vlan": ""})
                    if port.lower().startswith(("gi", "te")) and re.search(r"\b10M\b", tail, re.IGNORECASE):
                        speed_deg.append({"port": port, "speed": "10M", "duplex": tail[:10], "vlan": "", "severity": "WARN"})
                elif st == "disabled":
                    disabled += 1
                else:
                    down += 1
            total = connected + down + disabled
            if total > 0:
                audit["interfaces"]["counts"] = {
                    "total": total,
                    "connected": connected,
                    "notconnect": down,
                    "disabled": disabled,
                    "err_disabled": 0,
                    "other": 0,
                }
                audit["interfaces"]["half_duplex_ports"] = hd_ports
                audit["interfaces"]["speed_degraded_ports"] = speed_deg
                if hd_ports:
                    hd_txt = ", ".join(p["port"] for p in hd_ports[:4])
                    collector.add("WARN", "Duplex", f"Active ports in half-duplex: {hd_txt}", "Align duplex settings on both ends")
                if speed_deg:
                    sd_txt = ", ".join(p["port"] for p in speed_deg[:4])
                    collector.add("WARN", "Layer 1", f"Gigabit ports degraded to 10M: {sd_txt}", "Inspect UTP cabling and connectors")

        # VLAN and Trunk parsing
        vlan_out = command_outputs.get("vlans", "")
        if vlan_out:
            vlans_list = []
            suspended_list = []
            for ln in vlan_out.splitlines():
                mv = _TPLINK_VLAN_RE.match(ln.strip())
                if mv:
                    st_v = mv.group(3).lower()
                    vlans_list.append({"id": mv.group(1), "name": mv.group(2), "status": st_v})
                    if st_v != "active":
                        suspended_list.append({"id": mv.group(1), "name": mv.group(2), "status": st_v})
            audit["switching"]["vlans"] = {
                "count": len(vlans_list),
                "vlans": vlans_list[:32],
                "suspended_vlans": suspended_list,
            }
            if suspended_list:
                sv = ", ".join(v["id"] for v in suspended_list[:4])
                collector.add("WARN", "VLANs", f"Inactive/suspended VLAN(s) on TP-Link: {sv}")

        trk_out = command_outputs.get("trunks", "")
        if trk_out:
            trks: List[Dict[str, Any]] = []
            for ln in trk_out.splitlines():
                mt = _TPLINK_TRUNK_RE.search(ln)
                if mt:
                    trks.append(
                        {
                            "port": mt.group(1),
                            "mode": "trunk",
                            "encapsulation": "802.1q",
                            "status": "trunking",
                            "native_vlan": mt.group(2),
                            "allowed_vlans": (mt.group(3) or "").strip(),
                        }
                    )
            if trks:
                natives = sorted({t["native_vlan"] for t in trks if t["native_vlan"]})
                audit["switching"]["trunks"] = {
                    "count": len(trks),
                    "trunks": trks,
                    "native_vlans": natives,
                    "dynamic_trunks": [],
                }
                if len(natives) > 1:
                    collector.add("WARN", "VLANs / Trunks", f"Inconsistent native VLAN across trunks ({', '.join(natives)})")

        # EtherChannel / LACP and LLDP parsing
        lag_out = command_outputs.get("etherchannel", "")
        if lag_out:
            lags: List[Dict[str, Any]] = []
            for ln in lag_out.splitlines():
                ml = _TPLINK_LAG_RE.search(ln)
                if not ml:
                    continue
                members = [
                    {"port": mm.group(1), "flag": mm.group(2), "active": mm.group(2).upper() == "P"}
                    for mm in _TPLINK_LAG_MEMBER_RE.finditer(ml.group(3))
                ]
                has_up = any(mb["active"] for mb in members)
                degraded = (not has_up) or any(not mb["active"] for mb in members)
                lags.append(
                    {
                        "group": ml.group(1),
                        "port_channel": f"Po{ml.group(1)}",
                        "flags": "UP" if has_up else "DOWN",
                        "protocol": ml.group(2),
                        "status": "up" if has_up else "down",
                        "members": members,
                        "degraded": degraded,
                    }
                )
            if lags:
                audit["interfaces"]["lag"] = lags
                deg = [ch for ch in lags if ch["degraded"]]
                if deg:
                    collector.add("WARN", "EtherChannel / LACP", f"{len(deg)} degraded LAG group(s)", "Run: show etherchannel summary")

        lldp_out = command_outputs.get("lldp", "")
        if lldp_out:
            nbs = [
                {
                    "device_id": ml.group(2),
                    "local_intf": ml.group(1),
                    "platform": "LLDP",
                    "port_id": ml.group(3) or "N/A",
                    "protocol": "LLDP",
                }
                for ln in lldp_out.splitlines()
                for ml in (_TPLINK_LLDP_RE.match(ln.strip()),)
                if ml
            ]
            if nbs:
                audit["switching"]["neighbors"] = nbs[:16]

        # Basic MAC table parsing for MAC_TABLE category
        mac_out = command_outputs.get("mac_dynamic", "")
        mac_cnt_out = command_outputs.get("mac_count", "")
        if mac_out or mac_cnt_out:
            per_port: Dict[str, Set[str]] = defaultdict(set)
            parsed_n = 0
            for ln in mac_out.splitlines():
                mm = _TPLINK_MAC_RE.search(ln)
                if mm:
                    parsed_n += 1
                    per_port[mm.group(3)].add(mm.group(1).lower())
            cnt_str = regex_first_group(r"Total\s+MAC\s+Addresses\s*:\s*(\d+)", mac_cnt_out, re.IGNORECASE)
            total_macs = int(cnt_str) if cnt_str.isdigit() else parsed_n
            multi = [
                {"port": p, "count": len(mset), "vlans": [], "is_trunk": p.lower().startswith("po")}
                for p, mset in per_port.items()
                if not p.lower().startswith("po") and len(mset) > 5
            ]
            audit["switching"]["mac_table"] = {
                "total_macs": total_macs,
                "entries_parsed": parsed_n,
                "top_ports": [
                    {"port": p, "count": len(mset), "vlans": [], "is_trunk": p.lower().startswith("po")}
                    for p, mset in sorted(per_port.items(), key=lambda kv: len(kv[1]), reverse=True)[:10]
                ],
                "multi_mac_access_ports": multi,
                "duplicate_macs": [],
                "macflap_events": [],
                "sample_entries": [],
            }
            if multi:
                mp = ", ".join(f"{p['port']} ({p['count']} MACs)" for p in multi[:3])
                collector.add("WARN", "MAC Table", f"Port(s) with multiple MACs on TP-Link: {mp}")

        # Basic STP / Loopback Detection parsing
        stp_out = command_outputs.get("stp", "")
        if stp_out:
            mode = regex_first_group(r"\b(RSTP|MSTP|STP)\b", stp_out, re.IGNORECASE) or "Active"
            audit["switching"]["stp"] = {"mode": mode, "root_for": "N/A", "forwarding": 0, "blocking": 0, "active": 0}
        loop_out = command_outputs.get("loopback_detection", "")
        if loop_out and re.search(r"loop\s*detected|blocked", loop_out, re.IGNORECASE):
            collector.add(
                "CRIT",
                "Loopback Detection",
                "Loop detected by Loopback Detection on TP-Link switch",
                "Check blocked ports with: show loopback-detection interface",
            )

        # TP-Link PoE parsing (global + per-port details)
        poe_out = command_outputs.get("poe", "")
        poe_ports_out = command_outputs.get("poe_ports", "")
        if poe_out or poe_ports_out:
            lim_s = regex_first_group(r"(?:System\s+Power\s+Limit|Power\s+Budget)[ \t]*:[ \t]*(\d+(?:\.\d+)?)", poe_out, re.IGNORECASE)
            used_s = regex_first_group(r"(?:System\s+Power\s+Consumption|Power\s+Used)[ \t]*:[ \t]*(\d+(?:\.\d+)?)", poe_out, re.IGNORECASE)
            rem_s = regex_first_group(r"(?:Remain\s+Power|Power\s+Remaining)[ \t]*:[ \t]*(\d+(?:\.\d+)?)", poe_out, re.IGNORECASE)
            powered: List[Dict[str, Any]] = []
            faulty: List[Dict[str, Any]] = []
            for ln in poe_ports_out.splitlines():
                mp = _TPLINK_POE_PORT_RE.match(ln.strip())
                if not mp:
                    continue
                st_p = mp.group(3).lower()
                item = {"port": mp.group(1), "admin": mp.group(2).lower(), "oper": st_p, "watts": float(mp.group(4)), "device": ""}
                if st_p == "on":
                    powered.append(item)
                elif st_p in ("fault", "overload", "power-deny", "short"):
                    faulty.append(item)

            if lim_s or powered or faulty:
                budget_w = float(lim_s) if lim_s else None
                used_w = float(used_s) if used_s else None
                rem_w = float(rem_s) if rem_s else (max(0.0, round(budget_w - used_w, 1)) if (budget_w is not None and used_w is not None) else None)
                pct = round((used_w / budget_w) * 100.0, 1) if (budget_w and budget_w > 0 and used_w is not None) else None
                audit["poe"] = {
                    "supported": True,
                    "budget_watts": budget_w,
                    "used_watts": used_w,
                    "remaining_watts": rem_w,
                    "usage_pct": pct,
                    "active_ports": len(powered),
                    "faulty_ports": faulty,
                    "powered_ports": powered[:16],
                }
                if faulty:
                    fp = ", ".join(f"{p['port']} ({p['oper']})" for p in faulty[:4])
                    collector.add("CRIT", "PoE", f"PoE fault on TP-Link: {fp}", "Run: show power inline information interface")
                if pct is not None and pct >= 85.0:
                    collector.add(
                        "CRIT" if pct >= 95.0 else "WARN",
                        "PoE",
                        f"High PoE budget usage on TP-Link ({pct}%: {used_w}/{budget_w} W)",
                        "Check PoE usage with: show power inline information interface",
                    )

        # TP-Link DHCP Snooping / Gateway / ARP parsing
        ip_out = command_outputs.get("ip_int_brief", "")
        snoop_out = command_outputs.get("dhcp_snooping", "")
        gw_out = command_outputs.get("default_gw", "")
        arp_out = command_outputs.get("arp", "")
        if ip_out or snoop_out or gw_out or arp_out:
            mgmt_ip = regex_first_group(r"(\d{1,3}(?:\.\d{1,3}){3})(?:/\d{1,2})?", ip_out)
            if mgmt_ip:
                audit["identity"]["management_ip"] = mgmt_ip
            gw_ip = regex_first_group(r"0\.0\.0\.0/0\s+.*?(\d{1,3}(?:\.\d{1,3}){3})", gw_out, re.IGNORECASE)
            snoop_on = bool(re.search(r"dhcp\s+snooping\s*:\s*enabled|is\s+enabled", snoop_out, re.IGNORECASE))
            trust_raw = regex_first_group(r"Trusted\s+Ports?[ \t]*:[ \t]*([^\r\n]+)", snoop_out, re.IGNORECASE)
            trusted = [t for t in trust_raw.replace(",", " ").split() if t.lower() not in ("none", "")] if trust_raw else []
            arp_entries = _TPLINK_ARP_RE.findall(arp_out)
            audit["l3"] = {
                "default_gateway": gw_ip,
                "management_interfaces": [{"interface": "VLAN", "ip": mgmt_ip, "status": "up", "protocol": "up"}] if mgmt_ip else [],
                "arp": {"total_entries": len(arp_entries), "incomplete_count": 0, "unique_macs": len(arp_entries), "multi_ip_macs": [], "sample_entries": []},
            }
            audit["switching"]["l2_security"] = {
                "dhcp_snooping": {"supported": bool(snoop_out), "enabled": snoop_on, "trusted_ports": trusted, "stats": {}},
                "dai": {},
            }
            if snoop_on and not trusted:
                collector.add(
                    "CRIT",
                    "DHCP Snooping",
                    "DHCP Snooping active with no trusted ports on TP-Link",
                    "Configure uplink port as trusted under ip dhcp snooping",
                )

        audit["findings"] = collector.to_list()
        status = collector.overall_status

        port_dev = str(ctx.get("port_device", "/dev/ttyUSB0"))
        baudrate = int(ctx.get("baudrate", 38400))
        details = [
            f"Host: {hostname[:15]}",
            f"Mod:  {model[:15]}",
            f"Port: {port_dev.replace('/dev/', '')} ({baudrate})",
            f"TP-Link ({norm_cat[:10]})",
        ]
        detail_pages = [
            {
                "title": "SERIAL CONSOLE",
                "hero": {"tag": "SW", "value": hostname[:14]},
                "rows": [
                    {"label": "Vendor", "value": "TP-LINK"},
                    {"label": "Baud", "value": f"{baudrate} 8-N-1"},
                    {"label": "Mode", "value": "Partial/AI"},
                ],
            }
        ]

        summary = (
            f"{hostname}: {len(collector)} TP-Link alert(s)"
            if len(collector) > 0
            else f"{hostname}: TP-Link collection OK"
        )

        return SwitchAuditOutcome(
            vendor_id=self.vendor_id,
            vendor_name=self.display_name,
            category=norm_cat,
            hostname=hostname,
            overall_status=status,
            summary=summary,
            details=details,
            detail_pages=detail_pages,
            switch_audit=audit,
            raw_commands=command_outputs,
        )
