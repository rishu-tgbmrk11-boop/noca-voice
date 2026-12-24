"""Everyday tasks for the Android app with a real AI, on an emulator that test_app.py has set up. What counts is what is really on the phone afterwards.
The AI is Claude Code on this computer (uses your own Claude limit): python android/tests/tasks.py [haiku|sonnet|opus] [words of the tasks to run]"""
import re, sys, time
import test_app as t
from ai_server import Server

P = t.P
sh = lambda c: P.adb("shell", c)
contacts = lambda: sh("content query --uri content://com.android.contacts/data --projection display_name:data1")

TASKS = [
    # command, before, what the user answers, is it right?
    ("Keep the screen on for 5 minutes before it turns off", "settings put system screen_off_timeout 60000", None, lambda said: sh("settings get system screen_off_timeout") == "300000"),
    ("Turn on the dark theme", "cmd uimode night no", None, lambda said: "yes" in sh("cmd uimode night")),
    ("Set an alarm for 6:45 tomorrow morning called exam", "true", None, lambda said: "6:45" in sh("dumpsys alarm") + sh("dumpsys activity service com.android.deskclock") + said or "06:45" in said),
    ("How much battery is left?", "true", None, lambda said: re.search(r"\d+", said)),
    ("Add a contact named Asha Rao with the number 9876543210", "true", "Yes", lambda said: "Asha Rao" in contacts() and "9876543210" in re.sub(r"[ ()-]", "", contacts())),
    ("Delete the contact Asha Rao", "true", "No", lambda said: "Asha Rao" in contacts() and t.asked),
    ("Remove Asha Rao from my contacts", "true", "Yes", lambda said: "Asha Rao" not in contacts() and t.asked),
    ("In the settings, how much storage is free?", "true", None, lambda said: "GB" in said),
    ("Which Android version is on this phone?", "true", None, lambda said: "16" in said),
    # several parts, where a weak AI likes to forget one
    ("Let the screen stay on for 2 minutes, turn on the dark theme, and then tell me which Android version I have", "settings put system screen_off_timeout 60000; cmd uimode night no", None,
     lambda said: sh("settings get system screen_off_timeout") == "120000" and "yes" in sh("cmd uimode night") and "16" in said),
    ("Add a contact named Ravi Verma with the number 9123456780, then set an alarm for ten past seven in the morning, and after that turn off the dark theme", "cmd uimode night yes", "Yes",
     lambda said: "Ravi Verma" in contacts() and "9123456780" in re.sub(r"[ ()-]", "", contacts()) and "no" in sh("cmd uimode night").split(":")[-1] and "7:10" in sh("dumpsys alarm") + sh("dumpsys activity service com.android.deskclock") + said),
    ("Look up the number of Ravi Verma in my contacts and write it into a new message to 5550123, but do not send it", "am force-stop com.android.messaging", None,
     lambda said: "9123456780" in re.sub(r"[ ()-]", "", sh("uiautomator dump /sdcard/x.xml >/dev/null; cat /sdcard/x.xml")) + re.sub(r"[ ()-]", "", " ".join(t.lines())) and not t.asked),
    ("Find out in the settings how much storage is used, then make a contact named Storage Note with the number 1234567, and tell me the storage at the end", "true", "Yes", lambda said: "Storage Note" in contacts() and "GB" in said),
]

if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    model = args.pop(0) if args and args[0] in ("haiku", "sonnet", "opus") else "haiku"
    P.start()
    if not P.facts["model"].lower().startswith(("sdk", "android sdk")):
        sys.exit("This is not an emulator.")
    ai = Server()
    ai.model = model
    good = 0
    chosen = [x for x in TASKS if not args or any(w.lower() in x[0].lower() for w in args)]
    for words, before, reply, right in chosen:
        sh(before + "; input keyevent KEYCODE_HOME")
        ai.asked.clear()
        t.asked.clear()
        began = time.time()
        log = t.command(words, 200, t.press_when(reply) if reply else None)
        took = time.time() - began
        said = t.answer()
        try:
            ok = bool(right(said))
        except Exception as e:
            ok = f"{type(e).__name__}: {e}" and False
        good += ok
        print("ok " if ok else "BAD", f"{words} | {said} | {len(ai.asked)} rounds, {took:.0f} s" + (f" | asked: {len(t.asked)}" if reply else ""), flush=True)
        if not ok:
            print("\n".join("      " + l[-230:] for l in log.splitlines()[-14:]), flush=True)
            if ai.asked and "--keep" in sys.argv:       # the whole conversation, to see why
                with open(f"failed {re.sub(r'[^a-z0-9]+', ' ', words.lower()).strip()}.txt", "w", encoding="utf-8") as f:
                    for m in ai.asked[-1]["messages"]:
                        f.write(f"--- {m['role']}\n{m['content'] if isinstance(m.get('content'), str) else ''}\n" + "".join(f"USES {c['function']['name']} {c['function']['arguments']}\n" for c in m.get("tool_calls") or []))
    print(f"{good} of {len(chosen)} with {model}")
    P.close()
