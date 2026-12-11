"""File handling: open/save (atomic), encodings, recent files, session, crash recovery,
external-change detection and autosave."""
import codecs
import json
import os
import re
import shutil
import time

from PyQt5.QtCore import QFileSystemWatcher, QTimer
from PyQt5.QtWidgets import QFileDialog, QMessageBox

from translations import tr

MD_FILTER = "Markdown (*.md *.markdown *.mdown *.mkd);;Text (*.txt);;All files (*)"
MAX_RECENT = 12


def decode_bytes(raw):
    """Decode file bytes. Returns (text, encoding)."""
    if raw.startswith(codecs.BOM_UTF8):
        return raw[3:].decode("utf-8", "replace"), "utf-8-sig"
    if raw.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return raw.decode("utf-16", "replace"), "utf-16"
    try:
        return raw.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        pass
    a1256, a1252 = raw.decode("cp1256", "replace"), raw.decode("cp1252", "replace")
    arabic = len(re.findall(r"[\u0600-\u06ff]", a1256))
    non_ascii = sum(1 for b in raw if b > 127)
    if non_ascii and arabic / non_ascii > 0.5:
        return a1256, "cp1256"
    return a1252, "cp1252"


def recovery_dir():
    base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    d = os.path.join(base, "hel-markdown", "recovery")
    os.makedirs(d, exist_ok=True)
    return d


class FileManager:
    def __init__(self, parent):
        self.parent = parent
        self.watcher = QFileSystemWatcher(parent)
        self.watcher.fileChanged.connect(self._on_file_changed)
        self._asking = set()
        self.autosave_timer = QTimer(parent)
        self.autosave_timer.timeout.connect(self.autosave_all)
        self.recovery_timer = QTimer(parent)
        self.recovery_timer.setInterval(15000)
        self.recovery_timer.timeout.connect(self.write_recovery)
        self.recovery_timer.start()

    @property
    def L(self):
        return self.parent.current_language

    # ---- new / open
    def new_file(self):
        tab = self.parent.add_new_tab()
        self.parent.statusBar().showMessage(tr(self.L, "file_new_message"), 3000)
        return tab

    def open_file(self):
        start = self.parent.settings.value("last_dir", "", str)
        paths, _ = QFileDialog.getOpenFileNames(self.parent, tr(self.L, "open"), start, MD_FILTER)
        for p in paths:
            self.open_path(p)

    def find_tab(self, path):
        real = os.path.realpath(path)
        for t in self.parent.all_tabs():
            if t.current_file and os.path.realpath(t.current_file) == real:
                return t
        return None

    def open_path(self, path):
        path = os.path.abspath(path)
        existing = self.find_tab(path)
        if existing:
            self.parent.tab_widget.setCurrentWidget(existing)
            return existing
        if not os.path.isfile(path):
            QMessageBox.warning(self.parent, tr(self.L, "error"), tr(self.L, "file_not_found", path))
            return None
        try:
            with open(path, "rb") as f:
                raw = f.read()
        except OSError as e:
            QMessageBox.critical(self.parent, tr(self.L, "error"), tr(self.L, "open_failed", e))
            return None
        text, enc = decode_bytes(raw)
        eol = "\r\n" if text.count("\r\n") > text.count("\n") / 2 and "\r\n" in text else "\n"
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        # reuse the empty "Untitled" tab instead of leaving it behind
        old = None
        if self.parent.tab_widget.count() == 1:
            t0 = self.parent.tab_widget.widget(0)
            if not t0.current_file and not t0.is_modified and not t0.editor.toPlainText():
                old = t0
        tab = self.parent.add_new_tab(text, path)
        tab.encoding, tab.eol = enc, eol
        tab.mtime = self._mtime(path)
        if old is not None:
            self.parent.tab_widget.removeTab(self.parent.tab_widget.indexOf(old))
            old.deleteLater()
        self.watch(path)
        self.add_recent(path)
        self.parent.settings.setValue("last_dir", os.path.dirname(path))
        self.parent.statusBar().showMessage(tr(self.L, "file_opened"), 3000)
        return tab

    # kept for backwards compatibility
    def load_file(self, path, editor=None):
        return self.open_path(path)

    # ---- save
    def save_file(self, tab=None):
        tab = tab or self.parent.get_current_tab()
        if not tab:
            return False
        if not tab.current_file:
            return self.save_file_as(tab)
        return self.save_to_path(tab, tab.current_file)

    def save_file_as(self, tab=None):
        tab = tab or self.parent.get_current_tab()
        if not tab:
            return False
        start = tab.current_file or os.path.join(self.parent.settings.value("last_dir", "", str), tab.title + ("" if "." in tab.title else ".md"))
        path, _ = QFileDialog.getSaveFileName(self.parent, tr(self.L, "save_as"), start, MD_FILTER)
        if not path:
            return False
        if not os.path.splitext(path)[1]:
            path += ".md"
        if tab.current_file:
            self.unwatch(tab.current_file)
        ok = self.save_to_path(tab, path)
        if ok:
            tab.current_file = path
            self.parent.update_tab_title(tab)
            self.parent.on_current_tab_changed()
            self.add_recent(path)
            self.parent.settings.setValue("last_dir", os.path.dirname(path))
            tab.refresh_preview()
        return ok

    def save_to_path(self, tab, path):
        text = tab.editor.toPlainText()
        if tab.eol == "\r\n":
            text = text.replace("\n", "\r\n")
        enc = tab.encoding
        try:
            data = text.encode(enc if enc != "utf-16" else "utf-16")
        except (UnicodeEncodeError, LookupError):
            data, tab.encoding = text.encode("utf-8"), "utf-8"
        tmp = path + ".hel-tmp"
        try:
            with open(tmp, "wb") as f:
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
            if os.path.exists(path):
                try:
                    shutil.copymode(path, tmp)
                except OSError:
                    pass
            os.replace(tmp, path)
        except OSError as e:
            try:
                os.remove(tmp)
            except OSError:
                pass
            QMessageBox.critical(self.parent, tr(self.L, "error"), tr(self.L, "save_failed", e))
            return False
        tab.mtime = self._mtime(path)
        tab.editor.document().setModified(False)
        self.watch(path)
        self._drop_recovery(tab)
        self.parent.statusBar().showMessage(tr(self.L, "file_saved"), 3000)
        return True

    def save_all(self):
        for t in self.parent.all_tabs():
            if t.is_modified:
                if not self.save_file(t):
                    break

    def autosave_all(self):
        for t in self.parent.all_tabs():
            if t.current_file and t.is_modified:
                self.save_to_path(t, t.current_file)

    def set_autosave(self, on, secs):
        if on:
            self.autosave_timer.start(max(5, secs) * 1000)
        else:
            self.autosave_timer.stop()

    def reload_file(self, tab=None, ask=True):
        tab = tab or self.parent.get_current_tab()
        if not tab or not tab.current_file:
            return
        if ask and tab.is_modified:
            r = QMessageBox.question(self.parent, tr(self.L, "reload"), tr(self.L, "reload_confirm"))
            if r != QMessageBox.Yes:
                return
        try:
            with open(tab.current_file, "rb") as f:
                raw = f.read()
        except OSError as e:
            QMessageBox.critical(self.parent, tr(self.L, "error"), tr(self.L, "open_failed", e))
            return
        text, enc = decode_bytes(raw)
        tab.eol = "\r\n" if "\r\n" in text else "\n"
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        tab.encoding = enc
        ed = tab.editor
        cur_pos, scroll = ed.textCursor().position(), ed.verticalScrollBar().value()
        ed.setPlainText(text)
        c = ed.textCursor()
        c.setPosition(min(cur_pos, len(text)))
        ed.setTextCursor(c)
        ed.verticalScrollBar().setValue(scroll)
        ed.document().setModified(False)
        tab.mtime = self._mtime(tab.current_file)
        self.watch(tab.current_file)

    # ---- closing
    def maybe_save(self, tab):
        """True if it's OK to discard/close `tab`."""
        if not tab.is_modified:
            return True
        self.parent.tab_widget.setCurrentWidget(tab)
        r = QMessageBox.question(
            self.parent, tr(self.L, "save_changes_title"), tr(self.L, "save_changes_message", tab.title),
            QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel, QMessageBox.Save)
        if r == QMessageBox.Save:
            return self.save_file(tab)
        return r == QMessageBox.Discard

    def close_tab(self, index):
        tab = self.parent.tab_widget.widget(index)
        if tab is None or not self.maybe_save(tab):
            return False
        if tab.current_file:
            self.unwatch(tab.current_file)
        self._drop_recovery(tab)
        self.parent.tab_widget.removeTab(index)
        tab.deleteLater()
        if self.parent.tab_widget.count() == 0:
            self.new_file()
        return True

    def close_others(self, keep):
        for t in [t for t in self.parent.all_tabs() if t is not keep]:
            if not self.close_tab(self.parent.tab_widget.indexOf(t)):
                break

    def closeEvent(self, event):
        for t in self.parent.all_tabs():
            if not self.maybe_save(t):
                event.ignore()
                return
        self.save_session()
        for t in self.parent.all_tabs():
            self._drop_recovery(t)
        event.accept()

    # ---- recent files / session
    def recent_files(self):
        v = self.parent.settings.value("recent", [], list)
        return [p for p in (v or []) if isinstance(p, str)]

    def add_recent(self, path):
        r = [p for p in self.recent_files() if p != path]
        r.insert(0, path)
        self.parent.settings.setValue("recent", r[:MAX_RECENT])
        self.parent.rebuild_recent_menu()

    def clear_recent(self):
        self.parent.settings.setValue("recent", [])
        self.parent.rebuild_recent_menu()

    def save_session(self):
        paths = [t.current_file for t in self.parent.all_tabs() if t.current_file]
        cur = self.parent.get_current_tab()
        self.parent.settings.setValue("session_files", paths)
        self.parent.settings.setValue("session_current", cur.current_file if cur and cur.current_file else "")

    def restore_session(self):
        paths = [p for p in self.parent.settings.value("session_files", [], list) or [] if os.path.isfile(p)]
        for p in paths:
            self.open_path(p)
        cur = self.parent.settings.value("session_current", "", str)
        if cur and self.find_tab(cur):
            self.parent.tab_widget.setCurrentWidget(self.find_tab(cur))
        return bool(paths)

    # ---- crash recovery
    def write_recovery(self):
        for t in self.parent.all_tabs():
            if t.is_modified:
                data = dict(id=t.recovery_id, path=t.current_file, text=t.editor.toPlainText(),
                            time=time.time(), encoding=t.encoding, eol=t.eol)
                try:
                    p = os.path.join(recovery_dir(), t.recovery_id + ".json")
                    with open(p + ".tmp", "w", encoding="utf-8") as f:
                        json.dump(data, f)
                    os.replace(p + ".tmp", p)
                except OSError:
                    pass
            else:
                self._drop_recovery(t)

    def _drop_recovery(self, tab):
        try:
            os.remove(os.path.join(recovery_dir(), tab.recovery_id + ".json"))
        except OSError:
            pass

    def pending_recovery(self):
        out = []
        try:
            names = os.listdir(recovery_dir())
        except OSError:
            return out
        for n in names:
            if not n.endswith(".json"):
                continue
            try:
                with open(os.path.join(recovery_dir(), n), encoding="utf-8") as f:
                    d = json.load(f)
                if d.get("text", "").strip():
                    out.append(d)
            except (OSError, ValueError):
                continue
        return out

    def restore_recovery(self, items):
        for d in items:
            tab = self.parent.add_new_tab(d["text"], d.get("path"))
            tab.encoding, tab.eol = d.get("encoding", "utf-8"), d.get("eol", "\n")
            tab.editor.document().setModified(True)
            tab.recovery_id = d["id"]
            self.parent.update_tab_title(tab)

    def discard_recovery(self, items):
        for d in items:
            try:
                os.remove(os.path.join(recovery_dir(), d["id"] + ".json"))
            except OSError:
                pass

    # ---- external changes
    @staticmethod
    def _mtime(path):
        try:
            return os.stat(path).st_mtime_ns
        except OSError:
            return None

    def watch(self, path):
        if path and os.path.exists(path) and path not in self.watcher.files():
            self.watcher.addPath(path)

    def unwatch(self, path):
        if path in self.watcher.files():
            self.watcher.removePath(path)

    def _on_file_changed(self, path):
        tab = self.find_tab(path)
        QTimer.singleShot(150, lambda: self.watch(path))  # editors that replace files drop the watch
        if tab is None or path in self._asking:
            return
        new = self._mtime(path)
        if new is None or new == tab.mtime:
            return
        tab.mtime = new
        if not tab.is_modified:
            self.reload_file(tab, ask=False)
            self.parent.statusBar().showMessage(tr(self.L, "file_reloaded_external", tab.title), 4000)
            return
        self._asking.add(path)
        try:
            r = QMessageBox.question(self.parent, tr(self.L, "file_changed_title"),
                                     tr(self.L, "file_changed_message", tab.title))
            if r == QMessageBox.Yes:
                self.reload_file(tab, ask=False)
        finally:
            self._asking.discard(path)
