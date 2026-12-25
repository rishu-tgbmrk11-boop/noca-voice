"""Commands that need no AI on the laptop: which app or page is meant, and what is left to the AI. Nothing is opened here."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import hands
bad = n = 0


def same(what, got, want):
    global bad, n
    n += 1
    bad += got != want
    print("ok " if got == want else "BAD", what, "" if got == want else f"| {got!r} instead of {want!r}")


hands.apps.clear()
hands.apps.update({a: "id-" + a for a in ("google chrome", "microsoft edge", "calculator", "paint", "adobe photoshop 2026", "visual studio code", "word", "obs studio", "notepad", "notepad++", "claude", "adobe premiere pro 2025", "adobe premiere pro 2026")})
hands.gone.clear()
for said, app in {"chrome": "google chrome", "edge": "microsoft edge", "photoshop": "adobe photoshop 2026", "vs code": "visual studio code", "paint": "paint", "obs": "obs studio", "notepad": "notepad", "premiere pro": None, "power": None}.items():
    same(f"{said} is", hands.app_called(said), app)

import struct, threading, time
hands.signals = bytearray(36 + 320 * 180 * 3)       # not the memory of an app that is running
opened, front = [], [None]
hands.skills.launch = lambda what, seconds=8: (opened.append(what), front.__setitem__(0, what))
hands.bring_forward = lambda name: None
hands.in_front = lambda name: front[0] == "shell:AppsFolder\\id-" + name
hands.owner = lambda hwnd: "chrome.exe" if str(front[0]).startswith("http") else "explorer.exe"
hands.phone.adb_path = lambda *a: None


def quick(text):
    opened.clear()
    front[0] = None
    return hands.quick_open(text) or hands.quick_search(text), opened[:]


for text, want in {
        "Open Chrome.": ("Chrome is open.", ["shell:AppsFolder\\id-google chrome"]),
        "hey bro open photoshop for me please": ("Photoshop is open.", ["shell:AppsFolder\\id-adobe photoshop 2026"]),
        "Open keybr.com.": ("I opened keybr.com.", ["https://keybr.com"]),
        "open Instagram": ("Instagram is open.", ["https://www.instagram.com"]),
        "Search YouTube for lofi music": ("Here is lofi music on YouTube.", ["https://www.youtube.com/results?search_query=lofi+music"]),
        "open YouTube and search for C++ lessons": ("Here is C++ lessons on YouTube.", ["https://www.youtube.com/results?search_query=C%2B%2B+lessons"]),
        "Google the best biryani in Delhi": ("Here is what Google found.", ["https://www.google.com/search?q=the+best+biryani+in+Delhi"]),
        "directions to the Taj Mahal": ("Here is the way to the Taj Mahal.", ["https://www.google.com/maps/dir/?api=1&destination=the+Taj+Mahal"]),
        # left to the AI
        "open Premiere Pro": (None, []), "open the terminal": (None, []), "open Claude": (None, []), "open cmd": (None, []),
        "search YouTube for lofi music and play the first one": (None, []), "open YouTube on my phone": (None, []),
        "open the file about my exam": (None, []), "search my documents for the bill": (None, [])}.items():
    same(text, quick(text), want)

hands.time.sleep = lambda s: None
for text, first, url in (("play Hanuman Chalisa on YouTube", "The YouTube results for", "https://www.youtube.com/results?search_query=Hanuman+Chalisa"), ("Open YouTube and play lofi", "The YouTube results for", "https://www.youtube.com/results?search_query=lofi"),
                         ("open calculator and work out 73 times 58", "Calculator is open. It is in front. Go on with the rest: work out 73 times 58", "shell:AppsFolder\\id-calculator")):
    opened.clear()
    front[0] = None
    said = hands.ahead(text)
    same("ahead: " + text, ((said or "").startswith(first), opened[:]), (True, [url]))
for text in ("open the terminal and type dir", "play some music", "write a mail and send it", "open YouTube on my phone and play lofi"):
    opened.clear()
    same("nothing ahead: " + text, (hands.ahead(text), opened[:]), (None, []))
# ---- while the user is still speaking ----
for text, want in {"open Chrome and": "open chrome", "open Chrome and search for": "open chrome", "please open gmail then write": "open gmail", "open paint aur": "open paint", "open Chrome": None, "open": None,
                   "open YouTube and": None, "open YouTube and play": None, "open YouTube and turn it up": "open youtube", "open WhatsApp on my phone and": None, "open power and": None, "find Chrome and": None}.items():
    same(f"in the middle of {text!r}", hands.early(text), want)
opened.clear(); front[0] = None; hands.speaking[0] = True; hands.quick_open("open gmail"); hands.speaking[0] = False
same("a page that was opened for the first words is not opened twice", (hands.quick_open("open gmail"), len(opened)), ("Gmail is open.", 1))
opened.clear(); hands.quick_open("open instagram"); hands.quick_open("open instagram")
same("but a page that is asked for twice is", len(opened), 2)


def held(name, *then, running=2, outdated=False):
    """What becomes of an action. then: (seconds, running, stops, new words, outdated)"""
    put = lambda r, s, w, o: hands.signals.__setitem__(slice(None), struct.pack("5i", r, s, w, 1, 0) + bytes(hands.signals[20:32 + 320 * 180 * 3]) + bytes([o, 0, 0, 0]))
    put(running, 0, 0, outdated)
    for seconds, *what in then:
        threading.Timer(seconds, put, what).start()
    began = time.time()
    try:
        hands.last_word(name)
        return "done", round(time.time() - began, 1)
    except ValueError as e:
        return str(e).split(":")[0], round(time.time() - began, 1)


same("an action waits for the last word", held("click", (0.3, 1, 0, 0, False)), ("done", 0.3))
same("looking does not", held("look"), ("done", 0.0))
same("it is not done if the words have changed", held("click", (0.3, 1, 0, 1, True)), ("Not done", 0.3))
same("also if Claude has read them a moment later", held("click", (0.3, 2, 0, 1, False)), ("Not done", 0.3))
same("nor after stop", held("type_text", (0.3, 0, 1, 0, False)), ("Stopped by the user.", 0.3))
same("nor what was still in the queue for the old words", held("click", running=1, outdated=True), ("Not done", 0.0))
same("a usual action is not held up", held("click", running=1), ("done", 0.0))
print(f"{n - bad} of {n} pass")
sys.exit(bool(bad))
