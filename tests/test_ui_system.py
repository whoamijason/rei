"""
Unit tests for REI's unified OLED visual system, pixel-art icons,
consistent views, differential rendering, error formatting, and pixel-width guards.
"""

import os
import unittest
from unittest.mock import MagicMock

from PIL import Image, ImageDraw

from core.errors import NoticeLevel, format_oled_error, severity_to_notice_level
from core.interfaces import DiagnosticStatus, Severity
from core.plugins import (
    BatteryStatusPlugin,
    CiscoSerialPlugin,
    CiscoSSHPlugin,
    IPAddressPlugin,
    LinuxSSHPlugin,
    PoweroffPlugin,
    SNMPScanPlugin,
    SystemStatusPlugin,
    VaultPlugin,
    WindowsRNDISPlugin,
)
from ui.display import (
    BatteryTelemetryView,
    ConfirmDialogView,
    DetailCardView,
    DetailEntity,
    DetailHero,
    DetailPage,
    DetailRow,
    HeroCard,
    HeroCardDeckView,
    IconRenderer,
    NoticeView,
    QRCodeView,
    ScreenManager,
    SystemTelemetryView,
    UpdateProgressView,
    ViewActionType,
    VirtualKeyboardInputView,
    WiFiPasswordView,
)
from ui.icons import ICON_SIZE, _ICON_SPRITES, get_icon_bitmap, resolve_icon_name
from ui.input_handler import InputEvent
from ui.theme import (
    OLED_HEIGHT,
    OLED_WIDTH,
    fit_text_px,
    get_body_font,
    get_small_font,
    measure_text_px,
    wrap_text_px,
)


def _new_canvas():
    img = Image.new("1", (OLED_WIDTH, OLED_HEIGHT), "black")
    return img, ImageDraw.Draw(img)


def _assert_clean_outer_margin(tc: unittest.TestCase, img: Image.Image, label: str) -> None:
    """Verifies no view draws pixels outside the perimeter frame (x=0/127 or y=0/63)."""
    px = img.load()
    for x in range(OLED_WIDTH):
        tc.assertEqual(px[x, 0], 0, f"{label}: pixel outside top margin at x={x}")
        tc.assertEqual(px[x, OLED_HEIGHT - 1], 0, f"{label}: pixel outside bottom margin at x={x}")
    for y in range(OLED_HEIGHT):
        tc.assertEqual(px[0, y], 0, f"{label}: pixel outside left margin at y={y}")
        tc.assertEqual(px[OLED_WIDTH - 1, y], 0, f"{label}: pixel outside right margin at y={y}")


class TestIconLibrary(unittest.TestCase):
    """Validates dimensions, compilation, and semantic coverage of 20x20 icons."""

    def test_all_sprites_have_exact_20x20_geometry(self) -> None:
        for name, grid in _ICON_SPRITES.items():
            self.assertEqual(len(grid), ICON_SIZE, f"Icon {name} does not have 20 rows")
            for idx, row in enumerate(grid):
                self.assertEqual(len(row), ICON_SIZE, f"Icon {name} row {idx} does not have 20 columns")
                self.assertTrue(set(row).issubset({".", "#"}), f"Invalid character in {name} row {idx}")
            bmp = get_icon_bitmap(name)
            self.assertEqual(bmp.size, (ICON_SIZE, ICON_SIZE))
            self.assertTrue(any(bmp.tobytes()), f"Icon {name} is completely empty")

    def test_semantic_icons_are_distinct(self) -> None:
        """Checks that distinct concepts no longer collapse to Wi-Fi waves or the same sprite."""
        self.assertNotEqual(resolve_icon_name("SUCCESS"), resolve_icon_name("WIFI_OK"))
        self.assertNotEqual(resolve_icon_name("ERROR"), resolve_icon_name("WIFI_FAIL"))
        self.assertNotEqual(resolve_icon_name("GENERAL"), resolve_icon_name("WIFI_OK"))
        self.assertNotEqual(resolve_icon_name("ES"), resolve_icon_name("US"))
        self.assertNotEqual(resolve_icon_name("TRASH"), resolve_icon_name("POWEROFF"))
        self.assertNotEqual(resolve_icon_name("SWITCH"), resolve_icon_name("NETWORK"))
        self.assertNotEqual(resolve_icon_name("LINUX"), resolve_icon_name("SSH"))
        self.assertEqual(resolve_icon_name("DOES_NOT_EXIST_XYZ"), "DEFAULT")

    def test_draw_icon_renders_pixels(self) -> None:
        for name in IconRenderer.list_icons():
            img, draw = _new_canvas()
            IconRenderer.draw_icon(draw, name, cx=64, cy=28)
            self.assertTrue(any(img.tobytes()), f"Icon {name} drew no pixels")


class TestThemeTextLayout(unittest.TestCase):
    """Validates exact pixel-width fitting and wrapping with proportional Pillow fonts."""

    def test_fit_text_px_never_exceeds_max_width(self) -> None:
        _, draw = _new_canvas()
        font = get_body_font()
        samples = [
            "WWWWWWWWWWWWWWWWWWWWWWWW",
            "UPDATE ENTIRE OPERATING SYSTEM NOW",
            "CorpNetwork_5GHz_Guests_North_Building",
            "A",
        ]
        for max_px in (40, 80, 114):
            for text in samples:
                fitted = fit_text_px(draw, text, font, max_px=max_px)
                self.assertLessEqual(
                    measure_text_px(draw, fitted, font),
                    max_px,
                    f"Text '{fitted}' exceeded {max_px}px",
                )

    def test_wrap_text_px_respects_pixel_budget(self) -> None:
        _, draw = _new_canvas()
        font = get_body_font()
        wrapped = wrap_text_px(
            draw,
            [
                "Could not connect to the APT repository server due to missing network connectivity.",
                "SUPERLONGTOKENWITHOUTSPACES1234567890ABCDEFGHIJ",
            ],
            font,
            max_px=112,
        )
        self.assertGreaterEqual(len(wrapped), 4)
        for line in wrapped:
            self.assertLessEqual(measure_text_px(draw, line, font), 112, f"Line exceeds 112px: {line}")


class TestErrorFormatter(unittest.TestCase):
    """Validates clean translation of technical errors into readable English OLED notices."""

    def test_known_error_categories(self) -> None:
        net_err = format_oled_error(OSError("[Errno 101] Network is unreachable"))
        self.assertEqual(net_err.title, "NO CONNECTION")
        self.assertEqual(net_err.level, NoticeLevel.ERROR)

        perm_err = format_oled_error(PermissionError("[Errno 13] Permission denied: '/dev/hidg0'"))
        self.assertEqual(perm_err.title, "NO PERMISSION")

        hid_err = format_oled_error("Device /dev/hidg0 not available")
        self.assertEqual(hid_err.title, "USB NOT READY")
        self.assertEqual(hid_err.level, NoticeLevel.WARNING)

        timeout_err = format_oled_error("Operation timed out waiting for host", context="HID")
        self.assertEqual(timeout_err.title, "USB TIMEOUT")

        apt_err = format_oled_error("E: Could not get lock /var/lib/dpkg/lock-frontend")
        self.assertEqual(apt_err.title, "APT BUSY")

    def test_severity_mapping(self) -> None:
        self.assertEqual(severity_to_notice_level(Severity.OK), NoticeLevel.OK)
        self.assertEqual(severity_to_notice_level(Severity.WARNING), NoticeLevel.WARNING)
        self.assertEqual(severity_to_notice_level(Severity.CRITICAL), NoticeLevel.ERROR)
        self.assertEqual(severity_to_notice_level(DiagnosticStatus.FAILED), NoticeLevel.ERROR)
        self.assertEqual(severity_to_notice_level("WARN"), NoticeLevel.WARNING)


class TestUnifiedViews(unittest.TestCase):
    """Validates rendering consistency, margins, and key logic across all views."""

    def test_hero_card_deck_navigation_and_bounds(self) -> None:
        deck = HeroCardDeckView("UTILITIES")
        deck.add_card(HeroCard("NETWORK LINK", "NETWORK"))
        deck.add_card(HeroCard("BATTERY STATUS", "BATTERY"))
        deck.add_card(HeroCard("VERY LONG SYSTEM UPDATES TITLE", "UPDATE"))

        for _ in range(3):
            img, draw = _new_canvas()
            deck.render(draw, OLED_WIDTH, OLED_HEIGHT)
            _assert_clean_outer_margin(self, img, f"HeroCardDeckView idx={deck.active_index}")
            # Verify no header bar or top divider is drawn at y=13
            px = img.load()
            self.assertEqual(px[10, 13], 0, "HeroCardDeckView must not draw header divider at y=13")
            action = deck.handle_input(InputEvent.RIGHT)
            self.assertEqual(action.action_type, ViewActionType.NONE)

        self.assertEqual(deck.active_index, 0)
        self.assertEqual(deck.handle_input(InputEvent.LEFT).action_type, ViewActionType.NONE)
        self.assertEqual(deck.active_index, 2)
        self.assertEqual(deck.handle_input(InputEvent.KEY3).action_type, ViewActionType.POP_VIEW)

    def test_hero_card_deck_many_items_counter(self) -> None:
        deck = HeroCardDeckView("WI-FI NETWORKS")
        for i in range(12):
            deck.add_card(HeroCard(f"CORP_NETWORK_{i:02d}", "LOCK"))
        img, draw = _new_canvas()
        deck.render(draw, OLED_WIDTH, OLED_HEIGHT)
        _assert_clean_outer_margin(self, img, "HeroCardDeckView >7 items")

    def test_detail_card_loading_and_scroll(self) -> None:
        refreshed = []
        view = DetailCardView(
            title="SYSTEM STATUS",
            initial_lines=[
                "CPU Temp: 45.2 C",
                "Load: 0.42",
                "RAM: 142MB / 512MB",
                "Kernel: 6.18.50+rpt-rpi-v7",
                "Storage: OverlayFS active on root",
            ],
            on_refresh=lambda: refreshed.append(True),
            level=NoticeLevel.OK,
        )
        img, draw = _new_canvas()
        view.render(draw, OLED_WIDTH, OLED_HEIGHT)
        _assert_clean_outer_margin(self, img, "DetailCardView loaded")

        view.handle_input(InputEvent.DOWN)
        self.assertGreater(view.scroll_offset, 0)
        view.handle_input(InputEvent.UP)
        self.assertEqual(view.scroll_offset, 0)

        view.handle_input(InputEvent.KEY2)
        self.assertTrue(view.is_loading)
        self.assertEqual(len(refreshed), 1)

        view.update()
        img_load, draw_load = _new_canvas()
        view.render(draw_load, OLED_WIDTH, OLED_HEIGHT)
        _assert_clean_outer_margin(self, img_load, "DetailCardView loading")

    def test_notice_view_scroll_and_action(self) -> None:
        triggered = []
        view = NoticeView(
            title="WRONG PASSWORD",
            lines=[
                "The password entered was rejected by the access point.",
                "Check uppercase letters, symbols, and keyboard layout.",
                "Press ENT to try again with a new password.",
            ],
            level=NoticeLevel.ERROR,
            action_label="PASS",
            on_action=lambda: triggered.append(True),
        )
        img, draw = _new_canvas()
        view.render(draw, OLED_WIDTH, OLED_HEIGHT)
        _assert_clean_outer_margin(self, img, "NoticeView error")

        view.handle_input(InputEvent.DOWN)
        self.assertGreater(view.scroll_offset, 0)
        self.assertEqual(view.handle_input(InputEvent.ENTER).action_type, ViewActionType.NONE)
        self.assertEqual(len(triggered), 1)
        self.assertEqual(view.handle_input(InputEvent.KEY3).action_type, ViewActionType.POP_VIEW)

    def test_update_progress_strict_lock_reset_and_scroll(self) -> None:
        started = []
        view = UpdateProgressView(title="UPDATE SYSTEM", on_start=lambda: started.append(True))
        view.start()
        self.assertEqual(len(started), 1)

        # Strict lock while running
        for ev in (InputEvent.KEY1, InputEvent.KEY2, InputEvent.KEY3, InputEvent.UP, InputEvent.DOWN, InputEvent.PRESS):
            self.assertEqual(view.handle_input(ev).action_type, ViewActionType.NONE)

        view.set_progress("Updating APT...", 0.45)
        img_run, draw_run = _new_canvas()
        view.render(draw_run, OLED_WIDTH, OLED_HEIGHT)
        _assert_clean_outer_margin(self, img_run, "UpdateProgressView running")
        px_run = img_run.load()
        self.assertNotEqual(px_run[2, 30], 0, "UpdateProgressView running must use unified frame")
        self.assertNotEqual(px_run[125, 30], 0, "UpdateProgressView running must have right border")
        self.assertNotEqual(px_run[64, 57], 0, "UpdateProgressView running must keep clean bottom border")
        # No horizontal progress bar at y=18: spinner area stays clean
        self.assertEqual(px_run[10, 18], 0, "UpdateProgressView must not draw progress bar")

        # Indeterminate variant (Wi-Fi scanner / AI) shares the same spinner + subtitle layout
        ind_view = UpdateProgressView(title="WI-FI SCANNER", indeterminate=True)
        ind_view.stage_message = "Scanning networks..."
        ind_view.update()
        img_ind, draw_ind = _new_canvas()
        ind_view.render(draw_ind, OLED_WIDTH, OLED_HEIGHT)
        _assert_clean_outer_margin(self, img_ind, "UpdateProgressView indeterminate")
        px_ind = img_ind.load()
        self.assertNotEqual(px_ind[2, 30], 0)
        self.assertNotEqual(px_ind[125, 30], 0)
        self.assertNotEqual(px_ind[64, 57], 0, "Indeterminate spinner must keep clean bottom border")

        # Completion with long scrollable text
        view.set_completed(
            success=False,
            summary="Connection failed",
            details=[
                "Could not connect to the Debian package repositories.",
                "Check your Wi-Fi or Ethernet connection and try again.",
            ],
        )
        img_done, draw_done = _new_canvas()
        view.render(draw_done, OLED_WIDTH, OLED_HEIGHT)
        _assert_clean_outer_margin(self, img_done, "UpdateProgressView finished")

        view.handle_input(InputEvent.DOWN)
        self.assertGreater(view.scroll_offset, 0)
        self.assertEqual(view.handle_input(InputEvent.KEY3).action_type, ViewActionType.POP_VIEW)

        # Clean re-run after automatic reset in start()
        view.start()
        self.assertTrue(view.is_running)
        self.assertFalse(view.is_finished)
        self.assertEqual(len(started), 2)

    def test_wifi_password_and_virtual_keyboard_bounds(self) -> None:
        pw = WiFiPasswordView(ssid="CorpNet_5G", initial_text="SecurePass123")
        for vis in (False, True):
            pw.is_visible = vis
            img, draw = _new_canvas()
            pw.render(draw, OLED_WIDTH, OLED_HEIGHT)
            _assert_clean_outer_margin(self, img, f"WiFiPasswordView vis={vis}")
            px = img.load()
            # Unified instrument frame (2, 6)-(125, 57) with clean bottom border
            self.assertNotEqual(px[2, 30], 0, "WiFiPasswordView must use unified frame")
            self.assertNotEqual(px[125, 30], 0, "WiFiPasswordView must have right border")
            self.assertNotEqual(px[64, 57], 0, "WiFiPasswordView must keep clean bottom border")
            # Compact input field (6, 31)-(121, 48)
            self.assertNotEqual(px[6, 31], 0, "Compact input field top border missing")
            self.assertNotEqual(px[6, 48], 0, "Compact input field bottom border missing")

        pw.is_visible = False
        pw.error_message = "Min. 8 characters required"
        img_err, draw_err = _new_canvas()
        pw.render(draw_err, OLED_WIDTH, OLED_HEIGHT)
        _assert_clean_outer_margin(self, img_err, "WiFiPasswordView error")
        # Error state must not fill the compact field interior with a solid bar
        self.assertEqual(img_err.load()[8, 33], 0, "Error must not cover field with inverted block")

        # No USB keyboard and HID mode states
        for kwargs, label in (
            ({"keyboard_status": lambda: False}, "no_keyboard"),
            ({"usb_gadget_active": True}, "usb_hid"),
        ):
            pw_alt = WiFiPasswordView(ssid="Office_5G", **kwargs)
            img_alt, draw_alt = _new_canvas()
            pw_alt.render(draw_alt, OLED_WIDTH, OLED_HEIGHT)
            _assert_clean_outer_margin(self, img_alt, f"WiFiPasswordView {label}")

        vk = VirtualKeyboardInputView(ssid="TestWiFi", initial_text="ALongPasswordToVerifyScroll123")
        img_vk, draw_vk = _new_canvas()
        vk.render(draw_vk, OLED_WIDTH, OLED_HEIGHT)
        _assert_clean_outer_margin(self, img_vk, "VirtualKeyboardInputView")

    def test_qr_code_view_and_toggle(self) -> None:
        qr = QRCodeView(
            title="MOBILE REPORT",
            url="http://192.168.1.50:8000/r/abc12345",
            alt_url="http://10.0.0.1:8000/r/abc12345",
            net_label="WIFI",
            alt_label="USB",
        )
        img, draw = _new_canvas()
        qr.render(draw, OLED_WIDTH, OLED_HEIGHT)
        _assert_clean_outer_margin(self, img, "QRCodeView")

        self.assertEqual(qr.handle_input(InputEvent.KEY2).action_type, ViewActionType.NONE)
        self.assertEqual(qr.net_label, "USB")
        self.assertEqual(qr.handle_input(InputEvent.KEY3).action_type, ViewActionType.POP_VIEW)

    def test_screen_manager_differential_rendering_and_error_recovery(self) -> None:
        sm = ScreenManager()
        fake_oled = MagicMock()
        sm._oled_device = fake_oled

        deck = HeroCardDeckView("MAIN")
        deck.add_card(HeroCard("UTILITIES", "TOOLS"))
        sm.set_root_view(deck)

        # First render sends frame; identical second render does NOT resend over SPI
        sm.render()
        sm.render()
        self.assertEqual(fake_oled.display.call_count, 1)

        # View change forces a new frame send
        sm.push_view(NoticeView("NOTICE", ["Visible change"], level=NoticeLevel.INFO))
        sm.render()
        self.assertEqual(fake_oled.display.call_count, 2)

        # Error in a faulty view does not crash ScreenManager
        class BrokenView(HeroCardDeckView):
            def render(self, draw, width=128, height=64):
                raise RuntimeError("Simulated render failure")

        sm.push_view(BrokenView("BROKEN"))
        buf = sm.render()
        self.assertIsNotNone(buf)
        _assert_clean_outer_margin(self, buf, "ScreenManager error fallback")

    def test_battery_telemetry_view_states(self) -> None:
        refreshed = []
        view = BatteryTelemetryView(title="BATTERY", on_refresh=lambda: refreshed.append(True))

        # Fallback without metrics
        img_empty, draw_empty = _new_canvas()
        view.render(draw_empty, OLED_WIDTH, OLED_HEIGHT)
        _assert_clean_outer_margin(self, img_empty, "BatteryTelemetryView empty")

        # Charging state (with bolt icon)
        view.set_content(
            lines=["Level: 76%"],
            status="OK",
            is_loading=False,
            level=NoticeLevel.OK,
            metrics={
                "percentage": 76,
                "voltage": 4.18,
                "current_ma": 450,
                "power_w": 1.88,
                "is_charging": True,
                "is_power_plugged": True,
            },
        )
        img_chg, draw_chg = _new_canvas()
        view.render(draw_chg, OLED_WIDTH, OLED_HEIGHT)
        _assert_clean_outer_margin(self, img_chg, "BatteryTelemetryView charging")

        # Normal discharging state
        view.set_content(
            lines=["Level: 88%"],
            status="OK",
            is_loading=False,
            level=NoticeLevel.OK,
            metrics={
                "percentage": 88,
                "voltage": 4.12,
                "current_ma": -260,
                "power_w": 1.07,
                "is_charging": False,
                "is_power_plugged": False,
            },
        )
        img_bat, draw_bat = _new_canvas()
        view.render(draw_bat, OLED_WIDTH, OLED_HEIGHT)
        _assert_clean_outer_margin(self, img_bat, "BatteryTelemetryView normal")
        # Normal header must NOT have a full inverted bar at x=120, y=2
        self.assertEqual(img_bat.load()[120, 2], 0)

        # Low battery <= 15% discharging: same unified frame with warn icon in header
        view.set_content(
            lines=["Level: 10%"],
            status="OK",
            is_loading=False,
            level=NoticeLevel.WARNING,
            metrics={
                "percentage": 10,
                "voltage": 3.55,
                "current_ma": -300,
                "power_w": 1.06,
                "is_charging": False,
                "is_power_plugged": False,
            },
        )
        img_low, draw_low = _new_canvas()
        view.render(draw_low, OLED_WIDTH, OLED_HEIGHT)
        _assert_clean_outer_margin(self, img_low, "BatteryTelemetryView low")
        px_low = img_low.load()
        self.assertNotEqual(px_low[2, 30], 0, "BatteryTelemetryView must use unified frame")
        self.assertNotEqual(px_low[125, 30], 0, "BatteryTelemetryView must have right border")
        self.assertNotEqual(px_low[64, 57], 0, "BatteryTelemetryView must keep clean bottom border")
        self.assertNotEqual(
            img_bat.crop((5, 2, 16, 11)).tobytes(),
            img_low.crop((5, 2, 16, 11)).tobytes(),
            "Low battery must show warning icon in header",
        )

        # Refresh via KEY2 enters loading state
        view.handle_input(InputEvent.KEY2)
        self.assertTrue(view.is_loading)
        self.assertEqual(len(refreshed), 1)
        img_load, draw_load = _new_canvas()
        view.render(draw_load, OLED_WIDTH, OLED_HEIGHT)
        _assert_clean_outer_margin(self, img_load, "BatteryTelemetryView loading")

    def test_system_telemetry_view_pagination_and_warning(self) -> None:
        view = SystemTelemetryView(title="SYSTEM")
        view.set_content(
            lines=["CPU Temp: 43.5 C"],
            status="OK",
            is_loading=False,
            level=NoticeLevel.OK,
            metrics={
                "temp": 43.5,
                "load": 0.35,
                "cpu_count": 4,
                "ram_used_mb": 142,
                "ram_total_mb": 512,
                "ram_pct": 28,
                "kernel": "6.6.51-v7+",
                "uptime": "2h 15m",
                "hostname": "rei-pi",
            },
        )
        img_p0, draw_p0 = _new_canvas()
        view.render(draw_p0, OLED_WIDTH, OLED_HEIGHT)
        _assert_clean_outer_margin(self, img_p0, "SystemTelemetryView page 0")
        self.assertEqual(view.page_index, 0)

        self.assertEqual(view.handle_input(InputEvent.RIGHT).action_type, ViewActionType.NONE)
        self.assertEqual(view.page_index, 1)
        img_p1, draw_p1 = _new_canvas()
        view.render(draw_p1, OLED_WIDTH, OLED_HEIGHT)
        _assert_clean_outer_margin(self, img_p1, "SystemTelemetryView page 1")

        self.assertEqual(view.handle_input(InputEvent.LEFT).action_type, ViewActionType.NONE)
        self.assertEqual(view.page_index, 0)

        # High temperature warning
        view.set_content(
            lines=["CPU Temp: 78.2 C"],
            status="OK",
            is_loading=False,
            level=NoticeLevel.WARNING,
            metrics={
                "temp": 78.2,
                "load": 2.4,
                "cpu_count": 4,
                "ram_used_mb": 465,
                "ram_total_mb": 512,
                "ram_pct": 91,
                "kernel": "6.6.51-v7+",
                "uptime": "5h 10m",
                "hostname": "rei-pi",
            },
        )
        img_warn, draw_warn = _new_canvas()
        view.render(draw_warn, OLED_WIDTH, OLED_HEIGHT)
        _assert_clean_outer_margin(self, img_warn, "SystemTelemetryView warning")

    def test_detail_card_hybrid_p1_p2_p3_pagination_and_geometry(self) -> None:
        # 3 KV pairs fit on 1 exact page (Hero + 2 tabular rows)
        view_single = DetailCardView(
            title="ACTIVE NETWORK",
            initial_lines=[
                "IPv4: 192.168.1.100",
                "Host: rei-pi",
                "Link: wlan0",
            ],
            level=NoticeLevel.OK,
        )
        img1, draw1 = _new_canvas()
        view_single.render(draw1, OLED_WIDTH, OLED_HEIGHT)
        _assert_clean_outer_margin(self, img1, "DetailCardView 1 page P1+P2+P3")
        self.assertEqual(view_single.total_pages, 1)
        px1 = img1.load()
        # Instrument frame P2 (2, 6)-(125, 57)
        self.assertNotEqual(px1[2, 30], 0, "Left instrument border missing")
        self.assertNotEqual(px1[125, 30], 0, "Right instrument border missing")
        self.assertNotEqual(px1[3, 6], 0, "Top instrument border missing")
        self.assertNotEqual(px1[3, 57], 0, "Bottom instrument border missing")
        # Single dotted divider at y=28, no inverted block at (6,15), clean bottom border
        self.assertNotEqual(px1[6, 28], 0, "Dotted divider below hero block missing")
        self.assertEqual(px1[6, 15], 0, "Proposal A must not draw solid inverted badge")
        self.assertNotEqual(px1[64, 57], 0, "Bottom border must be continuous and clean")
        self.assertEqual(view_single.font, get_body_font(), "DetailCardView must use the original 10 px font")
        self.assertEqual(view_single.handle_input(InputEvent.DOWN).action_type, ViewActionType.NONE)
        self.assertEqual(view_single.page_index, 0)

        # 5 KV pairs compile into 2 clean pages (Hero + 2 rows, then 2 rows)
        view_multi = DetailCardView(
            title="SWITCH",
            initial_lines=[
                "Port: ttyUSB0",
                "Baud: 9600",
                "DSR: ACTIVE",
                "CTS: OK",
                "Prompt: Switch#",
            ],
            level=NoticeLevel.OK,
        )
        self.assertEqual(view_multi.total_pages, 2)
        img_p0, draw_p0 = _new_canvas()
        view_multi.render(draw_p0, OLED_WIDTH, OLED_HEIGHT)
        _assert_clean_outer_margin(self, img_p0, "DetailCardView multi page 0")

        view_multi.handle_input(InputEvent.RIGHT)
        self.assertEqual(view_multi.page_index, 1)
        self.assertEqual(view_multi.scroll_offset, 1)
        img_p1, draw_p1 = _new_canvas()
        view_multi.render(draw_p1, OLED_WIDTH, OLED_HEIGHT)
        _assert_clean_outer_margin(self, img_p1, "DetailCardView multi page 1")
        self.assertNotEqual(img_p0.tobytes(), img_p1.tobytes(), "Pages 0 and 1 must differ visually")

        # RIGHT wraps circularly to page 0; LEFT wraps back to page 1
        view_multi.handle_input(InputEvent.RIGHT)
        self.assertEqual(view_multi.page_index, 0)
        view_multi.handle_input(InputEvent.LEFT)
        self.assertEqual(view_multi.page_index, 1)
        view_multi.handle_input(InputEvent.UP)
        self.assertEqual(view_multi.page_index, 0)

    def test_detail_card_structured_pages_signal_bars_and_entities(self) -> None:
        pages = [
            DetailPage(
                title="ACTIVE NETWORK",
                hero=DetailHero(tag="WIFI", value="Office_5G", signal_pct=84),
                rows=(
                    DetailRow(label="IP", value="192.168.1.222"),
                    DetailRow(label="INFO", value="84% 5G WPA2"),
                ),
            ),
            DetailPage(
                title="INTERFACES",
                entities=(
                    DetailEntity(title="wlan0", subtitle="192.168.1.222", badge="UP", status_active=True),
                    DetailEntity(title="usb0", subtitle="No IPv4 address", badge="DOWN", status_active=False),
                ),
            ),
        ]
        view = DetailCardView(
            title="ACTIVE NETWORK",
            level=NoticeLevel.OK,
            on_refresh=lambda: None,
            pages=pages,
        )
        self.assertEqual(view.total_pages, 2)

        img0, draw0 = _new_canvas()
        view.render(draw0, OLED_WIDTH, OLED_HEIGHT)
        _assert_clean_outer_margin(self, img0, "DetailCardView structured page 0 signal bars")
        # Verify signal bars render on the right edge of the hero block
        signal_crop = img0.crop((109, 14, 122, 24))
        self.assertTrue(any(signal_crop.tobytes()), "Signal bars widget did not render")

        view.handle_input(InputEvent.RIGHT)
        img1, draw1 = _new_canvas()
        view.render(draw1, OLED_WIDTH, OLED_HEIGHT)
        _assert_clean_outer_margin(self, img1, "DetailCardView structured page 1 entities")
        self.assertNotEqual(img0.tobytes(), img1.tobytes())

    def test_detail_card_levels_and_prose_fallback(self) -> None:
        for level in (NoticeLevel.OK, NoticeLevel.INFO, NoticeLevel.WARNING, NoticeLevel.ERROR):
            v = DetailCardView(
                title="DIAGNOSTIC",
                initial_lines=[
                    "Syncing system disks...",
                    "Applying safe power state.",
                    "Operation completed successfully.",
                    "You may disconnect the console cable.",
                ],
                level=level,
            )
            self.assertGreaterEqual(v.total_pages, 1)
            img, draw = _new_canvas()
            v.render(draw, OLED_WIDTH, OLED_HEIGHT)
            _assert_clean_outer_margin(self, img, f"DetailCardView prose level={level.name}")

    def test_all_detail_plugins_emit_structured_pages_and_render_cleanly(self) -> None:
        prev = os.environ.get("REI_DRY_RUN")
        os.environ["REI_DRY_RUN"] = "1"
        try:
            structured_plugins = [
                IPAddressPlugin(),
                CiscoSerialPlugin(),
                CiscoSSHPlugin(),
                SNMPScanPlugin(),
                WindowsRNDISPlugin(),
                LinuxSSHPlugin(),
                VaultPlugin(),
            ]
            for plugin in structured_plugins:
                res = plugin.run()
                self.assertEqual(res.status, DiagnosticStatus.SUCCESS, f"{plugin.id} failed")
                self.assertIsInstance(res.metrics, dict, f"{plugin.id} must return dict metrics")
                self.assertIn("detail_pages", res.metrics, f"{plugin.id} must include detail_pages")
                self.assertGreaterEqual(len(res.metrics["detail_pages"]), 1)

                view = DetailCardView(title=plugin.name, on_refresh=lambda: None)
                view.set_content(
                    lines=res.details,
                    status="OK",
                    is_loading=False,
                    level=severity_to_notice_level(res.overall_status),
                    metrics=res.metrics,
                )
                for p_idx in range(view.total_pages):
                    view.page_index = p_idx
                    img, draw = _new_canvas()
                    view.render(draw, OLED_WIDTH, OLED_HEIGHT)
                    _assert_clean_outer_margin(self, img, f"{plugin.id} page={p_idx}")

            # PoweroffPlugin (pure prose) must also render cleanly inside the P2 frame
            p_res = PoweroffPlugin().run()
            p_view = DetailCardView(title="POWER OFF")
            p_view.set_content(lines=p_res.details, status="OK", level=NoticeLevel.OK)
            img_p, draw_p = _new_canvas()
            p_view.render(draw_p, OLED_WIDTH, OLED_HEIGHT)
            _assert_clean_outer_margin(self, img_p, "PoweroffPlugin detail view")
        finally:
            if prev is None:
                os.environ.pop("REI_DRY_RUN", None)
            else:
                os.environ["REI_DRY_RUN"] = prev

    def test_notice_view_severity_visual_differentiation(self) -> None:
        v_ok = NoticeView(
            title="CONNECTED",
            lines=["Net: Office_5G", "IP: 192.168.1.105", "Signal: 84%"],
            level=NoticeLevel.OK,
        )
        img_ok, draw_ok = _new_canvas()
        v_ok.render(draw_ok, OLED_WIDTH, OLED_HEIGHT)
        _assert_clean_outer_margin(self, img_ok, "NoticeView OK toast")

        v_warn = NoticeView(
            title="USB NOT READY",
            lines=["HID interface missing.", "Enable HID Mode."],
            level=NoticeLevel.WARNING,
        )
        img_warn, draw_warn = _new_canvas()
        v_warn.render(draw_warn, OLED_WIDTH, OLED_HEIGHT)
        _assert_clean_outer_margin(self, img_warn, "NoticeView WARNING")

        v_info = NoticeView(
            title="NO NETWORKS",
            lines=["No networks found."],
            level=NoticeLevel.INFO,
        )
        img_info, draw_info = _new_canvas()
        v_info.render(draw_info, OLED_WIDTH, OLED_HEIGHT)
        _assert_clean_outer_margin(self, img_info, "NoticeView INFO")

        v_err = NoticeView(
            title="NO CONNECTION",
            lines=["Could not connect."],
            level=NoticeLevel.ERROR,
        )
        img_err, draw_err = _new_canvas()
        v_err.render(draw_err, OLED_WIDTH, OLED_HEIGHT)
        _assert_clean_outer_margin(self, img_err, "NoticeView ERROR")

        # All severities share the W3 frame and differ only in the top micro-icon
        icon_crops = []
        for img, label in (
            (img_ok, "OK"),
            (img_info, "INFO"),
            (img_warn, "WARNING"),
            (img_err, "ERROR"),
        ):
            px = img.load()
            self.assertNotEqual(px[2, 30], 0, f"{label}: W3 left border missing")
            self.assertNotEqual(px[125, 30], 0, f"{label}: W3 right border missing")
            self.assertNotEqual(px[3, 6], 0, f"{label}: W3 top border missing")
            self.assertNotEqual(px[3, 57], 0, f"{label}: W3 bottom border missing")
            self.assertEqual(px[120, 2], 0, f"{label}: must not have inverted header")
            icon_crops.append(img.crop((6, 3, 14, 10)).tobytes())
        self.assertEqual(len(set(icon_crops)), 4, "Each severity must have a distinct micro-icon")

    def test_notice_view_w3_unified_warning_and_ok_format(self) -> None:
        v_warn = NoticeView(
            title="USB NOT READY",
            lines=[
                "USB HID interface is not available on this port.",
                "Enable HID Mode under Utilities > USB Mode and reboot.",
            ],
            level=NoticeLevel.WARNING,
        )
        v_ok = NoticeView(
            title="CONNECTED",
            lines=["Net: Office_5G", "IP: 192.168.1.105"],
            level=NoticeLevel.OK,
        )

        img_w, draw_w = _new_canvas()
        v_warn.render(draw_w, OLED_WIDTH, OLED_HEIGHT)
        _assert_clean_outer_margin(self, img_w, "NoticeView WARNING W3")

        img_ok, draw_ok = _new_canvas()
        v_ok.render(draw_ok, OLED_WIDTH, OLED_HEIGHT)
        _assert_clean_outer_margin(self, img_ok, "NoticeView OK W3")

        # Finished UpdateProgressView (success and error) also uses W3 frame
        for ok_flag in (True, False):
            up = UpdateProgressView(title="UPDATE SYSTEM")
            up.set_completed(success=ok_flag, summary="Summary", details=["Test detail"])
            img_up, draw_up = _new_canvas()
            up.render(draw_up, OLED_WIDTH, OLED_HEIGHT)
            _assert_clean_outer_margin(self, img_up, f"UpdateProgressView W3 ok={ok_flag}")
            px_up = img_up.load()
            self.assertNotEqual(px_up[2, 30], 0)
            self.assertNotEqual(px_up[125, 30], 0)
            self.assertNotEqual(px_up[3, 6], 0)
            self.assertNotEqual(px_up[3, 57], 0)

        # Long warning with >3 wrapped lines allows scrolling
        v_warn.handle_input(InputEvent.DOWN)
        self.assertGreater(v_warn.scroll_offset, 0)

    def test_confirm_dialog_c1_safe_default_focus_and_navigation(self) -> None:
        confirmed = []
        dlg = ConfirmDialogView(
            title="POWER OFF",
            question="POWER OFF DEVICE?",
            icon_name="POWEROFF",
            cancel_label="NO",
            confirm_label="OFF",
            on_confirm=lambda: confirmed.append(True),
            default_confirm=False,
        )
        self.assertFalse(dlg.selected_confirm)

        img_no, draw_no = _new_canvas()
        dlg.render(draw_no, OLED_WIDTH, OLED_HEIGHT)
        _assert_clean_outer_margin(self, img_no, "ConfirmDialogView NO focused")
        # Focus on NO -> left button interior inverted (x=10, y=46 lit)
        self.assertNotEqual(img_no.load()[10, 46], 0)
        self.assertEqual(img_no.load()[80, 46], 0)

        # Default ENTER cancels without confirming
        self.assertEqual(dlg.handle_input(InputEvent.ENTER).action_type, ViewActionType.POP_VIEW)
        self.assertEqual(len(confirmed), 0)

        # RIGHT moves focus to confirm
        self.assertEqual(dlg.handle_input(InputEvent.RIGHT).action_type, ViewActionType.NONE)
        self.assertTrue(dlg.selected_confirm)

        img_yes, draw_yes = _new_canvas()
        dlg.render(draw_yes, OLED_WIDTH, OLED_HEIGHT)
        _assert_clean_outer_margin(self, img_yes, "ConfirmDialogView confirm focused")
        self.assertEqual(img_yes.load()[10, 46], 0)
        self.assertNotEqual(img_yes.load()[80, 46], 0)

        # KEY3 always cancels even when confirm is selected
        self.assertEqual(dlg.handle_input(InputEvent.KEY3).action_type, ViewActionType.POP_VIEW)
        self.assertEqual(len(confirmed), 0)

        # LEFT returns to NO; RIGHT + ENTER fires on_confirm
        dlg.handle_input(InputEvent.LEFT)
        self.assertFalse(dlg.selected_confirm)
        dlg.handle_input(InputEvent.RIGHT)
        self.assertEqual(dlg.handle_input(InputEvent.ENTER).action_type, ViewActionType.NONE)
        self.assertEqual(len(confirmed), 1)

        # Verify size and margins of REBOOT dialog
        dlg_reb = ConfirmDialogView(
            title="REBOOT",
            question="REBOOT DEVICE?",
            icon_name="REBOOT",
            cancel_label="NO",
            confirm_label="REBOOT",
        )
        img_reb, draw_reb = _new_canvas()
        dlg_reb.render(draw_reb, OLED_WIDTH, OLED_HEIGHT)
        _assert_clean_outer_margin(self, img_reb, "ConfirmDialogView REBOOT")


class TestTelemetryPluginsMetrics(unittest.TestCase):
    """Validates that battery and system plugins expose structured metrics."""

    def test_battery_and_system_plugins_return_structured_metrics(self) -> None:
        bat_res = BatteryStatusPlugin().run()
        self.assertEqual(bat_res.status, DiagnosticStatus.SUCCESS)
        self.assertIsInstance(bat_res.metrics, dict)
        for key in ("percentage", "voltage", "current_ma", "power_w", "is_charging", "is_power_plugged"):
            self.assertIn(key, bat_res.metrics)

        sys_res = SystemStatusPlugin().run()
        self.assertEqual(sys_res.status, DiagnosticStatus.SUCCESS)
        self.assertIsInstance(sys_res.metrics, dict)
        for key in ("temp", "load", "cpu_count", "ram_used_mb", "ram_total_mb", "ram_pct", "kernel", "uptime", "hostname"):
            self.assertIn(key, sys_res.metrics)


class TestREIAppDryRunSmoke(unittest.TestCase):
    """Full REIApp smoke test and OLED pixel-width regression guards in REI_DRY_RUN=1 mode."""

    def test_app_initializes_and_renders_root_menu(self) -> None:
        prev = os.environ.get("REI_DRY_RUN")
        os.environ["REI_DRY_RUN"] = "1"
        try:
            from main import REIApp

            app = REIApp()
            try:
                buf = app.screen_manager.render()
                self.assertEqual(buf.size, (OLED_WIDTH, OLED_HEIGHT))
                _assert_clean_outer_margin(self, buf, "REIApp root menu")

                self.assertIsInstance(app._detail_views["diag_battery"], BatteryTelemetryView)
                self.assertIsInstance(app._detail_views["diag_system"], SystemTelemetryView)

                # Verify POWER OFF prompts confirmation dialog before executing
                root_deck = app.screen_manager.current_view
                util_deck = root_deck.cards[0].submenu
                power_card = next(c for c in util_deck.cards if c.title == "POWER")
                power_deck = power_card.submenu
                poweroff_card = next(c for c in power_deck.cards if c.title == "POWER OFF")
                self.assertIsNone(poweroff_card.submenu)
                self.assertIsNotNone(poweroff_card.on_select)
                poweroff_card.on_select()
                self.assertIsInstance(app.screen_manager.current_view, ConfirmDialogView)
                self.assertFalse(app.screen_manager.current_view.selected_confirm)
            finally:
                app.shutdown()
        finally:
            if prev is None:
                os.environ.pop("REI_DRY_RUN", None)
            else:
                os.environ["REI_DRY_RUN"] = prev

    def test_all_menu_labels_and_chrome_tags_fit_oled_pixel_budgets(self) -> None:
        prev = os.environ.get("REI_DRY_RUN")
        os.environ["REI_DRY_RUN"] = "1"
        try:
            from main import REIApp

            app = REIApp()
            try:
                _, draw = _new_canvas()
                body_font = get_body_font()
                small_font = get_small_font()

                visited = set()
                decks_checked = 0
                cards_checked = 0

                def walk_deck(deck: HeroCardDeckView, path: str) -> None:
                    nonlocal decks_checked, cards_checked
                    if id(deck) in visited:
                        return
                    visited.add(id(deck))
                    decks_checked += 1
                    for card in deck.cards:
                        cards_checked += 1
                        width_px = measure_text_px(draw, card.title.upper(), body_font)
                        self.assertLessEqual(
                            width_px,
                            116,
                            f"Menu card '{path}/{card.title}' width {width_px}px exceeds 116px OLED budget",
                        )
                        if isinstance(card.submenu, HeroCardDeckView):
                            walk_deck(card.submenu, f"{path}/{card.title}")

                walk_deck(app.screen_manager.current_view, "ROOT")
                self.assertGreaterEqual(decks_checked, 10)
                self.assertGreaterEqual(cards_checked, 30)

                # ConfirmDialogView button labels must fit <= 51 px
                for btn in ("NO", "YES", "OFF", "REBOOT"):
                    w = measure_text_px(draw, btn, body_font)
                    self.assertLessEqual(w, 51, f"Confirm button '{btn}' width {w}px exceeds 51px budget")

                # Instrument-frame right status tags must fit <= 34 px
                for tag in ("OK", "WARN", "ERR", "CHG", "LOW", "FULL", "1/2", "9/9"):
                    w = measure_text_px(draw, tag, small_font)
                    self.assertLessEqual(w, 34, f"Status tag '{tag}' width {w}px exceeds 34px budget")
            finally:
                app.shutdown()
        finally:
            if prev is None:
                os.environ.pop("REI_DRY_RUN", None)
            else:
                os.environ["REI_DRY_RUN"] = prev


if __name__ == "__main__":
    unittest.main()
