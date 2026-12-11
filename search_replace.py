"""Find & Replace with match-case, whole-word and regular-expression support."""
from PyQt5.QtCore import QRegularExpression
from PyQt5.QtGui import QTextCursor, QTextDocument
from PyQt5.QtWidgets import QMessageBox

from dialogs import FindReplaceDialog
from translations import tr


def _expand(template, match):
    """Expand \\1 / $1 / \\n / \\t / \\\\ in a regex replacement template."""
    out, i = [], 0
    while i < len(template):
        ch = template[i]
        if ch in "\\$" and i + 1 < len(template):
            nxt = template[i + 1]
            if nxt.isdigit():
                out.append(match.captured(int(nxt)))
                i += 2
                continue
            if ch == "\\":
                mapping = {"n": "\n", "t": "\t", "\\": "\\"}
                if nxt in mapping:
                    out.append(mapping[nxt])
                    i += 2
                    continue
        out.append(ch)
        i += 1
    return "".join(out)


class SearchReplace:
    def __init__(self, parent):
        self.parent = parent
        self.find_replace_dialog = None

    # ---- dialog
    def show_find_replace_dialog(self):
        ed = self.parent.get_current_editor()
        if not ed:
            QMessageBox.warning(self.parent, tr(self.parent.current_language, "error"),
                                tr(self.parent.current_language, "no_editor_open"))
            return
        d = self.find_replace_dialog
        if d is None:
            d = self.find_replace_dialog = FindReplaceDialog(self.parent, self.parent.current_language)
            d.find_next.connect(self.find_next)
            d.find_prev.connect(self.find_previous)
            d.replace_one.connect(self.replace_text)
            d.replace_all.connect(self.replace_all)
            d.options_changed.connect(self.refresh)
            d.finished.connect(self._on_closed)
        else:
            d.update_language(self.parent.current_language)
        sel = ed.textCursor().selectedText()
        if sel and "\u2029" not in sel:
            d.find_input.setText(sel)
        d.show()
        d.raise_()
        d.activateWindow()
        d.find_input.setFocus()
        d.find_input.selectAll()
        self.refresh()

    def _on_closed(self, *_):
        ed = self.parent.get_current_editor()
        if ed:
            ed.clear_find_matches()

    # ---- helpers
    def _regex(self, quiet=False):
        d = self.find_replace_dialog
        if not d:
            return None
        o = d.options()
        if not o["text"]:
            d.set_status("")
            return None
        pat = o["text"] if o["regex"] else QRegularExpression.escape(o["text"])
        if o["word"]:
            pat = r"(?<![\w])(?:%s)(?![\w])" % pat
        opts = QRegularExpression.UseUnicodePropertiesOption
        if not o["case"]:
            opts |= QRegularExpression.CaseInsensitiveOption
        if o["regex"]:
            opts |= QRegularExpression.MultilineOption
        rx = QRegularExpression(pat, opts)
        if not rx.isValid():
            d.set_status(tr(self.parent.current_language, "invalid_regex") + ": " + rx.errorString(), True)
            return None
        if rx.match("").hasMatch():
            d.set_status(tr(self.parent.current_language, "regex_matches_empty"), True)
            return None
        return rx

    def _all_matches(self, rx, text):
        out, it = [], rx.globalMatch(text)
        while it.hasNext():
            m = it.next()
            out.append((m.capturedStart(), m.capturedLength(), m))
            if len(out) >= 20000:
                break
        return out

    def refresh(self):
        ed = self.parent.get_current_editor()
        d = self.find_replace_dialog
        if not ed or not d:
            return
        rx = self._regex()
        if rx is None:
            ed.clear_find_matches()
            return
        matches = self._all_matches(rx, ed.toPlainText())
        cur = ed.textCursor()
        current = next((i for i, (s, l, _) in enumerate(matches)
                        if cur.hasSelection() and s == cur.selectionStart() and l == cur.selectionEnd() - cur.selectionStart()), None)
        ed.set_find_matches([(s, l) for s, l, _ in matches], current)
        L = self.parent.current_language
        if not matches:
            d.set_status(tr(L, "no_match_found", d.find_input.text()), True)
        elif current is not None:
            d.set_status(tr(L, "match_of", current + 1, len(matches)))
        else:
            d.set_status(tr(L, "matches_count", len(matches)))

    # ---- navigation
    def _find(self, forward):
        ed = self.parent.get_current_editor()
        rx = self._regex()
        if not ed or rx is None:
            return False
        doc = ed.document()
        flags = QTextDocument.FindFlags() if forward else QTextDocument.FindBackward
        found = doc.find(rx, ed.textCursor(), flags)
        wrapped = False
        if found.isNull():
            start = QTextCursor(doc)
            start.movePosition(QTextCursor.Start if forward else QTextCursor.End)
            found = doc.find(rx, start, flags)
            wrapped = True
        if found.isNull():
            self.refresh()
            return False
        ed.setTextCursor(found)
        ed.ensureCursorVisible()
        self.refresh()
        if wrapped:
            self.parent.statusBar().showMessage(tr(self.parent.current_language, "search_wrapped"), 2500)
        return True

    def find_next(self):
        self._find(True)

    def find_previous(self):
        self._find(False)

    def find_next_shortcut(self, forward=True):
        if self.find_replace_dialog is None or not self.find_replace_dialog.find_input.text():
            self.show_find_replace_dialog()
            return
        self._find(forward)

    # ---- replace
    def replace_text(self):
        ed = self.parent.get_current_editor()
        rx = self._regex()
        d = self.find_replace_dialog
        if not ed or rx is None:
            return
        o = d.options()
        cur = ed.textCursor()
        if cur.hasSelection():
            sel = cur.selectedText().replace("\u2029", "\n")
            m = rx.match(sel)
            if m.hasMatch() and m.capturedStart() == 0 and m.capturedLength() == len(sel):
                rep = _expand(o["replace"], m) if o["regex"] else o["replace"]
                cur.beginEditBlock()
                cur.insertText(rep)
                cur.endEditBlock()
                ed.setTextCursor(cur)
        self._find(True)

    def replace_all(self):
        ed = self.parent.get_current_editor()
        rx = self._regex()
        d = self.find_replace_dialog
        if not ed or rx is None:
            return
        o = d.options()
        matches = self._all_matches(rx, ed.toPlainText())
        if not matches:
            self.refresh()
            return
        cur = QTextCursor(ed.document())
        cur.beginEditBlock()
        for start, length, m in reversed(matches):
            cur.setPosition(start)
            cur.setPosition(start + length, QTextCursor.KeepAnchor)
            cur.insertText(_expand(o["replace"], m) if o["regex"] else o["replace"])
        cur.endEditBlock()
        self.parent.statusBar().showMessage(tr(self.parent.current_language, "replace_all_message", len(matches)), 4000)
        self.refresh()
