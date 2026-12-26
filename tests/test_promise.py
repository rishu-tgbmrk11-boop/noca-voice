"""When may "Done" be said before the AI has looked? Only if what it promised is really there now, and was not there before. Nothing touches the real screen."""
import asyncio, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["NOCA_VOICE_TAG"] = f"noca-test-promise-{os.getpid()}"
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import promise
bad = 0


def same(what, got, want):
    global bad
    if got != want:
        bad += 1
        print("BAD", what, "|", got, "instead of", want)


form = [("Input", "Name", ""), ("Checkbox", "Weekly report", "not ticked"), ("Button", "Save", "")]
at = lambda title="Form", items=form: promise.lines(title, items)
kept = lambda shows, after, before=None, tool="click_on", windows=("Form",), **given: promise.kept(tool, given, shows, before or at(), after, windows)
saved = at(items=form + [("Text", "Saved 1 times", "")])
for what, got, want in (
        ("what was promised is there", kept("Saved", saved), True),
        ("nothing new", kept("Saved", at()), False),
        ("something else is new", kept("Saved", at(items=form + [("Text", "Could not save", "")])), False),
        ("an error that uses other words", kept("Saved 1 times", at(items=form + [("Text", "Not saved", "")])), False),
        ("it was there before, so it proves nothing", kept("Save", saved), False),
        ("typed text in its field", kept("Hello Meera", at(items=[("Input", "Name", "Hello Meera")] + form[1:])), True),
        ("half of the text", kept("Hello Meera", at(items=[("Input", "Name", "Hello")] + form[1:])), False),
        ("ticked", kept("Weekly report ticked", at(items=[("Checkbox", "Weekly report", "ticked")])), True),
        ("not ticked is not ticked", kept("Weekly report ticked", at()), False),
        ("only whole words", kept("84", at(items=form + [("Text", "Display is 1840", "")])), False),
        ("a sum", kept("84", at(items=form + [("Text", "Display is 84", "")])), True),
        ("a new title", kept("YouTube", at("YouTube - Chrome", None), at("New tab - Chrome", None)), True),
        ("the same title as before", kept("YouTube", at("YouTube - Chrome", None), at("YouTube - Chrome", None)), False),
        ("the names were not known before: they may have been there", kept("Saved", saved, at(items=None)), False),
        ("nothing promised", kept("", saved), False), ("only signs", kept(" -!", saved), False),
        ("a closed window", kept("-Form", at("Desktop", None), windows=("Desktop",)), True),
        ("a question is in front of it", kept("-Form", at("Save changes?", []), windows=("Save changes?", "Form")), False),
        ("another window was meant", kept("-Notes", at("Desktop", None), windows=("Desktop",)), False),
        ("an app that opened", kept("", at("Calculator", []), tool="open_app", name="Calculator"), True),
        ("another app came", kept("", at("Mail", []), tool="open_app", name="Calculator"), False),
        ("a folder", kept("", at("Holiday pictures - File Explorer", []), tool="open_file", path="C:\\Users\\x\\Holiday pictures"), True),
        ("a file, by its name", kept("", at("Rent - Word", []), tool="open_file", path="C:/a/Rent.docx"), True),
        ("a page says nothing by itself", kept("", at("Example", []), tool="open_website", url="https://example.org"), False),
        ("a file that was saved", kept("", at(), tool="save_file"), True), ("the volume", kept("", at(), tool="laptop", action="Volume"), True),
        ("but not shutting down", kept("", at(), tool="laptop", action="shut down"), False), ("nor play, which nobody can see", kept("", at(), tool="laptop", action="play"), False)):
    same(what, got, want)

# through the real tools of hands.py, with a pretended window
import hands as h
said = lambda r: next((x[len(promise.TOLD):].split("\n")[0] for x in (r if isinstance(r, list) else [r]) if isinstance(x, str) and x.startswith(promise.TOLD)), None)
now, command = {"title": "Form", "items": list(form)}, [0]
h.title_of, h.titles, h.away = lambda w: now["title"], lambda: [now["title"]], lambda: None


class U:
    def GetForegroundWindow(self): return 7


h.u32 = U()


def turn(change, tool="click_on", result="+ new", more=False, need_yes=False, **k):
    """One action of a new command that changes the window like this."""
    command[0] += 1
    now.update(title="Form", items=list(form))
    h.signals[:20] = h.struct.pack("5i", 1, 0, 0, command[0], 7)
    h.shown[:] = object(), command[0]
    h.signals[20:28] = h.struct.pack("2i", command[0], 2 if more else 1)
    h.known.update(front=7, items=list(form))

    def f(names=()):
        now.update(change)
        h.known["items"] = now["items"]

        if need_yes:
            h.yes["last"] = ("send", time.time())
        return result
    f.__name__ = tool
    keep, h.mcp.tool = h.mcp.tool, lambda *a, **kw: (lambda g: g)
    try:
        return h.tool(f)(names=["x"], **k)
    finally:
        h.mcp.tool = keep


good = {"items": form + [("Text", "Saved 1 times", "")]}
same("the hands tell it", said(turn(good, say="Saved.", shows="Saved")), "Saved.")
same("and the result is still there", turn(good, say="Saved.", shows="Saved").endswith("+ new"), True)
same("with a picture as well", said(turn(good, result=["In the background: Form", b"picture"], say="Saved.", shows="Saved")), "Saved.")
same("not without the proof", said(turn({}, say="Saved.", shows="Saved")), None)
same("not if the screen stayed the same", said(turn(good, result=h.SAME, say="Saved.", shows="Saved")), None)
same("not if more actions follow", said(turn(good, more=True, say="Saved.", shows="Saved")), None)
same("not for what needed a yes, such as sending", said(turn(good, need_yes=True, say="Sent.", shows="Saved")), None)
same("without say as always", turn(good), "+ new")
h.known["front"], real_now = 8, h.items_now
h.items_now = lambda: (7, list(form))
same("a window that came just now is looked at first", h.window_says(True)["items"] == promise.lines("", form)["items"], True)
h.known["front"] = 8
same("but afterwards only the look that belongs to the result counts", h.window_says()["items"], None)
h.items_now = real_now
tools = {t.name: t.inputSchema["properties"] for t in asyncio.run(h.mcp.list_tools())}
same("the AI can fill it in, for these tools only", sorted(n for n, p in tools.items() if "say" in p and "shows" in p), sorted(promise.TOOLS))
same("shortcut has a say of its own", "shows" in tools["shortcut"], False)
print("all pass" if not bad else f"{bad} wrong")
sys.stdout.flush()
os._exit(bool(bad))
