#!/usr/bin/env python3
"""HalwanMark - Markdown editor for Helwan Linux."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PyQt5.QtCore import QCoreApplication, Qt

try:  # QtWebEngine must be imported before the QApplication is created
    from PyQt5 import QtWebEngineWidgets  # noqa: F401
except Exception:
    pass

VERSION = "2.0"


def main(argv=None):
    argv = list(sys.argv if argv is None else argv)
    if "--version" in argv:
        print("HalwanMark %s" % VERSION)
        return 0
    if "--help" in argv or "-h" in argv:
        print("Usage: hel-markdown [file.md ...]")
        return 0

    QCoreApplication.setAttribute(Qt.AA_ShareOpenGLContexts, True)
    QCoreApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QCoreApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)

    from PyQt5.QtWidgets import QApplication
    app = QApplication(argv)
    app.setApplicationName("HelMarkdown")
    app.setApplicationDisplayName("HalwanMark")
    app.setOrganizationName("HelwanLinux")
    app.setDesktopFileName("hel-markdown")

    from editor import MarkdownEditor
    files = [a for a in argv[1:] if not a.startswith("-")]
    window = MarkdownEditor(files=files)
    window.show()
    return app.exec_()


if __name__ == "__main__":
    sys.exit(main())
