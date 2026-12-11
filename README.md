# HalwanMark (hel-markdown)

A fast Markdown editor with live preview for Helwan Linux — full Arabic/RTL support, math, diagrams, 4 UI languages.

## Features
- **Live preview** (debounced, synchronized scrolling, split / editor-only / preview-only, zen mode)
- **Smart editing**: list/task/quote continuation on Enter, Tab indent, auto-pairing, toggle Bold/Italic/etc., paste images (saved next to the document), paste-URL-over-selection → link, drag & drop files/images
- **Syntax highlighting** in the editor + line numbers + current-line highlight
- **Markdown+**: tables, task lists, footnotes, `~~strike~~`, `==highlight==`, GitHub callouts (`> [!NOTE]`), `$math$` / `$$math$$` (MathJax), ` ```mermaid ` diagrams, code highlighting (Pygments), `[TOC]`
- **RTL done right**: every paragraph picks its own direction (Arabic + English mixed), in editor and preview
- **Find & Replace**: match case, whole word, regular expressions with `\1` groups, live match highlighting, one-step undo
- **Files**: tabs, recent files, open folder (file tree), outline panel, session restore, crash recovery, external-change detection, atomic saves, encoding detection (UTF-8/BOM/UTF-16/Windows-1256), CRLF preserved
- **Export**: standalone HTML, PDF, print
- Table tools (insert with alignment, auto-format), line tools (move/duplicate/delete/sort/dedupe), case conversion
- Light / dark themes, zoom, preferences, English · العربية · 中文 · Español

## Run
```bash
pip install -r requirements.txt      # or: pacman -S python-pyqt5 python-markdown python-pygments
python3 main.py [file.md ...]
```
Install `python-pyqt5-webengine` for MathJax/Mermaid and the best PDF output (needs internet for those two scripts).
Without it the app falls back automatically to a lightweight preview. Force it with `HELMD_NO_WEBENGINE=1`.

## Test
```bash
python3 tests/smoke_test.py
```
