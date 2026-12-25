"""Files, reminders, memory and quick commands, in a temporary folder. Run: .venv\\Scripts\\python tests\\test_skills.py"""
import datetime, os, sys, tempfile, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.stdout.reconfigure(encoding="utf-8")
import skills as s

bad, home = 0, tempfile.mkdtemp()
s.FOLDERS = {n: os.path.join(home, n) for n in ("desktop", "documents", "downloads")}
for f in s.FOLDERS.values():
    os.makedirs(f)
s.REMINDERS, s.MEMORY = os.path.join(home, "r"), os.path.join(home, "m.txt")
opened, pressed = [], []
os.startfile = opened.append
s.press = lambda code, times=1: pressed.append((code, times))


def same(what, got, want):
    global bad
    bad += got != want
    print("ok " if got == want else "BAD", what, "" if got == want else f"| got {got!r}, want {want!r}")


def refused(what, f):
    try:
        same(what, f(), "refused")
    except ValueError:
        same(what, True, True)


def put(name, text="x", folder="documents"):
    path = os.path.join(s.FOLDERS[folder], name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return path


# files
a = s.save_file("AI news", "one\ntwo", "desktop")
b = s.save_file("AI news.txt", "three", "desktop")
same("a second file with that name gets its own", (os.path.basename(a), os.path.basename(b), s.read_file(a)), ("AI news.txt", "AI news (2).txt", "one\ntwo"))
same("a name cannot leave the folder", os.path.dirname(s.save_file("..\\..\\evil.bat", "x")), os.path.realpath(s.FOLDERS["documents"]))
same("a program is saved as plain text", os.path.basename(s.save_file("run.bat", "x")), "run.bat.txt")
refused("a folder outside", lambda: s.read_file(os.path.join(home, "m.txt")))
refused("out through ..", lambda: s.read_file(os.path.join(s.FOLDERS["desktop"], "..", "m.txt")))
refused("Windows files", lambda: s.read_file(r"C:\Windows\win.ini"))
for name in ("my passwords.txt", "project/.env", "key.pem", ".ssh/id_rsa", "recovery codes.txt"):
    p = put(name)
    refused("off limits: " + name, lambda: s.read_file(p))
same("and they are not listed", [f for f in s.find_files() if s.SECRET.search(f[0][len(home):])], [])
for name in ("setup.exe", "x.lnk", "x.ps1", "x.html", "x.url"):
    p = put(name)
    refused("not opened: " + name, lambda: s.open_file(p))
same("nothing was opened", opened, [])
s.open_file(put("Trip to Delhi.pdf")); page = s.save_file("My page.html", "<p>hi"); s.open_file(page)
same("a document and its own web page are", len(opened), 2)
os.utime(put("trip old.txt"), (1, 1))
same("found by name, newest first", [os.path.basename(p) for p, *_ in s.find_files("trip")], ["Trip to Delhi.pdf", "trip old.txt"])

# reminders
s.remind("drink water", minutes=5); s.remind("play music", minutes=1, do=True)
same("reminders, soonest first", [(r["text"], r["do"]) for _, r in s.reminders()], [("play music", True), ("drink water", False)])
same("cancel one", (s.cancel("water"), len(s.reminders())), (["drink water"], 1))
now = datetime.datetime.now()
same("a time that has passed today means tomorrow", s.when(at=f"{(now - datetime.timedelta(minutes=2)):%H:%M}") > now, True)
for wrong in (dict(), dict(minutes=-1), dict(at="25:00"), dict(at="soon"), dict(at="2020-01-01 10:00")):
    refused(f"no time: {wrong}", lambda: s.when(**wrong))
open(os.path.join(s.REMINDERS, "broken.json"), "w").close()
same("a broken file is skipped", len(s.reminders()), 1)

# memory
s.remember("My sister is Anita"); s.remember("my sister is anita"); s.remember("I live in Patna")
same("no doubles", s.memory(), ["my sister is anita", "I live in Patna"])
for secret in ("my password is tiger", "card 4111 1111 1111 1111", "the OTP is 12"):
    refused("not remembered: " + secret, lambda: s.remember(secret))
same("forget", (s.forget("patna"), s.memory()), (["I live in Patna"], ["my sister is anita"]))
same("forgetting nothing forgets nothing", (s.forget(" "), len(s.memory())), ([], 1))

# without the AI
for text, want in {"What time is it?": "It's ", "set a timer for 10 minutes": "Timer set for 10 minutes.", "Set a five minute timer": "Timer set for 5 minutes.",
                   "timer for half an hour": "Timer set for half an hour.", "Bro, volume up please": "Louder.", "set the volume to 40 percent": "The volume is 40 percent.",
                   "Next song.": "Next one.", "how much battery is left": "T"}.items():
    same(text, (s.quick(text) or "").startswith(want), True)
for text in ("what time is the match", "open the timer app", "set the volume to 400", "play the song next to this one", "pause the download", "volume of a sphere",
             "remind me in ten minutes to call papa", "what is the date of the exam"):
    same("for Claude: " + text, s.quick(text), None)

for text, want in {"What is 64 times 37?": "That is 2,368.", "15 percent of 240": "That is 36.", "what's 7 plus 8": "That is 15.", "calculate 100 divided by 8": "That is 12.5.", "5 divided by 0": "Nothing can be divided by zero.",
                   "how much is 1000 minus 1": "That is 999."}.items():
    same("sum: " + text, s.quick(text), want)
for text in ("what is 5 times the speed of light", "7 plus 8 plus 9", "open calculator and work out 86 times 34"):
    same("no plain sum: " + text, s.quick(text), None)

# buttons
items = [("Button", "Save", "", (0, 0, 9, 9)), ("Text", "Save", "", (0, 9, 9, 9)), ("Button", "Save as", "", (0, 0, 5, 5)), ("Link", "Biology notes", "", (1, 1, 2, 2))]
same("the exact name first, and what can be clicked", s.matching(items, "save"), [items[0]])
same("part of a name", s.matching(items, "biology"), [items[3]])
same("almost the name", s.matching(items, "Biolgy notes"), [items[3]])
same("no such name", s.matching(items, "Delete"), [])
print("FAILED" if bad else "all pass", flush=True)
os._exit(bad > 0)
