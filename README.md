<div align="center">

<img src="img/logo.png" alt="logo" width="500" height="auto" />

<h1>REI System</h1>

**Portable Multi-Interface Diagnostic Hub** — Switch Diagnostics, HID Endpoints & AI Telemetry

<br/>

![Python](https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white)
![Bash](https://img.shields.io/badge/Bash-4EAA25?style=for-the-badge&logo=gnubash&logoColor=white)
![Linux](https://img.shields.io/badge/Linux-FCC624?style=for-the-badge&logo=linux&logoColor=black)
![Raspberry Pi](https://img.shields.io/badge/Raspberry%20Pi-A22846?style=for-the-badge&logo=Raspberry%20Pi&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![Google Gemini](https://img.shields.io/badge/Gemini%20AI-8E75B2?style=for-the-badge&logo=googlegemini&logoColor=white)
[![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue?style=for-the-badge)](LICENSE)

<br/>

<h4>
  <a href="#support-scope">[-]  Support Scope</a>
  &nbsp;|&nbsp;
  <a href="#installation">[-]  Installation</a>
  &nbsp;|&nbsp;
  <a href="https://github.com/whoamijas0n/rei/issues/new">[-]  Report Bug</a>
  &nbsp;|&nbsp;
  <a href="https://github.com/whoamijas0n/rei/issues/new">[-]  Request Feature</a>
</h4>

</div>

<br/>

REI is a pocket autonomous diagnostic hub built for field support operations, network infrastructure auditing, and endpoint triage on a **Raspberry Pi Zero 2 W**. It provides a unified interface on a 1.3" monochrome OLED screen (`128x64 px`, 1-bit) operated via a 5-way joystick, 3 physical buttons, and an external USB keyboard, integrating serial console diagnostics for managed switches, Windows/Linux endpoint telemetry collection over USB HID + USB networking (RNDIS/ECM), a QR-delivered mobile web portal, and Google Gemini AI analysis with an automatic offline local heuristic fallback.

The system follows a strict object-oriented Producer/Consumer architecture: the OLED rendering loop runs at a fixed **30 FPS**, completely decoupled from an asynchronous worker pool (`ThreadPoolExecutor`), explicit plugin contracts (`IDiagnosticPlugin` and `ISwitchProfile`), graceful hardware degradation (virtual framebuffer, stdlib HTTP server fallback, and `REI_DRY_RUN=1` simulation mode), and self-contained mobile HTML reports with zero external dependencies.

---

<div align="center">

## Raspberry Pi Edition (`main.py` & `splash.py`)

</div>

### Technical Overview

The main application (`main.py::REIApp`) is tuned for embedded hardware with 512 MB RAM (424 MB usable) and a 128x64 1-bit SH1106 OLED display. Its core technical pillars are:

- **Fixed 30 FPS UI loop with differential rendering**: `ScreenManager` renders onto an in-memory 1-bit `Pillow` buffer and only flushes a frame over SPI when actual pixel differences are detected, minimizing CPU load and SPI bus traffic.
- **Non-blocking asynchronous execution**: `DiagnosticManager(max_workers=2)` executes each plugin on worker threads (`REIWorker`) and pushes results into a `queue.Queue`. View transitions triggered by background workers are safely marshaled back to the UI thread through `REIApp._schedule_ui()`.
- **Unified visual system (`ui/theme.py` & `ui/icons.py`)**: `(1,1)-(126,62)` perimeter frame, pixel-accurate text fitting, a cached library of **45 monochrome 20x20 pixel-art sprites (79 icon names & aliases)** (`IconRenderer`), 7-bit ASCII sanitization (`core/parser.py`), and structured translation of system errors into clear English OLED notices (`core/errors.py`).
- **Early boot splash screen (`splash.py`)**: standalone `rei-splash.service` unit that waits up to 5 s for `/dev/spidev0.0`, writes the static `REI` logo into panel GDDRAM with `device.persist = True` and `_managed = False` (avoiding `DC`/`RST` pin resets on exit) so the logo stays visible until `rei.service` takes over.

---

### Hardware & Operating System

The verified target execution environment for this project is:

| Component | Specification | Function / Constraint |
|---|---|---|
| SBC | Raspberry Pi Zero 2 W | Quad-core BCM2710A1 @ 1 GHz, **512 MB RAM** (424 MB usable), `armv7l` architecture |
| Display & Controls | Waveshare 1.3" OLED HAT (SH1106) | `128x64 px` 1-bit, SPI0 @ 8 MHz (`DC=GPIO24`, `RST=GPIO25`, `rotate=2`), I2C `0x3C` fallback, 5-way joystick & 3 buttons |
| Power / UPS | PiSugar 3 | 1200 mAh Li-Po, I2C bus 1 at `0x57`, RTC & safe-shutdown button |
| I/O Expansion (optional) | Waveshare ETH/USB HUB HAT | RTL8152B 10/100 Ethernet + 3-port USB 2.0 hub on the OTG port (USB Host mode only) |
| Serial Console (Switches) | USB→RJ45 cable or direct CDC-ACM USB | FTDI FT232R, CP2102, PL2303, CH340 (`/dev/ttyUSB*`) or direct Mini-B/Micro-B/USB-C console (`/dev/ttyACM*`, e.g. Cisco `05a6:0009`) |
| Field Keyboard | Physical USB keyboard or 2.4 GHz dongle | Captured via Linux `evdev` with automatic hot-plug and `LATAM`, `ES`, `US` layouts (USB Host mode only) |
| Storage | 32 GB industrial microSD | Designed for read-only OverlayFS `/`, persistent ext4 `/data`, and tmpfs `/tmp` + `/run` |
| Operating System | Raspberry Pi OS 32-bit Lite (`armv7l`) | Headless; autostart managed by `systemd` |

> **Critical hardware architecture notes:**
> - **Boot parameters (`config.txt`)**: SPI0 (`/dev/spidev0.0`), I2C-1 (`/dev/i2c-1`), and USB OTG (`dtoverlay=dwc2`) are boot-time peripherals. They must be written in the **unfiltered region** of `/boot/firmware/config.txt` (before the first `[section]` header) and require a **reboot** to take effect.
> - **Keep SPI1 disabled**: `GPIO19`, `GPIO20`, `GPIO21`, and `GPIO26` are wired to the OLED HAT joystick and buttons.
> - **Single OTG port**: the Raspberry Pi Zero 2 W has a single USB OTG controller, making **Normal USB Mode (Host)** — required for serial console cables, physical USB keyboards, and USB adapters — and **HID Gadget Modes** (`/dev/hidg0` + `usb0`) mutually exclusive. Switch profiles via `UTILITIES → USB MODE` (the Pi safely powers off so the next cold boot enumerates cleanly).

---

### Navigation Hierarchy & Controls

The OLED menu tree is defined centrally in `main.py::_build_menu_hierarchy()`:

```text
MAIN (Level 0)
├── UTILITIES
│   ├── NETWORK LINK
│   │   ├── VIEW IP ADDRESS           → Primary IPv4 and interface status (wlan0, eth0, usb0)
│   │   ├── SCAN WI-FI                → 2.4/5 GHz scan + USB keyboard password entry
│   │   └── SAVED NETWORKS            → Connect, change password, disconnect, or forget profiles
│   ├── BATTERY STATUS                → PiSugar 3 telemetry (charge %, voltage, current, power)
│   ├── SYSTEM STATUS                 → TEMP/RAM/CPU meters + RAM, Uptime & Kernel details page
│   ├── USB MODE
│   │   ├── NORMAL USB MODE           → dwc2 dr_mode=host (serial console, USB keyboard, peripherals)
│   │   ├── HID KEYBOARD LINUX        → Composite ECM (usb0) + HID Keyboard (/dev/hidg0) gadget
│   │   └── HID KEYBOARD WIN          → Composite RNDIS + MS OS 1.0 (usb0) + HID (/dev/hidg0) gadget
│   ├── UPDATES
│   │   ├── UPDATE SYSTEM             → Non-interactive dpkg + apt-get update/dist-upgrade/autoremove
│   │   └── UPDATE REI                → git fetch + git pull --ff-only from origin/<branch>
│   └── POWER
│       ├── POWER OFF                 → Safe confirmation (default focus on NO) + os.sync() + poweroff
│       └── REBOOT                    → Safe confirmation (default focus on NO) + os.sync() + reboot
├── SWITCHES
│   ├── SERIAL CONSOLE
│   │   ├── AUTO-DETECT               → Passive/active vendor detection → 7 issue categories
│   │   └── MANUAL PROFILE            → 6 profiles (Cisco, TP-Link, Aruba-CX, Aruba-OS, Comware, Generic) → 7 categories
│   ├── CISCO SSH                     → [Reserved stub] SSH switch diagnostics
│   └── SNMP SCANNER                  → [Reserved stub] Local subnet SNMP v2c/v3 scan
├── PC ENDPOINTS
│   ├── WINDOWS HOST
│   │   ├── SPANISH KEYBOARD (es)     → 9 categories (General, Network, Performance, Stability, Hardware, Storage, Peripherals, Domain, Malware)
│   │   └── ENGLISH KEYBOARD (us)     → 9 categories (General, Network, Performance, Stability, Hardware, Storage, Peripherals, Domain, Malware)
│   └── LINUX HOST
│       ├── SPANISH KEYBOARD (es)     → 9 categories (General, Network, Performance, Stability, Hardware, Storage, Peripherals, Domain, Malware)
│       └── ENGLISH KEYBOARD (us)     → 9 categories (General, Network, Performance, Stability, Hardware, Storage, Peripherals, Domain, Malware)
└── VAULT                             → [Reserved stub] Encrypted credential & SSH key vault
```

After completing a **Serial Console** or **PC Endpoints** diagnostic, REI automatically displays the `POST-DIAGNOSTIC` deck with two actions: **AI ANALYSIS** (Gemini API or offline heuristic fallback) and **REPORT NO AI**, both leading to `QRCodeView` to open the full mobile report on a smartphone.

#### Physical Controls & Keyboard Map

| Control / Key | Navigation (Hero / Menu) | Detail / Notice Views | QR View (`QRCodeView`) | Credential Entry (Wi-Fi / Console) |
|---|---|---|---|---|
| `JOY_LEFT` / `JOY_RIGHT` (`←` `→`) | Cycles cards in the circular deck | Changes page in `DetailCardView` / `SystemTelemetryView` or button in `ConfirmDialogView` | — | — |
| `JOY_UP` / `JOY_DOWN` (`↑` `↓`) | — | Vertical scroll in lists, notices, and long reports | — | — |
| `JOY_PRESS` / `KEY1` / `Enter` / `F1` | Selects card / triggers action | Confirms primary action or closes detail | Exits QR view | Validates and submits password / credential (empty `Enter` skips `enable`) |
| `KEY2` / `Tab` / `F2` | — | Refreshes telemetry (`on_refresh`) in `DetailCardView` | Toggles QR URL between **WIFI/NET** and **USB** (`10.0.0.1`) | Toggles password visibility (Hidden / Visible) |
| `KEY3` / `Esc` / `F3` | Returns to previous view (`POP_VIEW`) | Returns to previous view | Exits QR view | Cancels and returns to previous menu |
| `Backspace` / `Delete` | — | — | — | Deletes last typed character |
| `F4` or `Ctrl + Space` | Cycles physical keyboard layout (`LATAM → ES → US`) | Cycles layout (`LATAM → ES → US`) | Cycles layout | Cycles layout live (`LA` / `ES` / `US`) |

> **Strict critical-task lock:** `UpdateProgressView` swallows all hardware and keyboard input while `is_running = True` (APT/Git updates, HID injection, serial probing/collection, and USB mode changes), preventing mid-operation interruptions. On development machines without GPIO hardware, `USBKeyboardListener` reads `stdin` in `cbreak` mode when attached to an interactive TTY.

---

### Tool Breakdown

#### 1. Switches — Serial Console (`CiscoSerialPlugin` + `core/serial_console.py` + `plugins/switches/`)

Complete **strictly read-only** diagnostic module for managed switches connected over a serial console cable. Requires the Pi to be in **NORMAL USB MODE (Host)**; if the HID gadget is active, REI blocks the operation with a `HID MODE ACTIVE` notice.

The workflow operates in **three decoupled phases**:

1. **Phase 1 — Passive discovery & auto-baud (`core/serial_console.py`)**:
   - Scans `/dev/ttyUSB*` (USB→RJ45 cables prioritized by FTDI, CP210x, Cisco, Prolific, CH340 chipsets) and `/dev/ttyACM*` (direct Mini-B/Micro-B/USB-C consoles), explicitly asserting `DTR`/`RTS` lines to wake CDC-ACM UART bridges.
   - Probes configured baud rates (`9600 → 115200 → 38400` bps, `8-N-1`, or the manual profile's preferred order) sending only `\r` (and `Ctrl+Shift+6` + `\r` if a Cisco console is stuck in `Translating "..."`), never injecting commands or credentials.
   - Validates readable ASCII (`is_legible_ascii`), drains long MOTD banners, handles `Press RETURN to get started`, and declines factory setup wizards (`Initial Configuration Dialog [yes/no]`) with `no`.
   - Classifies the exact prompt state (`PRIV_EXEC`, `USER_EXEC`, `LOGIN_USERNAME`, `LOGIN_PASSWORD`, `PRESS_RETURN`, `INITIAL_CONFIG_DIALOG`, `UNKNOWN_PROMPT`) and passively fingerprints the vendor from banner, prompt, and USB descriptor.
2. **Phase 2 — On-demand interactive authentication (`ui/console_auth_view.py`)**:
   - If the switch requests a username, password, or `enable` secret, the worker returns without blocking the 30 FPS loop and opens `ConsoleCredentialView` for physical USB keyboard entry.
   - In `USER_EXEC` (`>`) mode, elevation to `#` probes `enable` first (timeout < 4 s); if a secret is required, the user can enter it or press empty **`Enter`** to continue in read-only user mode (`>`), automatically skipping `requires_privileged=True` commands.
   - Every entered credential is scrubbed from captured command output (`sanitize_credentials_from_text`) before storing reports or calling AI.
3. **Phase 3 — Safe active identification & Netmiko collection (`plugins/switches/`)**:
   - If vendor detection was inconclusive passively, REI runs harmless probes (`show version`, `show system-info`, `show system`, `display version`) and caches their output (`PREFETCHED`) so commands are not sent twice.
   - Runs the selected profile and category's read-only command set over `netmiko` serial transport, supporting `fallback_commands`, optional commands, and strict line/byte caps to protect the Zero 2 W's RAM on 9600 bps links.
   - Produces a structured **`switch_audit` v2** report, stores it in `REIWebServer`, and opens `POST-DIAGNOSTIC` (AI or report without AI → mobile QR).

**Available diagnostic categories (`SWITCH_MENU_CATEGORIES`):**

| Category (OLED Menu) | Key | Diagnostic Scope |
|---|---|---|
| `GENERAL ISSUES` | `GENERAL` | Identity, model, firmware, uptime, chassis (fans/temperature/PSU), CPU/RAM, PoE, port states, 10G uplinks, CRC/FCS errors, `err-disabled`, VLANs, STP, CDP/LLDP neighbors, and syslog |
| `VLANS & TRUNKS` | `VLANS_TRUNKS` | Active/suspended VLANs, 802.1Q trunk links, Native VLAN mismatch, local VLANs missing on trunks, dynamic DTP negotiation, VTP mode/revision, and VLAN logs |
| `MAC TABLE / SEC.` | `MAC_TABLE` | CAM/MAC table count and utilization, syslog MAC flapping, duplicate MACs across ports, access ports with multiple MACs (possible rogue mini-switch/hub), and Port-Security violations |
| `LOOPS & STP` | `STP` | Spanning Tree mode (PVST/RPVST/RSTP/MSTP), Root Bridge, recent topology changes (TCN), inconsistent ports (`PVID_Inc`/`Root_Inc`/`Loop_Inc`), BPDU Guard blocks, and Loop-Protect / Loopback Detection |
| `PORTS & LINKS` | `INTERFACES` | Frame errors (CRC/FCS/Align/Rcv), half-duplex links, Gigabit ports downgraded to 10/100M, `err-disabled`, EtherChannel/LACP/BAGG aggregation, SFP/SFP+ DOM/DDM optics, and CDP/LLDP neighbors |
| `POE & POWER` | `POE` | Total/used/remaining PoE budget (`WARN` ≥85%, `CRIT` ≥95%), active PoE ports, `faulty`/`power-deny`/`overload` states, PoE police `overdrawn` ports, PSU status, and `ILPOWER` events |
| `DHCP, ARP & L3` | `DHCP_L3` | L3/SVI management interfaces, `default-gateway`/routes, DHCP Snooping (enabled with no `trusted` ports = `CRIT`), DHCP Snooping & Dynamic ARP Inspection (DAI) drops, and ARP table |

> **Note on `CISCO SSH` and `SNMP SCANNER`:** both items appear under `SWITCHES` (`CiscoSSHPlugin` and `SNMPScanPlugin` in `core/plugins.py`), but in the current release they are **stubs** returning local demonstration data without opening network sockets. Their target libraries (`scrapli` and `pysnmp-lextudio`) are already declared in `requirements.txt`.

---

#### 2. PC Endpoints — HID Diagnostics (`WindowsHIDPlugin` & `LinuxHIDPlugin`)

Non-destructive workstation auditing system for Windows and Linux using REI's composite USB gadget (HID keyboard `/dev/hidg0` + USB network interface `usb0`).

**Technical workflow (Micro-Stager architecture):**

1. **Pre-flight readiness & race guard**: `DuckyInjector.check_ready()` verifies `/dev/hidg0` exists and checks `/sys/class/udc/*/state` (rejecting `not attached`). Before typing, REI captures `web_server.get_report_watermark()` so a stale or concurrent report cannot be mistaken for the active run.
2. **Compact micro-stager injection**:
   - **Windows (`Win + R`)**: types `powershell -w h -NoProfile -NonInteractive -ep bypass -EncodedCommand <UTF-16LE Base64>` executing `irm -useb http://10.0.0.1:8000/w/{CAT}|iex` (< 200 characters, fitting the Run dialog limit).
   - **Linux (`Ctrl + Alt + T`)**: types with a leading space (to avoid shell history) `(curl -s -m 5 http://10.0.0.1:8000/l/{CAT}||wget -qO- http://10.0.0.1:8000/l/{CAT})|sh >/dev/null 2>&1 & disown` and cleanly closes the terminal.
3. **Collection & local upload**: the full script fetched from REI's local web server runs read-only queries and uploads structured JSON via `POST /api/v1/endpoint/report` over the isolated `usb0` subnet (`timeout = 25 s`, automatically extended to `30 s` for `STABILITY / CRASH` and `DISK / STORAGE`).
4. **Post-diagnostic & mobile report**: upon receiving telemetry, REI offers `AI ANALYSIS` or `REPORT NO AI` and displays the QR code on screen.

**PC Endpoint diagnostic categories (`ENDPOINT_MENU_CATEGORIES`):**

| OLED Menu Label | URL Token | Windows Telemetry (PowerShell 5.1/7 / CIM / WMI) | Linux Telemetry (POSIX `sh` / `/sys` / `/proc`) |
|---|---|---|---|
| `GENERAL ANALYSIS` | `GENERAL` *(alias `COMPLETO`)* | Consolidated quick triage: hardware identity, CPU/RAM load, uptime, `C:` usage, 24h critical event count, OSI L7/L3/L2 stack, and antivirus product | Consolidated quick triage: hardware identity, CPU/RAM load, uptime, `/` disk usage, failed services count, and OSI L3/L2 stack |
| `NETWORK / CONN.` | `RED` | Hardware identity + full OSI L7–L1 stack: DNS & latency, HTTP `msftconnecttest` (captive portal), AD domain, TCP connections, TCP sockets `gw:53` & `1.1.1.1:443`, IP/mask/gateway/MTU, gateway & Internet (`8.8.8.8`) ping, `tracert` (4 hops), gateway ARP, `netsh wlan` (SSID/BSSID/signal/channel), link speed & state | Hardware identity + full OSI L7–L1 stack: `/etc/resolv.conf`, `getent ahosts`, HTTP `generate_204` (captive portal), `ss` established TCP, IP/gateway/MTU/RTT, gateway & Internet ping, `traceroute` (4 hops), `ip neigh`, Wi-Fi (`iwgetid`/`nmcli`), link speed, `carrier`, and `operstate` |
| `PERFORMANCE` | `RENDIMIENTO` | Real uptime (`LastBootUpTime`), CPU load/cores, RAM & `PageFile` usage, active power plan (`powercfg`), Top 5 CPU & RAM processes, and startup items (`Win32_StartupCommand`) | Uptime, `load average` (1/5/15 min), CPU/RAM/Swap (`free -m`), power profile/governor, Top 5 CPU & RAM processes, zombie (`Z`) / uninterruptible I/O (`D`) processes, OOM-killer, autostart, and `systemd-analyze` |
| `STABILITY / CRASH` | `ESTABILIDAD` | *Minidumps* (`C:\Windows\Minidump`), 7d `System` events (`Kernel-Power 41`, `BugCheck 1001`, shutdown `6008`), app crashes (`1000`/`1002`), devices with driver errors (`ConfigManagerErrorCode`), stopped automatic services, and pending reboot (`timeout 30 s`) | Failed `systemd` services (system/user), critical boot errors (`journalctl`/`dmesg`), *segfaults*/*coredumps* (`coredumpctl`), read-only (`ro`) mounts, and `/var/run/reboot-required` (`timeout 30 s`) |
| `HARDWARE / POWER` | `HARDWARE` | System, motherboard, BIOS, CPU (cores/threads/clock/load), RAM & DIMM slots, physical disks & **SMART** failure prediction (`MSStorageDriver_FailurePredictStatus`), logical volumes & % free, GPU (driver/VRAM/resolution), and battery | DMI (vendor/model/board/BIOS), CPU (cores/MHz/load/`thermal_zone0` temp), RAM (`free`), physical disks (`lsblk` type/bus/rotational), partitions (`df -h`), GPU (`lspci`), and battery (`BAT0`/`BAT1`) |
| `DISK / STORAGE` | `ALMACENAMIENTO` | Logical volumes (% used/free), largest profile & temp folders (time-bounded for HDDs), Recycle Bin, recent disk/NTFS errors (`Get-WinEvent`), and BitLocker status when elevated (`timeout 30 s`) | Partition usage (`df -TP`) and **inodes** (`df -iP`), heavy directories under `$HOME`, `/var/log`, `/tmp`, `/var/cache`, deleted-but-open files (`lsof +L1`), `ro` mounts, and kernel FS/I/O errors (`timeout 30 s`) |
| `PERIPHERALS` | `PERIFERICOS` | `Spooler` service state, configured printers (port/IP, `Offline`/`Error`), queued jobs (`Win32_PrintJob`), USB devices & PnP errors, audio, cameras, and monitors | `cups`/`cupsd` state, printers & queues (`lpstat -p -d -v -o`), USB devices (`lsusb`) & kernel USB errors, audio (`pactl`/ALSA), cameras (`/sys/class/video4linux`), and active displays (`/sys/class/drm`) |
| `DOMAIN & SESSION` | `DOMINIO` | User/profile (temporary `TEMP` profile detection), AD & Entra ID join (`dsregcmd /status`, SSO/PRT), NTP clock (`w32tm`), mapped network drives (UNC), sanitized proxy, VPN profiles, and expired / < 30d personal certificates | User/groups, `realm`/`sssd`/`winbind` integration, Kerberos status (`klist`), NTP clock (`timedatectl`/`chronyc`), SMB/NFS/SSHFS mounts, sanitized proxy env vars, and VPN links (`nmcli`/`tun*`/`wg*`) |
| `MALWARE / SEC.` | `MALWARE` | DFIR triage: Antivirus (`SecurityCenter2`), Firewall (`HNetCfg.FwPolicy2`), processes running from `AppData\Local\Temp` or `Users\Public`, masquerading (`svchost`/`lsass`/`explorer`/`services` outside `System32`), persistence (`HKCU`/`HKLM` `Run` & `Startup`), outbound connections to C2 ports (`4444, 1337, 6667, 8888, 9001, 31337`), listening ports, `hosts` hijacking, recent executables/scripts (< 7d) in `%TEMP%`, and `threat_score` (`LOW`/`MEDIUM`/`HIGH`/`CRITICAL`) | DFIR triage: ClamAV/`rkhunter`, Firewall (`ufw`/`iptables`), MAC module (`AppArmor`/`SELinux`), processes in `/tmp`, `/dev/shm`, `/var/tmp` or deleted in-memory binaries (`(deleted)`), persistence (`crontab` & `systemctl --user`), TCP sockets to C2 ports (`4444, 1337, 6667, 8888, 9001, 31337`), listening ports (`ss -tulpn`), `/etc/hosts` tampering, recent executables (< 7d) in `/tmp` & `/dev/shm`, and `threat_score` |

---

#### 3. System, Network & Power Utilities (`core/plugins.py`, `core/wifi.py`, `core/pisugar.py`)

Standalone operational utilities accessible under `UTILITIES`:

- **Network Link (`NETWORK LINK`)**:
  - **View IP Address (`IPAddressPlugin`)**: detects the primary outbound IPv4 without sending traffic, enumerates interfaces from `ip -4 -o addr` and `/sys/class/net` prioritizing `wlan0`, `eth0`, and `usb0`, and renders structured pages in `DetailCardView`.
  - **Scan Wi-Fi (`WiFiScanPlugin` + `core/wifi.py`)**: scans 2.4/5 GHz networks via `nmcli` (`LC_ALL=C` for deterministic output) with `iwlist` fallback, deduplicates SSIDs, displays state badges (`*` active, `[S]` saved, `[L]` secured, `[O]` open), detects `802.1X / Enterprise` networks (showing an unsupported notice on OLED), and opens `WiFiPasswordView` for physical USB keyboard password entry with pre-validation (WPA/WPA2/WPA3 PSK 8–63 chars or 64 hex; WEP 5/13 ASCII or 10/26 hex). Passwords never appear on the OLED or in sanitized error logs (`WiFiErrorCode`), though `nmcli` CLI arguments are visible in `ps` while connecting.
  - **Saved Networks (`WiFiSavedListPlugin`)**: lists saved `NetworkManager` / `wpa_cli` profiles cross-referenced with nearby SSIDs, allowing connect, password change, disconnect (`WiFiDisconnectPlugin`), or forget (`WiFiForgetPlugin`).
  - **Reusable Virtual Keyboard (`ui/keyboard_view.py`)**: the repo also retains `VirtualKeyboardInputView` (alias `KeyboardInputView`), a 4x10 matrix with `abc`, `ABC`, `123`, and `SYM` layers operated purely via joystick, available as a UI component even though the active Wi-Fi flow uses `WiFiPasswordView` with a physical USB keyboard.
- **Battery Status (`BatteryStatusPlugin` + `core/pisugar.py` + `BatteryTelemetryView`)**:
  - Queries PiSugar 3 telemetry through a 4-tier cascade: (1) `pisugar-server` daemon via UNIX socket (`/tmp/pisugar-server.sock`, `/run/pisugar-server.sock`, `/var/run/pisugar-server.sock`) or TCP `127.0.0.1:8421`, (2) direct I2C register reads on bus 1 address `0x57` via `smbus2`/`smbus`, (3) `/sys/class/power_supply/`, (4) calibrated simulation.
  - Displays a graphical charge bar, bold percentage, state (`CHG`, `FULL`, `EXT`, `BAT`, `LOW`), voltage, and current/power; triggers a warning when charge drops to ≤15% while discharging.
- **System Status (`SystemStatusPlugin` + `SystemTelemetryView`)**:
  - 2-page view (`LEFT`/`RIGHT`): Page 0 shows 3 meter bars (`TEMP`, `RAM`, `CPU`) and Page 1 shows key values (`RAM` used/total from `/proc/meminfo`, `Uptime` from `/proc/uptime`, and `Kernel` version). Triggers a warning when CPU temperature ≥ 75 °C or RAM ≥ 90%.
- **Updates (`UPDATES`)**:
  - **Update System (`SystemUpdatePlugin`)**: verifies connectivity and runs non-interactive (`DEBIAN_FRONTEND=noninteractive`) `dpkg --configure -a`, `apt-get --fix-broken install`, `apt-get update`, `apt-get dist-upgrade --no-install-recommends`, and `apt-get autoremove` inside a locked `UpdateProgressView`.
  - **Update REI (`AppUpdatePlugin`)**: configures `git safe.directory`, runs `git fetch --all --prune`, compares `HEAD` against `origin/<current_branch>`, and applies `git pull --ff-only`, displaying the updated commit hash.
- **Power (`POWER`)**:
  - **Power Off (`PoweroffPlugin`)** and **Reboot (`RebootPlugin`)**: guarded by `ConfirmDialogView` (safe initial focus on `NO`), flush disks with `os.sync()`, and invoke `systemctl poweroff/reboot` (with fallbacks to `poweroff`/`reboot`/`shutdown`).

---

#### 4. Vault & Reserved Stub Plugins

For full transparency regarding the current release scope, the following plugins are registered in `main.py` as **stubs** (they simulate a brief delay and return static sample metrics without touching hardware or network sockets):

| Plugin (`core/plugins.py`) | ID | OLED Menu Presence | Current Status |
|---|---|---|---|
| `CiscoSSHPlugin` | `diag_cisco_ssh` | `SWITCHES → CISCO SSH` | Stub (`scrapli` library reserved in `requirements.txt`) |
| `SNMPScanPlugin` | `diag_snmp_scan` | `SWITCHES → SNMP SCANNER` | Stub (`pysnmp-lextudio` library reserved in `requirements.txt`) |
| `VaultPlugin` | `diag_vault` | `VAULT` | Stub (displays static AES-GCM-256 / ATECC608 summary) |
| `WindowsRNDISPlugin` | `diag_win_rndis` | Registered, not linked in menu | Stub (superseded in active workflow by `WindowsHIDPlugin`) |
| `LinuxSSHPlugin` | `diag_linux_ssh` | Registered, not linked in menu | Stub (superseded in active workflow by `LinuxHIDPlugin`) |

---

<div align="center">

## Support Scope

</div>

### Module Support Matrix

| Subsystem / Capability | Status | Real Implementation | Scope Notes |
|---|---|---|---|
| SH1106 OLED Interface (30 FPS, 45 sprites / 79 names, unified theme) | **Production** | `ui/display.py`, `ui/theme.py`, `ui/icons.py`, `splash.py` | Primary SPI0 (`DC=24`, `RST=25`, `rotate=2`), I2C `0x3C` fallback, and virtual framebuffer |
| GPIO Controls + USB Keyboard (`evdev`) + `stdin` | **Production** | `ui/input_handler.py`, `ui/keyboard_layouts.py` | Auto hot-plug; physical `LATAM`, `ES`, and `US` layouts with AltGr and dead keys |
| Serial Console Switch Diagnostics | **Production** | `core/serial_console.py`, `core/plugins.py`, `plugins/switches/` | Read-only via `pyserial` + `netmiko`; 6 profiles and 7 categories; requires Normal USB Mode |
| PC Endpoint USB HID Diagnostics | **Production** | `core/ducky.py`, `plugins/endpoints/` (`base.py`, `hid_windows.py`, `hid_linux.py`, `*_probes.py`) | Windows PowerShell 5.1/7 & Linux POSIX `sh`; 9 categories; `ES` and `US` HID layouts; requires HID Mode |
| USB OTG Profile Switching & `usb0` Isolation | **Production** | `core/usb_modes.py` | `MODO_NORMAL`, `MODO_TECLADO_HID_LINUX` (ECM+HID), `MODO_TECLADO_HID_WIN` (RNDIS+HID); powers off after applying |
| Wi-Fi & Local IP Management | **Production** | `core/wifi.py`, `ui/wifi_password_view.py` | `nmcli` / `iwlist` / `wpa_cli`; supports Open, WEP, and WPA/WPA2/WPA3-PSK; **802.1X Enterprise unsupported** |
| Battery (PiSugar 3) & System Telemetry | **Production** | `core/pisugar.py`, `core/plugins.py` | Socket/TCP `8421` → I2C `0x57` → `sysfs` → simulation cascade |
| Mobile Web Portal, REST API & QR Codes | **Production** | `core/web_server.py`, `core/report_renderer.py` | FastAPI + Uvicorn (single-threaded `http.server` fallback); reports stored **in RAM only** |
| AI Analysis (Google Gemini + Local Heuristic) | **Production** | `core/gemini_analyzer.py` | Default model `gemini-3.5-flash` (`google-genai` SDK + `v1beta` REST) + offline heuristic engine |
| APT / Git Updates & Power Control | **Production** | `core/plugins.py` | Non-interactive with UI lock and safe confirmation dialogs |
| Cisco SSH / SNMP Scanner / Vault | **Stub** | `core/plugins.py` | Active menu entries and views; network/HSM implementation pending |

---

### Serial Console Switch Support Matrix

All profiles registered in `DEFAULT_SWITCH_REGISTRY` support all **7 canonical categories** (`GENERAL`, `VLANS_TRUNKS`, `MAC_TABLE`, `STP`, `INTERFACES`, `POE`, `DHCP_L3`), differing by their structured parsing depth (`support_level`):

| Profile (OLED Menu) | `vendor_id` | Netmiko Driver | Preferred Baud Rates | CLI Paging | Support Level | Covered Families / Models |
|---|---|---|---|---|---|---|
| `CISCO IOS / XE` | `cisco_ios` | `cisco_ios_serial` | `9600`, `115200`, `38400` | `terminal length 0`, `terminal width 0` | **`full`** (dedicated parsers in `cisco_parsers.py` for all 7 categories) | Cisco Catalyst IOS 12.2 / 15.x and IOS-XE (validated on Catalyst 2960-S PoE 10G) |
| `TP-LINK` | `tplink_jetstream` | `tplink_jetstream_serial` | `38400`, `115200`, `9600` | `no clipaging` | **`partial`** (dedicated parsers + full CLI excerpt for HTML & AI) | TP-Link JetStream / Omada (`TL-SG*`, `TL-SX*`) |
| `HPE ARUBA-CX` | `aruba_cx` | `aruba_aoscx_serial` | `115200`, `9600`, `38400` | `no page` | **`partial`** (dedicated parsers + full CLI excerpt for HTML & AI) | HPE ArubaOS-CX (6000, 6100, 6200, 6300, 6400, 8320, 8360 series) |
| `HPE ARUBA-OS` | `hp_procurve` | `hp_procurve_serial` | `9600`, `115200`, `38400` | `no page` | **`partial`** (dedicated parsers + full CLI excerpt for HTML & AI) | HPE ArubaOS-Switch / HP ProCurve (2530, 2540, 2920, 2930F/M, 3810M, 5400R series) |
| `HPE COMWARE` | `hpe_comware` | `hp_comware_serial` | `9600`, `115200`, `38400` | `screen-length disable` / `screen-length 0 temporary` | **`partial`** (dedicated parsers + full CLI excerpt for HTML & AI) | HPE FlexNetwork / Comware v5 & v7 / H3C (1950, 5130, 5510, 5700, 5900 series) |
| `GENERIC` | `generic` | `generic_termserver_serial` | `9600`, `115200`, `38400` | `terminal length 0` | **`fallback`** (safe multi-syntax commands + CLI capture for HTML & AI) | Any unrecognized CLI switch (includes passive banner detection for MikroTik, Huawei, Samsung, and Juniper in `serial_console.py`) |

> **What do the support levels mean?**
> - **`full`**: dedicated deep parsers for every sub-section across all 7 categories (including Native VLAN mismatch, CAM/MAC flapping, STP TCNs, EtherChannel/LACP, SFP DOM/DDM optics, PoE police, DHCP Snooping, and DAI).
> - **`partial`**: executes vendor-native commands, extracts structured metrics and automated findings, and attaches up to 5000 characters of `raw_commands` to the Gemini prompt and HTML report.
> - **`fallback`**: attempts safe equivalent read-only command chains (`show ...` / `display ...`) and passes the captured output to the mobile HTML viewer and AI analyzer.

---

### Known Limitations & Operational Requirements

1. **USB OTG exclusivity**: on Raspberry Pi Zero 2 W, you cannot simultaneously use a USB keyboard / serial console cable (Host) and HID injection / `usb0` networking (Gadget). Switching via `UTILITIES → USB MODE` is mandatory (REI writes the new `dr_mode` and safely powers off for a clean cold boot).
2. **Web report persistence**: `REIWebServer` keeps reports **in RAM only** (`self._reports`); restarting `rei.service` clears reports from earlier sessions.
3. **Gemini API Key configuration**: `main.py` reads `config/settings.json` and explicitly passes `gemini.api_key` to `GeminiDiagnosticAnalyzer`. Setting only the `GEMINI_API_KEY` environment variable will **not** authenticate when running `main.py`; place the key in `config/settings.json`.
4. **Enterprise 802.1X Wi-Fi**: the Wi-Fi manager detects `802.1X / EAP / Enterprise` networks and blocks simple PSK connection attempts with an `802.1X NETWORK` notice.
5. **PC Endpoint execution requirements**: the target Windows/Linux user session must be unlocked on the desktop to receive the initial hotkey (`Win+R` or `Ctrl+Alt+T`), and the endpoint must accept the USB network interface (`RNDIS` on Windows or `CDC ECM` on Linux) to download the script and POST JSON back to `http://10.0.0.1:8000`.

---

### USB Interface Switching: Composite Gadget (Host, HID + RNDIS, and HID + ECM)

The Raspberry Pi Zero 2 W's single USB OTG port is managed by `core/usb_modes.py` using `dwc2`, `libcomposite`, and `configfs`. Every switch updates `/boot/firmware/config.txt` (in the unfiltered region), regenerates `/usr/local/bin/usb_gadget.sh`, updates `usb_gadget.service`, flushes disks (`os.sync()`), and automatically powers off the Pi (`execute_system_poweroff()`) so the new `dr_mode` and USB descriptors enumerate cleanly on the next boot.

Profiles available under `UTILITIES → USB MODE`:

| Profile (`USBMode`) | Menu Option | `dr_mode` | ConfigFS Functions | Primary Use |
|---|---|---|---|---|
| `MODO_NORMAL` | `NORMAL USB MODE` | `host` | None (`usb_gadget.service` disabled and ConfigFS cleared) | Connecting serial console cables (`/dev/ttyUSB*`, `/dev/ttyACM*`), physical USB keyboards, or USB hubs |
| `MODO_TECLADO_HID_LINUX` | `HID KEYBOARD LINUX` | `peripheral` | `functions/ecm.usb0` (CDC ECM Ethernet, `02:11:22:33:44:55/56`) + `functions/hid.usb0` (`/dev/hidg0`) | HID diagnostics on Linux / macOS endpoints |
| `MODO_TECLADO_HID_WIN` | `HID KEYBOARD WIN` | `peripheral` | `functions/rndis.usb0` (bound first on Interfaces 0–1 with **MS OS 1.0 `MSFT100`** / `RNDIS` / `5162001` descriptors) + `functions/hid.usb0` (Interface 2) | HID diagnostics on Windows endpoints with automatic `usbccgp` composite driver binding (`IAD 0xEF/0x02/0x01`) |

#### Gadget Network Isolation (`usb0` & `dnsmasq`)

To ensure plugging REI into a workstation never disrupts the target's Internet access or overrides the Pi's `wlan0` default route, `USBModeManager.setup_network_isolation()` and `install.sh` apply three rules:

1. **NetworkManager (`/etc/NetworkManager/conf.d/99-rei-usb.conf`)**: sets `unmanaged-devices=interface-name:usb*;interface-name:rndis*;interface-name:ecm*`.
2. **dhcpcd (`/etc/dhcpcd.conf`)**: appends `denyinterfaces usb* rndis* ecm*`.
3. **dnsmasq (`/etc/dnsmasq.d/rei-usb.conf`)**: serves DHCP exclusively on `usb0` (`10.0.0.2–10.0.0.10/24`, excluding `wlan0` and `eth0`, with `port=0` to disable DNS) and sends **empty `dhcp-option=3`** and **empty `dhcp-option=6`** so the endpoint never adopts the Pi as default gateway or DNS server.
4. **Automatic subnet collision avoidance**: if `wlan0` already uses `10.0.0.0/24`, the gadget script automatically switches `usb0` to **`172.20.0.1/24`** (`172.20.0.2–172.20.0.10`).

---

### USB HID Engine (`core/ducky.py`) — Keymaps, Dead Keys & DuckyScript

`DuckyInjector` writes **8-byte** USB HID reports (`[modifier, 0, keycode, 0, 0, 0, 0, 0]` followed by `\x00 * 8` release) directly to `/dev/hidg0` in non-blocking mode (`O_NONBLOCK` + `select.select` with a `1.5 s` timeout to prevent kernel hangs) and a **`15 ms`** atomic inter-key delay (`polling_delay_s = 0.015`).

- **Supported injection layouts**: `es` (ISO Spanish with Shift, `AltGr 0x40`, ISO 102 key `0x64` for `<`/`>`, and automatic **dead key** resolution for `` ` ``, `´`, `^`, `¨`, `~` by following with `space`) and `us` (standard ANSI).
- **`execute_script()` interpreter**: supports standard DuckyScript files with the following commands:

| Command | Argument | Description |
|---|---|---|
| `STRING` | text | Types the string character by character using the active layout (`es` or `us`) |
| `DELAY` | milliseconds | Pauses execution for the given duration |
| `REM` | comment | Ignored comment line |
| `GUI` / `WIN` / `SUPER` + key | key | Super/Windows key combination (e.g. `GUI r`) |
| `CTRL` / `ALT` / `SHIFT` + key | key | Single or multi-modifier key combination (e.g. `CTRL ALT t`) |
| `ENTER` / `ESC` / `TAB` / `SPACE` | — | Individual control keys |
| `UP` / `DOWN` / `LEFT` / `RIGHT` | — | Arrow keys |
| `BACKSPACE` / `DELETE` / `HOME` / `END` / `PGUP` / `PGDN` / `F1`–`F12` | — | Editing and function keys |

---

### Telemetry Server, Mobile HTML Portal & AI Analysis

#### 1. HTTP / FastAPI Server (`core/web_server.py`)

Starts in a daemon thread on `0.0.0.0:8000` when `main.py` launches, using **FastAPI + Uvicorn** (with an automatic stdlib `http.server` fallback when FastAPI is unavailable; the fallback exposes the same routes single-threaded).

| Method | Route | Purpose |
|---|---|---|
| `GET` | `/health` | Service health check (`JSON`) |
| `GET` | `/w/{category}` (plus `/w`, `/api/v1/payload/windows/...`, `/api/v1/script/windows/...`) | Serves the Windows PowerShell diagnostic script for the requested category |
| `GET` | `/l/{category}` (plus `/l`, `/api/v1/payload/linux/...`, `/api/v1/script/linux/...`) | Serves the Linux POSIX `sh` diagnostic script for the requested category |
| `POST` | `/api/v1/endpoint/report` | Receives endpoint JSON telemetry, assigns an 8-hex `report_id`, and unblocks `wait_for_report()` |
| `GET` | `/api/v1/report/{report_id}` | Returns the full structured report as `JSON` (accepts `latest`) |
| `GET` | `/` and `/reports` | Mobile HTML index of all reports stored in the current session |
| `GET` | `/r/{report_id}` and `/report/{report_id}` | Full mobile HTML technical report with inline SVG icons, light/dark toggle, and print styles |

#### 2. Mobile Portal & QR Delivery (`core/report_renderer.py` & `QRCodeView`)

- **100% self-contained (no CDN or external assets)**: all CSS, JavaScript, and SVG icons are embedded inside `core/report_renderer.py`, working offline on isolated corporate networks or direct USB links.
- **Smart QR URL resolution**: `get_qr_url()` detects the active IPv4 on `wlan0` (falling back to `eth0`) so technicians can scan from a phone on the same LAN; without an external network it falls back to `http://10.0.0.1:8000/r/<id>` (`USB`). When both exist, `KEY2` toggles live between `WIFI`/`NET` and `USB`.

#### 3. AI Diagnostic Analyzer (`core/gemini_analyzer.py`)

- **Default model**: `gemini-3.5-flash` (configurable in `config/settings.json`).
- **Invocation strategy**: tries the official `google-genai` SDK first and falls back to direct `generativelanguage.googleapis.com/v1beta` REST calls enforcing `responseMimeType: "application/json"` and `thinkingConfig: {"thinkingBudget": 0}` on Gemini 2.5/3.x models (preventing token exhaustion and timeouts).
- **Specialized prompts**: uses distinct, strict prompts for **PC Endpoints** (Top-Down OSI L7→L1 analysis, hardware/SMART/thermal auditing, and DFIR malware triage) and **Network Switches** (chassis, PoE, Layer 1/2, VLANs/trunks, MAC table, STP, LACP, SFP DOM optics, DHCP Snooping/DAI, and vendor-appropriate CLI commands).
- **Automatic local heuristic fallback**: if `api_key` is missing, there is no Internet access, the request times out, or an HTTP error (`400`/`403`/`404`/`429`/`5xx`) occurs, REI generates a local structured verdict with the exact same schema (`summary`, `overall_status`, `root_causes`, `action_plan`) using deterministic network, hardware, security, and switching rules.

---

<div align="center">

## Installation

</div>

### Clone the Repository

```bash
git clone https://github.com/whoamijas0n/rei.git
cd rei
```

---

<div align="center">

## Installation — `install.sh`
### Autonomous Deployment on Raspberry Pi OS Lite (Systemd)

</div>

### Overview

`install.sh` automates the entire deployment of REI on **32-bit Raspberry Pi OS Lite**. It detects the repository root dynamically, installs system and Python dependencies into an isolated virtual environment (`.venv`), configures hardware buses in `config.txt`, sets up USB gadget network isolation, and registers three `systemd` units (`usb_gadget.service`, `rei-splash.service`, and `rei.service`).

Run with root privileges:

```bash
# Centered interactive menu
sudo ./install.sh

# Direct non-interactive installation
sudo ./install.sh --install

# Full uninstallation and OS rollback
sudo ./install.sh --uninstall

# CLI help
./install.sh --help
```

---

### `install.sh` Options

| Option / Flag | Description |
|---|---|
| **`[1]` / `--install` / `-i`** | Runs all 5 installation phases, creates `.venv`, and enables autostart services |
| **`[2]` / `--uninstall` / `--revert` / `-u` / `-r`** | Stops and removes services, gadget scripts, network rules, `config.txt` lines, and `.venv` |
| **`[3]`** | Exits the interactive menu without making changes |
| **`--help` / `-h`** | Displays the command-line options summary |

---

### Installation Flow (5 Phases)

#### Step 1/5 — Environment Validation & Persistent Storage

Verifies `main.py` exists in the repository directory and creates `/data` (`chmod 755`) as the persistent partition mountpoint for read-only OverlayFS root deployments.

---

#### Step 2/5 — Operating System Dependencies (APT)

Updates package indexes and installs base packages needed for ARMv7 wheel builds, 1-bit graphics, GPIO/SPI/I2C, USB keyboards, isolated DHCP, and wireless management:

```text
python3  python3-pip  python3-dev  python3-venv  python3-setuptools  python3-wheel
build-essential  libjpeg-dev  zlib1g-dev  libfreetype6-dev  liblcms2-dev
libopenjp2-7  libtiff-tools
i2c-tools  python3-smbus  python3-gpiozero  python3-rpi.gpio  python3-spidev
git  curl  python3-evdev  dnsmasq  smartmontools
wireless-tools  iw  wpasupplicant
```

---

#### Step 3/5 — Hardware (SPI / I2C / USB OTG), Network Isolation & Quiet Boot

1. **Kernel modules (`/etc/modules`)**: loads and persists `i2c-dev`, `spi-bcm2835`, `spidev`, `dwc2`, and `libcomposite`.
2. **Firmware (`/boot/firmware/config.txt` or `/boot/config.txt`)**: uses `config_txt_edit` to remove duplicates from any section and insert into the **unfiltered region** (before the first `[section]` header):
   ```ini
   dtparam=spi=on
   dtparam=i2c_arm=on
   dtoverlay=dwc2,dr_mode=peripheral
   ```
3. **USB network isolation**: creates `/etc/NetworkManager/conf.d/99-rei-usb.conf`, adds `denyinterfaces usb* rndis* ecm*` to `/etc/dhcpcd.conf` (if present), and creates `/etc/dnsmasq.d/rei-usb.conf` enabling `dnsmasq` exclusively for `usb0`.
4. **Initial composite gadget**: installs `/usr/local/bin/usb_gadget.sh` (`chmod 755`, 63-byte HID keyboard report descriptor + RNDIS function with MS OS 1.0 `os_desc`) and enables `/etc/systemd/system/usb_gadget.service` (`Type=oneshot`, `WantedBy=sysinit.target`).
5. **Quiet boot (`cmdline.txt`)**: appends `quiet logo.nologo console=tty3 loglevel=3 vt.global_cursor_default=0` to eliminate console noise at startup.

---

#### Step 4/5 — Python Virtual Environment (`.venv`) & `requirements.txt`

Creates `.venv` at the repo root with `--system-site-packages` (falling back to a standard `venv` or global pip install if `venv` is unavailable) and installs `requirements.txt`:

| Library (`requirements.txt`) | Role in REI | Usage Status |
|---|---|---|
| `luma.oled>=3.13.0`, `Pillow>=10.2.0` | SH1106 driver (SPI/I2C) and 1-bit graphics engine | Active |
| `gpiozero>=2.0.1`, `evdev>=1.7.0` | HAT GPIO interrupts and physical USB keyboard input | Active |
| `pyserial>=3.5`, `netmiko>=4.3.0` | Serial discovery/probing and switch CLI collection | Active |
| `fastapi>=0.110.0`, `uvicorn>=0.28.0`, `pydantic>=2.6.4` | Local telemetry web server and mobile portal | Active (`http.server` fallback) |
| `qrcode[pil]>=7.4.2` | 1-bit QR code rendering on OLED | Active |
| `google-genai>=0.1.1`, `requests>=2.31.0` | Google Gemini analysis (SDK & REST fallback) | Active |
| `smbus2>=0.4.3` | Direct I2C register reads for PiSugar 3 (`0x57`) | Active |
| `scrapli>=2024.1.30`, `pysnmp-lextudio>=6.1.2`, `pypsrp>=0.8.1`, `cryptography>=42.0.5` | Reserved for future SSH, SNMP, Windows remoting, and encrypted vault modules | Reserved (unused at runtime) |

> **Important:** both `rei.service` and `rei-splash.service` run the **`.venv`** Python interpreter, not system Python. After changing `requirements.txt`, reinstall dependencies into `.venv`.

---

#### Step 5/5 — Systemd Services (`rei-splash.service` & `rei.service`)

| Unit / Binary | Path | Purpose |
|---|---|---|
| `rei-splash.service` | `/etc/systemd/system/rei-splash.service` | Early `Type=oneshot` unit (`Before=basic.target rei.service`), draws persistent `REI` logo on the OLED |
| `rei-splash` | `/usr/local/bin/rei-splash` | Executable wrapper invoking `.venv/bin/python3 splash.py` |
| `rei.service` | `/etc/systemd/system/rei.service` | `Type=simple`, `User=root`, `Restart=always` (`RestartSec=3`), runs `.venv/bin/python3 main.py` |

---

### Uninstallation / Rollback (`--uninstall`)

Uninstallation symmetrically reverts everything installed by `install.sh` while preserving source code and system APT packages:

| Component | Action in `do_uninstall()` |
|---|---|
| `rei.service`, `rei-splash.service`, `usb_gadget.service` | Stopped, disabled, and removed from `/etc/systemd/system/` |
| `/usr/local/bin/rei-splash` & `/usr/local/bin/usb_gadget.sh` | Removed |
| `/etc/NetworkManager/conf.d/99-rei-usb.conf` | Removed + NetworkManager reloaded |
| `/etc/dnsmasq.d/rei-usb.conf` | Removed + `dnsmasq` restarted |
| `/etc/dhcpcd.conf` | `denyinterfaces usb* rndis* ecm*` line removed |
| `/boot/firmware/config.txt` (or `/boot/config.txt`) | `dtparam=spi=on`, `dtparam=i2c_arm=on`, `dtoverlay=dwc2,dr_mode=peripheral` lines removed |
| `.venv/` | Removed with `rm -rf` |
| APT packages & source code | **Preserved** (by design) |

---

### First Boot After Installation

> **Reboot required:** Raspberry Pi firmware only reads `config.txt` at power-on. Without rebooting, `/dev/spidev0.0` (OLED & splash), `/dev/i2c-1` (PiSugar 3), and `/dev/hidg0` (HID gadget) will not exist.

```bash
sudo reboot
```

Automated boot sequence after reboot:

```text
Power On → Firmware applies config.txt (SPI0 / I2C1 / dwc2)
→ usb_gadget.service (initializes ConfigFS / usb0 / hidg0 when in HID mode)
→ rei-splash.service (displays static "REI" logo on SH1106 with persist=True)
→ rei.service (starts main.py at 30 FPS + FastAPI server on :8000)
```

Useful runtime commands on the Pi:

```bash
sudo systemctl status rei.service
sudo systemctl restart rei.service
sudo journalctl -u rei.service -f
```

---

### Configuration (`config/settings.json`)

`config/settings.json` is gitignored. Before running with a Gemini API key or custom parameters, copy the provided template:

```bash
cp config/settings.example.json config/settings.json
```

Structure and defaults in `config/settings.example.json`:

| Section | Key | Default Value | Description |
|---|---|---|---|
| `gemini` | `api_key` | `""` | Google Gemini API key. **Must be set here** when running `main.py` (empty activates local heuristic fallback) |
| `gemini` | `model` | `"gemini-3.5-flash"` | LLM model used by `GeminiDiagnosticAnalyzer` |
| `gemini` | `timeout_seconds` | `10` | HTTP request timeout for Gemini calls |
| `server` | `host` / `port` | `"0.0.0.0"` / `8000` | Listen address and port for `REIWebServer` |
| `server` | `report_base_url` | `"http://10.0.0.1:8000"` | Base URL used by HID scripts to fetch payloads and POST reports over `usb0` |
| `server` | `qr_preferred_interface` | `"wlan0"` | Priority interface for mobile QR links (`eth0` → `usb0` fallback) |
| `hid` | `device` / `default_layout` / `polling_delay_s` / `timeout_seconds` | `"/dev/hidg0"` / `"es"` / `0.015` / `30` | HID subsystem configuration reference in `settings.example.json` |
| `display` | `width` / `height` / `rotate` / `target_fps` | `128` / `64` / `2` / `30` | SH1106 panel geometry and orientation |
| `usb` | `gadget_script` / `gadget_service` / `default_mode` | `"/usr/local/bin/usb_gadget.sh"` / `"usb_gadget.service"` / `"MODO_NORMAL"` | USB mode manager configuration reference |
| `input` | `keyboard_layout` | `"auto"` | Physical USB keyboard layout: `"auto"`, `"latam"`, `"es"`, or `"us"` (priority: `settings.json` → `REI_KEYBOARD_LAYOUT` → `/etc/default/keyboard` → `/etc/vconsole.conf` → `us`) |

---

### Local Development, Simulation (Dry-Run), Testing & Deployment

#### 1. Safe Simulation Mode (Dry-Run)

> **Warning:** on any machine other than the dedicated Raspberry Pi, **always** run with `REI_DRY_RUN=1`; otherwise update and power plugins will run real `apt-get`, `git pull`, `reboot`, or `poweroff` commands on the host.

```bash
REI_DRY_RUN=1 python3 main.py
```

Supported simulation environment variables:

| Environment Variable | Effect |
|---|---|
| `REI_DRY_RUN=1` | Master switch: mocks HID injection, USB modes, poweroff/reboot, APT/Git updates, serial console, and Wi-Fi |
| `REI_MOCK_POWER=1` | Mocks `poweroff` and `reboot` without shutting down the host |
| `REI_MOCK_WIFI=1` | Mocks Wi-Fi scanning, saved profiles, connections, and interface IPs |
| `REI_MOCK_UPDATES=1` | Mocks APT and Git updates with animated progress |
| `REI_MOCK_SERIAL=1` | Mocks serial port discovery, probing, and switch parsers |
| `REI_MOCK_SERIAL_SCENARIO=<scenario>` | Selects simulated serial scenario: `cisco_priv` (default), `cisco_user`, `cisco_login`, `cisco_password_only`, `cisco_minib`, `tplink_login`, `hpe_aruba`, `hpe_cx`, `hpe_comware`, `no_port`, `no_response` |
| `REI_KEYBOARD_LAYOUT=<layout>` | Forces physical keyboard layout (`latam`, `es`, `us`) when `settings.json` is set to `"auto"` |

#### 2. Unit Test Suite

The repository includes **64 unit tests** across 4 modules under `tests/`:

```bash
# Run the full suite from the repository root
python3 -m unittest discover -s tests -v

# On the Raspberry Pi using the service virtual environment
cd ~/rei && .venv/bin/python -m unittest discover -s tests -v
```

| Test Module | Coverage |
|---|---|
| `tests/test_serial_console.py` | ANSI stripping, anti-garbage ASCII validation, prompt classification, auto-baud, `Translating "..."` recovery, long MOTD banners, and dry-run mock scenarios |
| `tests/test_switch_cisco.py` | `ISwitchProfile` base contract, `FindingsCollector`, `switch_audit` v2 schema, truncation/fallbacks, credential scrubbing, Cisco IOS parsers (7 categories), TP-Link/Generic multi-vendor fallbacks, and switch/endpoint category normalization guards |
| `tests/test_switch_flow.py` | End-to-end serial console flow, `ConsoleCredentialView`, optional `enable` elevation, Gemini/heuristic analysis, mobile HTML rendering, and `SWITCHES` menu hierarchy |
| `tests/test_ui_system.py` | `ui/theme.py` pixel layout, 20x20 icon sprites, unified OLED views, differential `ScreenManager`, `QRCodeView`, `ConfirmDialogView`, `UpdateProgressView`, Wi-Fi password/virtual keyboard views, system/battery telemetry, and full-menu OLED pixel-width regression guards |

> `tests/test_switch_flow.py` and `tests/test_ui_system.py` require `Pillow`; rendering a real QR bitmap in `QRCodeView` additionally requires `qrcode[pil]`.

#### 3. Remote Deployment from Workstation (`tools/deploy_pi.sh`)

Syncs the local working tree to the Raspberry Pi using streaming `tar` over SSH (no `rsync` required), keeping `config/settings.json`, `config/settings.local.json`, `.env`, `.venv`, and `data/reports` intact:

```bash
# Sync code and restart rei.service (default host: SSH alias 'rei-pi')
./tools/deploy_pi.sh

# Available flags
./tools/deploy_pi.sh --deps          # Install/update requirements.txt in the Pi's .venv
./tools/deploy_pi.sh --tests         # Run the unittest suite on the Pi before restarting (1 retry)
./tools/deploy_pi.sh --no-restart    # Sync files only without restarting the service
./tools/deploy_pi.sh --clean         # Clean untracked files on the Pi preserving .venv and settings.json
./tools/deploy_pi.sh --force         # Restart rei.service even if tests fail
```

Configurable environment variables: `REI_PI_HOST` (default `rei-pi`), `REI_PI_DIR` (default `/home/raspi/rei`), and `REI_PI_SERVICE` (default `rei.service`).

---

<div align="center">

## Hardware & Physical Pinout

</div>

### GPIO Pinout — Waveshare 1.3" OLED HAT (SH1106)

**BCM** numbering defined in `ui/input_handler.py::DEFAULT_PINS`, `ui/display.py::ScreenManager`, and `splash.py`:

#### Physical Controls (`gpiozero`, `pull_up=True`, `80 ms` debounce)

| HAT Control | BCM Pin | `InputEvent` | Primary UI Action |
|---|---|---|---|
| `JOY_UP` | GPIO 6 | `UP` | Scroll up / previous page |
| `JOY_DOWN` | GPIO 19 | `DOWN` | Scroll down / next page |
| `JOY_LEFT` | GPIO 5 | `LEFT` | Previous card/page / left button |
| `JOY_RIGHT` | GPIO 26 | `RIGHT` | Next card/page / right button |
| `JOY_PRESS` | GPIO 13 | `PRESS` | Select / confirm |
| `KEY1` | GPIO 21 | `KEY1` | Confirm / select / submit password |
| `KEY2` | GPIO 20 | `KEY2` | Secondary action (refresh detail, toggle QR Wi-Fi/USB, show/hide password) |
| `KEY3` | GPIO 16 | `KEY3` | Back / cancel (`POP_VIEW`) |

#### SH1106 OLED Display (`128x64 px`, 1-bit, `rotate=2`)

| OLED Signal | BCM Pin / Bus | Software Configuration |
|---|---|---|
| SPI0 Bus (`SCLK`, `MOSI`, `CE0`) | `/dev/spidev0.0` (Port 0, Device 0) | `bus_speed_hz = 8000000` (8 MHz) |
| `DC` (Data / Command) | GPIO 24 | `gpio_DC = 24` |
| `RST` (Reset) | GPIO 25 | `gpio_RST = 25` (not reset on `splash.py` exit) |
| I2C Fallback | I2C-1 Bus (`/dev/i2c-1`) | Address `0x3C` (`SDA=GPIO2`, `SCL=GPIO3`) |

---

### I2C-1 Bus — PiSugar 3 UPS (`core/pisugar.py`)

| Parameter / Register | Value / Address | Description |
|---|---|---|
| I2C Bus / Address | Bus 1 (`/dev/i2c-1`) / `0x57` | PiSugar 3 power controller |
| Alternative Daemon | UNIX socket or TCP `127.0.0.1:8421` | Queried before direct I2C when `pisugar-server` is running |
| `REG_CHG_STATUS` | `0x02` | External power state (bit 7) and active charging (bit 6) |
| `REG_TEMP` | `0x05` | Internal UPS board temperature |
| `REG_VOLTAGE_HIGH` / `LOW` | `0x22` / `0x23` | 16-bit battery voltage (mV) |
| `REG_CURRENT_HIGH` / `LOW` | `0x24` / `0x25` | Signed 16-bit battery current (mA, two's complement) |
| `REG_BAT_LEVEL` | `0x2A` | Battery charge percentage (`0–100%`) |

---

### Firmware Boot Parameters (`config.txt`)

| `config.txt` Parameter | Device Node | Consumer |
|---|---|---|
| `dtparam=spi=on` | `/dev/spidev0.0` | SH1106 OLED panel (`main.py` & `splash.py`) |
| `dtparam=i2c_arm=on` | `/dev/i2c-1` | PiSugar 3 UPS (`0x57`) and OLED I2C fallback (`0x3C`) |
| `dtoverlay=dwc2,dr_mode=peripheral` | `/dev/hidg0` & `usb0` | Composite HID + RNDIS/ECM gadget (Windows/Linux endpoints) |
| `dtoverlay=dwc2,dr_mode=host` | `/dev/ttyUSB*`, `/dev/ttyACM*`, `/dev/input/event*` | Normal USB Mode: switch serial console, physical USB keyboard, and hubs |

> **Reminder:** do not enable `spi1` in `config.txt`, as it directly collides with `GPIO19`, `GPIO20`, `GPIO21`, and `GPIO26` on the Waveshare 1.3" OLED HAT.

---

<div align="center">

## Repository Structure

</div>

```text
rei/
├── AGENTS.md                        # Technical guide and architecture rules for development
├── LICENSE                          # GNU General Public License v3.0 (GPL-3.0)
├── README.md                        # Main project documentation
├── install.sh                       # Interactive/CLI installer, HW buses, ConfigFS & systemd
├── main.py                          # REIApp controller, 30 FPS loop & menu hierarchy
├── splash.py                        # Early boot splash screen (rei-splash.service)
├── requirements.txt                 # Python dependencies for .venv
├── config/
│   └── settings.example.json        # Configuration template (copy to config/settings.json)
├── core/
│   ├── __init__.py
│   ├── ducky.py                     # USB HID injection engine (/dev/hidg0, ES/US layouts)
│   ├── errors.py                    # Structured error formatter for OLED notices
│   ├── gemini_analyzer.py           # Google Gemini client + local heuristic analyzer
│   ├── interfaces.py                # IDiagnosticPlugin, DiagnosticResult & Severity contracts
│   ├── manager.py                   # DiagnosticManager (ThreadPoolExecutor + result queue)
│   ├── parser.py                    # 7-bit ASCII sanitization & OLED text wrapping
│   ├── pisugar.py                   # PiSugar 3 telemetry client (socket / I2C / sysfs)
│   ├── plugins.py                   # System, network, Wi-Fi, serial console, power & stub plugins
│   ├── report_renderer.py           # Self-contained mobile HTML renderer (SVG, light/dark, print)
│   ├── serial_console.py            # Serial discovery, auto-baud & passive vendor detection
│   ├── usb_modes.py                 # USB OTG profile manager (Normal / HID Linux / HID Win)
│   ├── web_server.py                # FastAPI/Uvicorn server (with http.server fallback)
│   └── wifi.py                      # Wi-Fi manager (nmcli / iwlist / wpa_cli + saved profiles)
├── plugins/
│   ├── endpoints/
│   │   ├── __init__.py
│   │   ├── base.py                  # EndpointCategory contract (9 categories), timeouts & BaseEndpointHIDPlugin
│   │   ├── hid_linux.py             # POSIX sh generator + Linux HID endpoint plugin
│   │   ├── hid_windows.py           # PowerShell generator + Windows HID endpoint plugin
│   │   ├── linux_probes.py          # Linux probes (Performance, Stability, Storage, Peripherals, Domain, General)
│   │   └── windows_probes.py        # Windows PowerShell 5.1/7 probes for specialized & General categories
│   └── switches/
│       ├── __init__.py              # SwitchProfileRegistry and default profile registration
│       ├── base.py                  # ISwitchProfile contract, categories & switch_audit v2 schema
│       ├── cisco_ios.py             # Full Cisco IOS / IOS-XE profile (7 categories)
│       ├── cisco_parsers.py         # Dedicated Cisco parsers (L1-L3, PoE, STP, MAC, DOM, DAI)
│       ├── generic_serial.py        # Read-only generic fallback profile
│       ├── hpe_aruba_cx.py          # Multi-category HPE ArubaOS-CX profile
│       ├── hpe_aruba_switch.py      # Multi-category HPE ArubaOS-Switch / ProCurve profile
│       ├── hpe_comware.py           # Multi-category HPE Comware / FlexNetwork profile
│       └── tplink_jetstream.py      # Multi-category TP-Link JetStream / Omada profile
├── ui/
│   ├── __init__.py
│   ├── console_auth_view.py         # USB keyboard serial console credential prompt
│   ├── display.py                   # ScreenManager and views (Hero, Detail, Telemetry, Notice, QR, etc.)
│   ├── icons.py                     # IconRenderer (45 sprites / 79 names & aliases, 20x20 monochrome)
│   ├── input_handler.py             # GPIOInputHandler (gpiozero) & USBKeyboardListener (evdev/stdin)
│   ├── keyboard_layouts.py          # Layout detection & LATAM / ES / US scancode maps
│   ├── keyboard_view.py             # 4x10 joystick virtual keyboard (VirtualKeyboardInputView)
│   ├── theme.py                     # OLED visual primitives, pixel-accurate text & badges
│   └── wifi_password_view.py        # Physical USB keyboard Wi-Fi password view
├── tests/
│   ├── __init__.py
│   ├── test_serial_console.py       # Serial transport, auto-baud & passive detection tests
│   ├── test_switch_cisco.py         # Base contract, Cisco IOS parsers & category guard tests
│   ├── test_switch_flow.py          # E2E serial console, auth, AI & HTML rendering tests
│   └── test_ui_system.py            # OLED theme, unified views, QR, telemetry & pixel-budget tests
└── tools/
    └── deploy_pi.sh                 # Streaming tar-over-SSH deployment to Raspberry Pi
```

---

<div align="center">

## License

</div>

This project is distributed under the **GNU General Public License v3.0 (GPL-3.0)**. You may use, study, modify, and redistribute the software under the terms of this license, keeping the same copyleft licensing on any derivative work and without express or implied warranty.

---
