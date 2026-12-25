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
print(f"{n - bad} of {n} pass")
sys.exit(bool(bad))
