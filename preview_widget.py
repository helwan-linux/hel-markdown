"""Live preview. Uses QtWebEngine when available (MathJax, Mermaid, full CSS),
and falls back to QTextBrowser otherwise. Also hosts PDF export / printing."""
import json
import os

from PyQt5.QtCore import QMarginsF, QObject, Qt, QTimer, QUrl, pyqtSignal
from PyQt5.QtGui import QDesktopServices, QImage, QPageLayout, QPageSize, QTextDocument
from PyQt5.QtPrintSupport import QPrinter
from PyQt5.QtWidgets import QTextBrowser, QVBoxLayout, QWidget

try:  # must be imported before QApplication is created (main.py guarantees this)
    from PyQt5.QtWebEngineWidgets import QWebEnginePage, QWebEngineSettings, QWebEngineView
    HAS_WEBENGINE = True
except Exception:  # pragma: no cover - depends on system packages
    HAS_WEBENGINE = False
if os.environ.get("HELMD_NO_WEBENGINE"):  # force the lightweight QTextBrowser preview
    HAS_WEBENGINE = False

import md_renderer

MD_EXTENSIONS = (".md", ".markdown", ".mdown", ".mkd", ".txt")


def _a4_layout():
    return QPageLayout(QPageSize(QPageSize.A4), QPageLayout.Portrait, QMarginsF(15, 15, 15, 15), QPageLayout.Millimeter)


class _TextBrowser(QTextBrowser):
    """QTextBrowser that scales big images down to the viewport width."""

    def loadResource(self, rtype, name):
        if rtype == QTextDocument.ImageResource:
            url = name if name.scheme() else self.document().baseUrl().resolved(name)
            if url.isLocalFile():
                img = QImage(url.toLocalFile())
                if not img.isNull():
                    maxw = max(120, self.viewport().width() - 70)
                    return img.scaledToWidth(maxw, Qt.SmoothTransformation) if img.width() > maxw else img
        return super().loadResource(rtype, name)


if HAS_WEBENGINE:
    class _Page(QWebEnginePage):
        def __init__(self, parent, owner):
            super().__init__(parent)
            self.owner = owner

        def acceptNavigationRequest(self, url, nav_type, is_main_frame):
            if nav_type == QWebEnginePage.NavigationTypeLinkClicked:
                self.owner.handle_link(url)
                return False
            return True

        def javaScriptConsoleMessage(self, level, message, line, source):  # keep stderr clean
            pass


class PreviewWidget(QWidget):
    open_requested = pyqtSignal(str)

    def __init__(self, parent=None, force_fallback=False):
        super().__init__(parent)
        self.setLayoutDirection(Qt.LeftToRight)
        self.use_web = HAS_WEBENGINE and not force_fallback
        self.base_dir = ""
        self._frac = 0.0
        self._loaded = False
        self._pending_body = None
        self._shell_key = None
        self._zoom = 1.0
        self.last_info = {}
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        if self.use_web:
            self.view = QWebEngineView(self)
            self.view.setPage(_Page(self.view, self))
            s = self.view.settings()
            s.setAttribute(QWebEngineSettings.LocalContentCanAccessRemoteUrls, True)
            s.setAttribute(QWebEngineSettings.LocalContentCanAccessFileUrls, True)
            s.setAttribute(QWebEngineSettings.JavascriptEnabled, True)
            self.view.loadFinished.connect(self._on_loaded)
            self.view.setContextMenuPolicy(Qt.DefaultContextMenu)
        else:
            self.view = _TextBrowser(self)
            self.view.setOpenLinks(False)
            self.view.setOpenExternalLinks(False)
            self.view.anchorClicked.connect(self.handle_link)
            self.view.setFrameShape(QTextBrowser.NoFrame)
        lay.addWidget(self.view)

    # ---- links
    def handle_link(self, url):
        if isinstance(url, str):
            url = QUrl(url)
        scheme = url.scheme()
        if scheme in ("http", "https", "mailto", "ftp"):
            QDesktopServices.openUrl(url)
            return
        frag = url.fragment()
        if scheme in ("", "file"):
            path = url.toLocalFile() if scheme == "file" else ""
            same_doc = (scheme == "" and bool(frag)) or (
                bool(path) and os.path.normpath(path) == os.path.normpath(self.base_dir or "."))
            if same_doc and frag:
                self._scroll_to_id(frag)
                return
            if path and os.path.isfile(path):
                if path.lower().endswith(MD_EXTENSIONS):
                    self.open_requested.emit(path)
                else:
                    QDesktopServices.openUrl(url)
                return
        if not self.use_web and frag:
            self.view.scrollToAnchor(frag)

    def _scroll_to_id(self, frag):
        if self.use_web:
            self.view.page().runJavaScript("window.scrollToId(%s)" % json.dumps(frag))
        else:
            self.view.scrollToAnchor(frag)

    # ---- rendering
    def set_markdown(self, text, base_dir="", theme="light", lang="en", font_size=15):
        self.base_dir = base_dir or ""
        base_url = QUrl.fromLocalFile((base_dir or os.path.expanduser("~")).rstrip("/") + "/")
        if self.use_web:
            body, info = md_renderer.render_markdown(text, rich=True, theme=theme, lang=lang)
            self.last_info = info
            key = (theme, base_url.toString())
            if self._shell_key != key:
                self._shell_key = key
                self._loaded = False
                self._pending_body = body
                self.view.setHtml(md_renderer.build_shell_html(theme), base_url)
            elif self._loaded:
                self.view.page().runJavaScript("window.setContent(%s)" % json.dumps(body))
            else:
                self._pending_body = body
        else:
            sb = self.view.verticalScrollBar()
            frac = sb.value() / sb.maximum() if sb.maximum() else self._frac
            self.view.document().setBaseUrl(base_url)
            self.view.setSearchPaths([base_dir] if base_dir else [])
            self.view.setHtml(md_renderer.build_fallback_html(text, theme, lang, font_size))
            self.view.document().setBaseUrl(base_url)
            QTimer.singleShot(0, lambda: self.set_scroll_fraction(frac))

    def _on_loaded(self, ok):
        self._loaded = True
        if self._pending_body is not None:
            body, self._pending_body = self._pending_body, None
            self.view.page().runJavaScript("window.setContent(%s)" % json.dumps(body))
            self.set_scroll_fraction(self._frac)

    # ---- scrolling / zoom
    def set_scroll_fraction(self, frac):
        self._frac = max(0.0, min(1.0, frac))
        if self.use_web:
            if self._loaded:
                self.view.page().runJavaScript("window.setScrollFraction(%f)" % self._frac)
        else:
            sb = self.view.verticalScrollBar()
            sb.setValue(int(sb.maximum() * self._frac))

    def set_zoom(self, factor):
        self._zoom = factor
        if self.use_web:
            self.view.setZoomFactor(factor)


# --------------------------------------------------------------------------- #
# Export helpers
# --------------------------------------------------------------------------- #
class _WebPdfJob(QObject):
    done = pyqtSignal(bool)

    def __init__(self, text, base_dir, lang, parent=None):
        super().__init__(parent)
        info = md_renderer.render_markdown(text, rich=True, theme="light", lang=lang)[1]
        self.delay = 1800 if (info["has_math"] or info["has_mermaid"]) else 150
        html = md_renderer.build_export_html(text, "Export", "light", lang)
        self.page = QWebEnginePage(self)
        self.page.settings().setAttribute(QWebEngineSettings.LocalContentCanAccessRemoteUrls, True)
        self.page.settings().setAttribute(QWebEngineSettings.LocalContentCanAccessFileUrls, True)
        self.page.loadFinished.connect(self._loaded)
        self.page.pdfPrintingFinished.connect(lambda path, ok: self.done.emit(ok))
        self.printer = None
        self.path = None
        self.page.setHtml(html, QUrl.fromLocalFile((base_dir or os.path.expanduser("~")).rstrip("/") + "/"))

    def start_pdf(self, path):
        self.path = path
        if getattr(self, "_ready", False):
            self._print()

    def start_print(self, printer):
        self.printer = printer
        if getattr(self, "_ready", False):
            self._print()

    def _loaded(self, ok):
        self._ready = True
        if self.path or self.printer:
            QTimer.singleShot(self.delay, self._print)

    def _print(self):
        if self.path:
            self.page.printToPdf(self.path, _a4_layout())
        elif self.printer:
            self.page.print(self.printer, lambda ok: self.done.emit(bool(ok)))


_jobs = []


def export_pdf(text, path, base_dir="", lang="en", callback=None, force_fallback=False):
    """Write `text` rendered as a PDF to `path`. callback(ok) is invoked when done."""
    if HAS_WEBENGINE and not force_fallback:
        job = _WebPdfJob(text, base_dir, lang)
        _jobs.append(job)

        def finish(ok):
            if job in _jobs:
                _jobs.remove(job)
            job.deleteLater()
            if callback:
                callback(ok)
        job.done.connect(finish)
        job.start_pdf(path)
        return
    doc = QTextDocument()
    doc.setBaseUrl(QUrl.fromLocalFile((base_dir or os.path.expanduser("~")).rstrip("/") + "/"))
    doc.setHtml(md_renderer.build_fallback_html(text, "light", lang))
    printer = QPrinter(QPrinter.HighResolution)
    printer.setOutputFormat(QPrinter.PdfFormat)
    printer.setOutputFileName(path)
    printer.setPageLayout(_a4_layout())
    doc.print_(printer)
    if callback:
        callback(os.path.exists(path))


def print_document(text, printer, base_dir="", lang="en", callback=None, force_fallback=False):
    if HAS_WEBENGINE and not force_fallback:
        job = _WebPdfJob(text, base_dir, lang)
        _jobs.append(job)

        def finish(ok):
            if job in _jobs:
                _jobs.remove(job)
            job.deleteLater()
            if callback:
                callback(ok)
        job.done.connect(finish)
        job.start_print(printer)
        return
    doc = QTextDocument()
    doc.setBaseUrl(QUrl.fromLocalFile((base_dir or os.path.expanduser("~")).rstrip("/") + "/"))
    doc.setHtml(md_renderer.build_fallback_html(text, "light", lang))
    doc.print_(printer)
    if callback:
        callback(True)
