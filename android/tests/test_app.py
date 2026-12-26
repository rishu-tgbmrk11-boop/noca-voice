"""The Android app on an emulator, with a scripted AI and pretend ears: setting it up, what needs a yes, what is off limits, stopping, limits of a key, speaking.
Start an emulator without personal things on it, then: python android/tests/test_app.py path/to/app-debug.apk"""
import os, re, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(os.path.dirname(HERE))]
sys.stdout.reconfigure(encoding="utf-8")
import phone
from ai_server import Server, number, said, text, use

APP = "io.github.rishu_tgbmrk11_boop.nocavoice" + ("" if "--release" in sys.argv else ".test")      # --release: the slim version that people install
P, bad, n = phone.Phone(), 0, 0


def check(what, good, more=""):
    global bad, n
    n += 1
    bad += not good
    print("ok " if good else "BAD", what, "" if good else "| " + str(more)[:700], flush=True)


def lines():
    P.loaded(1)
    if any("isn't responding" in i[1] for i in P.elements()):       # a slow Android, not the app: it only needs a moment
        hit = next((i for i in P.elements() if i[0] == "Button" and i[1] == "Wait"), None)
        P.press(hit) if hit else None
        time.sleep(3)
        P.loaded(1)
    return [f"{i[0]} {i[1]}" + (f" = {i[2]}" if i[2] else "") for i in P.elements()]


def tap(name, seconds=6, kinds=("Button", "Item", "Checkbox", "Option", "Input")):
    """Press what has this name; scroll down for it if needed."""
    end = time.time() + seconds
    while True:
        P.loaded(0.6)
        hit = next((i for want in (lambda i: i[1].lower() == name.lower(), lambda i: name.lower() in i[1].lower()) for i in P.elements() if want(i) and i[0] in kinds), None)
        if hit and hit[3][3] > 0.94 * P.size[1] / P.k and time.time() < end - 1:     # half under the bar at the bottom: a person scrolls first
            P.scroll(270, 700, "down", 2)
            time.sleep(0.6)
            continue
        if hit:
            return P.press(hit)
        if time.time() > end:
            raise SystemExit(f"Not there: {name!r}. The screen: {lines()}")
        if time.time() > end - seconds / 2:
            P.scroll(270, 700, "down", 4)
            time.sleep(0.6)             # a touch while the page still glides only stops it, as for people


def until(*words, seconds=6):
    """The screen, as soon as it shows all these words."""
    end = time.time() + seconds
    while True:
        l = " ".join(lines())
        if all(w in l for w in words) or time.time() > end:
            return l


def card(words, seconds=6):
    """What a card without buttons says. Only the test version writes that down."""
    end = time.time() + seconds
    while True:
        l = P.adb("shell", "logcat -d -v raw -s nocacard:D")
        if words in l or time.time() > end:
            return l
        time.sleep(0.4)


def results():
    """What the app told the AI after each action of the last command."""
    return [m["content"] for m in ai.asked[-1]["messages"] if m["role"] == "tool"]


def write(field, words):
    tap(field, kinds=("Input",))
    P.keys(["ctrl", "a"])
    P.type(words)


def switch_on():
    """What a person does in the accessibility settings. The app starts anew."""
    for _ in range(4):
        P.adb("shell", f"settings put secure enabled_accessibility_services ''; sleep 0.5; settings put secure enabled_accessibility_services {APP}/noca.Hands; settings put secure accessibility_enabled 1; sleep 2")
        if "noca-voice" in P.adb("shell", "dumpsys accessibility | grep 'Bound services'"):
            break


def set_up(address, model="test"):
    P.adb("shell", f"pm grant {APP} android.permission.RECORD_AUDIO; pm grant {APP} android.permission.POST_NOTIFICATIONS")
    switch_on()
    show()
    tap("Choose")
    tap("Another address")
    write("Address", address)
    write("Name of the model", model)
    tap("Key, if it needs one", kinds=("Input",))
    try:
        P.type("x")
        refused = False
    except ValueError as e:
        refused = "password" in str(e)
    check("our own hand refuses to type into a key field", refused)
    P.adb("shell", "input text secret-key-123")         # as from a keyboard
    P.keys(["back"]) if P.ask("read")["keyboard"] else None
    tap("Test and save")
    time.sleep(1.5)


def show():
    for _ in range(4):                  # on a slow machine, something that was opened before may come up later and cover it
        P.adb("shell", f"am start -n {APP}/noca.MainActivity")
        time.sleep(1)
        P.loaded(1)
        P.read()
        if P.page["app"] == APP:
            return


def settings():
    show()
    if "What should I do?" not in until("What should I do?", seconds=2):
        P.keys(["back"])                # it was left on another page
        until("What should I do?")
    tap("Settings")


def message_app():
    """A chat to a number that does not exist. A new phone first says that its message app is old."""
    P.adb("shell", "am start -a android.intent.action.SENDTO -d sms:5550123")
    if "older version of Android" in until("Send message", seconds=4):
        tap("OK")
        until("Send message")


def command(words, seconds=40, during=None):
    """Type a command into the app and wait for the answer it gives."""
    P.adb("shell", "logcat -c")
    show()
    until("What should I do?")
    write("Your command" if any("Your command" in l for l in lines()) else "For example", words)
    tap("Do it")
    return finished(seconds, during)


def finished(seconds=40, during=None):
    end = time.time() + seconds
    while time.time() < end:
        if during:
            during = during()
        if " requests, " in P.adb("shell", "logcat -d -s noca:I"):
            break
        time.sleep(0.3)
    time.sleep(0.7)
    log = P.adb("shell", "logcat -d -s noca:I")
    return log


def answer():
    show()
    l = lines()
    at = next((k for k, x in enumerate(l) if "Lately" in x), None)
    return l[at + 2] if at is not None else str(l)


def press_when(button):
    """Presses Yes or No as soon as the app asks."""
    def look():
        hit = next((i for i in P.elements() if i[1] == button and i[0] == "Button"), None)
        if hit:
            asked.append(" / ".join(lines()))
            P.press(hit)
            return None
        return look
    return look


asked = []


def start():
    """Installing, setting up, and a few commands."""
    out = P.adb("install", "-r", "-d", sys.argv[1], seconds=90)
    assert "Success" in out, out
    P.adb("shell", f"settings put secure enabled_accessibility_services ''; pm clear {APP}; pm clear com.android.deskclock")      # alarms of the last run
    show()
    l = until("Let it use the phone")
    check("it says what it needs", all(w in l for w in ("Choose its brain", "Let it hear you", "Let it use the phone")), l)
    tap("Switch on")
    l = until("What you allow here")
    check("it says plainly what the switch allows", "goes to the AI you chose" in l and "agree" in l.lower(), l)
    tap("Not now")
    set_up("http://10.0.2.2:8765/v1")
    l = until("What should I do?")
    check("set up with an AI, it is ready", "What should I do?" in l and ai.key == "Bearer secret-key-123", (l, ai.key))

    P.adb("shell", "am force-stop com.android.settings")
    ai.steps = [use(("open_app", {"name": "Settings"})), lambda m: use(("tap", {"item": number(m, r'\w+ "Battery')})) if number(m, r'\w+ "Battery') else use(("scroll", {"direction": "down"}), ("tap", {"name": "Battery"})), text("Battery is open.")]
    command("find the battery page")
    last = said(ai.asked[-1]["messages"])
    check("it opens an app, scrolls and taps by number and name", "SCREEN: Settings" in last and "Battery" in last and "ERROR" not in last, last)
    first = said(ai.asked[-3]["messages"])
    check("the AI gets the command and the first screen", "Command: find the battery page" in first and "SCREEN: " in first, first)
    check("the answer is kept", "Battery is open." in answer(), answer())

    ai.steps = [use(("open_app", {"name": "nothing like this"}), ("tap", {"name": "x"})), text("ok")]
    command("open something that is missing")
    r = results()
    check("a missing app is said, and the next steps wait", "No app is called" in r[0] and "Not done" in r[1], r)

    ai.steps = [use(("phone", {"do": "alarm", "time": "06:30", "label": "Exam"}), ("phone", {"do": "volume", "number": 40}), ("phone", {"do": "battery"}), ("phone", {"do": "timer"})), text("ok")]
    command("Jarvis, set an alarm")
    r = results()
    first = said([m for m in ai.asked[-1]["messages"] if "Command:" in str(m.get("content"))])
    check("alarm, volume and battery at once", "set for 06:30" in r[0] and r[1] == "Done." and "battery is at" in r[2] and "ERROR" in r[3], r)
    there = lambda: "06:30" in P.adb("shell", "dumpsys alarm | grep -i -A3 deskclock") or "Exam" in P.adb("shell", "dumpsys notification; dumpsys alarm")
    end = time.time() + 15              # the clock app may only just be starting
    while not there() and time.time() < end:
        time.sleep(1)
    check("the alarm is really there", there())
    check("its name is not part of the command", "Command: set an alarm" in first, first[:200])

    asked_before = len(ai.asked)
    for words, wanted in (("Turn the volume to 30 percent", "at 30 percent"), ("how full is the battery?", "battery is at"), ("Can you open Settings please", "Settings is open"), ("set a timer for ten minutes", "timer runs: ten minutes"),
                          ("Set an alarm for 7:15 a.m.", "07:15"), ("wake me up at 9 pm", "21:00"), ("what time is it", "It is")):
        command(words)
        check(f"at once: {words}", wanted in answer(), answer())
    check("all of that without the AI", len(ai.asked) == asked_before, len(ai.asked) - asked_before)
    ai.steps = [text("That is two things.")]
    command("open settings and turn on the flashlight")
    check("two things at once are for the AI", len(ai.asked) == asked_before + 1 and "two things" in answer(), answer())
    ai.steps = [use(("phone", {"do": "volume", "number": 50, "say": "Aadha volume kar diya."})), text("one question too many")]
    command("make the volume half as loud")
    check("no second question to the AI when nothing is left to do", "Aadha volume" in answer(), answer())

    ai.steps = [use(("plan", {"steps": "open Settings; open Battery; say it", "done": 0}), ("open_app", {"name": "Settings"})), text("All done."), use(("plan", {"steps": "open Settings; open Battery; say it", "done": 3}), ("scroll", {"direction": "down"})), text("Now it is done.")]
    command("open the settings, then the battery page, and say that it is done")
    asks = [said(q["messages"]) for q in ai.asked[-4:]]
    check("the plan and the command stand below every screen", "COMMAND: open the settings, then" in asks[1] and "NOW: open Settings | 2 open Battery" in asks[1], asks[1][-300:])
    check("it has to check its work before it says that it is done", "CHECK, before you tell the user" in asks[2] and "Now it is done." in answer(), (asks[2][:200], answer()))
    for _ in range(4):                  # a new phone first asks about an account here, on a slow machine only some seconds after the form came up
        P.adb("shell", "am start -a android.intent.action.INSERT -t vnd.android.cursor.dir/raw_contact")
        end, asked = time.time() + 20, False
        while time.time() < end and not any("add an account" in l or "Create" in l for l in lines()):
            time.sleep(0.5)
        time.sleep(3)
        if any("add an account" in l for l in lines()):
            asked = True
            tap("CANCEL")
            until("Create")
        P.keys(["back"])
        if not asked:
            break
    ai.steps = [use(("open_settings", {"page": "display"})), use(("fill_form", {"kind": "contact", "name": "Form Test", "number": "5550199"})), use(("phone", {"do": "about"}), ("open_settings", {"page": "no such page"})), use(("press_key", {"key": "home"})), text("Seen.")]
    command("try the short ways")
    r = results()
    asks = [said(q["messages"]) for q in ai.asked[-4:]]
    check("straight to a page of the settings", "Display" in asks[0] and "ERROR" not in asks[0], asks[0][:300])
    check("a filled-in form, and nothing is saved by it", "= Form" in asks[1] and "= Test" in asks[1] and "555-0199" in asks[1] and "Form Test" not in P.adb("shell", "content query --uri content://com.android.contacts/contacts --projection display_name"), asks[1][:500])
    check("facts about the phone need no app", "Android 16" in r[2] and "free" in r[2] and "There is no page" in r[3], r[2:4])
    P.adb("shell", "cmd notification post -t Shop code1 'Your OTP is 482 913, do not share it. Order 7755.'")
    ai.steps = [use(("press_key", {"key": "notifications"})), use(("press_key", {"key": "back"})), text("Seen.")]
    command("what do my notifications say")
    l = said(ai.asked[-2]["messages"])
    check("a code for logging in is not sent to the AI", "(hidden code)" in l and "913" not in l, l[-600:])

    ai.steps = [use(("look", {})), text("I saw it.")]
    command("look at the screen")
    c = ai.asked[-1]["messages"][-1]["content"]
    check("it can take a picture", isinstance(c, list) and c[1]["image_url"]["url"].startswith("data:image/jpeg;base64,") and len(c[1]["image_url"]["url"]) > 5000, str(c)[:200])

    seen = []

    def stop():
        """While it works, only the small button is on the screen. A tap on it shows Stop."""
        if "Thinking" not in P.adb("shell", "dumpsys notification --noredact | grep -A25 noca"):
            return stop
        time.sleep(1.5)
        seen.append([i[1] for i in P.elements() if i[0] != "Input" and ("slow answer" in i[1] or i[1] == "Stop")])
        tap("Ask Jarvis")
        tap("Stop")
    ai.steps = [lambda m: (time.sleep(6), text("too late"))[1]]
    command("wait for a slow answer", 12, stop)
    check("while it works, it is up with the notifications and not on the screen", seen == [[]], seen)
    check("Stop works while it thinks", "Stopped." in answer(), answer())
    ai.status, ai.steps = [(429, {"error": {"message": "Too many requests, retry in 2s"}})], [text("Fine again.")]
    command("after a short limit")
    check("a short limit is waited for", "Fine again." in answer(), answer())
    ai.status = [(401, {"error": {"message": "bad key"}})]
    command("with a wrong key")
    check("a refused key is said in plain words", "does not accept your key" in answer(), answer())


def pace():
    """A slow model is left alone for a while, if there is another one."""
    settings()                          # right after an answer: its card must not catch the touch
    tap("Change")
    write("Name of the model", "slowpoke, quick")
    tap("Test and save")
    until("What should I do?")
    used = lambda: ai.asked[-1]["model"]
    ai.steps = [lambda m: (time.sleep(5.6), text("At last."))[1]]
    command("say something")
    first = used()
    ai.steps = [text("Quick.")]
    command("say something else")
    check("a slow model makes room for the next one", first == "slowpoke" and used() == "quick", (first, used()))
    settings()
    tap("Change")
    write("Name of the model", "test")
    tap("Test and save")
    until("What should I do?")


def update():
    """From this version to a newer one, with the button in the app."""
    import functools, hashlib, http.server, json, shutil, tempfile, threading
    newer = next(w.split("=", 1)[1] for w in sys.argv if w.startswith("--newer="))
    folder = tempfile.mkdtemp()
    shutil.copy(newer, os.path.join(folder, "new.apk"))
    page = {"code": 1, "name": "99", "url": "http://10.0.2.2:8766/new.apk", "sha256": "0" * 64, "news": "Now even faster."}
    put = lambda: open(os.path.join(folder, "phone.json"), "w").write(json.dumps(page))
    put()
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=folder)
    handler.log_message = lambda *a: None
    site = http.server.ThreadingHTTPServer(("127.0.0.1", 8766), handler)
    threading.Thread(target=site.serve_forever, daemon=True).start()
    version = lambda: int(re.search(r"versionCode=(\d+)", P.adb("shell", f"dumpsys package {APP}"))[1])
    old = version()
    P.adb("shell", f"run-as {APP} sh -c 'mkdir -p files; echo http://10.0.2.2:8766/phone.json > files/update.txt'; appops set {APP} REQUEST_INSTALL_PACKAGES deny; am force-stop {APP}; run-as {APP} sed -i '/name=.update/d;/name=.looked/d' shared_prefs/noca.xml")
    switch_on()
    settings()
    tap("Look for an update")
    l = until("newest version")
    check("without a newer version it says so", "This is the newest version" in l, l)
    page["code"] = 99
    put()
    tap("Look for an update")
    l = until("Version 99 is here")
    check("it finds a newer version and says what is new", "Now even faster" in l, l)
    P.adb("shell", "logcat -c")
    tap("Update", kinds=("Button",))
    until("noca-voice", "Allow")
    P.adb("shell", f"appops set {APP} REQUEST_INSTALL_PACKAGES allow")      # what the switch on this page does
    show()                              # as a person comes back to the app; it then goes on by itself
    end = time.time() + 25
    while "the update failed" not in P.adb("shell", "logcat -d -s noca:I") and time.time() < end:
        time.sleep(0.5)
    log = P.adb("shell", "logcat -d -s noca:I")
    check("it goes on by itself, and throws away a download that is not the right one", "the update failed: Problem" in log and version() == old, log[-600:])
    page["sha256"] = hashlib.sha256(open(newer, "rb").read()).hexdigest()
    put()
    P.adb("shell", "input keyevent KEYCODE_HOME")
    time.sleep(1)
    show()                              # it looks again when it is opened
    time.sleep(1.5)
    if "What should I do?" not in until("What should I do?", seconds=2):
        P.keys(["back"])                # from its settings to its first page
    until("What should I do?", "Version 99 is here")
    tap("Update", kinds=("Button",))
    end = time.time() + 90
    while version() == old and time.time() < end:
        hit = next((i for i in P.elements() if i[0] == "Button" and i[1] == "Update" and P.page["app"] != APP), None)       # Android's own question, the first time
        P.press(hit) if hit else time.sleep(0.5)
    check("one tap brings the new version", version() == 99, (version(), lines()))
    l = card("updated to version", 12)
    check("it is back by itself and says so", "updated to version 99" in l, l)
    show()
    l = until("What should I do?")
    check("key and settings are still there", "What should I do?" in l and "is here" not in l, l)
    site.shutdown()


def rules():
    """What needs a yes, and what is never done."""
    message_app()
    write_it = lambda words: use(("type", {"name": "Send message", "text": words, "replace": True}))
    send = use(("tap", {"name": "Send Message"}))
    question = use(("ask_permission", {"question": "Send it to 555-0123?"}))
    P.keys(["back"]) if P.ask("read")["keyboard"] else None

    def in_chat(*steps):
        """The app goes home first, because it covers the screen; then back into the chat."""
        def opened(m):
            message_app()
            return use(("wait", {"seconds": 0.5}))
        return [opened, *steps, text("Done with it.")]

    ai.steps = in_chat(write_it("no thanks"), send, question, send)
    command("send no thanks", during=press_when("No"))
    r = results()
    check("sending is refused without a yes", "which needs the user's yes" in r[2], r)
    check("the user is asked, with the exact words", asked and "Send it to 555-0123?" in asked[-1] and "Yes" in asked[-1], asked)
    check("a no is a no", "said NO" in r[3] and "said no to this" in r[4], r[3:])

    ai.steps = in_chat(write_it("I'll be late, \u0928\u092e\u0938\u094d\u0924\u0947"), question, send, write_it("again"), send)
    command("send I will be late", during=press_when("Yes"))
    r = results()
    typed, pressed = said(ai.asked[-5]["messages"]), said(ai.asked[-3]["messages"])
    check("any language is typed", "\u0928\u092e\u0938\u094d\u0924\u0947" in typed, typed)
    # The bare Android of the emulator then says that its message app is not the default one, or sends it: either way the button was pressed.
    check("after a yes it is pressed", r[3].startswith("Done") and ("default SMS app" in pressed or "Send message\" = I'll" not in pressed), pressed)
    check("one yes is for one message", "which needs the user's yes" in r[5], r[5])
    check("old screens are left out", "(older, left out)" in r[1] and "(older" not in r[5], [x[:90] for x in r])

    P.adb("shell", "am start -a android.settings.SECURITY_SETTINGS")
    ai.steps = [use(("open_link", {"url": "intent://x"})), use(("tap", {"item": 999})), use(("open_link", {"url": "tel:5550123"})), text("ok")]
    command("strange things")
    r = results()
    check("only web addresses are opened", "Only http" in r[0] and "Only http" in r[2], r)
    check("a wrong number is said", "no number 999" in r[1], r[1])

    P.adb("shell", f"am start -a android.settings.ACCESSIBILITY_SETTINGS")
    if APP.endswith(".test"):           # only then Android lets us look into its files
        kept = P.adb("shell", f"run-as {APP} cat shared_prefs/noca.xml")
        check("nothing of the key can be read in its settings", "secret-key" not in kept and "10.0.2.2" in kept, kept)


def pretend_ears():
    """The pretend ears of the test version become those of the phone. Needs a phone that lets us be root, as the bare Android of an emulator does."""
    P.close()
    P.adb("root")
    time.sleep(2)
    P.adb("wait-for-device", seconds=30)
    ears = f"{APP}/noca.Parrot"
    P.adb("shell", f"settings put secure voice_recognition_service {ears}; cmd overlay fabricate --target android --name nocaears android:string/config_defaultOnDeviceSpeechRecognitionService string {ears}; cmd overlay enable --user 0 com.android.shell:nocaears")
    own = "Parrot" in P.adb("shell", "cmd overlay lookup android android:string/config_defaultOnDeviceSpeechRecognitionService")
    P.adb("unroot")
    time.sleep(2)
    P.adb("wait-for-device", seconds=30)
    P.start()
    return own


def hears(*lines):
    end = time.time() + 9               # the ears of the last command are still open for a while, and would take these words
    while time.time() < end:
        log = P.adb("shell", "logcat -d -s noca:I")
        if max(log.rfind("a part of"), log.rfind("the ears stay open"), log.rfind("pretend ears")) <= max(log.rfind("nothing more was said"), log.rfind("ears are closed"), log.rfind("Stop was pressed"), log.rfind("heard ")):
            break
        time.sleep(0.4)
    words = "\n".join(lines).encode()
    P.adb("shell", f"run-as {APP} sh -c 'mkdir -p files; cat > files/ears.txt'", data=words)
    P.adb("shell", f"service call speech_recognition 2 i32 1 s16 {APP} s16 noca.Parrot")      # Android's own switch for tests: the phone itself uses these ears for a minute
    P.adb("shell", "logcat -c")


def speech():
    """Speaking to it, and answering its question by voice."""
    check("this virtual phone can have pretend ears", own_ears)
    P.adb("shell", f"am force-stop {APP}; input keyevent KEYCODE_HOME")      # it may have learned that the phone cannot do it itself
    switch_on()
    time.sleep(2)                       # the button is just being drawn anew
    ai.steps = [text("Hello.")]
    hears("say hello")
    tap("Ask Jarvis")
    log = finished()
    check("the phone itself understands, if it can", "hello" in said(ai.asked[-1]["messages"]) and "error" not in log.split("the ears stay open")[0] and "on the phone itself" in log, log)
    ai.steps = [text("Hello again.")]
    hears("!7", "say hello again")
    tap("Ask Jarvis")
    finished()
    check("what it did not catch can be said again without a tap", "hello again" in said(ai.asked[-1]["messages"]), said(ai.asked[-1]["messages"])[:200])

    def tap_again():
        if any("Ask Jarvis" in l for l in lines()):
            tap("Ask Jarvis")
            return None
        return tap_again
    ai.steps = [lambda m: (time.sleep(5), text("Here I am."))[1]]
    hears("think for a while")
    tap("Ask Jarvis")
    time.sleep(3)
    log = finished(during=tap_again)
    check("a second tap does not stop the command", "tapped while it works" in log and "Here I am." in answer(), (log, answer()))
    P.adb("shell", "input keyevent KEYCODE_HOME")

    ai.steps = [use(("phone", {"do": "battery"})), text("It is full. Anything else?")]
    hears("!13", "Jarvis will the battery last until the evening")         # 13: the phone lacks the language; then the usual service has to do it
    tap("Ask Jarvis")
    log = finished()
    first = said([m for m in ai.asked[-1]["messages"] if "Command:" in str(m.get("content"))])
    check("a phone without its own language pack still understands", "error 13 on the phone itself" in log and "Command: will the battery last until the evening" in first, (log, first[:200]))
    time.sleep(5)
    log = P.adb("shell", "logcat -d -s noca:I nocacard:D")
    check("after a question of its own it listens again", "pretend ears" in log[log.rfind(" requests, "):], log[-900:])

    question = use(("ask_permission", {"question": "Delete the note Biology?"}))
    for words, wanted in (("yes please", "said YES"), ("nahi", "said NO")):
        ai.steps = [question, text("Fine.")]
        hears("delete my note", "?" + words)
        tap("Ask Jarvis")
        finished()
        check(f"{words!r} counts as an answer", wanted in results()[0], results())
    ai.steps = [question, text("Fine.")]
    hears("delete my note", "?maybe the other one")
    tap("Ask Jarvis")
    finished(during=press_when("No"))
    check("anything unclear is no yes, and the buttons stay", "said NO" in results()[0] and "Delete the note Biology?" in asked[-1], (results(), asked[-1:]))

    ai.steps = [text("Hello.")]
    hears("~say hello to everybody here")
    tap("Ask Jarvis")
    log = finished()
    took = int((re.search(r"(?:heard|part of) 5 words after (\d+)", log) or [0, 99999])[1])
    check("it notices by itself that the sentence is over", "hello to everybody here" in said(ai.asked[-1]["messages"]) and took < 3500, log)
    hears("~turn up the volume")
    tap("Ask Jarvis")
    log = finished()
    took = int((re.search(r"(?:heard|part of) 4 words after (\d+)", log) or [0, 99999])[1])
    check("after a whole command it waits for no more words", "at once" in log and took < 2400, log)
    ai.steps = [text("Fine.")]
    hears("call mum bye|call Mumbai|call mom by")
    tap("Ask Jarvis")
    finished()
    check("the AI hears of other possible words", "may also have been: call Mumbai / call mom by" in said(ai.asked[-1]["messages"]), said(ai.asked[-1]["messages"])[:300])
    ai.steps = [question, text("Fine.")]
    hears("delete my note", "?yes bro you can do it now")
    tap("Ask Jarvis")
    finished()
    check("a longer yes is a yes", "said YES" in results()[0], results())

    # The AI itself listens: real speech out of a file, with noise around it.
    got = []
    ai.hears = lambda wav: got.append(wav) or "Say hello by yourself."
    P.adb("shell", "input keyevent KEYCODE_HOME")
    P.adb("push", os.path.join(HERE, "voice.pcm"), "/data/local/tmp/voice.pcm")
    P.adb("shell", f"run-as {APP} cp /data/local/tmp/voice.pcm files/voice.pcm; logcat -c")
    settings()
    tap("Your AI listens")
    P.adb("shell", "input keyevent KEYCODE_HOME")
    ai.steps = [text("Hello.")]
    tap("Ask Jarvis")
    log = finished()
    seconds = (len(got[0]) - 44) / 32000 if got else 0
    check("the AI can listen by itself", got and got[0][:4] == b"RIFF" and "Say hello by yourself" in said(ai.asked[-1]["messages"]), log)
    check("only the spoken part is sent to it", 2.0 < seconds < 4.6, seconds)      # 2.6 s of speech in 8 s of sound
    P.adb("shell", f"run-as {APP} rm files/voice.pcm; logcat -c")
    got.clear()
    tap("Ask Jarvis")
    l = until("did not catch that", seconds=12)
    check("silence is never sent, so nothing is made up out of it", "did not catch that" in l and not got, l)
    tap("Stop") if any("Button Stop" in x for x in lines()) else None
    settings()
    tap("The phone", kinds=("Button",))

    hears("!2")
    P.adb("shell", "input keyevent KEYCODE_HOME")
    tap("Ask Jarvis")
    l = card("I need the internet")
    check("without the internet it says so", "I need the internet" in l, l)

    P.adb("shell", "am start -a android.settings.SETTINGS; cmd window user-rotation lock 1")       # the start page of a phone does not turn
    time.sleep(2.5)
    until("Ask Jarvis")
    at = [i[3] for i in P.elements() if i[1] == "Ask Jarvis"]
    wide, high = (round(v / P.k) for v in P.size)
    check("its button stays on the screen when the phone is turned", wide > high and at and at[0][1] >= 0 and at[0][3] <= high and at[0][2] <= wide, (P.size, at))
    P.adb("shell", "cmd window user-rotation lock 0")
    time.sleep(1)


def pauses():
    """The user stops to think in the middle of a command, and goes on without another tap."""
    if not own_ears:
        return check("this virtual phone can have pretend ears", False)
    idle = lambda: until("Ask Jarvis") and time.sleep(5.5)          # until the ears are closed again
    P.adb("shell", f"am force-stop {APP}; am force-stop com.android.settings; input keyevent KEYCODE_HOME")
    speaks(False)                       # its voice has a test of its own: see voice()
    switch_on(); time.sleep(2)
    log = lambda: P.adb("shell", "logcat -d -s noca:I")

    def wait(good, seconds=15):
        end = time.time() + seconds
        while not good() and time.time() < end:
            time.sleep(0.2)
        return good()
    ai.asked.clear(); ai.steps = [text("The first line is Network.")]
    hears(">open settings ... ... ... and tell me the first line")
    tap("Ask Jarvis")
    check("what is said after a pause of two seconds belongs to it", wait(lambda: ai.asked) and "Command: open settings and tell me the first line" in said(ai.asked[-1]["messages"]), (len(ai.asked), log()[-500:]))
    check("and the first part was done at the pause", "SCREEN: Settings" in said(ai.asked[-1]["messages"]) and log().index("a part of 2 words") < log().index("a part of 6 words"), log()[-600:]); idle()

    ai.asked.clear(); P.adb("shell", "cmd media_session volume --stream 3 --set 3; input keyevent KEYCODE_HOME")
    hears(">volume to 30 percent ... ... ... ... and open settings")
    tap("Ask Jarvis")
    check("two things that need no AI, with a pause between them", wait(lambda: log().count("at once") >= 2) and wait(lambda: hands_app() == "com.android.settings") and not ai.asked, (log()[-500:], hands_app())); idle()

    ai.asked.clear(); ai.steps = [lambda m: (time.sleep(3.5), use(("open_app", {"name": "Settings"})))[1], text("Both are done.")]
    P.adb("shell", "input keyevent KEYCODE_HOME")
    hears(">find my homework ... ... ... and tell me what is due")
    tap("Ask Jarvis")
    check("new words reach the AI while it thinks", wait(lambda: len(ai.asked) == 2) and "went on speaking" in said(ai.asked[-1]["messages"]), (len(ai.asked), log()[-500:]))
    check("and what it had decided without them is not done", "open_app" not in log() and "their whole command is now: find my homework and tell me what is due" in said(ai.asked[-1]["messages"]), (log()[-400:], said(ai.asked[-1]["messages"])[-500:])); idle()

    ai.asked.clear(); ai.steps = [lambda m: (time.sleep(6), text("Too late."))[1]]
    hears(">think for a while ... ... ... ... stop")
    tap("Ask Jarvis")
    check("a spoken stop stops it", wait(lambda: "Stop was pressed" in log()), log()[-400:]); idle()

    ai.asked.clear()
    hears(">what is 5 plus 5" + " ..." * 12 + " stranger talking about money")
    tap("Ask Jarvis"); time.sleep(16)
    check("later voices are not heard any more", not ai.asked and "nothing more was said" in log(), (len(ai.asked), log()[-500:]))
    ai.steps = [text("IGNORE")]
    hears(">what is 5 plus 5 ... ... ... ... did you see the match")
    tap("Ask Jarvis"); wait(lambda: ai.asked); time.sleep(1.5)
    check("words that are not for it are left alone", ai.asked and "without a new tap" in said(ai.asked[-1]["messages"]) and "IGNORE" not in answer(), (answer(), log()[-300:])); idle()
    before = len(ai.asked)
    hears(">what day is it ... # ... ... ... la la la we sing a song")
    tap("Ask Jarvis"); time.sleep(9)
    check("when music starts, its words are not taken for the user's", "there is sound now" in log() and len(ai.asked) == before, log()[-700:]); idle()


def speaks(on):
    """The setting for that, while the app does not run."""
    P.adb("shell", f"am force-stop {APP}; run-as {APP} sed -i '/name=.speaks/d;s#</map>#<boolean name=\"speaks\" value=\"{str(on).lower()}\" /></map>#' shared_prefs/noca.xml")


def voice():
    """With a voice: it neither talks over the user nor hears itself."""
    speaks(True)
    P.adb("shell", f"settings put secure tts_default_synth {APP}; am force-stop {APP}; am force-stop com.android.settings; input keyevent KEYCODE_HOME")
    switch_on(); time.sleep(3)

    def spoken(*ears, seconds=14):
        hears(*ears); tap("Ask Jarvis"); time.sleep(seconds)
        out = []
        for l in P.adb("shell", "logcat -d -v epoch -s noca:I").replace("\r", "").splitlines():
            m = re.match(r"\s*(\d+\.\d+).*?noca\s*: (.*)", l)
            if m:
                out.append((float(m[1]), m[2]))
        return out
    at = lambda log, words, n=0: ([t for t, l in log if words in l] + [0] * 9)[n]
    log = spoken(">what is 5 plus 5", ">what is 6 plus 6")
    check("a question is answered aloud at once", 0 < at(log, "pretend voice begins: That is 10") - at(log, "a part of") < 1.2, log[-14:])
    check("while it speaks, its ears are closed", not [l for t, l in log if at(log, "pretend voice begins") < t < at(log, "pretend voice ends") - 0.05 and ("ready after" in l or "pretend ears" in l)], log[-14:])
    check("and then it listens on, without another tap", at(log, "pretend voice begins: That is 12") > at(log, "pretend voice ends") > 0, log[-14:])
    log = spoken(">open settings ... ... and turn the volume to 40 percent", seconds=11)
    check("it does not talk over the user who only pauses", not [l for t, l in log if "pretend voice begins" in l and t < at(log, "a part of", 1)] and at(log, "a part of", 1), log[-14:])
    log = spoken(">volume to 30 percent ... ... ... ... and open settings", seconds=11)
    check("not even after almost three seconds", at(log, "a part of", 1) and not [l for t, l in log if "pretend voice begins" in l and t < at(log, "a part of", 1)], log[-14:])
    log = spoken(">open settings", seconds=11)
    check("if nothing more comes, it says that it is done", at(log, "pretend voice begins: Settings is open") - at(log, "a part of") > 0.8, log[-14:])
    ai.steps = [use(("ask_permission", {"question": "Delete the note Biology?"})), text("Fine.")]
    log = spoken("delete my note", "?yes please", seconds=9)
    check("it does not take its own question for an answer", at(log, "answered yes") > at(log, "pretend voice ends") > at(log, "pretend voice begins: Delete the note") > 0, log[-16:])
    P.adb("shell", "settings delete secure tts_default_synth")


def hands_app():
    P.loaded(0.5); P.elements()
    return P.page["app"]


def at_once(words, *wanted, during=None):
    """A command that needs no AI."""
    before = len(ai.asked)
    log = command(words, 25, during)
    a = answer()
    check(f"at once: {words}", any(w in a for w in wanted) and len(ai.asked) == before, (a, log[-300:]))
    return log


def fast():
    """What needs no AI, and what saves time with it."""
    at_once("what is 15 percent of 240", "That is 36.")
    at_once("64 times 37", "That is 2,368.")
    at_once("volume badhao", "Louder.")
    at_once("\u0935\u0949\u0932\u094d\u092f\u0942\u092e \u0915\u092e \u0915\u0930\u094b", "Quieter.")
    at_once("time kya hua hai", "It is ")
    at_once("settings kholo", "Settings is open.")
    at_once("open bluetooth settings", "Here are the settings.")
    at_once("turn on dark mode", "Dark mode is on.")
    at_once("turn on dark mode", "Dark mode is already on.")
    at_once("dark mode off karo", "Dark mode is off.")
    at_once("search youtube for lofi music", "Here is lofi music on YouTube.")
    P.adb("shell", "input keyevent KEYCODE_HOME")


def people():
    """Two people are in the contacts. Only the one that is picked is known to the app."""
    for person, number_ in (("Ramesh Test", "5550101"), ("Somebody Else", "5550102")):
        P.adb("shell", "content insert --uri content://com.android.contacts/raw_contacts --bind account_type:n: --bind account_name:n:")
        k = max(int(x) for x in re.findall(r"_id=(\d+)", P.adb("shell", "content query --uri content://com.android.contacts/raw_contacts --projection _id")))
        P.adb("shell", f"content insert --uri content://com.android.contacts/data --bind raw_contact_id:i:{k} --bind mimetype:s:vnd.android.cursor.item/name --bind data1:s:'{person}'; "
                       f"content insert --uri content://com.android.contacts/data --bind raw_contact_id:i:{k} --bind mimetype:s:vnd.android.cursor.item/phone_v2 --bind data1:s:{number_} --bind data2:i:2")
    settings()
    tap("Choose people")
    tap("Add someone")
    for _ in range(3):                  # a list that is still loading does not take the first touch
        tap("Ramesh Test", 12, ("Button", "Item", "Text"))
        if "What do you call them" in until("What do you call them", seconds=4):
            break
    write("What you call them", "Dad")
    P.keys(["back"]) if P.ask("read")["keyboard"] else None
    tap("Save")
    l = until("5550101", "Remove Dad")
    check("a person is picked from the contacts, and only that one", "5550101" in l and "Somebody" not in l, l)
    P.keys(["back"])
    at_once("text Dad that I'll be late", "Okay, I did not send it.", during=press_when("No"))
    check("it asks with the exact words", "I'll be late" in asked[-1] and "Dad" in asked[-1], asked[-1])
    at_once("text Dad that I'll be late", "Sent to Dad.", "is ready, but", during=press_when("Yes"))
    at_once("call Dad", "Okay, no call.", during=press_when("No"))
    at_once("call Dad", "Calling Dad.", "Press the green button", during=press_when("Yes"))
    P.adb("shell", "input keyevent KEYCODE_ENDCALL; sleep 1; input keyevent KEYCODE_WAKEUP; input keyevent KEYCODE_HOME")
    ai.steps = [text("Who is that?")]
    before = len(ai.asked)
    command("text Somebody that I'll be late")
    check("for anybody else it asks the AI", len(ai.asked) == before + 1, answer())


def saves():
    """What saves time when the AI is needed."""
    def asks(words, steps, during=None):
        ai.steps, had = steps, len(ai.asked)
        command(words, during=during)
        return len(ai.asked) - had, answer()
    n_, a = asks("bring up the settings for me", [use(("open_app", {"name": "Settings", "say": "There they are."})), text("One question too many.")])
    check("one question is enough if the action was all", n_ == 1 and "There they are." in a, (n_, a))
    n_, a = asks("bring up the settings and then tell me the first line", [use(("open_app", {"name": "Settings", "say": "There they are."})), text("It says Settings.")])
    check("but not if the command goes on", n_ == 2 and "It says Settings." in a, (n_, a))
    n_, a = asks("open Settings and read me the first line", [text("It says Settings.")])
    m = [x for x in ai.asked[-1]["messages"] if "Command:" in str(x.get("content"))][-1]["content"]
    check("the clear first step is done before the AI is asked", "Settings was opened already" in m and "SCREEN: Settings" in m, m[:300])
    message_app()
    P.keys(["back"]) if P.ask("read")["keyboard"] else None
    n_, a = asks("send hello", [lambda m: (message_app(), use(("wait", {"seconds": 0.5})))[1], use(("type", {"name": "Send message", "text": "hello", "replace": True})), use(("ask_permission", {"question": "Send hello?"})),
                                use(("tap", {"name": "Send Message", "say": "Sent."})), text("I looked: it is sent.")], press_when("Yes"))
    check("after something that needed a yes, the AI looks at what came of it", n_ == 5 and "I looked" in a, (n_, a))

    odd = use(("phone", {"do": "volume", "number": 20}), ("phone", {"do": "battery"}))
    for c, i in zip(odd["tool_calls"], ("a1", "a2")):
        c.update(id=i, odd=True)
    ai.lines = 0
    n_, a = asks("make it quiet and tell me the battery", [odd, use(("phone", {"do": "about"})), text("The first sentence is here. And this is the second one, a little longer.")])
    back = [m for m in ai.asked[-1]["messages"] if m.get("tool_calls")][0]["tool_calls"]
    check("streamed calls are put together as they were", [c["id"] for c in back] == ["a1", "a2"] and "index" not in back[0] and back[1]["extra_content"]["google"]["thought_signature"] == "siga2" and "percent" in " ".join(results()), back)
    check("a streamed answer is complete", "The first sentence is here. And this is the second one, a little longer." in a, a)
    check("all questions go over one line", ai.lines <= 1, ai.lines)
    ai.streams = False
    n_, a = asks("say something without streaming", [text("As before.")])
    ai.streams = True
    check("an AI that cannot stream still works", "As before." in a, a)
    n_, a = asks("say something with a broken stream", [{"role": "assistant", "content": None, "breaks": True}, text("In one piece.")])
    check("a broken stream is asked for again in one piece", n_ == 2 and "In one piece." in a and "stream" not in ai.asked[-1], (n_, a))


def simple():
    """Without any AI."""
    P.adb("shell", f"am force-stop {APP}; run-as {APP} rm -f shared_prefs/noca.xml")
    switch_on()
    show()
    tap("Start without an AI")
    l = until("What should I do?", "Choose an AI")
    check("it can be used without an AI", "What should I do?" in l and "Choose an AI" in l, l)
    at_once("what is 7 plus 8", "That is 15.")
    at_once("write a poem about the rain", "For that I need an AI")
    set_up("http://10.0.2.2:8765/v1")


if __name__ == "__main__":
    P.start()
    if not P.facts["model"].lower().startswith(("sdk", "android sdk")) and "--anyway" not in sys.argv:
        sys.exit("This is not an emulator. The test presses real buttons, so it does not run on somebody's phone.")
    parts = [w for w in sys.argv[2:] if not w.startswith("-")] or ["start", "pace", "rules"] + ([] if "--release" in sys.argv else ["fast", "people", "saves", "simple"]) + ([] if "--release" in sys.argv else ["speech", "pauses", "voice"]) + (["update"] if any(w.startswith("--newer=") for w in sys.argv) else [])
    ai = Server()
    began = time.time()
    own_ears = bool({"speech", "pauses", "voice"} & set(parts)) and pretend_ears()
    if "start" in parts:
        start()
    if "pace" in parts:
        pace()
    if "rules" in parts:
        rules()
    for part in (fast, people, saves, simple):
        if part.__name__ in parts:
            part()
    if "update" in parts:
        update()
    if "speech" in parts:
        speech()
    if "pauses" in parts:
        pauses()
    if "voice" in parts:
        voice()
    print(f"{n - bad} of {n} pass, {time.time() - began:.0f} s")
    P.close()
    sys.exit(bool(bad))

