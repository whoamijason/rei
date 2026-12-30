"""
REI - Safe Generic Fallback Profile (plugins/switches/generic_serial.py)

Captures safe read-only CLI output when a switch does not match a known vendor
(e.g., custom corporate banner or vendor without a dedicated profile) to deliver
it to the HTML report and Gemini AI analyzer.
"""

from typing import Any, Dict, List, Optional, Tuple

from .base import (
    ISwitchProfile,
    SwitchAuditOutcome,
    SwitchCategory,
    SwitchCommand,
    build_empty_switch_audit,
    normalize_switch_category,
)

_GENERIC_IDENTITY_COMMANDS: Tuple[SwitchCommand, ...] = (
    SwitchCommand(
        "version",
        "show version",
        "Querying version...",
        timeout_seconds=15.0,
        fallback_commands=("show system-info", "display version", "show system"),
    ),
)

_GENERIC_CATEGORY_MAP: Dict[str, Tuple[SwitchCommand, ...]] = {
    SwitchCategory.GENERAL.value: (
        SwitchCommand(
            "interfaces_status",
            "show interfaces status",
            "Querying ports...",
            timeout_seconds=18.0,
            optional=True,
            fallback_commands=("show interface status", "show interfaces brief", "display interface brief"),
        ),
        SwitchCommand(
            "vlans",
            "show vlan",
            "Querying VLANs...",
            timeout_seconds=18.0,
            optional=True,
            fallback_commands=("show vlans", "show vlan brief", "display vlan brief"),
        ),
    ),
    SwitchCategory.VLANS_TRUNKS.value: (
        SwitchCommand(
            "vlans",
            "show vlan",
            "Querying VLANs...",
            timeout_seconds=18.0,
            optional=True,
            fallback_commands=("show vlans", "show vlan brief", "display vlan brief"),
        ),
        SwitchCommand(
            "trunks",
            "show interfaces trunk",
            "Querying trunks...",
            timeout_seconds=18.0,
            optional=True,
            fallback_commands=("show interface switchport", "display port trunk"),
        ),
    ),
    SwitchCategory.MAC_TABLE.value: (
        SwitchCommand(
            "mac_count",
            "show mac address-table count",
            "Counting MACs...",
            timeout_seconds=15.0,
            optional=True,
            fallback_commands=("show mac-address-table count", "display mac-address count"),
        ),
        SwitchCommand(
            "mac_dynamic",
            "show mac address-table",
            "Querying MAC table...",
            timeout_seconds=22.0,
            optional=True,
            fallback_commands=("show mac-address", "display mac-address"),
            max_lines=250,
            max_output_bytes=28672,
        ),
    ),
    SwitchCategory.STP.value: (
        SwitchCommand(
            "stp",
            "show spanning-tree summary",
            "Querying STP...",
            timeout_seconds=18.0,
            optional=True,
            fallback_commands=("show spanning-tree", "display stp brief"),
            max_lines=200,
        ),
    ),
    SwitchCategory.INTERFACES.value: (
        SwitchCommand(
            "interfaces_status",
            "show interfaces status",
            "Querying ports...",
            timeout_seconds=20.0,
            optional=True,
            fallback_commands=("show interface status", "show interfaces brief", "display interface brief"),
        ),
        SwitchCommand(
            "etherchannel",
            "show etherchannel summary",
            "Querying LAG/LACP...",
            timeout_seconds=15.0,
            optional=True,
            fallback_commands=("show lacp", "show trunks", "display link-aggregation summary"),
        ),
        SwitchCommand(
            "lldp",
            "show lldp neighbors",
            "Querying LLDP...",
            timeout_seconds=15.0,
            optional=True,
            fallback_commands=("show lldp info remote-device", "display lldp neighbor-information"),
        ),
    ),
    SwitchCategory.POE.value: (
        SwitchCommand(
            "poe",
            "show power inline",
            "Querying PoE...",
            timeout_seconds=18.0,
            optional=True,
            fallback_commands=("show power-over-ethernet brief", "show power inline global", "display poe powersupply"),
        ),
    ),
    SwitchCategory.DHCP_L3.value: (
        SwitchCommand(
            "ip_int_brief",
            "show ip interface brief",
            "Querying L3 IP...",
            timeout_seconds=18.0,
            optional=True,
            fallback_commands=("show ip", "show ip interface", "display ip interface brief"),
        ),
        SwitchCommand(
            "dhcp_snooping",
            "show ip dhcp snooping",
            "Querying DHCP Snoop...",
            timeout_seconds=18.0,
            optional=True,
            fallback_commands=("show dhcp-snooping", "display dhcp snooping"),
        ),
        SwitchCommand(
            "arp",
            "show arp",
            "Querying ARP table...",
            timeout_seconds=18.0,
            optional=True,
            fallback_commands=("show ip arp", "display arp"),
            max_lines=200,
        ),
    ),
}


class GenericSerialProfile(ISwitchProfile):
    """Read-only fallback profile for unrecognized switches."""

    @property
    def vendor_id(self) -> str:
        return "generic"

    @property
    def display_name(self) -> str:
        return "GENERIC"

    @property
    def netmiko_device_type(self) -> str:
        return "generic_termserver_serial"

    @property
    def preferred_baudrates(self) -> Tuple[int, ...]:
        return (9600, 115200, 38400)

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
        return "fallback"

    def match_passive(self, banner: str, prompt: str = "") -> float:
        return 0.05 if (banner or prompt) else 0.0

    def match_probe_output(self, output: str) -> float:
        return 0.05 if (output or "").strip() else 0.0

    def get_identity_commands(self) -> List[SwitchCommand]:
        return list(_GENERIC_IDENTITY_COMMANDS)

    def get_category_commands(
        self,
        category: str = SwitchCategory.GENERAL.value,
        is_privileged: bool = True,
    ) -> List[SwitchCommand]:
        norm = normalize_switch_category(category)
        return list(_GENERIC_CATEGORY_MAP.get(norm, _GENERIC_CATEGORY_MAP[SwitchCategory.GENERAL.value]))

    def get_mock_outputs(self, category: str = SwitchCategory.GENERAL.value) -> Dict[str, str]:
        norm = normalize_switch_category(category)
        base = {"version": "Generic CLI Switch v1.0 (Simulated)\n"}
        if norm == SwitchCategory.VLANS_TRUNKS.value:
            return {**base, "vlans": "VLAN 1 Default\nVLAN 10 Data\n", "trunks": "Port 24 Trunk Native 1\n"}
        if norm == SwitchCategory.MAC_TABLE.value:
            return {**base, "mac_dynamic": "10  00:11:22:33:44:55  Port 1\n"}
        if norm == SwitchCategory.STP.value:
            return {**base, "stp": "STP Mode: RSTP Forwarding\n"}
        if norm == SwitchCategory.INTERFACES.value:
            return {**base, "interfaces_status": "Port 1 UP 1000Mbps\n", "lldp": "Port 24 CORE-SW\n"}
        if norm == SwitchCategory.POE.value:
            return {**base, "poe": "PoE Budget: 180W Used: 25W\n"}
        if norm == SwitchCategory.DHCP_L3.value:
            return {**base, "ip_int_brief": "VLAN1 192.168.1.2 UP\n", "arp": "192.168.1.1 00:11:22:33:44:55\n"}
        return {
            **base,
            "interfaces_status": "Port 1 UP 1000Mbps\n",
            "vlans": "VLAN 1 Default\n",
        }

    def parse_outputs(
        self,
        command_outputs: Dict[str, str],
        context: Optional[Dict[str, Any]] = None,
    ) -> SwitchAuditOutcome:
        ctx = context or {}
        norm_cat = normalize_switch_category(ctx.get("category"))
        hostname = str(ctx.get("hostname_hint") or "") or "Generic-Switch"
        port_dev = str(ctx.get("port_device", "/dev/ttyUSB0"))
        baudrate = int(ctx.get("baudrate", 9600))

        audit = build_empty_switch_audit(
            vendor_id=self.vendor_id,
            vendor_name=self.display_name,
            category=norm_cat,
            hostname=hostname,
            context=ctx,
            raw_commands=command_outputs,
            support_level="fallback",
        )
        audit["identity"].update(
            {
                "hostname": hostname,
                "model": "Generic CLI Switch",
                "os_version": "Unknown",
            }
        )

        details = [
            f"Host: {hostname[:15]}",
            f"Port: {port_dev.replace('/dev/', '')}",
            f"Baud: {baudrate} 8-N-1",
            "Output captured (Generic)",
        ]
        detail_pages = [
            {
                "title": "SERIAL CONSOLE",
                "hero": {"tag": "SW", "value": hostname[:14]},
                "rows": [
                    {"label": "Profile", "value": "GENERIC"},
                    {"label": "Baud", "value": f"{baudrate} 8-N-1"},
                    {"label": "Mode", "value": "Fallback/AI"},
                ],
            }
        ]

        return SwitchAuditOutcome(
            vendor_id=self.vendor_id,
            vendor_name=self.display_name,
            category=norm_cat,
            hostname=hostname,
            overall_status="OK",
            summary=f"{hostname}: Generic capture OK",
            details=details,
            detail_pages=detail_pages,
            switch_audit=audit,
            raw_commands=command_outputs,
        )
