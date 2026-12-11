"""Small shared helpers for HelwanMark."""
import math
import os
import re
import unicodedata

APP_DIR = os.path.dirname(os.path.abspath(__file__))


def resource_path(*parts):
    """Absolute path to a bundled resource, independent of the CWD."""
    return os.path.join(APP_DIR, *parts)


def first_strong_direction(text):
    """Return 'rtl', 'ltr' or None according to the first strong character."""
    for ch in text:
        bidi = unicodedata.bidirectional(ch)
        if bidi in ("R", "AL"):
            return "rtl"
        if bidi == "L":
            return "ltr"
    return None


_WORD_RE = re.compile(r"[\u3400-\u9fff\u3040-\u30ff\uac00-\ud7af]|[^\W\u3400-\u9fff\u3040-\u30ff\uac00-\ud7af]+",
                      re.UNICODE)


def count_words(text):
    """Word count that works for Arabic/Latin (words) and CJK (characters)."""
    return len(_WORD_RE.findall(text))


def reading_time_minutes(words, wpm=200):
    return int(math.ceil(words / float(wpm))) if words else 0


def generate_markdown_table(rows, cols, current_language="en", header_fmt=None, cell_fmt=None, align=None):
    """Build a Markdown table. `rows` is the number of body rows."""
    from translations import tr
    if rows <= 0 or cols <= 0:
        return ""
    header_fmt = header_fmt or tr(current_language, "table_header")
    cell_fmt = cell_fmt or tr(current_language, "table_cell")
    sep = {"left": ":---", "center": ":---:", "right": "---:"}.get(align, "---")
    head = "| " + " | ".join(header_fmt.format(i + 1) for i in range(cols)) + " |\n"
    sep_row = "| " + " | ".join(sep for _ in range(cols)) + " |\n"
    body = [
        "| " + " | ".join(cell_fmt.format(r + 1, c + 1) for c in range(cols)) + " |"
        for r in range(rows)
    ]
    return head + sep_row + "\n".join(body) + "\n"


def slugify(value, separator="-"):
    """Unicode-aware heading slug (Arabic headings keep their letters)."""
    value = unicodedata.normalize("NFKC", value).strip().lower()
    value = re.sub(r"[^\w\s-]", "", value, flags=re.UNICODE)
    return re.sub(r"[\s_-]+", separator, value).strip(separator) or "section"


def format_markdown_table(lines):
    """Re-align a block of Markdown table lines. Returns new lines."""
    def split(line):
        line = line.strip()
        if line.startswith("|"):
            line = line[1:]
        if line.endswith("|") and not line.endswith("\\|"):
            line = line[:-1]
        cells, cur, esc = [], "", False
        for ch in line:
            if esc:
                cur += ch
                esc = False
            elif ch == "\\":
                cur += ch
                esc = True
            elif ch == "|":
                cells.append(cur.strip())
                cur = ""
            else:
                cur += ch
        cells.append(cur.strip())
        return cells

    rows = [split(l) for l in lines]
    ncols = max(len(r) for r in rows)
    rows = [r + [""] * (ncols - len(r)) for r in rows]
    is_sep = lambda r: all(re.fullmatch(r":?-{1,}:?", c or "-") for c in r) and any(c for c in r)
    sep_idx = 1 if len(rows) > 1 and is_sep(rows[1]) else None
    aligns = []
    for c in range(ncols):
        cell = rows[sep_idx][c] if sep_idx else ""
        if cell.startswith(":") and cell.endswith(":") and len(cell) > 1:
            aligns.append("center")
        elif cell.endswith(":"):
            aligns.append("right")
        elif cell.startswith(":"):
            aligns.append("left")
        else:
            aligns.append(None)

    def width(s):
        return sum(2 if unicodedata.east_asian_width(ch) in "WF" else (0 if unicodedata.combining(ch) else 1) for ch in s)

    widths = [3] * ncols
    for i, r in enumerate(rows):
        if i == sep_idx:
            continue
        for c, cell in enumerate(r):
            widths[c] = max(widths[c], width(cell))

    out = []
    for i, r in enumerate(rows):
        if i == sep_idx:
            cells = []
            for c in range(ncols):
                w = widths[c]
                a = aligns[c]
                if a == "center":
                    cells.append(":" + "-" * (w - 2) + ":")
                elif a == "right":
                    cells.append("-" * (w - 1) + ":")
                elif a == "left":
                    cells.append(":" + "-" * (w - 1))
                else:
                    cells.append("-" * w)
        else:
            cells = []
            for c, cell in enumerate(r):
                pad = widths[c] - width(cell)
                if aligns[c] == "right":
                    cells.append(" " * pad + cell)
                elif aligns[c] == "center":
                    left = pad // 2
                    cells.append(" " * left + cell + " " * (pad - left))
                else:
                    cells.append(cell + " " * pad)
        out.append("| " + " | ".join(cells) + " |")
    return out
