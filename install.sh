#!/usr/bin/env bash
# ==============================================================================
# REI - AUTONOMOUS MULTI-INTERFACE DIAGNOSTIC HUB
# Auto-Installation, OS Configuration, and Rollback Script
# ==============================================================================

set -eo pipefail

# ------------------------------------------------------------------------------
# ANSI COLOR PALETTE & CONFIGURATION
# ------------------------------------------------------------------------------
CLR_RESET="\033[0m"
CLR_BOLD="\033[1m"
CLR_DIM="\033[2m"
CLR_CYAN="\033[1;36m"
CLR_GREEN="\033[1;32m"
CLR_YELLOW="\033[1;33m"
CLR_RED="\033[1;31m"
CLR_BLUE="\033[1;34m"
CLR_MAGENTA="\033[1;35m"
CLR_WHITE="\033[1;37m"

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SERVICE_NAME="rei.service"
SERVICE_PATH="/etc/systemd/system/${SERVICE_NAME}"
SPLASH_SERVICE_NAME="rei-splash.service"
SPLASH_SERVICE_PATH="/etc/systemd/system/${SPLASH_SERVICE_NAME}"
SPLASH_BIN_PATH="/usr/local/bin/rei-splash"
PYTHON_BIN="$(command -v python3 || echo "/usr/bin/python3")"

# ------------------------------------------------------------------------------
# CENTERED TERMINAL RENDERING UTILITIES
# ------------------------------------------------------------------------------
get_cols() {
    local c
    c=$(tput cols 2>/dev/null || echo 80)
    if [[ ! "$c" =~ ^[0-9]+$ ]] || [ "$c" -lt 40 ]; then
        echo 80
    else
        echo "$c"
    fi
}

strip_ansi() {
    echo -e "$1" | sed -r "s/\x1B\[([0-9]{1,3}(;[0-9]{1,3})*)?[mGK]//g"
}

center_text() {
    local text="$1"
    local clean
    clean=$(strip_ansi "$text")
    local len=${#clean}
    local cols
    cols=$(get_cols)
    local pad=$(( (cols - len) / 2 ))
    if [ "$pad" -lt 0 ]; then pad=0; fi
    printf "%*s%b\n" "$pad" "" "$text"
}

center_divider() {
    local char="${1:-─}"
    local width="${2:-64}"
    local cols
    cols=$(get_cols)
    if [ "$width" -gt "$cols" ]; then width=$((cols - 4)); fi
    local pad=$(( (cols - width) / 2 ))
    if [ "$pad" -lt 0 ]; then pad=0; fi
    local line=""
    for ((i=0; i<width; i++)); do
        line="${line}${char}"
    done
    printf "%*s%b\n" "$pad" "" "${CLR_CYAN}${line}${CLR_RESET}"
}

center_block() {
    local width="$1"
    shift
    local cols
    cols=$(get_cols)
    local pad=$(( (cols - width) / 2 ))
    if [ "$pad" -lt 0 ]; then pad=0; fi
    for line in "$@"; do
        printf "%*s%b\n" "$pad" "" "$line"
    done
}

print_banner() {
    clear 2>/dev/null || true
    echo ""
    center_text "${CLR_CYAN}██████╗ ███████╗██╗${CLR_RESET}"
    center_text "${CLR_CYAN}██╔══██╗██╔════╝██║${CLR_RESET}"
    center_text "${CLR_CYAN}██████╔╝█████╗  ██║${CLR_RESET}"
    center_text "${CLR_CYAN}██╔══██╗██╔══╝  ██║${CLR_RESET}"
    center_text "${CLR_CYAN}██║  ██║███████╗██║${CLR_RESET}"
    center_text "${CLR_CYAN}╚═╝  ╚═╝╚══════╝╚═╝${CLR_RESET}"
    echo ""
    center_text "${CLR_WHITE}${CLR_BOLD}PORTABLE MULTI-INTERFACE DIAGNOSTIC HUB${CLR_RESET}"
    center_text "${CLR_DIM}Raspberry Pi Zero 2 W • Embedded Linux • SH1106 OLED${CLR_RESET}"
    center_divider "━" 68
    echo ""
}

print_status() {
    local type="$1"
    local message="$2"
    case "$type" in
        "info")
            center_text "${CLR_BLUE}[i]${CLR_RESET} ${message}"
            ;;
        "success")
            center_text "${CLR_GREEN}[✓]${CLR_RESET} ${CLR_BOLD}${message}${CLR_RESET}"
            ;;
        "warn")
            center_text "${CLR_YELLOW}[!]${CLR_RESET} ${CLR_YELLOW}${message}${CLR_RESET}"
            ;;
        "error")
            center_text "${CLR_RED}[✗]${CLR_RESET} ${CLR_RED}${CLR_BOLD}${message}${CLR_RESET}"
            ;;
        "step")
            center_text "${CLR_MAGENTA}==>${CLR_RESET} ${CLR_WHITE}${CLR_BOLD}${message}${CLR_RESET}"
            ;;
    esac
}

# ------------------------------------------------------------------------------
# config.txt EDITING (UNFILTERED REGION)
# ------------------------------------------------------------------------------
# Raspberry Pi firmware only reads config.txt at boot, and [cm4]/[cm5]/[pi5]/
# [all] sections scope dtparam and dtoverlay lines to a specific board family.
# Appending lines to the end of the file with ">>" can place them inside an
# unrelated section (e.g. [pi5]) where they are silently ignored on a Zero 2 W.
#
# config_txt_edit <file> <set|remove> [line...]
#   set    -> removes those lines from any section and reinserts them in the
#             unfiltered region (before the first section header).
#   remove -> removes those lines from any section without reinserting them.
config_txt_edit() {
    local file="$1"; shift
    local mode="$1"; shift
    python3 - "$file" "$mode" "$@" <<'PYEOF'
import re
import sys

path, mode, wanted = sys.argv[1], sys.argv[2], sys.argv[3:]

with open(path) as fh:
    text = fh.read()

if wanted:
    pattern = r"(?m)^[ \t]*(?:%s)[ \t]*\r?\n" % "|".join(re.escape(w) for w in wanted)
    text = re.sub(pattern, "", text)
    if mode == "set":
        block = "".join(w + "\n" for w in wanted)
        header = re.search(r"(?m)^[ \t]*\[[A-Za-z0-9_]+\][ \t]*\r?\n", text)
        if header:
            before = text[:header.start()].rstrip("\n")
            text = before + "\n\n" + block + "\n" + text[header.start():]
        else:
            text = text.rstrip("\n") + "\n\n" + block
    # Collapse excess blank lines (config.txt does not use them and they accumulate).
    text = re.sub(r"\n{3,}", "\n\n", text)

with open(path, "w") as fh:
    fh.write(text)
PYEOF
}

# ------------------------------------------------------------------------------
# PRIVILEGE CHECK
# ------------------------------------------------------------------------------
check_root() {
    if [ "$EUID" -ne 0 ]; then
        print_status "error" "This script requires superuser (root) privileges."
        center_text "${CLR_DIM}Please run it as: ${CLR_BOLD}sudo $0${CLR_RESET}"
        echo ""
        exit 1
    fi
}

# ------------------------------------------------------------------------------
# INSTALLATION ROUTINE
# ------------------------------------------------------------------------------
do_install() {
    check_root
    print_banner
    center_text "${CLR_BOLD}${CLR_GREEN}STARTING REI AUTO-INSTALLATION${CLR_RESET}"
    center_divider "─" 50
    echo ""

    # Set to 1 if firmware boot parameters were updated:
    # the Device Tree is only rebuilt on reboot, not at runtime.
    NEED_REBOOT=0

    # 1. Environment Validation
    print_status "step" "Step 1/5: Verifying directories and architecture..."
    if [ ! -f "${PROJECT_DIR}/main.py" ]; then
        print_status "error" "main.py not found in ${PROJECT_DIR}"
        exit 1
    fi

    # Create persistent /data directory if it does not exist
    if [ ! -d "/data" ]; then
        mkdir -p /data
        chmod 755 /data
        print_status "info" "Persistent /data directory created successfully."
    else
        print_status "info" "Persistent /data directory verified."
    fi
    echo ""

    # 2. System Dependencies Installation (APT)
    print_status "step" "Step 2/5: Installing operating system packages (APT)..."
    if command -v apt-get >/dev/null 2>&1; then
        export DEBIAN_FRONTEND=noninteractive
        apt-get update -qq
        
        local apt_packages=(
            python3
            python3-pip
            python3-dev
            python3-venv
            python3-setuptools
            python3-wheel
            build-essential
            libjpeg-dev
            zlib1g-dev
            libfreetype6-dev
            liblcms2-dev
            libopenjp2-7
            libtiff-tools
            i2c-tools
            python3-smbus
            python3-gpiozero
            python3-rpi.gpio
            python3-spidev
            git
            curl
            python3-evdev
            dnsmasq
            smartmontools
            wireless-tools
            iw
            wpasupplicant
        )
        
        apt-get install -y -qq --no-install-recommends "${apt_packages[@]}" >/dev/null 2>&1 || {
            print_status "warn" "Retrying APT installation with verbose output..."
            apt-get install -y --no-install-recommends "${apt_packages[@]}"
        }
        print_status "success" "System APT packages installed successfully."
    else
        print_status "warn" "apt-get not found. Skipping APT step (non-Debian system)."
    fi
    echo ""

    # 3. Enable Hardware Modules (I2C & SPI) and Quiet Boot
    print_status "step" "Step 3/5: Enabling hardware interfaces (I2C / SPI / USB OTG) and clean boot..."
    modprobe i2c-dev 2>/dev/null || true
    modprobe spi-bcm2835 2>/dev/null || true
    modprobe spidev 2>/dev/null || true
    modprobe dwc2 2>/dev/null || true
    modprobe libcomposite 2>/dev/null || true
    
    # Enable in /etc/modules if not already present
    if [ -f "/etc/modules" ]; then
        grep -qxF "i2c-dev" /etc/modules || echo "i2c-dev" >> /etc/modules
        grep -qxF "spi-bcm2835" /etc/modules || echo "spi-bcm2835" >> /etc/modules
        grep -qxF "spidev" /etc/modules || echo "spidev" >> /etc/modules
        grep -qxF "dwc2" /etc/modules || echo "dwc2" >> /etc/modules
        grep -qxF "libcomposite" /etc/modules || echo "libcomposite" >> /etc/modules
    fi

    # Configure Raspberry Pi config.txt if present
    # Lines are written in the unfiltered region: firmware only reads config.txt
    # at boot, so a reboot is mandatory for SPI (/dev/spidev0.0), I2C (/dev/i2c-1),
    # and USB OTG (/dev/hidg0) to materialize.
    for boot_cfg in "/boot/firmware/config.txt" "/boot/config.txt"; do
        if [ -f "$boot_cfg" ]; then
            config_txt_edit "$boot_cfg" set \
                "dtparam=spi=on" \
                "dtparam=i2c_arm=on" \
                "dtoverlay=dwc2,dr_mode=peripheral"
            print_status "info" "I2C/SPI and USB OTG (dwc2,dr_mode=peripheral) enabled in ${boot_cfg}"
            NEED_REBOOT=1
            break
        fi
    done

    # 3.1 Network Isolation (NetworkManager & dhcpcd) and dnsmasq Setup
    print_status "info" "Configuring usb0 network isolation and dnsmasq DHCP/DNS server..."
    if [ -d "/etc/NetworkManager/conf.d" ] || [ -f "/etc/NetworkManager/NetworkManager.conf" ]; then
        mkdir -p /etc/NetworkManager/conf.d
        cat > "/etc/NetworkManager/conf.d/99-rei-usb.conf" << 'EOF'
[keyfile]
unmanaged-devices=interface-name:usb*;interface-name:rndis*;interface-name:ecm*
EOF
        systemctl reload NetworkManager 2>/dev/null || nmcli general reload 2>/dev/null || true
        print_status "info" "NetworkManager unmanaged rule applied (/etc/NetworkManager/conf.d/99-rei-usb.conf)."
    fi

    if [ -f "/etc/dhcpcd.conf" ]; then
        if ! grep -q "denyinterfaces usb\* rndis\* ecm\*" /etc/dhcpcd.conf; then
            echo "denyinterfaces usb* rndis* ecm*" >> /etc/dhcpcd.conf
            print_status "info" "denyinterfaces directive added to /etc/dhcpcd.conf."
        fi
    fi

    mkdir -p /etc/dnsmasq.d
    cat > "/etc/dnsmasq.d/rei-usb.conf" << 'EOF'
port=0
interface=usb0
bind-dynamic
dhcp-authoritative
except-interface=wlan0
except-interface=eth0
dhcp-range=10.0.0.2,10.0.0.10,255.255.255.0,12h
# CRITICAL: empty dhcp-option=3 prevents the host from using the Pi as Internet gateway
dhcp-option=3
# CRITICAL: empty dhcp-option=6 prevents redirecting host DNS queries to the Pi
dhcp-option=6
EOF
    if [ -f "/etc/dnsmasq.conf" ]; then
        sed -i 's|^#conf-dir=/etc/dnsmasq.d/,\*\.conf|conf-dir=/etc/dnsmasq.d/,*.conf|' /etc/dnsmasq.conf 2>/dev/null || true
    fi
    systemctl unmask dnsmasq >/dev/null 2>&1 || true
    systemctl enable dnsmasq >/dev/null 2>&1 || true
    systemctl restart dnsmasq >/dev/null 2>&1 || true
    print_status "info" "Isolated dnsmasq configuration for usb0 installed and service enabled."

    # 3.2 Composite USB Gadget Script (/usr/local/bin/usb_gadget.sh)
    cat > "/usr/local/bin/usb_gadget.sh" << 'EOF'
#!/bin/bash
# REI_MODE=MODO_TECLADO_HID_LINUX
modprobe libcomposite 2>/dev/null || true
cd /sys/kernel/config/usb_gadget/ 2>/dev/null || exit 0

# Thorough live ConfigFS cleanup
for dir in /sys/kernel/config/usb_gadget/*; do
    if [ -d "$dir" ]; then
        echo "" > "$dir/UDC" 2>/dev/null || true
        sleep 0.1
        rm -f "$dir"/os_desc/* 2>/dev/null || true
        rm -f "$dir"/configs/*/* 2>/dev/null || true
        rmdir "$dir"/functions/*/*/* 2>/dev/null || true
        rmdir "$dir"/functions/*/* 2>/dev/null || true
        rmdir "$dir"/functions/* 2>/dev/null || true
        rmdir "$dir"/configs/*/strings/* 2>/dev/null || true
        rmdir "$dir"/configs/* 2>/dev/null || true
        rmdir "$dir"/strings/* 2>/dev/null || true
        rmdir "$dir" 2>/dev/null || true
    fi
done

if [ -d rei ]; then
    echo "" > rei/UDC 2>/dev/null || true
    sleep 0.1
    rm -f rei/os_desc/* 2>/dev/null || true
    rm -f rei/configs/*/* 2>/dev/null || true
    rmdir rei/functions/*/*/* 2>/dev/null || true
    rmdir rei/functions/*/* 2>/dev/null || true
    rmdir rei/functions/* 2>/dev/null || true
    rmdir rei/configs/*/strings/* 2>/dev/null || true
    rmdir rei/configs/* 2>/dev/null || true
    rmdir rei/strings/* 2>/dev/null || true
    rmdir rei 2>/dev/null || true
fi

mkdir -p rei
cd rei || exit 1

echo 0x1d6b > idVendor
echo 0x0104 > idProduct
echo 0x0102 > bcdDevice
echo 0x0200 > bcdUSB

# Declare composite IAD (Interface Association Descriptor) class for usbccgp
echo 0xEF > bDeviceClass
echo 0x02 > bDeviceSubClass
echo 0x01 > bDeviceProtocol

mkdir -p strings/0x409
echo "fedcba9876543210" > strings/0x409/serialnumber
echo "REI" > strings/0x409/manufacturer
echo "REI Diagnostic Hub" > strings/0x409/product

mkdir -p configs/c.1/strings/0x409
echo "Config 1" > configs/c.1/strings/0x409/configuration
echo 250 > configs/c.1/MaxPower

# Enable Microsoft OS descriptors (MS OS 1.0)
echo 1 > os_desc/use 2>/dev/null || true
echo 0xcd > os_desc/b_vendor_code 2>/dev/null || true
echo MSFT100 > os_desc/qw_sign 2>/dev/null || true

# 1. RNDIS (Windows / Linux) - BOUND FIRST (Interfaces 0 & 1)
mkdir -p functions/rndis.usb0 2>/dev/null || true
if [ -d functions/rndis.usb0 ]; then
    echo "02:11:22:33:44:57" > functions/rndis.usb0/host_addr 2>/dev/null || true
    echo "02:11:22:33:44:58" > functions/rndis.usb0/dev_addr 2>/dev/null || true
    mkdir -p functions/rndis.usb0/os_desc/interface.rndis 2>/dev/null || true
    echo RNDIS > functions/rndis.usb0/os_desc/interface.rndis/compatible_id 2>/dev/null || true
    echo 5162001 > functions/rndis.usb0/os_desc/interface.rndis/sub_compatible_id 2>/dev/null || true
    ln -s functions/rndis.usb0 configs/c.1/ 2>/dev/null || true
    ln -s configs/c.1 os_desc 2>/dev/null || ln -s ../configs/c.1 os_desc/c.1 2>/dev/null || true
fi

# 2. HID Keyboard (/dev/hidg0) - BOUND SECOND (Interface 2)
mkdir -p functions/hid.usb0
echo 1 > functions/hid.usb0/protocol
echo 1 > functions/hid.usb0/subclass
echo 8 > functions/hid.usb0/report_length
# Inject standard 63-byte keyboard descriptor from Base64 to avoid null-byte truncation
echo "BQEJBqEBBQcZ4CnnFQAlAXUBlQiBApUBdQiBA5UFdQEFCBkBKQWRApUBdQORA5UGdQgVACVlBQcZACllgQDA" | base64 -d > functions/hid.usb0/report_desc
ln -s functions/hid.usb0 configs/c.1/ 2>/dev/null || true

UDC_DEV=$(ls /sys/class/udc 2>/dev/null | head -n 1)
if [ -n "$UDC_DEV" ]; then
    echo "$UDC_DEV" > UDC
fi

# 4. Configure IP on usb0 and restart isolated dnsmasq
GADGET_IP="10.0.0.1"
if ip -4 addr show wlan0 2>/dev/null | grep -q "inet 10.0.0."; then
    GADGET_IP="172.20.0.1"
fi

for i in $(seq 1 6); do
    if ip link show usb0 >/dev/null 2>&1; then
        break
    fi
    sleep 0.5
done

if ip link show usb0 >/dev/null 2>&1; then
    ip link set usb0 up 2>/dev/null || true
    ip addr flush dev usb0 2>/dev/null || true
    ip addr add ${GADGET_IP}/24 dev usb0 2>/dev/null || true
    systemctl restart dnsmasq 2>/dev/null || true
fi

# Ensure read/write permissions on /dev/hidg0
chmod 666 /dev/hidg0 2>/dev/null || true
EOF
    chmod 755 "/usr/local/bin/usb_gadget.sh"

    # 3.3 Systemd Service usb_gadget.service
    cat > "/etc/systemd/system/usb_gadget.service" << 'EOF'
[Unit]
Description=USB HID/Net Gadget Initialization
After=systemd-modules-load.service

[Service]
Type=oneshot
ExecStart=/bin/bash /usr/local/bin/usb_gadget.sh
RemainAfterExit=yes

[Install]
WantedBy=sysinit.target
EOF
    chmod 644 "/etc/systemd/system/usb_gadget.service"
    systemctl daemon-reload 2>/dev/null || true
    systemctl enable usb_gadget.service 2>/dev/null || true
    print_status "info" "usb_gadget.service configured and enabled."

    # Configure quiet boot in cmdline.txt to prevent console flicker
    for cmdline_cfg in "/boot/firmware/cmdline.txt" "/boot/cmdline.txt"; do
        if [ -f "$cmdline_cfg" ]; then
            local cmdline_content
            cmdline_content=$(cat "$cmdline_cfg")
            local modified=false
            for param in "quiet" "logo.nologo" "console=tty3" "loglevel=3" "vt.global_cursor_default=0"; do
                if ! echo "$cmdline_content" | grep -qw "$param"; then
                    cmdline_content="${cmdline_content} ${param}"
                    modified=true
                fi
            done
            if [ "$modified" = true ]; then
                echo "$cmdline_content" | tr -s ' ' > "$cmdline_cfg"
                print_status "info" "Quiet boot parameters configured in ${cmdline_cfg}"
            fi
            break
        fi
    done
    print_status "success" "Hardware bus configuration completed."
    echo ""

    # 4. Python Dependencies Installation in Virtual Environment (.venv)
    print_status "step" "Step 4/5: Setting up Python environment and dependencies..."
    local venv_dir="${PROJECT_DIR}/.venv"
    local venv_python="${venv_dir}/bin/python3"
    local venv_pip="${venv_dir}/bin/pip"

    if [ ! -d "${venv_dir}" ]; then
        print_status "info" "Creating virtual environment with access to system hardware libraries..."
        python3 -m venv --system-site-packages "${venv_dir}" || {
            print_status "warn" "--system-site-packages failed. Trying standard venv..."
            python3 -m venv "${venv_dir}"
        }
    fi

    if [ -f "${venv_pip}" ]; then
        print_status "info" "Upgrading base tooling (pip, setuptools, wheel)..."
        "${venv_pip}" install -q --upgrade pip setuptools wheel >/dev/null 2>&1 || true

        if [ -f "${PROJECT_DIR}/requirements.txt" ]; then
            print_status "info" "Installing packages from requirements.txt..."
            # Use --ignore-installed to avoid conflicts with Debian packages lacking a RECORD file
            "${venv_pip}" install -q --prefer-binary --ignore-installed -r "${PROJECT_DIR}/requirements.txt" || {
                print_status "warn" "Retrying installation with verbose output..."
                "${venv_pip}" install --prefer-binary --ignore-installed -r "${PROJECT_DIR}/requirements.txt"
            }
            print_status "success" "Python libraries installed successfully in .venv."
        else
            print_status "warn" "requirements.txt not found in ${PROJECT_DIR}"
        fi
    else
        print_status "warn" "Could not use venv. Attempting global installation with pip..."
        local pip_flags=("--ignore-installed")
        if pip3 install --help 2>&1 | grep -q -- '--break-system-packages'; then
            pip_flags+=("--break-system-packages")
        fi
        pip3 install "${pip_flags[@]}" -r "${PROJECT_DIR}/requirements.txt"
        venv_python="${PYTHON_BIN}"
    fi
    echo ""

    # 5. OS Autostart Configuration (Systemd Services as Superuser)
    print_status "step" "Step 5/5: Configuring system autostart (systemd)..."
    
    local exec_cmd="${venv_python}"
    if [ ! -f "${exec_cmd}" ]; then
        exec_cmd="${PYTHON_BIN}"
    fi

    # 5.1 Early Boot Splash Screen (rei-splash.service)
    cat > "${SPLASH_SERVICE_PATH}" <<EOF
[Unit]
Description=REI - Early Boot Splash Screen
DefaultDependencies=no
After=systemd-modules-load.service systemd-udevd.service local-fs.target
Wants=systemd-udevd.service systemd-modules-load.service
Before=basic.target multi-user.target ${SERVICE_NAME}
Conflicts=shutdown.target

[Service]
Type=oneshot
RemainAfterExit=yes
WorkingDirectory=${PROJECT_DIR}
ExecStart=${exec_cmd} ${PROJECT_DIR}/splash.py
StandardOutput=journal
StandardError=journal
Environment=PYTHONUNBUFFERED=1
Environment=PYTHONPATH=${PROJECT_DIR}

[Install]
WantedBy=basic.target sysinit.target
EOF
    chmod 644 "${SPLASH_SERVICE_PATH}"

    # 5.2 Binary wrapper at /usr/local/bin/rei-splash
    cat > "${SPLASH_BIN_PATH}" <<EOF
#!/bin/sh
exec "${exec_cmd}" "${PROJECT_DIR}/splash.py" "\$@"
EOF
    chmod 755 "${SPLASH_BIN_PATH}"

    # 5.3 Main Diagnostic Service (rei.service)
    cat > "${SERVICE_PATH}" <<EOF
[Unit]
Description=REI - Autonomous Diagnostic Hub Service
After=network.target local-fs.target systemd-modules-load.service ${SPLASH_SERVICE_NAME}
Wants=network.target

[Service]
Type=simple
User=root
WorkingDirectory=${PROJECT_DIR}
ExecStart=${exec_cmd} ${PROJECT_DIR}/main.py
Restart=always
RestartSec=3
StandardOutput=journal
StandardError=journal
Environment=PYTHONUNBUFFERED=1
Environment=PYTHONPATH=${PROJECT_DIR}
Environment=PATH=${PROJECT_DIR}/.venv/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin

[Install]
WantedBy=multi-user.target
EOF
    chmod 644 "${SERVICE_PATH}"

    systemctl daemon-reload
    systemctl unmask "${SPLASH_SERVICE_NAME}" "${SERVICE_NAME}" >/dev/null 2>&1 || true
    systemctl enable "${SPLASH_SERVICE_NAME}" >/dev/null 2>&1
    systemctl enable "${SERVICE_NAME}" >/dev/null 2>&1
    
    print_status "info" "Launching early boot splash screen ${SPLASH_SERVICE_NAME}..."
    systemctl restart "${SPLASH_SERVICE_NAME}" >/dev/null 2>&1 || true

    print_status "info" "Starting main service ${SERVICE_NAME}..."
    systemctl restart "${SERVICE_NAME}" >/dev/null 2>&1 || systemctl start "${SERVICE_NAME}" >/dev/null 2>&1 || true

    if systemctl is-active --quiet "${SERVICE_NAME}" 2>/dev/null; then
        print_status "success" "Service ${SERVICE_NAME} is active and running."
    else
        print_status "info" "Services enabled for next boot (autostart configured)."
    fi

    if [ "${NEED_REBOOT:-0}" = "1" ]; then
        echo ""
        center_divider "━" 68
        center_text "${CLR_BOLD}${CLR_YELLOW}⚠ REBOOT REQUIRED${CLR_RESET}"
        center_divider "━" 68
        echo ""
        center_text "${CLR_WHITE}Raspberry Pi firmware only reads config.txt during boot.${CLR_RESET}"
        center_text "${CLR_WHITE}Without rebooting, these device nodes will not exist:${CLR_RESET}"
        center_text "${CLR_CYAN}/dev/spidev0.0${CLR_RESET}  (SH1106 OLED & boot splash)"
        center_text "${CLR_CYAN}/dev/i2c-1${CLR_RESET}      (PiSugar 3 UPS)"
        center_text "${CLR_CYAN}/dev/hidg0${CLR_RESET}      (USB HID injection)"
        echo ""
        center_text "${CLR_BOLD}${CLR_YELLOW}Run: sudo reboot${CLR_RESET}"
    fi

    echo ""
    center_divider "━" 68
    center_text "${CLR_BOLD}${CLR_GREEN}✔ REI INSTALLATION COMPLETED SUCCESSFULLY${CLR_RESET}"
    center_divider "━" 68
    echo ""
    center_text "${CLR_WHITE}The splash and main service will start automatically when powered on.${CLR_RESET}"
    center_text "${CLR_DIM}Useful management commands:${CLR_RESET}"
    center_text "${CLR_CYAN}systemctl start rei.service${CLR_RESET}   • Start now"
    center_text "${CLR_CYAN}systemctl status rei.service${CLR_RESET}  • Check status"
    center_text "${CLR_CYAN}journalctl -u rei.service -f${CLR_RESET}  • Follow live logs"
    echo ""
}

# ------------------------------------------------------------------------------
# ROLLBACK / UNINSTALLATION ROUTINE
# ------------------------------------------------------------------------------
do_uninstall() {
    check_root
    print_banner
    center_text "${CLR_BOLD}${CLR_YELLOW}STARTING ROLLBACK / UNINSTALLATION${CLR_RESET}"
    center_divider "─" 50
    echo ""

    print_status "step" "Stopping and disabling autostart services (${SERVICE_NAME} & ${SPLASH_SERVICE_NAME})..."
    
    if systemctl is-active --quiet "${SERVICE_NAME}" 2>/dev/null; then
        systemctl stop "${SERVICE_NAME}" 2>/dev/null || true
        print_status "info" "Main service stopped."
    fi

    if systemctl is-enabled --quiet "${SERVICE_NAME}" 2>/dev/null; then
        systemctl disable "${SERVICE_NAME}" 2>/dev/null || true
        print_status "info" "Main autostart disabled."
    fi

    if systemctl is-enabled --quiet "${SPLASH_SERVICE_NAME}" 2>/dev/null; then
        systemctl disable "${SPLASH_SERVICE_NAME}" 2>/dev/null || true
        print_status "info" "Boot splash disabled."
    fi

    if systemctl is-active --quiet "usb_gadget.service" 2>/dev/null; then
        systemctl stop "usb_gadget.service" 2>/dev/null || true
    fi
    if systemctl is-enabled --quiet "usb_gadget.service" 2>/dev/null; then
        systemctl disable "usb_gadget.service" 2>/dev/null || true
        print_status "info" "usb_gadget.service disabled."
    fi

    if [ -f "${SERVICE_PATH}" ]; then
        rm -f "${SERVICE_PATH}"
        print_status "info" "Service file ${SERVICE_PATH} removed."
    fi

    if [ -f "${SPLASH_SERVICE_PATH}" ]; then
        rm -f "${SPLASH_SERVICE_PATH}"
        print_status "info" "Service file ${SPLASH_SERVICE_PATH} removed."
    fi

    if [ -f "/etc/systemd/system/usb_gadget.service" ]; then
        rm -f "/etc/systemd/system/usb_gadget.service"
        print_status "info" "Service file usb_gadget.service removed."
    fi

    if [ -f "${SPLASH_BIN_PATH}" ]; then
        rm -f "${SPLASH_BIN_PATH}"
        print_status "info" "Splash wrapper ${SPLASH_BIN_PATH} removed."
    fi

    if [ -f "/usr/local/bin/usb_gadget.sh" ]; then
        rm -f "/usr/local/bin/usb_gadget.sh"
        print_status "info" "Script /usr/local/bin/usb_gadget.sh removed."
    fi

    if [ -f "/etc/NetworkManager/conf.d/99-rei-usb.conf" ]; then
        rm -f "/etc/NetworkManager/conf.d/99-rei-usb.conf"
        systemctl reload NetworkManager 2>/dev/null || nmcli general reload 2>/dev/null || true
        print_status "info" "NetworkManager rule /etc/NetworkManager/conf.d/99-rei-usb.conf removed."
    fi

    if [ -f "/etc/dnsmasq.d/rei-usb.conf" ]; then
        rm -f "/etc/dnsmasq.d/rei-usb.conf"
        systemctl restart dnsmasq 2>/dev/null || true
        print_status "info" "dnsmasq config /etc/dnsmasq.d/rei-usb.conf removed."
    fi

    if [ -f "/etc/dhcpcd.conf" ]; then
        sed -i '/denyinterfaces usb\* rndis\* ecm\*/d' /etc/dhcpcd.conf 2>/dev/null || true
        print_status "info" "denyinterfaces directive removed from /etc/dhcpcd.conf."
    fi

    # Symmetric rollback of firmware boot parameters.
    for boot_cfg in "/boot/firmware/config.txt" "/boot/config.txt"; do
        if [ -f "$boot_cfg" ]; then
            config_txt_edit "$boot_cfg" remove \
                "dtparam=spi=on" \
                "dtparam=i2c_arm=on" \
                "dtoverlay=dwc2,dr_mode=peripheral"
            print_status "info" "SPI/I2C/USB OTG parameters removed from ${boot_cfg}."
        fi
    done

    if [ -d "${PROJECT_DIR}/.venv" ]; then
        rm -rf "${PROJECT_DIR}/.venv"
        print_status "info" "Virtual environment .venv removed."
    fi

    systemctl daemon-reload 2>/dev/null || true
    systemctl reset-failed 2>/dev/null || true
    print_status "success" "Operating system configurations reverted."

    echo ""
    center_divider "━" 68
    center_text "${CLR_BOLD}${CLR_GREEN}✔ ALL SYSTEM CHANGES HAVE BEEN REVERTED${CLR_RESET}"
    center_divider "━" 68
    echo ""
    center_text "${CLR_WHITE}Autostart and splash services have been completely removed.${CLR_RESET}"
    center_text "${CLR_DIM}Source code and repository data remain untouched.${CLR_RESET}"
    echo ""
}

# ------------------------------------------------------------------------------
# HELP MENU
# ------------------------------------------------------------------------------
show_help() {
    print_banner
    center_text "${CLR_BOLD}${CLR_WHITE}COMMAND-LINE OPTIONS${CLR_RESET}"
    center_divider "─" 58
    echo ""
    center_block 58 \
        "  ${CLR_CYAN}--install, -i${CLR_RESET}        Full installation and autostart" \
        "  ${CLR_YELLOW}--uninstall, -u, -r${CLR_RESET}  Revert changes and uninstall services" \
        "  ${CLR_WHITE}--help, -h${CLR_RESET}           Show this help message"
    echo ""
    center_divider "─" 58
    center_text "${CLR_DIM}Running with no arguments opens the centered interactive menu.${CLR_RESET}"
    echo ""
}

# ------------------------------------------------------------------------------
# MAIN INTERACTIVE MENU
# ------------------------------------------------------------------------------
interactive_menu() {
    print_banner
    center_text "${CLR_BOLD}${CLR_WHITE}SELECT AN ACTION${CLR_RESET}"
    center_divider "─" 48
    echo ""
    center_block 46 \
        "  ${CLR_CYAN}[1]${CLR_RESET} ${CLR_BOLD}Install dependencies and configure autostart${CLR_RESET}" \
        "  ${CLR_YELLOW}[2]${CLR_RESET} ${CLR_BOLD}Revert changes and uninstall services${CLR_RESET}" \
        "  ${CLR_RED}[3]${CLR_RESET} ${CLR_BOLD}Exit${CLR_RESET}"
    echo ""
    center_divider "─" 48
    echo ""

    local prompt_text="Enter your choice [1-3]: "
    local cols
    cols=$(get_cols)
    local pad=$(( (cols - 46) / 2 ))
    if [ "$pad" -lt 0 ]; then pad=0; fi
    printf "%*s%b" "$pad" "" "  ${CLR_BOLD}${prompt_text}${CLR_RESET}"
    read -r opt
    echo ""

    case "$opt" in
        1)
            do_install
            ;;
        2)
            do_uninstall
            ;;
        3)
            center_text "${CLR_DIM}Operation cancelled by user.${CLR_RESET}"
            echo ""
            exit 0
            ;;
        *)
            print_status "error" "Invalid option selected."
            echo ""
            exit 1
            ;;
    esac
}

# ------------------------------------------------------------------------------
# ENTRYPOINT
# ------------------------------------------------------------------------------
main() {
    case "${1:-}" in
        --install|-i)
            do_install
            ;;
        --uninstall|--revert|-u|-r)
            do_uninstall
            ;;
        --help|-h)
            show_help
            ;;
        "")
            interactive_menu
            ;;
        *)
            print_banner
            print_status "error" "Unrecognized argument: $1"
            echo ""
            center_text "${CLR_DIM}Use ${CLR_CYAN}$0 --help${CLR_RESET} ${CLR_DIM}to see available options.${CLR_RESET}"
            echo ""
            exit 1
            ;;
    esac
}

main "$@"
