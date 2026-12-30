"""
REI - OLED view for Wi-Fi password entry via a physical USB keyboard.

Aligned with REI's unified visual system (Option 3 - Compact field):
- Thin instrument frame (2, 6)-(125, 57) with SSID and layout badge (LA/ES/US)
  embedded in the top border and a clean bottom border.
- Top status row: visibility (Hidden/Visible) + NN/63 counter, or an
  error/warning message without obscuring the entered password.
- Compact input field (18 px tall) with round dots (hidden), scrolling
  plaintext (visible), or a contextual prompt.
"""

import logging
from typing import Any, Callable, Optional, Tuple

from PIL import ImageDraw

from core.parser import sanitize_oled_text
from core.wifi import WiFiErrorCode, validate_wifi_password
from .display import BaseView, ViewAction, ViewActionType
from .input_handler import InputEvent
from .keyboard_layouts import get_layout_badge
from .theme import (
    draw_instrument_frame,
    draw_mini_glyph,
    draw_text_vcenter,
    fit_text_px,
    measure_text_px,
)

logger = logging.getLogger("REI.UI.WiFiPassword")

MAX_PASSWORD_LENGTH = 63

# Geometry aligned to the instrument frame (2, 6)-(125, 57)
PW_BOX: Tuple[int, int, int, int] = (6, 31, 121, 48)
DOT_SPACING = 6
DOT_SIZE = 4


class WiFiPasswordView(BaseView):
    """
    Unified Wi-Fi password prompt using a physical USB keyboard.

    Controls:
    - Physical USB keyboard (CHAR): types password characters.
    - Backspace / Delete: removes the last character.
    - KEY2 / Tab / F2: toggles hiding/showing the password.
    - ENTER / KEY1 / PRESS: validates the passphrase and starts connection.
    - KEY3 / ESC / BACK: cancels and returns to the previous menu.
    """

    accepts_text_input: bool = True

    def __init__(
        self,
        ssid: str,
        title: Optional[str] = None,
        on_submit: Optional[Callable[[str, str], None]] = None,
        security: str = "WPA2-PSK",
        masked: bool = True,
        max_length: int = MAX_PASSWORD_LENGTH,
        initial_text: str = "",
        keyboard_status: Optional[Callable[[], bool]] = None,
        layout_provider: Optional[Callable[[], str]] = None,
        usb_gadget_active: bool = False,
    ):
        header_title = title or f"NET: {ssid}"
        super().__init__(title=header_title)
        self.ssid = ssid
        self.on_submit = on_submit
        self.security = (security or "").upper()
        self.max_length = max_length
        self.password: str = (initial_text or "")[:max_length]
        self.is_visible: bool = not bool(masked)
        self.error_message: str = ""
        self.keyboard_status = keyboard_status
        self.layout_provider = layout_provider
        self.usb_gadget_active = bool(usb_gadget_active)

        # Blinking cursor state (30 FPS) and non-blocking keyboard detection
        self.cursor_visible: bool = True
        self._cursor_tick: int = 0
        self._keyboard_connected: bool = (
            bool(keyboard_status()) if keyboard_status is not None else True
        )
        raw_layout = layout_provider() if layout_provider is not None else "latam"
        self._active_layout: str = raw_layout if isinstance(raw_layout, str) else "latam"
        self._submitted: bool = False

    @property
    def is_masked(self) -> bool:
        """Backward compatibility with legacy view attributes: True when hidden."""
        return not self.is_visible

    @is_masked.setter
    def is_masked(self, value: bool) -> None:
        self.is_visible = not bool(value)

    @property
    def input_text(self) -> str:
        """Compatibility alias for reading the entered text directly."""
        return self.password

    def set_text(self, text: str) -> None:
        """Sets the password directly and clears previous error notices."""
        self.password = (text or "")[: self.max_length]
        self.error_message = ""
        self._submitted = False

    def _append_char(self, char: Optional[str]) -> None:
        """Appends a printable character respecting valid spaces and PSK length limit."""
        if not char or len(char) != 1:
            return
        if ord(char) < 32 or ord(char) == 127 or char in ("\r", "\n", "\t"):
            return
        if len(self.password) >= self.max_length:
            self.error_message = f"Max. {self.max_length} chars"
            return
        self.password += char
        self.error_message = ""

    def _backspace(self) -> None:
        """Deletes the last entered character."""
        if self.password:
            self.password = self.password[:-1]
        self.error_message = ""

    def toggle_visibility(self) -> bool:
        """Toggles password visibility and returns the new state."""
        self.is_visible = not self.is_visible
        return self.is_visible

    def _validate(self) -> Tuple[bool, str]:
        """Validates length and characters according to the network security type."""
        valid, err_msg, code = validate_wifi_password(self.password, security=self.security)
        if not valid and code != WiFiErrorCode.NONE:
            return False, err_msg
        return True, ""

    def _submit_password(self) -> ViewAction:
        """Validates the password and runs the connection callback when valid."""
        if self._submitted:
            return ViewAction(ViewActionType.NONE)

        is_valid, err_msg = self._validate()
        if not is_valid:
            self.error_message = err_msg
            return ViewAction(ViewActionType.NONE)

        self._submitted = True
        try:
            if self.on_submit:
                self.on_submit(self.ssid, self.password)
                return ViewAction(ViewActionType.NONE)
        except Exception as ex:
            self._submitted = False
            logger.exception(f"Error submitting Wi-Fi password: {ex}")
            self.error_message = "Connection error"
            return ViewAction(ViewActionType.NONE)

        return ViewAction(
            ViewActionType.EXECUTE_TASK,
            task_id="sys_wifi_connect",
            payload={"ssid": self.ssid, "password": self.password},
        )

    def update(self) -> None:
        """Updates cursor blink and keyboard status without blocking I/O."""
        self._cursor_tick = (self._cursor_tick + 1) % 30
        self.cursor_visible = self._cursor_tick < 15

        if self.keyboard_status is not None:
            try:
                self._keyboard_connected = bool(self.keyboard_status())
            except Exception as ex:
                logger.debug(f"Failed checking keyboard status: {ex}")
                self._keyboard_connected = False

        if self.layout_provider is not None:
            try:
                raw_layout = self.layout_provider()
                if isinstance(raw_layout, str):
                    self._active_layout = raw_layout
            except Exception as ex:
                logger.debug(f"Failed querying keyboard layout: {ex}")

    def handle_input(self, event: InputEvent, char: Optional[str] = None, **kwargs: Any) -> ViewAction:
        """Processes USB keyboard and OLED HAT physical button events."""
        if event == InputEvent.CHAR:
            self._append_char(char)
            return ViewAction(ViewActionType.NONE)

        if event == InputEvent.BACKSPACE:
            self._backspace()
            return ViewAction(ViewActionType.NONE)

        if event == InputEvent.KEY2:
            self.toggle_visibility()
            return ViewAction(ViewActionType.NONE)

        if event in (InputEvent.ENTER, InputEvent.KEY1, InputEvent.PRESS):
            return self._submit_password()

        if event in (InputEvent.KEY3, InputEvent.ESCAPE, InputEvent.BACK):
            return ViewAction(ViewActionType.POP_VIEW)

        return ViewAction(ViewActionType.NONE)

    def _fit_text_to_width(self, draw: ImageDraw.ImageDraw, text: str, max_px: int) -> str:
        """Truncates text on the right to fit exactly within max_px pixels."""
        return fit_text_px(draw, text, self.font, max_px)

    def _fit_tail_window(
        self,
        draw: ImageDraw.ImageDraw,
        display_text: str,
        cursor_char: str,
        max_px: int,
    ) -> Tuple[str, bool]:
        """
        Fits the visible tail window of the password using real pixel widths.
        Returns (visible_text, was_scrolled).
        """
        if measure_text_px(draw, display_text + cursor_char, self.font) <= max_px:
            return display_text, False

        inner_px = max(12, max_px - 8)
        visible = display_text
        while visible and measure_text_px(draw, visible + cursor_char, self.font) > inner_px:
            visible = visible[1:]
        return visible, True

    # ------------------------------------------------------------------ #
    # Unified rendering (Option 3 - Compact field + clean bottom border)
    # ------------------------------------------------------------------ #

    def render(self, draw: ImageDraw.ImageDraw, width: int = 128, height: int = 64) -> None:
        """Renders the unified Wi-Fi password interface on the 1-bit 128x64 canvas."""
        has_alert = bool(self.error_message or self.usb_gadget_active or not self._keyboard_connected)
        frame_title = self.ssid or self.title or "WI-FI PASS"
        badge = get_layout_badge(self._active_layout)

        inner_x1, _, inner_x2, _ = draw_instrument_frame(
            draw,
            title=frame_title,
            icon_glyph="warn" if has_alert else None,
            right_text=badge,
            font=self.small_font,
            width=width,
            height=height,
        )
        self._draw_status_line(draw, inner_x1, inner_x2)
        self._draw_password_field(draw, inner_x1, inner_x2)

    def _draw_status_line(self, draw: ImageDraw.ImageDraw, inner_x1: int, inner_x2: int) -> None:
        """Clean top status row: error/alert or visibility (Hidden/Visible) + counter."""
        y_top, y_bottom = 15, 24
        inner_w = max(16, inner_x2 - inner_x1 + 1)

        if self.error_message:
            err_txt = fit_text_px(draw, self.error_message, self.font, inner_w)
            draw_text_vcenter(draw, err_txt, x=inner_x1, y_top=y_top, y_bottom=y_bottom, font=self.font, fill="white")
            return

        if self.usb_gadget_active:
            msg = fit_text_px(draw, "USB in HID mode", self.font, inner_w)
            draw_text_vcenter(draw, msg, x=inner_x1, y_top=y_top, y_bottom=y_bottom, font=self.font, fill="white")
            return

        if not self._keyboard_connected:
            msg = fit_text_px(draw, "Plug USB keyboard", self.font, inner_w)
            draw_text_vcenter(draw, msg, x=inner_x1, y_top=y_top, y_bottom=y_bottom, font=self.font, fill="white")
            return

        eye_glyph = "eye_open" if self.is_visible else "eye_closed"
        gw = draw_mini_glyph(draw, eye_glyph, x=inner_x1, y=17, fill="white")
        mode_txt = "Visible" if self.is_visible else "Hidden"
        counter_txt = f"{len(self.password)}/{self.max_length}"
        counter_w = measure_text_px(draw, counter_txt, self.small_font)
        counter_x = max(inner_x1 + gw + 28, inner_x2 - counter_w + 1)

        mode_max_px = max(12, counter_x - (inner_x1 + gw + 3) - 4)
        fitted_mode = fit_text_px(draw, mode_txt, self.small_font, mode_max_px)
        if fitted_mode:
            draw_text_vcenter(
                draw,
                fitted_mode,
                x=inner_x1 + gw + 3,
                y_top=y_top,
                y_bottom=y_bottom,
                font=self.small_font,
                fill="white",
            )
        draw_text_vcenter(
            draw,
            counter_txt,
            x=counter_x,
            y_top=y_top,
            y_bottom=y_bottom,
            font=self.small_font,
            fill="white",
        )

    def _draw_password_field(self, draw: ImageDraw.ImageDraw, inner_x1: int, inner_x2: int) -> None:
        """Compact 18 px input field: dots, visible text, or contextual prompt."""
        box = (inner_x1, PW_BOX[1], inner_x2, PW_BOX[3])
        draw.rectangle(box, outline="white", fill="black")

        display_pw = sanitize_oled_text(self.password)
        if not display_pw:
            self._draw_empty_prompt(draw, box)
        elif self.is_visible:
            self._draw_visible_password(draw, display_pw, box)
        else:
            self._draw_masked_password(draw, len(display_pw), box)

    def _draw_empty_prompt(self, draw: ImageDraw.ImageDraw, box: Tuple[int, int, int, int]) -> None:
        """Clean helper text inside the field when no characters have been entered."""
        x1, y1, x2, y2 = box
        if self.usb_gadget_active:
            prompt = "Use normal USB"
        elif not self._keyboard_connected:
            prompt = "Waiting for USB..."
        else:
            prompt = "Enter password..."

        max_px = max(12, (x2 - x1) - 10)
        fitted = fit_text_px(draw, prompt, self.small_font, max_px)
        draw_text_vcenter(draw, fitted, x=x1 + 4, y_top=y1 + 2, y_bottom=y2 - 2, font=self.small_font, fill="white")
        if self.cursor_visible and self._keyboard_connected and not self.usb_gadget_active:
            cursor_x = min(x1 + 4 + measure_text_px(draw, fitted, self.small_font) + 2, x2 - 3)
            draw.rectangle((cursor_x, y1 + 4, cursor_x + 1, y2 - 4), fill="white")

    def _draw_visible_password(
        self,
        draw: ImageDraw.ImageDraw,
        display_pw: str,
        box: Tuple[int, int, int, int],
    ) -> None:
        """Plaintext password with sliding window and cursor."""
        x1, y1, x2, y2 = box
        cursor_char = "_" if self.cursor_visible else " "
        max_px = max(16, (x2 - x1) - 8)
        visible_pw, scrolled = self._fit_tail_window(draw, display_pw, cursor_char, max_px=max_px)
        start_x = x1 + 4
        if scrolled:
            draw_text_vcenter(draw, "<", x=start_x, y_top=y1 + 2, y_bottom=y2 - 2, font=self.font)
            start_x += 8
        draw_text_vcenter(
            draw,
            visible_pw + cursor_char,
            x=start_x,
            y_top=y1 + 2,
            y_bottom=y2 - 2,
            font=self.font,
        )

    def _draw_masked_password(
        self,
        draw: ImageDraw.ImageDraw,
        count: int,
        box: Tuple[int, int, int, int],
    ) -> None:
        """Hidden password drawn as round dots; never renders plaintext characters."""
        x1, y1, x2, y2 = box
        dy1 = (y1 + y2) // 2 - (DOT_SIZE // 2)
        dy2 = dy1 + DOT_SIZE - 1
        inner_right = x2 - 4

        start_x = x1 + 5
        span = (count - 1) * DOT_SPACING + DOT_SIZE
        if start_x + span > inner_right:
            draw_text_vcenter(draw, "<", x=start_x, y_top=y1 + 2, y_bottom=y2 - 2, font=self.font)
            start_x += 8

        max_dots = max(1, (inner_right - start_x - DOT_SIZE) // DOT_SPACING + 1)
        shown = min(count, max_dots)
        last_x = start_x
        for i in range(shown):
            last_x = start_x + i * DOT_SPACING
            draw.ellipse((last_x, dy1, last_x + DOT_SIZE - 1, dy2), fill="white")

        if self.cursor_visible:
            cursor_x = min(last_x + DOT_SIZE + 2, x2 - 3)
            draw.rectangle((cursor_x, y1 + 4, cursor_x + 1, y2 - 4), fill="white")
