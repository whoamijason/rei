"""
REI - Gemini Diagnostic Analyzer (core/gemini_analyzer.py)
Integrates Google Gemini LLM API (Free Tier) to provide executive summaries,
root cause analysis, and actionable remediation steps for endpoint and network telemetry.
"""

import json
import logging
import os
import re
from typing import Any, Dict, List, Optional
import requests

logger = logging.getLogger("REI.Core.GeminiAnalyzer")


class GeminiDiagnosticAnalyzer:
    """
    AI diagnostic analyzer powered by Google Gemini API with robust offline fallbacks.
    """

    DEFAULT_MODEL = "gemini-3.5-flash"
    DEFAULT_TIMEOUT_SECONDS = 15

    _DEFAULT_CONFIG_SENTINEL = object()

    def __init__(
        self,
        api_key: Any = _DEFAULT_CONFIG_SENTINEL,
        model: Any = _DEFAULT_CONFIG_SENTINEL,
        timeout_seconds: Any = _DEFAULT_CONFIG_SENTINEL,
        config_path: str = "config/settings.json",
    ):
        self.config_path = self._resolve_config_path(config_path)
        loaded_cfg = self._load_configuration()

        if api_key is self._DEFAULT_CONFIG_SENTINEL:
            self.api_key = os.environ.get("GEMINI_API_KEY") or loaded_cfg.get("api_key")
        else:
            self.api_key = api_key

        if model is self._DEFAULT_CONFIG_SENTINEL:
            self.model = os.environ.get("GEMINI_MODEL") or loaded_cfg.get("model") or self.DEFAULT_MODEL
        else:
            self.model = model or self.DEFAULT_MODEL

        if timeout_seconds is self._DEFAULT_CONFIG_SENTINEL:
            self.timeout_seconds = loaded_cfg.get("timeout_seconds") or self.DEFAULT_TIMEOUT_SECONDS
        else:
            self.timeout_seconds = timeout_seconds or self.DEFAULT_TIMEOUT_SECONDS

    def _resolve_config_path(self, path: str) -> str:
        """Resolves configuration path considering relative and project root locations."""
        if os.path.isabs(path) and os.path.isfile(path):
            return path

        candidates = [
            path,
            os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", path),
            os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "config", "settings.json"),
            os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "settings.json"),
            os.path.join(os.getcwd(), "config", "settings.json"),
            os.path.join(os.getcwd(), "settings.json"),
        ]
        for candidate in candidates:
            if os.path.isfile(candidate):
                return os.path.abspath(candidate)
        return path

    def _load_configuration(self) -> Dict[str, Any]:
        """Loads configuration from .env, settings.local.json, or settings.json."""
        config_data: Dict[str, Any] = {}

        # 1. Check .env in project root or current directory
        base_dir = os.path.dirname(os.path.abspath(self.config_path))
        possible_envs = [
            os.path.join(base_dir, "..", ".env"),
            os.path.join(base_dir, ".env"),
            os.path.join(os.getcwd(), ".env"),
        ]
        for dotenv_path in possible_envs:
            if os.path.isfile(dotenv_path):
                try:
                    with open(dotenv_path, "r", encoding="utf-8") as f:
                        for line in f:
                            line = line.strip()
                            if line.startswith("GEMINI_API_KEY="):
                                val = line.split("=", 1)[1].strip().strip('"\'')
                                if val:
                                    config_data["api_key"] = val
                            elif line.startswith("GEMINI_MODEL="):
                                val = line.split("=", 1)[1].strip().strip('"\'')
                                if val:
                                    config_data["model"] = val
                except Exception as ex:
                    logger.debug(f"Could not read .env from {dotenv_path}: {ex}")

        # 2. Check local settings override (settings.local.json)
        local_cfg = os.path.join(os.path.dirname(self.config_path), "settings.local.json")
        if os.path.isfile(local_cfg):
            try:
                with open(local_cfg, "r", encoding="utf-8") as f:
                    cfg = json.load(f)
                    gem_cfg = cfg.get("gemini", {})
                    if gem_cfg.get("api_key"):
                        config_data["api_key"] = gem_cfg.get("api_key", "").strip()
                    if gem_cfg.get("model"):
                        config_data["model"] = gem_cfg.get("model", "").strip()
                    if gem_cfg.get("timeout_seconds"):
                        config_data["timeout_seconds"] = int(gem_cfg.get("timeout_seconds"))
            except Exception as ex:
                logger.debug(f"Could not read settings from {local_cfg}: {ex}")

        # 3. Check primary settings.json
        if os.path.isfile(self.config_path):
            try:
                with open(self.config_path, "r", encoding="utf-8") as f:
                    cfg = json.load(f)
                    gem_cfg = cfg.get("gemini", {})
                    if "api_key" not in config_data and gem_cfg.get("api_key"):
                        config_data["api_key"] = gem_cfg.get("api_key", "").strip()
                    if "model" not in config_data and gem_cfg.get("model"):
                        config_data["model"] = gem_cfg.get("model", "").strip()
                    if "timeout_seconds" not in config_data and gem_cfg.get("timeout_seconds"):
                        config_data["timeout_seconds"] = int(gem_cfg.get("timeout_seconds"))
            except Exception as ex:
                logger.warning(f"Could not read settings from {self.config_path}: {ex}")

        return config_data

    def analyze_diagnostic(self, diagnostic_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Submits telemetry payload to Gemini and parses structured response.
        Returns a dictionary with 'summary', 'root_causes', 'action_plan', and 'overall_status'.
        """
        if not self.api_key:
            logger.info("No Gemini API key found. Using local rule-based heuristic analysis.")
            return self._generate_local_fallback_analysis(diagnostic_data, reason="No API key configured.")

        prompt = self._build_analysis_prompt(diagnostic_data)

        # 1. Try google-genai official SDK if installed
        try:
            from google import genai
            client = genai.Client(api_key=self.api_key)
            response = client.models.generate_content(
                model=self.model,
                contents=prompt,
            )
            if response and response.text:
                parsed = self._parse_llm_json_response(response.text)
                if parsed:
                    return parsed
        except ImportError:
            logger.debug("google-genai SDK not installed, falling back to direct REST call.")
        except Exception as sdk_ex:
            logger.warning(f"google-genai SDK call failed ({sdk_ex}), attempting REST API fallback...")

        # 2. Direct HTTP REST API Call
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent?key={self.api_key}"
            headers = {"Content-Type": "application/json"}
            
            gen_config: Dict[str, Any] = {
                "temperature": 0.2,
                "maxOutputTokens": 2048,
                "responseMimeType": "application/json",
            }
            # For thinking models (Gemini 2.5/3.x), disable internal reasoning tokens to prevent token exhaustion and timeouts
            if any(token in self.model.lower() for token in ["3.", "2.5", "thinking"]):
                gen_config["thinkingConfig"] = {"thinkingBudget": 0}

            payload = {
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": gen_config,
            }

            resp = requests.post(url, headers=headers, json=payload, timeout=self.timeout_seconds)

            # If the model does not support thinkingConfig and returns 400, retry once without it
            if resp.status_code == 400 and "thinkingConfig" in gen_config:
                logger.debug("Model rejected thinkingConfig, retrying standard payload...")
                gen_config.pop("thinkingConfig", None)
                payload["generationConfig"] = gen_config
                resp = requests.post(url, headers=headers, json=payload, timeout=self.timeout_seconds)

            if resp.status_code == 200:
                resp_json = resp.json()
                candidates = resp_json.get("candidates", [])
                if candidates:
                    finish_reason = candidates[0].get("finishReason", "")
                    raw_text = candidates[0].get("content", {}).get("parts", [{}])[0].get("text", "")
                    parsed = self._parse_llm_json_response(raw_text)
                    if parsed:
                        return parsed
                    if finish_reason == "MAX_TOKENS":
                        return self._generate_local_fallback_analysis(diagnostic_data, reason="Gemini response truncated by token limit.")
                return self._generate_local_fallback_analysis(diagnostic_data, reason="Empty or unstructured Gemini response.")
            elif resp.status_code == 400:
                logger.error(f"Gemini API returned HTTP 400: {resp.text[:120]}")
                return self._generate_local_fallback_analysis(diagnostic_data, reason="Invalid Gemini API key (HTTP 400).")
            elif resp.status_code == 403:
                logger.error(f"Gemini API returned HTTP 403: {resp.text[:120]}")
                return self._generate_local_fallback_analysis(diagnostic_data, reason="Access denied / unauthorized API key (HTTP 403).")
            elif resp.status_code == 404:
                logger.error(f"Gemini API returned HTTP 404: {resp.text[:120]}")
                return self._generate_local_fallback_analysis(diagnostic_data, reason=f"Gemini model not found ({self.model}) (HTTP 404).")
            elif resp.status_code == 429:
                logger.warning("Gemini API quota exceeded (HTTP 429).")
                return self._generate_local_fallback_analysis(diagnostic_data, reason="Gemini API quota exhausted (HTTP 429).")
            elif resp.status_code >= 500:
                logger.error(f"Gemini API server error HTTP {resp.status_code}: {resp.text[:120]}")
                return self._generate_local_fallback_analysis(diagnostic_data, reason=f"Google Gemini server error (HTTP {resp.status_code}).")
            else:
                logger.error(f"Gemini API returned HTTP {resp.status_code}: {resp.text[:120]}")
                return self._generate_local_fallback_analysis(diagnostic_data, reason=f"Gemini API HTTP {resp.status_code} error.")

        except requests.Timeout:
            logger.warning(f"Gemini API request timed out ({self.timeout_seconds}s limit).")
            return self._generate_local_fallback_analysis(diagnostic_data, reason=f"Gemini connection timeout ({self.timeout_seconds}s).")
        except requests.ConnectionError as conn_ex:
            logger.warning(f"Connection error calling Gemini API: {conn_ex}")
            return self._generate_local_fallback_analysis(diagnostic_data, reason="No internet connection on Raspberry Pi / Network error.")
        except Exception as ex:
            logger.exception(f"Unexpected error calling Gemini API: {ex}")
            return self._generate_local_fallback_analysis(diagnostic_data, reason=f"Unexpected error connecting to Gemini: {type(ex).__name__}.")

    @staticmethod
    def _extract_switch_audit(data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Return the switch_audit block if the payload belongs to a switch."""
        if not isinstance(data, dict):
            return None
        direct = data.get("switch_audit")
        if isinstance(direct, dict) and direct:
            return direct
        telemetry = data.get("telemetry")
        if isinstance(telemetry, dict):
            nested = telemetry.get("switch_audit")
            if isinstance(nested, dict) and nested:
                return nested
        if str(data.get("device_kind", "")).upper() == "SWITCH":
            return {}
        if str(data.get("os_type", "")).upper().startswith("SWITCH_"):
            return {}
        return None

    @staticmethod
    def _build_switch_raw_excerpt(switch_audit: Dict[str, Any], max_chars: int = 5000) -> Dict[str, str]:
        """
        Extract a bounded excerpt of `raw_commands` for partial/fallback profiles
        (TP-Link, HPE, Generic), allowing Gemini to inspect CLI output directly
        without exceeding token limits.
        """
        raw_cmds = switch_audit.get("raw_commands")
        if not isinstance(raw_cmds, dict) or not raw_cmds:
            return {}
        excerpt: Dict[str, str] = {}
        remaining = max_chars
        per_cmd_cap = max(400, max_chars // max(1, len(raw_cmds)))
        for key, val in raw_cmds.items():
            text = str(val or "").strip()
            if not text or remaining <= 0:
                continue
            chunk = text[: min(per_cmd_cap, remaining)]
            if len(text) > len(chunk):
                chunk = f"{chunk}\n...[truncated]"
            excerpt[str(key)] = chunk
            remaining -= len(chunk)
        return excerpt

    def _build_switch_analysis_prompt(self, data: Dict[str, Any], switch_audit: Dict[str, Any]) -> str:
        """Build a specialized prompt for network switches (L1/L2/L3, PoE, STP, MAC, VLANs)."""
        # Exclude bulky raw_commands so we do not saturate LLM context, except for partial/fallback support
        compact_audit = {
            k: v for k, v in switch_audit.items() if k != "raw_commands"
        }
        category_key = str(compact_audit.get("category") or "GENERAL").upper()
        category_label = str(
            compact_audit.get("category_label")
            or data.get("category")
            or "GENERAL ISSUES"
        )
        vendor_name = str(compact_audit.get("vendor_name") or data.get("os_type") or "SWITCH")
        support_level = str(compact_audit.get("support_level") or "full").lower()

        if support_level in ("partial", "fallback"):
            excerpt = self._build_switch_raw_excerpt(switch_audit, max_chars=5000)
            if excerpt:
                compact_audit["raw_excerpt"] = excerpt

        focus_map: Dict[str, str] = {
            "VLANS_TRUNKS": (
                "PRIORITY FOCUS (VLANS & TRUNKS):\n"
                "- Check for Native VLAN mismatches between trunks and syslog events.\n"
                "- Detect active local VLANs NOT allowed on trunk links, suspended VLANs, "
                "dynamic DTP trunks, and user ports left in default VLAN 1.\n"
                "- Evaluate VTP mode and configuration revision where applicable."
            ),
            "MAC_TABLE": (
                "PRIORITY FOCUS (MAC TABLE & PORT-SECURITY):\n"
                "- Detect MAC flapping in syslog and duplicate MAC addresses across multiple ports in the same VLAN (CRIT).\n"
                "- Identify non-trunk access ports with multiple MAC addresses (possible unauthorized mini-switch/hub).\n"
                "- Evaluate CAM table saturation and any Port-Security violations or blocks."
            ),
            "STP": (
                "PRIORITY FOCUS (SPANNING TREE & L2 LOOPS):\n"
                "- Evaluate inconsistent ports (PVID_Inc, Root_Inc, Loop_Inc) and err-disabled blocks caused by BPDU Guard / Loopback Detection (CRIT).\n"
                "- Analyze recent topology change storms (TCN), specifying VLAN and originating port.\n"
                "- Check whether this switch acts as local Root Bridge and whether that fits its role."
            ),
            "INTERFACES": (
                "PRIORITY FOCUS (PORTS, LAYER 1, LACP & SFP OPTICS):\n"
                "- Evaluate degraded or down EtherChannel/LACP groups and suspended/down members.\n"
                "- Analyze optical DOM/DDM telemetry for SFP/SFP+ transceivers (RX/TX power and temperature outside thresholds).\n"
                "- Correlate CRC/FCS errors, half-duplex links, Gigabit ports degraded to 10/100 Mbps, and CDP/LLDP neighbors."
            ),
            "POE": (
                "PRIORITY FOCUS (POE & POWER):\n"
                "- Evaluate usage against total budget (>85% WARN, >95% CRIT), faulty/power-deny ports, and PoE police overdraw events (overdrawn = CRIT).\n"
                "- Check PSU status, ILPOWER syslog events, and manually disabled PoE ports."
            ),
            "DHCP_L3": (
                "PRIORITY FOCUS (DHCP SNOOPING, DAI, ARP & L3 MANAGEMENT):\n"
                "- If DHCP Snooping is active with no trusted port, classify it immediately as CRIT (blocks legitimate DHCP).\n"
                "- Evaluate packets dropped by DHCP Snooping (possible Rogue DHCP) or Dynamic ARP Inspection (DAI).\n"
                "- Check management SVIs, default-gateway presence, incomplete ARP entries, and multi-IP MACs."
            ),
        }
        focus_directives = focus_map.get(category_key, "")
        focus_block = f"\n{focus_directives}\n" if focus_directives else ""
        data_str = json.dumps(compact_audit, indent=2, ensure_ascii=False)

        return f"""You are a Principal Enterprise Network & Switching Engineer (CCIE / L1-L3 infrastructure). Analyze the following serial console telemetry collected by the REI field device for the switch ({vendor_name}), focusing on diagnostic category: {category_label}. Respond in English.

SWITCH TELEMETRY:
{data_str}
{focus_block}
CRITICAL ANALYSIS DIRECTIVES:
1. Physical & Chassis Health:
   - Evaluate fans, temperature, power supplies (PSU), CPU load, and memory usage when present. Any fan/PSU fault or critical temperature is CRIT.
2. Ports, Layer 1/2 & Errors:
   - Detect err-disabled ports and state the exact reason (bpduguard, psecure-violation, link-flap, etc.).
   - Analyze CRC/FCS/Align/Rcv errors on active interfaces and half-duplex links (possible bad cable, SFP transceiver, or duplex mismatch).
   - Check uplink status (especially 10G SFP+) and CDP/LLDP neighbors.
3. PoE Power:
   - If the switch supports PoE, evaluate usage against total budget (>85% is WARN) and immediately report any faulty/power-deny PoE port as CRIT.
4. Switching, VLANs, MAC & STP Stability:
   - Review Spanning Tree mode, Root Bridge, TCN changes, STP inconsistencies, Native VLAN mismatches, missing trunk VLANs, MAC flapping, multi-MAC access ports, Port-Security violations, and critical syslog events.
   - If `raw_excerpt` is present (partial or generic profile), also extract findings directly from the captured CLI output.
5. Action Plan:
   - Provide exact verification and remediation CLI commands matching the detected vendor ({vendor_name}).

Respond in English ONLY with a valid JSON object matching this exact structure:
{{
  "summary": "2-to-3 line executive summary of switch health, critical faults, and severity.",
  "overall_status": "OK" | "WARN" | "CRIT",
  "root_causes": [
    "Identified root cause 1 (naming subsystem: Chassis, PoE, Layer 1/2, VLANs, MAC Table, STP, or Security)",
    "Identified root cause 2"
  ],
  "action_plan": [
    "Exact CLI command or technical verification/remediation step 1",
    "Recommended CLI command or technical action 2"
  ]
}}"""

    def _build_analysis_prompt(self, data: Dict[str, Any]) -> str:
        """Build a category-specialized prompt for Windows/Linux endpoints or switches."""
        switch_audit = self._extract_switch_audit(data)
        if switch_audit is not None:
            return self._build_switch_analysis_prompt(data, switch_audit)

        from plugins.endpoints.base import normalize_endpoint_category

        cat_enum = normalize_endpoint_category(data.get("category") or data.get("category_label") or "GENERAL")
        category_key = cat_enum.value
        os_label = str(data.get("os_type") or "ENDPOINT").upper()

        focus_map: Dict[str, str] = {
            "RENDIMIENTO": (
                "PRIORITY FOCUS (PERFORMANCE & BOTTLENECKS):\n"
                "- Identify the specific processes saturating CPU or RAM (top_cpu_procs / top_ram_procs).\n"
                "- Evaluate excessive uptime (>14 days / Fast Startup), Swap/PageFile usage (>50% WARN, >85% CRIT), "
                "restrictive power plan, I/O-blocked processes (D state), OOM-kills, and excessive auto-startup items.\n"
                "- Suggest safe diagnostic/mitigation commands to free resources and optimize startup."
            ),
            "ESTABILIDAD": (
                "PRIORITY FOCUS (STABILITY, CRASHES & FAULTS):\n"
                "- Prioritize as CRIT any recent BSOD/minidump, unexpected shutdown (Kernel-Power 41 / 6008), "
                "kernel panic, or read-only filesystem remount (ro).\n"
                "- Correlate application crashes (Event 1000/1002 or coredumps/segfaults), PnP driver errors "
                "(ConfigManagerErrorCode), failed services, and pending update reboots."
            ),
            "ALMACENAMIENTO": (
                "PRIORITY FOCUS (STORAGE & LOGICAL USAGE):\n"
                "- Analyze partitions with low free space (<15% WARN, <5% CRIT) and inode exhaustion (>85% WARN, >95% CRIT).\n"
                "- Highlight which specific folders (heavy_folders, caches, temp files, recycle bin, or deleted open files lsof +L1) "
                "explain usage and suggest safe cleanup actions without deleting unbacked-up user data.\n"
                "- Flag any disk/NTFS/ext4 errors or read-only remounted partitions as CRIT."
            ),
            "PERIFERICOS": (
                "PRIORITY FOCUS (PERIPHERALS, PRINTING & MULTIMEDIA):\n"
                "- If the print service (Spooler / cups) is stopped while printers are configured, classify as CRIT.\n"
                "- Detect Offline/Error printers, stuck print queue jobs (print_jobs), PnP device errors "
                "(ConfigManagerErrorCode) or USB kernel errors, and missing audio/camera/display devices."
            ),
            "DOMINIO": (
                "PRIORITY FOCUS (DOMAIN, IDENTITY & CORPORATE ACCESS):\n"
                "- Immediately classify as CRIT a temporary user profile (TEMP), unsynced clock or drift >300s "
                "on a domain-joined host (breaks Kerberos/SSO/TLS), or a down sssd/winbind service while domain-joined.\n"
                "- Evaluate AD/Entra ID join state (SSO/PRT), unreachable network drives, corporate proxy, VPN tunnels, "
                "and expired or soon-to-expire (<30 days) personal certificates."
            ),
            "GENERAL": (
                "PRIORITY FOCUS (GENERAL ANALYSIS / FAST TRIAGE):\n"
                "- Provide a balanced evaluation of CPU, RAM, root/C: disk usage, L7-L2 connectivity, antivirus, uptime, "
                "and early signs of failed services or critical events in the last 24 hours."
            ),
        }
        focus_directives = focus_map.get(category_key, "")
        focus_block = f"\n{focus_directives}\n" if focus_directives else ""

        data_str = json.dumps(data, indent=2, ensure_ascii=False)
        return f"""You are a Principal Network, IT Infrastructure, Hardware Diagnostics, and Cybersecurity Engineer. Analyze the following host telemetry ({os_label}) collected by the REI field device for category: {category_key}. Respond in English.

COLLECTED TELEMETRY:
{data_str}
{focus_block}
CRITICAL ANALYSIS DIRECTIVES:
1. Connect the Dots Across the Network (Top-Down OSI Model):
   - If Layer 7 fails (DNS resolution or HTTP traffic), determine whether the root cause is Layer 3 (packet loss, default route, Gateway/Internet ping), Layer 2 (DHCP failure, APIPA 169.254 address, weak Wi-Fi signal < 40%, ARP conflict), or Layer 1 (unplugged cable, carrier down, 100M link degradation).
   - Pinpoint the fault domain: is it an ENDPOINT issue (driver, adapter, wrong static IP, unauthenticated captive portal) or an INFRASTRUCTURE issue (exhausted DHCP pool, switch down, DNS outage, ISP outage)?
2. Audit Hardware, Performance, Stability, Storage, Peripherals, and Domain Subsystems when present:
   - Storage & SMART Health: If any physical drive predicts SMART failure (PredictFailure / smart_fail), mark it CRITICAL immediately and prioritize backup.
   - Disk Space & Inodes: Warn if any partition has < 10% free (>90% used) or inodes >85%; mark CRITICAL if < 5% free (>95% used), inodes >95%, or read-only mount (ro).
   - Processor, Thermals & Performance: Correlate CPU, temperature (>80°C throttling), RAM (>90%), Swap/PageFile (>85%), top processes, and high uptime.
   - Stability, Peripherals & Domain: Highlight BSOD/unexpected shutdowns, failed services, stuck print queues, PnP errors, temporary profiles, NTP clock drift, or expiring certificates.
   - If `limited_checks` indicates probes without admin/root privileges, do NOT treat that as a critical system failure; mention it only as an informational note if relevant.
3. Audit Security, Threats & Possible Malware (DFIR Triage) when `malware_audit` is present:
   - Endpoint defenses, suspicious processes, persistence, C2 sockets, hosts file hijacking, and recent temporary artifacts.
4. Provide actionable technical remediation commands tailored to the detected OS (PowerShell / WMI / w32tm / dsregcmd for Windows; bash / ip / systemctl / journalctl / du / lpstat / timedatectl for Linux).

Respond in English ONLY with a valid JSON object matching this exact structure:
{{
  "summary": "2-to-3 line executive summary of host health within the audited scope, naming main causes and severity.",
  "overall_status": "OK" | "WARN" | "CRIT",
  "root_causes": [
    "Identified root cause 1 (naming affected subsystem)",
    "Identified root cause 2"
  ],
  "action_plan": [
    "Terminal command or technical action 1 to resolve the issue",
    "Recommended terminal command or technical action 2"
  ]
}}"""

    def _parse_llm_json_response(self, text: str) -> Optional[Dict[str, Any]]:
        """Extracts and parses JSON object from LLM response text."""
        try:
            # Look for JSON object enclosed in {...}
            match = re.search(r"\{.*\}", text, re.DOTALL)
            if match:
                clean_json_str = match.group(0).strip()
                data = json.loads(clean_json_str)
                if "summary" in data and "action_plan" in data:
                    return {
                        "summary": str(data.get("summary", "")).strip(),
                        "overall_status": str(data.get("overall_status", "OK")).upper(),
                        "root_causes": list(data.get("root_causes", [])),
                        "action_plan": list(data.get("action_plan", [])),
                    }
        except Exception as ex:
            logger.warning(f"Failed to parse LLM JSON: {ex} (Raw text: {text[:100]}...)")
        return None

    def _generate_switch_local_fallback_analysis(
        self,
        data: Dict[str, Any],
        switch_audit: Dict[str, Any],
        reason: str = "",
    ) -> Dict[str, Any]:
        """Local rule-based heuristic analysis for switches when Gemini is unavailable."""
        identity = switch_audit.get("identity", {}) if isinstance(switch_audit.get("identity"), dict) else {}
        health = switch_audit.get("health", {}) if isinstance(switch_audit.get("health"), dict) else {}
        env = health.get("environment", {}) if isinstance(health.get("environment"), dict) else {}
        cpu = health.get("cpu", {}) if isinstance(health.get("cpu"), dict) else {}
        mem = health.get("memory", {}) if isinstance(health.get("memory"), dict) else {}
        poe = switch_audit.get("poe", {}) if isinstance(switch_audit.get("poe"), dict) else {}
        ifaces = switch_audit.get("interfaces", {}) if isinstance(switch_audit.get("interfaces"), dict) else {}
        logs = switch_audit.get("logging", {}) if isinstance(switch_audit.get("logging"), dict) else {}

        hostname = str(identity.get("hostname") or data.get("hostname") or "Switch")
        vendor = str(switch_audit.get("vendor_name") or data.get("os_type") or "SWITCH")
        category = str(switch_audit.get("category_label") or data.get("category") or "GENERAL ISSUES")

        root_causes: List[str] = []
        action_plan: List[str] = []
        status = "OK"

        # 1. Environmental health (fans, temperature, PSU)
        for issue in env.get("issues", []) if isinstance(env.get("issues"), list) else []:
            issue_str = str(issue)
            root_causes.append(f"[Chassis] {issue_str}")
            action_plan.append("Check rack cooling, power supplies, and run: show env all")
            if any(k in issue_str.upper() for k in ("FAIL", "FAULT", "CRIT", "RED")):
                status = "CRIT"
            elif status != "CRIT":
                status = "WARN"

        # 2. err-disabled ports
        err_dis = ifaces.get("err_disabled", []) if isinstance(ifaces.get("err_disabled"), list) else []
        for entry in err_dis[:5]:
            if isinstance(entry, dict):
                p = entry.get("port", "port")
                rsn = entry.get("reason", "err-disabled")
                root_causes.append(f"[Interfaces] Port {p} blocked in err-disabled (reason: {rsn})")
                action_plan.append(
                    f"Fix root cause ({rsn}) on {p} and re-enable: interface {p} -> shutdown / no shutdown"
                )
                status = "CRIT"

        # 3. PoE (faults or budget saturation)
        faulty_poe = poe.get("faulty_ports", []) if isinstance(poe.get("faulty_ports"), list) else []
        for fp in faulty_poe[:4]:
            if isinstance(fp, dict):
                p = fp.get("port", "port")
                op = fp.get("oper", "faulty")
                root_causes.append(f"[PoE] PoE power fault on {p} (state: {op})")
                action_plan.append(f"Inspect cabling/device on {p} and check: show power inline {p} detail")
                status = "CRIT"

        poe_pct = poe.get("usage_pct")
        if isinstance(poe_pct, (int, float)) and poe_pct >= 85.0:
            root_causes.append(f"[PoE] Usage approaching budget limit ({poe_pct}%)")
            action_plan.append("Review per-port draw with 'show power inline' and redistribute PoE loads")
            if status != "CRIT":
                status = "WARN"

        # 4. CPU & Memory
        cpu_5m = cpu.get("cpu_5m")
        if isinstance(cpu_5m, (int, float)) and cpu_5m >= 85:
            root_causes.append(f"[CPU] Critical CPU load ({cpu_5m}% over 5 min)")
            action_plan.append("Identify busy processes with: show processes cpu sorted")
            status = "CRIT"
        elif isinstance(cpu_5m, (int, float)) and cpu_5m >= 70:
            root_causes.append(f"[CPU] High CPU load ({cpu_5m}% over 5 min)")
            action_plan.append("Monitor control-plane load with: show processes cpu history")
            if status != "CRIT":
                status = "WARN"

        mem_pct = mem.get("usage_pct")
        if isinstance(mem_pct, (int, float)) and mem_pct >= 90.0:
            root_causes.append(f"[Memory] High switch memory usage ({mem_pct}%)")
            action_plan.append("Inspect memory allocation with: show processes memory sorted")
            if status != "CRIT":
                status = "WARN"

        # 5. CRC/FCS errors & Half-Duplex
        err_counters = ifaces.get("error_counters", []) if isinstance(ifaces.get("error_counters"), list) else []
        for ec in err_counters[:3]:
            if isinstance(ec, dict) and int(ec.get("total", 0)) >= 10:
                p = ec.get("port", "port")
                tot = ec.get("total", 0)
                fcs = ec.get("fcs", 0)
                root_causes.append(f"[Layer 1/2] Port {p} accumulated {tot} frame errors (FCS/CRC: {fcs})")
                action_plan.append(f"Inspect patch cord/transceiver on {p} and check: show interface {p}")
                if status != "CRIT":
                    status = "WARN"

        hd_ports = ifaces.get("half_duplex_ports", []) if isinstance(ifaces.get("half_duplex_ports"), list) else []
        if hd_ports:
            p_list = ", ".join(str(p.get("port", "")) for p in hd_ports[:4] if isinstance(p, dict))
            root_causes.append(f"[Duplex] Ports negotiated in half-duplex: {p_list}")
            action_plan.append("Align speed/duplex auto-negotiation on both link ends")
            if status != "CRIT":
                status = "WARN"

        # 5b. VLANs & Trunks (Native VLAN mismatch, suspended or missing trunk VLANs)
        switching = switch_audit.get("switching", {}) if isinstance(switch_audit.get("switching"), dict) else {}
        vlans = switching.get("vlans", {}) if isinstance(switching.get("vlans"), dict) else {}
        trunks = switching.get("trunks", {}) if isinstance(switching.get("trunks"), dict) else {}
        mac_tbl = switching.get("mac_table", {}) if isinstance(switching.get("mac_table"), dict) else {}
        l2_sec = switching.get("l2_security", {}) if isinstance(switching.get("l2_security"), dict) else {}
        psec = l2_sec.get("port_security", {}) if isinstance(l2_sec.get("port_security"), dict) else {}
        stp = switching.get("stp", {}) if isinstance(switching.get("stp"), dict) else {}

        nm_events = trunks.get("native_mismatch_events", []) if isinstance(trunks.get("native_mismatch_events"), list) else []
        if nm_events:
            root_causes.append(f"[VLANs/Trunks] Native VLAN mismatch detected ({len(nm_events)} syslog event(s))")
            action_plan.append("Align native VLAN on both trunk ends and verify with: show interfaces trunk")
            status = "CRIT"
        elif isinstance(trunks.get("native_vlans"), list) and len(trunks["native_vlans"]) > 1:
            natives = ", ".join(str(n) for n in trunks["native_vlans"])
            root_causes.append(f"[VLANs/Trunks] Inconsistent native VLAN across trunks ({natives})")
            action_plan.append("Standardize 'switchport trunk native vlan' across switch trunk links")
            if status != "CRIT":
                status = "WARN"

        susp_vlans = vlans.get("suspended_vlans", []) if isinstance(vlans.get("suspended_vlans"), list) else []
        if susp_vlans:
            sv = ", ".join(str(v.get("id", "")) for v in susp_vlans[:4] if isinstance(v, dict))
            root_causes.append(f"[VLANs] Suspended or unsupported VLAN(s): {sv}")
            action_plan.append("Re-activate required VLANs and verify trunk propagation")
            if status != "CRIT":
                status = "WARN"

        miss_trunks = trunks.get("missing_on_trunks", []) if isinstance(trunks.get("missing_on_trunks"), list) else []
        if miss_trunks:
            sample_m = ", ".join(f"VLAN {m.get('vlan_id')}" for m in miss_trunks[:4] if isinstance(m, dict))
            root_causes.append(f"[Trunks] Local VLAN(s) not allowed on trunk links: {sample_m}")
            action_plan.append("Add missing VLANs with: switchport trunk allowed vlan add <id>")
            if status != "CRIT":
                status = "WARN"

        # 5c. MAC Table & Port-Security
        flaps = mac_tbl.get("macflap_events", []) if isinstance(mac_tbl.get("macflap_events"), list) else []
        if flaps:
            root_causes.append(f"[MAC Table] Active MAC flapping ({len(flaps)} syslog event(s))")
            action_plan.append("Investigate L2 loop or duplicate bridge across ports reported in MACFLAP")
            status = "CRIT"

        dup_macs = mac_tbl.get("duplicate_macs", []) if isinstance(mac_tbl.get("duplicate_macs"), list) else []
        if dup_macs:
            root_causes.append(f"[MAC Table] {len(dup_macs)} duplicate MAC address(es) on multiple ports")
            action_plan.append("Trace duplicate MAC origin with: show mac address-table address <mac>")
            status = "CRIT"

        viol_ports = psec.get("violation_ports", []) if isinstance(psec.get("violation_ports"), list) else []
        if viol_ports:
            vp_txt = ", ".join(str(p.get("port", "")) for p in viol_ports[:4] if isinstance(p, dict))
            root_causes.append(f"[Port-Security] Security violations detected on: {vp_txt}")
            action_plan.append("Audit connected devices and run: show port-security interface <port>")
            status = "CRIT"

        multi_mac = mac_tbl.get("multi_mac_access_ports", []) if isinstance(mac_tbl.get("multi_mac_access_ports"), list) else []
        if multi_mac:
            mm_txt = ", ".join(
                f"{p.get('port')} ({p.get('count')} MACs)" for p in multi_mac[:3] if isinstance(p, dict)
            )
            root_causes.append(f"[MAC Table] Access port(s) with multiple MACs (possible mini-switch): {mm_txt}")
            action_plan.append("Check for an unmanaged switch or bridge-mode AP connected to the port")
            if status != "CRIT":
                status = "WARN"

        # 5d. Advanced Spanning Tree (inconsistent ports & TCN storms)
        inc_ports = stp.get("inconsistent_ports", []) if isinstance(stp.get("inconsistent_ports"), list) else []
        if inc_ports:
            ip_txt = ", ".join(
                f"{p.get('port')} ({p.get('reason')})" for p in inc_ports[:3] if isinstance(p, dict)
            )
            root_causes.append(f"[STP] {len(inc_ports)} inconsistent STP port(s): {ip_txt}")
            action_plan.append("Resolve PVID/Root/Loop Guard inconsistency and verify: show spanning-tree inconsistentports")
            status = "CRIT"

        tcn = stp.get("tcn", {}) if isinstance(stp.get("tcn"), dict) else {}
        unstable_tcn = tcn.get("unstable_vlans", []) if isinstance(tcn.get("unstable_vlans"), list) else []
        if unstable_tcn:
            top_u = unstable_tcn[0] if isinstance(unstable_tcn[0], dict) else {}
            root_causes.append(
                f"[STP] Recent topology instability (TCN) on {len(unstable_tcn)} VLAN(s) "
                f"(e.g. {top_u.get('vlan', 'VLAN')}: {top_u.get('topology_changes', 0)} changes)"
            )
            action_plan.append("Enable PortFast/Edge on user ports and stabilize flapping links")
            if status != "CRIT":
                status = "WARN"

        # 5d-bis. EtherChannel/LACP, SFP Optics (DOM), PoE Police & DHCP/L3 (Phase 2)
        lag_list = ifaces.get("lag", []) if isinstance(ifaces.get("lag"), list) else []
        deg_lag = [ch for ch in lag_list if isinstance(ch, dict) and ch.get("degraded")]
        if deg_lag:
            l_txt = ", ".join(f"{ch.get('port_channel')} ({ch.get('flags')})" for ch in deg_lag[:3])
            root_causes.append(f"[EtherChannel/LACP] {len(deg_lag)} degraded LAG group(s): {l_txt}")
            action_plan.append("Inspect Port-Channel members with: show etherchannel summary and show lacp neighbor")
            if any(ch.get("status") != "up" for ch in deg_lag):
                status = "CRIT"
            elif status != "CRIT":
                status = "WARN"

        sfps = ifaces.get("transceivers", []) if isinstance(ifaces.get("transceivers"), list) else []
        for tr in sfps[:4]:
            if not isinstance(tr, dict):
                continue
            tr_st = str(tr.get("status") or "OK").upper()
            if tr_st in ("WARN", "CRIT"):
                al = "; ".join(str(a) for a in (tr.get("alerts") or [])[:2])
                root_causes.append(f"[SFP Optics] {tr.get('port', 'SFP')}: {al}")
                action_plan.append(f"Inspect fiber and transceiver on {tr.get('port')} with: show interfaces {tr.get('port')} transceiver detail")
                if tr_st == "CRIT":
                    status = "CRIT"
                elif status != "CRIT":
                    status = "WARN"

        poe_police = poe.get("police", {}) if isinstance(poe.get("police"), dict) else {}
        overdrawn = poe_police.get("overdrawn_ports", []) if isinstance(poe_police.get("overdrawn_ports"), list) else []
        if overdrawn:
            ov_txt = ", ".join(str(p.get("port", "")) for p in overdrawn[:4] if isinstance(p, dict))
            root_causes.append(f"[PoE Police] PoE overdraw (overdrawn) detected on: {ov_txt}")
            action_plan.append("Check device PoE class and policy with 'show power inline police'")
            status = "CRIT"

        snoop = l2_sec.get("dhcp_snooping", {}) if isinstance(l2_sec.get("dhcp_snooping"), dict) else {}
        dai = l2_sec.get("dai", {}) if isinstance(l2_sec.get("dai"), dict) else {}
        l3_data = switch_audit.get("l3", {}) if isinstance(switch_audit.get("l3"), dict) else {}
        snoop_on = bool(snoop.get("enabled"))
        trust_ports = snoop.get("trusted_ports", []) if isinstance(snoop.get("trusted_ports"), list) else []
        if snoop_on and bool(snoop.get("operational_vlans") or snoop.get("configured_vlans")) and not trust_ports:
            root_causes.append("[DHCP Snooping] Enabled with no trusted port (blocks DHCP assignment)")
            action_plan.append("Configure 'ip dhcp snooping trust' on the uplink toward the DHCP server")
            status = "CRIT"

        snoop_drops = int((snoop.get("stats", {}) if isinstance(snoop.get("stats"), dict) else {}).get("dropped", 0) or 0)
        if snoop_drops > 0:
            root_causes.append(f"[DHCP Snooping] {snoop_drops} DHCP packet(s) dropped on untrusted ports")
            action_plan.append("Audit possible Rogue DHCP with: show ip dhcp snooping statistics")
            if status != "CRIT":
                status = "WARN"

        dai_drops = int(dai.get("total_dropped", 0) or 0)
        if dai_drops > 0:
            root_causes.append(f"[ARP Inspection] DAI dropped {dai_drops} ARP frame(s)")
            action_plan.append("Check bindings and DAI stats with: show ip arp inspection statistics")
            if status != "CRIT":
                status = "WARN"

        if l3_data and l3_data.get("management_interfaces") and not l3_data.get("default_gateway"):
            root_causes.append("[L3 Management] Switch has management SVI without a configured default-gateway")
            action_plan.append("Configure default gateway with: ip default-gateway <GATEWAY_IP>")
            if status != "CRIT":
                status = "WARN"

        # 5e. Incorporate normalized findings emitted by any multi-vendor profile if no causes yet
        raw_findings = switch_audit.get("findings", []) if isinstance(switch_audit.get("findings"), list) else []
        if raw_findings and not root_causes:
            for item in raw_findings[:5]:
                if not isinstance(item, dict):
                    continue
                sev = str(item.get("severity", "INFO")).upper()
                area = str(item.get("area", "Switch"))
                msg = str(item.get("message", "")).strip()
                rec = str(item.get("recommendation", "")).strip()
                if msg:
                    root_causes.append(f"[{area}] {msg}")
                if rec and rec not in action_plan:
                    action_plan.append(rec)
                if sev == "CRIT":
                    status = "CRIT"
                elif sev == "WARN" and status != "CRIT":
                    status = "WARN"

        # 6. Critical syslog events if no findings yet
        crit_logs = logs.get("critical_events", []) if isinstance(logs.get("critical_events"), list) else []
        if crit_logs and not root_causes:
            root_causes.append(f"[Logs] {len(crit_logs)} relevant event(s) logged in recent syslog")
            action_plan.append("Inspect recent events in detail with: show logging")
            if status != "CRIT":
                status = "WARN"

        if not root_causes:
            root_causes.append(
                f"Switch {hostname} nominal. No err-disabled ports, PoE faults, or hardware alerts."
            )
            action_plan.append("Maintain configuration backups and preventive interface monitoring.")

        summary_suffix = f" [{reason}]" if reason else ""
        summary = f"Switch Diagnostic {hostname} ({vendor} - {category}): Status {status}.{summary_suffix}"
        return {
            "summary": summary,
            "overall_status": status,
            "root_causes": root_causes,
            "action_plan": action_plan,
        }

    def _generate_local_fallback_analysis(self, data: Dict[str, Any], reason: str = "") -> Dict[str, Any]:
        """
        Rule-based heuristic fallback analysis when Gemini API is unreachable.
        Evaluates the network stack layer by layer (OSI Top-Down) and all hardware subsystems.
        """
        switch_audit = self._extract_switch_audit(data)
        if switch_audit is not None:
            return self._generate_switch_local_fallback_analysis(data, switch_audit, reason=reason)
        telemetry = data.get("telemetry", {}) if isinstance(data.get("telemetry"), dict) else {}
        osi = data.get("osi_network") or telemetry.get("osi_network") or telemetry.get("osi", {})
        osi = osi if isinstance(osi, dict) else {}
        hw = data.get("hardware") or telemetry.get("hardware", {})
        hw = hw if isinstance(hw, dict) else {}
        hw_audit = data.get("hardware_audit") or telemetry.get("hardware_audit", {})
        hw_audit = hw_audit if isinstance(hw_audit, dict) else {}
        malware_audit = data.get("malware_audit") or telemetry.get("malware_audit", {})
        malware_audit = malware_audit if isinstance(malware_audit, dict) else {}
        perf_audit = data.get("performance_audit") or telemetry.get("performance_audit", {})
        perf_audit = perf_audit if isinstance(perf_audit, dict) else {}
        stab_audit = data.get("stability_audit") or telemetry.get("stability_audit", {})
        stab_audit = stab_audit if isinstance(stab_audit, dict) else {}
        stor_audit = data.get("storage_audit") or telemetry.get("storage_audit", {})
        stor_audit = stor_audit if isinstance(stor_audit, dict) else {}
        periph_audit = data.get("peripherals_audit") or telemetry.get("peripherals_audit", {})
        periph_audit = periph_audit if isinstance(periph_audit, dict) else {}
        dom_audit = data.get("domain_audit") or telemetry.get("domain_audit", {})
        dom_audit = dom_audit if isinstance(dom_audit, dict) else {}
        os_type = str(data.get("os_type", "")).upper()
        category = str(data.get("category", "")).upper()

        root_causes: List[str] = []
        action_plan: List[str] = []
        status = "OK"

        # 1. Check Hardware (CPU & RAM)
        cpu_usage = telemetry.get("cpu_percent") or telemetry.get("cpu_usage")
        if cpu_usage is None and hw_audit.get("cpu"):
            cpu_usage = hw_audit["cpu"].get("load_pct")
        if cpu_usage and isinstance(cpu_usage, (int, float)) and cpu_usage > 90:
            root_causes.append(f"[Hardware] Critical CPU usage at {cpu_usage}%")
            cmd = "Get-Process | Sort-Object CPU -Descending | Select-Object -First 5" if os_type == "WINDOWS" else "top -b -n 1 | head -n 15"
            action_plan.append(f"Identify processes saturating CPU: {cmd}")
            status = "WARN"

        mem_usage = telemetry.get("ram_percent") or telemetry.get("ram_usage")
        if mem_usage is None and hw_audit.get("memory"):
            mem_usage = hw_audit["memory"].get("usage_pct")
        if mem_usage and isinstance(mem_usage, (int, float)) and mem_usage > 90:
            root_causes.append(f"[Hardware] RAM saturation ({mem_usage}%)")
            action_plan.append("Restart services or expand host RAM")
            status = "WARN"

        # 1.1 CPU Thermals & Throttling
        cpu_info = hw_audit.get("cpu", {}) if isinstance(hw_audit.get("cpu"), dict) else {}
        cpu_temp = cpu_info.get("temp_c") or telemetry.get("cpu_temp_c")
        if cpu_temp is not None:
            try:
                temp_val = float(cpu_temp)
                if temp_val > 85:
                    root_causes.append(f"[Thermal] Critical CPU temperature ({temp_val}°C): Risk of thermal throttling and shutdown")
                    action_plan.append("Clean fans/heatsink and replace thermal paste")
                    status = "CRIT"
                elif temp_val > 75:
                    root_causes.append(f"[Thermal] Elevated processor temperature ({temp_val}°C)")
                    action_plan.append("Verify chassis airflow and thermal load")
                    if status != "CRIT":
                        status = "WARN"
            except (ValueError, TypeError):
                pass

        # 1.2 Storage & SMART Health
        storage_info = hw_audit.get("storage", {}) if isinstance(hw_audit.get("storage"), dict) else {}
        p_drives = storage_info.get("physical_drives", []) if isinstance(storage_info.get("physical_drives"), list) else []
        for pd in p_drives:
            if isinstance(pd, dict) and pd.get("smart_fail") is True:
                d_name = pd.get("model") or pd.get("name") or "Storage drive"
                root_causes.append(f"[Storage] Predictive SMART failure on drive {d_name}. Imminent failure.")
                action_plan.append(f"Back up data immediately and replace drive {d_name}.")
                status = "CRIT"

        vols = storage_info.get("volumes", []) if isinstance(storage_info.get("volumes"), list) else []
        for v in vols:
            if isinstance(v, dict):
                d_id = v.get("drive") or v.get("mount") or "Volume"
                free_pct = v.get("free_pct")
                use_pct = v.get("use_pct")
                try:
                    if free_pct is not None:
                        f_pct = float(free_pct)
                        if f_pct < 5:
                            root_causes.append(f"[Storage] Critical space on volume {d_id} (< 5% free)")
                            action_plan.append(f"Free up space urgently on drive {d_id}")
                            status = "CRIT"
                        elif f_pct < 10:
                            root_causes.append(f"[Storage] Low free space on volume {d_id} (< 10% free)")
                            action_plan.append(f"Clean temporary files and prune volume {d_id}")
                            if status != "CRIT":
                                status = "WARN"
                    elif use_pct is not None:
                        u_pct = float(str(use_pct).replace("%", ""))
                        if u_pct > 95:
                            root_causes.append(f"[Storage] Critical space on mount {d_id} ({u_pct}% used)")
                            action_plan.append(f"Free up space on partition {d_id}")
                            status = "CRIT"
                        elif u_pct > 90:
                            root_causes.append(f"[Storage] Partition nearly full on {d_id} ({u_pct}% used)")
                            action_plan.append(f"Clean logs and files on {d_id}")
                            if status != "CRIT":
                                status = "WARN"
                except (ValueError, TypeError):
                    pass

        # 1.3 Battery Status
        bat_info = hw_audit.get("battery") if isinstance(hw_audit.get("battery"), dict) else None
        if bat_info and bat_info.get("present"):
            b_ch = bat_info.get("charge_pct")
            b_st = str(bat_info.get("status", "")).lower()
            try:
                if b_ch is not None and float(b_ch) < 10 and ("discharg" in b_st or "descarg" in b_st):
                    root_causes.append(f"[Power] Critical battery level ({b_ch}%) without AC power")
                    action_plan.append("Connect AC power adapter immediately")
                    if status != "CRIT":
                        status = "WARN"
            except (ValueError, TypeError):
                pass

        # 2. Check OSI Layer 1 & 2 (Physical & Data Link)
        l1 = osi.get("l1_physical", {}) if isinstance(osi.get("l1_physical"), dict) else {}
        l2 = osi.get("l2_datalink", {}) if isinstance(osi.get("l2_datalink"), dict) else {}
        carrier = l1.get("carrier") or l1.get("link_carrier")
        oper_st = str(l1.get("status") or l1.get("operstate") or "").upper()
        if str(carrier) in ("0", "False", "false") or oper_st == "DOWN":
            root_causes.append("[L1 Physical] Network interface down or cable disconnected")
            action_plan.append("Verify RJ45 cable physical connection or enable the network adapter")
            status = "CRIT"

        wifi = l2.get("wifi", {}) if isinstance(l2.get("wifi"), dict) else {}
        wifi_sig = wifi.get("signal_pct") or wifi.get("signal")
        if wifi_sig is not None:
            try:
                sig_val = int(wifi_sig)
                if sig_val < 35:
                    root_causes.append(f"[L2 Data Link] Weak Wi-Fi signal ({sig_val}%), high probability of packet loss")
                    action_plan.append("Move the host closer to the Access Point or switch to 5 GHz band")
                    if status != "CRIT":
                        status = "WARN"
            except (ValueError, TypeError):
                pass

        # 3. Check OSI Layer 3 (Network, IP, Gateway, Ping)
        l3 = osi.get("l3_network", {}) if isinstance(osi.get("l3_network"), dict) else {}
        ip_addr = str(l3.get("ip") or telemetry.get("ip") or "")
        if "169.254." in ip_addr:
            root_causes.append("[L3 Network] APIPA address (169.254.x.x): DHCP negotiation failure")
            dhcp_cmd = "ipconfig /renew" if os_type == "WINDOWS" else "sudo dhclient -r && sudo dhclient"
            action_plan.append(f"Renew DHCP lease: {dhcp_cmd} or check DHCP server")
            status = "CRIT"

        ping_gw = l3.get("ping_gateway") if "ping_gateway" in l3 else telemetry.get("ping_gateway")
        if ping_gw is False:
            root_causes.append("[L3 Network] Default Gateway does not respond to ICMP ping")
            gw_cmd = "Test-Connection (Get-NetRoute -DestinationPrefix '0.0.0.0/0').NextHop" if os_type == "WINDOWS" else "ip route show default"
            action_plan.append(f"Verify route and link toward Gateway: {gw_cmd}")
            status = "CRIT"

        ping_ext = l3.get("ping_internet") if "ping_internet" in l3 else telemetry.get("ping_internet")
        if ping_gw is True and ping_ext is False:
            root_causes.append("[L3 Network] Gateway responds but there is no Internet access (8.8.8.8)")
            action_plan.append("Check router WAN connection or ISP link state")
            status = "CRIT"

        # 4. Check OSI Layer 7 (Application: DNS & Captive Portal)
        l7 = osi.get("l7_application", {}) if isinstance(osi.get("l7_application"), dict) else {}
        captive = l7.get("captive_portal") or l7.get("captive_portal_detected")
        if captive:
            root_causes.append("[L7 Application] Captive portal detected blocking outbound web traffic")
            action_plan.append("Open a web browser on the host to sign in to the network portal")
            if status != "CRIT":
                status = "WARN"

        dns_ok = l7.get("dns_ok") if "dns_ok" in l7 else l7.get("dns_resolution_ok")
        if dns_ok is False:
            if ping_ext is True:
                root_causes.append("[L7 Application] DNS resolution failure while external IP connectivity works")
                dns_cmd = "Set-DnsClientServerAddress -InterfaceAlias '*' -ServerAddresses 8.8.8.8,1.1.1.1" if os_type == "WINDOWS" else "echo 'nameserver 8.8.8.8' | sudo tee /etc/resolv.conf"
                action_plan.append(f"Switch DNS servers to public resolvers (8.8.8.8 / 1.1.1.1): {dns_cmd}")
            else:
                root_causes.append("[L7 Application] DNS resolution failure due to lack of network reachability")
                action_plan.append("Resolve Layer 3 connectivity before troubleshooting name resolution")
            status = "CRIT"

        # 5. Check Malware / Threat Analysis
        is_malware_scan = bool("MALWARE" in category or "VIRUS" in category or malware_audit)
        defs = malware_audit.get("defenses", {}) if isinstance(malware_audit.get("defenses"), dict) else {}
        av_name = defs.get("antivirus_name") or telemetry.get("antivirus_enabled")
        av_act = defs.get("antivirus_active") if "antivirus_active" in defs else telemetry.get("antivirus_active")

        if is_malware_scan:
            if av_act is False or (av_name is not None and str(av_name).strip() in ("Ninguno", "None", "")):
                root_causes.append("[Security] Antivirus protection disabled or absent on endpoint")
                av_cmd = "Set-MpPreference -DisableRealtimeMonitoring $false" if os_type == "WINDOWS" else "sudo systemctl start clamav-daemon"
                action_plan.append(f"Enable real-time protection immediately: {av_cmd}")
                status = "CRIT"
        else:
            if av_act is False or telemetry.get("antivirus_enabled") is False:
                root_causes.append("[Security] Antivirus protection disabled on host")
                action_plan.append("Enable Windows Defender or corporate antivirus software")
                status = "CRIT"

        fw_enabled = defs.get("firewall_enabled")
        if fw_enabled is False:
            root_causes.append("[Security] Firewall disabled on endpoint")
            fw_cmd = "Set-NetFirewallProfile -Profile Domain,Public,Private -Enabled True" if os_type == "WINDOWS" else "sudo ufw enable"
            action_plan.append(f"Enable local firewall: {fw_cmd}")
            if status != "CRIT":
                status = "WARN"

        susp_procs = malware_audit.get("suspicious_processes", []) if isinstance(malware_audit.get("suspicious_processes"), list) else []
        for sp in susp_procs:
            if isinstance(sp, dict):
                p_name = sp.get("name") or "process"
                p_pid = sp.get("pid") or "?"
                p_rsn = sp.get("reason") or "Anomalous location"
                root_causes.append(f"[Malware/Processes] Suspicious process running: {p_name} (PID {p_pid}) - {p_rsn}")
                kill_cmd = f"Stop-Process -Id {p_pid} -Force" if os_type == "WINDOWS" else f"kill -9 {p_pid}"
                action_plan.append(f"Isolate and terminate anomalous process {p_name} (PID {p_pid}): {kill_cmd}")
                status = "CRIT"

        net_c2 = malware_audit.get("network_c2", {}) if isinstance(malware_audit.get("network_c2"), dict) else {}
        susp_conns = [c for c in net_c2.get("established_connections", []) if isinstance(c, dict) and c.get("suspicious")]
        for sc in susp_conns:
            rip = sc.get("remote_ip")
            rport = sc.get("remote_port")
            p_own = sc.get("process") or "unknown"
            root_causes.append(f"[Malware/C2] Established connection to suspicious C2 socket: {rip}:{rport} (Process: {p_own})")
            action_plan.append(f"Block traffic to {rip}:{rport} on perimeter firewall and disconnect host from network")
            status = "CRIT"

        if net_c2.get("hosts_file_hijack") is True:
            root_causes.append("[Malware/Hosts] Altered hosts file: Malicious redirection of antivirus or update domains")
            h_cmd = "notepad C:\\Windows\\System32\\drivers\\etc\\hosts" if os_type == "WINDOWS" else "sudo nano /etc/hosts"
            action_plan.append(f"Restore original hosts file and remove illegitimate entries: {h_cmd}")
            status = "CRIT"

        recent_arts = malware_audit.get("recent_artifacts", []) if isinstance(malware_audit.get("recent_artifacts"), list) else []
        if recent_arts:
            root_causes.append(f"[Malware/Staging] Detected {len(recent_arts)} recent executable(s)/script(s) in temporary folders (<7 days)")
            action_plan.append("Inspect and remove suspicious staging binaries in temporary directories")
            if status != "CRIT":
                status = "WARN"

        # 6. Check Performance Audit (RENDIMIENTO)
        if perf_audit:
            try:
                p_swap = float(perf_audit.get("swap_percent") or 0)
                if p_swap > 85:
                    root_causes.append(f"[Performance] Critical Swap/PageFile usage ({p_swap:.1f}%) indicating severe memory pressure")
                    action_plan.append("Close high-memory processes or expand physical RAM")
                    status = "CRIT"
                elif p_swap > 50:
                    root_causes.append(f"[Performance] High Swap/PageFile usage ({p_swap:.1f}%)")
                    action_plan.append("Inspect memory-heavy processes and reduce concurrent application load")
                    if status != "CRIT":
                        status = "WARN"
            except (ValueError, TypeError):
                pass

            try:
                p_up = float(perf_audit.get("uptime_hours") or 0)
                if p_up > 336:
                    root_causes.append(f"[Performance] Host has been up for {p_up:.0f} hours without a full reboot (>14 days)")
                    action_plan.append("Schedule a full system reboot to release memory and apply pending patches")
                    if status != "CRIT":
                        status = "WARN"
            except (ValueError, TypeError):
                pass

            try:
                p_load = perf_audit.get("load_1m")
                p_cores = max(1, int(perf_audit.get("cpu_cores") or 1))
                if p_load is not None:
                    ratio = float(p_load) / float(p_cores)
                    if ratio > 3.0:
                        root_causes.append(f"[Performance] Critical CPU overload (1m load {p_load} on {p_cores} cores)")
                        action_plan.append("Audit active processes with: ps -eo pid,comm,%cpu --sort=-%cpu | head -n 10")
                        status = "CRIT"
                    elif ratio > 1.5:
                        root_causes.append(f"[Performance] High CPU load (1m load {p_load} on {p_cores} cores)")
                        action_plan.append("Identify top CPU-consuming processes and review background tasks")
                        if status != "CRIT":
                            status = "WARN"
            except (ValueError, TypeError):
                pass

            if int(perf_audit.get("oom_kills_recent") or 0) > 0:
                root_causes.append("[Performance] Recent OOM-Killer events detected (kernel terminated processes due to RAM exhaustion)")
                action_plan.append("Review terminated processes with: journalctl -b -k | grep -i oom")
                status = "CRIT"

            if int(perf_audit.get("io_wait_procs") or 0) >= 3:
                root_causes.append(f"[Performance] {perf_audit.get('io_wait_procs')} processes blocked waiting on I/O (D state)")
                action_plan.append("Check disk latency or hung network mounts")
                if status != "CRIT":
                    status = "WARN"

            if int(perf_audit.get("startup_count") or 0) > 12:
                root_causes.append(f"[Performance] Excessive auto-startup items ({perf_audit.get('startup_count')})")
                cmd_st = "Open Task Manager > Startup apps and disable unnecessary entries" if os_type == "WINDOWS" else "Inspect ~/.config/autostart and systemctl --user list-unit-files --state=enabled"
                action_plan.append(cmd_st)
                if status != "CRIT":
                    status = "WARN"

            pwr_plan = str(perf_audit.get("power_plan") or "").lower()
            if any(tok in pwr_plan for tok in ("ahorro", "power saver", "power-saver", "powersave")):
                root_causes.append(f"[Performance] Restrictive power plan active ({perf_audit.get('power_plan')})")
                pwr_cmd = "powercfg /setactive SCHEME_BALANCED" if os_type == "WINDOWS" else "powerprofilesctl set balanced"
                action_plan.append(f"Switch to balanced plan while on AC power: {pwr_cmd}")
                if status != "CRIT":
                    status = "WARN"

        # 7. Check Stability Audit (ESTABILIDAD)
        if stab_audit:
            bsod_cnt = int(stab_audit.get("bsod_count") or 0)
            unexp_cnt = int(stab_audit.get("unexpected_shutdowns") or 0)
            if bsod_cnt > 0 or unexp_cnt > 0:
                root_causes.append(f"[Stability] Detected {bsod_cnt} BSOD(s) and {unexp_cnt} recent unexpected shutdown(s)")
                st_cmd = "Analyze minidumps in C:\\Windows\\Minidump and Kernel-Power 41 / BugCheck 1001 events" if os_type == "WINDOWS" else "Inspect kernel logs with: journalctl -b -1 -p err..emerg"
                action_plan.append(st_cmd)
                status = "CRIT"

            ro_m = stab_audit.get("readonly_mounts") if isinstance(stab_audit.get("readonly_mounts"), list) else []
            if ro_m:
                root_causes.append(f"[Stability] Filesystem remounted read-only: {', '.join(str(x) for x in ro_m)}")
                action_plan.append("Back up data immediately and schedule integrity check (fsck) in rescue mode")
                status = "CRIT"

            f_svcs = stab_audit.get("failed_services") if isinstance(stab_audit.get("failed_services"), list) else []
            if f_svcs:
                root_causes.append(f"[Stability] {len(f_svcs)} stopped or failed system service(s): {', '.join(str(s) for s in f_svcs[:5])}")
                svc_cmd = f"Get-Service {', '.join(str(s) for s in f_svcs[:3])} | Restart-Service" if os_type == "WINDOWS" else f"sudo systemctl status {f_svcs[0]}"
                action_plan.append(f"Inspect and recover failed services: {svc_cmd}")
                if status != "CRIT":
                    status = "WARN"

            d_errs = stab_audit.get("driver_errors") if isinstance(stab_audit.get("driver_errors"), list) else []
            if d_errs:
                root_causes.append(f"[Stability] {len(d_errs)} device(s) reporting driver errors")
                action_plan.append("Update or reinstall failing device drivers in Device Manager")
                if status != "CRIT":
                    status = "WARN"

            crashes = (stab_audit.get("app_crashes") or []) if isinstance(stab_audit.get("app_crashes"), list) else []
            cdumps = (stab_audit.get("coredumps") or []) if isinstance(stab_audit.get("coredumps"), list) else []
            if len(crashes) + len(cdumps) > 0:
                root_causes.append(f"[Stability] Recorded {len(crashes) + len(cdumps)} unexpected application crash(es)")
                action_plan.append("Check updates and logs for the affected applications")
                if status != "CRIT":
                    status = "WARN"

            if stab_audit.get("reboot_pending") is True:
                root_causes.append("[Stability] OS reboot pending to complete updates")
                action_plan.append("Reboot the host to finish installing system patches")
                if status != "CRIT":
                    status = "WARN"

        # 8. Check Storage Audit (ALMACENAMIENTO)
        if stor_audit:
            s_vols = stor_audit.get("volumes") if isinstance(stor_audit.get("volumes"), list) else []
            for v in s_vols:
                if not isinstance(v, dict):
                    continue
                lbl = v.get("mount") or v.get("drive") or "Volume"
                try:
                    u_pct = float(v["use_pct"]) if v.get("use_pct") is not None else (100.0 - float(v.get("free_pct", 100.0)))
                    if u_pct >= 95:
                        root_causes.append(f"[Storage] Critical space on {lbl} ({u_pct:.1f}% used)")
                        action_plan.append(f"Free up space urgently on {lbl} starting with the largest folders detected")
                        status = "CRIT"
                    elif u_pct >= 85:
                        root_causes.append(f"[Storage] High occupancy on {lbl} ({u_pct:.1f}% used)")
                        action_plan.append(f"Clean temporary files, downloads, and caches on {lbl}")
                        if status != "CRIT":
                            status = "WARN"
                except (ValueError, TypeError):
                    pass

            s_inos = stor_audit.get("inodes") if isinstance(stor_audit.get("inodes"), list) else []
            for ino in s_inos:
                if not isinstance(ino, dict):
                    continue
                try:
                    ipct = float(ino.get("iuse_pct") or 0)
                    if ipct >= 95:
                        root_causes.append(f"[Storage] Critical inode exhaustion on {ino.get('mount', '/')} ({ipct:.0f}%)")
                        action_plan.append("Locate directories with millions of tiny files in /var/spool, /tmp, or caches")
                        status = "CRIT"
                    elif ipct >= 85:
                        root_causes.append(f"[Storage] High inode usage on {ino.get('mount', '/')} ({ipct:.0f}%)")
                        action_plan.append("Inspect and clean directories with high temporary file density")
                        if status != "CRIT":
                            status = "WARN"
                except (ValueError, TypeError):
                    pass

            s_derrs = stor_audit.get("disk_errors") if isinstance(stor_audit.get("disk_errors"), list) else []
            s_ro = stor_audit.get("readonly_mounts") if isinstance(stor_audit.get("readonly_mounts"), list) else []
            if s_derrs or s_ro:
                root_causes.append(f"[Storage] Detected {len(s_derrs)} disk/FS error(s) and {len(s_ro)} read-only mount(s)")
                fs_cmd = "chkdsk C: /scan" if os_type == "WINDOWS" else "sudo smartctl -a /dev/nvme0n1 || dmesg | grep -iE 'ext4|i/o error'"
                action_plan.append(f"Back up priority data and check disk integrity: {fs_cmd}")
                status = "CRIT"

            del_o = stor_audit.get("deleted_open_files") if isinstance(stor_audit.get("deleted_open_files"), list) else []
            if del_o:
                root_causes.append(f"[Storage] {len(del_o)} deleted file(s) still held open by processes, retaining disk space")
                action_plan.append("Restart services/processes holding deleted file descriptors open (lsof +L1)")
                if status != "CRIT":
                    status = "WARN"

        # 9. Check Peripherals Audit (PERIFERICOS)
        if periph_audit:
            p_printers = periph_audit.get("printers") if isinstance(periph_audit.get("printers"), list) else []
            if periph_audit.get("spooler_running") is False and p_printers:
                root_causes.append(f"[Peripherals] Print service ({periph_audit.get('spooler_service', 'Spooler')}) stopped with printers configured")
                sp_cmd = "Restart-Service Spooler" if os_type == "WINDOWS" else "sudo systemctl restart cups"
                action_plan.append(f"Start print service: {sp_cmd}")
                status = "CRIT"

            p_jobs = periph_audit.get("print_jobs") if isinstance(periph_audit.get("print_jobs"), list) else []
            if p_jobs:
                root_causes.append(f"[Peripherals] {len(p_jobs)} pending or stuck job(s) in print queue")
                cl_cmd = "Get-Printer | Get-PrintJob | Remove-PrintJob" if os_type == "WINDOWS" else "cancel -a"
                action_plan.append(f"Review and purge stuck queue jobs: {cl_cmd}")
                if status != "CRIT":
                    status = "WARN"

            bad_pr = [
                p.get("name", "Printer") for p in p_printers
                if isinstance(p, dict) and any(k in str(p.get("status", "")).lower() for k in ("error", "offline", "jam", "stopped"))
            ]
            if bad_pr:
                root_causes.append(f"[Peripherals] Printer(s) in Offline/Error state: {', '.join(bad_pr[:3])}")
                action_plan.append("Check printer network/USB connectivity, paper, and physical state")
                if status != "CRIT":
                    status = "WARN"

            p_pnp = periph_audit.get("pnp_errors") if isinstance(periph_audit.get("pnp_errors"), list) else []
            p_usbe = periph_audit.get("usb_kernel_errors") if isinstance(periph_audit.get("usb_kernel_errors"), list) else []
            if p_pnp or p_usbe:
                root_causes.append(f"[Peripherals] Detected {len(p_pnp)} PnP error(s) and {len(p_usbe)} USB bus error(s)")
                action_plan.append("Reconnect affected peripherals to another USB port and reinstall drivers")
                if status != "CRIT":
                    status = "WARN"

        # 10. Check Domain & Session Audit (DOMINIO)
        if dom_audit:
            d_ident = dom_audit.get("identity") if isinstance(dom_audit.get("identity"), dict) else {}
            d_dir = dom_audit.get("directory") if isinstance(dom_audit.get("directory"), dict) else {}
            d_time = dom_audit.get("time_sync") if isinstance(dom_audit.get("time_sync"), dict) else {}
            d_drives = dom_audit.get("mapped_drives") if isinstance(dom_audit.get("mapped_drives"), list) else []
            d_certs = dom_audit.get("expiring_certs") if isinstance(dom_audit.get("expiring_certs"), list) else []

            if d_ident.get("temp_profile") is True:
                root_causes.append("[Domain/Session] User signed in with a TEMPORARY PROFILE (TEMP): risk of local file loss on sign-out")
                action_plan.append("Back up desktop/downloads files and repair the ProfileList (.bak) registry key")
                status = "CRIT"

            dom_joined = bool(d_dir.get("domain_joined", False))
            if dom_joined and d_dir.get("directory_service_ok") is False:
                root_causes.append(f"[Domain/Session] Domain integration service ({d_dir.get('directory_service')}) is down")
                action_plan.append(f"Restart domain service: sudo systemctl restart {d_dir.get('directory_service', 'sssd')}")
                status = "CRIT"

            try:
                off_s = abs(float(d_time.get("offset_seconds") or 0))
            except (ValueError, TypeError):
                off_s = 0.0
            if d_time.get("synchronized") is False or off_s > 300:
                root_causes.append(f"[Domain/Session] System NTP clock unsynced or drifted ({off_s:.0f}s): can break Kerberos, SSO, and TLS")
                ntp_cmd = "w32tm /resync /force" if os_type == "WINDOWS" else "sudo timedatectl set-ntp true"
                action_plan.append(f"Force NTP time resynchronization: {ntp_cmd}")
                status = "CRIT" if dom_joined else ("CRIT" if status == "CRIT" else "WARN")

            bad_drv = [d.get("name", "Drive") for d in d_drives if isinstance(d, dict) and d.get("accessible") is False]
            if bad_drv:
                root_causes.append(f"[Domain/Session] Unreachable network drive(s): {', '.join(bad_drv[:4])}")
                action_plan.append("Verify VPN/SMB reachability to the file server and renew credentials")
                if status != "CRIT":
                    status = "WARN"

            if d_certs:
                root_causes.append(f"[Domain/Session] {len(d_certs)} personal certificate(s) expired or expiring in <30 days")
                action_plan.append("Renew expiring certificates before they impact VPN, 802.1X Wi-Fi, or email")
                if status != "CRIT":
                    status = "WARN"

        # 11. Quick triage checks in GENERAL
        try:
            r_disk = telemetry.get("root_disk_use_pct")
            if r_disk is not None and not stor_audit:
                rd_val = float(r_disk)
                if rd_val >= 95:
                    root_causes.append(f"[General/Disk] Primary drive nearly full ({rd_val:.0f}% used)")
                    action_plan.append("Run STORAGE analysis to locate heavy folders and reclaim space")
                    status = "CRIT"
                elif rd_val >= 85:
                    root_causes.append(f"[General/Disk] Low free space on primary drive ({rd_val:.0f}% used)")
                    action_plan.append("Run STORAGE analysis to review folders and caches")
                    if status != "CRIT":
                        status = "WARN"
        except (ValueError, TypeError):
            pass

        if int(telemetry.get("failed_services_count") or 0) > 0 and not stab_audit:
            root_causes.append(f"[General/Services] {telemetry.get('failed_services_count')} failed service(s) on the system")
            action_plan.append("Run STABILITY / FAULTS analysis or check with: systemctl --failed")
            if status != "CRIT":
                status = "WARN"

        if not root_causes:
            if "MALWARE" in category or "VIRUS" in category or malware_audit:
                root_causes.append("Security audit nominal. No signs of malware, anomalous processes, or C2 sockets detected.")
                action_plan.append("Keep antivirus definitions up to date and perform periodic scans.")
            elif "RENDIMIENTO" in category or "PERFORMANCE" in category or perf_audit:
                root_causes.append("Performance nominal: CPU, RAM, paging, and startup are within healthy parameters.")
                action_plan.append("Maintain periodic reboots and review auto-startup applications.")
            elif "ESTAB" in category or "STAB" in category or stab_audit:
                root_causes.append("Stability nominal: no BSODs, unexpected shutdowns, driver errors, or failed services.")
                action_plan.append("Keep OS and device drivers up to date.")
            elif "ALMACENAMIENTO" in category or "STORAGE" in category or stor_audit:
                root_causes.append("Storage nominal: volumes have healthy free space and no filesystem errors.")
                action_plan.append("Maintain periodic cleanup of temporary files and current backups.")
            elif "PERIFERICO" in category or "PERIPHERAL" in category or periph_audit:
                root_causes.append("Peripherals nominal: printing subsystem, USB bus, and multimedia devices operational.")
                action_plan.append("No corrective actions required at this time.")
            elif "DOMINIO" in category or "DOMAIN" in category or dom_audit:
                root_causes.append("Session and domain nominal: identity, time sync, and corporate resources are healthy.")
                action_plan.append("Continue monitoring certificate expiration and NTP synchronization.")
            elif "HARDWARE" in category or hw_audit:
                root_causes.append("Hardware subsystems nominal (CPU, RAM, Storage, and Firmware).")
                action_plan.append("Maintain preventive monitoring and proper cooling.")
            else:
                root_causes.append("General diagnostic nominal: connectivity, core resources, and operating state show no anomalies.")
                action_plan.append("Maintain preventive monitoring and up-to-date security patches.")

        summary_suffix = f" [{reason}]" if reason else ""
        summary = f"Diagnostic {category} ({os_type}): Overall status {status}.{summary_suffix}"

        return {
            "summary": summary,
            "overall_status": status,
            "root_causes": root_causes,
            "action_plan": action_plan,
        }
