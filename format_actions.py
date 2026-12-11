"""All text-manipulation commands (formatting, lists, tables, line operations)."""
import datetime
import re

from PyQt5.QtGui import QGuiApplication, QTextCursor

from translations import tr
from utils import format_markdown_table

_HEADING_RE = re.compile(r"^(\s{0,3})#{1,6}\s*")
_BULLET_RE = re.compile(r"^(\s*)([-*+])\s+")
_NUM_RE = re.compile(r"^(\s*)\d+[.)]\s+")
_TASK_RE = re.compile(r"^(\s*)([-*+])\s+\[([ xX])\]\s+")
_ANY_MARKER_RE = re.compile(r"^(\s*)(?:[-*+]|\d+[.)])\s+(?:\[[ xX]\]\s+)?")
_QUOTE_RE = re.compile(r"^(\s*)>\s?")


class FormatActions:
    def __init__(self, main_window):
        self.w = main_window

    # ---- plumbing
    def ed(self):
        return self.w.get_current_editor()

    def _msg(self, text):
        self.w.statusBar().showMessage(text, 3000)

    def insert_text_at_cursor(self, text):
        ed = self.ed()
        if ed:
            ed.textCursor().insertText(text)
            ed.setFocus()

    def _replace_range(self, start, end, text, select=True, select_inner=None):
        """Replace [start, end) with text as ONE undo step. Returns the new cursor."""
        ed = self.ed()
        c = QTextCursor(ed.document())
        c.setPosition(start)
        c.setPosition(end, QTextCursor.KeepAnchor)
        c.beginEditBlock()
        c.insertText(text)
        c.endEditBlock()
        stop = c.position()
        self._last_end = stop
        c.setPosition(start)
        if select:
            c.setPosition(stop, QTextCursor.KeepAnchor)
        ed.setTextCursor(c)
        ed.setFocus()
        return c

    def _text(self, a, b):
        c = QTextCursor(self.ed().document())
        c.setPosition(a)
        c.setPosition(b, QTextCursor.KeepAnchor)
        return c.selectedText().replace("\u2029", "\n")

    def transform_lines(self, fn):
        ed = self.ed()
        if not ed:
            return
        blocks = ed._selected_blocks()
        first, last = blocks[0], blocks[-1]
        start, end = first.position(), last.position() + last.length() - 1
        new = fn([b.text() for b in blocks])
        self._replace_range(start, end, "\n".join(new))

    # ---- inline formatting (toggle)
    def insert_wrapped_text(self, before, after, placeholder=""):
        ed = self.ed()
        if not ed:
            return
        cur = ed.textCursor()
        if not cur.hasSelection():
            wc = QTextCursor(cur)
            wc.select(QTextCursor.WordUnderCursor)
            word = wc.selectedText()
            if word.strip() and re.match(r"^[\w]", word, re.U) and not re.search(r"[\u2029\s]", word):
                cur = wc
            else:
                cur.beginEditBlock()
                cur.insertText(before + placeholder + after)
                cur.endEditBlock()
                pos = cur.position() - len(after)
                cur.setPosition(pos - len(placeholder))
                cur.setPosition(pos, QTextCursor.KeepAnchor)
                ed.setTextCursor(cur)
                ed.setFocus()
                return
        start, end = cur.selectionStart(), cur.selectionEnd()
        sel = cur.selectedText().replace("\u2029", "\n")
        lb, la = len(before), len(after)
        # already wrapped just outside the selection? (cursor-based so emoji/UTF-16 offsets stay correct)
        if before == after == "*":
            pre3, post3 = self._text(max(0, start - 3), start), self._text(end, end + 3)
            n_pre, n_post = len(pre3) - len(pre3.rstrip("*")), len(post3) - len(post3.lstrip("*"))
            wrapped = n_pre in (1, 3) and n_post in (1, 3)  # 2 = bold only, so italic must be added
        else:
            wrapped = start >= lb and self._text(start - lb, start) == before and self._text(end, end + la) == after
        if wrapped:
            self._replace_range(start - lb, end + la, sel)
            self._msg(tr(self.w.current_language, "msg_unwrapped"))
            return
        if len(sel) >= lb + la and sel.startswith(before) and sel.endswith(after) and (lb or la):
            self._replace_range(start, end, sel[lb:len(sel) - la])
            return
        # `*` vs `**`: avoid mistaking bold for italic
        self._replace_range(start, end, before + sel + after)

    # ---- headings
    def set_heading(self, level):
        def fn(lines):
            out = []
            for ln in lines:
                m = _HEADING_RE.match(ln)
                current = len(re.match(r"^\s{0,3}(#*)", ln).group(1)) if m else 0
                body = ln[m.end():] if m else ln
                out.append(body if current == level or level == 0 else "#" * level + " " + body)
            return out
        self.transform_lines(fn)

    # ---- block prefixes
    def toggle_bullet(self):
        def fn(lines):
            nonblank = [l for l in lines if l.strip()]
            if nonblank and all(_BULLET_RE.match(l) and not _TASK_RE.match(l) for l in nonblank):
                return [_BULLET_RE.sub(r"\1", l, 1) if l.strip() else l for l in lines]
            return [("- " + _ANY_MARKER_RE.sub("", l, 1).lstrip()) if l.strip() else l for l in lines]
        self.transform_lines(fn)

    def toggle_numbered(self):
        def fn(lines):
            nonblank = [l for l in lines if l.strip()]
            if nonblank and all(_NUM_RE.match(l) for l in nonblank):
                return [_NUM_RE.sub(r"\1", l, 1) if l.strip() else l for l in lines]
            out, n = [], 1
            for l in lines:
                if l.strip():
                    out.append("%d. %s" % (n, _ANY_MARKER_RE.sub("", l, 1).lstrip()))
                    n += 1
                else:
                    out.append(l)
            return out
        self.transform_lines(fn)

    def toggle_task_list(self):
        def fn(lines):
            nonblank = [l for l in lines if l.strip()]
            if nonblank and all(_TASK_RE.match(l) for l in nonblank):
                return [_TASK_RE.sub(r"\1- ", l, 1) if l.strip() else l for l in lines]
            return [("- [ ] " + _ANY_MARKER_RE.sub("", l, 1).lstrip()) if l.strip() and not _TASK_RE.match(l) else l
                    for l in lines]
        self.transform_lines(fn)

    def toggle_task_checked(self):
        def fn(lines):
            out = []
            for l in lines:
                m = _TASK_RE.match(l)
                if m:
                    mark = " " if m.group(3).lower() == "x" else "x"
                    out.append("%s%s [%s] %s" % (m.group(1), m.group(2), mark, l[m.end():]))
                elif l.strip():
                    out.append("- [ ] " + _ANY_MARKER_RE.sub("", l, 1).lstrip())
                else:
                    out.append(l)
            return out
        self.transform_lines(fn)

    def toggle_quote(self):
        def fn(lines):
            nonblank = [l for l in lines if l.strip()]
            if nonblank and all(_QUOTE_RE.match(l) for l in nonblank):
                return [_QUOTE_RE.sub(r"\1", l, 1) for l in lines]
            return ["> " + l for l in lines]
        self.transform_lines(fn)

    # ---- inserts
    def _insert_block(self, text, caret_back=0, select_back=0):
        ed = self.ed()
        if not ed:
            return
        cur = ed.textCursor()
        before = cur.block().text()[:cur.positionInBlock()]
        prefix = "\n\n" if before.strip() else ("\n" if before == "" and cur.blockNumber() > 0 and
                                                 cur.block().previous().text().strip() else "")
        cur.beginEditBlock()
        cur.insertText(prefix + text)
        cur.endEditBlock()
        end = cur.position()
        cur.setPosition(end - caret_back)
        if select_back:
            cur.setPosition(end - caret_back + select_back, QTextCursor.KeepAnchor)
        ed.setTextCursor(cur)
        ed.setFocus()

    def insert_code_block(self, lang=""):
        ed = self.ed()
        if not ed:
            return
        if ed.textCursor().hasSelection():
            sel = ed.selected_text()
            self._replace_range(ed.textCursor().selectionStart(), ed.textCursor().selectionEnd(),
                                "```%s\n%s\n```" % (lang, sel), select=False)
        else:
            self._insert_block("```%s\n\n```\n" % lang, caret_back=5)

    def insert_link(self):
        ed = self.ed()
        if not ed:
            return
        cur = ed.textCursor()
        clip = QGuiApplication.clipboard().text().strip()
        url = clip if re.match(r"^(https?://|www\.)\S+$", clip) else "https://"
        if cur.hasSelection():
            sel = ed.selected_text()
            start, end = cur.selectionStart(), cur.selectionEnd()
            c = self._replace_range(start, end, "[%s](%s)" % (sel, url), select=False)
            stop = self._last_end
            c.setPosition(stop - 1 - len(url))
            c.setPosition(stop - 1, QTextCursor.KeepAnchor)
            ed.setTextCursor(c)
        else:
            cur.beginEditBlock()
            cur.insertText("[%s](%s)" % (tr(self.w.current_language, "link_text"), url))
            cur.endEditBlock()
            stop = cur.position()
            cur.setPosition(stop - len(url) - 3 - len(tr(self.w.current_language, "link_text")))
            cur.setPosition(stop - len(url) - 3, QTextCursor.KeepAnchor)
            ed.setTextCursor(cur)
        ed.setFocus()

    def insert_image_markup(self, path, alt=""):
        self.insert_text_at_cursor("![%s](%s)" % (alt, path.replace(" ", "%20")))

    def insert_math_inline(self):
        ed = self.ed()
        if ed:
            self.insert_wrapped_text("$", "$", "x")

    def insert_math_block(self):
        self._insert_block("$$\n\n$$\n", caret_back=4)

    def insert_alert(self, kind):
        self._insert_block("> [!%s]\n> " % kind.upper())

    def insert_hr(self):
        self._insert_block("---\n\n")

    def insert_toc(self):
        self._insert_block("[TOC]\n\n")

    def insert_date(self, with_time=False):
        fmt = "%Y-%m-%d %H:%M" if with_time else "%Y-%m-%d"
        self.insert_text_at_cursor(datetime.datetime.now().strftime(fmt))

    def insert_footnote(self):
        ed = self.ed()
        if not ed:
            return
        text = ed.toPlainText()
        n = 1
        while "[^%d]" % n in text:
            n += 1
        ed.textCursor().insertText("[^%d]" % n)
        doc_end = QTextCursor(ed.document())
        doc_end.movePosition(QTextCursor.End)
        doc_end.insertText(("\n" if not text.endswith("\n") else "") + "\n[^%d]: " % n)
        ed.setFocus()

    # ---- tables
    def format_table(self):
        ed = self.ed()
        if not ed:
            return
        blk = ed.textCursor().block()
        if "|" not in blk.text():
            self._msg(tr(self.w.current_language, "msg_no_table"))
            return
        first = last = blk
        while first.previous().isValid() and "|" in first.previous().text():
            first = first.previous()
        while last.next().isValid() and "|" in last.next().text():
            last = last.next()
        lines = []
        b = first
        while True:
            lines.append(b.text())
            if b == last:
                break
            b = b.next()
        try:
            new = format_markdown_table(lines)
        except Exception:
            self._msg(tr(self.w.current_language, "msg_no_table"))
            return
        self._replace_range(first.position(), last.position() + last.length() - 1, "\n".join(new), select=False)
        self._msg(tr(self.w.current_language, "msg_table_formatted"))

    # ---- text transforms
    def convert_case(self, mode):
        ed = self.ed()
        if not ed or not ed.textCursor().hasSelection():
            return
        cur = ed.textCursor()
        s = ed.selected_text()
        if mode == "upper":
            s2 = s.upper()
        elif mode == "lower":
            s2 = s.lower()
        elif mode == "title":
            s2 = re.sub(r"[^\W\d_]+(?:['’][^\W\d_]+)*", lambda m: m.group(0)[:1].upper() + m.group(0)[1:].lower(), s)
        elif mode == "swap":
            s2 = s.swapcase()
        else:
            return
        self._replace_range(cur.selectionStart(), cur.selectionEnd(), s2)

    def _selection_or_all_lines(self, fn):
        ed = self.ed()
        if not ed:
            return
        if ed.textCursor().hasSelection():
            self.transform_lines(fn)
        else:
            doc = ed.document()
            last = doc.lastBlock()
            lines = doc.toPlainText().split("\n")
            self._replace_range(0, last.position() + last.length() - 1, "\n".join(fn(lines)), select=False)

    def sort_lines(self, reverse=False):
        self._selection_or_all_lines(lambda ls: sorted(ls, key=lambda x: x.lower(), reverse=reverse))

    def unique_lines(self):
        def fn(ls):
            seen, out = set(), []
            for l in ls:
                if not l.strip() or l not in seen:
                    out.append(l)
                    seen.add(l)
            return out
        self._selection_or_all_lines(fn)

    def trim_trailing(self):
        self._selection_or_all_lines(lambda ls: [l.rstrip() for l in ls])

    # ---- line operations
    def duplicate_line(self):
        ed = self.ed()
        if not ed:
            return
        blocks = ed._selected_blocks()
        text = "\n".join(b.text() for b in blocks)
        last = blocks[-1]
        c = QTextCursor(ed.document())
        c.setPosition(last.position() + last.length() - 1)
        c.beginEditBlock()
        c.insertText("\n" + text)
        c.endEditBlock()
        ed.setTextCursor(c)

    def delete_line(self):
        ed = self.ed()
        if not ed:
            return
        blocks = ed._selected_blocks()
        first, last = blocks[0], blocks[-1]
        start, end = first.position(), last.position() + last.length()
        doc_len = ed.document().characterCount() - 1
        if end > doc_len:
            end, start = doc_len, max(0, start - 1)
        c = QTextCursor(ed.document())
        c.setPosition(start)
        c.setPosition(end, QTextCursor.KeepAnchor)
        c.removeSelectedText()

    def move_lines(self, up=True):
        ed = self.ed()
        if not ed:
            return
        blocks = ed._selected_blocks()
        first, last = blocks[0], blocks[-1]
        neighbor = first.previous() if up else last.next()
        if not neighbor.isValid():
            return
        sel_text = "\n".join(b.text() for b in blocks)
        if up:
            start, end = neighbor.position(), last.position() + last.length() - 1
            new = sel_text + "\n" + neighbor.text()
            offset = 0
        else:
            start, end = first.position(), neighbor.position() + neighbor.length() - 1
            new = neighbor.text() + "\n" + sel_text
            offset = len(neighbor.text()) + 1
        c = self._replace_range(start, end, new, select=False)
        base = start + (0 if up else offset)
        c.setPosition(base)
        c.setPosition(base + len(sel_text), QTextCursor.KeepAnchor)
        ed.setTextCursor(c)

    # ---- undo / redo passthrough (kept for API compatibility)
    def undo(self):
        ed = self.ed()
        if ed:
            ed.undo()

    def redo(self):
        ed = self.ed()
        if ed:
            ed.redo()
