"""One open document: editor + live preview in a splitter."""
import os
import uuid

from PyQt5.QtCore import QTimer, Qt
from PyQt5.QtWidgets import QSplitter, QVBoxLayout, QWidget

from editor_widget import CodeEditor
from preview_widget import PreviewWidget
from translations import tr


class DocumentTab(QWidget):
    def __init__(self, window, text="", path=None):
        super().__init__()
        self.window = window
        self.current_file = path
        self.encoding = "utf-8"
        self.eol = "\n"
        self.mtime = None
        self.recovery_id = uuid.uuid4().hex
        self.view_mode = "split"

        self.editor = CodeEditor(theme=window.theme_manager.name)
        self.preview = PreviewWidget()
        self.splitter = QSplitter(Qt.Horizontal)
        self.splitter.addWidget(self.editor)
        self.splitter.addWidget(self.preview)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.setSizes([500, 500])
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.splitter)

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(250)
        self._timer.timeout.connect(self.refresh_preview)

        self.editor.setPlainText(text)
        self.editor.document().setModified(False)
        self.editor.textChanged.connect(self.schedule_preview)
        self.editor.verticalScrollBar().valueChanged.connect(self._sync_scroll)
        self.editor.document().modificationChanged.connect(lambda _m: window.update_tab_title(self))
        self.preview.open_requested.connect(window.file_manager.open_path)

    # --- compatibility with the old API
    @property
    def is_modified(self):
        return self.editor.document().isModified()

    @property
    def base_dir(self):
        return os.path.dirname(self.current_file) if self.current_file else ""

    @property
    def title(self):
        return os.path.basename(self.current_file) if self.current_file else tr(self.window.current_language, "untitled_file")

    # --- preview
    def schedule_preview(self):
        self._timer.start()

    def refresh_preview(self):
        if not self.preview.isVisible() and self.view_mode == "editor":
            self._dirty_preview = True
            return
        self._dirty_preview = False
        w = self.window
        self.preview.set_markdown(self.editor.toPlainText(), self.base_dir, w.theme_manager.name,
                                  w.current_language, w.preview_font_size)
        w.on_preview_rendered(self)

    def _sync_scroll(self, _value):
        if self.window.sync_scroll and self.view_mode == "split":
            self.preview.set_scroll_fraction(self.editor.scroll_fraction())

    def set_view_mode(self, mode):
        self.view_mode = mode
        self.editor.setVisible(mode != "preview")
        self.preview.setVisible(mode != "editor")
        if mode == "split":
            self.splitter.setSizes([500, 500])
        if mode != "editor":
            self.refresh_preview()
        if mode == "preview":
            self.preview.setFocus()
        else:
            self.editor.setFocus()
