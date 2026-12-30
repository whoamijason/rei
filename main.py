"""
REI - Main Application Entry Point
Pocket autonomous network & endpoint diagnostic tool for Raspberry Pi Zero 2 W.
Hardware: Waveshare 1.3" OLED HAT (SH1106, 128x64 px) with 5-way joystick & 3 buttons.
Architecture: 100% OOP, Decoupled Producer/Consumer, Fixed 30 FPS UI Event Loop.
"""

import json
import logging
import os
import queue
import signal
import sys
import time
from typing import Any, Callable, Dict, List, Optional

from core.ducky import DuckyInjector
from core.errors import NoticeLevel, format_oled_error, severity_to_notice_level
from core.gemini_analyzer import GeminiDiagnosticAnalyzer
from core.interfaces import DiagnosticMetric, DiagnosticResult, DiagnosticStatus, Severity
from core.manager import DiagnosticManager
from core.parser import shorten_oled_label, wrap_oled_lines
from core.plugins import (
    AppUpdatePlugin,
    BatteryStatusPlugin,
    CiscoSerialPlugin,
    CiscoSSHPlugin,
    IPAddressPlugin,
    LinuxSSHPlugin,
    PoweroffPlugin,
    RebootPlugin,
    SNMPScanPlugin,
    SystemStatusPlugin,
    SystemUpdatePlugin,
    VaultPlugin,
    WiFiConnectPlugin,
    WiFiDisconnectPlugin,
    WiFiForgetPlugin,
    WiFiSavedListPlugin,
    WiFiScanPlugin,
    WindowsRNDISPlugin,
    execute_system_poweroff,
)
from core.usb_modes import USBMode, USBModeManager
from core.web_server import REIWebServer
from core.wifi import WiFiManager
from plugins.endpoints.base import ENDPOINT_AUDIT_KEYS, ENDPOINT_MENU_CATEGORIES
from plugins.endpoints.hid_linux import LinuxHIDPlugin
from plugins.endpoints.hid_windows import WindowsHIDPlugin
from plugins.switches import DEFAULT_SWITCH_REGISTRY, SWITCH_MENU_CATEGORIES
from ui.display import (
    BatteryTelemetryView,
    ConfirmDialogView,
    ConsoleCredentialView,
    DetailCardView,
    DetailHero,
    DetailPage,
    DetailRow,
    HeroCard,
    HeroCardDeckView,
    KeyboardInputView,
    NoticeView,
    QRCodeView,
    ScreenManager,
    SystemTelemetryView,
    UpdateProgressView,
    ViewAction,
    ViewActionType,
    VirtualKeyboardInputView,
    WiFiPasswordView,
)
from ui.input_handler import GPIOInputHandler, InputEvent

# Configure high-performance logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("REI.Main")


class REIApp:
    """
    Main Application Controller for REI.
    Orchestrates ScreenManager, GPIOInputHandler, DiagnosticManager,
    FastAPI Telemetry Server, USB Mode Manager, and Gemini AI Analyzer.
    """

    TARGET_FPS = 30
    FRAME_DURATION = 1.0 / float(TARGET_FPS)

    def __init__(self):
        self.running = False

        # 1. Load operational settings
        self.settings = self._load_settings()

        # 2. Initialize Core Subsystems
        input_cfg = self.settings.get("input", {})
        self.input_handler = GPIOInputHandler(
            keyboard_layout=input_cfg.get("keyboard_layout")
        )
        self.screen_manager = ScreenManager(
            width=self.settings.get("display", {}).get("width", 128),
            height=self.settings.get("display", {}).get("height", 64),
            rotate=self.settings.get("display", {}).get("rotate", 2),
        )
        if not getattr(self.screen_manager, "display_ready", True):
            logger.error(
                "OLED panel is NOT available: UI is rendering to a virtual framebuffer "
                "and the physical display will remain blank. Check /dev/spidev0.0 "
                "(lsmod spidev, dtparam=spi=on in config.txt, and reboot)."
            )
        self.diag_manager = DiagnosticManager(max_workers=2)

        # 3. Initialize Autonomous Network, USB & AI Services
        server_cfg = self.settings.get("server", {})
        self.web_server = REIWebServer(
            host=server_cfg.get("host", "0.0.0.0"),
            port=server_cfg.get("port", 8000),
            base_url=server_cfg.get("report_base_url", "http://10.0.0.1:8000"),
            qr_preferred_interface=server_cfg.get("qr_preferred_interface", "wlan0"),
        )
        self.web_server.start()

        self.usb_manager = USBModeManager()
        self.ducky_injector = DuckyInjector()
        gemini_cfg = self.settings.get("gemini", {})
        self.gemini_analyzer = GeminiDiagnosticAnalyzer(
            api_key=gemini_cfg.get("api_key"),
            model=gemini_cfg.get("model"),
            timeout_seconds=gemini_cfg.get("timeout_seconds"),
        )

        self.wifi_manager = WiFiManager()
        self._ui_callbacks: queue.Queue = queue.Queue()

        # 4. Register Diagnostic Plugins
        self._register_plugins()

        # 5. Cache of Views for background updates
        self._detail_views: Dict[str, DetailCardView] = {}
        self._progress_views: Dict[str, UpdateProgressView] = {}

        # 6. Build Hierarchical Menu Tree (Strict AGENTS.md Spec)
        self._build_menu_hierarchy()

        # 7. Handle POSIX termination signals
        signal.signal(signal.SIGINT, self._handle_signal)
        signal.signal(signal.SIGTERM, self._handle_signal)

    def _load_settings(self) -> dict:
        """Loads configuration from config/settings.json or project root."""
        possible_paths = [
            "config/settings.json",
            os.path.join(os.path.dirname(os.path.abspath(__file__)), "config", "settings.json"),
            os.path.join(os.path.dirname(os.path.abspath(__file__)), "settings.json"),
            "settings.json",
        ]
        for config_path in possible_paths:
            if os.path.isfile(config_path):
                try:
                    with open(config_path, "r", encoding="utf-8") as f:
                        return json.load(f)
                except Exception as ex:
                    logger.warning(f"Error loading settings from {config_path}: {ex}")
        return {}

    def _register_plugins(self) -> None:
        """Instantiates and registers all decoupled diagnostic plugins."""
        plugins = [
            IPAddressPlugin(),
            WiFiScanPlugin(wifi_mgr=self.wifi_manager),
            WiFiConnectPlugin(wifi_mgr=self.wifi_manager),
            WiFiSavedListPlugin(wifi_mgr=self.wifi_manager),
            WiFiDisconnectPlugin(wifi_mgr=self.wifi_manager),
            WiFiForgetPlugin(wifi_mgr=self.wifi_manager),
            BatteryStatusPlugin(),
            SystemStatusPlugin(),
            CiscoSerialPlugin(web_server=self.web_server),
            CiscoSSHPlugin(),
            SNMPScanPlugin(),
            WindowsRNDISPlugin(),
            LinuxSSHPlugin(),
            VaultPlugin(),
            PoweroffPlugin(),
            RebootPlugin(),
            SystemUpdatePlugin(),
            AppUpdatePlugin(),
            WindowsHIDPlugin(injector=self.ducky_injector, web_server=self.web_server),
            LinuxHIDPlugin(injector=self.ducky_injector, web_server=self.web_server),
        ]
        for plugin in plugins:
            self.diag_manager.register_plugin(plugin)

    def _create_detail_view(self, task_id: str, title: str) -> DetailCardView:
        """Factory for detail card views wired to asynchronous plugin triggers."""
        def trigger_diagnostic():
            self._trigger_task(task_id)

        view = DetailCardView(
            title=title,
            initial_lines=["Starting diagnostic..."],
            on_refresh=trigger_diagnostic,
        )
        self._detail_views[task_id] = view
        return view

    def _create_update_view(self, task_id: str, title: str) -> UpdateProgressView:
        """Factory for blocking update progress views wired to asynchronous updates."""
        def on_start():
            self._trigger_update_task(task_id)

        view = UpdateProgressView(
            title=title,
            on_start=on_start,
        )
        self._progress_views[task_id] = view
        return view

    def _trigger_task(self, task_id: str) -> None:
        """Submits a diagnostic task to the background worker pool."""
        detail_view = self._detail_views.get(task_id)
        if detail_view:
            detail_view.set_content(
                lines=["Querying data..."],
                status="RUN",
                is_loading=True,
                level=NoticeLevel.INFO,
            )

        started = self.diag_manager.execute_async(
            plugin_id=task_id,
            on_complete=self._on_task_completed,
        )
        if not started and detail_view:
            detail_view.set_content(
                lines=["Task is already running.", "Wait a few seconds."],
                status="WARN",
                is_loading=False,
                level=NoticeLevel.WARNING,
            )

    def _trigger_update_task(self, task_id: str) -> None:
        """Submits a critical update task with streaming progress to worker pool."""
        progress_view = self._progress_views.get(task_id)
        if not progress_view:
            return

        progress_view.reset("Starting process...")
        progress_view._started = True

        def on_progress(msg: str, pct: float) -> None:
            progress_view.set_progress(msg, pct)

        started = self.diag_manager.execute_async(
            plugin_id=task_id,
            on_complete=self._on_task_completed,
            on_progress=on_progress,
        )
        if not started:
            progress_view.set_completed(
                success=False,
                summary="Process already active",
                details=["Wait for the current update to finish."],
            )

    def _on_task_completed(self, result: DiagnosticResult) -> None:
        """Callback invoked by worker thread when diagnostic completes."""
        logger.info(f"Task completed: {result.plugin_name} ({result.status.name})")

    # =========================================================================
    # PC ENDPOINT DIAGNOSTIC ORCHESTRATION (RUBBER DUCKY + AI + QR)
    # =========================================================================

    def _start_endpoint_diagnostic(self, os_type: str, layout: str, category: str) -> None:
        """
        Executes USB HID Rubber Ducky diagnostic workflow:
        1. Displays strictly locked UpdateProgressView.
        2. Injects OS-specific payload and awaits HTTP telemetry.
        3. Offers Post-Diagnostic Hero Cards: [AI ANALYSIS] vs [REPORT NO AI].
        4. Renders dynamic QR code on OLED for smartphone downloading.
        """
        os_name = "WINDOWS" if os_type == "windows" else "LINUX"
        progress_view = UpdateProgressView(title=f"DIAG {os_name[:6]}")
        progress_view.stage_message = "Preparing Ducky..."
        progress_view.progress = 0.05
        progress_view.is_running = True
        progress_view.is_finished = False
        self.screen_manager.push_view(progress_view)

        def on_progress(msg: str, pct: float):
            progress_view.set_progress(msg, pct)

        def on_diagnostic_finished(result: DiagnosticResult) -> None:
            def finish_on_ui() -> None:
                if result.status != DiagnosticStatus.SUCCESS:
                    progress_view.set_completed(
                        success=False,
                        summary=result.summary or "Injection error",
                        details=result.details if result.details else ["Telemetry collection failed."],
                    )
                else:
                    if self.screen_manager.current_view is progress_view:
                        self.screen_manager.pop_view()
                    self._display_post_diagnostic_menu(result, os_type, layout, category)

            self._schedule_ui(finish_on_ui)

        # Configure plugin context and launch asynchronously
        plugin_id = "diag_win_hid" if os_type == "windows" else "diag_linux_hid"
        plugin = self.diag_manager.get_plugin(plugin_id)
        if isinstance(plugin, (WindowsHIDPlugin, LinuxHIDPlugin)):
            plugin.set_context(category=category, layout=layout, web_server=self.web_server)

        started = self.diag_manager.execute_async(
            plugin_id=plugin_id,
            on_complete=on_diagnostic_finished,
            on_progress=on_progress,
        )
        if not started:
            progress_view.set_completed(
                success=False,
                summary="Diagnostic busy",
                details=["Another HID diagnostic is running.", "Wait a moment and retry."],
            )

    def _display_post_diagnostic_menu(
        self,
        result: DiagnosticResult,
        os_type: str,
        layout: str,
        category: str,
    ) -> None:
        """Constructs Hero Card deck offering AI analysis vs direct offline report."""
        deck_post = HeroCardDeckView("POST-DIAGNOSTIC")

        # Option 1: AI Analysis (Gemini)
        def handle_ai_choice():
            self._execute_ai_analysis(result)

        card_ai = HeroCard(
            title="AI ANALYSIS",
            icon_name="AI",
            on_select=handle_ai_choice,
        )

        # Option 2: Offline Report (No AI)
        def handle_direct_report():
            self._display_qr_report(result)

        card_no_ai = HeroCard(
            title="REPORT NO AI",
            icon_name="REPORT",
            on_select=handle_direct_report,
        )

        deck_post.add_card(card_ai)
        deck_post.add_card(card_no_ai)
        self.screen_manager.push_view(deck_post)

    def _execute_ai_analysis(self, result: DiagnosticResult) -> None:
        """Runs Gemini AI analysis in background and presents QR code upon completion."""
        ai_progress = UpdateProgressView(title="QUERYING AI", indeterminate=True)
        ai_progress.stage_message = "Analyzing data..."
        ai_progress.is_running = True
        ai_progress.is_finished = False
        self.screen_manager.push_view(ai_progress)

        def worker_ai() -> None:
            try:
                report_id = result.metadata.get("report_id", "latest")
                stored_report = (
                    self.web_server.get_report(report_id)
                    if hasattr(self.web_server, "get_report")
                    else self.web_server.get_latest_report()
                )
                if stored_report is None:
                    stored_report = self.web_server.get_latest_report()

                telemetry_obj = getattr(stored_report, "telemetry", {}) if stored_report else {}
                switch_audit_obj = getattr(stored_report, "switch_audit", None) if stored_report else None
                if not switch_audit_obj and isinstance(result.metrics, dict):
                    switch_audit_obj = result.metrics.get("switch_audit")

                payload: Dict[str, Any] = {
                    "device_kind": result.metadata.get("device_kind", "ENDPOINT"),
                    "os_type": result.metadata.get("os_type") or getattr(stored_report, "os_type", "PC"),
                    "category": (
                        result.metadata.get("category")
                        or getattr(stored_report, "category", None)
                        or result.metadata.get("category_label")
                        or result.summary
                    ),
                    "category_label": result.metadata.get("category_label") or result.summary,
                    "hostname": result.metadata.get("hostname") or getattr(stored_report, "hostname", "Remote Host"),
                    "telemetry": telemetry_obj,
                }
                if stored_report:
                    for audit_key in ENDPOINT_AUDIT_KEYS:
                        audit_block = getattr(stored_report, audit_key, None)
                        if isinstance(audit_block, dict) and audit_block:
                            payload[audit_key] = audit_block
                if switch_audit_obj:
                    payload["switch_audit"] = switch_audit_obj

                ai_res = self.gemini_analyzer.analyze_diagnostic(payload)
                result.ai_analysis = ai_res
                self.web_server.attach_ai_analysis(
                    report_id=report_id,
                    ai_data=ai_res,
                    overall_status=ai_res.get("overall_status", "OK"),
                )

                def on_done() -> None:
                    if self.screen_manager.current_view is ai_progress:
                        self.screen_manager.pop_view()
                    self._display_qr_report(result)

                time.sleep(0.25)
                self._schedule_ui(on_done)
            except Exception as ex:
                logger.exception(f"AI analysis error: {ex}")
                formatted = format_oled_error(ex, fallback_title="AI ERROR")

                def on_fail() -> None:
                    ai_progress.set_completed(
                        success=False,
                        summary=formatted.title,
                        details=formatted.lines,
                    )

                self._schedule_ui(on_fail)

        # Submit AI task to diagnostic manager worker pool
        self.diag_manager._executor.submit(worker_ai)

    def _display_qr_report(self, result: DiagnosticResult) -> None:
        """Pushes the QRCodeView to screen allowing the technician to scan with smartphone."""
        report_id = result.metadata.get("report_id", "latest")
        primary_url, primary_label = self.web_server.get_qr_url(report_id)
        usb_url, _ = self.web_server.get_qr_url(report_id, force_interface="usb")

        # If primary is already USB (no Wi-Fi/LAN), don't set alt_url
        alt_url = usb_url if primary_url != usb_url else None
        alt_label = "USB" if alt_url else None

        qr_view = QRCodeView(
            title="MOBILE REPORT",
            url=primary_url,
            subtitle="Scan with phone",
            alt_url=alt_url,
            net_label=primary_label,
            alt_label=alt_label,
        )
        self.screen_manager.push_view(qr_view)

    # =========================================================================
    # SWITCH CONSOLE SERIAL DIAGNOSTIC ORCHESTRATION (AUTO/MANUAL + AUTH + QR)
    # =========================================================================

    def _start_switch_serial_diagnostic(
        self,
        profile_id: Optional[str] = None,
        category: str = "GENERAL",
        credentials: Optional[Dict[str, str]] = None,
        probe_hint: Optional[Dict[str, Any]] = None,
        skip_enable: bool = False,
    ) -> None:
        """
        Orchestrates switch diagnostics over serial console:
        1. Validates that the OTG port is not locked in USB HID Gadget mode.
        2. Displays a blocking UpdateProgressView during probing and collection.
        3. If the switch requires login or enable key, opens ConsoleCredentialView via USB keyboard.
        4. Upon completion, displays POST-DIAGNOSTIC (AI ANALYSIS / REPORT NO AI -> QR).
        """
        if self._is_usb_gadget_blocking_host():
            logger.warning("Serial console blocked: USB OTG in HID Gadget mode.")
            self.screen_manager.push_view(
                NoticeView(
                    title="HID MODE ACTIVE",
                    lines=[
                        "USB in HID mode.",
                        "Switch to NORMAL",
                        "USB mode in Utilities.",
                    ],
                    level=NoticeLevel.WARNING,
                )
            )
            return

        logger.info(
            f"Starting serial console diagnostic (profile={profile_id or 'AUTO'}, "
            f"category={category}, skip_enable={skip_enable})"
        )
        progress_view = UpdateProgressView(title="SERIAL CONSOLE")
        progress_view.stage_message = "Finding serial cable..."
        progress_view.progress = 0.05
        progress_view.is_running = True
        progress_view.is_finished = False
        self.screen_manager.push_view(progress_view)

        def on_progress(msg: str, pct: float) -> None:
            progress_view.set_progress(msg, pct)

        def on_serial_finished(result: DiagnosticResult) -> None:
            def finish_on_ui() -> None:
                meta = result.metadata if isinstance(result.metadata, dict) else {}
                if meta.get("auth_required"):
                    if self.screen_manager.current_view is progress_view:
                        self.screen_manager.pop_view()
                    self._open_console_auth_flow(
                        auth_stage=str(meta.get("auth_stage") or "password"),
                        probe_hint=meta.get("probe") or probe_hint,
                        profile_id=profile_id,
                        category=category,
                        existing_credentials=dict(credentials or {}),
                        error_message=str(meta.get("auth_error") or ""),
                    )
                    return

                if result.status != DiagnosticStatus.SUCCESS:
                    progress_view.set_completed(
                        success=False,
                        summary=result.summary or "Serial console error",
                        details=result.details if result.details else ["Could not query switch."],
                    )
                    return

                if self.screen_manager.current_view is progress_view:
                    self.screen_manager.pop_view()
                self._display_post_diagnostic_menu(
                    result=result,
                    os_type=str(meta.get("os_type") or "SWITCH"),
                    layout="serial",
                    category=str(meta.get("category_label") or category),
                )

            self._schedule_ui(finish_on_ui)

        started = self.diag_manager.execute_async(
            plugin_id="diag_cisco_serial",
            on_complete=on_serial_finished,
            on_progress=on_progress,
            profile_id=profile_id,
            category=category,
            credentials=credentials,
            probe_hint=probe_hint,
            skip_enable=skip_enable,
        )
        if not started:
            progress_view.set_completed(
                success=False,
                summary="Console busy",
                details=["Another serial diagnostic", "is running. Wait a moment."],
            )

    def _open_console_auth_flow(
        self,
        auth_stage: str,
        probe_hint: Optional[Dict[str, Any]],
        profile_id: Optional[str],
        category: str,
        existing_credentials: Optional[Dict[str, str]] = None,
        error_message: str = "",
    ) -> None:
        """Opens chained ConsoleCredentialView screens for physical USB keyboard entry."""
        if hasattr(self.input_handler, "request_keyboard_rescan"):
            self.input_handler.request_keyboard_rescan()

        creds = dict(existing_credentials or {})
        kb_status = getattr(self.input_handler, "has_typing_input", None)
        kb_cb = kb_status if callable(kb_status) else None
        layout_cb = lambda: getattr(self.input_handler, "keyboard_layout", "latam")
        hid_blocking = self._is_usb_gadget_blocking_host()

        def open_password_step() -> None:
            def on_pw_submit(password: str) -> None:
                creds["password"] = password
                if isinstance(self.screen_manager.current_view, ConsoleCredentialView):
                    self.screen_manager.pop_view()
                self._start_switch_serial_diagnostic(
                    profile_id=profile_id,
                    category=category,
                    credentials=creds,
                    probe_hint=probe_hint,
                )

            pw_view = ConsoleCredentialView(
                title="CONSOLE: PASS",
                field_label="Pass",
                masked=True,
                allow_empty=False,
                keyboard_status=kb_cb,
                layout_provider=layout_cb,
                usb_gadget_active=hid_blocking,
                on_submit=on_pw_submit,
            )
            self.screen_manager.push_view(pw_view)

        if auth_stage == "username":
            def on_user_submit(username: str) -> None:
                creds["username"] = username
                if isinstance(self.screen_manager.current_view, ConsoleCredentialView):
                    self.screen_manager.pop_view()
                open_password_step()

            user_view = ConsoleCredentialView(
                title="CONSOLE: USER",
                field_label="User",
                masked=False,
                allow_empty=False,
                keyboard_status=kb_cb,
                layout_provider=layout_cb,
                usb_gadget_active=hid_blocking,
                on_submit=on_user_submit,
            )
            self.screen_manager.push_view(user_view)
            return

        if auth_stage == "enable":
            creds.pop("enable_secret", None)

            def on_enable_submit(secret: str) -> None:
                if isinstance(self.screen_manager.current_view, ConsoleCredentialView):
                    self.screen_manager.pop_view()
                if secret:
                    creds["enable_secret"] = secret
                    self._start_switch_serial_diagnostic(
                        profile_id=profile_id,
                        category=category,
                        credentials=creds,
                        probe_hint=probe_hint,
                        skip_enable=False,
                    )
                else:
                    # Empty ENTER: continue in read-only (>) mode without aborting the diagnostic
                    creds.pop("enable_secret", None)
                    self._start_switch_serial_diagnostic(
                        profile_id=profile_id,
                        category=category,
                        credentials=creds,
                        probe_hint=probe_hint,
                        skip_enable=True,
                    )

            enable_view = ConsoleCredentialView(
                title="ENABLE PASS",
                field_label="Enable",
                masked=True,
                allow_empty=True,
                placeholder="Enter=read-only",
                keyboard_status=kb_cb,
                layout_provider=layout_cb,
                usb_gadget_active=hid_blocking,
                on_submit=on_enable_submit,
            )
            if error_message:
                enable_view.error_message = error_message
            self.screen_manager.push_view(enable_view)
            return

        open_password_step()

    # =========================================================================
    # USB MODES SWITCHING ORCHESTRATION
    # =========================================================================

    def _switch_usb_mode(self, target_mode: USBMode) -> None:
        """Switch the USB controller profile, display status, and power off the device."""
        if target_mode == USBMode.NORMAL:
            title = "NORMAL MODE"
        elif target_mode == USBMode.HID_WINDOWS:
            title = "HID WINDOWS"
        else:
            title = "HID LINUX"
        progress_view = UpdateProgressView(title=title)
        progress_view.stage_message = "Configuring USB..."
        progress_view.progress = 0.3
        self.screen_manager.push_view(progress_view)

        def worker_mode() -> None:
            try:
                success, msg = self.usb_manager.set_mode(target_mode)
                if success:
                    progress_view.set_progress("Powering off 3s...", 0.8)
                    time.sleep(1.0)
                    progress_view.set_completed(
                        success=True,
                        summary="USB mode updated",
                        details=[f"{title} configured.", "Powering off..."],
                    )
                    time.sleep(2.0)
                    pwr_ok, pwr_msg = execute_system_poweroff()
                    if not pwr_ok:
                        logger.error(f"Error powering off system after switch to {target_mode}: {pwr_msg}")
                        formatted = format_oled_error(pwr_msg, fallback_title="POWEROFF ERROR")
                        progress_view.set_completed(
                            success=False,
                            summary=formatted.title,
                            details=formatted.lines,
                        )
                else:
                    formatted = format_oled_error(msg, fallback_title="USB MODE ERROR")
                    progress_view.set_completed(
                        success=False,
                        summary=formatted.title,
                        details=formatted.lines,
                    )
            except Exception as ex:
                logger.exception(f"Error switching USB mode to {target_mode}: {ex}")
                formatted = format_oled_error(ex, fallback_title="USB MODE ERROR")
                progress_view.set_completed(
                    success=False,
                    summary=formatted.title,
                    details=formatted.lines,
                )

        self.diag_manager._executor.submit(worker_mode)

    # =========================================================================
    # WI-FI & NETWORK FLOWS
    # =========================================================================

    def _schedule_ui(self, callback: Callable[[], None]) -> None:
        """Queues a UI transition to execute safely on the 30 FPS main thread."""
        self._ui_callbacks.put(callback)

    def _finish_wifi_progress(
        self,
        progress_view: UpdateProgressView,
        result: DiagnosticResult,
        on_done_ui: Callable[[DiagnosticResult], None],
    ) -> None:
        """Pops blocking progress view if still active and invokes UI handler."""
        if self.screen_manager.current_view is progress_view:
            self.screen_manager.pop_view()
        on_done_ui(result)

    def _run_wifi_async_task(
        self,
        progress_title: str,
        stage_message: str,
        plugin_id: str,
        on_done_ui: Callable[[DiagnosticResult], None],
        **plugin_kwargs: Any,
    ) -> None:
        """Runs a Wi-Fi plugin asynchronously and dispatches completion onto the UI thread."""
        progress_view = UpdateProgressView(title=progress_title, indeterminate=True)
        progress_view.stage_message = stage_message
        self.screen_manager.push_view(progress_view)

        started = self.diag_manager.execute_async(
            plugin_id=plugin_id,
            on_complete=lambda res: self._schedule_ui(
                lambda r=res: self._finish_wifi_progress(progress_view, r, on_done_ui)
            ),
            **plugin_kwargs,
        )
        if not started:
            if self.screen_manager.current_view is progress_view:
                self.screen_manager.pop_view()
            self.screen_manager.push_view(
                NoticeView(
                    "BUSY",
                    ["A Wi-Fi operation is running.", "Wait a few seconds and retry."],
                    level=NoticeLevel.WARNING,
                )
            )

    @staticmethod
    def _format_wifi_card_title(ssid: str, in_use: bool = False, is_saved: bool = False) -> str:
        if in_use:
            return f"* {shorten_oled_label(ssid, 16)}"
        if is_saved:
            return f"[S] {shorten_oled_label(ssid, 14)}"
        return shorten_oled_label(ssid, 18)

    def _start_wifi_scan(self) -> None:
        """Initiates Wi-Fi scan and displays progress."""
        self._run_wifi_async_task(
            progress_title="WI-FI SCANNER",
            stage_message="Scanning networks...",
            plugin_id="diag_wifi_scan",
            on_done_ui=self._display_scanned_wifi_networks,
        )

    def _start_saved_wifi_list(self) -> None:
        """Loads saved Wi-Fi profiles and opens the saved networks deck."""
        self._run_wifi_async_task(
            progress_title="SAVED NETWORKS",
            stage_message="Loading profiles...",
            plugin_id="diag_wifi_saved",
            on_done_ui=self._display_saved_wifi_profiles,
            include_scan=True,
        )

    def _is_usb_gadget_blocking_host(self) -> bool:
        """Checks without blocking whether USB OTG is active in Gadget/Peripheral mode."""
        if os.getenv("REI_DRY_RUN") == "1":
            return False
        try:
            if os.path.exists("/dev/hidg0") and os.path.isdir("/sys/class/udc"):
                return len(os.listdir("/sys/class/udc")) > 0
        except OSError:
            pass
        return False

    def _open_wifi_password_prompt(
        self,
        ssid: str,
        force_update: bool = False,
        security_hint: Optional[str] = None,
        replace_top: bool = False,
        source_deck: Optional[HeroCardDeckView] = None,
    ) -> None:
        """Opens WiFiPasswordView to enter or update a Wi-Fi password via USB keyboard."""
        if replace_top and self.screen_manager.current_view is not None:
            self.screen_manager.pop_view()

        if hasattr(self.input_handler, "request_keyboard_rescan"):
            self.input_handler.request_keyboard_rescan()

        prefix = "NEW: " if force_update else "PASS: "
        kb_status = getattr(self.input_handler, "has_typing_input", None)
        pw_view = WiFiPasswordView(
            ssid=ssid,
            title=f"{prefix}{shorten_oled_label(ssid, 11)}",
            security=security_hint or "WPA2-PSK",
            masked=True,
            keyboard_status=kb_status if callable(kb_status) else None,
            layout_provider=lambda: getattr(self.input_handler, "keyboard_layout", "latam"),
            usb_gadget_active=self._is_usb_gadget_blocking_host(),
            on_submit=lambda s, pw: self._connect_to_wifi(
                ssid=s,
                password=pw,
                force_update=force_update,
                security_hint=security_hint,
                source_deck=source_deck,
            ),
        )
        self.screen_manager.push_view(pw_view)

    def _append_active_wifi_cards(
        self,
        deck: HeroCardDeckView,
        ssid: str,
        signal_pct: int = 0,
        security: str = "",
        frequency: str = "",
        source_deck: Optional[HeroCardDeckView] = None,
    ) -> None:
        """Appends status and disconnect cards for an active Wi-Fi connection."""
        ip_addr = self.wifi_manager.get_ip() or "Assigned"
        info_lines = [
            f"Net: {shorten_oled_label(ssid, 14)}",
            f"IP:  {shorten_oled_label(ip_addr, 14)}",
        ]
        if signal_pct:
            band = f" {frequency}" if frequency else ""
            info_lines.append(f"Signal: {signal_pct}%{band}")
        else:
            info_lines.append("Status: Active")
        if security:
            info_lines.append(f"Sec: {shorten_oled_label(security, 14)}")

        short_band = frequency.replace("GHz", "G").replace(" ", "") if frequency else ""
        short_sec = security.replace("-PSK", "").replace("WPA2/WPA3", "WPA3").strip() if security else ""
        summary_parts: List[str] = []
        if signal_pct:
            summary_parts.append(f"{signal_pct}%")
        if short_band:
            summary_parts.append(short_band)
        if short_sec:
            summary_parts.append(short_sec)
        info_value = " ".join(summary_parts) if summary_parts else "Active"

        wifi_pages: List[DetailPage] = [
            DetailPage(
                title="ACTIVE NET",
                hero=DetailHero(
                    tag="WIFI",
                    value=ssid,
                    signal_pct=signal_pct if signal_pct > 0 else None,
                ),
                rows=(
                    DetailRow(label="IP", value=ip_addr),
                    DetailRow(label="Info", value=info_value),
                ),
            )
        ]
        if security and signal_pct:
            sec_rows: List[DetailRow] = [
                DetailRow(label="Sec.", value=security),
                DetailRow(label="Signal", value=f"{signal_pct}% {frequency}".strip()),
            ]
            wifi_pages.append(DetailPage(title="NET DETAIL", rows=tuple(sec_rows)))

        deck.add_card(
            HeroCard(
                title="NET STATUS",
                icon_name="WIFI_OK",
                submenu=DetailCardView("ACTIVE NET", info_lines, level=NoticeLevel.OK, pages=wifi_pages),
            )
        )
        deck.add_card(
            HeroCard(
                title="DISCONNECT",
                icon_name="WIFI_OFF",
                on_select=lambda: self._disconnect_wifi(ssid=ssid, action_menu=deck, source_deck=source_deck),
            )
        )

    def _build_active_wifi_menu(
        self,
        ssid: str,
        signal_pct: int = 0,
        security: str = "",
        frequency: str = "",
        profile_id: Optional[str] = None,
        source_deck: Optional[HeroCardDeckView] = None,
    ) -> HeroCardDeckView:
        """Builds status and management actions for the currently connected Wi-Fi network."""
        deck = HeroCardDeckView(shorten_oled_label(ssid, 16))
        self._append_active_wifi_cards(
            deck, ssid=ssid, signal_pct=signal_pct, security=security,
            frequency=frequency, source_deck=source_deck,
        )
        deck.add_card(
            HeroCard(
                title="FORGET NET",
                icon_name="TRASH",
                on_select=lambda: self._forget_wifi(
                    ssid=ssid, profile_id=profile_id, action_menu=deck, source_deck=source_deck,
                ),
            )
        )
        return deck

    def _build_saved_profile_menu(
        self,
        prof: Dict[str, Any],
        source_deck: Optional[HeroCardDeckView] = None,
    ) -> HeroCardDeckView:
        """Builds action menu for a saved Wi-Fi profile."""
        ssid = prof.get("ssid", "Wi-Fi Network")
        profile_id = prof.get("profile_id")
        security = prof.get("security", "")
        in_use = bool(prof.get("in_use"))
        signal_pct = int(prof.get("signal_pct") or 0)

        deck = HeroCardDeckView(shorten_oled_label(ssid, 16))
        if in_use:
            self._append_active_wifi_cards(
                deck, ssid=ssid, signal_pct=signal_pct, security=security, source_deck=source_deck,
            )
        else:
            deck.add_card(
                HeroCard(
                    title="CONNECT",
                    icon_name="WIFI_SAVED",
                    on_select=lambda: self._connect_to_wifi(
                        ssid=ssid,
                        password=None,
                        profile_id=profile_id,
                        use_saved=True,
                        security_hint=security,
                        replace_top_menu=deck,
                        source_deck=source_deck,
                    ),
                )
            )

        deck.add_card(
            HeroCard(
                title="CHANGE PASS",
                icon_name="KEYBOARD",
                on_select=lambda: self._open_wifi_password_prompt(
                    ssid=ssid,
                    force_update=True,
                    security_hint=security,
                    replace_top=True,
                    source_deck=source_deck,
                ),
            )
        )
        deck.add_card(
            HeroCard(
                title="FORGET NET",
                icon_name="TRASH",
                on_select=lambda: self._forget_wifi(
                    ssid=ssid, profile_id=profile_id, action_menu=deck, source_deck=source_deck,
                ),
            )
        )
        return deck

    def _make_scanned_card_handler(
        self,
        net: Dict[str, Any],
        deck_wifi_nets: HeroCardDeckView,
    ) -> Callable[[], None]:
        """Creates the selection handler for a scanned Wi-Fi HeroCard."""
        ssid = net.get("ssid", "Wi-Fi Network")
        is_secured = bool(net.get("is_secured", True))
        is_enterprise = bool(net.get("is_enterprise", False))
        in_use = bool(net.get("in_use", False))
        is_saved = bool(net.get("is_saved", False))
        profile_id = net.get("saved_profile_id")
        security = net.get("security", "")

        def handler() -> None:
            if in_use:
                menu = self._build_active_wifi_menu(
                    ssid=ssid,
                    signal_pct=int(net.get("signal_pct") or 0),
                    security=security,
                    frequency=net.get("frequency", ""),
                    profile_id=profile_id,
                    source_deck=deck_wifi_nets,
                )
                self.screen_manager.push_view(menu)
            elif is_saved:
                self._connect_to_wifi(
                    ssid=ssid,
                    password=None,
                    profile_id=profile_id,
                    use_saved=True,
                    security_hint=security,
                    source_deck=deck_wifi_nets,
                )
            elif is_enterprise:
                self.screen_manager.push_view(
                    NoticeView(
                        "802.1X NET",
                        [f"Net: {ssid}", "Requires 802.1X auth.", "Unsupported from this menu."],
                        level=NoticeLevel.WARNING,
                    )
                )
            elif is_secured:
                self._open_wifi_password_prompt(
                    ssid=ssid,
                    force_update=False,
                    security_hint=security,
                    source_deck=deck_wifi_nets,
                )
            else:
                self._connect_to_wifi(
                    ssid=ssid,
                    password=None,
                    security_hint=security,
                    source_deck=deck_wifi_nets,
                )

        return handler

    def _display_scanned_wifi_networks(self, result: DiagnosticResult) -> None:
        """Constructs a Hero Card Deck of discovered Wi-Fi networks."""
        networks = result.metrics.get("networks", []) if isinstance(result.metrics, dict) else []
        deck_wifi_nets = HeroCardDeckView("WI-FI NETWORKS")
        deck_wifi_nets._rei_deck_kind = "scan"

        if result.status == DiagnosticStatus.FAILED and not networks:
            self.screen_manager.push_view(
                NoticeView(
                    "WI-FI ERROR",
                    result.details or [result.summary or "Error scanning networks."],
                    level=NoticeLevel.ERROR,
                )
            )
            return
        if not networks:
            self.screen_manager.push_view(
                NoticeView(
                    "NO NETWORKS",
                    ["No Wi-Fi networks found.", "Check range and retry."],
                    level=NoticeLevel.INFO,
                )
            )
            return
        for net in networks:
            ssid = net.get("ssid", "Wi-Fi Network")
            in_use = bool(net.get("in_use", False))
            is_saved = bool(net.get("is_saved", False))
            is_secured = bool(net.get("is_secured", True))

            if in_use:
                icon = "WIFI_OK"
            elif is_saved:
                icon = "WIFI_SAVED"
            elif is_secured:
                icon = "LOCK"
            else:
                icon = "WIFI"

            deck_wifi_nets.add_card(
                HeroCard(
                    title=self._format_wifi_card_title(ssid, in_use=in_use, is_saved=is_saved),
                    icon_name=icon,
                    on_select=self._make_scanned_card_handler(net, deck_wifi_nets),
                    metadata={"ssid": ssid, "net": dict(net)},
                )
            )

        self.screen_manager.push_view(deck_wifi_nets)

    def _display_saved_wifi_profiles(self, result: DiagnosticResult) -> None:
        """Constructs a Hero Card Deck of previously saved Wi-Fi profiles."""
        profiles = result.metrics.get("profiles", []) if isinstance(result.metrics, dict) else []
        deck_saved = HeroCardDeckView("SAVED NETWORKS")
        deck_saved._rei_deck_kind = "saved"

        if not profiles:
            self.screen_manager.push_view(
                NoticeView(
                    "SAVED NETWORKS",
                    ["No saved networks yet.", "Connect via Scan Wi-Fi."],
                    level=NoticeLevel.INFO,
                )
            )
            return
        for prof in profiles:
            ssid = prof.get("ssid", "Wi-Fi Network")
            in_use = bool(prof.get("in_use", False))
            in_range = bool(prof.get("in_range", False))

            if in_use:
                icon = "WIFI_OK"
            elif in_range:
                icon = "WIFI_SAVED"
            else:
                icon = "INFO"

            def make_saved_handler(p: Dict[str, Any]) -> Callable[[], None]:
                def handler() -> None:
                    self.screen_manager.push_view(self._build_saved_profile_menu(p, source_deck=deck_saved))
                return handler

            deck_saved.add_card(
                HeroCard(
                    title=self._format_wifi_card_title(ssid, in_use=in_use, is_saved=False),
                    icon_name=icon,
                    on_select=make_saved_handler(prof),
                    metadata={"ssid": ssid, "net": dict(prof)},
                )
            )

        self.screen_manager.push_view(deck_saved)

    def _update_source_deck_state(
        self,
        source_deck: Optional[HeroCardDeckView],
        connected_ssid: Optional[str] = None,
        disconnected_ssid: Optional[str] = None,
        forgotten_ssid: Optional[str] = None,
    ) -> None:
        """Keeps cards in the previous scan/saved deck synchronized after state changes."""
        if not source_deck or not source_deck.cards:
            return

        deck_kind = getattr(source_deck, "_rei_deck_kind", "scan")

        if forgotten_ssid and deck_kind == "saved":
            remaining = [c for c in source_deck.cards if c.metadata.get("ssid") != forgotten_ssid]
            if not remaining:
                source_deck.cards = [
                    HeroCard(
                        title="NONE SAVED",
                        icon_name="INFO",
                        submenu=DetailCardView("SAVED NETWORKS", ["Empty list."]),
                    )
                ]
                source_deck.active_index = 0
                return
            source_deck.cards = remaining
            source_deck.active_index = min(source_deck.active_index, len(remaining) - 1)

        for card in source_deck.cards:
            meta = card.metadata
            net = meta.get("net")
            ssid = meta.get("ssid")
            if not isinstance(net, dict) or not ssid:
                continue

            if forgotten_ssid and ssid == forgotten_ssid:
                net["in_use"] = False
                net["is_saved"] = False
                net["saved_profile_id"] = None
            elif connected_ssid:
                if ssid == connected_ssid:
                    net["in_use"] = True
                    net["is_saved"] = True
                elif net.get("in_use"):
                    net["in_use"] = False
                    net["is_saved"] = True
            elif disconnected_ssid and (ssid == disconnected_ssid or net.get("in_use")):
                net["in_use"] = False

            in_use = bool(net.get("in_use"))
            is_saved = bool(net.get("is_saved"))
            is_secured = bool(net.get("is_secured", True))

            if deck_kind == "saved":
                card.title = self._format_wifi_card_title(ssid, in_use=in_use, is_saved=False)
                if in_use:
                    card.icon_name = "WIFI_OK"
                elif net.get("in_range"):
                    card.icon_name = "WIFI_SAVED"
                else:
                    card.icon_name = "INFO"
                card.on_select = lambda p=net: self.screen_manager.push_view(
                    self._build_saved_profile_menu(p, source_deck=source_deck)
                )
            else:
                card.title = self._format_wifi_card_title(ssid, in_use=in_use, is_saved=is_saved)
                if in_use:
                    card.icon_name = "WIFI_OK"
                elif is_saved:
                    card.icon_name = "WIFI_SAVED"
                elif is_secured:
                    card.icon_name = "LOCK"
                else:
                    card.icon_name = "WIFI"
                card.on_select = self._make_scanned_card_handler(net, source_deck)

    def _connect_to_wifi(
        self,
        ssid: str,
        password: Optional[str],
        profile_id: Optional[str] = None,
        use_saved: bool = False,
        force_update: bool = False,
        security_hint: Optional[str] = None,
        replace_top_menu: Optional[HeroCardDeckView] = None,
        source_deck: Optional[HeroCardDeckView] = None,
    ) -> None:
        """Launches Wi-Fi connection worker and shows progress."""
        curr = self.screen_manager.current_view
        if isinstance(curr, (WiFiPasswordView, VirtualKeyboardInputView, KeyboardInputView)) or getattr(
            curr, "accepts_text_input", False
        ):
            self.screen_manager.pop_view()
        elif replace_top_menu is not None and curr is replace_top_menu:
            self.screen_manager.pop_view()

        self._run_wifi_async_task(
            progress_title="CONNECTING...",
            stage_message=f"Linking {shorten_oled_label(ssid, 10)}...",
            plugin_id="sys_wifi_connect",
            on_done_ui=lambda res: self._display_wifi_result_hero_card(
                res,
                ssid,
                used_saved=use_saved,
                force_update=force_update,
                security_hint=security_hint,
                source_deck=source_deck,
            ),
            ssid=ssid,
            password=password,
            profile_id=profile_id,
            use_saved=use_saved,
            force_update=force_update,
            security_hint=security_hint,
        )

    def _run_wifi_profile_action(
        self,
        plugin_id: str,
        progress_title: str,
        stage_message: str,
        ok_title: str,
        ok_icon: str,
        detail_title: str,
        ssid: str,
        action_menu: Optional[HeroCardDeckView],
        source_deck: Optional[HeroCardDeckView],
        disconnected_ssid: Optional[str] = None,
        forgotten_ssid: Optional[str] = None,
        **plugin_kwargs: Any,
    ) -> None:
        """Executes a Wi-Fi profile state mutation (disconnect/forget) and updates UI stack."""
        def on_done(result: DiagnosticResult) -> None:
            is_ok = (result.status == DiagnosticStatus.SUCCESS)
            if is_ok:
                self._update_source_deck_state(
                    source_deck,
                    disconnected_ssid=disconnected_ssid,
                    forgotten_ssid=forgotten_ssid,
                )
                if action_menu is not None and self.screen_manager.current_view is action_menu:
                    self.screen_manager.pop_view()

            self.screen_manager.push_view(
                NoticeView(
                    title=ok_title if is_ok else "WI-FI ERROR",
                    lines=result.details or [result.summary or detail_title],
                    level=NoticeLevel.OK if is_ok else NoticeLevel.ERROR,
                )
            )

        self._run_wifi_async_task(
            progress_title=progress_title,
            stage_message=stage_message,
            plugin_id=plugin_id,
            on_done_ui=on_done,
            ssid=ssid,
            **plugin_kwargs,
        )

    def _disconnect_wifi(
        self,
        ssid: str,
        action_menu: Optional[HeroCardDeckView] = None,
        source_deck: Optional[HeroCardDeckView] = None,
    ) -> None:
        """Disconnects active Wi-Fi cleanly and updates navigation stack."""
        self._run_wifi_profile_action(
            plugin_id="sys_wifi_disconnect",
            progress_title="DISCONNECTING",
            stage_message=f"Closing {shorten_oled_label(ssid, 10)}...",
            ok_title="DISCONNECTED",
            ok_icon="WIFI",
            detail_title="DISCONNECT",
            ssid=ssid,
            action_menu=action_menu,
            source_deck=source_deck,
            disconnected_ssid=ssid,
        )

    def _forget_wifi(
        self,
        ssid: str,
        profile_id: Optional[str] = None,
        action_menu: Optional[HeroCardDeckView] = None,
        source_deck: Optional[HeroCardDeckView] = None,
    ) -> None:
        """Deletes a saved Wi-Fi profile and updates navigation stack."""
        self._run_wifi_profile_action(
            plugin_id="sys_wifi_forget",
            progress_title="FORGETTING NET",
            stage_message=f"Deleting {shorten_oled_label(ssid, 9)}...",
            ok_title="NET FORGOTTEN",
            ok_icon="INFO",
            detail_title="FORGET NET",
            ssid=ssid,
            action_menu=action_menu,
            source_deck=source_deck,
            forgotten_ssid=ssid,
            profile_id=profile_id,
        )

    def _display_wifi_result_hero_card(
        self,
        result: DiagnosticResult,
        ssid: str,
        used_saved: bool = False,
        force_update: bool = False,
        security_hint: Optional[str] = None,
        source_deck: Optional[HeroCardDeckView] = None,
    ) -> None:
        """Displays Wi-Fi connection outcome as concise, actionable Hero Cards."""
        is_success = (result.status == DiagnosticStatus.SUCCESS)
        metrics = result.metrics if isinstance(result.metrics, dict) else {}

        if is_success:
            self._update_source_deck_state(source_deck, connected_ssid=ssid)
            already_conn = bool(metrics.get("already_connected"))
            hero_title = "ALREADY LINKED" if already_conn else "CONNECTED"
            self.screen_manager.push_view(
                NoticeView(
                    title=hero_title,
                    lines=result.details if result.details else [result.summary or f"Connected to {ssid}"],
                    level=NoticeLevel.OK,
                    pop_to_root_on_ok=True,
                )
            )
            return

        error_code = str(metrics.get("error_code", "UNKNOWN"))
        needs_password = bool(metrics.get("needs_password", False))

        title_map = {
            "AUTH_FAILED": "INVALID PASS" if used_saved else "WRONG PASSWORD",
            "SECRETS_REQUIRED": "PASS REQUIRED",
            "NO_NETWORK_FOUND": "OUT OF RANGE",
            "TIMEOUT": "TIMED OUT",
            "DHCP_FAILED": "DHCP ERROR",
            "WIFI_DISABLED": "WI-FI OFF",
            "INTERFACE_UNAVAILABLE": "IFACE DOWN",
            "ENTERPRISE_UNSUPPORTED": "802.1X REQ.",
        }
        hero_title = title_map.get(error_code, "CONNECT ERROR")
        err_lines = result.details if result.details else [result.summary or "Could not connect."]

        if error_code in ("AUTH_FAILED", "SECRETS_REQUIRED") or needs_password:
            retry_action = lambda: self._open_wifi_password_prompt(
                ssid=ssid,
                force_update=True,
                security_hint=security_hint,
                replace_top=True,
                source_deck=source_deck,
            )
            self.screen_manager.push_view(
                NoticeView(
                    title=hero_title,
                    lines=err_lines,
                    level=NoticeLevel.ERROR,
                    action_label="PASS",
                    on_action=retry_action,
                )
            )
        else:
            self.screen_manager.push_view(
                NoticeView(
                    title=hero_title,
                    lines=err_lines,
                    level=NoticeLevel.ERROR,
                )
            )

    # =========================================================================
    # HIERARCHICAL MENU BUILDER
    # =========================================================================

    def _build_menu_hierarchy(self) -> None:
        """
        Constructs the exact Hero Cards navigation hierarchy:
        - Level 0 (Main): UTILITIES, SWITCHES, PC ENDPOINTS, VAULT
        - Level 1 (Utilities): NETWORK, BATTERY STATUS, SYSTEM STATUS, USB MODE, UPDATES, POWER
        - Level 1 (PC Endpoints): WINDOWS HOST, LINUX HOST
        - Level 2 (PC Endpoints): KEYBOARD LAYOUT -> ISSUE TYPE
        """

        # ----------------------------------------------------
        # LEVEL 2: Sub-menus for NETWORK
        # ----------------------------------------------------
        view_ip_detail = self._create_detail_view("diag_ip_address", "IP ADDRESS")

        deck_net_conn = HeroCardDeckView("NETWORK")
        deck_net_conn.add_card(
            HeroCard(
                title="VIEW IP ADDRESS",
                icon_name="IP",
                submenu=view_ip_detail,
                on_select=lambda: self._trigger_task("diag_ip_address"),
            )
        )
        deck_net_conn.add_card(
            HeroCard(
                title="SCAN WI-FI",
                icon_name="WIFI",
                on_select=self._start_wifi_scan,
            )
        )
        deck_net_conn.add_card(
            HeroCard(
                title="SAVED NETWORKS",
                icon_name="WIFI_SAVED",
                on_select=self._start_saved_wifi_list,
            )
        )

        # ----------------------------------------------------
        # LEVEL 2: Sub-menus for USB MODE (core/usb_modes.py)
        # ----------------------------------------------------
        deck_usb_modes = HeroCardDeckView("USB MODE")
        deck_usb_modes.add_card(
            HeroCard(
                title="NORMAL USB MODE",
                icon_name="USB_NORMAL",
                on_select=lambda: self._switch_usb_mode(USBMode.NORMAL),
            )
        )
        deck_usb_modes.add_card(
            HeroCard(
                title="HID KEYBOARD LINUX",
                icon_name="USB_GADGET",
                on_select=lambda: self._switch_usb_mode(USBMode.HID_LINUX),
            )
        )
        deck_usb_modes.add_card(
            HeroCard(
                title="HID KEYBOARD WIN",
                icon_name="USB_GADGET",
                on_select=lambda: self._switch_usb_mode(USBMode.HID_WINDOWS),
            )
        )

        # ----------------------------------------------------
        # LEVEL 2: Sub-menus for UPDATES
        # ----------------------------------------------------
        view_apt_update = self._create_update_view("sys_apt_update", "UPDATE SYSTEM")
        view_git_update = self._create_update_view("sys_git_update", "UPDATE REI")

        deck_updates = HeroCardDeckView("UPDATES")
        deck_updates.add_card(
            HeroCard(
                title="UPDATE SYSTEM",
                icon_name="APT",
                submenu=view_apt_update,
                on_select=lambda: view_apt_update.start(),
            )
        )
        deck_updates.add_card(
            HeroCard(
                title="UPDATE REI",
                icon_name="GIT",
                submenu=view_git_update,
                on_select=lambda: view_git_update.start(),
            )
        )

        # ----------------------------------------------------
        # LEVEL 2: Sub-menus for POWER
        # ----------------------------------------------------
        view_poweroff_detail = self._create_detail_view("sys_poweroff", "POWER OFF")
        view_reboot_detail = self._create_detail_view("sys_reboot", "REBOOT")

        def confirm_poweroff() -> None:
            def on_confirm() -> None:
                self.screen_manager.replace_view(view_poweroff_detail)
                self._trigger_task("sys_poweroff")

            self.screen_manager.push_view(
                ConfirmDialogView(
                    title="POWER OFF",
                    question="POWER OFF DEVICE?",
                    icon_name="POWEROFF",
                    cancel_label="NO",
                    confirm_label="OFF",
                    on_confirm=on_confirm,
                    default_confirm=False,
                )
            )

        def confirm_reboot() -> None:
            def on_confirm() -> None:
                self.screen_manager.replace_view(view_reboot_detail)
                self._trigger_task("sys_reboot")

            self.screen_manager.push_view(
                ConfirmDialogView(
                    title="REBOOT",
                    question="REBOOT DEVICE?",
                    icon_name="REBOOT",
                    cancel_label="NO",
                    confirm_label="REBOOT",
                    on_confirm=on_confirm,
                    default_confirm=False,
                )
            )

        deck_power = HeroCardDeckView("POWER")
        deck_power.add_card(
            HeroCard(
                title="POWER OFF",
                icon_name="POWEROFF",
                on_select=confirm_poweroff,
            )
        )
        deck_power.add_card(
            HeroCard(
                title="REBOOT",
                icon_name="REBOOT",
                on_select=confirm_reboot,
            )
        )

        # ----------------------------------------------------
        # LEVEL 1: Sub-menus for UTILITIES
        # ----------------------------------------------------
        view_battery_detail = BatteryTelemetryView(
            title="BATTERY",
            initial_lines=["Reading battery..."],
            on_refresh=lambda: self._trigger_task("diag_battery"),
        )
        self._detail_views["diag_battery"] = view_battery_detail

        view_system_detail = SystemTelemetryView(
            title="SYSTEM",
            initial_lines=["Reading system..."],
            on_refresh=lambda: self._trigger_task("diag_system"),
        )
        self._detail_views["diag_system"] = view_system_detail

        deck_utilities = HeroCardDeckView("UTILITIES")
        deck_utilities.add_card(HeroCard(title="NETWORK", icon_name="NETWORK", submenu=deck_net_conn))
        deck_utilities.add_card(
            HeroCard(
                title="BATTERY STATUS",
                icon_name="BATTERY",
                submenu=view_battery_detail,
                on_select=lambda: self._trigger_task("diag_battery"),
            )
        )
        deck_utilities.add_card(
            HeroCard(
                title="SYSTEM STATUS",
                icon_name="CPU",
                submenu=view_system_detail,
                on_select=lambda: self._trigger_task("diag_system"),
            )
        )
        deck_utilities.add_card(HeroCard(title="USB MODE", icon_name="USB", submenu=deck_usb_modes))
        deck_utilities.add_card(HeroCard(title="UPDATES", icon_name="UPDATE", submenu=deck_updates))
        deck_utilities.add_card(HeroCard(title="POWER", icon_name="POWER", submenu=deck_power))

        # ----------------------------------------------------
        # LEVEL 1: Sub-menus for SWITCHES
        # ----------------------------------------------------
        def create_switch_category_deck(profile_id: Optional[str]) -> HeroCardDeckView:
            deck = HeroCardDeckView("ISSUE TYPE")
            selected_profile = DEFAULT_SWITCH_REGISTRY.get(profile_id) if profile_id else None
            categories = [
                entry
                for entry in SWITCH_MENU_CATEGORIES
                if selected_profile is None or selected_profile.supports_category(entry[0])
            ]
            if not categories:
                categories = list(SWITCH_MENU_CATEGORIES[:1])

            for cat_key, cat_label, cat_icon in categories:
                deck.add_card(
                    HeroCard(
                        title=cat_label,
                        icon_name=cat_icon,
                        on_select=lambda p=profile_id, c=cat_key: self._start_switch_serial_diagnostic(
                            profile_id=p,
                            category=c,
                        ),
                    )
                )
            return deck

        deck_serial_manual = HeroCardDeckView("MANUAL PROFILE")
        for prof in DEFAULT_SWITCH_REGISTRY.list_profiles():
            deck_serial_manual.add_card(
                HeroCard(
                    title=prof.display_name,
                    icon_name="SWITCH",
                    submenu=create_switch_category_deck(profile_id=prof.vendor_id),
                )
            )

        deck_serial_console = HeroCardDeckView("SERIAL CONSOLE")
        deck_serial_console.add_card(
            HeroCard(
                title="AUTO-DETECT",
                icon_name="SERIAL",
                submenu=create_switch_category_deck(profile_id=None),
            )
        )
        deck_serial_console.add_card(
            HeroCard(
                title="MANUAL PROFILE",
                icon_name="TOOLS",
                submenu=deck_serial_manual,
            )
        )

        view_cisco_ssh_detail = self._create_detail_view("diag_cisco_ssh", "CISCO SSH")
        view_snmp_detail = self._create_detail_view("diag_snmp_scan", "SNMP SCANNER")

        deck_switches = HeroCardDeckView("SWITCHES")
        deck_switches.add_card(
            HeroCard(
                title="SERIAL CONSOLE",
                icon_name="SERIAL",
                submenu=deck_serial_console,
            )
        )
        deck_switches.add_card(
            HeroCard(
                title="CISCO SSH",
                icon_name="SSH",
                submenu=view_cisco_ssh_detail,
                on_select=lambda: self._trigger_task("diag_cisco_ssh"),
            )
        )
        deck_switches.add_card(
            HeroCard(
                title="SNMP SCANNER",
                icon_name="SNMP",
                submenu=view_snmp_detail,
                on_select=lambda: self._trigger_task("diag_snmp_scan"),
            )
        )

        # ----------------------------------------------------
        # LEVEL 1: Sub-menus for PC ENDPOINTS (RUBBER DUCKY)
        # ----------------------------------------------------
        def create_category_deck(os_type: str, layout: str) -> HeroCardDeckView:
            deck = HeroCardDeckView("ISSUE TYPE")
            for cat_token, menu_title, icon_name in ENDPOINT_MENU_CATEGORIES:
                deck.add_card(
                    HeroCard(
                        title=menu_title,
                        icon_name=icon_name,
                        on_select=lambda c=cat_token: self._start_endpoint_diagnostic(os_type, layout, c),
                    )
                )
            return deck

        # Windows Keyboard Submenu
        deck_win_keyboards = HeroCardDeckView("KEYBOARD LAYOUT")
        deck_win_keyboards.add_card(
            HeroCard(
                title="SPANISH KEYBOARD",
                icon_name="ES",
                submenu=create_category_deck("windows", "es"),
            )
        )
        deck_win_keyboards.add_card(
            HeroCard(
                title="ENGLISH KEYBOARD",
                icon_name="US",
                submenu=create_category_deck("windows", "us"),
            )
        )

        # Linux Keyboard Submenu
        deck_linux_keyboards = HeroCardDeckView("KEYBOARD LAYOUT")
        deck_linux_keyboards.add_card(
            HeroCard(
                title="SPANISH KEYBOARD",
                icon_name="ES",
                submenu=create_category_deck("linux", "es"),
            )
        )
        deck_linux_keyboards.add_card(
            HeroCard(
                title="ENGLISH KEYBOARD",
                icon_name="US",
                submenu=create_category_deck("linux", "us"),
            )
        )

        deck_endpoints = HeroCardDeckView("PC ENDPOINTS")
        deck_endpoints.add_card(
            HeroCard(
                title="WINDOWS HOST",
                icon_name="WINDOWS",
                submenu=deck_win_keyboards,
            )
        )
        deck_endpoints.add_card(
            HeroCard(
                title="LINUX HOST",
                icon_name="LINUX",
                submenu=deck_linux_keyboards,
            )
        )

        # ----------------------------------------------------
        # LEVEL 1: Sub-menu for VAULT
        # ----------------------------------------------------
        view_vault_detail = self._create_detail_view("diag_vault", "VAULT")

        # ----------------------------------------------------
        # LEVEL 0: MAIN ROOT DECK
        # ----------------------------------------------------
        root_deck = HeroCardDeckView("MAIN")
        root_deck.add_card(HeroCard(title="UTILITIES", icon_name="TOOLS", submenu=deck_utilities))
        root_deck.add_card(HeroCard(title="SWITCHES", icon_name="SWITCH", submenu=deck_switches))
        root_deck.add_card(HeroCard(title="PC ENDPOINTS", icon_name="ENDPOINT", submenu=deck_endpoints))
        root_deck.add_card(
            HeroCard(
                title="VAULT",
                icon_name="VAULT",
                submenu=view_vault_detail,
                on_select=lambda: self._trigger_task("diag_vault"),
            )
        )

        self.screen_manager.set_root_view(root_deck)

    def _process_background_results(self) -> None:
        """Polls completed diagnostic tasks and UI callbacks without blocking the UI loop."""
        while True:
            try:
                ui_cb = self._ui_callbacks.get_nowait()
            except queue.Empty:
                break
            try:
                ui_cb()
            except Exception as ex:
                logger.exception(f"Error executing UI callback: {ex}")

        while True:
            result = self.diag_manager.poll_result()
            if not result:
                break

            # Find matching detail view
            for task_id, detail_view in self._detail_views.items():
                plugin = self.diag_manager.get_plugin(task_id)
                if plugin and plugin.name == result.plugin_name:
                    status_badge = "OK" if result.status == DiagnosticStatus.SUCCESS else "ERROR"
                    notice_level = (
                        severity_to_notice_level(result.overall_status)
                        if result.status == DiagnosticStatus.SUCCESS
                        else severity_to_notice_level(result.status)
                    )
                    lines = result.details if result.details else [result.summary]
                    detail_view.set_content(
                        lines=lines,
                        status=status_badge,
                        is_loading=False,
                        level=notice_level,
                        metrics=result.metrics if isinstance(result.metrics, dict) else None,
                    )

            # Find matching update progress view
            for task_id, progress_view in self._progress_views.items():
                plugin = self.diag_manager.get_plugin(task_id)
                if plugin and plugin.name == result.plugin_name:
                    is_ok = (result.status == DiagnosticStatus.SUCCESS)
                    progress_view.set_completed(
                        success=is_ok,
                        summary=result.summary,
                        details=result.details,
                    )

    def _handle_signal(self, signum, frame):
        """Signal handler for graceful shutdown."""
        logger.info(f"Received shutdown signal ({signum}). Exiting...")
        self.running = False

    def run(self) -> None:
        """
        Executes the fixed 30 FPS UI Event Loop.
        Consumes GPIO and USB keyboard events, processes asynchronous diagnostic outputs,
        and renders double-buffered OLED frames with high temporal precision.
        """
        self.running = True
        logger.info("REI UI Event Loop started at 30 FPS.")

        next_frame_time = time.monotonic()

        try:
            while self.running:
                # 1. Non-blocking Input Consumption (GPIO + USB Keyboard)
                event = self.input_handler.get_event()
                while event is not None:
                    curr_view = self.screen_manager.current_view
                    if curr_view:
                        try:
                            if isinstance(curr_view, (WiFiPasswordView, KeyboardInputView)) or getattr(
                                curr_view, "accepts_text_input", False
                            ):
                                action = curr_view.handle_input(event, char=self.input_handler.get_last_char())
                            else:
                                action = curr_view.handle_input(event)

                            if action.action_type == ViewActionType.PUSH_VIEW and action.target_view:
                                self.screen_manager.push_view(action.target_view)
                            elif action.action_type == ViewActionType.REPLACE_VIEW and action.target_view:
                                self.screen_manager.replace_view(action.target_view)
                            elif action.action_type == ViewActionType.POP_VIEW:
                                self.screen_manager.pop_view()
                            elif action.action_type == ViewActionType.POP_TO_ROOT:
                                self.screen_manager.pop_to_root()
                            elif action.action_type == ViewActionType.EXECUTE_TASK and action.task_id:
                                self._trigger_task(action.task_id)
                        except Exception as ui_ex:
                            logger.exception(f"Error processing input '{event}' in '{curr_view.title}': {ui_ex}")
                            formatted = format_oled_error(ui_ex, fallback_title="UI ERROR")
                            self.screen_manager.push_view(
                                NoticeView(
                                    title=formatted.title,
                                    lines=formatted.lines,
                                    level=formatted.level,
                                )
                            )

                    event = self.input_handler.get_event()

                # 2. Non-blocking Background Diagnostic Result Processing
                self._process_background_results()

                # 3. Double-buffered OLED Rendering
                self.screen_manager.render()

                # 4. Strict 30 FPS Frame Timing Compensation
                next_frame_time += self.FRAME_DURATION
                sleep_time = next_frame_time - time.monotonic()

                if sleep_time > 0:
                    time.sleep(sleep_time)
                else:
                    # Frame drop compensation: reset timer to avoid drift
                    next_frame_time = time.monotonic()

        except KeyboardInterrupt:
            logger.info("KeyboardInterrupt received.")
        finally:
            self.shutdown()

    def shutdown(self) -> None:
        """Releases hardware, server, and thread pool resources."""
        logger.info("Shutting down REI...")
        self.running = False
        self.web_server.stop()
        self.input_handler.close()
        self.diag_manager.shutdown(wait=False)
        self.screen_manager.clear()
        logger.info("Shutdown complete.")


if __name__ == "__main__":
    app = REIApp()
    app.run()
