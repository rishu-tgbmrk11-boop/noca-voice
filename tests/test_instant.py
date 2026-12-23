"""Actions without the AI, with a fake window and keyboard. Run: .venv\\Scripts\\python tests\\test_instant.py"""
import os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.stdout.reconfigure(encoding="utf-8")
import instant as i, skills

bad, did, app = 0, [], ["chrome.exe"]
i.ctypes = type("NoInput", (), {"windll": type("W", (), {"user32": type("U", (), {"GetForegroundWindow": staticmethod(lambda: 1)})})})       # nothing here can reach the real screen
i.press = lambda *k: did.append("+".join(k))
i.scroll = lambda w, n: did.append(f"scroll {n}")
i.is_desktop = lambda w: app[0] == "desktop"
i.show = lambda w, how: did.append(f"window {how}")
i.hands.step = lambda kind, *a, **k: did.append(f"{kind} {a or k.get('text')}")
i.hands.owner = lambda w: app[0]
i.hands.window_items = lambda: [("Button", "Save", "", 10, 20), ("Button", "Send", "", 30, 20), ("Link", "News", "", 50, 20), ("Tab", "News", "", 90, 5), ("Text", "Hello", "", 1, 1),
                                ("Button", "Delete all", "", 7, 7)]


def check(text, want, inside="chrome.exe"):
    global bad
    did.clear()
    app[0] = inside
    try:
        r = i.do(text)
    except ValueError:
        r = "refused"
    got = did[:] if r not in (None, "refused") else r
    bad += got != want
    print("ok " if got == want else "BAD", text, "" if got == want else f"| got {got!r}, want {want!r}")


for text, want in {"Scroll down.": ["scroll -6"], "Scroll up a little": ["scroll 2"], "Bro, scroll down please": ["scroll -6"], "Next tab": ["ctrl+tab"], "Close this tab.": ["ctrl+w"],
                   "go back": ["alt+left"], "Undo that": ["ctrl+z"], "Select all": ["ctrl+a"], "Copy": ["ctrl+c"], "paste it here": None, "Paste it": ["ctrl+v"],
                   "Scroll to the bottom": ["ctrl+end"], "Close this window.": ["alt+f4"], "Minimize this window": ["window 6"], "maximise": ["window 3"], "press enter": ["enter"],
                   "Take a screenshot": ["win+print screen"], "show the desktop": ["win+d"], "Click Save": ["click (10, 20)"], "click on the save button": ["click (10, 20)"],
                   "Type hello from me": ["type hello from me"]}.items():
    check(text, want)
i.do("scroll down")
check("again", ["scroll -6"])
check("a little more", ["scroll -6"])
i.last["at"] = 0
check("again", None)
# everything that is not certain or may be hard to undo goes to Claude
for text in ("scroll down until you find the price", "undo the last three changes in the file", "click Send", "click delete all", "click News", "click Hello", "click Export", "click it",
             "type my name and press enter", "type the letter and then send it", "close all windows", "close this and open Paint", "copy this file to the desktop", "press send",
             "save workflow", "go back to the inbox", "minimize the risk"):
    check(text, None)
check("next tab", None, "notepad.exe")
check("undo", ["ctrl+z"], "notepad.exe")
check("close this", None)
check("close this", ["alt+f4"], "notepad.exe")
check("close this window", None, "desktop")
for text in ("type dir", "press enter", "click Save", "close this window", "paste", "scroll down"):
    check(text, "refused", "claude.exe")
    check(text, "refused", "windowsterminal.exe")

skills.SHORTCUTS = os.path.join(tempfile.mkdtemp(), "s.json")
skills.save_shortcut("Good morning!", "open Gmail")
ok = skills.shortcuts().get(skills.plain("good morning.")) == "open Gmail"
for say, do in (("stop", "x"), ("yes", "x"), ("hello", "Good morning"), ("loop", "loop"), ("nothing", "")):
    try:
        skills.save_shortcut(say, do)
        ok = False
    except ValueError:
        pass
skills.save_shortcut("good morning")
ok = ok and skills.shortcuts() == {}
bad += not ok
print("ok " if ok else "BAD", "own commands")
print("FAILED" if bad else "all pass", flush=True)
os._exit(bad > 0)
