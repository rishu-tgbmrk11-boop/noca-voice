"""The phone in Jarvis's tools: what needs a yes, what is off limits, and that names and pictures fit. With a pretend phone; with --real on a connected one (use an emulator)."""
import os, queue, struct, subprocess, sys, threading
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.stdout.reconfigure(encoding="utf-8")
import hands as h, phone

HERE = os.path.dirname(os.path.abspath(__file__))
P, bad, n = h.my_phone, 0, 0
P.hidden = lambda: ["diary"]
h.mmap, h.signals = None, bytearray(32 + 320 * 180 * 3)
phone.adb_path = lambda: "adb"
broken = []


def start():
    """In the place of adb: the pretend phone."""
    if P.alive():
        return
    P.serial = "pretend"
    P.p = subprocess.Popen([sys.executable, os.path.join(HERE, "fake_phone.py")], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=dict(os.environ, PYTHONUTF8="1"))
    P.answers, P.noise = queue.Queue(), []

    def read(p=P.p, q=P.answers):
        for line in p.stdout:
            q.put(line)
        q.put(None)
    threading.Thread(target=read, daemon=True).start()
    P.facts = P.hear(10)
    P.fit(P.facts)


P.start = start
P.shell = lambda *w: P.ask("test open", app=w[w.index("-n") + 1].split("/")[0]) if "-n" in w else broken.append(w)


def command(c=[0]):
    c[0] += 1
    h.signals[:20] = struct.pack("5i", 1, 0, 0, c[0], 1)
    h.yes.update(command=None, left=0, no=False)


def check(what, good, more=""):
    global bad, n
    n += 1
    if not good:
        bad += 1
        print("BAD", what, "|", str(more)[:300])


def run(f, *a, **k):
    try:
        r = f(*a, **k)
        return "\n".join(str(i) if isinstance(i, str) else "[picture]" for i in (r if isinstance(r, list) else [r]))
    except ValueError as e:
        return "REFUSED " + str(e)


did = lambda: P.ask("test did")["did"]
answer = ["User said YES to exactly this."]
h.ask_user = lambda action: answer[0]

command()
r = run(h.use_phone)
check("it starts with a picture", "Phone: Home" in r and "[picture]" in r, r)
r = run(h.open_app, "chat")
check("open an app by name", "Phone: Chat" in r, r)
r = run(h.read_window)
check("exact words with places of the picture", 'Input "Message"' in r and "270,208" in r, r)
check("an unnamed button is not offered", 'Button ""' not in r, r)
run(h.click_on, ["Message"])
r = run(h.type_text, "नमस्ते, I'll be late")
check("any language can be typed", "नमस्ते" in r and did()[-1] == "typed नमस्ते, I'll be late", r)
r = run(h.click_on, ["Send"])
check("sending needs a yes", r.startswith("REFUSED") and "ask_permission" in r and did() == [], r)
run(h.ask_permission, "Send it to Dad?")
r = run(h.click_on, ["Send"])
check("after a yes it is sent", "send" in did(), r)
check("one yes is for one message", run(h.click_on, ["Send"]).startswith("REFUSED") and did() == [])
check("nor through something that lies on the button", run(h.click_on, ["self send icon"]).startswith("REFUSED") and run(h.click, 270, 282).startswith("REFUSED") and did() == [])
check("calling somebody needs a yes too", "calls somebody" in run(h.click_on, ["Voice call"]) and did() == [])
command()
r = run(h.read_window)
check("the next command starts on the laptop again", h.away() is None)

command()
run(h.use_phone); run(h.open_app, "settings")
r = run(h.click_on, ["Battery saver"])
check("changes are told in words", "Battery saver" in r and "= on" in r and "[picture]" not in r, r)
did()
run(h.click_on, ["Screen lock password"])
check("no typing into password fields", "Nothing was typed" in run(h.type_text, "1234") and not any("typed" in d for d in did()))
r = run(h.do_steps, [{"do": "keys", "keys": ["home"]}, {"do": "click_on", "name": "Chat"}, {"do": "click_on", "name": "Message"}, {"do": "type", "text": "ok"}])
check("several steps at once", did() == ["key home", "Chat", "Message", "typed ok"], r)
r = run(h.click, 270, 480, button="right")
check("places fit the phone", did() == ["tap 540 960"], r)
r = run(h.scroll, 270, 600, "down")
check("scrolling", did() == ["scroll 540 1200"], r)

command()
run(h.use_phone); run(h.open_app, "Camera")
check("an app's question for a permission needs a yes", run(h.click_on, ["While using the app"]).startswith("REFUSED") and did() == [])
check("refusing it does not", not run(h.click_on, ["Don't allow"]).startswith("REFUSED"))
for name in ("PhonePe", "Bitwarden", "Diary"):
    command(); run(h.use_phone)
    check(name + " is not opened", run(h.open_app, name).startswith("REFUSED"))
for app in ("com.phonepe.app", "org.diary"):
    command()
    P.ask("test open", app=app); P.words = None
    r = run(h.use_phone) + run(h.look) + run(h.read_window) + run(h.close_up, 100, 100)
    check(app + " is never shown, even if it is open", "SECRET" not in r and "[picture]" not in r and "REFUSED" in r, r)
P.ask("test open", app="home"); P.words = None
command()
run(h.use_phone)
r = run(h.open_app, "Spotfy")
check("an app that is missing", "No app on the phone is called" in r and "Camera" in r, r)
check("websites open on the phone", run(h.open_website, "https://example.org").count("REFUSED") == 0 and broken and broken[-1][-1] == "https://example.org", broken)
check("other kinds of addresses do not", run(h.open_website, "intent://x").startswith("REFUSED"))
run(h.click_on, ["Chat"])
trail = h.trail[h.signal()[3]]
check("its steps can be saved as a routine", {"tool": "use_phone", "with": {}} in trail and {"do": "click_on", "name": "Chat"} in trail, trail)
P.ask("test open", app="home"); command()
check("and done again without the AI", h.replay([{"tool": "use_phone", "with": {}}, {"do": "click_on", "name": "Chat"}, {"do": "click_on", "name": "Message"}]) is None and did()[-2:] == ["Chat", "Message"])
real = P.wake
P.wake = lambda: (_ for _ in ()).throw(ValueError(phone.HELP["locked"]))
command()
r = run(h.use_phone)
check("a locked phone is said", "locked" in r, r)
did()
r = [run(h.open_app, "Chat"), run(h.click_on, ["Send"]), run(h.type_text, "x"), run(h.press_keys, ["enter"]), run(h.click, 5, 5), run(h.look), run(h.open_website, "https://example.org")]
check("what was meant for the phone does not happen on the laptop", all("the phone is not ready" in x for x in r) and did() == [], r)
P.wake = real
P.p.kill(); P.p.wait(); command()
check("a lost connection is said, and then it connects again", "REFUSED" not in run(h.use_phone) or "REFUSED" not in run(h.use_phone))
s = phone.Phone()
s.adb = lambda *a, **k: "List of devices attached\nABC\tunauthorized"
try:
    s.find(); r = ""
except ValueError as e:
    r = str(e)
check("a phone that waits for the user", "Allow USB debugging" in r, r)
s.adb = lambda *a, **k: "List of devices attached\nadb-1a2b-Xy (2)._adb-tls-connect._tcp\tdevice\n192.168.1.7:5555\tdevice\nABC\tdevice"
s.find()
check("a cable comes first", s.serial == "ABC", s.serial)
s.adb = lambda *a, **k: "List of devices attached\nadb-1a2b-Xy (2)._adb-tls-connect._tcp\tdevice"
s.find(); s.start = lambda: None
check("a phone linked by Android's own wireless debugging", s.serial.startswith("adb-1a2b-Xy (2)") and "already works without" in s.without_cable(), s.serial)
quoted = []
s.adb = lambda *a, **k: quoted.append(a) or ""
s.shell("am", "x'; reboot; '")
check("nothing can become a second command on the phone", quoted == [("shell", "'am' 'x'\\''; reboot; '\\'''")], quoted)
P.close()
print(f"{bad} wrong" if bad else f"all {n} phone checks pass")
sys.exit(bool(bad))
