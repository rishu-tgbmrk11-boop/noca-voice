"""Works in a real browser window and a real Windows app that stay behind yours, through the tools Claude uses. Your mouse and keyboard are never touched:
you can go on using the laptop meanwhile. Needs Chrome, Edge or Brave. Run: .venv\\Scripts\\python tests\\test_behind.py"""
import http.server, os, struct, subprocess, sys, tempfile, threading, time, urllib.parse
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.stdout.reconfigure(encoding="utf-8")
import hands as h, behind, browser
from PIL import Image

browser.PROFILE = os.path.join(tempfile.mkdtemp(), "profile")
h.mmap, h.signals = None, bytearray(32 + 320 * 180 * 3)
asked, answer, said, bad = [], ["User said YES to exactly this."], [], 0
h.ask_user = lambda a: (asked.append(a), answer[0])[1]


def never(*a, **k):
    raise AssertionError("the real mouse or keyboard was used")


h.do = h.paste = h.bring = never


class Page(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a): super().__init__(*a, directory=HERE)
    def log_message(self, *a): pass
    def do_GET(self):
        if self.path.startswith("/said?"):
            said.append(urllib.parse.unquote(self.path[6:]))
            self.send_response(204), self.end_headers()
        else:
            super().do_GET()


def command(c=[0]):
    c[0] += 1
    h.signals[:20] = struct.pack("5i", 1, 0, 0, c[0], 0)


def same(what, got, want):
    global bad
    bad += got != want
    print("ok " if got == want else "BAD", what, "|", str(got)[:150], flush=True)


def tried(f, *a, **k):
    try:
        r = f(*a, **k)
        return r if isinstance(r, str) else r[0] if isinstance(r, list) else "picture"
    except ValueError as e:
        return "NO: " + str(e)


def heard(what, seconds=3):
    end = time.time() + seconds
    while what not in said and time.time() < end:
        time.sleep(0.05)
    return what in said


u, fronts = behind.u32, []
if os.environ.get("CI"):                # nobody sits at a test machine: Notepad is the window of the user there
    pad = subprocess.Popen(["notepad.exe"])
    for _ in range(100):
        found = h.windows_called("Notepad")
        if found:
            break
        time.sleep(0.1)
    time.sleep(1)
    both = [u.GetWindowThreadProcessId(w, None) for w in (u.GetForegroundWindow(), found[0]) if w]
    me = behind.ctypes.windll.kernel32.GetCurrentThreadId()
    u.PeekMessageW(behind.ctypes.byref(behind.wintypes.MSG()), None, 0, 0, 0)
    [u.AttachThreadInput(me, t, True) for t in both], u.SetForegroundWindow(found[0]), [u.AttachThreadInput(me, t, False) for t in both]
    time.sleep(0.5)
mine, over = u.GetForegroundWindow(), threading.Event()
print(f"    in front: {h.owner(mine) if mine else 'nothing'} {behind.class_of(mine) if mine else ''}")


def watch():
    while not over.is_set():
        w = u.GetForegroundWindow()
        if w and behind.process(w) in (browser.own(), window[0]):
            fronts.append(time.time())
        time.sleep(0.005)


window = [0]
server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Page)
threading.Thread(target=server.serve_forever, daemon=True).start()
site = f"http://127.0.0.1:{server.server_port}/shop.html"

# ---- its own browser ----
command(); h.work_behind("browser"); began = time.time()
same("a page opens in the background", tried(h.open_website, site)[:28], "In the background: Test shop")
print(f"    started and opened in {time.time() - began:.1f} s")
time.sleep(1.5)
threading.Thread(target=watch, daemon=True).start()
began = time.time()
same("search and enter", (tried(h.do_steps, [{"do": "click_on", "name": "Search"}, {"do": "type", "text": "tea"}, {"do": "keys", "keys": ["enter"]}]).startswith("Done"), heard("searched tea")), (True, True))
print(f"    three steps in {time.time() - began:.1f} s")
h.do_steps([{"do": "click_on", "name": "Notes"}, {"do": "type", "text": "two\nlines"}, {"do": "click_on", "name": "Weekly"}, {"do": "click_on", "name": "Size"}, {"do": "type", "text": "large"}, {"do": "click_on", "name": "Save"}])
same("text, tick box, list and button", heard("saved: two\nlines / true / Large"), True)
h.click_on(["Size", "Medium", "Save"])
same("the choices of a list by name", (heard("saved: two\nlines / true / Medium"), next(i[1:3] for i in h.window_items() if i[0] == "Dropdown")), (True, ("Size", "Medium (of: Small | Medium | Large)")))
h.click_on(["Large"])
same("words instead of a picture, if they tell enough", "saved: two lines" in tried(h.click_on, ["Weekly", "Save"]) or "saved: two lines / false" in tried(h.look) or heard("saved: two\nlines / false / Large"), True)
same("a password field is left to the user", tried(h.do_steps, [{"do": "click_on", "name": "Password"}, {"do": "type", "text": "x"}])[-60:], h.LEAVE_SECRETS[-60:])
h.do_steps([{"do": "click_on", "name": "Message"}, {"do": "type", "text": "hello"}])
same("sending needs a yes", ("needs the user's yes" in tried(h.click_on, ["Send"]), heard("sent: hello", 0.5)), (True, False))
h.ask_permission("Send hello"); h.click_on(["Send"])
same("after the yes it is sent, once", (heard("sent: hello"), "needs the user's yes" in tried(h.click_on, ["Send"])), (True, True))
h.ask_permission("Delete the order"); h.click_on(["Delete"])
same("the page asks back, and that belongs to the same yes", (tried(h.click_on, ["OK"]).startswith("NO"), heard("deleted")), (False, True))
same("a button far down the page", (tried(h.click_on, ["Far down"]).startswith("NO"), heard("found the end")), (False, True))
same("parts of the page with their own tree", (tried(h.click_on, ["In the shadow"]).startswith("NO"), heard("shadow pressed")), (False, True))
same("a link that opens a new tab: goes on there", (h.click_on(["Details"]) and None, time.sleep(1), "page two" in h.read_window())[2], True)
same("reading", "Order form" in h.read_window(), True)
real_call = browser.Browser.call
browser.Browser.call = lambda self, m, *a, **k: (_ for _ in ()).throw(ValueError("The page does not answer.")) if m.startswith(("Page.captureS", "Input.dispatchM")) else real_call(self, m, *a, **k)
command(); h.work_behind("browser"); said.clear()
same("the screen is off, nothing is drawn: it goes on with the text", (tried(h.open_website, site)[:28], "no picture now" in tried(h.click_on, ["Save"]), heard("saved:  / false / Small")), ("In the background: Test shop", True, True))
browser.Browser.call, h.own_browser.blind = real_call, 0.0
command()
same("the next command is on the screen again", h.away(), None)
trail = [s for c in h.trail for s in h.trail[c]]
same("the way is known by names", ({"do": "click_on", "name": "Far down"} in trail, {"tool": "work_behind", "with": {"where": "browser"}} in trail), (True, True))

# ---- an ordinary app ----
state = os.path.join(tempfile.mkdtemp(), "state.txt")
app = subprocess.Popen(["powershell", "-NoProfile", "-STA", "-ExecutionPolicy", "Bypass", "-File", os.path.join(HERE, "window.ps1"), state], creationflags=subprocess.CREATE_NO_WINDOW)
window[0] = app.pid
told = lambda: open(state, encoding="utf-8-sig").read().strip() if os.path.exists(state) else ""
end = time.time() + 15
while not h.windows_called("Jarvis test window") and time.time() < end:
    time.sleep(0.2)
time.sleep(0.8)
real, h.owner = h.owner, lambda w: "testapp.exe" if behind.process(w) == app.pid else real(w)     # powershell itself is off limits
command()
same("an app window from behind", tried(h.work_behind, "Jarvis test window"), "In the background: Jarvis test window")
began = time.time()
h.do_steps([{"do": "click_on", "name": "Name"}, {"do": "type", "text": "Asha"}, {"do": "click_on", "name": "Weekly report"}, {"do": "click_on", "name": "Save"}]); time.sleep(0.3)
same("fill in and save", told(), "saved: Asha / True")
print(f"    four steps in {time.time() - began:.1f} s")
place = next(i[3:] for i in h.window_items() if i[1] == "Save"); os.remove(state)
h.click(*place); time.sleep(0.4)
same("a click by place", told(), "saved: Asha / True")
same("deleting needs a yes", "needs the user's yes" in tried(h.click_on, ["Delete"]), True)
h.ask_permission("Delete it"); h.click_on(["Delete"]); time.sleep(1); h.click_on(["Yes"]); time.sleep(0.5)
same("and the question box of the app", told(), "deleted")
same("what does not work from behind is said", ["NO: " in tried(f, *a) for f, a in ((h.press_keys, (["ctrl", "s"],)), (h.drag, (1, 2, 3, 4)))], [True, True])
command(); h.away()
app.kill()
over.set()
if mine:
    time.sleep(0.5)                     # an app may flash up for a moment, and is sent back at once
    same("your window stayed in front", (u.GetForegroundWindow() == mine, len(fronts) < 80 + 40 * behind.keeping["folded"]), (True, True))
now = u.GetForegroundWindow()
print(f"    {len(fronts)} of the looks, each 0.005 s, saw one of them in front; in the end: {h.owner(now) if now else 'nothing'} {behind.class_of(now) if now else ''}; given back {behind.keeping['given back']} times, folded {behind.keeping['folded']} times")
if os.environ.get("CI") or bad:
    print("   ", "\n    ".join(behind.keeping["trace"]))

# ---- what Claude never sees ----
im = Image.new("RGB", (200, 100), "white")
same("no hidden app open: the picture stays as it is", h.skills.cover(im) is im, True)
began = time.time(); [h.skills.cover(im) for _ in range(20)]
print(f"    looking for hidden windows takes {(time.time() - began) * 50:.1f} ms")
h.own_browser.close()
print(f"{bad} wrong" if bad else "all pass", flush=True)
os._exit(bad > 0)
