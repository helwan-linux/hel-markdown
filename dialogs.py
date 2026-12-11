"""Dialogs: table creation, find/replace, preferences, shortcuts, about."""
from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QFontDatabase, QIcon
from PyQt5.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFontComboBox, QFormLayout,
                             QHBoxLayout, QLabel, QLineEdit, QPushButton, QSpinBox, QTextBrowser, QVBoxLayout)

from translations import tr
from utils import resource_path


def _icon():
    return QIcon(resource_path("icons", "halwanmark.png"))


class TableCreationDialog(QDialog):
    def __init__(self, parent=None, current_language="en"):
        super().__init__(parent)
        L = current_language
        self.setWindowTitle(tr(L, "table_creation_title"))
        self.setWindowIcon(_icon())
        self.rows_spinbox = QSpinBox()
        self.rows_spinbox.setRange(1, 99)
        self.rows_spinbox.setValue(3)
        self.cols_spinbox = QSpinBox()
        self.cols_spinbox.setRange(1, 99)
        self.cols_spinbox.setValue(3)
        self.align_combo = QComboBox()
        for key, label in (("", "align_default"), ("left", "align_left"), ("center", "align_center"), ("right", "align_right")):
            self.align_combo.addItem(tr(L, label), key)
        self.empty_check = QCheckBox(tr(L, "table_empty_cells"))
        lay = QFormLayout(self)
        lay.addRow(tr(L, "rows_label"), self.rows_spinbox)
        lay.addRow(tr(L, "cols_label"), self.cols_spinbox)
        lay.addRow(tr(L, "align_label"), self.align_combo)
        lay.addRow("", self.empty_check)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        lay.addRow(buttons)

    def get_table_dimensions(self):
        return self.rows_spinbox.value(), self.cols_spinbox.value()

    def get_alignment(self):
        return self.align_combo.currentData() or None

    def empty_cells(self):
        return self.empty_check.isChecked()


class FindReplaceDialog(QDialog):
    find_next = pyqtSignal()
    find_prev = pyqtSignal()
    replace_one = pyqtSignal()
    replace_all = pyqtSignal()
    options_changed = pyqtSignal()

    def __init__(self, parent=None, current_language="en"):
        super().__init__(parent)
        self.lang = current_language
        self.setWindowIcon(_icon())
        self.setWindowFlag(Qt.Tool, True)
        self.find_input = QLineEdit()
        self.replace_input = QLineEdit()
        self.case_check = QCheckBox()
        self.word_check = QCheckBox()
        self.regex_check = QCheckBox()
        self.status = QLabel("")
        self.find_next_button = QPushButton()
        self.find_prev_button = QPushButton()
        self.replace_button = QPushButton()
        self.replace_all_button = QPushButton()
        self.form = QFormLayout()
        self.form.addRow(QLabel(), self.find_input)
        self.form.addRow(QLabel(), self.replace_input)
        opts = QHBoxLayout()
        for c in (self.case_check, self.word_check, self.regex_check):
            opts.addWidget(c)
        row1, row2 = QHBoxLayout(), QHBoxLayout()
        row1.addWidget(self.find_prev_button)
        row1.addWidget(self.find_next_button)
        row2.addWidget(self.replace_button)
        row2.addWidget(self.replace_all_button)
        lay = QVBoxLayout(self)
        lay.addLayout(self.form)
        lay.addLayout(opts)
        lay.addLayout(row1)
        lay.addLayout(row2)
        lay.addWidget(self.status)
        self.find_next_button.clicked.connect(self.find_next)
        self.find_prev_button.clicked.connect(self.find_prev)
        self.replace_button.clicked.connect(self.replace_one)
        self.replace_all_button.clicked.connect(self.replace_all)
        self.find_input.returnPressed.connect(self.find_next)
        self.find_input.textChanged.connect(self.options_changed)
        for c in (self.case_check, self.word_check, self.regex_check):
            c.toggled.connect(self.options_changed)
        self.update_language(current_language)
        self.setMinimumWidth(380)

    def update_language(self, lang):
        self.lang = lang
        self.setLayoutDirection(Qt.RightToLeft if lang == "ar" else Qt.LeftToRight)
        self.setWindowTitle(tr(lang, "find_replace_title"))
        self.form.labelForField(self.find_input).setText(tr(lang, "find_label"))
        self.form.labelForField(self.replace_input).setText(tr(lang, "replace_label"))
        self.case_check.setText(tr(lang, "case_sensitive_checkbox"))
        self.word_check.setText(tr(lang, "whole_word"))
        self.regex_check.setText(tr(lang, "regex"))
        self.find_next_button.setText(tr(lang, "find_next"))
        self.find_prev_button.setText(tr(lang, "find_prev"))
        self.replace_button.setText(tr(lang, "replace_button"))
        self.replace_all_button.setText(tr(lang, "replace_all_button"))

    def options(self):
        return dict(text=self.find_input.text(), replace=self.replace_input.text(),
                    case=self.case_check.isChecked(), word=self.word_check.isChecked(),
                    regex=self.regex_check.isChecked())

    def set_status(self, text, error=False):
        self.status.setText(text)
        self.status.setStyleSheet("color: #d1242f;" if error else "")

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.close()
            return
        super().keyPressEvent(e)


class PreferencesDialog(QDialog):
    def __init__(self, parent, lang, values):
        super().__init__(parent)
        self.setWindowTitle(tr(lang, "preferences"))
        self.setWindowIcon(_icon())
        self.setLayoutDirection(Qt.RightToLeft if lang == "ar" else Qt.LeftToRight)
        self.font_combo = QFontComboBox()
        self.font_combo.setFontFilters(QFontComboBox.MonospacedFonts)
        if values.get("font_family"):
            self.font_combo.setCurrentFont(QFontDatabase.systemFont(QFontDatabase.FixedFont))
            idx = self.font_combo.findText(values["font_family"])
            if idx >= 0:
                self.font_combo.setCurrentIndex(idx)
        self.font_default = QCheckBox(tr(lang, "pref_default_font"))
        self.font_default.setChecked(not values.get("font_family"))
        self.font_combo.setEnabled(not self.font_default.isChecked())
        self.font_default.toggled.connect(lambda on: self.font_combo.setEnabled(not on))
        self.font_size = QSpinBox()
        self.font_size.setRange(7, 40)
        self.font_size.setValue(values.get("font_size", 12))
        self.tab_width = QSpinBox()
        self.tab_width.setRange(1, 12)
        self.tab_width.setValue(values.get("tab_width", 4))
        self.autosave = QCheckBox(tr(lang, "pref_autosave"))
        self.autosave.setChecked(values.get("autosave", False))
        self.autosave_secs = QSpinBox()
        self.autosave_secs.setRange(5, 600)
        self.autosave_secs.setSuffix(" s")
        self.autosave_secs.setValue(values.get("autosave_secs", 60))
        self.restore = QCheckBox(tr(lang, "pref_restore_session"))
        self.restore.setChecked(values.get("restore_session", True))
        self.lines = QCheckBox(tr(lang, "line_numbers"))
        self.lines.setChecked(values.get("line_numbers", True))
        lay = QFormLayout(self)
        lay.addRow(tr(lang, "pref_font"), self.font_combo)
        lay.addRow("", self.font_default)
        lay.addRow(tr(lang, "pref_font_size"), self.font_size)
        lay.addRow(tr(lang, "pref_tab_width"), self.tab_width)
        lay.addRow("", self.lines)
        lay.addRow(self.autosave, self.autosave_secs)
        lay.addRow("", self.restore)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        lay.addRow(buttons)

    def values(self):
        return dict(
            font_family="" if self.font_default.isChecked() else self.font_combo.currentFont().family(),
            font_size=self.font_size.value(), tab_width=self.tab_width.value(),
            autosave=self.autosave.isChecked(), autosave_secs=self.autosave_secs.value(),
            restore_session=self.restore.isChecked(), line_numbers=self.lines.isChecked())


SHORTCUTS = [
    ("Ctrl+N / O / S", "sc_file"), ("Ctrl+Shift+S", "save_as"), ("Ctrl+W", "close_tab"),
    ("Ctrl+B / I", "sc_bold_italic"), ("Ctrl+K", "link"), ("Ctrl+Shift+K", "delete_line"),
    ("Ctrl+1 … 6", "sc_headings"), ("Ctrl+F / H", "find_replace_title"), ("F3 / Shift+F3", "sc_find_next_prev"),
    ("Ctrl+G", "goto_line"), ("Ctrl+D", "duplicate_line"), ("Alt+↑ / Alt+↓", "sc_move_line"),
    ("Tab / Shift+Tab", "sc_indent"), ("Ctrl+T", "table"), ("Ctrl+Alt+T", "format_table"),
    ("Ctrl+Shift+X", "toggle_task"), ("Ctrl+= / Ctrl+-", "sc_zoom"), ("Ctrl+Alt+1/2/3", "sc_view_modes"),
    ("F9 / F10", "sc_panels"), ("F11", "fullscreen"), ("Ctrl+Shift+D", "toggle_theme"),
]


class ShortcutsDialog(QDialog):
    def __init__(self, parent, lang):
        super().__init__(parent)
        self.setWindowTitle(tr(lang, "shortcuts"))
        self.setWindowIcon(_icon())
        self.resize(520, 560)
        view = QTextBrowser()
        rows = "".join("<tr><td><b>%s</b></td><td>%s</td></tr>" % (k, tr(lang, v)) for k, v in SHORTCUTS)
        view.setHtml('<table cellpadding="5" width="100%%">%s</table><hr><p>%s</p>' % (rows, tr(lang, "help_text")))
        lay = QVBoxLayout(self)
        lay.addWidget(view)
        self.setLayoutDirection(Qt.RightToLeft if lang == "ar" else Qt.LeftToRight)
