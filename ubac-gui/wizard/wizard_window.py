"""MacBook-style Setup Assistant Onboarding Popup & Get Started flow for Ubac."""

from __future__ import annotations

from typing import Callable

import gi

gi.require_version("Gdk", "4.0")
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Gtk  # noqa: E402

from controller import UbacController, WizardSelection  # noqa: E402
from errors import UbacError  # noqa: E402
from system.privileged import apply_system_setup_async, needs_root_system_setup  # noqa: E402
from system.session_ctl import request_session_logout  # noqa: E402
from system.sysinfo import probe_system  # noqa: E402
from widgets.shape_blur import ShapeBlurLogoWidget  # noqa: E402
from widgets.status_widgets import SparkLoadingBar  # noqa: E402
from widgets.thought_line import InstallTraceWidget  # noqa: E402
from wizard.get_started import AmbientGlowBackdrop, GetStartedScreen  # noqa: E402

# Each entry: (key, active_headline, step_trace_text)
ONBOARDING_ITEMS: tuple[tuple[str, str, str], ...] = (
    ("snapshot", "Creating restore snapshot", "Backing up current GNOME appearance state"),
    ("theme", "Installing Ubac macOS theme", "Applying Ubac GTK and GNOME Shell styles"),
    ("icons", "Configuring Ubac icon packs", "Setting Ubac Dark/Light icons and cursors"),
    ("extensions", "Enabling GNOME extensions", "Activating required Ubac Shell extensions"),
    ("wallpaper", "Applying wallpaper and dock", "Configuring macOS dock layout and desktop wallpaper"),
    ("sync", "Synchronizing GNOME settings", "Verifying native gsettings state"),
)


class UbacWizardWindow(Adw.Window):
    """Spacious 680x540 MacBook opening onboarding popup with ShapeBlur logo, ThoughtLine, and spark footer."""

    def __init__(
        self,
        app: Adw.Application,
        controller: UbacController,
        on_finished: Callable[[], None],
        auto_start: bool = False,
        on_first_apply_logout: Callable[[Callable[[], None] | None], None] | None = None,
        selection: WizardSelection | None = None,
    ) -> None:
        super().__init__(
            application=app,
            title="Ubac",
            icon_name="ubac",
            default_width=680,
            default_height=540,
            resizable=False,
            modal=False,
        )
        self.set_size_request(640, 500)
        self.set_resizable(False)

        self._ctl = controller
        self._on_finished = on_finished
        self._on_first_apply_logout = on_first_apply_logout
        self._auto_start = auto_start
        self._running = False
        self._completed = False
        self._typewriter_source_id = 0
        self._timer_ids: list[int] = []

        self._sys_report = probe_system(self._ctl.dbus)
        if selection is not None:
            self._selection = selection
        else:
            self._selection = WizardSelection(
                profile=self._sys_report.recommended_profile,
                color_scheme="prefer-dark",
                accent_color="blue",
                theme_name="Ubac",
                icon_theme="Ubac-Icons-Dark",
            )
            ubac_theme = self._ctl.themes.get_ubac_theme()
            if ubac_theme is not None:
                self._selection.theme_name = ubac_theme.name
            packs = self._ctl.icons.list_ubac_icon_packs()
            if packs:
                self._selection.icon_theme = packs[0].internal_name
            wallpapers = self._ctl.wallpapers.list_wallpapers()
            if wallpapers:
                self._selection.wallpaper_id = wallpapers[0].id

        self._stack = Gtk.Stack(
            transition_type=Gtk.StackTransitionType.CROSSFADE,
            transition_duration=380,
            hexpand=True,
            vexpand=True,
        )
        self.set_content(self._stack)

        self._stack.add_named(self._build_onboarding_view(), "onboarding")
        self.get_started_screen = GetStartedScreen(
            theming=self._ctl.theming,
            on_get_started=self._handle_get_started_done,
        )
        gs_overlay = Gtk.Overlay(hexpand=True, vexpand=True)
        gs_overlay.set_child(self.get_started_screen)
        gs_hdr = Adw.HeaderBar()
        gs_hdr.set_show_title(False)
        gs_hdr.add_css_class("flat")
        gs_hdr.set_valign(Gtk.Align.START)
        gs_overlay.add_overlay(gs_hdr)
        self._stack.add_named(gs_overlay, "get_started")
        self._stack.set_visible_child_name("onboarding")

        self.connect("map", self._on_mapped)
        self.connect("close-request", self._on_close_request)

    def _build_onboarding_view(self) -> Gtk.Widget:
        root_overlay = Gtk.Overlay(
            hexpand=True,
            vexpand=True,
            overflow=Gtk.Overflow.HIDDEN,
        )
        # Full-bleed MacBook Dark + Blue aurora backdrop across onboarding window
        self.backdrop = AmbientGlowBackdrop(
            self._ctl.theming,
            force_dark=True,
            force_accent="blue",
        )
        root_overlay.set_child(self.backdrop)

        shell_vbox = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=0,
            hexpand=True,
            vexpand=True,
        )

        header = Adw.HeaderBar()
        header.set_show_title(False)
        header.add_css_class("flat")
        shell_vbox.append(header)

        self._err_banner = Adw.Banner(
            title="",
            button_label="Retry",
            revealed=False,
        )
        self._err_banner.connect("button-clicked", lambda _b: self.start_onboarding_sequence())
        shell_vbox.append(self._err_banner)

        # Centered MacBook Opening Composition
        content_box = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=18,
            vexpand=True,
            valign=Gtk.Align.CENTER,
            halign=Gtk.Align.CENTER,
            margin_start=48,
            margin_end=48,
            margin_top=4,
            margin_bottom=16,
        )

        # Large Centered Ubac Logo with cursor-reactive ShapeBlur optical lens
        self.logo_widget = ShapeBlurLogoWidget(
            size=96,
            lens_size=0.34,
            lens_softness=0.72,
            blur_radius=16.0,
            chroma=0.42,
            idle=False,
            on_click=self._on_top_icon_clicked,
        )
        self.logo_button = self.logo_widget
        content_box.append(self.logo_widget)

        # Centered MacBook Greeting + Typed "Ubac" Display Title
        title_box = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=4,
            halign=Gtk.Align.CENTER,
        )
        greeting_eyebrow = Gtk.Label(
            label="Welcome to",
            halign=Gtk.Align.CENTER,
            css_classes=["ubac-mac-eyebrow"],
        )
        title_box.append(greeting_eyebrow)

        self.wordmark_label = Gtk.Label(
            label="",
            halign=Gtk.Align.CENTER,
            xalign=0.5,
            width_chars=5,
            css_classes=["ubac-mac-wordmark"],
        )
        title_box.append(self.wordmark_label)
        content_box.append(title_box)

        # Body Switcher: MacBook "Install Now" Prompt <-> Live ThoughtLine Frosted Card
        self._body_stack = Gtk.Stack(
            transition_type=Gtk.StackTransitionType.NONE,
            transition_duration=120,
            halign=Gtk.Align.CENTER,
            valign=Gtk.Align.CENTER,
        )

        ready_box = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=22,
            halign=Gtk.Align.CENTER,
            valign=Gtk.Align.CENTER,
        )
        ready_subtitle = Gtk.Label(
            label="macOS look, icons, fonts, and desktop controls for Ubuntu.",
            justify=Gtk.Justification.CENTER,
            wrap=True,
            max_width_chars=48,
            css_classes=["ubac-mac-subtitle"],
        )
        ready_box.append(ready_subtitle)

        self.install_now_button = Gtk.Button(
            label="Install Now",
            halign=Gtk.Align.CENTER,
            can_focus=True,
            receives_default=True,
            css_classes=["suggested-action", "pill", "ubac-mac-cta"],
        )
        self.install_now_button.update_property(
            [Gtk.AccessibleProperty.LABEL],
            ["Install Now"],
        )
        self.install_now_button.connect("clicked", lambda _b: self.start_onboarding_sequence())
        ready_box.append(self.install_now_button)
        self._body_stack.add_named(ready_box, "ready")

        trace_card = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            halign=Gtk.Align.CENTER,
            valign=Gtk.Align.CENTER,
            css_classes=["ubac-thought-surface"],
        )
        self.thought_line = InstallTraceWidget(
            collapsible=True,
            collapse_on_settle=True,
        )
        self.thought_line.set_halign(Gtk.Align.START)
        trace_card.append(self.thought_line)
        self._body_stack.add_named(trace_card, "installing")
        self._body_stack.set_visible_child_name("ready")

        content_box.append(self._body_stack)
        shell_vbox.append(content_box)

        # ------------------------------------------------------------------
        # Translucent Bottom Edge Footer (Right-Corner Status + Spark Line)
        # ------------------------------------------------------------------
        footer = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=0,
            vexpand=False,
            css_classes=["ubac-onboard-footer"],
        )
        status_row = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL,
            margin_start=24,
            margin_end=24,
            margin_top=12,
            margin_bottom=9,
        )
        status_row.append(Gtk.Box(hexpand=True))
        self.status_label = Gtk.Label(
            label="Ready to install  0%",
            halign=Gtk.Align.END,
            xalign=1.0,
            css_classes=["ubac-onboard-status"],
        )
        status_row.append(self.status_label)
        footer.append(status_row)

        self.spark_bar = SparkLoadingBar(height=5)
        footer.append(self.spark_bar)
        shell_vbox.append(footer)

        root_overlay.add_overlay(shell_vbox)
        return root_overlay

    # ------------------------------------------------------------------
    # Animations & Sequenced Onboarding Execution
    # ------------------------------------------------------------------
    def _clear_timers(self) -> None:
        ctx = GLib.MainContext.default()
        if self._typewriter_source_id:
            if ctx.find_source_by_id(self._typewriter_source_id) is not None:
                GLib.source_remove(self._typewriter_source_id)
            self._typewriter_source_id = 0
        for tid in self._timer_ids:
            if ctx.find_source_by_id(tid) is not None:
                GLib.source_remove(tid)
        self._timer_ids.clear()

    def _on_close_request(self, _w: Gtk.Window) -> bool:
        self._clear_timers()
        self.spark_bar.stop()
        return False

    def _on_mapped(self, _w: Gtk.Widget) -> None:
        if not self._auto_start:
            self.set_default_widget(self.install_now_button)
        self.play_wordmark_typewriter(
            on_done=self.start_onboarding_sequence if self._auto_start else None
        )

    def _on_top_icon_clicked(self) -> None:
        self.play_wordmark_typewriter()
        if not self._running and not self._completed:
            self.start_onboarding_sequence()

    def play_wordmark_typewriter(self, on_done: Callable[[], None] | None = None) -> None:
        """Type 'Ubac' character-by-character cleanly."""
        if self._typewriter_source_id:
            ctx = GLib.MainContext.default()
            if ctx.find_source_by_id(self._typewriter_source_id) is not None:
                GLib.source_remove(self._typewriter_source_id)
            self._typewriter_source_id = 0

        target_word = "Ubac"
        if not self._ctl.theming.animations_enabled():
            self.wordmark_label.set_text(target_word)
            if on_done is not None:
                on_done()
            return

        self.wordmark_label.set_text("")
        idx_holder = [0]

        def _step_char() -> bool:
            idx_holder[0] += 1
            self.wordmark_label.set_text(target_word[: idx_holder[0]])
            if idx_holder[0] >= len(target_word):
                self._typewriter_source_id = 0
                if on_done is not None:
                    on_done()
                return GLib.SOURCE_REMOVE
            return GLib.SOURCE_CONTINUE

        self._typewriter_source_id = GLib.timeout_add(45, _step_char)

    def _set_status(self, message: str, fraction: float) -> None:
        pct = max(0, min(100, round(fraction * 100)))
        self.spark_bar.set_fraction(fraction)
        self.status_label.set_text(f"{message}  {pct}%")

    def start_onboarding_sequence(self) -> None:
        """Switch to ThoughtLine live step trace and execute full setup transaction."""
        if self._running:
            return
        self._running = True
        self._completed = False
        self._err_banner.set_revealed(False)

        self.logo_widget.set_hover_state(False, immediate=True)
        self._body_stack.set_visible_child_name("installing")

        fast_mode = self._ctl.is_ubac_currently_applied()
        step_delay_ms = 140 if fast_mode else 260
        if not self._ctl.theming.animations_enabled():
            step_delay_ms = 55

        self.spark_bar.start()
        first_head, first_trace = ONBOARDING_ITEMS[0][1], ONBOARDING_ITEMS[0][2]
        self.thought_line.begin(initial_action=first_head)
        self.thought_line.push_step(first_head, first_trace)
        self._set_status(first_head, 0.05)

        real_applied = [False]
        step_cursor = [1]  # Step 0 already pushed into ThoughtLine

        def _pump_events() -> None:
            while GLib.MainContext.default().pending():
                GLib.MainContext.default().iteration(False)

        def _on_backend_progress(frac: float, msg: str) -> None:
            idx = min(len(ONBOARDING_ITEMS) - 1, max(0, int(frac * len(ONBOARDING_ITEMS))))
            while step_cursor[0] <= idx:
                _k, hd, tr = ONBOARDING_ITEMS[step_cursor[0]]
                self.thought_line.push_step(hd, tr)
                step_cursor[0] += 1
            clean = msg.rstrip(".")
            if clean:
                self.thought_line.headline.set_text(clean)
            self._set_status(clean or ONBOARDING_ITEMS[idx][1], frac)
            _pump_events()

        def _advance() -> bool:
            if not real_applied[0]:
                real_applied[0] = True
                try:
                    self._ctl.apply_full_ubac_suite(
                        on_progress=_on_backend_progress if not fast_mode else None,
                        selection=self._selection,
                        mark_wizard_applied=True,
                    )
                except UbacError as exc:
                    self._running = False
                    self.spark_bar.stop()
                    self.thought_line.settle("Installation paused")
                    self._err_banner.set_title(f"{exc.code}: {exc.message}")
                    self._err_banner.set_revealed(True)
                    self._set_status("Setup paused", 0.0)
                    return GLib.SOURCE_REMOVE
                except Exception as exc:
                    self._running = False
                    self.spark_bar.stop()
                    self.thought_line.settle("Installation paused")
                    self._err_banner.set_title(str(exc))
                    self._err_banner.set_revealed(True)
                    self._set_status("Setup paused", 0.0)
                    return GLib.SOURCE_REMOVE

            idx = step_cursor[0]
            if idx < len(ONBOARDING_ITEMS):
                _k, hd, tr = ONBOARDING_ITEMS[idx]
                self.thought_line.push_step(hd, tr)
                self._set_status(hd, (idx + 1) / len(ONBOARDING_ITEMS))
                step_cursor[0] += 1
                return GLib.SOURCE_CONTINUE

            self._running = False
            self._completed = True
            self.thought_line.settle("Setup complete in")
            self._set_status("Setup complete. Logging out...", 1.0)
            self.spark_bar.stop()
            delay = 60 if not self._ctl.theming.animations_enabled() else 420
            tid = GLib.timeout_add(delay, self._trigger_first_apply_logout)
            self._timer_ids.append(tid)
            return GLib.SOURCE_REMOVE

        tid = GLib.timeout_add(step_delay_ms, _advance)
        self._timer_ids.append(tid)

    def _show_get_started(self) -> None:
        self._set_status("Ready to begin", 1.0)
        self._stack.set_visible_child_name("get_started")

    def _trigger_first_apply_logout(self) -> bool:
        def _finish_logout_flow() -> None:
            if self._on_first_apply_logout is not None:
                self._on_first_apply_logout(self._show_get_started)
            else:
                request_session_logout(
                    delay_ms=0,
                    on_not_triggered=lambda _reason: self._show_get_started(),
                )

        if needs_root_system_setup():
            self._set_status("Requesting administrator permission...", 0.96)
            snap = self._ctl.gsettings.snapshot_live_appearance()
            apply_system_setup_async(
                lambda _ok, _msg: _finish_logout_flow(),
                install_apps=False,
                color_scheme=snap.get("color_scheme", "prefer-dark"),
                accent_color=snap.get("accent_color", "blue"),
                wallpaper_path=snap.get("picture_uri", ""),
            )
            return GLib.SOURCE_REMOVE

        _finish_logout_flow()
        return GLib.SOURCE_REMOVE

    def _handle_get_started_done(self) -> None:
        # Transition into Home and close the welcome popup cleanly
        self._on_finished()
        self.close()
