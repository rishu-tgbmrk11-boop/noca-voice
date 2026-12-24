"""Jarvis's tools on a real Android system. Only on an emulator without personal things: it presses real buttons.
With "names" it works as on a phone that does not let a computer touch the screen (Xiaomi)."""
import os, re, struct, sys, tempfile, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.stdout.reconfigure(encoding="utf-8")
import hands as h

P, bad, n = h.my_phone, 0, 0
P.hidden = lambda: []
P.how = "names" if "names" in sys.argv else ""
h.mmap, h.signals = None, bytearray(32 + 320 * 180 * 3)
answer, asked = ["User said YES to exactly this."], []
h.ask_user = lambda action: asked.append(action) or answer[0]


def command(c=[0]):
    c[0] += 1
    h.signals[:20] = struct.pack("5i", 1, 0, 0, c[0], 1)


def run(f, *a, **k):
    t = time.time()
    try:
        r = f(*a, **k)
        r = "\n".join(str(i) if isinstance(i, str) else "[picture]" for i in (r if isinstance(r, list) else [r]))
    except ValueError as e:
        r = "REFUSED " + str(e)
    took.append((time.time() - t, f.__name__))
    return r


def check(what, good, more=""):
    global bad, n
    n += 1
    bad += not good
    print("ok " if good else "BAD", what, f"({took[-1][0]:.1f} s)" if took else "", "" if good else "| " + str(more)[:900], flush=True)


took = []
P.start()
if not P.facts["model"].lower().startswith(("sdk", "android sdk")):
    sys.exit("This is not an emulator.")
P.adb("shell", "dumpsys battery reset; input keyevent KEYCODE_WAKEUP; wm dismiss-keyguard; settings put global low_power 0; am force-stop com.android.settings; am force-stop com.android.settings.intelligence; am force-stop com.android.messaging; dumpsys battery unplug")

command()
r = run(h.use_phone)
check("the phone is there", r.startswith("Phone") and "[picture]" in r, r)
r = run(h.open_app, "settings")
check("open an app", "Settings" in r, r)
r = run(h.scroll, 270, 700, "down", 5)
check("scroll", "Battery" in r or "Battery" in run(h.read_window), r)
r = run(h.click_on, ["Battery", "Battery Saver"])
check("two names at once", "REFUSED" not in r, r)
words = run(h.read_window)
switch = next((l for l in words.splitlines() if l.startswith("Checkbox")), "")
check("a switch says whether it is on", "= off" in switch, words)
r = run(h.click_on, [re.search(r'"(.*?)"', switch)[1]] if switch else ["x"])
time.sleep(0.5)
check("a switch is really switched", P.adb("shell", "settings get global low_power") == "1", r)
P.adb("shell", "settings put global low_power 0; dumpsys battery reset")
run(h.press_keys, ["home"])
command(); run(h.use_phone); run(h.open_app, "settings")
P.adb("shell", "am start -a android.settings.APP_SEARCH_SETTINGS")
P.adb("shell", "pm clear com.android.contacts")
run(h.open_app, "Contacts"); time.sleep(1.5)
r = run(h.look)
check("an app asks for a permission", "Permission question" in r, r)
r = run(h.click_on, ["Allow"])
check("that needs a yes", r.startswith("REFUSED") and "app a permission" in r, r)
run(h.ask_permission, "Let Contacts read your contacts?")
r = run(h.click_on, ["Allow"])
check("after a yes the app opens", "REFUSED" not in r, r)

command(); run(h.use_phone)
P.adb("shell", "am start -a android.intent.action.SENDTO -d sms:5550123"); time.sleep(3.5); P.words = None
r = run(h.read_window)
for skip in ("OK", "Skip", "Next", "Not now"):
    if f'"{skip}"' in r:
        run(h.click_on, [skip]); r = run(h.read_window)
field = next((l for l in r.splitlines() if l.startswith("Input")), "")
check("a chat with a field", "REFUSED" not in r and field, r)
run(h.click, *map(int, field.rsplit(" ", 1)[-1].split(",")))      # the button beside it has the same name
run(h.press_keys, ["ctrl", "a"])                                  # there may be an old draft
r = run(h.type_text, "नमस्ते, I'll be 10 minutes late 😀")
now = run(h.read_window)
check("Hindi and emoji are typed", "नमस्ते, I'll be 10 minutes late 😀" in now, now)
send = next((re.search(r'"(.*?)"', l)[1] for l in now.splitlines() if l.startswith("Button") and "send" in l.lower()), "")      # here an unnamed thing lies on the real button
r = run(h.click_on, [send])
check("sending needs a yes", r.startswith("REFUSED") and "ask_permission" in r, (send, r, now))
answer[0] = "User said NO. Do not do it."
run(h.ask_permission, "Send it to 5550123?")
check("after a no it stays unsent", "said no" in run(h.click_on, [send]))
command(); run(h.use_phone); answer[0] = "User said YES to exactly this."
run(h.ask_permission, "Send it to 5550123?")
r = run(h.click_on, [send])
time.sleep(0.8)
check("after a yes it is sent", "REFUSED" not in r and "नमस्ते" in run(h.read_window), r)

r = run(h.close_up, 270, 300)
check("a closer look", "Image" in str(type(h.close_up(270, 300))) and "REFUSED" not in r, r)
d = tempfile.mkdtemp()
h.skills.FOLDERS["downloads"] = d
P.adb("shell", "mkdir -p /sdcard/DCIM/Camera; for i in 1 2 3; do screencap -p /sdcard/DCIM/Camera/IMG_$i.png; sleep 1; done", seconds=30)
r = run(h.phone_files, "photo", 2)
check("the newest photos", sorted(os.listdir(os.path.join(d, "From phone"))) == ["IMG_2.png", "IMG_3.png"], r)
r = run(h.phone_files, "photo", 1)
check("nothing is replaced", "IMG_3 (2).png" in r, r)
f = os.path.join(d, "my note's file.txt")
open(f, "w").write("hi")
r = run(h.phone_files, to_phone=f)
check("a file to the phone", "Copied" in r and "hi" == P.adb("shell", "cat /sdcard/Download/my*note*"), r)
P.adb("shell", "rm /sdcard/Download/my* /sdcard/DCIM/Camera/IMG_*")

P.adb("shell", "input keyevent KEYCODE_SLEEP"); time.sleep(1.2)
command()
check("it wakes the phone", "[picture]" in run(h.use_phone))
P.adb("shell", "locksettings set-disabled false; locksettings set-pin 1234; input keyevent KEYCODE_SLEEP"); time.sleep(1.5)
command()
r = run(h.use_phone)
check("a locked phone is left to the user", "REFUSED The phone is locked" in r, r)
P.adb("shell", "locksettings clear --old 1234; input keyevent KEYCODE_SLEEP; sleep 1; input keyevent KEYCODE_WAKEUP; sleep 1; wm dismiss-keyguard; sleep 1; input keyevent KEYCODE_HOME; locksettings set-disabled true"); time.sleep(1)
if not P.how:
    command(); run(h.use_phone); run(h.press_keys, ["home"])
    r = run(h.drag, 270, 900, 270, 200)
    check("dragging", "REFUSED" not in r, r)
# On a second screen that the user does not see. What they see must stay the same all the time.
P.adb("shell", "am force-stop com.android.settings; am start -a android.settings.SETTINGS; sleep 2; input keyevent KEYCODE_HOME; am force-stop com.android.messaging; sleep 1")
seen = lambda: [t for t in P.tasks() if t[1] == 0 and t[3]]
before = seen()
command()
r = run(h.use_phone, behind=True)
check("a screen of its own on the phone", "still empty" in r and P.behind, r)
r = run(h.open_app, "settings")
check("an app that was open already comes there", "second screen: Settings" in r and "[picture]" in r and seen() == before, (r, seen()))
r = run(h.click_on, ["Search Settings"]), run(h.type_text, "battery")
check("click and type there", "battery" in (r[1] + str(P.elements())).lower() and "REFUSED" not in r[1] and seen() == before, r)
r = run(h.phone_do, "settings", "dark theme")
check("straight to a page of the settings", "ark theme" in r and seen() == before, r)
r = run(h.phone_do, "message", number="555 0123", text="On my way")
check("a message that is written already", ("On my way" in " ".join(str(i) for i in P.elements())) and seen() == before, r)
answer[0] = "User said NO."
r = run(h.click_on, ["Send Message"])
check("there, too, sending needs a yes", "REFUSED" in r and "yes" in r, r)
command()
r = run(h.use_phone, behind=True)
check("the next command finds it as it was", "Messaging" in r, r)
r = run(h.close_up, 270, 600)
check("a close look there", "[picture]" in r and "REFUSED" not in r, r)
P.adb("shell", "cmd notification post -S bigtext -t Shop t1 'Your OTP is 482 913 today'")
r = run(h.phone_do, "notifications")
check("what the phone has to say, without codes", "Shop" in r and "hidden code" in r and "913" not in r, r)
P.ask("clipboard", text="from the phone")
h.skills.clipboard, kept = (lambda w=None: kept.append(w) if w else "from the laptop"), []
r = run(h.phone_do, "paste"), run(h.phone_do, "copy"), P.ask("clipboard").get("text")
check("the clipboard goes both ways", kept == ["from the phone"] and r[2] == "from the laptop", r)
command()
r = run(h.use_phone)
check("back on the screen of the user, and it is as it was", not P.behind and "second screen" not in r and seen() == before, (r, seen(), before))
P.close()
print(f"{bad} wrong of {n}" if bad else f"all {n} checks pass on the real system{' by names only' if P.how else ''}")
sys.exit(bool(bad))
