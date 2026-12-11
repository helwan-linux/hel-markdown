"""Light / dark theme handling (Qt palette + stylesheet + editor + preview)."""
from PyQt5.QtGui import QColor, QPalette
from PyQt5.QtWidgets import QApplication

from translations import tr

_DARK = dict(window="#25272b", base="#1e1f22", alt="#2a2d31", text="#e6e6e6", button="#2f3237",
             highlight="#2f6fd0", link="#79b8ff", disabled="#7b828c", tooltip="#34373d")

_QSS_COMMON = """
QToolBar { spacing: 2px; padding: 3px; border: none; }
QToolButton { padding: 4px 6px; border-radius: 5px; }
QTabBar::tab { padding: 6px 12px; }
QTabBar::tab:selected { font-weight: 600; }
QStatusBar QLabel { padding: 0 8px; }
QDockWidget::title { padding: 5px 8px; }
QTreeWidget, QTreeView { border: none; }
"""

_QSS_DARK = _QSS_COMMON + """
QToolTip { color: #e6e6e6; background-color: #34373d; border: 1px solid #4b5360; }
QToolButton:hover { background-color: #3a3e45; }
QToolButton:pressed, QToolButton:checked { background-color: #454a52; }
QTabBar::tab { background: #2a2d31; border: 1px solid #3d444d; border-bottom: none; }
QTabBar::tab:selected { background: #1e1f22; }
QTabBar::tab:hover:!selected { background: #34373d; }
QDockWidget::title { background: #2a2d31; }
QSplitter::handle { background: #3d444d; }
"""

_QSS_LIGHT = _QSS_COMMON + """
QToolButton:hover { background-color: #e6eaf0; }
QToolButton:pressed, QToolButton:checked { background-color: #d5dbe5; }
QTabBar::tab { background: #eceff3; border: 1px solid #d1d9e0; border-bottom: none; }
QTabBar::tab:selected { background: #ffffff; }
QTabBar::tab:hover:!selected { background: #e2e7ee; }
QDockWidget::title { background: #eef1f5; }
QSplitter::handle { background: #d1d9e0; }
"""


def _dark_palette():
    d = _DARK
    p = QPalette()
    p.setColor(QPalette.Window, QColor(d["window"]))
    p.setColor(QPalette.WindowText, QColor(d["text"]))
    p.setColor(QPalette.Base, QColor(d["base"]))
    p.setColor(QPalette.AlternateBase, QColor(d["alt"]))
    p.setColor(QPalette.Text, QColor(d["text"]))
    p.setColor(QPalette.Button, QColor(d["button"]))
    p.setColor(QPalette.ButtonText, QColor(d["text"]))
    p.setColor(QPalette.BrightText, QColor("#ff6b6b"))
    p.setColor(QPalette.ToolTipBase, QColor(d["tooltip"]))
    p.setColor(QPalette.ToolTipText, QColor(d["text"]))
    p.setColor(QPalette.Highlight, QColor(d["highlight"]))
    p.setColor(QPalette.HighlightedText, QColor("#ffffff"))
    p.setColor(QPalette.Link, QColor(d["link"]))
    p.setColor(QPalette.PlaceholderText, QColor(d["disabled"]))
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        p.setColor(QPalette.Disabled, role, QColor(d["disabled"]))
    return p


class ThemeManager:
    def __init__(self, parent):
        self.parent = parent
        self.name = "light"

    @property
    def is_dark_theme(self):
        return self.name == "dark"

    @property
    def foreground(self):
        return "#e6e6e6" if self.is_dark_theme else "#2b2f36"

    def apply(self, name, announce=True):
        app = QApplication.instance()
        self.name = "dark" if name == "dark" else "light"
        app.setStyle("Fusion")
        if self.is_dark_theme:
            app.setPalette(_dark_palette())
            app.setStyleSheet(_QSS_DARK)
        else:
            app.setPalette(app.style().standardPalette())
            app.setStyleSheet(_QSS_LIGHT)
        w = self.parent
        for tab in w.all_tabs():
            tab.editor.apply_theme(self.name)
        if hasattr(w, "rebuild_toolbar"):
            w.rebuild_toolbar()
        w.refresh_all_previews()
        if announce:
            w.statusBar().showMessage(tr(w.current_language, "dark_theme" if self.is_dark_theme else "light_theme"), 3000)

    def toggle_theme(self):
        self.apply("light" if self.is_dark_theme else "dark")

    def light_theme(self):
        self.apply("light")

    def dark_theme(self):
        self.apply("dark")
