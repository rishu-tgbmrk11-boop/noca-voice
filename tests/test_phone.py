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
    P.serial, P.pays = "pretend", set()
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
P.shell = lambda *w: "" if "package" in w else P.ask("test open", app=w[w.index("-n") + 1].split("/")[0]) if "-n" in w else broken.append(w)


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

# its own screen on the phone, which the user does not see
open_there, moves, real_adb = [], [], P.adb
def adb(*a, **k):
    if a[1:] and a[1].startswith("cmd activity stack list"):
        return "\n".join(f"RootTask id={n} bounds=[0,0][1080,2400] displayId={screen} userId=0\n  taskId={n}: {app}/.Main bounds=[0,0][1080,2400] userId=0 visible={'true' if seen else 'false'} topActivity=x" for n, screen, app, seen in open_there)
    if a[1:] and "move-stack" in a[1]:
        moves.append(a[1].split()[-2:])
        open_there[:] = [(n, int(moves[-1][1]) if n == int(moves[-1][0]) else s, app, seen) for n, s, app, seen in open_there]
    return ""
P.adb, started = adb, P.shell
def starts(*w):
    if "package" in w:
        return ""
    open_there.append((90 + len(open_there), P.behind if "--display" in w else 0, w[w.index("-n") + 1].split("/")[0] if "-n" in w else "org.chat", True))
    return started(*w)
P.shell = starts
command()
did()
r = run(h.use_phone, behind=True)
check("it can work on a screen of its own", "second screen is still empty" in r and "screen True" in did(), r)
open_there[:] = [(1, 0, "launcher", True), (2, 0, "org.chat", False)]
r = run(h.open_app, "Chat")
check("an app that is open already is moved there first, so it never comes up in front of the user", moves[:1] == [["2", "7"]] and "second screen" in r, (moves, r))
check("there, too, sending needs a yes", "REFUSED" in run(h.click_on, ["send"]), "")
open_there[:] = [(1, 0, "com.android.settings", True)]
r = run(h.open_app, "Settings")
check("an app that the user has open is left alone", "The user has this app open" in r, r)
mic, field, other = ("Button", "Voice message, button", "", (9, 9, 5, 5)), ("Input", "entry", "", (1, 1, 5, 5)), ("Button", "Message", "", (2, 2, 5, 5))
real_items, patient, h.patience = P.elements, h.patience, -1
def named(items, name):
    P.elements = lambda everything=False: items
    try:
        return h.find_named(P, name)[0][1]
    except ValueError as e:
        return str(e)[:26]
check("the field for a message is never the button that records a voice message", named([mic, field], "Message") == "entry" and named([mic], "Message").startswith("Nothing there is called") and named([mic, other], "Message") == "Message")
check("but a voice message can be asked for", named([mic, field], "Voice message") == mic[1])
P.elements, h.patience = real_items, patient
open_there[:] = [(1, 0, "launcher", True), (5, 0, "org.chat", False), (6, 7, "org.chat", True)]
gone, start_it = [], P.shell
P.shell = lambda *w: (gone.append(w[-1]), open_there.__setitem__(slice(None), [t for t in open_there if str(t[0]) != w[-1]])) if "remove" in w else start_it(*w)
r = run(h.phone_do, "close", "Chat")
check("an app is closed in one step, everywhere", r == "Chat is closed on the phone." and gone == ["5", "6"] and "not open" in run(h.phone_do, "close", "Chat"), (r, gone))
check("a money app is not even closed", "REFUSED" in run(h.phone_do, "close", "PhonePe"))
P.shell = start_it
lost = P.shell
P.shell = lambda *w: open_there.append((55, 0, "org.chat", True))      # an app that ignores where it was started
open_there[:], moves[:] = [(1, 0, "launcher", True)], []
P.launch_app("org.chat", "-n", "org.chat/.Main")
check("one that comes up in front of the user is taken away at once", moves == [["55", "7"]], moves)
P.shell = lost
r = run(h.phone_do, "message", text="hi")
check("a message needs a number", "number is missing" in r, r)
r = run(h.phone_do, "dance")
check("only what is there", "what is one of" in r, r)
h.skills.clipboard, kept = (lambda w=None: kept.append(w) if w else "from the laptop"), []
r = run(h.phone_do, "copy"), P.ask("clipboard")["text"], run(h.phone_do, "paste")
check("the clipboard goes both ways, and the AI does not read it", r[1] == "from the laptop" and kept == ["from the laptop"] and "from the laptop" not in r[2], r)
note = lambda app, title, words, more="": f"""NotificationRecord(0x1: pkg={app} user=UserHandle{{0}} id=1 key=0|{app}|1: Notification(channel=x flags={more} color=0))\r
      mCreationTimeMs=1000\r
      extras={{\r
                android.title=String ({title})\r
                android.reduced.images=Boolean (true)\r
                android.text=String ({words})\r
      }}\r
"""
was = P.adb, P.serial, P.pays, P.shell
P.pays, P.serial, P.shell = None, "x", lambda *w: phone.Phone.shell(P, *w)
P.adb = lambda *a, **k: "2 activities found:\n  Activity #0:\n    priority=0\n    org.unknown/.Pay\n    com.whatsapp/.Pay\n" if "query-activities" in str(a) else ""
def refused(package, label=""):
    try:
        P.allowed(package, label)
    except ValueError as e:
        return "money app" in str(e)
check("an app that takes payments is blocked, also if nobody knows its name", refused("org.unknown", "Sunny") and not refused("com.whatsapp", "WhatsApp") and not refused("org.chat", "Chat"))
says = {"resolve-activity": "priority=0\nandroid/com.android.internal.app.MiuiResolverActivity\n", "query-activities": "  com.other.mail/.Write\n  com.google.android.gm/.ComposeActivityGmail\n"}
P.adb = lambda *a, **k: next((v for w, v in says.items() if w in str(a)), "")
check("where the phone would ask which app, a usual one is taken", P.taker("-d", "mailto:a@example.com") == "com.google.android.gm")
says["query-activities"] = "  com.other.mail/.Write\n  com.third.mail/.Write\n"
check("and if none is usual, the phone asks", P.taker("-d", "mailto:a@example.com") is None)
P.adb = lambda *a, **k: ""
r = run(P.form, "settings", "data usage")
check("a page that this phone does not have is said, with the way to find it", "REFUSED" in r and "search" in r, r)
P.adb = lambda *a, **k: "org.unknown/.Pay\n"
try:
    P.open("https://sunny.example/pay"); opened = True
except ValueError:
    opened = False
check("a link does not open a money app either", not opened)
P.adb, P.serial, P.pays, P.shell = was
P.adb = lambda *a, **k: "".join([note("org.chat", "Dad", "Are you (both) coming?"), note("org.chat", "Shop", "Your OTP is 482913"), note("com.phonepe.app", "PhonePe", "You got 500"), note("org.diary", "Diary", "SECRET"), note("org.chat", "2 new", "x", "GROUP_SUMMARY")])
r = run(h.phone_do, "notifications")
check("it reads the notifications aloud, without codes, money and hidden apps", "Dad: Are you (both) coming?" in r and "482913" not in r and "hidden code" in r and "500" not in r and "SECRET" not in r and "2 new" not in r, r)
P.adb, P.shell = real_adb, started
command()
r = run(h.use_phone)
check("and back to the screen of the user", "second screen" not in r and not P.behind, r)
command()
P.p.kill(); P.p.wait(); command()
check("a lost connection is said, and then it connects again", "REFUSED" not in run(h.use_phone) or "REFUSED" not in run(h.use_phone))
import tempfile
phone.KNOWN = os.path.join(tempfile.mkdtemp(), "phone.json")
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
check("a phone linked by Android's own wireless debugging", s.serial.startswith("adb-1a2b-Xy (2)"), s.serial)
phone.json.dump({"linked": True, "last": "192.168.1.7:41234"}, open(phone.KNOWN, "w")); done = []
s.adb = lambda *a, **k: done.append(a) or ("connected to 192.168.1.7:5555" if a[0] == "connect" else "")
r = s.without_cable()
check("a second way in, for when Wireless debugging switches itself off", ("tcpip", "5555") in done and ("connect", "192.168.1.7:5555") in done and phone.json.load(open(phone.KNOWN)) == {"linked": True, "last": "192.168.1.7:41234", "at": "192.168.1.7:5555"}, (r, done))
s.serial = "192.168.1.7:5555"
check("it is not opened twice", "already works" in s.without_cable())
s.adb = lambda *a, **k: "List\nadb-1a2b-Xy\t_adb-tls-connect._tcp\t192.168.1.20:41999" if a[0] == "mdns" else "List of devices attached\nadb-1a2b-Xy._adb-tls-connect._tcp\tdevice"
s.find()
check("and follows the phone to a new address", phone.json.load(open(phone.KNOWN))["at"] == "192.168.1.20:5555")
phone.json.dump({"linked": True}, open(phone.KNOWN, "w"))
def failed(p, *a):
    try:
        p.find(*a)
    except ValueError as e:
        return next(k for k, v in phone.HELP.items() if v == str(e))
calls = []
def sleeping(*a, **k):
    calls.append(a)
    if a == ("mdns", "services") and sum(c == a for c in calls) >= 3:
        return "List\nadb-1a2b-Xy\t_adb-tls-connect._tcp\t192.168.1.7:41234"
    return "List of devices attached" + ("\n192.168.1.7:41234\tdevice" if ("connect", "192.168.1.7:41234") in calls else "")
s = phone.Phone(); s.adb = lambda *a, **k: "List of devices attached"
check("a linked phone that sleeps is not to be set up again", failed(s, 0) == "asleep" and "need not be set up again" in phone.HELP["asleep"])
s.adb = sleeping
check("when it wakes up, it is found", failed(s) is None and s.serial == "192.168.1.7:41234", s.serial)
phone.json.dump({"linked": True, "last": "192.168.1.7:40000"}, open(phone.KNOWN, "w")); calls.clear()
s.adb = lambda *a, **k: calls.append(a) or "List of devices attached" + ("\n192.168.1.7:40000\tdevice" if ("connect", "192.168.1.7:40000") in calls else "")
last = lambda: phone.json.load(open(phone.KNOWN)).get("last")
check("one that does not announce itself is found at its last address", failed(s, 0) is None and last() == "192.168.1.7:40000", calls)
s.adb = lambda *a, **k: "List\nadb-9-z\t_adb-tls-connect._tcp\t192.168.1.3:1111\nadb-1a2b-Xy\t_adb-tls-connect._tcp\t192.168.1.8:41999" if a[0] == "mdns" else "List of devices attached\nadb-1a2b-Xy._adb-tls-connect._tcp\tdevice"
check("its new address is remembered", failed(s, 0) is None and last() == "192.168.1.8:41999", last())
s.adb = lambda *a, **k: "42000\n    inet 192.168.1.9/24" if a[0] == "shell" else "List of devices attached" + ("" if a[0] == "mdns" else "\nadb-1a2b-Xy._adb-tls-connect._tcp\tdevice")
check("also when only the phone itself knows it", failed(s, 0) is None and last() == "192.168.1.9:42000", last())
calls.clear(); s.adb = lambda *a, **k: calls.append(a) or "List of devices attached"
check("else adb starts afresh, once", failed(s, 3) == "asleep" and calls.count(("kill-server",)) == 1, calls)
os.remove(phone.KNOWN); s.adb = lambda *a, **k: "List of devices attached"
check("one that was never here has to be set up", failed(s) == "none")
said, told = iter(["", "", "{0}\t_adb-tls-pairing._tcp\t192.168.1.9:4711"]), []
s = phone.Phone()
class Window:
    def __init__(self, a, **k): told.append(a[-1])
    poll = kill = lambda self: None
real_open, phone.subprocess.Popen = phone.subprocess.Popen, Window
s.adb = lambda *a, **k: next(said, "").format(told[0].split(";")[1][2:]) if a[:2] == ("mdns", "services") else told.append(a) or "Successfully paired to x" if a[0] == "pair" else "List of devices attached\nadb-77-x._adb-tls-connect._tcp\tdevice"
phone.time.sleep, real_sleep = (lambda t: None), phone.time.sleep
s.pair()
phone.subprocess.Popen, phone.time.sleep = real_open, real_sleep
check("a phone that scans the code is linked", told[0].startswith("WIFI:T:ADB;S:noca-") and told[1] == ("pair", "192.168.1.9:4711", told[0].split("P:")[1].rstrip(";")) and s.serial.startswith("adb-77"), told)
quoted = []
s.adb = lambda *a, **k: quoted.append(a) or ""
s.shell("am", "x'; reboot; '")
check("nothing can become a second command on the phone", quoted == [("shell", "'am' 'x'\\''; reboot; '\\'''")], quoted)
P.close()
print(f"{bad} wrong" if bad else f"all {n} phone checks pass")
sys.exit(bool(bad))
