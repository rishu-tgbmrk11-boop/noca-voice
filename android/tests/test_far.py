"""The page "My laptop" of the Android app, on an emulator, against the real remote.py of the laptop. Only the relay and what the laptop does are pretended.
Start an emulator without personal things on it, then: python android/tests/test_far.py path/to/app-debug.apk [--live]"""
import os, re, sys, tempfile, threading, time
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [HERE, ROOT, os.path.join(ROOT, "tests")]
sys.stdout.reconfigure(encoding="utf-8")
import phone, relay, remote as r

APP = "io.github.rishu_tgbmrk11_boop.nocavoice" + ("" if "--release" in sys.argv else ".test")
P, bad, n = phone.Phone(), 0, 0
r.KNOWN = os.path.join(tempfile.mkdtemp(), "phones.bin")
r.log = lambda *a: None
S = relay.Server()
app = relay.App(r, S.base); R = app.remote; R.locked = lambda: False


def check(what, good, more=""):
    global bad, n
    n += 1
    bad += not good
    print("ok " if good else "BAD", what, "" if good else "| " + str(more)[:900], flush=True)


def lines():
    P.loaded(0.6)
    return " / ".join(f"{i[0]} {i[1]}" + (f" = {i[2]}" if i[2] else "") for i in P.elements())


def until(words, seconds=10):
    end = time.time() + seconds
    while True:
        l = lines()
        if words in l or time.time() > end:
            return l


def tap(name, kinds=("Button",), seconds=8):
    end = time.time() + seconds
    while True:
        P.loaded(0.5)
        hit = next((i for i in P.elements() if i[0] in kinds and name.lower() in i[1].lower()), None)
        if hit:
            return P.press(hit)
        if time.time() > end:
            raise SystemExit(f"Not there: {name!r}. The screen: {lines()}")


def wait(f, seconds=10):
    end = time.time() + seconds
    while not f() and time.time() < end:
        time.sleep(0.05)
    return f()


def tell(words):
    tap("", ("Input",))
    P.type(words)
    tap("Do it")


def open_code(code):
    P.adb("shell", f"am start -a android.intent.action.VIEW -c android.intent.category.BROWSABLE -d 'nocavoice://link/{code}' -p {APP}")


P.start()
if not P.facts["model"].lower().startswith(("sdk", "android sdk")):
    sys.exit("This is not an emulator.")
P.adb("shell", "input keyevent KEYCODE_WAKEUP; wm dismiss-keyguard")
P.adb("uninstall", APP)
said = P.adb("install", "-r", sys.argv[1], seconds=90)
P.adb("shell", f"pm grant {APP} android.permission.POST_NOTIFICATIONS; am start -n {APP}/noca.MainActivity")
check("also somebody who only wants the laptop finds it, without the three steps", "Only want to control your laptop?" in until("Only want") or P.scroll(270, 800, "down", 8) or "Only want" in until("Only want"), said)

R.begin()
L = R.pair()
code = L["text"].split("#")[1].split(".")[0] + "." + r.b64(S.base.replace("127.0.0.1", "10.0.2.2").encode())
open_code("not-a-code"); until("Link with a laptop?"); tap("Link it")
check("a wrong code is refused", "not a code of noca-voice" in until("not a code"), lines())
open_code(code)
l = until("Link with a laptop?")
check("the code asks first, and says what that means", "just opened this code on your own laptop" in l and L["state"] == "show", l)
tap("Link it")
check("the phone shows the same six digits as the laptop", wait(lambda: L["state"] == "check") and L["digits"] in until(L["digits"]), (L["state"], L["digits"], lines()))
check("the laptop knows the name of the phone", len(L["phone"]) > 3, L["phone"])
R.confirm(True)
l = until("It is on.")
check("after the yes on the laptop it is linked", "It is on." in l and "Speak" in l and R.links, l)

if "--live" not in sys.argv:            # only the part where the words come one by one
    tell("open my resume")
    check("a command arrives on the laptop", wait(lambda: app.did == ["open my resume"]), app.did)
    R.now["told"] = 0; R.step("Opening the folder")
    check("the phone shows what the laptop is doing", "Opening the folder" in until("Opening the folder"), lines())
    got = []
    threading.Thread(target=lambda: got.append(app.question("Open Resume.pdf from Downloads?", 30)), daemon=True).start()
    check("its question comes up with Yes and No", all(w in until("Open Resume.pdf") for w in ("Open Resume.pdf from Downloads?", "Button Yes", "Button No")), lines())
    tap("Yes")
    check("the yes arrives", wait(lambda: got == [(True, True)]), got)
    app.end.set()
    check("the answer is shown", "It is done." in until("It is done."), lines())

    tell("a long task"); wait(lambda: R.now); until("Your laptop is on it"); tap("Stop")
    check("Stop stops the laptop", wait(lambda: app.stopped == 1) and "Stopped." in until("Stopped."), (app.stopped, lines())); app.stopped = 0

    import skills
    from PIL import Image, ImageDraw, ImageGrab
    im = Image.new("RGB", (1920, 1080), "white"); ImageDraw.Draw(im).rectangle((0, 0, 1920, 500), fill=(255, 0, 0))
    ImageGrab.grab, skills.cover = lambda **k: im, lambda x: x
    tap("Show me its screen")
    check("the picture of the laptop arrives", "The screen of your laptop" in until("The screen of your laptop"), lines())
    box = next(i[3] for i in P.elements(True) if "screen of your laptop" in i[1])
    got_red = P.photo().crop(box).resize((1, 4)).getpixel((0, 0))
    check("and shows it", got_red[0] > 200 and got_red[1] < 90, (got_red, box))

    tell("write to Meera"); wait(lambda: R.now)
    P.keys(["home"]); time.sleep(1); got.clear()
    threading.Thread(target=lambda: got.append(app.question("Send it to Meera?", 30)), daemon=True).start()
    check("with the app closed, the question comes as a notification", wait(lambda: any("laptop asks" in t and "Send it to Meera?" in x for _, t, x, _ in P.notifications()), 12), P.notifications())
    P.adb("shell", f"am start -n {APP}/noca.MainActivity --ez laptop true"); until("Send it to Meera?"); tap("No")
    check("a no is a no", wait(lambda: got == [(True, False)]), got)
    P.keys(["home"]); time.sleep(0.6); app.end.set()
    check("and so does the answer", wait(lambda: any("It is done." in t + x for _, t, x, _ in P.notifications()), 12), P.notifications())

    P.adb("shell", f"am start -n {APP}/noca.MainActivity --ez laptop true"); until("It is on."); tell("while you are away"); wait(lambda: R.now); until("on it")
    P.adb("shell", f"am force-stop {APP}"); app.end.set(); wait(lambda: not R.now); time.sleep(1)
    P.adb("shell", f"am start -n {APP}/noca.MainActivity --ez laptop true")
    check("an answer that came while the app was closed is there afterwards", "It is done." in until("It is done.", 15), lines())

    S.cut(); time.sleep(1); tell("after a break")
    check("it works again after a broken connection", wait(lambda: app.did[-1] == "after a break", 20), app.did[-2:]); app.end.set(); until("It is done.")
    R.locked = lambda: True; tell("something")
    check("a locked laptop says so", "is locked" in until("is locked"), lines()); R.locked = lambda: False
    S.lose = 2; tell("lost twice")
    check("a command that gets lost on the way is sent again, and done once", wait(lambda: app.did[-1] == "lost twice", 25) and app.did.count("lost twice") == 1, app.did[-3:]); app.end.set(); time.sleep(1)
    links, R.links = R.links, []; time.sleep(0.2); S.cut(); time.sleep(1.5); tell("is anybody there")
    check("a laptop that is off is said", "does not answer" in until("does not answer", 30), lines()); R.links = links
    threading.Thread(target=R.listen, args=(links[0],), daemon=True).start()

    secret = P.adb("shell", f"run-as {APP} cat shared_prefs/noca.xml") if APP.endswith(".test") else ""
    check("the keys lie encrypted on the phone", not any(links[0][k] in secret for k in ("up_key", "down_key", "up_topic")), secret[:300])
    check("nothing readable went through the relay", not any(w in str(S.all) for w in ("resume", "Meera", "Jarvis")))
    if APP.endswith(".test"):            # the way of the floating button: an AI is chosen (which is never asked here), and the accessibility service is on
        P.adb("shell", f"am force-stop {APP}; run-as {APP} sed -i 's#</map>#<string name=\"kind\">own</string><string name=\"address\">http://10.0.2.2:9/v1</string><string name=\"model\">none</string></map>#' shared_prefs/noca.xml")
        P.adb("shell", f"settings put secure enabled_accessibility_services {APP}/noca.Hands; settings put secure accessibility_enabled 1; sleep 3; am start -n {APP}/noca.MainActivity")
        until("What should I do?"); tap("", ("Input",)); P.type("On my laptop, open Paint"); tap("Do it")
        check("\"on my laptop\" goes to the laptop from everywhere, and only what it should do", wait(lambda: app.did[-1] == "open Paint"), (app.did[-2:], lines()))
        got.clear(); threading.Thread(target=lambda: got.append(app.question("Close the old one?", 40)), daemon=True).start()
        until("Close the old one?"); tap("Yes")
        check("its question stands above whatever is open", wait(lambda: got == [(True, True)]), (got, lines()))
        app.end.set()
        check("and the answer comes back", wait(lambda: any("It is done." in t + x for _, t, x, _ in P.notifications()), 12), P.notifications())


def words_live():
    """The user speaks, and the laptop hears every word at once: first straight, as in the same Wi-Fi, and then through the relay."""
    import socket
    import test_app as T
    T.P = P
    check("this virtual phone can have pretend ears", T.pretend_ears())
    P.adb("shell", f"pm grant {APP} android.permission.RECORD_AUDIO; run-as {APP} sh -c 'mkdir -p files; echo 1 > files/near.txt'; am force-stop {APP}")
    r.dial = lambda a: socket.create_connection(("127.0.0.1", int(P.adb("forward", "tcp:0", "tcp:" + a.split(":")[1]).strip())), 2) if a.startswith("127.") else None

    def page():
        P.adb("shell", f"input keyevent KEYCODE_HOME; sleep 0.5; am start -n {APP}/noca.MainActivity --ez laptop true"); until("It is on.")

    def quiet():
        until("Button Speak", 12)           # the ears stay open for a while

    def say(*ears, press="Speak"):
        app.did.clear(); app.times.clear(); S.all.clear()
        T.hears(*ears); tap(press)
    page()
    check("on the same Wi-Fi, the laptop calls the phone", wait(lambda: R.straight(R.links[0]), 8))
    say(">open Paint and draw a cat")
    wait(lambda: any(d.startswith("(begins)") for d in app.did)); R.step("Paint is open.")
    check("the phone shows what the laptop does while the user is still speaking", "Paint is open." in until("Paint is open.", 2), lines())
    check("the laptop gets ready, hears each word, begins at the end of the words, and learns that they are all", wait(lambda: app.did and app.did[-1] == "(all) open Paint and draw a cat", 8) and [d.split()[0] for d in app.did][:1] == ["(gets"]
          and sum(d.startswith("(hears)") for d in app.did) >= 4 and "(begins) open Paint and draw a cat" in app.did, app.did)
    begins, ends = (next(t for t, d in app.times if d.startswith(w)) for w in ("(begins)", "(all)"))
    check(f"it begins {ends - begins:.1f} s before the phone is sure that the sentence is over", ends - begins > 0.8)
    check("nothing of it went through the relay", not S.all, S.all)
    R.part("The cat has"); R.part("two ears.")
    check("the answer grows on the phone", "The cat has two ears." in until("two ears."), lines())
    app.end.set(); until("It is done."); wait(lambda: not R.now)
    say("open YouTube and play the", ">Hanuman Chalisa")
    check("a sentence that was cut off in the middle goes on", wait(lambda: app.did and app.did[-1].endswith("open YouTube and play the Hanuman Chalisa") and app.did[-1].startswith("(all)"), 12), app.did); app.end.set(); wait(lambda: not R.now)
    quiet()
    say(">open Paint ... and draw a cat")
    check("after a short pause in the middle, the rest is added", wait(lambda: app.did and app.did[-1] == "(all) open Paint and draw a cat", 12) and "(begins) open Paint" in app.did, app.did); app.end.set(); wait(lambda: not R.now); quiet()
    say(">open YouTube ... ... ... ... and play Hanuman Chalisa"); app.only_opened = True
    wait(lambda: "(all) open YouTube" in app.did, 8); app.end.set()
    check("after a pause of almost three seconds it still listens, without another tap", wait(lambda: app.did and app.did[-1] == "(all) open YouTube and play Hanuman Chalisa", 12), app.did); app.only_opened = False
    app.end.set(); wait(lambda: not R.now); quiet()
    say(">do one thing ... ... ... find my resume")
    check("a beginning like that is no command of its own", wait(lambda: app.did and app.did[-1] == "(all) do one thing find my resume", 14) and not any(d.startswith("(all) do one thing") and "resume" not in d for d in app.did), app.did); app.end.set(); wait(lambda: not R.now); quiet()
    app.added.clear(); say(">find my resume ... ... ... ... and mail it to me")
    check("what is said while the laptop works is added to it", wait(lambda: app.added == ["and mail it to me"], 14), (app.added, app.did)); app.end.set(); wait(lambda: not R.now); quiet()
    say("open Paint with a", "!7", "!7", "!7", "!7", "!7")
    check("if nothing more comes, half a sentence is enough", wait(lambda: app.did and app.did[-1].endswith("open Paint with a") and not app.did[-1].startswith("(begins)"), 14), app.did); app.end.set(); wait(lambda: not R.now); quiet()
    say(">open Paint ... ... ... ... ... ... ... ... ... ... ... ... ... ... stranger talking")
    quiet(); app.end.set(); time.sleep(3)
    check("after a longer silence the ears are closed", not any("stranger" in d for d in app.did) and "Button Speak" in lines(), (app.did, lines())); wait(lambda: not R.now)
    say(">open Paint and draw"); wait(lambda: any("draw" in d for d in app.did)); tap("Tap when done")
    check("a tap ends it at once", wait(lambda: app.did[-1] in ("(all) open Paint and draw", "open Paint and draw"), 3) and "Button Speak" in until("Button Speak", 3), (app.did, lines())); app.end.set(); wait(lambda: not R.now)
    T.switch_on(); P.adb("shell", "input keyevent KEYCODE_HOME"); time.sleep(1)
    say(">on my laptop open Paint ... ... ... ... and draw a cat", press="Ask Jarvis"); app.only_opened = True; wait(lambda: "(all) open Paint" in app.did, 10); app.end.set()
    check("with the floating button it is the same, once it is clear that the laptop is meant", wait(lambda: app.did and app.did[-1] == "(all) open Paint and draw a cat", 12) and "(gets ready)" in app.did and any(d.startswith("(begins)") for d in app.did), app.did); app.only_opened = False; app.end.set(); wait(lambda: not R.now); time.sleep(8)
    r.dial = lambda a: None; R.straight(R.links[0]).close(); time.sleep(0.5)
    page(); time.sleep(1)
    say(">open Paint and draw a cat")
    up = R.links[0]["up_topic"]
    check("from somewhere else it works, too", wait(lambda: app.did and app.did[-1] == "(all) open Paint and draw a cat", 12) and "(gets ready)" in app.did and any(d.startswith("(begins)") for d in app.did), app.did)
    check("with few messages, because the relay counts", len([m for m in S.all if m["topic"] == up]) <= 5, len(S.all)); app.end.set(); wait(lambda: not R.now)
    print("\n".join(f"      {t - app.times[0][0]:5.2f} s  {d}" for t, d in app.times))
    P.adb("shell", f"run-as {APP} rm files/near.txt; settings delete secure voice_recognition_service; cmd overlay disable --user 0 com.android.shell:nocaears")       # test_app.py begins without pretend ears


if APP.endswith(".test"):
    words_live()
time.sleep(1); P.adb("shell", f"am start -n {APP}/noca.MainActivity --ez laptop true"); until("End the link")
for _ in range(4):
    if "End the link" in lines(): break
    P.scroll(270, 800, "down", 8)
for _ in range(3):
    time.sleep(1); tap("End the link")
    if "End the link with" in until("End the link with", 3): break
tap("Yes")
check("the user can end it on the phone, and then the laptop forgets it, too", wait(lambda: not R.links, 10) and "Link it once" in until("Link it once"), (R.links, lines()))
P.close()
print(f"{bad} wrong" if bad else f"all {n} checks of My laptop pass")
sys.stdout.flush(); os._exit(bool(bad))
