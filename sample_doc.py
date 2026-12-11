"""Welcome / sample document shown on first run (Help > Markdown guide)."""

SAMPLE = r'''# Welcome to HalwanMark ✨

A fast Markdown editor with **live preview**, built for Helwan Linux.
Write on one side, see the result on the other.

## What you can do

- [x] Live preview with synchronized scrolling
- [x] Tables, task lists, footnotes[^1], ~~strikethrough~~ and ==highlights==
- [x] Math: inline $E = mc^2$ and blocks
- [x] Diagrams with Mermaid
- [ ] Your next great document

$$
\int_0^\infty e^{-x^2}\,dx = \frac{\sqrt{\pi}}{2}
$$

## Code with syntax highlighting

```python
def greet(name: str) -> str:
    return f"Hello, {name}!"
```

## Tables

| Feature        | Shortcut        | Notes                 |
|:---------------|:---------------:|----------------------:|
| Bold / Italic  | Ctrl+B / Ctrl+I | Toggles on and off    |
| Format table   | Ctrl+Alt+T      | Aligns the pipes      |
| Find & Replace | Ctrl+F          | Regex, case, words    |

> [!TIP]
> Press **F1** to see every keyboard shortcut.

> [!WARNING]
> Unsaved work is recovered automatically after a crash.

## Diagram

```mermaid
graph LR
    A[Write] --> B[Preview] --> C[Export PDF / HTML]
```

## دعم كامل للعربية

الفقرات العربية تُعرض من اليمين لليسار تلقائياً، حتى لو كان المستند مختلطاً مع الإنجليزية.

- نقطة أولى
- نقطة ثانية مع `code` داخل السطر

[^1]: Footnotes appear at the bottom of the preview.
'''
