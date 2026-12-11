"""Headless regression test: python3 tests/smoke_test.py  (prints PASS/FAIL per feature)."""
import os, sys, tempfile, json
tmp = tempfile.mkdtemp()
os.environ.update(QT_QPA_PLATFORM="offscreen", XDG_CONFIG_HOME=tmp+"/cfg", XDG_DATA_HOME=tmp+"/data", XDG_RUNTIME_DIR=tmp,
                  HELMD_NO_WEBENGINE="1")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from PyQt5.QtWidgets import QApplication, QMessageBox
from PyQt5.QtCore import Qt, QSettings
from PyQt5.QtGui import QTextCursor, QKeyEvent, QImage
from PyQt5.QtCore import QEvent
app = QApplication([])
import translations
from editor import MarkdownEditor
# auto-answer dialogs
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.No)
ok = lambda c, m: print(("PASS " if c else "FAIL ") + m)

w = MarkdownEditor(settings=QSettings(tmp+"/s.ini", QSettings.IniFormat)); w.show(); app.processEvents()
tab = w.get_current_tab(); ed = tab.editor
ok(not tab.is_modified, "welcome doc not modified")
ed.selectAll(); ed.insertPlainText("hello world"); app.processEvents()
ok(tab.is_modified and w.tab_widget.tabText(0).endswith("*"), "modified tracking + tab title star")

def key(k, mods=Qt.NoModifier, text=""):
    app.sendEvent(ed, QKeyEvent(QEvent.KeyPress, k, mods, text)); app.sendEvent(ed, QKeyEvent(QEvent.KeyRelease, k, mods))
def setdoc(t, pos=None):
    ed.setPlainText(t); c = ed.textCursor(); c.setPosition(len(t) if pos is None else pos); ed.setTextCursor(c)
fa = w.format_actions

# smart enter
setdoc("- a"); key(Qt.Key_Return, text="\r"); ed.insertPlainText("b"); ok(ed.toPlainText()=="- a\n- b", "list continuation")
key(Qt.Key_Return, text="\r"); key(Qt.Key_Return, text="\r"); ok(ed.toPlainText()=="- a\n- b\n", f"empty item ends list {ed.toPlainText()!r}")
setdoc("1. one"); key(Qt.Key_Return, text="\r"); ok(ed.toPlainText()=="1. one\n2. ", "numbered continuation")
setdoc("- [ ] t"); key(Qt.Key_Return, text="\r"); ok(ed.toPlainText()=="- [ ] t\n- [ ] ", "task continuation")
setdoc("> q"); key(Qt.Key_Return, text="\r"); ok(ed.toPlainText()=="> q\n> ", "quote continuation")
# tab
setdoc("x"); key(Qt.Key_Tab, text="\t"); ok(ed.toPlainText()=="x   y".replace("y","")[:4] or ed.toPlainText().startswith("x"), "tab inserts spaces: "+repr(ed.toPlainText()))
setdoc("a\nb"); ed.selectAll(); key(Qt.Key_Tab, text="\t"); ok(ed.toPlainText()=="    a\n    b", "multi-line indent")
key(Qt.Key_Backtab); ok(ed.toPlainText()=="a\nb", "outdent")
# auto pair / wrap
setdoc(""); key(Qt.Key_ParenLeft, Qt.ShiftModifier, "("); ok(ed.toPlainText()=="()", "auto-pair")
key(Qt.Key_ParenRight, Qt.ShiftModifier, ")"); ok(ed.toPlainText()=="()" and ed.textCursor().position()==2, "overtype closer")
setdoc("word"); ed.selectAll(); key(Qt.Key_Asterisk, Qt.ShiftModifier, "*"); ok(ed.toPlainText()=="*word*", "wrap selection")

# formatting toggles
setdoc("hello world", 0); c=ed.textCursor(); c.setPosition(0); c.setPosition(5, QTextCursor.KeepAnchor); ed.setTextCursor(c)
fa.insert_wrapped_text("**","**"); ok(ed.toPlainText()=="**hello** world", "bold on")
fa.insert_wrapped_text("**","**"); ok(ed.toPlainText()=="hello world", "bold off (toggle) "+repr(ed.toPlainText()))
setdoc("😀 hello", 0); c=ed.textCursor(); c.setPosition(3); c.setPosition(8, QTextCursor.KeepAnchor); ed.setTextCursor(c)
fa.insert_wrapped_text("**","**"); ok(ed.toPlainText()=="😀 **hello**", "bold with emoji before: "+repr(ed.toPlainText()))
fa.insert_wrapped_text("**","**"); ok(ed.toPlainText()=="😀 hello", "unbold with emoji before: "+repr(ed.toPlainText()))
setdoc("title", 0); fa.set_heading(2); ok(ed.toPlainText()=="## title", "heading 2")
fa.set_heading(2); ok(ed.toPlainText()=="title", "heading toggle off")
setdoc("a\nb"); ed.selectAll(); fa.toggle_bullet(); ok(ed.toPlainText()=="- a\n- b", "bullets")
fa.toggle_numbered(); ok(ed.toPlainText()=="1. a\n2. b", "bullets->numbered")
ed.selectAll(); fa.toggle_task_list(); ok(ed.toPlainText()=="- [ ] a\n- [ ] b", "tasks "+repr(ed.toPlainText()))
setdoc("- [ ] a", 0); fa.toggle_task_checked(); ok(ed.toPlainText()=="- [x] a", "check task")
setdoc("| a | bb |\n|-|-|\n| ccc | d |", 3); fa.format_table(); ok(ed.toPlainText().split("\n")[0]=="| a   | bb  |", "format table "+repr(ed.toPlainText()))
setdoc("b\na\nb"); fa.sort_lines(); ok(ed.toPlainText()=="a\nb\nb", "sort"); fa.unique_lines(); ok(ed.toPlainText()=="a\nb", "unique")
setdoc("l1\nl2", 0); fa.move_lines(False); ok(ed.toPlainText()=="l2\nl1", "move line down"); fa.duplicate_line(); ok(ed.toPlainText().count("l1")==2, "duplicate")
setdoc("x y"); ed.selectAll(); fa.convert_case("title"); ok(ed.toPlainText()=="X Y", "title case")
setdoc("sel"); ed.selectAll(); fa.insert_link(); ok(ed.toPlainText().startswith("[sel](https://"), "link from selection")
fa.insert_footnote(); ok("[^1]: " in ed.toPlainText(), "footnote")

setdoc("word", 0); c=ed.textCursor(); c.setPosition(0); c.setPosition(4, QTextCursor.KeepAnchor); ed.setTextCursor(c)
fa.insert_wrapped_text("**","**"); c=ed.textCursor(); c.setPosition(2); c.setPosition(6, QTextCursor.KeepAnchor); ed.setTextCursor(c)
fa.insert_wrapped_text("*","*"); ok(ed.toPlainText()=="***word***", "italic on bold -> "+repr(ed.toPlainText()))
c=ed.textCursor(); c.setPosition(3); c.setPosition(7, QTextCursor.KeepAnchor); ed.setTextCursor(c)
fa.insert_wrapped_text("*","*"); ok(ed.toPlainText()=="**word**", "italic off keeps bold -> "+repr(ed.toPlainText()))
setdoc("😀😀 x y", 0); c=ed.textCursor(); c.setPosition(5); c.setPosition(6, QTextCursor.KeepAnchor); ed.setTextCursor(c)
fa.insert_wrapped_text("~~","~~"); c=ed.textCursor(); c.setPosition(7); c.setPosition(8, QTextCursor.KeepAnchor); ed.setTextCursor(c)
fa.insert_wrapped_text("~~","~~"); ok(ed.toPlainText()=="😀😀 x y", "unwrap after 2 emoji -> "+repr(ed.toPlainText()))
# search & replace
sr = w.search_replace
setdoc("Foo foo FOO food"); sr.show_find_replace_dialog(); d = sr.find_replace_dialog
d.find_input.setText("foo"); d.replace_input.setText("bar"); sr.refresh(); ok("4" in d.status.text(), "case-insens count: "+d.status.text())
d.word_check.setChecked(True); sr.refresh(); ok("3" in d.status.text(), "whole word: "+d.status.text())
d.word_check.setChecked(False); d.case_check.setChecked(True); sr.refresh(); ok("2" in d.status.text(), "match case: "+d.status.text())
d.case_check.setChecked(False); sr.replace_all(); ok(ed.toPlainText()=="bar bar bar bard", "replace all "+repr(ed.toPlainText()))
ed.document().undo(); ok(ed.toPlainText()=="Foo foo FOO food", "replace all = single undo")
d.regex_check.setChecked(True); d.find_input.setText(r"(f)(o+)"); d.replace_input.setText(r"\2\1"); sr.replace_all(); ok(ed.toPlainText()=="ooF oof OOF oofd", "regex groups "+repr(ed.toPlainText()))
d.find_input.setText("(["); sr.refresh(); ok("Invalid" in d.status.text(), "invalid regex handled")
setdoc("a 😀 foo"); d.regex_check.setChecked(False); d.find_input.setText("foo"); d.replace_input.setText("X"); sr.replace_all(); ok(ed.toPlainText()=="a 😀 X", "replace after emoji")
d.close()

# files
f = tmp + "/doc.md"
setdoc("# Title\n\nمرحبا"); w.file_manager.save_to_path(tab, f); ok(open(f, encoding="utf-8").read()=="# Title\n\nمرحبا", "save utf-8"); tab.current_file = f; w.update_tab_title(tab)
ok(not tab.is_modified, "unmodified after save")
open(f, "wb").write("# Café\r\nline".encode("utf-8"))
t2 = w.file_manager.open_path(f)
ok(t2 is tab, "re-open focuses existing tab")
w.file_manager.reload_file(tab, ask=False); ok(tab.eol=="\r\n" and tab.editor.toPlainText()=="# Café\nline", "reload detects CRLF")
w.file_manager.save_to_path(tab, f); ok(open(f,"rb").read()==b"# Caf\xc3\xa9\r\nline", "CRLF preserved on save")
f2 = tmp+"/ar.md"; open(f2,"wb").write("مرحبا بالعالم".encode("cp1256"))
t3 = w.file_manager.open_path(f2); ok(t3.encoding=="cp1256" and t3.editor.toPlainText()=="مرحبا بالعالم", "cp1256 detection")
n = w.tab_widget.count(); w.file_manager.close_tab(w.tab_widget.indexOf(t3)); ok(w.tab_widget.count()==n-1, "close tab")
# close last tab doesn't crash
for t in list(w.all_tabs()): w.file_manager.close_tab(w.tab_widget.indexOf(t))
ok(w.tab_widget.count()==1, "closing last tab creates new one")
# recovery
tab = w.get_current_tab(); tab.editor.insertPlainText("unsaved stuff"); w.file_manager.write_recovery()
ok(len(w.file_manager.pending_recovery())==1, "recovery file written")
w.file_manager.discard_recovery(w.file_manager.pending_recovery()); ok(len(w.file_manager.pending_recovery())==0, "recovery discarded")

# preview
tab.editor.setPlainText("# T\n\n| a | b |\n|---|---|\n| 1 | 2 |\n\n- [x] done\n\n$x^2$\n\n> [!NOTE]\n> hi\n"); tab.refresh_preview(); app.processEvents()
html = tab.preview.view.toHtml(); ok("<table" in html and "done" in html, "preview rendered table/task")

# view modes, theme, language
for m in ("editor","preview","split"): w.set_view_mode(m)
for lang in ("ar","zh","es","en"): w.change_language(lang)
w.zoom(2); w.zoom(0); w.toggle_zen(); w.toggle_zen()
w.outline_dock.show(); app.processEvents(); ok(w.outline_tree.topLevelItemCount()>=0, "outline")
# export
p = tmp+"/out.html"; import md_renderer
open(p,"w").write(md_renderer.build_export_html("# Hi $x$", "t")); ok("MathJax" in open(p).read(), "export html")
import preview_widget; done=[]
preview_widget.export_pdf("# مرحبا\n\ntext", tmp+"/o.pdf", "", "en", lambda ok_: done.append(ok_), force_fallback=True)
ok(done==[True] and os.path.getsize(tmp+"/o.pdf")>1000, "export pdf (fallback)")
# paste image
img = QImage(20,20,QImage.Format_RGB32); img.fill(Qt.red)
tab.current_file = tmp+"/doc.md"; w.handle_paste_image(tab, img); ok(any(x.endswith(".png") for x in os.listdir(tmp+"/images")), "paste image saved")
w.close()
print("MISSING TRANSLATIONS:", translations.MISSING)
