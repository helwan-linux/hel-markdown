"""Source editor widget: line numbers, Markdown syntax highlighting, smart editing."""
import re

from PyQt5.QtCore import Qt, QRect, QSize, pyqtSignal
from PyQt5.QtGui import (QColor, QFont, QFontDatabase, QImage, QPainter, QSyntaxHighlighter,
                         QTextCharFormat, QTextCursor, QTextFormat)
from PyQt5.QtWidgets import QPlainTextEdit, QTextEdit, QWidget

SYNTAX = {
    "light": dict(bg="#ffffff", fg="#1f2328", gutter_bg="#f6f8fa", gutter_fg="#8c959f", gutter_cur="#1f2328",
                  line="#f3f6fb", sel="#b6d6ff", heading="#0550ae", marker="#cf222e", emph="#8250df",
                  bold="#953800", code="#116329", code_bg="#eef1f4", link="#0969da", quote="#59636e",
                  hr="#8c959f", html="#6639ba", math="#0a7ea4", find="#ffe97a", find_cur="#ffb347"),
    "dark": dict(bg="#1e1f22", fg="#dcdcdc", gutter_bg="#25272b", gutter_fg="#6b727c", gutter_cur="#e6e6e6",
                 line="#26282c", sel="#2f5b8f", heading="#79c0ff", marker="#ff7b72", emph="#d2a8ff",
                 bold="#ffa657", code="#a5d6a7", code_bg="#2b2d31", link="#58a6ff", quote="#9da7b3",
                 hr="#6b727c", html="#d2a8ff", math="#7ee0f2", find="#5e5100", find_cur="#9a6a00"),
}

_PREFERRED_MONO = ["JetBrains Mono", "Fira Code", "Source Code Pro", "Cascadia Code", "Noto Sans Mono",
                   "DejaVu Sans Mono", "Liberation Mono", "Consolas", "Menlo", "Courier New"]


def best_mono_font(size=12, family=None):
    fams = set(QFontDatabase().families())
    chosen = family if family and family in fams else next((f for f in _PREFERRED_MONO if f in fams), None)
    font = QFont(chosen) if chosen else QFontDatabase.systemFont(QFontDatabase.FixedFont)
    font.setStyleHint(QFont.Monospace)
    font.setPointSize(size)
    return font


# --------------------------------------------------------------------------- #
# Syntax highlighting
# --------------------------------------------------------------------------- #
class MarkdownHighlighter(QSyntaxHighlighter):
    S_NORMAL, S_FENCE_BT, S_FENCE_TL, S_MATH = 0, 1, 2, 3

    def __init__(self, document, theme="light"):
        super().__init__(document)
        self.set_theme(theme, rehighlight=False)

    def set_theme(self, theme, rehighlight=True):
        c = SYNTAX.get(theme, SYNTAX["light"])
        self.c = c

        def fmt(color=None, bold=False, italic=False, bg=None, strike=False, size=None):
            f = QTextCharFormat()
            if color:
                f.setForeground(QColor(color))
            if bg:
                f.setBackground(QColor(bg))
            if bold:
                f.setFontWeight(QFont.Bold)
            f.setFontItalic(italic)
            f.setFontStrikeOut(strike)
            if size:
                f.setFontPointSize(size)
            return f

        self.f = dict(
            heading=fmt(c["heading"], bold=True), marker=fmt(c["marker"], bold=True),
            bold=fmt(c["bold"], bold=True), italic=fmt(c["emph"], italic=True),
            strike=fmt(c["quote"], strike=True), mark=fmt(None, bg=c["find"]),
            code=fmt(c["code"], bg=c["code_bg"]), link=fmt(c["link"]), quote=fmt(c["quote"], italic=True),
            hr=fmt(c["hr"]), html=fmt(c["html"]), math=fmt(c["math"]), fence=fmt(c["code"], bg=c["code_bg"]),
            pipe=fmt(c["marker"]),
        )
        self.rules = [
            (re.compile(r"^\s*(?:[-*+]|\d+[.)])\s"), "marker", 0),
            (re.compile(r"\[[ xX]\]"), "marker", 0),
            (re.compile(r"(?<![*\w])(\*|_)(?=\S)(.+?)(?<=\S)\1(?![*\w])"), "italic", 0),
            (re.compile(r"(\*\*|__)(?=\S)(.+?)(?<=\S)\1"), "bold", 0),
            (re.compile(r"~~(?=\S).+?(?<=\S)~~"), "strike", 0),
            (re.compile(r"==(?=\S).+?(?<=\S)=="), "mark", 0),
            (re.compile(r"\[\^[^\]]+\]"), "link", 0),
            (re.compile(r"!?\[[^\]]*\]\([^)]*\)"), "link", 0),
            (re.compile(r"<https?://[^>]+>|https?://[^\s)>\]]+"), "link", 0),
            (re.compile(r"</?[A-Za-z][^>\n]*>"), "html", 0),
            (re.compile(r"(?<![\\$\w])\$(?![\s$])[^$\n]+?(?<![\s\\$])\$(?!\d)"), "math", 0),
            (re.compile(r"(`+)(?:.+?)\1"), "code", 0),
            (re.compile(r"\|"), "pipe", 0),
        ]
        if rehighlight:
            self.rehighlight()

    def _spans(self, regex, text, astral):
        for m in regex.finditer(text):
            s, e = m.start(), m.end()
            if astral:
                s += sum(1 for ch in text[:s] if ord(ch) > 0xFFFF)
                e += sum(1 for ch in text[:m.end()] if ord(ch) > 0xFFFF)
            yield s, e - s, m

    def highlightBlock(self, text):
        prev = self.previousBlockState()
        if prev < 0:
            prev = 0
        stripped = text.strip()
        astral = any(ord(ch) > 0xFFFF for ch in text)

        if prev in (self.S_FENCE_BT, self.S_FENCE_TL):
            self.setFormat(0, len(text), self.f["fence"])
            ch = "`" if prev == self.S_FENCE_BT else "~"
            if stripped.startswith(ch * 3) and set(stripped) == {ch}:
                self.setCurrentBlockState(self.S_NORMAL)
            else:
                self.setCurrentBlockState(prev)
            return
        if prev == self.S_MATH:
            self.setFormat(0, len(text), self.f["math"])
            self.setCurrentBlockState(self.S_NORMAL if "$$" in text else self.S_MATH)
            return
        if stripped.startswith("```") or stripped.startswith("~~~"):
            self.setFormat(0, len(text), self.f["fence"])
            self.setCurrentBlockState(self.S_FENCE_BT if stripped.startswith("`") else self.S_FENCE_TL)
            return
        if stripped.startswith("$$"):
            self.setFormat(0, len(text), self.f["math"])
            closes = len(stripped) > 2 and stripped.endswith("$$")
            self.setCurrentBlockState(self.S_NORMAL if closes else self.S_MATH)
            return
        self.setCurrentBlockState(self.S_NORMAL)

        m = re.match(r"^\s{0,3}(#{1,6})\s", text)
        if m:
            self.setFormat(0, len(text), self.f["heading"])
            self.setFormat(m.start(1), len(m.group(1)), self.f["marker"])
        if re.match(r"^\s*([-*_])(\s*\1){2,}\s*$", text) or re.match(r"^\s*-{3,}\s*$", text):
            self.setFormat(0, len(text), self.f["hr"])
            return
        qm = re.match(r"^\s*(>+\s?)+", text)
        if qm:
            self.setFormat(0, len(text), self.f["quote"])
            self.setFormat(0, qm.end(), self.f["marker"])
        for regex, name, _ in self.rules:
            if m and name in ("marker",) and regex.pattern.startswith("^"):
                continue
            for start, length, _m in self._spans(regex, text, astral):
                self.setFormat(start, length, self.f[name])


# --------------------------------------------------------------------------- #
# Editor
# --------------------------------------------------------------------------- #
class _LineNumberArea(QWidget):
    def __init__(self, editor):
        super().__init__(editor)
        self.editor = editor

    def sizeHint(self):
        return QSize(self.editor.line_number_width(), 0)

    def paintEvent(self, event):
        self.editor.paint_line_numbers(event)


LIST_RE = re.compile(r"^(\s*)(?:([-*+])|(\d+)([.)]))\s+(\[[ xX]\]\s+)?")
QUOTE_RE = re.compile(r"^(\s*(?:>\s?)+)")
URL_RE = re.compile(r"^(https?://|ftp://|mailto:|www\.)\S+$", re.I)
PAIRS = {"(": ")", "[": "]", "{": "}", '"': '"', "`": "`"}
WRAPPERS = {"*": "*", "_": "_", "~": "~", "`": "`", "(": ")", "[": "]", "{": "}", '"': '"', "<": ">"}


class CodeEditor(QPlainTextEdit):
    paste_image = pyqtSignal(QImage)
    files_dropped = pyqtSignal(list)
    zoom_requested = pyqtSignal(int)

    def __init__(self, parent=None, theme="light"):
        super().__init__(parent)
        self.theme = theme
        self.tab_width = 4
        self.show_line_numbers = True
        self.setLayoutDirection(Qt.LeftToRight)
        self.setAcceptDrops(True)
        self.setFrameShape(QPlainTextEdit.NoFrame)
        self.setUndoRedoEnabled(True)
        self.setLineWrapMode(QPlainTextEdit.WidgetWidth)
        self.setCursorWidth(2)
        self.set_text_direction("auto")

        self._find_sel = []
        self._current_sel = None
        self._line_area = _LineNumberArea(self)
        self.highlighter = MarkdownHighlighter(self.document(), theme)

        self.blockCountChanged.connect(self._update_gutter_width)
        self.updateRequest.connect(self._update_gutter)
        self.cursorPositionChanged.connect(self._refresh_extra)
        self.selectionChanged.connect(self._refresh_extra)
        self._update_gutter_width()
        self.apply_theme(theme)

    # ---- configuration
    def apply_theme(self, theme):
        self.theme = theme
        c = SYNTAX.get(theme, SYNTAX["light"])
        self.setStyleSheet(
            "QPlainTextEdit {background:%s; color:%s; selection-background-color:%s; selection-color:%s;}"
            % (c["bg"], c["fg"], c["sel"], c["fg"]))
        self.highlighter.set_theme(theme)
        self._line_area.update()
        self._refresh_extra()

    def set_editor_font(self, size, family=None):
        f = best_mono_font(size, family)
        self.setFont(f)
        self.set_tab_width(self.tab_width)
        self._update_gutter_width()

    def set_tab_width(self, n):
        self.tab_width = max(1, int(n))
        self.setTabStopDistance(self.fontMetrics().horizontalAdvance(" ") * self.tab_width)

    def set_text_direction(self, mode):
        self.direction_mode = mode
        opt = self.document().defaultTextOption()
        opt.setTextDirection({"ltr": Qt.LeftToRight, "rtl": Qt.RightToLeft}.get(mode, Qt.LayoutDirectionAuto))
        self.document().setDefaultTextOption(opt)
        self.viewport().update()

    def set_wrap(self, on):
        self.setLineWrapMode(QPlainTextEdit.WidgetWidth if on else QPlainTextEdit.NoWrap)

    def set_line_numbers(self, on):
        self.show_line_numbers = on
        self._update_gutter_width()
        self._line_area.setVisible(on)

    # ---- line numbers
    def line_number_width(self):
        if not self.show_line_numbers:
            return 0
        digits = max(2, len(str(max(1, self.blockCount()))))
        return 16 + self.fontMetrics().horizontalAdvance("9") * digits

    def _update_gutter_width(self, *_):
        self.setViewportMargins(self.line_number_width(), 0, 0, 0)

    def _update_gutter(self, rect, dy):
        if dy:
            self._line_area.scroll(0, dy)
        else:
            self._line_area.update(0, rect.y(), self._line_area.width(), rect.height())
        if rect.contains(self.viewport().rect()):
            self._update_gutter_width()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        cr = self.contentsRect()
        self._line_area.setGeometry(QRect(cr.left(), cr.top(), self.line_number_width(), cr.height()))

    def paint_line_numbers(self, event):
        c = SYNTAX.get(self.theme, SYNTAX["light"])
        p = QPainter(self._line_area)
        p.fillRect(event.rect(), QColor(c["gutter_bg"]))
        block = self.firstVisibleBlock()
        num = block.blockNumber()
        top = int(self.blockBoundingGeometry(block).translated(self.contentOffset()).top())
        bottom = top + int(self.blockBoundingRect(block).height())
        cur = self.textCursor().blockNumber()
        h = self.fontMetrics().height()
        while block.isValid() and top <= event.rect().bottom():
            if block.isVisible() and bottom >= event.rect().top():
                p.setPen(QColor(c["gutter_cur"] if num == cur else c["gutter_fg"]))
                p.drawText(0, top, self._line_area.width() - 8, h, Qt.AlignRight | Qt.AlignVCenter, str(num + 1))
            block = block.next()
            top = bottom
            bottom = top + int(self.blockBoundingRect(block).height())
            num += 1

    # ---- extra selections (current line + search results)
    def set_find_matches(self, matches, current=None):
        c = SYNTAX.get(self.theme, SYNTAX["light"])
        self._find_sel = []
        for i, (start, length) in enumerate(matches[:3000]):
            sel = QTextEdit.ExtraSelection()
            sel.format.setBackground(QColor(c["find_cur"] if i == current else c["find"]))
            cur = QTextCursor(self.document())
            cur.setPosition(start)
            cur.setPosition(start + length, QTextCursor.KeepAnchor)
            sel.cursor = cur
            self._find_sel.append(sel)
        self._refresh_extra()

    def clear_find_matches(self):
        self._find_sel = []
        self._refresh_extra()

    def _refresh_extra(self):
        c = SYNTAX.get(self.theme, SYNTAX["light"])
        sels = []
        if not self.isReadOnly() and not self.textCursor().hasSelection():
            s = QTextEdit.ExtraSelection()
            s.format.setBackground(QColor(c["line"]))
            s.format.setProperty(QTextFormat.FullWidthSelection, True)
            s.cursor = self.textCursor()
            s.cursor.clearSelection()
            sels.append(s)
        sels.extend(self._find_sel)
        self.setExtraSelections(sels)
        self._line_area.update()

    # ---- helpers
    def selected_text(self):
        return self.textCursor().selectedText().replace("\u2029", "\n")

    def scroll_fraction(self):
        sb = self.verticalScrollBar()
        return sb.value() / sb.maximum() if sb.maximum() > 0 else 0.0

    def goto_line(self, line, center=True):
        block = self.document().findBlockByNumber(max(0, line - 1))
        if not block.isValid():
            block = self.document().lastBlock()
        cur = QTextCursor(block)
        self.setTextCursor(cur)
        if center:
            self.centerCursor()
        self.setFocus()

    # ---- key handling
    def keyPressEvent(self, e):
        key, mods = e.key(), e.modifiers()
        plain = not (mods & (Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier))

        if key in (Qt.Key_Return, Qt.Key_Enter) and plain and self._smart_enter():
            return
        if key == Qt.Key_Tab and not (mods & (Qt.ControlModifier | Qt.AltModifier)):
            self._tab(False)
            return
        if key == Qt.Key_Backtab:
            self._tab(True)
            return
        if key == Qt.Key_Backspace and plain and self._smart_backspace():
            return
        text = e.text()
        if text and plain or (text and mods == Qt.ShiftModifier):
            if len(text) == 1 and self._handle_char(text):
                return
        super().keyPressEvent(e)

    def _handle_char(self, ch):
        cur = self.textCursor()
        if cur.hasSelection() and ch in WRAPPERS:
            start, end = cur.selectionStart(), cur.selectionEnd()
            sel = self.selected_text()
            close = WRAPPERS[ch]
            cur.beginEditBlock()
            cur.insertText(ch + sel + close)
            cur.endEditBlock()
            cur.setPosition(start + 1)
            cur.setPosition(start + 1 + (end - start), QTextCursor.KeepAnchor)
            self.setTextCursor(cur)
            return True
        if cur.hasSelection():
            return False
        block_text = cur.block().text()
        pos = cur.positionInBlock()
        nxt = block_text[pos] if pos < len(block_text) else ""
        prv = block_text[pos - 1] if pos > 0 else ""
        if ch in (")", "]", "}") and nxt == ch:
            cur.movePosition(QTextCursor.Right)
            self.setTextCursor(cur)
            return True
        if ch in ('"', "`") and nxt == ch and prv != ch:
            cur.movePosition(QTextCursor.Right)
            self.setTextCursor(cur)
            return True
        if ch in PAIRS and (not nxt or not nxt.isalnum()):
            if ch in ('"', "`") and (prv.isalnum() or prv == ch):
                return False
            cur.beginEditBlock()
            cur.insertText(ch + PAIRS[ch])
            cur.movePosition(QTextCursor.Left)
            cur.endEditBlock()
            self.setTextCursor(cur)
            return True
        return False

    def _smart_backspace(self):
        cur = self.textCursor()
        if cur.hasSelection():
            return False
        t, pos = cur.block().text(), cur.positionInBlock()
        if 0 < pos < len(t) and PAIRS.get(t[pos - 1]) == t[pos]:
            cur.beginEditBlock()
            cur.deletePreviousChar()
            cur.deleteChar()
            cur.endEditBlock()
            return True
        return False

    def _smart_enter(self):
        cur = self.textCursor()
        if cur.hasSelection():
            return False
        text, pos = cur.block().text(), cur.positionInBlock()
        m = LIST_RE.match(text)
        if m and pos >= m.end():
            if not text[m.end():].strip():
                cur.beginEditBlock()
                cur.movePosition(QTextCursor.StartOfBlock)
                cur.movePosition(QTextCursor.EndOfBlock, QTextCursor.KeepAnchor)
                indent = m.group(1)
                if indent:  # outdent one level, keep the marker
                    new_indent = indent[:-min(len(indent), self.tab_width)]
                    cur.insertText(new_indent + text[len(indent):m.end()])
                else:  # empty top-level item ends the list
                    cur.removeSelectedText()
                cur.endEditBlock()
                self.setTextCursor(cur)
                return True
            if m.group(2):
                marker = m.group(2)
            else:
                marker = str(int(m.group(3)) + 1) + m.group(4)
            task = "[ ] " if m.group(5) else ""
            cur.beginEditBlock()
            cur.insertText("\n" + m.group(1) + marker + " " + task)
            cur.endEditBlock()
            self.setTextCursor(cur)
            self.ensureCursorVisible()
            return True
        q = QUOTE_RE.match(text)
        if q and pos >= q.end():
            if not text[q.end():].strip():
                cur.beginEditBlock()
                cur.movePosition(QTextCursor.StartOfBlock)
                cur.movePosition(QTextCursor.EndOfBlock, QTextCursor.KeepAnchor)
                cur.removeSelectedText()
                cur.endEditBlock()
                self.setTextCursor(cur)
                return True
            cur.insertText("\n" + q.group(1))
            self.ensureCursorVisible()
            return True
        ws = re.match(r"^[ \t]+", text)
        if ws and pos >= ws.end():
            cur.insertText("\n" + ws.group(0))
            self.ensureCursorVisible()
            return True
        return False

    def _selected_blocks(self):
        cur = self.textCursor()
        doc = self.document()
        a = doc.findBlock(cur.selectionStart())
        b = doc.findBlock(cur.selectionEnd())
        if cur.hasSelection() and b.position() == cur.selectionEnd() and b != a:
            b = b.previous()
        out = []
        while a.isValid():
            out.append(a)
            if a == b:
                break
            a = a.next()
        return out

    def _tab(self, outdent):
        cur = self.textCursor()
        multi = cur.hasSelection() and self.document().findBlock(cur.selectionStart()) != \
            self.document().findBlock(cur.selectionEnd())
        lm = LIST_RE.match(cur.block().text())
        in_list = bool(lm) and cur.positionInBlock() <= lm.end()
        if outdent or multi or in_list:
            self.shift_lines(outdent)
            return
        col = cur.positionInBlock()
        cur.insertText(" " * (self.tab_width - col % self.tab_width))

    def shift_lines(self, outdent=False):
        blocks = self._selected_blocks()
        cur = self.textCursor()
        cur.beginEditBlock()
        for blk in blocks:
            c = QTextCursor(blk)
            c.movePosition(QTextCursor.StartOfBlock)
            if outdent:
                t = blk.text()
                if t.startswith("\t"):
                    n = 1
                else:
                    n = min(len(t) - len(t.lstrip(" ")), self.tab_width)
                if n:
                    c.movePosition(QTextCursor.Right, QTextCursor.KeepAnchor, n)
                    c.removeSelectedText()
            else:
                c.insertText(" " * self.tab_width)
        cur.endEditBlock()

    # ---- clipboard / drag & drop
    def canInsertFromMimeData(self, source):
        return source.hasText() or source.hasImage() or source.hasUrls() or super().canInsertFromMimeData(source)

    def insertFromMimeData(self, source):
        if source.hasUrls():
            local = [u.toLocalFile() for u in source.urls() if u.isLocalFile()]
            if local:
                self.files_dropped.emit(local)
                return
        if source.hasImage() and not source.hasText():
            img = source.imageData()
            if isinstance(img, QImage) or hasattr(img, "isNull"):
                self.paste_image.emit(QImage(img))
                return
        if source.hasText():
            text = source.text()
            cur = self.textCursor()
            if cur.hasSelection() and URL_RE.match(text.strip()):
                sel = self.selected_text()
                cur.insertText("[%s](%s)" % (sel, text.strip()))
                return
            cur.insertText(text)
            self.ensureCursorVisible()
            return
        super().insertFromMimeData(source)

    def wheelEvent(self, e):
        if e.modifiers() & Qt.ControlModifier:
            self.zoom_requested.emit(1 if e.angleDelta().y() > 0 else -1)
            e.accept()
            return
        super().wheelEvent(e)
