"""Main window of HalwanMark."""
import datetime
import os
import re

from PyQt5.QtCore import QLocale, QSettings, Qt, QTimer, QUrl
from PyQt5.QtGui import QDesktopServices, QIcon, QKeySequence
from PyQt5.QtPrintSupport import QPrintDialog, QPrinter
from PyQt5.QtWidgets import (QAction, QActionGroup, QApplication, QDialog, QDockWidget, QFileDialog,
                             QFileSystemModel, QInputDialog, QLabel, QMainWindow, QMenu, QMessageBox,
                             QTabWidget, QToolBar, QTreeView, QTreeWidget, QTreeWidgetItem)

import md_renderer
import preview_widget
from dialogs import PreferencesDialog, ShortcutsDialog, TableCreationDialog
from document_tab import DocumentTab
from file_manager import FileManager
from format_actions import FormatActions
from sample_doc import SAMPLE
from search_replace import SearchReplace
from theme_manager import ThemeManager
from translations import tr, translations
from ui_icons import ICON_SIZE, text_icon
from utils import count_words, generate_markdown_table, reading_time_minutes, resource_path

ORG, APP = "HelwanLinux", "HelMarkdown"
IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".svg")
BASE_FONT = 12
_HEADING_LINE = re.compile(r"^ {0,3}(#{1,6})\s+(.+?)\s*#*\s*$")
_FENCE_LINE = re.compile(r"^\s*(```|~~~)")


class MarkdownEditor(QMainWindow):
    def __init__(self, files=None, settings=None, restore=True):
        super().__init__()
        self.settings = settings or QSettings(ORG, APP)
        s = self.settings
        sys_lang = QLocale.system().name()[:2]
        self.current_language = s.value("language", sys_lang if sys_lang in translations else "en", str)
        if self.current_language not in translations:
            self.current_language = "en"
        self.view_mode = s.value("view_mode", "split", str)
        self.sync_scroll = s.value("sync_scroll", True, bool)
        self.word_wrap = s.value("word_wrap", True, bool)
        self.line_numbers = s.value("line_numbers", True, bool)
        self.direction_mode = s.value("direction", "auto", str)
        self.font_size = s.value("font_size", BASE_FONT, int)
        self.font_family = s.value("font_family", "", str)
        self.tab_width = s.value("tab_width", 4, int)
        self.autosave = s.value("autosave", False, bool)
        self.autosave_secs = s.value("autosave_secs", 60, int)
        self.restore_session_pref = s.value("restore_session", True, bool)
        self._zen_state = None
        self._actions, self._icon_specs, self._menus = {}, {}, {}

        self.theme_manager = ThemeManager(self)
        self.file_manager = FileManager(self)
        self.format_actions = FormatActions(self)
        self.search_replace = SearchReplace(self)

        self.setWindowIcon(QIcon(resource_path("icons", "halwanmark.png")))
        self.setAcceptDrops(True)
        self.resize(1200, 760)
        self.init_ui()
        self._startup(files or [], restore)

    # ------------------------------------------------------------------ #
    # construction
    # ------------------------------------------------------------------ #
    @property
    def preview_font_size(self):
        return max(9, int(round(15 * self.font_size / BASE_FONT)))

    def init_ui(self):
        QApplication.instance().setLayoutDirection(Qt.RightToLeft if self.current_language == "ar" else Qt.LeftToRight)
        self.tab_widget = QTabWidget()
        self.tab_widget.setTabsClosable(True)
        self.tab_widget.setMovable(True)
        self.tab_widget.setDocumentMode(True)
        self.tab_widget.tabCloseRequested.connect(self.file_manager.close_tab)
        self.tab_widget.currentChanged.connect(lambda _i: self.on_current_tab_changed())
        self.tab_widget.tabBar().setContextMenuPolicy(Qt.CustomContextMenu)
        self.tab_widget.tabBar().customContextMenuRequested.connect(self._tab_context_menu)
        self.setCentralWidget(self.tab_widget)

        sb = self.statusBar()
        self.pos_label, self.words_label, self.chars_label = QLabel(), QLabel(), QLabel()
        self.read_label, self.enc_label = QLabel(), QLabel()
        for w in (self.pos_label, self.words_label, self.chars_label, self.read_label, self.enc_label):
            sb.addPermanentWidget(w)

        self._build_docks()
        self._create_actions()
        self._build_menus()
        self.toolbar = QToolBar("Tools", self)
        self.toolbar.setObjectName("main_toolbar")
        self.toolbar.setMovable(False)
        self.toolbar.setIconSize(ICON_SIZE)
        self.toolbar.setToolButtonStyle(Qt.ToolButtonIconOnly)
        self.addToolBar(self.toolbar)
        self.stats_timer = QTimer(self)
        self.stats_timer.setSingleShot(True)
        self.stats_timer.setInterval(200)
        self.stats_timer.timeout.connect(self.update_stats)
        self.outline_timer = QTimer(self)
        self.outline_timer.setSingleShot(True)
        self.outline_timer.setInterval(400)
        self.outline_timer.timeout.connect(self.update_outline)

        self.theme_manager.apply(self.settings.value("theme", "light", str), announce=False)
        self.retranslate()
        self.file_manager.set_autosave(self.autosave, self.autosave_secs)
        geo, state = self.settings.value("geometry"), self.settings.value("windowState")
        if geo:
            self.restoreGeometry(geo)
        if state:
            self.restoreState(state)

    def _startup(self, files, restore):
        for f in files:
            self.file_manager.open_path(f)
        if restore and not files and self.restore_session_pref:
            self.file_manager.restore_session()
        pending = self.file_manager.pending_recovery()
        if pending:
            r = QMessageBox.question(self, tr(self.current_language, "recovery_title"),
                                     tr(self.current_language, "recovery_message", len(pending)))
            if r == QMessageBox.Yes:
                self.file_manager.restore_recovery(pending)
            else:
                self.file_manager.discard_recovery(pending)
        if self.tab_widget.count() == 0:
            first_run = not self.settings.value("welcome_shown", False, bool)
            tab = self.add_new_tab(SAMPLE if first_run else "")
            tab.editor.document().setModified(False)
            self.settings.setValue("welcome_shown", True)
        self.on_current_tab_changed()

    def _build_docks(self):
        self.outline_tree = QTreeWidget()
        self.outline_tree.setHeaderHidden(True)
        self.outline_tree.itemClicked.connect(self._outline_clicked)
        self.outline_dock = QDockWidget(self)
        self.outline_dock.setObjectName("outline_dock")
        self.outline_dock.setWidget(self.outline_tree)
        self.addDockWidget(Qt.LeftDockWidgetArea, self.outline_dock)

        self.fs_model = QFileSystemModel(self)
        self.fs_model.setNameFilters(["*.md", "*.markdown", "*.mdown", "*.mkd", "*.txt"])
        self.fs_model.setNameFilterDisables(False)
        self.fs_view = QTreeView()
        self.fs_view.setModel(self.fs_model)
        for c in (1, 2, 3):
            self.fs_view.hideColumn(c)
        self.fs_view.setHeaderHidden(True)
        self.fs_view.doubleClicked.connect(self._fs_double_clicked)
        self.files_dock = QDockWidget(self)
        self.files_dock.setObjectName("files_dock")
        self.files_dock.setWidget(self.fs_view)
        self.addDockWidget(Qt.LeftDockWidgetArea, self.files_dock)
        root = self.settings.value("files_root", "", str)
        if root and os.path.isdir(root):
            self._set_files_root(root)
        self.files_dock.hide()
        self.outline_dock.hide()
        self.outline_dock.visibilityChanged.connect(lambda vis: vis and self.update_outline())

    # ---- actions -----------------------------------------------------
    def _act(self, key, slot, shortcut=None, checkable=False, icon=None, checked=False):
        a = QAction(self)
        a.setShortcutContext(Qt.WindowShortcut)
        if shortcut:
            a.setShortcut(QKeySequence(shortcut))
        if checkable:
            a.setCheckable(True)
            a.setChecked(checked)
        if slot is not None:
            a.triggered.connect(lambda _c=False, s=slot: s())
        self._actions[key] = a
        self._icon_specs[key] = icon
        return a

    def _create_actions(self):
        fm, fa, sr = self.file_manager, self.format_actions, self.search_replace
        A = self._act
        # file
        A("new", fm.new_file, "Ctrl+N", icon=("New",))
        A("open", fm.open_file, "Ctrl+O", icon=("Open",))
        A("open_folder", self.open_folder)
        A("save", fm.save_file, "Ctrl+S", icon=("Save",))
        A("save_as", fm.save_file_as, "Ctrl+Shift+S")
        A("save_all", fm.save_all, "Ctrl+Alt+S")
        A("reload", fm.reload_file)
        A("export_html", self.export_to_html)
        A("export_pdf", self.export_to_pdf)
        A("print", self.print_current, "Ctrl+P")
        A("close_tab", lambda: fm.close_tab(self.tab_widget.currentIndex()), "Ctrl+W")
        A("quit", self.close, "Ctrl+Q")
        A("clear_recent", fm.clear_recent)
        # edit
        A("undo", fa.undo, "Ctrl+Z", icon=("↶",))
        A("redo", fa.redo, None, icon=("↷",)).setShortcuts([QKeySequence("Ctrl+Shift+Z"), QKeySequence("Ctrl+Y")])
        A("cut", lambda: self._ed_call("cut"))
        A("copy", lambda: self._ed_call("copy"))
        A("paste", lambda: self._ed_call("paste"))
        A("select_all", lambda: self._ed_call("selectAll"))
        A("find_replace_title", sr.show_find_replace_dialog, "Ctrl+F", icon=("Find",))
        A("replace_shortcut", sr.show_find_replace_dialog, "Ctrl+H")
        A("find_next", lambda: sr.find_next_shortcut(True), "F3")
        A("find_prev", lambda: sr.find_next_shortcut(False), "Shift+F3")
        A("goto_line", self.goto_line_dialog, "Ctrl+G")
        A("duplicate_line", fa.duplicate_line, "Ctrl+D")
        A("delete_line", fa.delete_line, "Ctrl+Shift+K")
        A("move_up", lambda: fa.move_lines(True), "Alt+Up")
        A("move_down", lambda: fa.move_lines(False), "Alt+Down")
        A("to_uppercase", lambda: fa.convert_case("upper"))
        A("to_lowercase", lambda: fa.convert_case("lower"))
        A("to_titlecase", lambda: fa.convert_case("title"))
        A("swap_case", lambda: fa.convert_case("swap"))
        A("sort_asc", lambda: fa.sort_lines(False))
        A("sort_desc", lambda: fa.sort_lines(True))
        A("unique_lines", fa.unique_lines)
        A("trim_trailing", fa.trim_trailing)
        A("preferences", self.show_preferences, "Ctrl+,")
        # format
        for n in range(1, 7):
            A("heading%d" % n, (lambda k=n: fa.set_heading(k)), "Ctrl+%d" % n, icon=("H%d" % n,) if n == 1 else None)
        A("normal_text", lambda: fa.set_heading(0))
        A("bold", lambda: fa.insert_wrapped_text("**", "**"), "Ctrl+B", icon=("B", dict(bold=True)))
        A("italic", lambda: fa.insert_wrapped_text("*", "*"), "Ctrl+I", icon=("I", dict(italic=True)))
        A("strikethrough", lambda: fa.insert_wrapped_text("~~", "~~"), "Ctrl+Shift+5", icon=("S", dict(strike=True)))
        A("highlight", lambda: fa.insert_wrapped_text("==", "=="), "Ctrl+Shift+H")
        A("inline_code", lambda: fa.insert_wrapped_text("`", "`"), "Ctrl+`", icon=("</>",))
        A("keyboard_key", lambda: fa.insert_wrapped_text("<kbd>", "</kbd>", "Key"))
        A("bullet_list", fa.toggle_bullet, "Ctrl+Shift+8", icon=("• —",))
        A("numbered_list", fa.toggle_numbered, "Ctrl+Shift+7", icon=("1.",))
        A("task_list", fa.toggle_task_list, "Ctrl+Shift+9", icon=("☐",))
        A("toggle_task", fa.toggle_task_checked, "Ctrl+Shift+X")
        A("blockquote", fa.toggle_quote, "Ctrl+Shift+Q", icon=("❝",))
        A("code_block", fa.insert_code_block, "Ctrl+Shift+C")
        A("horizontal_line", fa.insert_hr)
        A("link", fa.insert_link, "Ctrl+K", icon=("Link",))
        A("image", self.insert_image_dialog, "Ctrl+Shift+I", icon=("Img",))
        A("image_markup", lambda: fa.insert_text_at_cursor("![%s](url)" % tr(self.current_language, "image_alt")))
        A("table", self.insert_table_dialog, "Ctrl+T", icon=("Table",))
        A("format_table", fa.format_table, "Ctrl+Alt+T")
        A("math_inline", fa.insert_math_inline)
        A("math_block", fa.insert_math_block)
        A("footnote", fa.insert_footnote)
        A("toc", fa.insert_toc)
        for kind in md_renderer.ALERT_TYPES:
            A("alert_" + kind, (lambda k=kind: fa.insert_alert(k)))
        A("insert_date", lambda: fa.insert_date(False))
        A("insert_datetime", lambda: fa.insert_date(True))
        # view
        grp = QActionGroup(self)
        for key, mode, sc in (("view_editor", "editor", "Ctrl+Alt+1"), ("view_split", "split", "Ctrl+Alt+2"),
                              ("view_preview", "preview", "Ctrl+Alt+3")):
            a = A(key, (lambda m=mode: self.set_view_mode(m)), sc, checkable=True, checked=self.view_mode == mode)
            grp.addAction(a)
        A("view_cycle", self.cycle_view_mode, icon=("View",))
        A("sync_scroll", self.toggle_sync_scroll, checkable=True, checked=self.sync_scroll)
        A("word_wrap", self.toggle_word_wrap, checkable=True, checked=self.word_wrap)
        A("line_numbers", self.toggle_line_numbers, checkable=True, checked=self.line_numbers)
        A("zoom_in", lambda: self.zoom(1), "Ctrl+=")
        A("zoom_out", lambda: self.zoom(-1), "Ctrl+-")
        A("zoom_reset", lambda: self.zoom(0), "Ctrl+Shift+0")
        A("zen_mode", self.toggle_zen, "Ctrl+Alt+Z")
        A("fullscreen", self.toggle_fullscreen, "F11")
        A("toggle_theme", self.theme_manager.toggle_theme, "Ctrl+Shift+D", icon=("◐",))
        dgrp = QActionGroup(self)
        for key, mode in (("dir_auto", "auto"), ("dir_ltr", "ltr"), ("dir_rtl", "rtl")):
            dgrp.addAction(A(key, (lambda m=mode: self.set_text_direction(m)), checkable=True,
                             checked=self.direction_mode == mode))
        # language
        lgrp = QActionGroup(self)
        for code, label in (("en", "English"), ("ar", "العربية"), ("zh", "中文"), ("es", "Español")):
            a = A("lang_" + code, (lambda c=code: self.change_language(c)), checkable=True,
                  checked=self.current_language == code)
            a.setText(label)
            lgrp.addAction(a)
        # help
        A("help", self.show_help, "F1")
        A("sample_doc", self.open_sample)
        A("about", self.show_about)

    def _build_menus(self):
        mb = self.menuBar()
        a = self._actions

        def menu(key, parent=None):
            m = (parent or mb).addMenu("")
            self._menus[key] = m
            return m

        def fill(m, keys):
            for k in keys:
                if k is None:
                    m.addSeparator()
                else:
                    m.addAction(a[k])

        f = menu("menu_file")
        fill(f, ["new", "open", "open_folder"])
        self.recent_menu = menu("open_recent", f)
        fill(f, [None, "save", "save_as", "save_all", "reload", None])
        ex = menu("export_menu", f)
        fill(ex, ["export_html", "export_pdf"])
        fill(f, ["print", None, "close_tab", "quit"])

        e = menu("menu_edit")
        fill(e, ["undo", "redo", None, "cut", "copy", "paste", "select_all", None, "find_replace_title",
                 "replace_shortcut", "find_next", "find_prev", "goto_line", None, "duplicate_line", "delete_line",
                 "move_up", "move_down", None])
        t = menu("text_menu", e)
        fill(t, ["to_uppercase", "to_lowercase", "to_titlecase", "swap_case", None, "sort_asc", "sort_desc",
                 "unique_lines", "trim_trailing"])
        fill(e, [None, "preferences"])

        fm = menu("menu_format")
        h = menu("headings_menu", fm)
        fill(h, ["heading%d" % n for n in range(1, 7)] + [None, "normal_text"])
        fill(fm, [None, "bold", "italic", "strikethrough", "highlight", "inline_code", "keyboard_key", None,
                  "bullet_list", "numbered_list", "task_list", "toggle_task", None,
                  "blockquote", "code_block", "horizontal_line", None, "link", "image", "image_markup", None,
                  "table", "format_table", None, "math_inline", "math_block", "footnote", "toc", None])
        al = menu("alerts_menu", fm)
        fill(al, ["alert_" + k for k in md_renderer.ALERT_TYPES])
        fill(fm, [None, "insert_date", "insert_datetime"])

        v = menu("menu_view")
        fill(v, ["view_editor", "view_split", "view_preview", None, "sync_scroll", "word_wrap", "line_numbers", None])
        d = menu("direction_menu", v)
        fill(d, ["dir_auto", "dir_ltr", "dir_rtl"])
        v.addSeparator()
        self._outline_toggle = self.outline_dock.toggleViewAction()
        self._outline_toggle.setShortcut(QKeySequence("F9"))
        self._files_toggle = self.files_dock.toggleViewAction()
        self._files_toggle.setShortcut(QKeySequence("F10"))
        v.addAction(self._outline_toggle)
        v.addAction(self._files_toggle)
        fill(v, [None, "zoom_in", "zoom_out", "zoom_reset", None, "toggle_theme", "zen_mode", "fullscreen"])

        lg = menu("language")
        fill(lg, ["lang_en", "lang_ar", "lang_zh", "lang_es"])

        hp = menu("menu_help")
        fill(hp, ["help", "sample_doc", None, "about"])
        self.rebuild_recent_menu()

    def rebuild_toolbar(self):
        if not hasattr(self, "toolbar"):
            return
        self.toolbar.clear()
        fg = self.theme_manager.foreground
        order = ["new", "open", "save", None, "undo", "redo", None, "heading1", "bold", "italic", "strikethrough",
                 "inline_code", None, "link", "image", "blockquote", "bullet_list", "numbered_list", "task_list",
                 "table", None, "find_replace_title", None, "view_cycle", "toggle_theme"]
        for k in order:
            if k is None:
                self.toolbar.addSeparator()
                continue
            act = self._actions[k]
            spec = self._icon_specs.get(k)
            if spec:
                kw = spec[1] if len(spec) > 1 else {}
                act.setIcon(text_icon(spec[0], fg, **kw))
            self.toolbar.addAction(act)

    # ---- translation of all static UI ---------------------------------
    def retranslate(self):
        L = self.current_language
        for key, act in self._actions.items():
            if key.startswith("lang_") or key == "replace_shortcut":
                continue
            label = tr(L, key)
            act.setText(label)
            tip = label + (" (%s)" % act.shortcut().toString() if not act.shortcut().isEmpty() else "")
            act.setToolTip(tip)
        for key, m in self._menus.items():
            m.setTitle(tr(L, key))
        self._actions["replace_shortcut"].setText(tr(L, "replace_button") + "…")
        self._actions["find_replace_title"].setText(tr(L, "find_replace_title"))
        self.outline_dock.setWindowTitle(tr(L, "outline"))
        self.files_dock.setWindowTitle(tr(L, "files"))
        self._outline_toggle.setText(tr(L, "outline"))
        self._files_toggle.setText(tr(L, "files"))
        self.rebuild_toolbar()
        for t in self.all_tabs():
            self.update_tab_title(t)
        self.update_window_title()
        self.update_stats()
        self.update_outline()

    # ------------------------------------------------------------------ #
    # tabs
    # ------------------------------------------------------------------ #
    def all_tabs(self):
        return [self.tab_widget.widget(i) for i in range(self.tab_widget.count())]

    def get_current_tab(self):
        return self.tab_widget.currentWidget()

    get_current_container_widget = get_current_tab

    def get_current_editor(self):
        t = self.get_current_tab()
        return t.editor if t else None

    def get_current_preview(self):
        t = self.get_current_tab()
        return t.preview if t else None

    def get_current_file(self):
        t = self.get_current_tab()
        return t.current_file if t else None

    def add_new_tab(self, editor_text="", file_path=None):
        tab = DocumentTab(self, editor_text, file_path)
        ed = tab.editor
        ed.set_editor_font(self.font_size, self.font_family)
        ed.set_tab_width(self.tab_width)
        ed.set_wrap(self.word_wrap)
        ed.set_line_numbers(self.line_numbers)
        ed.set_text_direction(self.direction_mode)
        ed.paste_image.connect(lambda img, t=tab: self.handle_paste_image(t, img))
        ed.files_dropped.connect(lambda paths, t=tab: self.handle_dropped_files(t, paths))
        ed.zoom_requested.connect(self.zoom)
        ed.cursorPositionChanged.connect(lambda t=tab: self._cursor_moved(t))
        ed.textChanged.connect(self._text_changed)
        tab.preview.set_zoom(self.font_size / float(BASE_FONT))
        idx = self.tab_widget.addTab(tab, tab.title)
        self.tab_widget.setCurrentIndex(idx)
        self.update_tab_title(tab)
        tab.set_view_mode(self.view_mode)
        ed.setFocus()
        return tab

    def update_tab_title(self, tab):
        i = self.tab_widget.indexOf(tab)
        if i < 0:
            return
        self.tab_widget.setTabText(i, tab.title + ("*" if tab.is_modified else ""))
        self.tab_widget.setTabToolTip(i, tab.current_file or "")
        if tab is self.get_current_tab():
            self.update_window_title()

    def update_window_title(self):
        t = self.get_current_tab()
        base = tr(self.current_language, "app_title")
        if t:
            self.setWindowTitle("%s%s — %s" % (t.title, "*" if t.is_modified else "", base))
        else:
            self.setWindowTitle(base)

    def _tab_context_menu(self, pos):
        i = self.tab_widget.tabBar().tabAt(pos)
        if i < 0:
            return
        tab, L = self.tab_widget.widget(i), self.current_language
        m = QMenu(self)
        m.addAction(tr(L, "save"), lambda: self.file_manager.save_file(tab))
        m.addAction(tr(L, "close_tab"), lambda: self.file_manager.close_tab(self.tab_widget.indexOf(tab)))
        m.addAction(tr(L, "close_others"), lambda: self.file_manager.close_others(tab))
        if tab.current_file:
            m.addSeparator()
            m.addAction(tr(L, "copy_path"), lambda: QApplication.clipboard().setText(tab.current_file))
            m.addAction(tr(L, "reveal_folder"), lambda: QDesktopServices.openUrl(
                QUrl.fromLocalFile(os.path.dirname(tab.current_file))))
            m.addAction(tr(L, "reload"), lambda: self.file_manager.reload_file(tab))
        m.exec_(self.tab_widget.tabBar().mapToGlobal(pos))

    def on_current_tab_changed(self):
        t = self.get_current_tab()
        self.update_window_title()
        if t:
            if t.view_mode != self.view_mode:
                t.set_view_mode(self.view_mode)
            elif getattr(t, "_dirty_preview", False):
                t.refresh_preview()
            dlg = self.search_replace.find_replace_dialog
            if dlg is not None and dlg.isVisible():
                self.search_replace.refresh()
        self.update_stats()
        self.update_outline()

    # ------------------------------------------------------------------ #
    # status bar / outline
    # ------------------------------------------------------------------ #
    def _text_changed(self):
        self.stats_timer.start()
        self.outline_timer.start()

    def _cursor_moved(self, tab):
        if tab is self.get_current_tab():
            self._update_position()
            self._highlight_outline()

    def _update_position(self):
        ed = self.get_current_editor()
        if ed:
            c = ed.textCursor()
            self.pos_label.setText(tr(self.current_language, "position_label", c.blockNumber() + 1, c.positionInBlock() + 1))
        else:
            self.pos_label.setText("")

    def update_stats(self):
        L, ed, t = self.current_language, self.get_current_editor(), self.get_current_tab()
        if not ed:
            for w in (self.words_label, self.chars_label, self.read_label, self.enc_label):
                w.setText("")
            return
        text = ed.toPlainText()
        words = count_words(text)
        self.words_label.setText(tr(L, "word_count", words))
        self.chars_label.setText(tr(L, "char_count", len(text)))
        mins = reading_time_minutes(words)
        self.read_label.setText(tr(L, "reading_time", mins) if mins else "")
        self.enc_label.setText("%s · %s" % (t.encoding.upper().replace("-SIG", " BOM"), "CRLF" if t.eol == "\r\n" else "LF"))
        self._update_position()

    # backwards-compatible helpers
    def update_counts(self, _text=None):
        self.update_stats()

    def update_preview_and_counts(self):
        t = self.get_current_tab()
        if t:
            t.refresh_preview()

    def on_preview_rendered(self, tab):
        pass

    def refresh_all_previews(self):
        for t in self.all_tabs():
            if t.view_mode != "editor":
                t.preview.set_zoom(self.font_size / float(BASE_FONT))
                t.refresh_preview()

    def _headings(self, text):
        out, fence = [], False
        for i, line in enumerate(text.split("\n")):
            if _FENCE_LINE.match(line):
                fence = not fence
                continue
            if fence:
                continue
            m = _HEADING_LINE.match(line)
            if m:
                out.append((len(m.group(1)), m.group(2), i + 1))
        return out

    def update_outline(self):
        ed = self.get_current_editor()
        self.outline_tree.clear()
        self._outline_lines = []
        if not ed or not self.outline_dock.isVisible():
            return
        stack = []
        for level, title, line in self._headings(ed.toPlainText()):
            item = QTreeWidgetItem([title])
            item.setData(0, Qt.UserRole, line)
            while stack and stack[-1][0] >= level:
                stack.pop()
            (stack[-1][1].addChild(item) if stack else self.outline_tree.addTopLevelItem(item))
            stack.append((level, item))
            self._outline_lines.append((line, item))
        self.outline_tree.expandAll()
        self._highlight_outline()

    def _highlight_outline(self):
        ed = self.get_current_editor()
        if not ed or not getattr(self, "_outline_lines", None):
            return
        line = ed.textCursor().blockNumber() + 1
        best = None
        for ln, item in self._outline_lines:
            if ln <= line:
                best = item
        self.outline_tree.blockSignals(True)
        if best is not None:
            self.outline_tree.setCurrentItem(best)
        self.outline_tree.blockSignals(False)

    def _outline_clicked(self, item, _col=0):
        ed = self.get_current_editor()
        line = item.data(0, Qt.UserRole)
        if ed and line:
            ed.goto_line(line)

    def _set_files_root(self, path):
        self.fs_view.setRootIndex(self.fs_model.setRootPath(path))
        self.settings.setValue("files_root", path)

    def open_folder(self):
        d = QFileDialog.getExistingDirectory(self, tr(self.current_language, "open_folder"),
                                             self.settings.value("files_root", "", str) or os.path.expanduser("~"))
        if d:
            self._set_files_root(d)
            self.files_dock.show()

    def _fs_double_clicked(self, index):
        p = self.fs_model.filePath(index)
        if os.path.isfile(p):
            self.file_manager.open_path(p)

    # ------------------------------------------------------------------ #
    # editing helpers
    # ------------------------------------------------------------------ #
    def _ed_call(self, name):
        ed = self.get_current_editor()
        if ed:
            getattr(ed, name)()

    def goto_line_dialog(self):
        ed = self.get_current_editor()
        if not ed:
            return
        L = self.current_language
        n, ok = QInputDialog.getInt(self, tr(L, "goto_line"), tr(L, "line_number_prompt", ed.blockCount()),
                                    ed.textCursor().blockNumber() + 1, 1, max(1, ed.blockCount()))
        if ok:
            ed.goto_line(n)

    def insert_table_dialog(self):
        L = self.current_language
        dlg = TableCreationDialog(self, L)
        if dlg.exec_() == QDialog.Accepted:
            rows, cols = dlg.get_table_dimensions()
            md = generate_markdown_table(rows, cols, L, cell_fmt="" if dlg.empty_cells() else None, align=dlg.get_alignment())
            self.format_actions._insert_block(md)
            self.format_actions.format_table()
            self.statusBar().showMessage(tr(L, "table_inserted", rows, cols), 3000)

    def insert_math_equation(self):
        self.format_actions.insert_math_inline()

    def insert_note(self):
        self.format_actions.insert_alert("note")

    def _relative(self, tab, path):
        if tab.current_file:
            try:
                return os.path.relpath(path, tab.base_dir).replace(os.sep, "/")
            except ValueError:
                pass
        return path

    def insert_image_dialog(self):
        t = self.get_current_tab()
        if not t:
            return
        L = self.current_language
        p, _ = QFileDialog.getOpenFileName(self, tr(L, "image"), self.settings.value("last_dir", "", str),
                                           "Images (*.png *.jpg *.jpeg *.gif *.bmp *.webp *.svg)")
        if p:
            self.format_actions.insert_image_markup(self._relative(t, p), os.path.splitext(os.path.basename(p))[0])

    def handle_paste_image(self, tab, image):
        L = self.current_language
        if not tab.current_file:
            r = QMessageBox.question(self, tr(L, "paste_image"), tr(L, "paste_image_save_first"))
            if r != QMessageBox.Yes or not self.file_manager.save_file_as(tab):
                return
        folder = os.path.join(tab.base_dir, "images")
        try:
            os.makedirs(folder, exist_ok=True)
            name = "image-%s.png" % datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f")[:-3]
            path = os.path.join(folder, name)
            if not image.save(path, "PNG"):
                raise OSError("could not write image")
        except OSError as e:
            QMessageBox.critical(self, tr(L, "error"), str(e))
            return
        self.format_actions.insert_image_markup("images/" + name)
        self.statusBar().showMessage(tr(L, "image_saved", path), 4000)

    def handle_dropped_files(self, tab, paths):
        for p in paths:
            if p.lower().endswith(IMAGE_EXTS):
                self.format_actions.insert_image_markup(self._relative(tab, p), os.path.splitext(os.path.basename(p))[0])
            elif os.path.isfile(p):
                self.file_manager.open_path(p)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        for u in e.mimeData().urls():
            if u.isLocalFile() and os.path.isfile(u.toLocalFile()):
                self.file_manager.open_path(u.toLocalFile())
        e.acceptProposedAction()

    # ------------------------------------------------------------------ #
    # view
    # ------------------------------------------------------------------ #
    def set_view_mode(self, mode):
        self.view_mode = mode
        self.settings.setValue("view_mode", mode)
        for t in self.all_tabs():
            t.set_view_mode(mode)
        key = {"editor": "view_editor", "split": "view_split", "preview": "view_preview"}[mode]
        self._actions[key].setChecked(True)

    def cycle_view_mode(self):
        order = ["split", "editor", "preview"]
        self.set_view_mode(order[(order.index(self.view_mode) + 1) % 3])

    def toggle_sync_scroll(self):
        self.sync_scroll = self._actions["sync_scroll"].isChecked()
        self.settings.setValue("sync_scroll", self.sync_scroll)

    def toggle_word_wrap(self):
        self.word_wrap = self._actions["word_wrap"].isChecked()
        self.settings.setValue("word_wrap", self.word_wrap)
        for t in self.all_tabs():
            t.editor.set_wrap(self.word_wrap)

    def toggle_line_numbers(self):
        self.line_numbers = self._actions["line_numbers"].isChecked()
        self.settings.setValue("line_numbers", self.line_numbers)
        for t in self.all_tabs():
            t.editor.set_line_numbers(self.line_numbers)

    def set_text_direction(self, mode):
        self.direction_mode = mode
        self.settings.setValue("direction", mode)
        for t in self.all_tabs():
            t.editor.set_text_direction(mode)

    def zoom(self, delta):
        self.font_size = BASE_FONT if delta == 0 else max(7, min(40, self.font_size + delta))
        self.settings.setValue("font_size", self.font_size)
        for t in self.all_tabs():
            t.editor.set_editor_font(self.font_size, self.font_family)
            t.preview.set_zoom(self.font_size / float(BASE_FONT))
            if not t.preview.use_web:
                t.refresh_preview()
        self.statusBar().showMessage("%d pt" % self.font_size, 1500)

    def toggle_fullscreen(self):
        self.setWindowState(self.windowState() ^ Qt.WindowFullScreen)

    def toggle_zen(self):
        if self._zen_state is None:
            self._zen_state = dict(toolbar=self.toolbar.isVisible(), status=self.statusBar().isVisible(),
                                   outline=self.outline_dock.isVisible(), files=self.files_dock.isVisible(),
                                   menu=self.menuBar().isVisible(), mode=self.view_mode)
            for w in (self.toolbar, self.statusBar(), self.outline_dock, self.files_dock, self.menuBar()):
                w.hide()
            self.tab_widget.tabBar().hide()
            self.set_view_mode("editor")
            self.showFullScreen()
        else:
            z, self._zen_state = self._zen_state, None
            self.toolbar.setVisible(z["toolbar"])
            self.statusBar().setVisible(z["status"])
            self.outline_dock.setVisible(z["outline"])
            self.files_dock.setVisible(z["files"])
            self.menuBar().setVisible(True)
            self.tab_widget.tabBar().show()
            self.set_view_mode(z["mode"])
            self.showNormal()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape and self._zen_state is not None:
            self.toggle_zen()
            return
        super().keyPressEvent(e)

    # ------------------------------------------------------------------ #
    # language / preferences
    # ------------------------------------------------------------------ #
    def change_language(self, lang):
        if lang not in translations:
            return
        self.current_language = lang
        self.settings.setValue("language", lang)
        QApplication.instance().setLayoutDirection(Qt.RightToLeft if lang == "ar" else Qt.LeftToRight)
        self._actions["lang_" + lang].setChecked(True)
        self.retranslate()
        self.refresh_all_previews()
        if self.search_replace.find_replace_dialog:
            self.search_replace.find_replace_dialog.update_language(lang)
        self.statusBar().showMessage(tr(lang, "language_changed"), 3000)

    def show_preferences(self):
        vals = dict(font_family=self.font_family, font_size=self.font_size, tab_width=self.tab_width,
                    autosave=self.autosave, autosave_secs=self.autosave_secs,
                    restore_session=self.restore_session_pref, line_numbers=self.line_numbers)
        dlg = PreferencesDialog(self, self.current_language, vals)
        if dlg.exec_() != QDialog.Accepted:
            return
        v = dlg.values()
        self.font_family, self.font_size, self.tab_width = v["font_family"], v["font_size"], v["tab_width"]
        self.autosave, self.autosave_secs = v["autosave"], v["autosave_secs"]
        self.restore_session_pref, self.line_numbers = v["restore_session"], v["line_numbers"]
        for k, val in (("font_family", self.font_family), ("font_size", self.font_size), ("tab_width", self.tab_width),
                       ("autosave", self.autosave), ("autosave_secs", self.autosave_secs),
                       ("restore_session", self.restore_session_pref), ("line_numbers", self.line_numbers)):
            self.settings.setValue(k, val)
        self._actions["line_numbers"].setChecked(self.line_numbers)
        for t in self.all_tabs():
            t.editor.set_editor_font(self.font_size, self.font_family)
            t.editor.set_tab_width(self.tab_width)
            t.editor.set_line_numbers(self.line_numbers)
            t.preview.set_zoom(self.font_size / float(BASE_FONT))
        self.file_manager.set_autosave(self.autosave, self.autosave_secs)

    # ------------------------------------------------------------------ #
    # export / print / help
    # ------------------------------------------------------------------ #
    def _export_name(self, ext):
        t = self.get_current_tab()
        base = os.path.splitext(os.path.basename(t.current_file))[0] if t and t.current_file else "untitled"
        folder = t.base_dir if t and t.current_file else self.settings.value("last_dir", "", str)
        return os.path.join(folder, base + ext)

    def export_to_html(self):
        t, L = self.get_current_tab(), self.current_language
        if not t or not t.editor.toPlainText().strip():
            QMessageBox.warning(self, tr(L, "error"), tr(L, "no_content_to_export"))
            return
        path, _ = QFileDialog.getSaveFileName(self, tr(L, "export_html"), self._export_name(".html"), "HTML (*.html)")
        if not path:
            return
        try:
            title = os.path.splitext(t.title)[0]
            html = md_renderer.build_export_html(t.editor.toPlainText(), title, "light", L)
            with open(path, "w", encoding="utf-8") as f:
                f.write(html)
            self.statusBar().showMessage(tr(L, "html_file_saved", path), 5000)
        except OSError as e:
            QMessageBox.warning(self, tr(L, "error"), tr(L, "export_error", e))

    def export_to_pdf(self):
        t, L = self.get_current_tab(), self.current_language
        if not t or not t.editor.toPlainText().strip():
            QMessageBox.warning(self, tr(L, "error"), tr(L, "no_content_to_export"))
            return
        path, _ = QFileDialog.getSaveFileName(self, tr(L, "export_pdf"), self._export_name(".pdf"), "PDF (*.pdf)")
        if not path:
            return

        def done(ok):
            if ok:
                self.statusBar().showMessage(tr(L, "pdf_file_saved", path), 5000)
            else:
                QMessageBox.warning(self, tr(L, "error"), tr(L, "export_error", path))
        self.statusBar().showMessage(tr(L, "exporting"), 4000)
        preview_widget.export_pdf(t.editor.toPlainText(), path, t.base_dir, L, done)

    def print_current(self):
        t, L = self.get_current_tab(), self.current_language
        if not t:
            return
        printer = QPrinter(QPrinter.HighResolution)
        if QPrintDialog(printer, self).exec_() == QDialog.Accepted:
            preview_widget.print_document(t.editor.toPlainText(), printer, t.base_dir, L,
                                          lambda ok: self.statusBar().showMessage(tr(L, "printed" if ok else "error"), 4000))

    def show_help(self):
        ShortcutsDialog(self, self.current_language).exec_()

    def open_sample(self):
        self.add_new_tab(SAMPLE).editor.document().setModified(False)

    def show_about(self):
        L = self.current_language
        QMessageBox.about(self, tr(L, "about"), tr(L, "about_text", "2.0"))

    def rebuild_recent_menu(self):
        m = self.recent_menu
        m.clear()
        recent = [p for p in self.file_manager.recent_files() if os.path.isfile(p)]
        for p in recent:
            m.addAction(os.path.basename(p), lambda _c=False, path=p: self.file_manager.open_path(path)).setToolTip(p)
        if recent:
            m.addSeparator()
            m.addAction(self._actions["clear_recent"])
        m.setEnabled(bool(recent))

    # ------------------------------------------------------------------ #
    def closeEvent(self, event):
        self.file_manager.closeEvent(event)
        if event.isAccepted():
            self.settings.setValue("geometry", self.saveGeometry())
            self.settings.setValue("windowState", self.saveState())
            self.settings.setValue("theme", self.theme_manager.name)
            self.settings.sync()
