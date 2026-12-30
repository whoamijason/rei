"""
Integration tests for the complete SWITCHES -> SERIAL CONSOLE flow:
- Menu hierarchy (SWITCHES -> SERIAL CONSOLE -> AUTO/MANUAL -> ISSUE TYPE -> GENERAL ISSUES)
- CiscoSerialPlugin (Phases 1, 2, and 3 with dry-run simulation and fake Netmiko)
- ConsoleCredentialView (USB keyboard, optional empty enable, 128x64 render)
- AI / local heuristic analysis for switches (GeminiDiagnosticAnalyzer)
- Mobile HTML report storage and rendering (REIWebServer + report_renderer)
"""

import os
import unittest
from PIL import Image, ImageDraw

from core.gemini_analyzer import GeminiDiagnosticAnalyzer
from core.interfaces import DiagnosticStatus
from core.plugins import CiscoSerialPlugin
from core.report_renderer import render_report_html
from core.serial_console import ConsolePromptState, SerialConsoleManager, SerialPortInfo, SerialProbeResult
from core.web_server import REIWebServer
from plugins.switches import get_mock_cisco_2960s_outputs
from ui.console_auth_view import ConsoleCredentialView
from ui.display import ViewActionType
from ui.input_handler import InputEvent


class _FakeSwitchConn:
    """Fake Netmiko connection for validating Phase 3 with or without enable."""

    def __init__(self, outputs, enable_fails: bool = False, in_enable: bool = True):
        self._outputs = outputs
        self._enable_fails = enable_fails
        self._in_enable = in_enable
        self.disconnected = False
        self.sent = []

    def check_enable_mode(self) -> bool:
        return self._in_enable

    def enable(self) -> None:
        if self._enable_fails:
            raise ValueError("Failed to enter enable mode")
        self._in_enable = True

    def send_command(self, cmd: str, **kwargs) -> str:
        self.sent.append(cmd)
        return self._outputs.get(cmd, "")

    def disconnect(self) -> None:
        self.disconnected = True


class TestConsoleCredentialView(unittest.TestCase):
    """Validates USB keyboard interaction and 128x64 rendering of ConsoleCredentialView."""

    def test_typing_mask_toggle_and_submit(self) -> None:
        submitted = []
        view = ConsoleCredentialView(
            title="CONSOLE: PASS",
            field_label="Pass",
            masked=True,
            allow_empty=False,
            on_submit=lambda val: submitted.append(val),
        )
        # Reject empty submit when allow_empty=False
        view.handle_input(InputEvent.ENTER)
        self.assertEqual(submitted, [])
        self.assertTrue(bool(view.error_message))

        for ch in "cisco123":
            view.handle_input(InputEvent.CHAR, char=ch)
        view.handle_input(InputEvent.BACKSPACE)
        self.assertEqual(view.input_text, "cisco12")

        self.assertFalse(view.is_visible)
        view.handle_input(InputEvent.KEY2)
        self.assertTrue(view.is_visible)

        view.handle_input(InputEvent.ENTER)
        self.assertEqual(submitted, ["cisco12"])

        img = Image.new("1", (128, 64), 0)
        draw = ImageDraw.Draw(img)
        view.render(draw, 128, 64)
        self.assertTrue(any(b != 0 for b in img.tobytes()))

    def test_optional_enable_allows_empty_enter_and_cancel_pops(self) -> None:
        submitted = []
        view = ConsoleCredentialView(
            title="ENABLE PASS",
            field_label="Enable",
            masked=True,
            allow_empty=True,
            on_submit=lambda val: submitted.append(val),
        )
        view.handle_input(InputEvent.ENTER)
        self.assertEqual(submitted, [""])

        view2 = ConsoleCredentialView(title="USER", masked=False)
        act = view2.handle_input(InputEvent.KEY3)
        self.assertEqual(act.action_type, ViewActionType.POP_VIEW)


class TestSwitchSerialEndToEnd(unittest.TestCase):
    """Validates CiscoSerialPlugin + WebServer + local Gemini heuristic + mobile HTML."""

    def setUp(self) -> None:
        self.prev_dry = os.environ.get("REI_DRY_RUN")
        self.prev_scen = os.environ.get("REI_MOCK_SERIAL_SCENARIO")
        os.environ["REI_DRY_RUN"] = "1"
        os.environ["REI_MOCK_SERIAL_SCENARIO"] = "cisco_priv"

    def tearDown(self) -> None:
        if self.prev_dry is None:
            os.environ.pop("REI_DRY_RUN", None)
        else:
            os.environ["REI_DRY_RUN"] = self.prev_dry
        if self.prev_scen is None:
            os.environ.pop("REI_MOCK_SERIAL_SCENARIO", None)
        else:
            os.environ["REI_MOCK_SERIAL_SCENARIO"] = self.prev_scen

    def test_full_auto_detect_report_ai_and_html(self) -> None:
        web_server = REIWebServer(port=0)
        plugin = CiscoSerialPlugin(web_server=web_server)

        progress_log = []
        res = plugin.run(
            progress_callback=lambda m, p: progress_log.append((m, p)),
            profile_id=None,
            category="GENERAL",
        )

        self.assertEqual(res.status, DiagnosticStatus.SUCCESS)
        self.assertEqual(res.plugin_name, "SERIAL CONSOLE")
        self.assertEqual(res.metadata["device_kind"], "SWITCH")
        self.assertEqual(res.metadata["vendor_id"], "cisco_ios")
        self.assertEqual(res.metadata["category"], "GENERAL")
        self.assertGreater(len(progress_log), 0)

        report_id = res.metadata["report_id"]
        stored = web_server.get_report(report_id)
        self.assertIsNotNone(stored)
        self.assertEqual(stored.hostname, "SW-2960S-POE")
        self.assertIn("poe", stored.switch_audit)

        # Local Gemini heuristic analysis for switches (no API key)
        analyzer = GeminiDiagnosticAnalyzer(api_key=None)
        ai_res = analyzer.analyze_diagnostic(
            {
                "device_kind": "SWITCH",
                "os_type": stored.os_type,
                "category": stored.category,
                "hostname": stored.hostname,
                "switch_audit": stored.switch_audit,
            }
        )
        self.assertEqual(ai_res["overall_status"], "CRIT")
        self.assertTrue(any("err-disabled" in c.lower() for c in ai_res["root_causes"]))
        web_server.attach_ai_analysis(report_id, ai_res, overall_status=ai_res["overall_status"])

        html = render_report_html(web_server.get_report(report_id))
        self.assertIn("SW-2960S-POE", html)
        self.assertIn("WS-C2960S-48FPD-L", html)
        self.assertIn("PoE Power", html)
        self.assertIn("bpduguard", html)
        self.assertIn("CORE-3850", html)

    def test_phase2_auth_required_and_optional_enable_fallback(self) -> None:
        os.environ["REI_MOCK_SERIAL_SCENARIO"] = "cisco_login"
        plugin = CiscoSerialPlugin()

        r1 = plugin.run(category="GENERAL")
        self.assertEqual(r1.status, DiagnosticStatus.WARNING)
        self.assertTrue(r1.metadata.get("auth_required"))
        self.assertEqual(r1.metadata.get("auth_stage"), "username")

        # Resume with credentials
        r2 = plugin.run(
            category="GENERAL",
            credentials={"username": "admin", "password": "secret"},
            probe_hint=r1.metadata["probe"],
        )
        self.assertEqual(r2.status, DiagnosticStatus.SUCCESS)

        # Optional enable scenario: when enable fails, prompt for enable; with skip_enable=True finish in '>'
        mock_out = get_mock_cisco_2960s_outputs()
        cmd_map = {
            "show version": mock_out["version"],
            "show env all": mock_out["env"],
            "show processes cpu | include CPU": mock_out["cpu"],
            "show processes memory | include Processor Pool": mock_out["memory"],
            "show power inline": mock_out["poe"],
            "show interfaces status": mock_out["interfaces_status"],
            "show ip interface brief": mock_out["ip_int_brief"],
            "show interfaces counters errors": mock_out["interface_errors"],
            "show interfaces status err-disabled": mock_out["err_disabled"],
            "show vlan brief": mock_out["vlans"],
            "show spanning-tree summary": mock_out["stp"],
            "show cdp neighbors": mock_out["cdp"],
        }

        probe_hint = {
            "device": "/dev/ttyUSB0",
            "port_kind": "USB_RJ45",
            "baudrate": 9600,
            "prompt_state": ConsolePromptState.USER_EXEC.value,
            "banner_text": "Private unbranded banner",
            "prompt_line": "SW-2960S-POE>",
            "detected_vendor": None,
            "hostname_hint": "SW-2960S-POE",
            "signals": {"dsr": True, "cts": True},
        }

        # 1) enable() fails -> prompts for optional enable password
        conn_en_fail = _FakeSwitchConn(cmd_map, enable_fails=True, in_enable=False)
        p_real = CiscoSerialPlugin(connection_factory=lambda **kw: conn_en_fail)
        r_en = p_real.run(category="GENERAL", probe_hint=probe_hint)
        self.assertTrue(r_en.metadata.get("auth_required"))
        self.assertEqual(r_en.metadata.get("auth_stage"), "enable")
        self.assertTrue(conn_en_fail.disconnected)

        # 2) skip_enable=True -> identifies vendor via show version probe and collects in '>' mode
        conn_ro = _FakeSwitchConn(cmd_map, enable_fails=True, in_enable=False)
        p_real2 = CiscoSerialPlugin(connection_factory=lambda **kw: conn_ro)
        r_ro = p_real2.run(category="GENERAL", probe_hint=probe_hint, skip_enable=True)
        self.assertEqual(r_ro.status, DiagnosticStatus.SUCCESS)
        self.assertEqual(r_ro.metadata["vendor_id"], "cisco_ios")
        self.assertFalse(r_ro.metrics["switch_audit"]["connection"]["privileged"])
        self.assertTrue(conn_ro.disconnected)

    def test_netmiko_auth_error_without_credentials_prompts_user_instead_of_failing(self) -> None:
        from core import plugins as core_plugins

        class _AuthFail(core_plugins._NetmikoAuthError):
            pass

        def fail_factory(**kw):
            raise _AuthFail("Authentication failed: Password required")

        probe_hint = {
            "device": "/dev/ttyACM0",
            "port_kind": "USB_DIRECT",
            "baudrate": 9600,
            "prompt_state": ConsolePromptState.UNKNOWN_PROMPT.value,
            "banner_text": "Private banner",
            "prompt_line": "Private banner",
            "detected_vendor": "cisco_ios",
            "hostname_hint": "",
            "signals": {"dsr": False, "cts": True},
        }
        plugin = CiscoSerialPlugin(connection_factory=fail_factory)

        # Without prior credentials -> must prompt via USB keyboard (auth_required=True)
        r_ask = plugin.run(category="GENERAL", probe_hint=probe_hint)
        self.assertEqual(r_ask.status, DiagnosticStatus.WARNING)
        self.assertTrue(r_ask.metadata.get("auth_required"))
        self.assertEqual(r_ask.metadata.get("auth_stage"), "password")

        # With credentials already entered and rejected -> AUTH FAILED
        r_fail = plugin.run(
            category="GENERAL",
            probe_hint=probe_hint,
            credentials={"password": "wrong"},
        )
        self.assertEqual(r_fail.status, DiagnosticStatus.FAILED)
        self.assertEqual(r_fail.summary, "AUTH FAILED")

    def test_fast_enable_probe_handles_need_secret_bad_secret_and_ok(self) -> None:
        mock_out = get_mock_cisco_2960s_outputs()
        cmd_map = {
            "show version": mock_out["version"],
            "show env all": mock_out["env"],
            "show processes cpu | include CPU": mock_out["cpu"],
            "show processes memory | include Processor Pool": mock_out["memory"],
            "show power inline": mock_out["poe"],
            "show interfaces status": mock_out["interfaces_status"],
            "show ip interface brief": mock_out["ip_int_brief"],
            "show interfaces counters errors": mock_out["interface_errors"],
            "show interfaces status err-disabled": mock_out["err_disabled"],
            "show vlan brief": mock_out["vlans"],
            "show spanning-tree summary": mock_out["stp"],
            "show cdp neighbors": mock_out["cdp"],
            "show logging": mock_out["logging"],
        }

        class _ChannelSwitchConn:
            def __init__(self, expected_secret: str):
                self.expected_secret = expected_secret
                self.written = []
                self.disconnected = False
                self._awaiting_secret = False
                self._in_enable = False
                self.sent = []

            def check_enable_mode(self) -> bool:
                return self._in_enable

            def clear_buffer(self) -> None:
                pass

            def set_base_prompt(self) -> str:
                return "SW-CORE#" if self._in_enable else "SW-CORE>"

            def write_channel(self, data: str) -> None:
                self.written.append(data)
                if data.strip() == "enable":
                    self._awaiting_secret = True
                elif "\x03" in data:
                    self._awaiting_secret = False
                elif self._awaiting_secret:
                    if data.strip() == self.expected_secret:
                        self._in_enable = True
                    self._awaiting_secret = False

            def read_until_pattern(self, pattern: str = "", read_timeout: float = 3.0) -> str:
                if self._in_enable:
                    return "\r\nSW-CORE#"
                if self._awaiting_secret:
                    return "enable\r\nPassword: "
                return "\r\nPassword: "

            def send_command(self, cmd: str, **kwargs) -> str:
                self.sent.append(cmd)
                return cmd_map.get(cmd, "")

            def disconnect(self) -> None:
                self.disconnected = True

        probe_hint = {
            "device": "/dev/ttyACM0",
            "port_kind": "USB_DIRECT",
            "baudrate": 9600,
            "prompt_state": ConsolePromptState.USER_EXEC.value,
            "banner_text": "Cisco Catalyst 2960-S",
            "prompt_line": "SW-CORE>",
            "detected_vendor": "cisco_ios",
            "hostname_hint": "SW-CORE",
            "signals": {"dsr": False, "cts": True},
        }

        # 1. Without enable_secret -> detects Password:, aborts with Ctrl+C and requests enable password
        c1 = _ChannelSwitchConn(expected_secret="enable123")
        r1 = CiscoSerialPlugin(connection_factory=lambda **kw: c1).run(
            category="GENERAL",
            probe_hint=probe_hint,
            credentials={"username": "admin", "password": "userpass"},
        )
        self.assertEqual(r1.status, DiagnosticStatus.WARNING)
        self.assertTrue(r1.metadata.get("auth_required"))
        self.assertEqual(r1.metadata.get("auth_stage"), "enable")
        self.assertNotIn("auth_error", r1.metadata)
        self.assertIn("\x03\r", c1.written)
        self.assertTrue(c1.disconnected)

        # 2. Incorrect enable password -> aborts with Ctrl+C and reopens ENABLE PASS with warning
        c2 = _ChannelSwitchConn(expected_secret="enable123")
        r2 = CiscoSerialPlugin(connection_factory=lambda **kw: c2).run(
            category="GENERAL",
            probe_hint=probe_hint,
            credentials={"username": "admin", "password": "userpass", "enable_secret": "wrong"},
        )
        self.assertEqual(r2.status, DiagnosticStatus.WARNING)
        self.assertTrue(r2.metadata.get("auth_required"))
        self.assertEqual(r2.metadata.get("auth_stage"), "enable")
        self.assertEqual(r2.metadata.get("auth_error"), "Incorrect enable")
        self.assertIn("\x03\r", c2.written)

        # 3. Correct enable password (different from user pass) -> enters '#' and runs show logging
        c3 = _ChannelSwitchConn(expected_secret="enable123")
        r3 = CiscoSerialPlugin(connection_factory=lambda **kw: c3).run(
            category="GENERAL",
            probe_hint=probe_hint,
            credentials={"username": "admin", "password": "userpass", "enable_secret": "enable123"},
        )
        self.assertEqual(r3.status, DiagnosticStatus.SUCCESS)
        self.assertTrue(r3.metrics["switch_audit"]["connection"]["privileged"])
        self.assertIn("show logging", c3.sent)

    def test_all_phase1_categories_end_to_end_ai_and_html(self) -> None:
        web_server = REIWebServer(port=0)
        plugin = CiscoSerialPlugin(web_server=web_server)
        analyzer = GeminiDiagnosticAnalyzer(api_key=None)

        expectations = (
            ("VLANS_TRUNKS", "CRIT", "Trunks &amp; VLAN Segmentation", "Native VLAN mismatch"),
            ("MAC_TABLE", "CRIT", "MAC Table &amp; Port-Security", "MAC flapping"),
            ("STP", "CRIT", "Spanning Tree &amp; L2 Loops", "inconsistent"),
            ("INTERFACES", "CRIT", "EtherChannel / LACP &amp; SFP Optics", "SFP Optics"),
            ("POE", "CRIT", "PoE Police Overdraw", "overdrawn"),
            ("DHCP_L3", "CRIT", "DHCP Snooping, DAI &amp; L3 Management", "no trusted port"),
        )
        for cat_key, expected_sev, html_marker, ai_marker in expectations:
            with self.subTest(category=cat_key):
                res = plugin.run(profile_id=None, category=cat_key)
                self.assertEqual(res.status, DiagnosticStatus.SUCCESS)
                self.assertEqual(res.metadata["category"], cat_key)
                self.assertEqual(res.metadata["support_level"], "full")

                report_id = res.metadata["report_id"]
                stored = web_server.get_report(report_id)
                self.assertIsNotNone(stored)
                self.assertEqual(stored.switch_audit["schema_version"], 2)

                ai_res = analyzer.analyze_diagnostic(
                    {
                        "device_kind": "SWITCH",
                        "os_type": stored.os_type,
                        "category": stored.category,
                        "hostname": stored.hostname,
                        "switch_audit": stored.switch_audit,
                    }
                )
                self.assertEqual(ai_res["overall_status"], expected_sev)
                self.assertTrue(
                    any(ai_marker.lower() in c.lower() for c in ai_res["root_causes"]),
                    f"Expected '{ai_marker}' in {ai_res['root_causes']}",
                )
                web_server.attach_ai_analysis(report_id, ai_res, overall_status=ai_res["overall_status"])

                html = render_report_html(web_server.get_report(report_id))
                self.assertIn(html_marker, html)
                self.assertIn("SW-2960S-POE", html)

    def test_partial_and_fallback_profiles_include_raw_excerpt_for_gemini(self) -> None:
        web_server = REIWebServer(port=0)
        plugin = CiscoSerialPlugin(web_server=web_server)
        analyzer = GeminiDiagnosticAnalyzer(api_key=None)

        # TP-Link -> support_level=partial -> prompt includes raw_excerpt and HTML shows badge
        res_tp = plugin.run(profile_id="tplink_jetstream", category="MAC_TABLE")
        self.assertEqual(res_tp.status, DiagnosticStatus.SUCCESS)
        self.assertEqual(res_tp.metadata["support_level"], "partial")
        stored_tp = web_server.get_report(res_tp.metadata["report_id"])
        prompt_tp = analyzer._build_switch_analysis_prompt({"hostname": stored_tp.hostname}, stored_tp.switch_audit)
        self.assertIn('"raw_excerpt":', prompt_tp)
        self.assertIn("MAC TABLE & PORT-SECURITY", prompt_tp)
        html_tp = render_report_html(stored_tp)
        self.assertIn("Partial support", html_tp)

        # Cisco GENERAL -> support_level=full -> does not inject raw_excerpt into JSON telemetry
        res_ci = plugin.run(profile_id="cisco_ios", category="GENERAL")
        stored_ci = web_server.get_report(res_ci.metadata["report_id"])
        prompt_ci = analyzer._build_switch_analysis_prompt({"hostname": stored_ci.hostname}, stored_ci.switch_audit)
        self.assertNotIn('"raw_excerpt":', prompt_ci)


class TestSwitchesMenuHierarchy(unittest.TestCase):
    """Validates the SWITCHES -> SERIAL CONSOLE -> AUTO/MANUAL -> ISSUE TYPE menu tree."""

    def test_main_menu_structure_and_hid_guard(self) -> None:
        prev_dry = os.environ.get("REI_DRY_RUN")
        os.environ["REI_DRY_RUN"] = "1"
        try:
            from main import REIApp

            app = REIApp()
            try:
                root = app.screen_manager.current_view
                root_titles = [c.title for c in root.cards]
                self.assertIn("SWITCHES", root_titles)
                self.assertNotIn("SWITCHES / RED", root_titles)

                sw_card = next(c for c in root.cards if c.title == "SWITCHES")
                sw_titles = [c.title for c in sw_card.submenu.cards]
                self.assertEqual(sw_titles[0], "SERIAL CONSOLE")

                serial_deck = sw_card.submenu.cards[0].submenu
                serial_titles = [c.title for c in serial_deck.cards]
                self.assertEqual(serial_titles, ["AUTO-DETECT", "MANUAL PROFILE"])

                expected_cats = [
                    "GENERAL ISSUES",
                    "VLANS & TRUNKS",
                    "MAC TABLE / SEC.",
                    "LOOPS & STP",
                    "PORTS & LINKS",
                    "POE & POWER",
                    "DHCP, ARP & L3",
                ]

                # AUTO-DETECT -> ISSUE TYPE -> 7 categories (Phase 1 + Phase 2)
                cat_deck = serial_deck.cards[0].submenu
                self.assertEqual(cat_deck.title, "ISSUE TYPE")
                self.assertEqual([c.title for c in cat_deck.cards], expected_cats)

                # MANUAL PROFILE -> CISCO / TP-LINK / HPE (3 families) / GENERIC -> ISSUE TYPE
                manual_deck = serial_deck.cards[1].submenu
                manual_titles = [c.title for c in manual_deck.cards]
                self.assertIn("CISCO IOS / XE", manual_titles)
                self.assertIn("TP-LINK", manual_titles)
                self.assertIn("HPE ARUBA-CX", manual_titles)
                self.assertIn("HPE ARUBA-OS", manual_titles)
                self.assertIn("HPE COMWARE", manual_titles)
                self.assertIn("GENERIC", manual_titles)
                for card in manual_deck.cards:
                    self.assertEqual(card.submenu.title, "ISSUE TYPE")
                    self.assertEqual([c.title for c in card.submenu.cards], expected_cats)

                # USB HID guard blocking host port
                app._is_usb_gadget_blocking_host = lambda: True  # type: ignore
                app._start_switch_serial_diagnostic()
                self.assertEqual(app.screen_manager.current_view.title, "HID MODE ACTIVE")
            finally:
                app.shutdown()
        finally:
            if prev_dry is None:
                os.environ.pop("REI_DRY_RUN", None)
            else:
                os.environ["REI_DRY_RUN"] = prev_dry


if __name__ == "__main__":
    unittest.main()
