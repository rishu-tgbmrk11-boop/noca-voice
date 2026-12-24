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
    return [f"{i[0]} {i[1]}" + (f" = {i[2]}" if i[2] else "") for i in P.elements()]


def tap(name, seconds=6, kinds=("Button", "Item", "Checkbox", "Option", "Input")):
    """Press what has this name; scroll down for it if needed."""
    end = time.time() + seconds
    while True:
        P.loaded(0.6)
        hit = next((i for want in (lambda i: i[1].lower() == name.lower(), lambda i: name.lower() in i[1].lower()) for i in P.elements() if want(i) and i[0] in kinds), None)
        if hit:
            return P.press(hit)
        if time.time() > end:
            raise SystemExit(f"Not there: {name!r}. The screen: {lines()}")
        if time.time() > end - seconds / 2:
            P.scroll(270, 700, "down", 4)


def until(*words, seconds=6):
    """The screen, as soon as it shows all these words."""
    end = time.time() + seconds
    while True:
        l = " ".join(lines())
        if all(w in l for w in words) or time.time() > end:
            return l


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
    P.adb("shell", f"pm grant {APP} android.permission.RECORD_AUDIO")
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
    out = P.adb("install", "-r", sys.argv[1], seconds=90)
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
    command("open the battery settings")
    last = said(ai.asked[-1]["messages"])
    check("it opens an app, scrolls and taps by number and name", "SCREEN: Settings" in last and "Battery" in last and "ERROR" not in last, last)
    first = said(ai.asked[-3]["messages"])
    check("the AI gets the command and the first screen", "Command: open the battery settings" in first and "SCREEN: " in first, first)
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
    check("the alarm is really there", "06:30" in P.adb("shell", "dumpsys alarm | grep -i -A3 deskclock") or "Exam" in P.adb("shell", "dumpsys notification; dumpsys alarm"))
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
    command("volume half and that is all I need")
    check("no second question to the AI when nothing is left to do", "Aadha volume" in answer(), answer())

    ai.steps = [use(("look", {})), text("I saw it.")]
    command("look at the screen")
    c = ai.asked[-1]["messages"][-1]["content"]
    check("it can take a picture", isinstance(c, list) and c[1]["image_url"]["url"].startswith("data:image/jpeg;base64,") and len(c[1]["image_url"]["url"]) > 5000, str(c)[:200])

    def stop():
        hit = next((i for i in P.elements() if i[1] == "Stop"), None)
        return P.press(hit) if hit else stop
    ai.steps = [lambda m: (time.sleep(6), text("too late"))[1]]
    command("wait for a slow answer", 12, stop)
    check("Stop works while it thinks", "Stopped." in answer(), answer())
    ai.status, ai.steps = [(429, {"error": {"message": "Too many requests, retry in 2s"}})], [text("Fine again.")]
    command("after a short limit")
    check("a short limit is waited for", "Fine again." in answer(), answer())
    ai.status = [(401, {"error": {"message": "bad key"}})]
    command("with a wrong key")
    check("a refused key is said in plain words", "does not accept your key" in answer(), answer())


def pace():
    """A slow model is left alone for a while, if there is another one."""
    show()
    tap("Settings")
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
    show()
    tap("Settings")
    tap("Change")
    write("Name of the model", "test")
    tap("Test and save")
    until("What should I do?")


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
    words = "\n".join(lines).encode()
    P.adb("shell", f"run-as {APP} sh -c 'mkdir -p files; cat > files/ears.txt'", data=words)
    P.adb("shell", f"service call speech_recognition 2 i32 1 s16 {APP} s16 noca.Parrot")      # Android's own switch for tests: the phone itself uses these ears for a minute
    P.adb("shell", "logcat -c")


def speech():
    """Speaking to it, and answering its question by voice."""
    check("this virtual phone can have pretend ears", own_ears)
    P.adb("shell", f"am force-stop {APP}; input keyevent KEYCODE_HOME")      # it may have learned that the phone cannot do it itself
    switch_on()
    ai.steps = [text("Hello.")]
    hears("say hello")
    tap("Ask Jarvis")
    log = finished()
    check("the phone itself understands, if it can", "hello" in said(ai.asked[-1]["messages"]) and "error" not in log and "on the phone itself" in log, log)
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
    l = until("I did not hear anything")
    check("after a question of its own it listens again", "I did not hear anything" in l, l)

    question = use(("ask_permission", {"question": "Delete the note Biology?"}))
    for words, wanted in (("yes please", "said YES"), ("nahi", "said NO")):
        ai.steps = [question, text("Fine.")]
        hears("delete my note", words)
        tap("Ask Jarvis")
        finished()
        check(f"{words!r} counts as an answer", wanted in results()[0], results())
    ai.steps = [question, text("Fine.")]
    hears("delete my note", "maybe the other one")
    tap("Ask Jarvis")
    finished(during=press_when("No"))
    check("anything unclear is no yes, and the buttons stay", "said NO" in results()[0] and "Delete the note Biology?" in asked[-1], (results(), asked[-1:]))

    hears("!2")
    tap("Ask Jarvis")
    l = until("I need the internet")
    check("without the internet it says so", "I need the internet" in l, l)

    P.adb("shell", "am start -a android.settings.SETTINGS; cmd window user-rotation lock 1")       # the start page of a phone does not turn
    time.sleep(2.5)
    until("Ask Jarvis")
    at = [i[3] for i in P.elements() if i[1] == "Ask Jarvis"]
    wide, high = (round(v / P.k) for v in P.size)
    check("its button stays on the screen when the phone is turned", wide > high and at and at[0][1] >= 0 and at[0][3] <= high and at[0][2] <= wide, (P.size, at))
    P.adb("shell", "cmd window user-rotation lock 0")
    time.sleep(1)


if __name__ == "__main__":
    P.start()
    if not P.facts["model"].lower().startswith(("sdk", "android sdk")) and "--anyway" not in sys.argv:
        sys.exit("This is not an emulator. The test presses real buttons, so it does not run on somebody's phone.")
    parts = [w for w in sys.argv[2:] if not w.startswith("-")] or ["start", "pace", "rules"] + ([] if "--release" in sys.argv else ["speech"])
    ai = Server()
    began = time.time()
    own_ears = "speech" in parts and pretend_ears()
    if "start" in parts:
        start()
    if "pace" in parts:
        pace()
    if "rules" in parts:
        rules()
    if "speech" in parts:
        speech()
    print(f"{n - bad} of {n} pass, {time.time() - began:.0f} s")
    P.close()
    sys.exit(bool(bad))

