"""
REI - Cisco IOS / IOS-XE Diagnostic Profile (plugins/switches/cisco_ios.py)

Complete read-only implementation for Cisco Catalyst switches (especially
validated for Catalyst 2960-S PoE 10G, IOS 12.2 / 15.x, and IOS-XE).

Supports all 7 canonical categories (Phase 1 + Phase 2):
- GENERAL (GENERAL ISSUES): chassis, CPU/RAM, PoE, interfaces, CRC, err-disabled, VLANs, STP, CDP/LLDP, logs
- VLANS_TRUNKS (VLANS & TRUNKS): active/suspended VLANs, trunks, Native VLAN, missing allowed VLANs, VTP
- MAC_TABLE (MAC TABLE / SEC.): CAM table, multi-MAC access ports, MAC flapping, Port-Security
- STP (LOOPS & STP): STP mode, Root Bridge, recent TCN storms, inconsistent ports, BPDU Guard
- INTERFACES (PORTS & LINKS): CRC/FCS, half-duplex, 10/100M degradation, err-disabled, EtherChannel/LACP, SFP optics (DOM), CDP/LLDP
- POE (POE & POWER): total budget/usage, faulty/power-deny ports, PoE police (overdrawn), manually disabled PoE ports, and PSU
- DHCP_L3 (DHCP, ARP & L3): DHCP Snooping (no trusted port = CRIT), DAI/Snooping drops, ARP table, SVIs, and default gateway
"""

import logging
import re
from typing import Any, Dict, List, Optional, Tuple

from .base import (
    FindingsCollector,
    ISwitchProfile,
    SerialConnectionProtocol,
    SwitchAuditOutcome,
    SwitchCategory,
    SwitchCommand,
    build_empty_switch_audit,
    get_switch_category_label,
    normalize_switch_category,
)
from .cisco_parsers import (
    _is_ios_cli_error,
    canonicalize_cisco_port,
    is_ios_cli_error,
    merge_neighbors,
    parse_arp_table,
    parse_cdp_neighbors,
    parse_cpu,
    parse_dai_stats,
    parse_dhcp_snooping,
    parse_dhcp_snooping_stats,
    parse_err_disabled,
    parse_etherchannel_summary,
    parse_interface_errors,
    parse_interfaces_status,
    parse_interfaces_trunk,
    parse_ip_default_gateway,
    parse_ip_int_brief,
    parse_lldp_neighbors,
    parse_logging,
    parse_mac_count,
    parse_mac_table,
    parse_memory,
    parse_port_security,
    parse_power_inline,
    parse_power_inline_police,
    parse_show_env,
    parse_show_version,
    parse_stp_detail_tcn,
    parse_stp_inconsistent,
    parse_stp_root,
    parse_stp_summary,
    parse_transceiver_detail,
    parse_vlan_brief,
    parse_vtp_status,
    vlan_id_in_spec,
)

logger = logging.getLogger("REI.Switches.CiscoIOS")

# =============================================================================
# READ-ONLY COMMAND BATTERIES BY CATEGORY
# =============================================================================

_CISCO_IDENTITY_COMMANDS: Tuple[SwitchCommand, ...] = (
    SwitchCommand("version", "show version", "Reading IOS version...", timeout_seconds=20.0),
)

_CISCO_GENERAL_COMMANDS: Tuple[SwitchCommand, ...] = (
    SwitchCommand("version", "show version", "Reading IOS version...", timeout_seconds=20.0),
    SwitchCommand("env", "show env all", "Checking sensors...", timeout_seconds=15.0, optional=True),
    SwitchCommand("cpu", "show processes cpu | include CPU", "Checking CPU...", timeout_seconds=15.0),
    SwitchCommand("memory", "show processes memory | include Processor Pool", "Checking RAM...", timeout_seconds=15.0),
    SwitchCommand("poe", "show power inline", "Checking PoE status...", timeout_seconds=25.0, optional=True),
    SwitchCommand("interfaces_status", "show interfaces status", "Reading interfaces...", timeout_seconds=25.0),
    SwitchCommand("ip_int_brief", "show ip interface brief", "Checking mgmt IP...", timeout_seconds=20.0),
    SwitchCommand("interface_errors", "show interfaces counters errors", "Checking CRC errors...", timeout_seconds=25.0),
    SwitchCommand("err_disabled", "show interfaces status err-disabled", "Finding err-disabled...", timeout_seconds=15.0),
    SwitchCommand("vlans", "show vlan brief", "Reading VLANs...", timeout_seconds=20.0),
    SwitchCommand("stp", "show spanning-tree summary", "Checking Spanning-Tree...", timeout_seconds=15.0),
    SwitchCommand("cdp", "show cdp neighbors", "Finding CDP neighbors...", timeout_seconds=15.0, optional=True),
    SwitchCommand("lldp", "show lldp neighbors", "Finding LLDP neighbors...", timeout_seconds=15.0, optional=True),
    SwitchCommand(
        "logging",
        "show logging",
        "Checking log events...",
        requires_privileged=True,
        timeout_seconds=25.0,
        max_lines=250,
    ),
)

_CISCO_VLANS_TRUNKS_COMMANDS: Tuple[SwitchCommand, ...] = (
    SwitchCommand("vlans", "show vlan brief", "Reading VLAN table...", timeout_seconds=20.0),
    SwitchCommand("trunks", "show interfaces trunk", "Auditing trunk links...", timeout_seconds=20.0),
    SwitchCommand("interfaces_status", "show interfaces status", "Checking port VLANs...", timeout_seconds=25.0),
    SwitchCommand("vtp", "show vtp status", "Checking VTP status...", timeout_seconds=15.0, optional=True),
    SwitchCommand(
        "logging",
        "show logging | include NATIVE_VLAN|VLAN|TRUNK|VTP",
        "Checking VLAN alerts...",
        requires_privileged=True,
        timeout_seconds=20.0,
        fallback_commands=("show logging",),
        optional=True,
        max_lines=120,
    ),
)

_CISCO_MAC_TABLE_COMMANDS: Tuple[SwitchCommand, ...] = (
    SwitchCommand(
        "mac_count",
        "show mac address-table count",
        "Counting CAM/MAC table...",
        timeout_seconds=18.0,
        fallback_commands=("show mac-address-table count",),
    ),
    SwitchCommand(
        "mac_dynamic",
        "show mac address-table dynamic",
        "Reading MAC table...",
        timeout_seconds=28.0,
        fallback_commands=("show mac-address-table dynamic", "show mac address-table"),
        max_lines=400,
        max_output_bytes=40960,
    ),
    SwitchCommand("trunks", "show interfaces trunk", "Identifying trunks...", timeout_seconds=15.0, optional=True),
    SwitchCommand("interfaces_status", "show interfaces status", "Checking active ports...", timeout_seconds=25.0),
    SwitchCommand("port_security", "show port-security", "Auditing Port-Security...", timeout_seconds=15.0, optional=True),
    SwitchCommand("err_disabled", "show interfaces status err-disabled", "Finding port blocks...", timeout_seconds=15.0, optional=True),
    SwitchCommand(
        "logging",
        "show logging | include MACFLAP|MATM|PORT_SECURITY",
        "Finding MAC flapping...",
        requires_privileged=True,
        timeout_seconds=20.0,
        fallback_commands=("show logging",),
        optional=True,
        max_lines=120,
    ),
)

_CISCO_STP_COMMANDS: Tuple[SwitchCommand, ...] = (
    SwitchCommand("stp", "show spanning-tree summary", "Reading STP summary...", timeout_seconds=15.0),
    SwitchCommand("stp_root", "show spanning-tree root", "Finding Root Bridge...", timeout_seconds=18.0, optional=True),
    SwitchCommand("stp_inconsistent", "show spanning-tree inconsistentports", "Finding inconsistent...", timeout_seconds=15.0, optional=True),
    SwitchCommand(
        "stp_detail",
        "show spanning-tree detail | include is executing|from|Number of topology|changed",
        "Analyzing TCN changes...",
        timeout_seconds=22.0,
        fallback_commands=("show spanning-tree detail",),
        optional=True,
        max_lines=250,
    ),
    SwitchCommand("err_disabled", "show interfaces status err-disabled", "Checking BPDU Guard...", timeout_seconds=15.0),
    SwitchCommand(
        "logging",
        "show logging | include SPANTREE|BPDUGUARD|ERR_DISABLE",
        "Checking STP events...",
        requires_privileged=True,
        timeout_seconds=20.0,
        fallback_commands=("show logging",),
        optional=True,
        max_lines=120,
    ),
)

_CISCO_INTERFACES_COMMANDS: Tuple[SwitchCommand, ...] = (
    SwitchCommand("interfaces_status", "show interfaces status", "Reading port status...", timeout_seconds=25.0),
    SwitchCommand("interface_errors", "show interfaces counters errors", "Checking CRC errors...", timeout_seconds=25.0),
    SwitchCommand("err_disabled", "show interfaces status err-disabled", "Finding err-disabled...", timeout_seconds=15.0),
    SwitchCommand("etherchannel", "show etherchannel summary", "Auditing EtherChannel...", timeout_seconds=15.0, optional=True),
    SwitchCommand(
        "transceivers",
        "show interfaces transceiver detail",
        "Reading SFP/DOM optics...",
        timeout_seconds=20.0,
        fallback_commands=("show interfaces transceiver",),
        optional=True,
        max_lines=220,
    ),
    SwitchCommand("cdp", "show cdp neighbors", "Finding CDP neighbors...", timeout_seconds=15.0, optional=True),
    SwitchCommand("lldp", "show lldp neighbors", "Finding LLDP neighbors...", timeout_seconds=15.0, optional=True),
    SwitchCommand(
        "logging",
        "show logging | include LINK-3-UPDOWN|DUPLEX_MISMATCH|ERR_DISABLE|EC-",
        "Checking link logs...",
        requires_privileged=True,
        timeout_seconds=20.0,
        fallback_commands=("show logging",),
        optional=True,
        max_lines=120,
    ),
)

_CISCO_POE_COMMANDS: Tuple[SwitchCommand, ...] = (
    SwitchCommand("poe", "show power inline", "Measuring PoE budget...", timeout_seconds=25.0, optional=True),
    SwitchCommand("poe_police", "show power inline police", "Checking PoE police...", timeout_seconds=20.0, optional=True),
    SwitchCommand(
        "env",
        "show env power",
        "Checking PSU units...",
        timeout_seconds=15.0,
        fallback_commands=("show env all",),
        optional=True,
    ),
    SwitchCommand("interfaces_status", "show interfaces status", "Correlating ports...", timeout_seconds=25.0, optional=True),
    SwitchCommand(
        "logging",
        "show logging | include ILPOWER|POWER|ENV",
        "Checking PoE events...",
        requires_privileged=True,
        timeout_seconds=20.0,
        fallback_commands=("show logging",),
        optional=True,
        max_lines=120,
    ),
)

_CISCO_DHCP_L3_COMMANDS: Tuple[SwitchCommand, ...] = (
    SwitchCommand("ip_int_brief", "show ip interface brief", "Checking L3 interfaces...", timeout_seconds=20.0),
    SwitchCommand(
        "default_gw",
        "show ip default-gateway",
        "Checking gateway...",
        timeout_seconds=15.0,
        fallback_commands=("show ip route",),
        optional=True,
        max_lines=120,
    ),
    SwitchCommand("dhcp_snooping", "show ip dhcp snooping", "Auditing DHCP Snooping...", timeout_seconds=18.0, optional=True),
    SwitchCommand("dhcp_snoop_stats", "show ip dhcp snooping statistics", "Counting DHCP drops...", timeout_seconds=15.0, optional=True),
    SwitchCommand("dai_stats", "show ip arp inspection statistics", "Auditing ARP Inspect...", timeout_seconds=15.0, optional=True),
    SwitchCommand(
        "arp",
        "show ip arp",
        "Reading ARP table...",
        timeout_seconds=20.0,
        fallback_commands=("show arp",),
        optional=True,
        max_lines=250,
    ),
    SwitchCommand(
        "logging",
        "show logging | include DHCP_SNOOPING|SW_DAI|ARP",
        "Checking L2/L3 alerts...",
        requires_privileged=True,
        timeout_seconds=20.0,
        fallback_commands=("show logging",),
        optional=True,
        max_lines=120,
    ),
)

_CISCO_CATEGORY_MAP: Dict[str, Tuple[SwitchCommand, ...]] = {
    SwitchCategory.GENERAL.value: _CISCO_GENERAL_COMMANDS,
    SwitchCategory.VLANS_TRUNKS.value: _CISCO_VLANS_TRUNKS_COMMANDS,
    SwitchCategory.MAC_TABLE.value: _CISCO_MAC_TABLE_COMMANDS,
    SwitchCategory.STP.value: _CISCO_STP_COMMANDS,
    SwitchCategory.INTERFACES.value: _CISCO_INTERFACES_COMMANDS,
    SwitchCategory.POE.value: _CISCO_POE_COMMANDS,
    SwitchCategory.DHCP_L3.value: _CISCO_DHCP_L3_COMMANDS,
}


# =============================================================================
# REALISTIC MOCK DATA (CATALYST 2960-S POE 10G) FOR DRY-RUN AND TESTS
# =============================================================================

def get_mock_cisco_2960s_outputs(category: str = SwitchCategory.GENERAL.value) -> Dict[str, str]:
    """
    Generate realistic Cisco Catalyst 2960-S PoE 10G (WS-C2960S-48FPD-L) outputs
    for offline testing and REI_DRY_RUN=1 mode according to the requested category.
    """
    norm_cat = normalize_switch_category(category)

    base_general: Dict[str, str] = {
        "version": (
            "Cisco IOS Software, C2960S Software (C2960S-UNIVERSALK9-M), Version 15.2(2)E8, RELEASE SOFTWARE (fc1)\n"
            "SW-2960S-POE uptime is 4 weeks, 3 days, 12 hours, 18 minutes\n"
            "System returned to ROM by power-on\n"
            "cisco WS-C2960S-48FPD-L (PowerPC) processor (revision J0) with 131072K bytes of memory.\n"
            "Processor board ID FOC1724Y1AB\n"
            "Model number                    : WS-C2960S-48FPD-L\n"
            "System serial number            : FOC1724Y1AB\n"
            "Switch Ports Model              SW Version            SW Image\n"
            "*    1 50    WS-C2960S-48FPD-L  15.2(2)E8             C2960S-UNIVERSALK9-M\n"
        ),
        "env": (
            "FAN is OK\n"
            "TEMPERATURE is OK\n"
            "Temperature Value: 41 Degree Celsius\n"
            "Temperature State: GREEN\n"
            "POWER is OK\n"
            "RPS is NOT PRESENT\n"
        ),
        "cpu": "CPU utilization for five seconds: 9%/1%; one minute: 11%; five minutes: 10%\n",
        "memory": "Processor Pool Total:  98451200 Used:  47256576 Free:  51194624\n",
        "poe": (
            "Module   Available     Used     Remaining\n"
            "          (Watts)     (Watts)    (Watts)\n"
            "------   ---------   --------   ---------\n"
            "1           740.0      118.4       621.6\n"
            "Interface Admin  Oper       Power   Device              Class Max\n"
            "                            (Watts)\n"
            "--------- ------ ---------- ------- ------------------- ----- ----\n"
            "Gi1/0/1   auto   on         15.4    AIR-CAP2702I        3     30.0\n"
            "Gi1/0/2   auto   on         12.8    IP Phone 7945       3     30.0\n"
            "Gi1/0/3   auto   off        0.0     n/a                 n/a   30.0\n"
        ),
        "interfaces_status": (
            "Port      Name               Status       Vlan       Duplex  Speed Type\n"
            "Gi1/0/1   AP-FLOOR1          connected    10         a-full  a-1000 10/100/1000BaseTX\n"
            "Gi1/0/2   PHONE-RECEP        connected    20         a-full  a-100  10/100/1000BaseTX\n"
            "Gi1/0/3   USR-LAB03          err-disabled 10         auto    auto   10/100/1000BaseTX\n"
            "Gi1/0/4   FREE               notconnect   10         auto    auto   10/100/1000BaseTX\n"
            "Te1/0/1   UPLINK-CORE        connected    trunk      a-full  a-10G  SFP-10GBase-SR\n"
            "Te1/0/2   UPLINK-BKP         notconnect   trunk      auto    auto   Not Present\n"
        ),
        "ip_int_brief": (
            "Interface              IP-Address      OK? Method Status                Protocol\n"
            "Vlan1                  unassigned      YES NVRAM  administratively down down\n"
            "Vlan10                 192.168.10.2    YES NVRAM  up                    up\n"
            "GigabitEthernet1/0/1   unassigned      YES unset  up                    up\n"
        ),
        "interface_errors": (
            "Port        Align-Err    FCS-Err   Xmit-Err    Rcv-Err  UnderSize OutDiscards\n"
            "Gi1/0/1             0          0          0          0          0           0\n"
            "Gi1/0/2             0         18          0         18          0           0\n"
            "Te1/0/1             0          0          0          0          0           0\n"
        ),
        "err_disabled": (
            "Port      Name               Status       Reason               Err-disabled Vl\n"
            "Gi1/0/3   USR-LAB03          err-disabled bpduguard\n"
        ),
        "vlans": (
            "VLAN Name                             Status    Ports\n"
            "1    default                          active    Gi1/0/4\n"
            "10   DATA                             active    Gi1/0/1, Gi1/0/3\n"
            "20   VOICE                            active    Gi1/0/2\n"
            "99   MGMT                             active\n"
        ),
        "stp": (
            "Switch is in rapid-pvst mode\n"
            "Root bridge for: none\n"
            "Name                   Blocking Listening Learning Forwarding STP Active\n"
            "Total                         0         0        0          3          3\n"
        ),
        "cdp": (
            "Device ID        Local Intrfce     Holdtme    Capability  Platform  Port ID\n"
            "CORE-3850        Ten 1/0/1         148             R S I  WS-C3850  Ten 1/1/1\n"
            "AP-FLOOR1        Gig 1/0/1         132             T B I  AIR-CAP27 Gig 0\n"
        ),
        "lldp": (
            "Device ID           Local Intf     Hold-time  Capability      Port ID\n"
            "CORE-3850           Te1/0/1        120        B,R             Te1/1/1\n"
        ),
        "logging": (
            "Syslog logging: enabled\n"
            "*Mar  1 08:12:44.210: %SPANTREE-2-BLOCK_BPDUGUARD: Received BPDU on port Gi1/0/3 with BPDU Guard enabled. Disabling port.\n"
            "*Mar  1 08:12:44.215: %PM-4-ERR_DISABLE: bpduguard error detected on Gi1/0/3, putting Gi1/0/3 in err-disable state\n"
            "*Mar  1 08:12:45.220: %LINK-3-UPDOWN: Interface GigabitEthernet1/0/3, changed state to down\n"
        ),
    }

    if norm_cat == SwitchCategory.GENERAL.value:
        return base_general

    if norm_cat == SwitchCategory.VLANS_TRUNKS.value:
        return {
            "version": base_general["version"],
            "vlans": (
                "VLAN Name                             Status    Ports\n"
                "1    default                          active    Gi1/0/4, Gi1/0/5\n"
                "10   DATA                             active    Gi1/0/1, Gi1/0/3\n"
                "20   VOICE                            active    Gi1/0/2\n"
                "30   GUESTS                           suspend\n"
                "99   MGMT                             active\n"
            ),
            "trunks": (
                "Port        Mode             Encapsulation  Status        Native vlan\n"
                "Te1/0/1     on               802.1q         trunking      99\n"
                "Gi1/0/24    desirable        n-802.1q       trunking      1\n\n"
                "Port        Vlans allowed on trunk\n"
                "Te1/0/1     10,99\n"
                "Gi1/0/24    1,10,20,99\n\n"
                "Port        Vlans allowed and active in management domain\n"
                "Te1/0/1     10,99\n"
                "Gi1/0/24    1,10,20,99\n\n"
                "Port        Vlans in spanning tree forwarding state and not pruned\n"
                "Te1/0/1     10,99\n"
                "Gi1/0/24    1,10,20,99\n"
            ),
            "interfaces_status": (
                "Port      Name               Status       Vlan       Duplex  Speed Type\n"
                "Gi1/0/1   AP-FLOOR1          connected    10         a-full  a-1000 10/100/1000BaseTX\n"
                "Gi1/0/2   PHONE-RECEP        connected    20         a-full  a-100  10/100/1000BaseTX\n"
                "Gi1/0/5   PC-DESK05          connected    1          a-full  a-1000 10/100/1000BaseTX\n"
                "Gi1/0/24  SW-FLOOR2          connected    trunk      a-full  a-1000 10/100/1000BaseTX\n"
                "Te1/0/1   UPLINK-CORE        connected    trunk      a-full  a-10G  SFP-10GBase-SR\n"
            ),
            "vtp": (
                "VTP Version capable             : 1 to 3\n"
                "VTP Domain Name                 : CORP-LAN\n"
                "VTP Operating Mode              : Transparent\n"
                "Number of existing VLANs        : 9\n"
                "Configuration Revision          : 0\n"
            ),
            "logging": (
                "*Mar  1 09:05:11.100: %CDP-4-NATIVE_VLAN_MISMATCH: Native VLAN mismatch discovered on GigabitEthernet1/0/24 (1), with SW-FLOOR2 GigabitEthernet0/24 (99).\n"
            ),
        }

    if norm_cat == SwitchCategory.MAC_TABLE.value:
        return {
            "version": base_general["version"],
            "mac_count": (
                "Mac Entries for Vlan 10:\n"
                "---------------------------\n"
                "Dynamic Address Count  : 14\n"
                "Static  Address Count  : 0\n"
                "Total Mac Addresses    : 14\n\n"
                "Mac Entries for Vlan 20:\n"
                "---------------------------\n"
                "Dynamic Address Count  : 4\n"
                "Static  Address Count  : 0\n"
                "Total Mac Addresses    : 4\n\n"
                "Total Mac Address Space Available: 8174\n"
            ),
            "mac_dynamic": (
                "Vlan    Mac Address       Type        Ports\n"
                "----    -----------       --------    -----\n"
                "  10    001a.2b3c.0001    DYNAMIC     Gi1/0/6\n"
                "  10    001a.2b3c.0002    DYNAMIC     Gi1/0/6\n"
                "  10    001a.2b3c.0003    DYNAMIC     Gi1/0/6\n"
                "  10    001a.2b3c.0004    DYNAMIC     Gi1/0/6\n"
                "  10    001a.2b3c.0005    DYNAMIC     Gi1/0/6\n"
                "  10    001a.2b3c.0006    DYNAMIC     Gi1/0/6\n"
                "  10    aabb.ccdd.ee01    DYNAMIC     Te1/0/1\n"
                "  20    0022.3344.5501    DYNAMIC     Gi1/0/2\n"
            ),
            "trunks": (
                "Port        Mode             Encapsulation  Status        Native vlan\n"
                "Te1/0/1     on               802.1q         trunking      1\n"
            ),
            "interfaces_status": base_general["interfaces_status"],
            "port_security": (
                "Secure Port  MaxSecureAddr  CurrentAddr  SecurityViolation  Security Action\n"
                "                (Count)       (Count)          (Count)\n"
                "---------------------------------------------------------------------------\n"
                "    Gi1/0/5              2            2                  3         Shutdown\n"
                "    Gi1/0/1              2            1                  0         Restrict\n"
            ),
            "err_disabled": (
                "Port      Name               Status       Reason               Err-disabled Vl\n"
                "Gi1/0/5   USR-OFFICE         err-disabled psecure-violation\n"
            ),
            "logging": (
                "*Mar  1 10:15:22.004: %SW_MATM-4-MACFLAP_NOTIF: Host 001a.2b3c.0001 in vlan 10 is flapping between port Gi1/0/6 and port Te1/0/1\n"
                "*Mar  1 10:16:01.210: %PORT_SECURITY-2-PSECURE_VIOLATION: Security violation occurred, caused by MAC address dead.beef.0001 on port GigabitEthernet1/0/5.\n"
            ),
        }

    if norm_cat == SwitchCategory.STP.value:
        return {
            "version": base_general["version"],
            "stp": base_general["stp"],
            "stp_root": (
                "                                                Root    Hello Max Fwd\n"
                "Vlan                   Root ID          Cost    Time  Age Dly  Root Port\n"
                "---------------- -------------------- --------- ----- --- ---  ------------\n"
                "VLAN0010         24577 aabb.cc00.0100         4    2   20  15  Te1/0/1\n"
                "VLAN0020         24577 aabb.cc00.0100         4    2   20  15  Te1/0/1\n"
            ),
            "stp_inconsistent": (
                "Name                 Interface                Inconsistency\n"
                "-------------------- ------------------------ ------------------\n"
                "VLAN0010             GigabitEthernet1/0/12    Port VLAN ID Mismatch\n"
            ),
            "stp_detail": (
                " VLAN0010 is executing the rstp compatible Spanning Tree protocol\n"
                "  Number of topology changes 28 last change occurred 00:02:14 ago\n"
                "          from GigabitEthernet1/0/12\n"
                " VLAN0020 is executing the rstp compatible Spanning Tree protocol\n"
                "  Number of topology changes 2 last change occurred 5d12h ago\n"
                "          from TenGigabitEthernet1/0/1\n"
            ),
            "err_disabled": base_general["err_disabled"],
            "logging": base_general["logging"],
        }

    if norm_cat == SwitchCategory.INTERFACES.value:
        return {
            "version": base_general["version"],
            "interfaces_status": (
                "Port      Name               Status       Vlan       Duplex  Speed Type\n"
                "Gi1/0/1   AP-FLOOR1          connected    10         a-full  a-1000 10/100/1000BaseTX\n"
                "Gi1/0/2   PRN-ACCT           connected    10         a-half  a-10   10/100/1000BaseTX\n"
                "Gi1/0/3   USR-LAB03          err-disabled 10         auto    auto   10/100/1000BaseTX\n"
                "Te1/0/1   UPLINK-CORE-1      connected    trunk      a-full  a-10G  SFP-10GBase-SR\n"
                "Te1/0/2   UPLINK-CORE-2      notconnect   trunk      auto    auto   SFP-10GBase-SR\n"
            ),
            "interface_errors": base_general["interface_errors"],
            "err_disabled": base_general["err_disabled"],
            "etherchannel": (
                "Group  Port-channel  Protocol    Ports\n"
                "------+-------------+-----------+-----------------------------------------------\n"
                "1      Po1(SU)         LACP      Te1/0/1(P)  Te1/0/2(D)\n"
            ),
            "transceivers": (
                "mA: milliamperes, dBm: decibels (milliwatts)\n"
                "                                 Optical   High Alarm  High Warn  Low Warn   Low Alarm\n"
                "           Temperature           Threshold Threshold   Threshold  Threshold\n"
                "Port       (Celsius)             (Celsius) (Celsius)   (Celsius)  (Celsius)\n"
                "---------  --------------------  --------- ---------   ---------  ---------\n"
                "Te1/0/1      42.5                  75.0       70.0         0.0       -5.0\n\n"
                "                                 Optical   High Alarm  High Warn  Low Warn   Low Alarm\n"
                "           Transmit Power        Threshold Threshold   Threshold  Threshold\n"
                "Port       (dBm)                 (dBm)     (dBm)       (dBm)      (dBm)\n"
                "---------  --------------------  --------- ---------   ---------  ---------\n"
                "Te1/0/1      -2.4                  -1.0       -2.0       -11.0      -13.0\n\n"
                "                                 Optical   High Alarm  High Warn  Low Warn   Low Alarm\n"
                "           Receive Power         Threshold Threshold   Threshold  Threshold\n"
                "Port       (dBm)                 (dBm)     (dBm)       (dBm)      (dBm)\n"
                "---------  --------------------  --------- ---------   ---------  ---------\n"
                "Te1/0/1     -16.8--                -1.0       -2.0       -12.0      -15.0\n"
            ),
            "cdp": base_general["cdp"],
            "lldp": base_general["lldp"],
            "logging": base_general["logging"],
        }

    if norm_cat == SwitchCategory.POE.value:
        return {
            "version": base_general["version"],
            "poe": (
                "Module   Available     Used     Remaining\n"
                "          (Watts)     (Watts)    (Watts)\n"
                "------   ---------   --------   ---------\n"
                "1           370.0      326.5        43.5\n"
                "Interface Admin  Oper       Power   Device              Class Max\n"
                "                            (Watts)\n"
                "--------- ------ ---------- ------- ------------------- ----- ----\n"
                "Gi1/0/1   auto   on         15.4    AIR-CAP2702I        3     30.0\n"
                "Gi1/0/2   auto   faulty     0.0     n/a                 n/a   30.0\n"
                "Gi1/0/4   off    off        0.0     n/a                 n/a   30.0\n"
            ),
            "poe_police": (
                "Interface Admin  Oper       Cutoff  Oper   Priority  Action\n"
                "          State  State      Power   Power\n"
                "--------- ------ ---------- ------- ------ --------- ---------\n"
                "Gi1/0/1   auto   on         30.0    15.4   low       errdisable\n"
                "Gi1/0/7   auto   overdrawn  15.4    16.2   low       log\n"
            ),
            "env": base_general["env"],
            "interfaces_status": base_general["interfaces_status"],
            "logging": (
                "*Mar  1 11:20:05.100: %ILPOWER-5-POWER_GRANTED: Interface Gi1/0/1: Power granted\n"
                "*Mar  1 11:21:18.400: %ILPOWER-3-CONTROLLER_PORT_ERR: Controller port error, Interface Gi1/0/2: Power Controller reports power Tstart error detected\n"
            ),
        }

    if norm_cat == SwitchCategory.DHCP_L3.value:
        return {
            "version": base_general["version"],
            "ip_int_brief": base_general["ip_int_brief"],
            "default_gw": "192.168.10.1\n",
            "dhcp_snooping": (
                "Switch DHCP snooping is enabled\n"
                "Switch DHCP gleaning is disabled\n"
                "DHCP snooping is configured on following VLANs:\n"
                "10,20\n"
                "DHCP snooping is operational on following VLANs:\n"
                "10,20\n"
                "Interface                  Trusted    Allow option    Rate limit (pps)\n"
                "-----------------------    -------    ------------    ----------------\n"
                "GigabitEthernet1/0/1       no         no              15\n"
            ),
            "dhcp_snoop_stats": (
                " Packets Forwarded                                   = 120\n"
                " Packets Dropped                                     = 14\n"
                " Packets Dropped From untrusted ports                = 14\n"
            ),
            "dai_stats": (
                " Vlan      Forwarded        Dropped     DHCP Drops      ACL Drops\n"
                "----      ---------        -------     ----------      ---------\n"
                "  10           4200              8              8              0\n"
            ),
            "arp": (
                "Protocol  Address          Age (min)  Hardware Addr   Type   Interface\n"
                "Internet  192.168.10.1            1   aabb.cc00.0100  ARPA   Vlan10\n"
                "Internet  192.168.10.2            -   001b.54ab.1234  ARPA   Vlan10\n"
                "Internet  192.168.10.50           0   Incomplete      ARPA\n"
            ),
            "logging": (
                "*Mar  1 12:04:10.050: %DHCP_SNOOPING-5-DHCP_SNOOPING_UNTRUSTED_PORT: DHCP_SNOOPING drop message on untrusted port, message type: DHCPOFFER, MAC sa: de:ad:be:ef:00:02\n"
            ),
        }

    return base_general


# =============================================================================
# CISCO IOS / IOS-XE PROFILE
# =============================================================================

class CiscoIOSProfile(ISwitchProfile):
    """Full read-only profile for Cisco IOS / IOS-XE switches."""

    @property
    def vendor_id(self) -> str:
        return "cisco_ios"

    @property
    def display_name(self) -> str:
        return "CISCO IOS / XE"

    @property
    def netmiko_device_type(self) -> str:
        return "cisco_ios_serial"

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

    def is_cli_error(self, output: str) -> bool:
        return is_ios_cli_error(output)

    def match_passive(self, banner: str, prompt: str = "") -> float:
        text = f"{banner or ''}\n{prompt or ''}"
        score = 0.0
        if re.search(r"\bcisco\b|\bcatalyst\b|\bws-c\d{4}", text, re.IGNORECASE):
            score += 0.75
        if re.search(r"\buser\s+access\s+verification\b|\bcon0\s+is\s+now\s+available\b", text, re.IGNORECASE):
            score += 0.35
        if re.search(r"\bpress\s+return\s+to\s+get\s+started\b", text, re.IGNORECASE):
            score += 0.25
        return min(1.0, score)

    def match_probe_output(self, output: str) -> float:
        text = output or ""
        if re.search(r"Cisco\s+IOS(?:-XE)?\s+Software|WS-C\d{4}|Catalyst", text, re.IGNORECASE):
            return 0.98
        if re.search(r"\bcisco\b", text, re.IGNORECASE):
            return 0.70
        return 0.0

    def get_identity_commands(self) -> List[SwitchCommand]:
        return list(_CISCO_IDENTITY_COMMANDS)

    def get_category_commands(
        self,
        category: str = SwitchCategory.GENERAL.value,
        is_privileged: bool = True,
    ) -> List[SwitchCommand]:
        norm = normalize_switch_category(category)
        return list(_CISCO_CATEGORY_MAP.get(norm, _CISCO_GENERAL_COMMANDS))

    def get_mock_outputs(self, category: str = SwitchCategory.GENERAL.value) -> Dict[str, str]:
        return get_mock_cisco_2960s_outputs(category=category)

    def prepare_session(self, connection: Any) -> None:
        if not isinstance(connection, SerialConnectionProtocol):
            return
        for cmd in ("terminal length 0", "terminal width 0"):
            try:
                connection.send_command(cmd, read_timeout=4)
            except (TimeoutError, OSError, RuntimeError, ValueError) as ex:
                logger.debug(f"[cisco_ios] Could not apply '{cmd}': {ex}")
            except Exception as ex:
                logger.debug(f"[cisco_ios] Error applying '{cmd}': {type(ex).__name__}: {ex}")

    # -------------------------------------------------------------------------
    # MODULAR EVALUATORS BY CATEGORY
    # -------------------------------------------------------------------------

    def _evaluate_general(
        self,
        command_outputs: Dict[str, str],
        audit: Dict[str, Any],
        collector: FindingsCollector,
    ) -> None:
        env = parse_show_env(command_outputs.get("env", ""))
        cpu = parse_cpu(command_outputs.get("cpu", ""))
        mem = parse_memory(command_outputs.get("memory", ""))
        poe = parse_power_inline(command_outputs.get("poe", ""))
        if_st = parse_interfaces_status(command_outputs.get("interfaces_status", ""))
        mgmt_ips = parse_ip_int_brief(command_outputs.get("ip_int_brief", ""))
        if_errs = parse_interface_errors(command_outputs.get("interface_errors", ""))
        err_dis = parse_err_disabled(command_outputs.get("err_disabled", ""))
        vlans = parse_vlan_brief(command_outputs.get("vlans", ""))
        stp = parse_stp_summary(command_outputs.get("stp", ""))
        cdp = parse_cdp_neighbors(command_outputs.get("cdp", ""))
        lldp = parse_lldp_neighbors(command_outputs.get("lldp", ""))
        neighbors = merge_neighbors(cdp, lldp)
        logs = parse_logging(command_outputs.get("logging", ""))

        if not err_dis and if_st["err_disabled_from_status"]:
            err_dis = [
                {"port": item["port"], "reason": "err-disabled"}
                for item in if_st["err_disabled_from_status"]
            ]

        audit["identity"]["management_ip"] = mgmt_ips[0]["ip"] if mgmt_ips else "No SVI IP"
        audit["identity"]["management_interfaces"] = mgmt_ips
        audit["health"] = {"cpu": cpu, "memory": mem, "environment": env}
        audit["poe"] = poe
        audit["interfaces"].update(
            {
                "counts": if_st["counts"],
                "uplinks_10g": if_st["uplinks_10g"],
                "half_duplex_ports": if_st["half_duplex_ports"],
                "err_disabled": err_dis,
                "error_counters": if_errs[:12],
            }
        )
        audit["switching"].update({"vlans": vlans, "stp": stp, "neighbors": neighbors})
        audit["logging"] = logs

        for env_issue in env.get("issues", []):
            sev = "CRIT" if any(k in env_issue.upper() for k in ("FAIL", "FAULT", "CRIT", "RED")) else "WARN"
            collector.add(sev, "Hardware", env_issue, "Verify chassis and cooling with: show env all")

        if err_dis:
            ports_txt = ", ".join(f"{e['port']} ({e['reason']})" for e in err_dis[:4])
            collector.add(
                "CRIT",
                "Interfaces",
                f"{len(err_dis)} port(s) in err-disabled: {ports_txt}",
                "Resolve root cause and re-enable port with: shutdown / no shutdown",
            )

        if poe.get("faulty_ports"):
            p_txt = ", ".join(p["port"] for p in poe["faulty_ports"][:4])
            collector.add(
                "CRIT",
                "PoE",
                f"PoE fault on port(s): {p_txt}",
                "Inspect cabling/PoE device and run: show power inline detail",
            )
        elif poe.get("usage_pct") is not None and poe["usage_pct"] >= 85.0:
            collector.add(
                "WARN",
                "PoE",
                f"High PoE budget usage ({poe['usage_pct']}%)",
                "Check per-port budget with: show power inline",
            )

        if cpu.get("cpu_5m") is not None and cpu["cpu_5m"] >= 85:
            collector.add("CRIT", "CPU", f"Critical CPU load (5 min: {cpu['cpu_5m']}%)", "Check: show processes cpu sorted")
        elif cpu.get("cpu_5m") is not None and cpu["cpu_5m"] >= 70:
            collector.add("WARN", "CPU", f"Elevated CPU load (5 min: {cpu['cpu_5m']}%)", "Check: show processes cpu history")

        if mem.get("usage_pct") is not None and mem["usage_pct"] >= 90.0:
            collector.add("WARN", "Memory", f"High memory usage ({mem['usage_pct']}%)", "Check: show processes memory sorted")

        if if_errs:
            top_e = if_errs[0]
            sev = "WARN" if top_e["total"] >= 10 else "INFO"
            collector.add(
                sev,
                "Layer 1/2",
                f"{len(if_errs)} port(s) with L1/L2 errors (highest: {top_e['port']} with {top_e['total']} errors)",
                f"Check cable/transceiver on {top_e['port']} with: show interface {top_e['port']}",
            )

        if if_st.get("half_duplex_ports"):
            hd = ", ".join(p["port"] for p in if_st["half_duplex_ports"][:4])
            collector.add(
                "WARN",
                "Duplex",
                f"Active ports in half-duplex: {hd}",
                "Align speed/duplex auto-negotiation on both link ends",
            )

    def _evaluate_vlans_trunks(
        self,
        command_outputs: Dict[str, str],
        audit: Dict[str, Any],
        collector: FindingsCollector,
    ) -> None:
        vlans = parse_vlan_brief(command_outputs.get("vlans", ""))
        trunks_info = parse_interfaces_trunk(command_outputs.get("trunks", ""))
        if_st = parse_interfaces_status(command_outputs.get("interfaces_status", ""))
        vtp = parse_vtp_status(command_outputs.get("vtp", ""))
        logs = parse_logging(command_outputs.get("logging", ""))

        # Identify active ports assigned to VLAN 1 when other data VLANs exist
        non_default_vlans = [v for v in vlans.get("vlans", []) if v["id"] != "1" and v["status"] == "active"]
        vlan1_active_ports = [
            p["port"]
            for p in if_st.get("ports", [])
            if p["status"] == "connected" and p["vlan"] == "1"
        ]

        # Check if any active local VLAN with assigned ports is missing from trunk allowed lists
        trunks_list = trunks_info.get("trunks", [])
        missing_on_trunks: List[Dict[str, Any]] = []
        if trunks_list:
            for v in non_default_vlans:
                vid = int(v["id"])
                missing_ports = [
                    t["port"]
                    for t in trunks_list
                    if t.get("allowed_vlans") and not vlan_id_in_spec(vid, t["allowed_vlans"])
                ]
                if missing_ports:
                    missing_on_trunks.append(
                        {"vlan_id": v["id"], "vlan_name": v["name"], "trunks": missing_ports}
                    )

        native_mismatch_logs = [
            ln for ln in logs.get("recent_lines", [])
            if "NATIVE_VLAN_MISMATCH" in ln.upper()
        ]

        trunks_info["vtp"] = vtp
        trunks_info["missing_on_trunks"] = missing_on_trunks
        trunks_info["vlan1_active_ports"] = vlan1_active_ports
        trunks_info["native_mismatch_events"] = native_mismatch_logs[:6]

        audit["interfaces"]["counts"] = if_st["counts"]
        audit["interfaces"]["uplinks_10g"] = if_st["uplinks_10g"]
        audit["interfaces"]["err_disabled"] = [
            {"port": item["port"], "reason": "err-disabled"}
            for item in if_st["err_disabled_from_status"]
        ]
        audit["switching"]["vlans"] = vlans
        audit["switching"]["trunks"] = trunks_info
        audit["logging"] = logs

        # VLAN / Trunk finding rules
        if native_mismatch_logs:
            collector.add(
                "CRIT",
                "VLANs / Trunks",
                f"Native VLAN mismatch detected in syslog ({len(native_mismatch_logs)} event(s))",
                "Align 'switchport trunk native vlan' on both ends of the trunk",
            )
        elif len(trunks_info.get("native_vlans", [])) > 1:
            n_txt = ", ".join(trunks_info["native_vlans"])
            collector.add(
                "WARN",
                "VLANs / Trunks",
                f"Inconsistent native VLAN across trunks ({n_txt})",
                "Verify native VLAN configuration with: show interfaces trunk",
            )

        suspended = vlans.get("suspended_vlans", [])
        if suspended:
            s_txt = ", ".join(f"{v['id']} ({v['name']})" for v in suspended[:4])
            collector.add(
                "WARN",
                "VLANs",
                f"{len(suspended)} suspended or unsupported VLAN(s): {s_txt}",
                "Activate required VLAN with: vlan <id> -> state active",
            )

        if missing_on_trunks:
            sample = ", ".join(
                f"VLAN {m['vlan_id']} missing on {','.join(m['trunks'][:2])}"
                for m in missing_on_trunks[:3]
            )
            collector.add(
                "WARN",
                "Trunks",
                f"Local VLAN(s) not allowed on trunk: {sample}",
                "Update allowed list with: switchport trunk allowed vlan add <id>",
            )

        if trunks_info.get("dynamic_trunks"):
            dt = ", ".join(trunks_info["dynamic_trunks"][:4])
            collector.add(
                "INFO",
                "Trunks",
                f"Trunk(s) negotiated via dynamic DTP: {dt}",
                "Hardcode encapsulation and mode with: switchport mode trunk / switchport nonegotiate",
            )

        if vlan1_active_ports and non_default_vlans:
            vp = ", ".join(vlan1_active_ports[:4])
            collector.add(
                "WARN",
                "VLANs",
                f"{len(vlan1_active_ports)} active port(s) in default VLAN 1: {vp}",
                "Reassign user ports to their proper data/voice VLAN",
            )

        if vtp and vtp.get("mode", "").lower() in ("server", "client") and int(vtp.get("revision") or 0) > 0:
            collector.add(
                "INFO",
                "VTP",
                f"VTP in {vtp['mode']} mode (domain '{vtp.get('domain') or 'no domain'}', rev {vtp['revision']})",
                "Verify VTP domain/revision before connecting additional switches",
            )

    def _evaluate_mac_table(
        self,
        command_outputs: Dict[str, str],
        audit: Dict[str, Any],
        collector: FindingsCollector,
    ) -> None:
        trunks_info = parse_interfaces_trunk(command_outputs.get("trunks", ""))
        if_st = parse_interfaces_status(command_outputs.get("interfaces_status", ""))
        trunk_ports = [t["port"] for t in trunks_info.get("trunks", [])]
        trunk_ports.extend(
            p["port"] for p in if_st.get("ports", []) if p.get("vlan", "").lower() == "trunk"
        )

        mac_count = parse_mac_count(command_outputs.get("mac_count", ""))
        mac_dyn = parse_mac_table(
            command_outputs.get("mac_dynamic", ""),
            trunk_ports=trunk_ports,
            multi_mac_threshold=5,
        )
        port_sec = parse_port_security(command_outputs.get("port_security", ""))
        err_dis = parse_err_disabled(command_outputs.get("err_disabled", ""))
        logs = parse_logging(command_outputs.get("logging", ""))

        macflap_events = [
            ln for ln in logs.get("recent_lines", [])
            if "MACFLAP" in ln.upper() or "SW_MATM" in ln.upper()
        ]

        total_macs = mac_count["total_macs"] or mac_dyn["entries_parsed"]
        mac_summary = {
            **mac_count,
            "total_macs": total_macs,
            "entries_parsed": mac_dyn["entries_parsed"],
            "top_ports": mac_dyn["top_ports"],
            "multi_mac_access_ports": mac_dyn["multi_mac_access_ports"],
            "duplicate_macs": mac_dyn["duplicate_macs"],
            "macflap_events": macflap_events[:8],
            "sample_entries": mac_dyn["sample_entries"],
        }

        audit["interfaces"]["counts"] = if_st["counts"]
        audit["interfaces"]["err_disabled"] = err_dis
        audit["switching"]["trunks"] = trunks_info
        audit["switching"]["mac_table"] = mac_summary
        audit["switching"]["l2_security"] = {"port_security": port_sec}
        audit["logging"] = logs

        # MAC table and Port-Security findings
        if macflap_events:
            collector.add(
                "CRIT",
                "MAC Table",
                f"MAC flapping detected in syslog ({len(macflap_events)} event(s))",
                "Investigate L2 loop or misconfigured bridge on ports reported by MACFLAP",
            )

        if mac_dyn["duplicate_macs"]:
            dup = mac_dyn["duplicate_macs"][0]
            collector.add(
                "CRIT",
                "MAC Table",
                f"{len(mac_dyn['duplicate_macs'])} duplicate MAC(s) in same VLAN (e.g. {dup['mac']} on {', '.join(dup['ports'][:2])})",
                "Inspect involved ports with: show mac address-table address <mac>",
            )

        if port_sec.get("violation_ports"):
            vp = ", ".join(f"{p['port']} ({p['violations']})" for p in port_sec["violation_ports"][:4])
            collector.add(
                "CRIT",
                "Port-Security",
                f"Port-Security violations on {len(port_sec['violation_ports'])} port(s): {vp}",
                "Verify connected device and inspect: show port-security interface <port>",
            )

        psec_err = [e for e in err_dis if "psecure" in e.get("reason", "").lower()]
        if psec_err and not port_sec.get("violation_ports"):
            pe = ", ".join(e["port"] for e in psec_err[:4])
            collector.add(
                "CRIT",
                "Port-Security",
                f"Port(s) blocked in err-disabled by Port-Security: {pe}",
                "Verify authorized MAC and re-enable port with: shutdown / no shutdown",
            )

        usage_pct = mac_count.get("usage_pct")
        if usage_pct is not None and usage_pct >= 85.0:
            sev = "CRIT" if usage_pct >= 95.0 else "WARN"
            collector.add(
                sev,
                "CAM Table",
                f"High MAC table saturation ({usage_pct}%: {total_macs}/{mac_count['capacity']})",
                "Audit possible MAC flooding and check aging with: show mac address-table aging-time",
            )

        if mac_dyn["multi_mac_access_ports"]:
            mp = ", ".join(f"{p['port']} ({p['count']} MACs)" for p in mac_dyn["multi_mac_access_ports"][:3])
            collector.add(
                "WARN",
                "MAC Table",
                f"Access port(s) with multiple MACs (possible mini-switch): {mp}",
                "Check for unmanaged switch/hub or bridge-mode AP on those ports",
            )

    def _evaluate_stp(
        self,
        command_outputs: Dict[str, str],
        audit: Dict[str, Any],
        collector: FindingsCollector,
    ) -> None:
        stp = parse_stp_summary(command_outputs.get("stp", ""))
        stp_roots = parse_stp_root(command_outputs.get("stp_root", ""))
        inconsistent = parse_stp_inconsistent(command_outputs.get("stp_inconsistent", ""))
        tcn = parse_stp_detail_tcn(command_outputs.get("stp_detail", ""))
        err_dis = parse_err_disabled(command_outputs.get("err_disabled", ""))
        logs = parse_logging(command_outputs.get("logging", ""))

        local_root_vlans = [r["vlan"] for r in stp_roots if r.get("is_local_root")]
        stp_merged: Dict[str, Any] = {
            **stp,
            "roots": stp_roots,
            "local_root_vlans": local_root_vlans,
            "inconsistent_ports": inconsistent,
            "tcn": tcn,
        }

        audit["interfaces"]["err_disabled"] = err_dis
        audit["switching"]["stp"] = stp_merged
        audit["logging"] = logs

        bpdu_err = [
            e for e in err_dis
            if any(tok in e.get("reason", "").lower() for tok in ("bpdu", "loop", "root"))
        ]
        if bpdu_err:
            bp = ", ".join(f"{e['port']} ({e['reason']})" for e in bpdu_err[:4])
            collector.add(
                "CRIT",
                "STP / BPDU Guard",
                f"Port(s) blocked by STP protection: {bp}",
                "Disconnect unauthorized switch/loop and verify: show spanning-tree interface <port>",
            )

        if inconsistent:
            inc = ", ".join(f"{i['port']} ({i['reason']})" for i in inconsistent[:3])
            collector.add(
                "CRIT",
                "Spanning Tree",
                f"{len(inconsistent)} inconsistent STP port(s): {inc}",
                "Resolve STP/PVID inconsistency and verify: show spanning-tree inconsistentports",
            )

        unstable = tcn.get("unstable_vlans", [])
        if unstable:
            top_u = unstable[0]
            collector.add(
                "WARN",
                "Spanning Tree",
                f"Recent TCN instability in {len(unstable)} VLAN(s) "
                f"({top_u['vlan']}: {top_u['topology_changes']} changes, last {top_u['last_change']} ago "
                f"from {top_u.get('last_change_from') or 'N/A'})",
                "Enable PortFast on access ports and inspect flapping links",
            )

        if local_root_vlans:
            rv = ", ".join(local_root_vlans[:4])
            collector.add(
                "INFO",
                "Root Bridge",
                f"This switch acts as local Root Bridge for: {rv}",
                "Confirm whether this switch should be Root Bridge or adjust Core STP priority",
            )

    def _evaluate_interfaces(
        self,
        command_outputs: Dict[str, str],
        audit: Dict[str, Any],
        collector: FindingsCollector,
    ) -> None:
        if_st = parse_interfaces_status(command_outputs.get("interfaces_status", ""))
        if_errs = parse_interface_errors(command_outputs.get("interface_errors", ""))
        err_dis = parse_err_disabled(command_outputs.get("err_disabled", ""))
        lag = parse_etherchannel_summary(command_outputs.get("etherchannel", ""))
        transceivers = parse_transceiver_detail(command_outputs.get("transceivers", ""))
        cdp = parse_cdp_neighbors(command_outputs.get("cdp", ""))
        lldp = parse_lldp_neighbors(command_outputs.get("lldp", ""))
        neighbors = merge_neighbors(cdp, lldp)
        logs = parse_logging(command_outputs.get("logging", ""))

        if not err_dis and if_st["err_disabled_from_status"]:
            err_dis = [
                {"port": item["port"], "reason": "err-disabled"}
                for item in if_st["err_disabled_from_status"]
            ]

        audit["interfaces"].update(
            {
                "counts": if_st["counts"],
                "uplinks_10g": if_st["uplinks_10g"],
                "half_duplex_ports": if_st["half_duplex_ports"],
                "speed_degraded_ports": if_st["speed_degraded_ports"],
                "err_disabled": err_dis,
                "error_counters": if_errs[:12],
                "lag": lag,
                "transceivers": transceivers,
            }
        )
        audit["switching"]["neighbors"] = neighbors
        audit["logging"] = logs

        if err_dis:
            ports_txt = ", ".join(f"{e['port']} ({e['reason']})" for e in err_dis[:4])
            collector.add(
                "CRIT",
                "Interfaces",
                f"{len(err_dis)} port(s) in err-disabled: {ports_txt}",
                "Resolve cause and re-enable port with: shutdown / no shutdown",
            )

        degraded_lag = [ch for ch in lag if ch.get("degraded")]
        if degraded_lag:
            lag_txt = ", ".join(f"{ch['port_channel']} ({ch['flags']})" for ch in degraded_lag[:4])
            sev = "CRIT" if any(ch["status"] != "up" for ch in degraded_lag) else "WARN"
            collector.add(
                sev,
                "EtherChannel / LACP",
                f"{len(degraded_lag)} degraded LAG group(s): {lag_txt}",
                "Verify member state with: show etherchannel summary and show lacp neighbor",
            )

        dom_alerts = [tr for tr in transceivers if tr.get("status") in ("WARN", "CRIT")]
        for tr in dom_alerts[:4]:
            msg_detail = "; ".join(tr.get("alerts", [])[:2])
            collector.add(
                tr["status"],
                "SFP Optics",
                f"Transceiver {tr['port']}: {msg_detail}",
                f"Inspect fiber/SFP on {tr['port']} with: show interfaces {tr['port']} transceiver detail",
            )

        if if_st.get("half_duplex_ports"):
            hd = ", ".join(p["port"] for p in if_st["half_duplex_ports"][:4])
            collector.add(
                "WARN",
                "Duplex",
                f"Active ports in half-duplex: {hd}",
                "Align speed/duplex auto-negotiation on both link ends",
            )

        speed_10 = [p for p in if_st.get("speed_degraded_ports", []) if p.get("severity") == "WARN"]
        speed_100 = [p for p in if_st.get("speed_degraded_ports", []) if p.get("severity") == "INFO"]
        if speed_10:
            s10 = ", ".join(f"{p['port']} ({p['speed']})" for p in speed_10[:4])
            collector.add(
                "WARN",
                "Layer 1",
                f"Gigabit port(s) degraded to 10 Mbps: {s10}",
                "Inspect UTP cable pairs and RJ45 connectors on degraded ports",
            )
        elif speed_100:
            s100 = ", ".join(p["port"] for p in speed_100[:4])
            collector.add(
                "INFO",
                "Layer 1",
                f"Gigabit port(s) negotiated at 100 Mbps: {s100}",
                "Confirm whether connected device is FastEthernet (e.g. IP phone) or 2-pair cabling",
            )

        if if_errs:
            top_e = if_errs[0]
            sev = "WARN" if top_e["total"] >= 10 else "INFO"
            collector.add(
                sev,
                "Layer 1/2",
                f"{len(if_errs)} port(s) with L1/L2 errors (highest: {top_e['port']} with {top_e['total']} errors)",
                f"Inspect cable/transceiver on {top_e['port']} with: show interface {top_e['port']}",
            )

    def _evaluate_poe(
        self,
        command_outputs: Dict[str, str],
        audit: Dict[str, Any],
        collector: FindingsCollector,
    ) -> None:
        poe = parse_power_inline(command_outputs.get("poe", ""))
        poe_police = parse_power_inline_police(command_outputs.get("poe_police", ""))
        env = parse_show_env(command_outputs.get("env", ""))
        if_st = parse_interfaces_status(command_outputs.get("interfaces_status", ""))
        logs = parse_logging(command_outputs.get("logging", ""))

        ilpower_err = [
            ln for ln in logs.get("recent_lines", [])
            if any(tok in ln.upper() for tok in ("CONTROLLER_PORT_ERR", "POWER_DENY", "OVERDRAWN", "TSTART", "PD_OVERLOAD"))
        ]
        poe["police"] = poe_police
        poe["ilpower_errors"] = ilpower_err[:8]

        audit["poe"] = poe
        audit["health"]["environment"] = env
        audit["interfaces"]["counts"] = if_st["counts"]
        audit["logging"] = logs

        if not poe.get("supported"):
            collector.add(
                "INFO",
                "PoE",
                "Switch does not report PoE support or 'show power inline' is unavailable on this model",
                "Confirm whether this switch model includes an integrated PoE power supply",
            )
            return

        if poe.get("faulty_ports"):
            p_txt = ", ".join(f"{p['port']} ({p['oper']})" for p in poe["faulty_ports"][:4])
            collector.add(
                "CRIT",
                "PoE",
                f"PoE power fault on {len(poe['faulty_ports'])} port(s): {p_txt}",
                "Check short/cabling/PD device and run: show power inline <port> detail",
            )

        if poe_police.get("overdrawn_ports"):
            ov = ", ".join(
                f"{p['port']} ({p.get('oper_watts')}/{p.get('cutoff_watts')}W)"
                for p in poe_police["overdrawn_ports"][:4]
            )
            collector.add(
                "CRIT",
                "PoE Police",
                f"PoE overdraw (overdrawn) detected on: {ov}",
                "Verify IEEE 802.3af/at device class and 'power inline police' policy",
            )

        usage_pct = poe.get("usage_pct")
        if usage_pct is not None and usage_pct >= 95.0:
            collector.add(
                "CRIT",
                "PoE",
                f"Critical PoE budget ({usage_pct}%: {poe.get('used_watts')}/{poe.get('budget_watts')} W)",
                "Redistribute PoE loads or expand PSU budget immediately",
            )
        elif usage_pct is not None and usage_pct >= 85.0:
            collector.add(
                "WARN",
                "PoE",
                f"High PoE budget ({usage_pct}%: {poe.get('used_watts')}/{poe.get('budget_watts')} W)",
                "Check per-port draw with: show power inline",
            )

        for env_issue in env.get("issues", []):
            sev = "CRIT" if any(k in env_issue.upper() for k in ("FAIL", "FAULT", "CRIT", "RED")) else "WARN"
            collector.add(sev, "PSU", env_issue, "Verify power supply with: show env power")

        if ilpower_err and not poe.get("faulty_ports"):
            collector.add(
                "WARN",
                "PoE Syslog",
                f"{len(ilpower_err)} recent ILPOWER error event(s) logged in syslog",
                "Review PoE traces with: show logging | include ILPOWER",
            )

        admin_off = poe.get("admin_off_ports", [])
        if admin_off:
            ao = ", ".join(admin_off[:5])
            collector.add(
                "INFO",
                "PoE",
                f"{len(admin_off)} port(s) with PoE manually disabled ('never/off'): {ao}",
                "If a device fails to power on there, enable with: power inline auto",
            )

    def _evaluate_dhcp_l3(
        self,
        command_outputs: Dict[str, str],
        audit: Dict[str, Any],
        collector: FindingsCollector,
    ) -> None:
        mgmt_ips = parse_ip_int_brief(command_outputs.get("ip_int_brief", ""))
        default_gw = parse_ip_default_gateway(command_outputs.get("default_gw", ""))
        snooping = parse_dhcp_snooping(command_outputs.get("dhcp_snooping", ""))
        snoop_stats = parse_dhcp_snooping_stats(command_outputs.get("dhcp_snoop_stats", ""))
        dai = parse_dai_stats(command_outputs.get("dai_stats", ""))
        arp = parse_arp_table(command_outputs.get("arp", ""))
        logs = parse_logging(command_outputs.get("logging", ""))

        snooping["stats"] = snoop_stats
        audit["identity"]["management_ip"] = mgmt_ips[0]["ip"] if mgmt_ips else "No SVI IP"
        audit["identity"]["management_interfaces"] = mgmt_ips
        audit["switching"]["l2_security"] = {
            "dhcp_snooping": snooping,
            "dai": dai,
        }
        audit["l3"] = {
            "default_gateway": default_gw,
            "management_interfaces": mgmt_ips,
            "arp": arp,
        }
        audit["logging"] = logs

        # Classic CRITICAL finding: DHCP Snooping enabled on VLANs with no trusted port
        has_active_vlans = bool(snooping.get("operational_vlans") or snooping.get("configured_vlans"))
        if snooping.get("enabled") and has_active_vlans and not snooping.get("trusted_ports"):
            collector.add(
                "CRIT",
                "DHCP Snooping",
                "DHCP Snooping enabled with no 'trusted' port (will drop DHCP server replies)",
                "Configure 'ip dhcp snooping trust' on the uplink toward the DHCP server",
            )

        if snoop_stats.get("dropped", 0) > 0:
            collector.add(
                "WARN",
                "DHCP Snooping",
                f"DHCP Snooping dropped {snoop_stats['dropped']} packet(s) "
                f"(untrusted: {snoop_stats.get('dropped_untrusted', 0)})",
                "Check for Rogue DHCP or uplink missing 'ip dhcp snooping trust'",
            )

        if dai.get("total_dropped", 0) > 0:
            collector.add(
                "WARN",
                "ARP Inspection",
                f"Dynamic ARP Inspection (DAI) dropped {dai['total_dropped']} ARP frame(s)",
                "Check DHCP Snooping bindings and trusted ports with: show ip arp inspection statistics",
            )

        down_svis = [
            itf for itf in mgmt_ips
            if itf.get("status") == "up" and itf.get("protocol") == "down"
        ]
        if down_svis:
            sv = ", ".join(f"{i['interface']} ({i['ip']})" for i in down_svis[:3])
            collector.add(
                "WARN",
                "L3 Management",
                f"Management SVI interface has line protocol down (up/down): {sv}",
                "Verify active ports/trunks exist in the management VLAN",
            )

        if mgmt_ips and not default_gw:
            collector.add(
                "WARN",
                "L3 Management",
                "Switch has management IP but no default gateway configured",
                "Configure default route with: ip default-gateway <GATEWAY_IP>",
            )

        if arp.get("multi_ip_macs"):
            top_m = arp["multi_ip_macs"][0]
            collector.add(
                "INFO",
                "ARP Table",
                f"{len(arp['multi_ip_macs'])} MAC(s) with multiple IPs in ARP (e.g. {top_m['mac']}: {', '.join(top_m['ips'][:3])})",
                "Confirm whether this is a virtual router/gateway or an IP conflict",
            )

        if arp.get("incomplete_count", 0) >= 5:
            collector.add(
                "WARN",
                "ARP Table",
                f"{arp['incomplete_count']} incomplete ARP entries detected",
                "Verify L2/L3 reachability to destinations failing ARP resolution",
            )

    # -------------------------------------------------------------------------
    # SUMMARY AND 128x64 OLED PAGES BUILDER BY CATEGORY
    # -------------------------------------------------------------------------

    def _build_oled_views(
        self,
        norm_cat: str,
        hostname: str,
        ver: Dict[str, Any],
        audit: Dict[str, Any],
        port_dev: str,
        baudrate: int,
        is_priv: bool,
    ) -> Tuple[List[str], List[Dict[str, Any]]]:
        port_short = port_dev.replace("/dev/", "")
        base_page: Dict[str, Any] = {
            "title": "SERIAL CONSOLE",
            "hero": {"tag": "SW", "value": hostname[:14]},
            "rows": [
                {"label": "Model", "value": ver["model"][:14]},
                {"label": "Port", "value": f"{port_short} {baudrate}"},
            ],
        }

        if norm_cat == SwitchCategory.VLANS_TRUNKS.value:
            vlans = audit["switching"]["vlans"]
            trunks = audit["switching"]["trunks"]
            susp = len(vlans.get("suspended_vlans", []))
            missing = len(trunks.get("missing_on_trunks", []))
            details = [
                f"Host: {hostname[:15]}",
                f"VLANs: {vlans.get('count', 0)} | Trk: {trunks.get('count', 0)}",
                f"Susp: {susp} | Miss: {missing}",
            ]
            if not is_priv:
                details.append("Read-only (>): no enable")
            pages = [
                base_page,
                {
                    "title": "VLANS & TRUNKS",
                    "rows": [
                        {"label": "VLANs", "value": str(vlans.get("count", 0))},
                        {"label": "Trunks", "value": str(trunks.get("count", 0))},
                        {"label": "Alerts", "value": str(len(audit["findings"]))},
                    ],
                },
            ]
            return details, pages

        if norm_cat == SwitchCategory.MAC_TABLE.value:
            mac = audit["switching"]["mac_table"]
            psec = audit["switching"].get("l2_security", {}).get("port_security", {})
            multi_n = len(mac.get("multi_mac_access_ports", []))
            viol_n = len(psec.get("violation_ports", []))
            details = [
                f"Host: {hostname[:15]}",
                f"MACs: {mac.get('total_macs', 0)} | Multi: {multi_n}",
                f"PortSec Viol: {viol_n}",
            ]
            if not is_priv:
                details.append("Read-only (>): no enable")
            pages = [
                base_page,
                {
                    "title": "MAC TABLE / SEC",
                    "rows": [
                        {"label": "MACs", "value": str(mac.get("total_macs", 0))},
                        {"label": "Multi", "value": str(multi_n)},
                        {"label": "Viol", "value": str(viol_n)},
                    ],
                },
            ]
            return details, pages

        if norm_cat == SwitchCategory.STP.value:
            stp = audit["switching"]["stp"]
            inc_n = len(stp.get("inconsistent_ports", []))
            tcn_u = len(stp.get("tcn", {}).get("unstable_vlans", []))
            mode_short = str(stp.get("mode") or "N/A")[:11]
            details = [
                f"Host: {hostname[:15]}",
                f"STP: {mode_short}",
                f"Inc: {inc_n} | TCN: {tcn_u}",
            ]
            if not is_priv:
                details.append("Read-only (>): no enable")
            pages = [
                base_page,
                {
                    "title": "LOOPS & STP",
                    "rows": [
                        {"label": "Mode", "value": mode_short},
                        {"label": "Incon", "value": str(inc_n)},
                        {"label": "TCN!", "value": str(tcn_u)},
                    ],
                },
            ]
            return details, pages

        if norm_cat == SwitchCategory.INTERFACES.value:
            counts = audit["interfaces"].get("counts", {})
            err_dis = audit["interfaces"].get("err_disabled", [])
            lag = audit["interfaces"].get("lag", [])
            dom_warn = sum(1 for t in audit["interfaces"].get("transceivers", []) if t.get("status") != "OK")
            details = [
                f"Host: {hostname[:15]}",
                f"UP: {counts.get('connected', 0)}/{counts.get('total', 0)} | ErrD: {len(err_dis)}",
                f"LAG: {len(lag)} | SFP!: {dom_warn}",
            ]
            if not is_priv:
                details.append("Read-only (>): no enable")
            pages = [
                base_page,
                {
                    "title": "PORTS & LINKS",
                    "rows": [
                        {"label": "Up/Tot", "value": f"{counts.get('connected', 0)}/{counts.get('total', 0)}"},
                        {"label": "ErrDis", "value": str(len(err_dis))},
                        {"label": "LAG/SFP", "value": f"{len(lag)}/{dom_warn}!"},
                    ],
                },
            ]
            return details, pages

        if norm_cat == SwitchCategory.POE.value:
            poe = audit["poe"]
            poe_str = (
                f"{poe['used_watts']:.1f}/{poe['budget_watts']:.0f}W"
                if poe.get("supported") and poe.get("budget_watts")
                else "No PoE"
            )
            fault_n = len(poe.get("faulty_ports", []))
            ov_n = len(poe.get("police", {}).get("overdrawn_ports", []))
            details = [
                f"Host: {hostname[:15]}",
                f"PoE: {poe_str}",
                f"Faults: {fault_n} | Over: {ov_n}",
            ]
            if not is_priv:
                details.append("Read-only (>): no enable")
            pages = [
                base_page,
                {
                    "title": "POE & POWER",
                    "rows": [
                        {"label": "Used", "value": poe_str[:13]},
                        {"label": "Active", "value": str(poe.get("active_ports", 0))},
                        {"label": "Faults", "value": str(fault_n + ov_n)},
                    ],
                },
            ]
            return details, pages

        if norm_cat == SwitchCategory.DHCP_L3.value:
            snoop = audit["switching"].get("l2_security", {}).get("dhcp_snooping", {})
            dai = audit["switching"].get("l2_security", {}).get("dai", {})
            gw = audit.get("l3", {}).get("default_gateway") or "No GW"
            trust_n = len(snoop.get("trusted_ports", []))
            drops = int(snoop.get("stats", {}).get("dropped", 0)) + int(dai.get("total_dropped", 0))
            details = [
                f"Host: {hostname[:15]}",
                f"GW: {gw[:15]}",
                f"Trust: {trust_n} | Drop: {drops}",
            ]
            if not is_priv:
                details.append("Read-only (>): no enable")
            pages = [
                base_page,
                {
                    "title": "DHCP, ARP & L3",
                    "rows": [
                        {"label": "GW", "value": gw[:13]},
                        {"label": "Snoop", "value": "ON" if snoop.get("enabled") else "OFF"},
                        {"label": "Drops", "value": str(drops)},
                    ],
                },
            ]
            return details, pages

        # GENERAL (preserves exact OLED layout)
        counts = audit["interfaces"].get("counts", {})
        err_dis = audit["interfaces"].get("err_disabled", [])
        poe = audit["poe"]
        poe_str = (
            f"{poe['used_watts']:.1f}/{poe['budget_watts']:.0f}W"
            if poe.get("supported") and poe.get("budget_watts")
            else "N/A"
        )
        details = [
            f"Host: {hostname[:15]}",
            f"Mod:  {ver['model'][:15]}",
            f"Ports: {counts.get('connected', 0)}/{counts.get('total', 0)} UP",
            f"ErrDis: {len(err_dis)} | PoE: {poe_str}",
        ]
        if not is_priv:
            details.append("Read-only (>): no enable")
        pages = [
            base_page,
            {
                "title": "SWITCH HEALTH",
                "rows": [
                    {"label": "Up/Tot", "value": f"{counts.get('connected', 0)}/{counts.get('total', 0)}"},
                    {"label": "ErrDis", "value": str(len(err_dis))},
                    {"label": "PoE", "value": poe_str},
                ],
            },
        ]
        return details, pages

    def parse_outputs(
        self,
        command_outputs: Dict[str, str],
        context: Optional[Dict[str, Any]] = None,
    ) -> SwitchAuditOutcome:
        ctx = context or {}
        norm_cat = normalize_switch_category(ctx.get("category"))
        is_priv = bool(ctx.get("is_privileged", True))
        ver = parse_show_version(command_outputs.get("version", ""))
        hostname = ver.get("hostname") or str(ctx.get("hostname_hint") or "") or "Switch-Cisco"

        audit = build_empty_switch_audit(
            vendor_id=self.vendor_id,
            vendor_name=self.display_name,
            category=norm_cat,
            hostname=hostname,
            context=ctx,
            raw_commands=command_outputs,
            support_level=ctx.get("support_level") or self.get_category_support_level(norm_cat),
        )
        audit["identity"].update(
            {
                "hostname": hostname,
                "model": ver["model"],
                "serial_number": ver["serial_number"],
                "os_version": ver["ios_version"],
                "uptime": ver["uptime"],
                "reload_reason": ver["reload_reason"],
                "stack_count": ver["stack_count"],
            }
        )

        collector = FindingsCollector()
        if norm_cat == SwitchCategory.VLANS_TRUNKS.value:
            self._evaluate_vlans_trunks(command_outputs, audit, collector)
        elif norm_cat == SwitchCategory.MAC_TABLE.value:
            self._evaluate_mac_table(command_outputs, audit, collector)
        elif norm_cat == SwitchCategory.STP.value:
            self._evaluate_stp(command_outputs, audit, collector)
        elif norm_cat == SwitchCategory.INTERFACES.value:
            self._evaluate_interfaces(command_outputs, audit, collector)
        elif norm_cat == SwitchCategory.POE.value:
            self._evaluate_poe(command_outputs, audit, collector)
        elif norm_cat == SwitchCategory.DHCP_L3.value:
            self._evaluate_dhcp_l3(command_outputs, audit, collector)
        else:
            self._evaluate_general(command_outputs, audit, collector)

        audit["findings"] = collector.to_list()
        status = collector.overall_status

        port_dev = str(ctx.get("port_device", "/dev/ttyUSB0"))
        baudrate = int(ctx.get("baudrate", 9600))
        details, detail_pages = self._build_oled_views(
            norm_cat=norm_cat,
            hostname=hostname,
            ver=ver,
            audit=audit,
            port_dev=port_dev,
            baudrate=baudrate,
            is_priv=is_priv,
        )

        summary_map = {
            "OK": f"{hostname}: Switch nominal",
            "WARN": f"{hostname}: {len(collector)} alert(s)",
            "CRIT": f"{hostname}: Critical faults",
        }

        return SwitchAuditOutcome(
            vendor_id=self.vendor_id,
            vendor_name=self.display_name,
            category=norm_cat,
            hostname=hostname,
            overall_status=status,
            summary=summary_map.get(status, f"{hostname}: Diagnostic ready"),
            details=details,
            detail_pages=detail_pages,
            switch_audit=audit,
            raw_commands=command_outputs,
        )


__all__ = [
    "CiscoIOSProfile",
    "get_mock_cisco_2960s_outputs",
    "_is_ios_cli_error",
    "is_ios_cli_error",
    "canonicalize_cisco_port",
    "vlan_id_in_spec",
    "merge_neighbors",
    "parse_arp_table",
    "parse_cdp_neighbors",
    "parse_cpu",
    "parse_dai_stats",
    "parse_dhcp_snooping",
    "parse_dhcp_snooping_stats",
    "parse_err_disabled",
    "parse_etherchannel_summary",
    "parse_interface_errors",
    "parse_interfaces_status",
    "parse_interfaces_trunk",
    "parse_ip_default_gateway",
    "parse_ip_int_brief",
    "parse_lldp_neighbors",
    "parse_logging",
    "parse_mac_count",
    "parse_mac_table",
    "parse_memory",
    "parse_port_security",
    "parse_power_inline",
    "parse_power_inline_police",
    "parse_show_env",
    "parse_show_version",
    "parse_stp_detail_tcn",
    "parse_stp_inconsistent",
    "parse_stp_root",
    "parse_stp_summary",
    "parse_transceiver_detail",
    "parse_vlan_brief",
    "parse_vtp_status",
]
