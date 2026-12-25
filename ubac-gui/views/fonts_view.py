"""Focused Ubac Font Library, Unified Font Compiler Controller & Open Font/Emoji Store."""

from __future__ import annotations

from pathlib import Path
import threading
from typing import Callable

import gi

gi.require_version("Adw", "1")
gi.require_version("Gio", "2.0")
gi.require_version("GLib", "2.0")
gi.require_version("Gtk", "4.0")
gi.require_version("Pango", "1.0")
from gi.repository import Adw, Gio, GLib, Gtk, Pango  # noqa: E402

from controller import UbacController  # noqa: E402
from errors import UbacError  # noqa: E402
from modules.font_compiler import COMPILED_SANS_FAMILY  # noqa: E402
from modules.font_manager import (  # noqa: E402
    FONT_ANTIALIASING_OPTIONS,
    FONT_HINTING_OPTIONS,
    LANGUAGE_CATALOG,
    EmojiPackEntry,
    InstalledFontFamily,
    LanguageFontRule,
    OpenFontCatalogEntry,
    get_language_profile,
)
from system.apple_icons import resolve_emoji_preview_path, sf_icon_name  # noqa: E402
from system.privileged import (  # noqa: E402
    install_system_asset_async,
    install_system_fontconfig_async,
    is_privileged_popup_enabled,
    remove_system_fontconfig_async,
    system_fontconfig_needs_sync,
)
from system.session_ctl import request_session_logout  # noqa: E402

_LIVE_SPECIMENS: dict[str, tuple[str, str, float]] = {
    "all": ("All Scripts", "AaBbCc 0123 · سلام دنیا · नमस्ते · 日本語", 16.0),
    "latin": ("Latin & UI", "The quick brown fox jumps over the lazy dog 0123456789", 16.5),
    "urdu": ("Urdu & Arabic", "اے میرے رب، علم میں اضافہ فرما · ﷺ · السلام علیکم", 18.0),
    "indic": ("Indic & CJK", "नमस्ते दुनिया · বাংলা · தமிழ் · 中文 · 日本語 · 한국어", 15.5),
    "emoji": ("Emoji", "😀 🚀 🎉 ❤️ ✨ 🍎 🇵🇰 🖥️ ⚡ 🔥", 20.0),
}
_LIVE_SPECIMEN = _LIVE_SPECIMENS["all"][1]


def _apply_pango_font_attrs(label: Gtk.Label, family: str, size_pt: float = 12.0) -> None:
    """Render a Gtk.Label using an explicit upright font family and size via Pango.AttrList."""
    if not family:
        label.set_attributes(None)
        return
    attrs = Pango.AttrList.new()
    fd = Pango.FontDescription.new()
    fd.set_family(family)
    fd.set_style(Pango.Style.NORMAL)
    fd.set_weight(Pango.Weight.NORMAL)
    fd.set_size(int(round(max(8.0, size_pt) * Pango.SCALE)))
    attrs.insert(Pango.attr_font_desc_new(fd))
    label.set_attributes(attrs)


class _EmojiPreviewDialog(Adw.Window):
    """Modal glass specimen popup displaying real pack artwork, full metadata, and instant Apply/Install."""

    def __init__(
        self,
        parent: Gtk.Window,
        pack: EmojiPackEntry,
        installed_family: str | None,
        is_active: bool,
        on_use: Callable[[str], None] | None = None,
        on_download: Callable[[EmojiPackEntry, Gtk.Button, Gtk.Label], None] | None = None,
    ) -> None:
        super().__init__(
            transient_for=parent,
            modal=True,
            title=pack.family,
            default_width=460,
            default_height=390,
        )
        tb = Adw.ToolbarView()
        hb = Adw.HeaderBar()
        tb.add_top_bar(hb)

        vbox = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=14,
            margin_top=14,
            margin_bottom=18,
            margin_start=18,
            margin_end=18,
        )

        # Glass specimen card displaying authentic per-pack artwork (zero OS fallback mismatch)
        showcase = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=10,
            halign=Gtk.Align.FILL,
            css_classes=["ubac-emoji-preview-showcase"],
        )
        preview_png = resolve_emoji_preview_path(pack.id)
        if preview_png is not None:
            pic = Gtk.Picture.new_for_filename(str(preview_png))
            pic.set_content_fit(Gtk.ContentFit.CONTAIN)
            pic.set_size_request(290, 48)
            pic.set_halign(Gtk.Align.CENTER)
            showcase.append(pic)
        elif installed_family:
            live_lbl = Gtk.Label(label=pack.sample_emojis, halign=Gtk.Align.CENTER)
            _apply_pango_font_attrs(live_lbl, installed_family, 24.0)
            showcase.append(live_lbl)

        showcase.append(
            Gtk.Label(
                label=pack.description,
                halign=Gtk.Align.CENTER,
                wrap=True,
                css_classes=["dim-label"],
            )
        )
        vbox.append(showcase)

        # Clean macOS key-value metadata table
        meta_list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=["boxed-list"])
        status_txt = (
            "Active" if is_active else (f"Installed ({installed_family})" if installed_family else "Not Installed")
        )
        status_lbl = Gtk.Label(label=status_txt, xalign=1.0, css_classes=["dim-label"], valign=Gtk.Align.CENTER)
        for k_txt, v_widget in (
            ("Family", Gtk.Label(label=pack.family, xalign=1.0, css_classes=["dim-label"], valign=Gtk.Align.CENTER)),
            ("License", Gtk.Label(label=pack.license, xalign=1.0, css_classes=["dim-label"], valign=Gtk.Align.CENTER)),
            ("Source", Gtk.Label(label=pack.repo_or_id, xalign=1.0, css_classes=["dim-label"], valign=Gtk.Align.CENTER)),
            ("Format", Gtk.Label(label=pack.asset_pattern, xalign=1.0, ellipsize=Pango.EllipsizeMode.END, max_width_chars=28, css_classes=["dim-label"], valign=Gtk.Align.CENTER)),
            ("Status", status_lbl),
        ):
            rbox = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12, margin_top=8, margin_bottom=8, margin_start=14, margin_end=14)
            rbox.append(Gtk.Label(label=k_txt, xalign=0.0, hexpand=True))
            rbox.append(v_widget)
            meta_list.append(Adw.PreferencesRow(activatable=False, child=rbox))
        vbox.append(meta_list)

        footer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8, halign=Gtk.Align.END)
        close_btn = Gtk.Button(label="Close", css_classes=["ubac-macos-btn"])
        close_btn.connect("clicked", lambda _b: self.close())
        footer.append(close_btn)

        if not is_active:
            if installed_family and on_use is not None:
                act_btn = Gtk.Button(
                    label="Use Emoji",
                    css_classes=parent._ctl.theming.button_classes("primary") if hasattr(parent, "_ctl") else ["suggested-action"],
                )
                act_btn.connect("clicked", lambda _b, fam=installed_family: (on_use(fam), self.close()))
                footer.append(act_btn)
            elif on_download is not None:
                act_btn = Gtk.Button(
                    label="Download & Apply",
                    css_classes=parent._ctl.theming.button_classes("primary") if hasattr(parent, "_ctl") else ["suggested-action"],
                )
                act_btn.connect("clicked", lambda b, pk=pack, st=status_lbl: on_download(pk, b, st))
                footer.append(act_btn)

        vbox.append(footer)
        tb.set_content(vbox)
        self.set_content(tb)


class _FontPickerDialog(Adw.Window):
    """Searchable modal selector showing live Pango font previews across all installed OS fonts."""

    def __init__(
        self,
        parent: Gtk.Window,
        fonts: list[InstalledFontFamily],
        title: str,
        current_family: str,
        allow_default_option: bool,
        preferred_lang_code: str,
        sample_text: str,
        on_picked: Callable[[str], None] | None = None,
    ) -> None:
        super().__init__(
            transient_for=parent,
            modal=True,
            title=title,
            default_width=560,
            default_height=540,
        )
        self._all_fonts = fonts
        self._current_family = current_family
        self._allow_default = allow_default_option
        self._pref_lang = preferred_lang_code.lower().split("-")[0] if preferred_lang_code else ""
        self._sample_text = sample_text or "AaBbCcDd 0123456789"
        self._on_picked = on_picked

        tb = Adw.ToolbarView()
        tb.add_top_bar(Adw.HeaderBar())

        vbox = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=10,
            margin_top=12,
            margin_bottom=12,
            margin_start=16,
            margin_end=16,
        )
        self._search = Gtk.SearchEntry(placeholder_text="Search font family or script (e.g. SF Pro, Nastaliq, Mono)...")
        self._search.connect("search-changed", lambda e: self._populate(e.get_text()))
        vbox.append(self._search)

        self._count_lbl = Gtk.Label(xalign=0, css_classes=["dim-label"])
        vbox.append(self._count_lbl)

        scroll = Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
        self._listbox = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=["boxed-list"])
        scroll.set_child(self._listbox)
        vbox.append(scroll)

        tb.set_content(vbox)
        self.set_content(tb)
        self._populate("")

    def _finish_pick(self, family: str) -> None:
        self.close()
        if self._on_picked is not None:
            self._on_picked(family)

    def _populate(self, query: str) -> None:
        while child := self._listbox.get_first_child():
            self._listbox.remove(child)

        q = query.strip().lower()
        if self._allow_default and (not q or "default" in q or "system" in q):
            def_row = Adw.ActionRow(
                title="System Default",
                subtitle="Follow base Ubac UI font without override",
                activatable=self._on_picked is not None,
            )
            if not self._current_family:
                def_row.add_suffix(Gtk.Image.new_from_icon_name(sf_icon_name("check")))
            if self._on_picked is not None:
                def_row.connect("activated", lambda _r: self._finish_pick(""))
            self._listbox.append(def_row)

        def _score(f: InstalledFontFamily) -> tuple[int, int, str]:
            lang_hit = 0 if (self._pref_lang and self._pref_lang in f.langs) else 1
            src_rank = 0 if f.source == "ubac-custom" else (1 if f.source == "user" else 2)
            return (lang_hit, src_rank, f.family.lower())

        matched = [
            f
            for f in sorted(self._all_fonts, key=_score)
            if not q or q in f.family.lower() or q in f.category or any(q in lc for lc in f.langs)
        ]
        self._count_lbl.set_text(f"{len(matched)} matching fonts")

        for fam in matched[:150]:
            row = Gtk.ListBoxRow(activatable=self._on_picked is not None)
            rbox = Gtk.Box(
                orientation=Gtk.Orientation.VERTICAL,
                spacing=4,
                margin_top=9,
                margin_bottom=9,
                margin_start=14,
                margin_end=14,
            )
            top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            top.append(Gtk.Label(label=fam.family, xalign=0, hexpand=True, css_classes=["heading"]))
            meta_txt = f"{fam.category} · {len(fam.styles)} style{'s' if len(fam.styles) != 1 else ''}"
            top.append(Gtk.Label(label=meta_txt, css_classes=["caption", "dim-label"], valign=Gtk.Align.CENTER))
            if fam.family.lower() == self._current_family.lower():
                chk = Gtk.Image.new_from_icon_name(sf_icon_name("check"))
                chk.add_css_class("accent")
                top.append(chk)
            rbox.append(top)

            sample = Gtk.Label(
                label=self._sample_text[:46],
                xalign=0.0,
                ellipsize=Pango.EllipsizeMode.END,
                max_width_chars=44,
            )
            _apply_pango_font_attrs(sample, fam.family, 14.5)
            rbox.append(sample)
            row.set_child(rbox)
            if self._on_picked is not None:
                row.connect("activate", lambda _r, name=fam.family: self._finish_pick(name))
            self._listbox.append(row)


class _LanguagePickerDialog(Adw.Window):
    """Add any world language/script profile cleanly to Ubac Font Library."""

    def __init__(
        self,
        parent: Gtk.Window,
        existing_codes: set[str],
        on_add: Callable[[str], None],
    ) -> None:
        super().__init__(
            transient_for=parent,
            modal=True,
            title="Add Language Rule",
            default_width=460,
            default_height=480,
        )
        tb = Adw.ToolbarView()
        tb.add_top_bar(Adw.HeaderBar())

        vbox = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=10,
            margin_top=12,
            margin_bottom=12,
            margin_start=16,
            margin_end=16,
        )
        scroll = Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
        listbox = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=["boxed-list"])
        scroll.set_child(listbox)

        for lp in LANGUAGE_CATALOG:
            already = lp.code in existing_codes
            row = Adw.ActionRow(
                title=GLib.markup_escape_text(f"{lp.name} ({lp.code})"),
                subtitle=GLib.markup_escape_text(lp.sample_text),
                activatable=not already,
                sensitive=not already,
            )
            if already:
                row.add_suffix(Gtk.Label(label="Added", css_classes=["dim-label"]))
            else:
                row.add_suffix(Gtk.Image.new_from_icon_name(sf_icon_name("add")))
                row.connect("activated", lambda _r, code=lp.code: (self.close(), on_add(code)))
            listbox.append(row)

        vbox.append(scroll)
        tb.set_content(vbox)
        self.set_content(tb)


class FontsModuleView(Gtk.Box):
    """Streamlined, to-the-point Font Library, Unified Ubac Font Compiler & Browse Store."""

    def __init__(
        self,
        controller: UbacController,
        parent_window: Gtk.Window,
        header_actions_box: Gtk.Box,
        toast_cb: Callable[[str], None],
        warning_cb: Callable[[list[str]], None],
    ) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=0, hexpand=True, vexpand=True)
        self._ctl = controller
        self._win = parent_window
        self._toast = toast_cb
        self._check_warnings = warning_cb

        self._subtab = "library"
        self._specimen_key = "all"
        self._auto_sync_browsers = True
        self._compiling = False
        self._compile_phase = ""
        self._dirty_pending = False
        self._local_error = ""

        self._open_query = ""
        self._open_subset = "all"
        self._open_install_root = False
        self._open_status = "Curated Open-Source Library (Click Sync to load 2,300+ fonts)"
        self._open_entries: list[OpenFontCatalogEntry] = self._ctl.fonts.list_open_fonts(use_cache_only=True)

        # Minimal Header Actions: only Add Font when clean; Apply when dirty; Reset when applied cleanly
        self._add_file_btn = Gtk.Button(
            child=Adw.ButtonContent(icon_name=sf_icon_name("folder"), label="Add Font"),
            tooltip_text="Import local .ttf, .otf, .ttc, .woff2, or .zip font files",
            css_classes=["ubac-macos-btn"],
        )
        self._add_file_btn.connect("clicked", lambda _b: self._open_add_font_files_dialog())
        header_actions_box.append(self._add_file_btn)

        self._reset_btn = Gtk.Button(
            child=Adw.ButtonContent(icon_name=sf_icon_name("undo"), label="Reset"),
            tooltip_text="Restore Ubuntu default fonts, revert browsers, and log out cleanly",
            css_classes=["ubac-macos-btn"],
            visible=False,
        )
        self._reset_btn.connect("clicked", lambda _b: self._reset_fonts_action())
        header_actions_box.append(self._reset_btn)

        self._apply_btn_content = Adw.ButtonContent(icon_name=sf_icon_name("check"), label="Apply")
        self._apply_btn = Gtk.Button(
            child=self._apply_btn_content,
            tooltip_text="Build unified font and log out cleanly to apply across apps and browsers",
            css_classes=self._ctl.theming.button_classes("primary"),
            visible=False,
        )
        self._apply_btn.connect("clicked", lambda _b: self._apply_all_system_fonts())
        header_actions_box.append(self._apply_btn)

        # Inline Compile Error Banner (strictly visible on error)
        self._error_banner = Adw.Banner(
            title="",
            button_label="Dismiss",
            revealed=False,
        )
        self._error_banner.connect("button-clicked", lambda _b: self._dismiss_error_banner())
        self.append(self._error_banner)

        outer_scroll = Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
        clamp = Adw.Clamp(
            maximum_size=880,
            tightening_threshold=600,
            margin_top=18,
            margin_bottom=26,
            margin_start=20,
            margin_end=20,
        )
        self._body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        clamp.set_child(self._body)
        outer_scroll.set_child(clamp)
        self.append(outer_scroll)

        self._status_holder = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self._body.append(self._status_holder)

        self._build_subtab_bar()

        self._content_holder = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        self._body.append(self._content_holder)

        self._rebuild_status_card()
        self._rebuild_subtab_content()

    def _sync_header_buttons(self) -> None:
        st = self._ctl.fonts.get_compile_status()
        has_dirty = bool(self._dirty_pending or self._compiling)
        can_reset = bool(not has_dirty and st.compiled_active)
        self._apply_btn.set_visible(has_dirty)
        self._reset_btn.set_visible(can_reset)

    # ------------------------------------------------------------------
    # Minimal Live Specimen Box & Error Surface
    # ------------------------------------------------------------------
    def _rebuild_status_card(self) -> None:
        self._sync_header_buttons()
        while child := self._status_holder.get_first_child():
            self._status_holder.remove(child)

        prof = self._ctl.fonts.get_system_font_profile()
        st = self._ctl.fonts.get_compile_status()

        err_msg = self._local_error or (st.last_compile_error if not st.last_compile_ok else "")
        if err_msg:
            self._error_banner.set_title(
                f"Font update failed (kept previous): {err_msg}"
            )
            self._error_banner.set_revealed(True)
        else:
            self._error_banner.set_revealed(False)

        card = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=8,
            css_classes=["ubac-suite-card", "ubac-font-specimen-card"],
        )

        top_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        top_row.append(
            Gtk.Label(
                label=COMPILED_SANS_FAMILY if st.compiled_active else prof.interface_family,
                xalign=0,
                hexpand=True,
                css_classes=["heading"],
            )
        )
        script_keys = list(_LIVE_SPECIMENS.keys())
        script_titles = [_LIVE_SPECIMENS[k][0] for k in script_keys]
        script_dd = Gtk.DropDown(model=Gtk.StringList.new(script_titles), valign=Gtk.Align.CENTER)
        if self._specimen_key in script_keys:
            script_dd.set_selected(script_keys.index(self._specimen_key))

        def _on_script(dd: Gtk.DropDown, _p: object) -> None:
            idx = dd.get_selected()
            if 0 <= idx < len(script_keys) and script_keys[idx] != self._specimen_key:
                self._specimen_key = script_keys[idx]
                self._rebuild_status_card()

        script_dd.connect("notify::selected", _on_script)
        top_row.append(script_dd)
        card.append(top_row)

        live_fam = COMPILED_SANS_FAMILY if st.compiled_active else prof.interface_family
        _slabel, s_text, s_pt = _LIVE_SPECIMENS.get(self._specimen_key, _LIVE_SPECIMENS["all"])
        preview_lbl = Gtk.Label(
            label=s_text,
            xalign=0,
            wrap=True,
            selectable=False,
            can_focus=False,
            css_classes=["ubac-font-specimen-preview"],
        )
        preview_fam = prof.emoji_family if self._specimen_key == "emoji" else live_fam
        _apply_pango_font_attrs(preview_lbl, preview_fam, s_pt)
        card.append(preview_lbl)

        self._status_holder.append(card)

    def _dismiss_error_banner(self) -> None:
        self._local_error = ""
        if self._ctl.fonts.overrides_config_path.is_file():
            self._ctl.fonts._write_overrides_doc({"last_compile_ok": True, "last_compile_error": ""})
        self._error_banner.set_revealed(False)
        self._rebuild_status_card()

    def _build_subtab_bar(self) -> None:
        bar = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL,
            halign=Gtk.Align.START,
            css_classes=["linked"],
        )
        self._subtab_buttons: dict[str, Gtk.ToggleButton] = {}
        first: Gtk.ToggleButton | None = None
        for slug, title in (
            ("library", "Fonts"),
            ("store", "Get More"),
        ):
            tb = Gtk.ToggleButton(label=title)
            if first is not None:
                tb.set_group(first)
            else:
                first = tb
            tb.set_active(self._subtab == slug)

            def _on_tab(btn: Gtk.ToggleButton, s: str = slug) -> None:
                if btn.get_active() and self._subtab != s:
                    self._subtab = s
                    self._rebuild_subtab_content()

            tb.connect("toggled", _on_tab)
            self._subtab_buttons[slug] = tb
            bar.append(tb)
        self._body.append(bar)

    def _rebuild_subtab_content(self) -> None:
        while child := self._content_holder.get_first_child():
            self._content_holder.remove(child)
        if self._subtab == "store":
            self._build_open_store_panel()
        else:
            self._build_font_library_panel()

    # ------------------------------------------------------------------
    # Focused View 1: Font Library (Base Fonts, Language Rules, Custom Fonts)
    # ------------------------------------------------------------------
    def _build_font_library_panel(self) -> None:
        prof = self._ctl.fonts.get_system_font_profile()
        installed = self._ctl.fonts.list_installed_fonts()

        # 1. Base Fonts & Emoji
        base_group = Adw.PreferencesGroup(title="Fonts")
        defaults_btn = Gtk.Button(
            label="Use Apple Defaults",
            valign=Gtk.Align.CENTER,
            css_classes=["ubac-macos-btn"],
        )
        defaults_btn.connect("clicked", lambda _b: self._apply_ubac_default_library())
        base_group.set_header_suffix(defaults_btn)

        for role_key, title, cur_fam, cur_sz in (
            ("interface", "System Font", prof.interface_family, prof.interface_size),
            ("monospace", "Monospace", prof.monospace_family, prof.monospace_size),
            ("document", "Serif &amp; Reading", prof.document_family, prof.document_size),
        ):
            row = Adw.ActionRow(title=title)
            fam_lbl = Gtk.Label(
                label=cur_fam,
                xalign=1.0,
                ellipsize=Pango.EllipsizeMode.END,
                max_width_chars=24,
                valign=Gtk.Align.CENTER,
                css_classes=["dim-label"],
            )
            _apply_pango_font_attrs(fam_lbl, cur_fam, 11.5)
            row.add_suffix(fam_lbl)

            choose_btn = Gtk.Button(
                label="Choose",
                valign=Gtk.Align.CENTER,
                css_classes=["ubac-macos-btn"],
            )
            choose_btn.connect(
                "clicked",
                lambda _b, rk=role_key, cf=cur_fam, tt=title.replace("&amp;", "&"): self._open_system_font_picker(rk, tt, cf),
            )
            row.add_suffix(choose_btn)

            adj = Gtk.Adjustment.new(cur_sz, 8.0, 24.0, 0.5, 1.0, 0.0)
            spin = Gtk.SpinButton(adjustment=adj, digits=1, numeric=True, valign=Gtk.Align.CENTER)
            spin.connect("value-changed", lambda sp, rk=role_key: self._apply_font_size(rk, float(sp.get_value())))
            row.add_suffix(spin)
            base_group.add(row)

        resolved_emoji = self._ctl.fonts.resolve_font_for_language("en", "emoji") or prof.emoji_family
        emoji_row = Adw.ActionRow(title="Emoji")
        emoji_row.add_suffix(
            Gtk.Label(
                label=resolved_emoji,
                xalign=1.0,
                valign=Gtk.Align.CENTER,
                css_classes=["dim-label"],
            )
        )
        matched_emoji_pack = next(
            (pk for pk in self._ctl.fonts.list_emoji_packs() if pk.family.lower() in resolved_emoji.lower()),
            self._ctl.fonts.list_emoji_packs()[0],
        )
        emoji_prev_btn = Gtk.Button(
            label="Preview",
            valign=Gtk.Align.CENTER,
            css_classes=["ubac-glass-chip-btn"],
        )
        emoji_prev_btn.connect(
            "clicked",
            lambda _b, pk=matched_emoji_pack, ef=resolved_emoji: self._open_emoji_preview_dialog(pk, ef, True),
        )
        emoji_row.add_suffix(emoji_prev_btn)

        emoji_pick_btn = Gtk.Button(
            label="Choose",
            valign=Gtk.Align.CENTER,
            css_classes=["ubac-macos-btn"],
        )
        emoji_pick_btn.connect("clicked", lambda _b, cur=prof.emoji_family: self._open_emoji_picker(cur))
        emoji_row.add_suffix(emoji_pick_btn)

        emoji_dl_btn = Gtk.Button(
            label="Get More",
            valign=Gtk.Align.CENTER,
            css_classes=["ubac-macos-btn"],
        )
        emoji_dl_btn.connect("clicked", lambda _b: self._jump_to_store())
        emoji_row.add_suffix(emoji_dl_btn)
        base_group.add(emoji_row)
        self._content_holder.append(base_group)

        # 2. Language Fonts
        lang_group = Adw.PreferencesGroup(title="Languages")
        add_lang_btn = Gtk.Button(
            child=Adw.ButtonContent(icon_name=sf_icon_name("add"), label="Add Language"),
            valign=Gtk.Align.CENTER,
            css_classes=self._ctl.theming.button_classes("secondary"),
        )
        add_lang_btn.connect("clicked", lambda _b: self._open_add_language_dialog())
        lang_group.set_header_suffix(add_lang_btn)

        rules = self._ctl.fonts.load_language_rules()
        for rule in rules:
            lp = get_language_profile(rule.lang_code)
            is_default = rule.is_default()
            chosen_fam = rule.sans_family or rule.serif_family or rule.mono_family
            effective_preview = chosen_fam or prof.interface_family
            sub_txt = f"Base ({prof.interface_family})" if is_default else chosen_fam

            lrow = Adw.ActionRow(
                title=GLib.markup_escape_text(f"{lp.name} ({lp.code})"),
                subtitle=GLib.markup_escape_text(sub_txt),
            )
            sample_lbl = Gtk.Label(
                label=lp.sample_text[:26],
                xalign=1.0,
                ellipsize=Pango.EllipsizeMode.END,
                max_width_chars=22,
                valign=Gtk.Align.CENTER,
            )
            _apply_pango_font_attrs(sample_lbl, effective_preview, 12.0)
            lrow.add_suffix(sample_lbl)

            pick_btn = Gtk.Button(
                label="System Default" if is_default else chosen_fam,
                valign=Gtk.Align.CENTER,
                css_classes=self._ctl.theming.button_classes("secondary" if is_default else "primary"),
            )
            pick_btn.connect(
                "clicked",
                lambda _b, code=rule.lang_code, cur_f=rule.sans_family, lprof=lp, flist=installed: self._open_language_font_picker(
                    code, lprof.name, cur_f, lprof.sample_text, flist
                ),
            )
            lrow.add_suffix(pick_btn)

            if not is_default or rule.lang_code != "en":
                rm_btn = Gtk.Button(
                    icon_name=sf_icon_name("undo") if rule.lang_code == "en" else sf_icon_name("trash"),
                    tooltip_text="Revert to System Default" if rule.lang_code == "en" else "Remove language override",
                    valign=Gtk.Align.CENTER,
                    css_classes=["flat"],
                )
                rm_btn.connect("clicked", lambda _b, c=rule.lang_code: self._remove_language_override(c))
                lrow.add_suffix(rm_btn)
            lang_group.add(lrow)

        self._content_holder.append(lang_group)

        # 3. Single Collapsed Options Drawer (Rendering, Custom Fonts, Browser Sync)
        adv_group = Adw.PreferencesGroup()
        adv_exp = Adw.ExpanderRow(
            title="More Options",
            subtitle="Rendering scale, custom fonts, and browser sync",
        )

        render_row = Adw.ActionRow(title="Scale &amp; Hinting")
        aa_dd = Gtk.DropDown(model=Gtk.StringList.new(list(FONT_ANTIALIASING_OPTIONS)), valign=Gtk.Align.CENTER)
        if prof.antialiasing in FONT_ANTIALIASING_OPTIONS:
            aa_dd.set_selected(FONT_ANTIALIASING_OPTIONS.index(prof.antialiasing))
        aa_dd.connect(
            "notify::selected",
            lambda dd, _p: self._apply_rendering_option(aa=FONT_ANTIALIASING_OPTIONS[dd.get_selected()]),
        )
        render_row.add_suffix(aa_dd)

        hint_dd = Gtk.DropDown(model=Gtk.StringList.new(list(FONT_HINTING_OPTIONS)), valign=Gtk.Align.CENTER)
        if prof.hinting in FONT_HINTING_OPTIONS:
            hint_dd.set_selected(FONT_HINTING_OPTIONS.index(prof.hinting))
        hint_dd.connect(
            "notify::selected",
            lambda dd, _p: self._apply_rendering_option(hint=FONT_HINTING_OPTIONS[dd.get_selected()]),
        )
        render_row.add_suffix(hint_dd)

        scale_spin = Gtk.SpinButton(
            adjustment=Gtk.Adjustment.new(prof.scaling_factor, 0.80, 1.60, 0.05, 0.10, 0.0),
            digits=2,
            numeric=True,
            valign=Gtk.Align.CENTER,
        )
        scale_spin.connect("value-changed", lambda sp: self._apply_rendering_option(scale=float(sp.get_value())))
        render_row.add_suffix(scale_spin)
        adv_exp.add_row(render_row)

        custom_fonts = [f for f in installed if f.source == "ubac-custom"]
        chromes, ffs = self._ctl.fonts.discover_browser_targets()
        sync_row = Adw.SwitchRow(
            title="Sync to Browsers",
            subtitle=GLib.markup_escape_text(f"{len(chromes) + len(ffs)} profiles detected · {len(custom_fonts)} custom fonts"),
            active=self._auto_sync_browsers,
        )
        sync_row.connect(
            "notify::active",
            lambda r, _p: setattr(self, "_auto_sync_browsers", bool(r.get_active())),
        )
        adv_exp.add_row(sync_row)

        for cf in custom_fonts:
            crow = Adw.ActionRow(title=GLib.markup_escape_text(cf.family), subtitle="Custom Font")
            use_btn = Gtk.Button(label="Use", valign=Gtk.Align.CENTER, css_classes=["ubac-macos-btn"])
            use_btn.connect("clicked", lambda _b, fam=cf.family: self._assign_system_font("interface", fam))
            crow.add_suffix(use_btn)
            if cf.sample_file.exists():
                del_btn = Gtk.Button(
                    icon_name=sf_icon_name("trash"),
                    tooltip_text="Remove custom font",
                    valign=Gtk.Align.CENTER,
                    css_classes=["flat"],
                )
                del_btn.connect("clicked", lambda _b, item=cf: self._delete_custom_font(item))
                crow.add_suffix(del_btn)
            adv_exp.add_row(crow)

        adv_group.add(adv_exp)
        self._content_holder.append(adv_group)

    # ------------------------------------------------------------------
    # Focused View 2: Browse & Download Emoji Packs + Open-Source Fonts
    # ------------------------------------------------------------------
    def _build_open_store_panel(self) -> None:
        installed_fonts = self._ctl.fonts.list_installed_fonts()
        active_emoji = self._ctl.fonts.load_emoji_family().lower()

        # Emoji Packs (clean rows with Glass Preview button -> no fake Noto fallback inline)
        emoji_group = Adw.PreferencesGroup(title="Emoji Packs")
        for pack in self._ctl.fonts.list_emoji_packs():
            matched_inst = next(
                (f.family for f in installed_fonts if pack.family.lower() in f.family.lower() or f.family.lower() in pack.family.lower()),
                None,
            )
            is_inst = matched_inst is not None
            is_active = bool(
                is_inst
                and ((matched_inst or "").lower() == active_emoji or pack.family.lower() == active_emoji)
            )
            erow = Adw.ActionRow(
                title=GLib.markup_escape_text(pack.family),
                subtitle=GLib.markup_escape_text(f"{pack.description} · {pack.license}"),
            )

            prev_btn = Gtk.Button(
                label="Preview",
                valign=Gtk.Align.CENTER,
                css_classes=["ubac-glass-chip-btn"],
            )
            prev_btn.connect(
                "clicked",
                lambda _b, pk=pack, inst_f=matched_inst, act=is_active: self._open_emoji_preview_dialog(pk, inst_f, act),
            )
            erow.add_suffix(prev_btn)

            if is_active:
                erow.add_suffix(
                    Gtk.Label(label="Active", css_classes=["dim-label"], valign=Gtk.Align.CENTER)
                )
            elif is_inst:
                ebtn = Gtk.Button(
                    label="Use",
                    valign=Gtk.Align.CENTER,
                    css_classes=["ubac-macos-btn"],
                )
                ebtn.connect("clicked", lambda _b, fam=matched_inst or pack.family: self._assign_emoji_font(fam))
                erow.add_suffix(ebtn)
            else:
                ebtn = Gtk.Button(
                    label="Download",
                    valign=Gtk.Align.CENTER,
                    css_classes=["ubac-macos-btn"],
                )
                ebtn.connect("clicked", lambda b, pk=pack: self._install_emoji_pack_async(b, pk))
                erow.add_suffix(ebtn)
            emoji_group.add(erow)
        self._content_holder.append(emoji_group)

        # Open-Source Font Supporters (Fontsource / Google Fonts)
        toolbar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        search = Gtk.SearchEntry(
            text=self._open_query,
            placeholder_text="Search open fonts (e.g. Inter, Vazirmatn, Nastaliq, Cairo)...",
            hexpand=True,
        )
        search.connect("search-changed", self._on_open_search)
        toolbar.append(search)

        subsets = ("all", "latin", "arabic", "devanagari", "japanese", "korean", "chinese-simplified")
        sub_dd = Gtk.DropDown(model=Gtk.StringList.new(list(subsets)), valign=Gtk.Align.CENTER)
        if self._open_subset in subsets:
            sub_dd.set_selected(subsets.index(self._open_subset))
        sub_dd.connect(
            "notify::selected",
            lambda dd, _p: (setattr(self, "_open_subset", subsets[dd.get_selected()]), self._populate_open_store()),
        )
        toolbar.append(sub_dd)

        self._sync_store_btn = Gtk.Button(
            child=Adw.ButtonContent(icon_name=sf_icon_name("refresh"), label="Sync 2,300+ Fonts"),
            css_classes=self._ctl.theming.button_classes("secondary"),
        )
        self._sync_store_btn.connect("clicked", lambda _b: self._fetch_full_open_catalog_async())
        toolbar.append(self._sync_store_btn)
        self._content_holder.append(toolbar)

        self._open_status_lbl = Gtk.Label(
            label=self._open_status,
            xalign=0,
            css_classes=["dim-label"],
        )
        self._content_holder.append(self._open_status_lbl)

        self._open_list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=["boxed-list"])
        self._content_holder.append(self._open_list)
        self._populate_open_store()

    def _on_open_search(self, entry: Gtk.SearchEntry) -> None:
        self._open_query = entry.get_text()
        self._populate_open_store()

    def _populate_open_store(self) -> None:
        while child := self._open_list.get_first_child():
            self._open_list.remove(child)

        installed_lower = {f.family.lower() for f in self._ctl.fonts.list_installed_fonts()}
        q = self._open_query.strip().lower()
        matches: list[OpenFontCatalogEntry] = []
        for entry in self._open_entries:
            if self._open_subset != "all" and self._open_subset not in entry.subsets:
                continue
            if q:
                hay = f"{entry.family.lower()} {entry.description.lower()} {' '.join(entry.subsets)}"
                if q not in hay:
                    continue
            matches.append(entry)

        if not matches:
            self._open_list.append(Adw.ActionRow(title="No matching fonts found"))
            return

        for ent in matches[:45]:
            is_inst = ent.family.lower() in installed_lower
            sub_bits = [ent.category, ent.license]
            if ent.subsets:
                sub_bits.append(", ".join(ent.subsets[:4]))
            row = Adw.ActionRow(
                title=GLib.markup_escape_text(ent.family),
                subtitle=GLib.markup_escape_text(" · ".join(sub_bits)),
            )
            if is_inst:
                row.add_suffix(Gtk.Label(label="Installed", css_classes=["dim-label"], valign=Gtk.Align.CENTER))
            else:
                btn = Gtk.Button(
                    label="Install",
                    valign=Gtk.Align.CENTER,
                    css_classes=["ubac-macos-btn"],
                )
                btn.connect("clicked", lambda b, item=ent: self._install_open_font_async(b, item))
                row.add_suffix(btn)
            self._open_list.append(row)

    # ------------------------------------------------------------------
    # Async Compile & Apply Pipeline (with Safe Rollback on Any Error)
    # ------------------------------------------------------------------
    def _set_busy(self, busy: bool, phase: str = "") -> None:
        self._compiling = busy
        self._compile_phase = phase
        self._apply_btn.set_sensitive(not busy)
        self._reset_btn.set_sensitive(not busy)
        self._add_file_btn.set_sensitive(not busy)
        self._apply_btn_content.set_label("Applying..." if busy else "Apply")
        self._rebuild_status_card()

    def _run_compile_apply_async(
        self,
        op_fn: Callable[[Callable[[str], None]], object],
        success_msg: Callable[[object], str],
        on_rollback: Callable[[], None] | None = None,
        logout_on_success: bool = False,
    ) -> None:
        if self._compiling:
            self._toast("Font compilation already in progress")
            return
        self._local_error = ""
        self._set_busy(True, "Preparing fonts...")

        def _worker() -> None:
            def _prog(msg: str) -> None:
                GLib.idle_add(lambda m=msg: self._on_worker_progress(m))

            try:
                res = op_fn(_prog)

                def _done_ok() -> bool:
                    self._dirty_pending = False
                    self._local_error = ""
                    self._set_busy(False)
                    warns = getattr(res, "warnings", None)
                    if warns:
                        self._check_warnings(warns)

                    fc_path = getattr(res, "fontconfig_path", None)
                    if fc_path is not None and system_fontconfig_needs_sync(fc_path):
                        self._toast("Requesting administrator permission for system Fontconfig...", timeout=5)

                        def _after_fc(ok: bool, msg: str) -> None:
                            if not ok:
                                self._toast(f"{msg} (user-scope font applied)", timeout=4)
                            else:
                                self._toast(success_msg(res))
                            self._refresh_full_view()
                            if logout_on_success:
                                request_session_logout(delay_ms=900)

                        install_system_fontconfig_async(fc_path, _after_fc)
                        return GLib.SOURCE_REMOVE

                    self._toast(success_msg(res))
                    self._refresh_full_view()
                    if logout_on_success:
                        request_session_logout(delay_ms=900)
                    return GLib.SOURCE_REMOVE

                GLib.idle_add(_done_ok)
            except Exception as exc:
                if on_rollback is not None:
                    try:
                        on_rollback()
                    except Exception:
                        pass
                err_txt = exc.details if isinstance(exc, UbacError) and exc.details else str(exc)

                def _done_err(err: str = err_txt) -> bool:
                    self._local_error = err
                    self._set_busy(False)
                    self._toast(f"Compile failed (kept previous Ubac font): {err}")
                    self._refresh_full_view()
                    return GLib.SOURCE_REMOVE

                GLib.idle_add(_done_err)

        threading.Thread(target=_worker, daemon=True).start()

    def _on_worker_progress(self, msg: str) -> bool:
        if self._compiling:
            self._compile_phase = msg
            self._rebuild_status_card()
        return GLib.SOURCE_REMOVE

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------
    def _open_emoji_preview_dialog(
        self,
        pack: EmojiPackEntry,
        installed_family: str | None,
        is_active: bool,
    ) -> None:
        dlg = _EmojiPreviewDialog(
            parent=self._win,
            pack=pack,
            installed_family=installed_family,
            is_active=is_active,
            on_use=self._assign_emoji_font,
            on_download=lambda pk, btn, status_lbl: self._install_emoji_pack_async(btn, pk, status_lbl=status_lbl),
        )
        dlg.present()

    def _show_error_dialog(self, heading: str, message: str) -> None:
        dlg = Adw.AlertDialog(heading=heading, body=message)
        dlg.add_response("ok", "OK")
        dlg.set_default_response("ok")
        dlg.present(self._win)

    def _jump_to_store(self) -> None:
        self._subtab = "store"
        btn = self._subtab_buttons.get("store")
        if btn is not None and not btn.get_active():
            btn.set_active(True)
        self._rebuild_subtab_content()

    def _open_system_font_picker(self, role_key: str, title: str, current_family: str) -> None:
        dlg = _FontPickerDialog(
            parent=self._win,
            fonts=self._ctl.fonts.list_installed_fonts(),
            title=f"Select {title}",
            current_family=current_family,
            allow_default_option=False,
            preferred_lang_code="en",
            sample_text=_LIVE_SPECIMEN,
            on_picked=lambda fam: self._assign_system_font(role_key, fam),
        )
        dlg.present()

    def _assign_system_font(self, role_key: str, family: str) -> None:
        def _op(prog: Callable[[str], None]) -> object:
            kwargs: dict[str, object] = {
                "sync_browsers": self._auto_sync_browsers,
                "create_snapshot": True,
                "compile_unified": True,
                "on_progress": prog,
            }
            if role_key == "interface":
                kwargs["interface_family"] = family
            elif role_key == "document":
                kwargs["document_family"] = family
            elif role_key == "monospace":
                kwargs["monospace_family"] = family
            return self._ctl.fonts.apply_system_fonts(**kwargs)  # type: ignore[arg-type]

        self._run_compile_apply_async(
            op_fn=_op,
            success_msg=lambda _r: f"Compiled & updated Ubac font with '{family}'",
        )

    def _apply_font_size(self, role_key: str, size_pt: float) -> None:
        try:
            kwargs: dict[str, object] = {
                "sync_browsers": self._auto_sync_browsers,
                "create_snapshot": False,
                "compile_unified": False,
            }
            if role_key == "interface":
                kwargs["interface_size"] = size_pt
            elif role_key == "document":
                kwargs["document_size"] = size_pt
            elif role_key == "monospace":
                kwargs["monospace_size"] = size_pt
            self._ctl.fonts.apply_system_fonts(**kwargs)  # type: ignore[arg-type]
            self._dirty_pending = True
            self._rebuild_status_card()
        except UbacError as exc:
            self._toast(str(exc))

    def _apply_rendering_option(
        self,
        aa: str | None = None,
        hint: str | None = None,
        scale: float | None = None,
    ) -> None:
        try:
            self._ctl.fonts.set_text_scaling_and_rendering(
                antialiasing=aa,
                hinting=hint,
                scaling_factor=scale,
            )
            self._dirty_pending = True
            self._sync_header_buttons()
        except UbacError as exc:
            self._toast(str(exc))

    def _open_emoji_picker(self, current_emoji: str) -> None:
        emoji_fonts = self._ctl.fonts.list_installed_emoji_fonts() or self._ctl.fonts.list_installed_fonts()
        dlg = _FontPickerDialog(
            parent=self._win,
            fonts=emoji_fonts,
            title="Select Emoji Font",
            current_family=current_emoji,
            allow_default_option=False,
            preferred_lang_code="",
            sample_text="😀 🚀 🎉 ❤️ ✨ 🍎 🇵🇰",
            on_picked=self._assign_emoji_font,
        )
        dlg.present()

    def _assign_emoji_font(self, family: str) -> None:
        try:
            res = self._ctl.fonts.apply_system_fonts(
                emoji_family=family,
                sync_browsers=self._auto_sync_browsers,
                create_snapshot=True,
                compile_unified=False,
            )
            self._check_warnings(res.warnings)
            self._toast(f"Emoji font updated to '{family}'")
            self._refresh_full_view()
        except UbacError as exc:
            self._toast(str(exc))

    def _open_add_language_dialog(self) -> None:
        existing = {r.lang_code for r in self._ctl.fonts.load_language_rules()}
        _LanguagePickerDialog(
            parent=self._win,
            existing_codes=existing,
            on_add=self._quick_add_language,
        ).present()

    def _quick_add_language(self, lang_code: str) -> None:
        lp = get_language_profile(lang_code)
        installed = self._ctl.fonts.list_installed_fonts()
        self._open_language_font_picker(lang_code, lp.name, "", lp.sample_text, installed)

    def _open_language_font_picker(
        self,
        lang_code: str,
        lang_name: str,
        current_family: str,
        sample_text: str,
        fonts: list[InstalledFontFamily],
    ) -> None:
        _FontPickerDialog(
            parent=self._win,
            fonts=fonts,
            title=f"Font for {lang_name}",
            current_family=current_family,
            allow_default_option=True,
            preferred_lang_code=lang_code,
            sample_text=sample_text,
            on_picked=lambda fam: self._set_language_font(lang_code, fam),
        ).present()

    def _set_language_font(self, lang_code: str, family: str) -> None:
        prev_rules = self._ctl.fonts.load_language_rules()
        self._ctl.fonts.set_language_font_rule(lang_code, sans_family=family)
        lp = get_language_profile(lang_code)
        self._run_compile_apply_async(
            op_fn=lambda prog: self._ctl.fonts.apply_system_fonts(
                sync_browsers=self._auto_sync_browsers,
                create_snapshot=True,
                compile_unified=True,
                on_progress=prog,
            ),
            success_msg=lambda _r: (
                f"Updated Ubac font with '{family}' for {lp.name}"
                if family
                else f"Reverted {lp.name} to System Default"
            ),
            on_rollback=lambda: self._ctl.fonts.save_language_rules(prev_rules),
        )

    def _remove_language_override(self, lang_code: str) -> None:
        prev_rules = self._ctl.fonts.load_language_rules()
        self._ctl.fonts.remove_language_rule(lang_code)
        self._run_compile_apply_async(
            op_fn=lambda prog: self._ctl.fonts.apply_system_fonts(
                sync_browsers=self._auto_sync_browsers,
                create_snapshot=False,
                compile_unified=True,
                on_progress=prog,
            ),
            success_msg=lambda _r: "Removed language override and updated Ubac font",
            on_rollback=lambda: self._ctl.fonts.save_language_rules(prev_rules),
        )

    def _apply_all_system_fonts(self) -> None:
        self._run_compile_apply_async(
            op_fn=lambda prog: self._ctl.fonts.apply_system_fonts(
                sync_browsers=self._auto_sync_browsers,
                create_snapshot=True,
                compile_unified=True,
                on_progress=prog,
            ),
            success_msg=lambda r: (
                f"Applied {COMPILED_SANS_FAMILY} system-wide. Logging out to reload session..."
                + (
                    f" ({r.compile_report.glyph_count} glyphs)"
                    if getattr(r, "compile_report", None) is not None
                    else ""
                )
            ),
            logout_on_success=True,
        )

    def _apply_ubac_default_library(self) -> None:
        prev_rules = self._ctl.fonts.load_language_rules()
        prev_emoji = self._ctl.fonts.load_emoji_family()
        self._run_compile_apply_async(
            op_fn=lambda _prog: self._ctl.fonts.apply_ubac_default_font_library(
                sync_browsers=self._auto_sync_browsers,
                create_snapshot=True,
            ),
            success_msg=lambda r: f"Applied Ubac 25-entry Font & {r.profile.emoji_family} Library. Logging out cleanly...",
            on_rollback=lambda: (
                self._ctl.fonts.save_language_rules(prev_rules),
                self._ctl.fonts.save_emoji_family(prev_emoji),
            ),
            logout_on_success=True,
        )

    def _reset_fonts_action(self) -> None:
        try:
            actions = self._ctl.fonts.reset_all_to_defaults(remove_custom_fonts=False)
            self._local_error = ""
            self._dirty_pending = False
            sys_conf = Path("/etc/fonts/conf.d/90-ubac-fonts.conf")
            if sys_conf.is_file() and is_privileged_popup_enabled():
                remove_system_fontconfig_async(
                    lambda _ok, _msg: (
                        self._toast(f"Restored Ubuntu default fonts ({len(actions)} actions). Logging out cleanly..."),
                        self._refresh_full_view(),
                        request_session_logout(delay_ms=900),
                    )
                )
                return
            self._toast(f"Restored Ubuntu default fonts ({len(actions)} actions). Logging out cleanly...")
            self._refresh_full_view()
            request_session_logout(delay_ms=900)
        except UbacError as exc:
            self._toast(str(exc))

    def _open_add_font_files_dialog(self) -> None:
        dialog = Gtk.FileDialog(title="Add Custom Font Files (.ttf, .otf, .ttc, .woff2, .zip)")
        flt = Gtk.FileFilter()
        flt.set_name("Font files & Archives (TTF, OTF, TTC, WOFF2, ZIP)")
        for pat in ("*.ttf", "*.otf", "*.ttc", "*.woff2", "*.zip", "*.TTF", "*.OTF", "*.ZIP"):
            flt.add_pattern(pat)
        filters = Gio.ListStore.new(Gtk.FileFilter)
        filters.append(flt)
        dialog.set_filters(filters)

        def _on_chosen(dlg: Gtk.FileDialog, result: Gio.AsyncResult) -> None:
            try:
                files_model = dlg.open_multiple_finish(result)
            except GLib.Error:
                return
            paths: list[Path] = []
            for idx in range(files_model.get_n_items()):
                gf = files_model.get_item(idx)
                if isinstance(gf, Gio.File) and gf.get_path():
                    paths.append(Path(gf.get_path()))
            if not paths:
                return
            try:
                added = self._ctl.fonts.add_custom_font_files(paths)
                names = ", ".join(f.family for f in added[:3])
                self._dirty_pending = True
                self._toast(f"Added {len(added)} custom font(s): {names}. Click Compile & Apply to bake in.")
                self._refresh_full_view()
            except UbacError as exc:
                self._toast(str(exc))

        dialog.open_multiple(self._win, None, _on_chosen)

    def _delete_custom_font(self, item: InstalledFontFamily) -> None:
        if self._ctl.fonts.remove_custom_font_family(item.slug):
            self._dirty_pending = True
            self._toast(f"Removed custom font '{item.family}'")
            self._refresh_full_view()

    def _fetch_full_open_catalog_async(self) -> None:
        self._sync_store_btn.set_sensitive(False)
        self._open_status_lbl.set_text("Connecting to Fontsource Open Font Registry...")

        def _worker() -> None:
            entries, status_msg = self._ctl.fonts.refresh_open_fonts_from_network()

            def _done() -> bool:
                self._open_entries = entries
                self._open_status = status_msg
                if self._subtab == "store":
                    self._open_status_lbl.set_text(status_msg)
                    self._sync_store_btn.set_sensitive(True)
                    self._populate_open_store()
                return GLib.SOURCE_REMOVE

            GLib.idle_add(_done)

        threading.Thread(target=_worker, daemon=True).start()

    def _install_open_font_async(self, btn: Gtk.Button, entry: OpenFontCatalogEntry) -> None:
        btn.set_sensitive(False)
        btn.set_label("Installing...")

        def _worker() -> None:
            try:
                fam, font_dir = self._ctl.fonts.download_and_install_open_font(
                    entry,
                    on_progress=lambda m: GLib.idle_add(
                        lambda msg=m: (self._open_status_lbl.set_text(msg), GLib.SOURCE_REMOVE)[1]
                    ),
                )

                def _done_ok() -> bool:
                    btn.set_label("Installed")
                    self._dirty_pending = True
                    self._toast(f"Installed '{fam.family}'. Choose it in Font Library and click Compile & Apply.")
                    if self._open_install_root:
                        install_system_asset_async("font", font_dir, fam.slug, lambda _ok, m: self._toast(m))
                    self._refresh_full_view()
                    return GLib.SOURCE_REMOVE

                GLib.idle_add(_done_ok)
            except Exception as exc:
                def _done_err(err_msg: str = str(exc)) -> bool:
                    btn.set_sensitive(True)
                    btn.set_label("Install")
                    self._toast(err_msg, timeout=5)
                    self._show_error_dialog(f"Could Not Install {entry.family}", err_msg)
                    return GLib.SOURCE_REMOVE

                GLib.idle_add(_done_err)

        threading.Thread(target=_worker, daemon=True).start()

    def _install_emoji_pack_async(
        self,
        btn: Gtk.Button,
        pack: EmojiPackEntry,
        status_lbl: Gtk.Label | None = None,
    ) -> None:
        btn.set_sensitive(False)
        btn.set_label("Downloading...")
        if status_lbl is not None:
            status_lbl.set_text("Downloading...")

        def _worker() -> None:
            try:
                fam, _font_dir = self._ctl.fonts.download_and_install_emoji_pack(
                    pack,
                    on_progress=lambda m: GLib.idle_add(
                        lambda msg=m: (
                            self._open_status_lbl.set_text(msg) if self._subtab == "store" else None,
                            status_lbl.set_text(msg) if status_lbl is not None else None,
                            GLib.SOURCE_REMOVE,
                        )[-1]
                    ),
                )

                def _done_ok() -> bool:
                    self._ctl.fonts.apply_system_fonts(
                        emoji_family=fam.family,
                        sync_browsers=self._auto_sync_browsers,
                        create_snapshot=True,
                        compile_unified=False,
                    )
                    self._dirty_pending = True
                    if status_lbl is not None:
                        status_lbl.set_text(f"Installed ({fam.family})")
                    btn.set_label("Applied")
                    self._toast(f"Downloaded & applied '{fam.family}'")
                    self._refresh_full_view()
                    return GLib.SOURCE_REMOVE

                GLib.idle_add(_done_ok)
            except Exception as exc:
                def _done_err(err_msg: str = str(exc)) -> bool:
                    btn.set_sensitive(True)
                    btn.set_label("Download")
                    if status_lbl is not None:
                        status_lbl.set_text("Download failed")
                    self._toast(err_msg, timeout=5)
                    self._show_error_dialog(f"Could Not Download {pack.family}", err_msg)
                    return GLib.SOURCE_REMOVE

                GLib.idle_add(_done_err)

        threading.Thread(target=_worker, daemon=True).start()

    def _refresh_full_view(self) -> None:
        self._rebuild_status_card()
        self._rebuild_subtab_content()
