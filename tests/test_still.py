"""How long it waits for the screen after an action: not for a video that plays, but for a page that is still loading. The screens are pretended.
Run: .venv\\Scripts\\python tests\\test_still.py"""
import os, sys, threading, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["NOCA_VOICE_TAG"] = f"noca-test-still-{os.getpid()}"         # not the memory of an app that is running
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import numpy as np
from PIL import Image
import hands
bad = n = 0
rng = np.random.default_rng(1)
page = np.full((1080, 1920, 3), 245, "uint8"); page[:100] = 200; page[20:40, 50:900] = 40
for y in range(110, 1000, 45):
    page[y:y + 18, 200:1500:3] = 50
desk = np.full((1080, 1920, 3), (40, 90, 160), "uint8"); desk[100:1000:90, 40:120] = 220
blank = page.copy(); blank[100:] = 255


def film(a):
    a = a.copy(); a[200:800, 200:1270] = rng.integers(0, 255, (60, 107, 3), "uint8").repeat(10, 0).repeat(10, 1)
    return a


def part(t, end):
    a, k = blank.copy(), min(9, int(t / end * 9)); a[100:100 + k * 100] = page[100:100 + k * 100]
    return a


def wheel(a, t):
    a = a.copy(); a[500:560, 900:960] = int(t * 997) % 255
    return a


def grey(t):
    a = blank.copy(); a[200:900, 200:1500] = 200 + int(40 * abs(np.sin(t * 6)))
    return a


def case(name, screen, most, *how, opening=False, whole=True):
    """screen: what is to be seen after so many seconds. It has to be over within `most`, and hand over the finished page."""
    global bad, n
    began = time.time()
    hands.grab = lambda: Image.fromarray(screen(time.time() - began))
    beside = lambda a: np.asarray(a)[100:1000, 1300:1500].astype(int)       # where neither a video nor a wheel is

    def names():                        # stands for the names in the window: they are as old as the moment when reading began, and reading takes a while
        old = beside(screen(time.time() - began))
        time.sleep(0.1 + 0.3 * rng.random())
        return hands.u32.GetForegroundWindow() or 0, old
    hands.items_now = names
    im = np.asarray(hands.settled(*how, hands.still.small(Image.fromarray(desk))) if opening else hands.settled(*how)).astype(int)
    took, done = time.time() - began, (abs(im[850:1000] - page[850:1000]) < 5).all()
    fresh = hands.names_ahead[1] and hands.names_ahead[1].get()
    old = bool(fresh) and (abs(fresh[1] - beside(im)) > 12).sum() > 60
    ahead[0] += bool(fresh)
    good = took < most and done == whole and not old
    n, bad = n + 1, bad + (not good)
    print("ok " if good else "BAD", f"{name}: {took:.1f} s", "" if good else f"| at most {most}, the page was {'there' if done else 'not there yet'}{', and the names were older than the picture' if old else ''}", flush=True)


ahead = [0]
for name, f, most in (("nothing moves", lambda t: page, 1), ("something small turns round", lambda t: wheel(page, t), 1.9), ("a video plays", lambda t: film(page), 2),
                      ("a video, and the page around it still loads", lambda t: film(part(t, 1.5)), 2.9), ("a page still loads", lambda t: part(t, 1.5), 2.6)):
    case("after a click, " + name, f, most, .25, 2.5)
for name, f, most in (("quickly there", lambda t: desk if t < .3 else page, 1.8), ("a slow browser, empty at first", lambda t: desk if t < 1 else blank if t < 2 else page, 3.4), ("a page with a video", lambda t: desk if t < .5 else film(page), 2.5),
                      ("a turning wheel at first", lambda t: desk if t < .5 else wheel(blank, t) if t < 2.5 else page, 3.9), ("grey placeholders at first", lambda t: desk if t < .4 else grey(t) if t < 2.5 else page, 3.9)):
    case("opening, " + name, f, most, 2, 4, opening=True)
case("opening, and it stays empty", lambda t: desk if t < .3 else blank, 3, 2, 4, opening=True, whole=False)
case("opening, and nothing comes at all", lambda t: desk, 4, 2, 4, opening=True, whole=False)
n, bad = n + 1, bad + (ahead[0] < 5)
print("ok " if ahead[0] >= 5 else "BAD", f"the names were read ahead in {ahead[0]} of {n - 1} cases", flush=True)


def steps(name, screen, low, high, seconds):
    """A wait in a series of steps."""
    global bad, n
    began = time.time()
    hands.grab = lambda: Image.fromarray(screen(time.time() - began))
    hands.signals[:20] = hands.struct.pack("5i", 1, 0, 0, 1, 0)
    hands.rest(seconds, hands.still.small(Image.fromarray(desk)), hands.signal())
    took = time.time() - began
    good = low <= took <= high
    n, bad = n + 1, bad + (not good)
    print("ok " if good else "BAD", f"{name}: {took:.1f} s", "" if good else f"| not between {low} and {high}", flush=True)


steps("told to wait 5 seconds, but it is there after one", lambda t: desk if t < 1 else page, 2, 3, 5)
steps("told to wait 1 second, and it is there at once", lambda t: page, 0.3, 1.1, 1)
steps("told to wait 2 seconds, and nothing comes", lambda t: desk, 1.9, 2.6, 2)
steps("told to wait 2 seconds while something still turns round", lambda t: wheel(page, t), 1.9, 2.6, 2)
steps("told to wait 3 seconds, an advertisement counts down", lambda t: np.where(np.arange(1920)[None, :, None] < 100 + 300 * int(t * 2), page // 2, page).astype("uint8"), 2.4, 3.6, 3)

# the same on a computer that takes a picture of the screen in no time: it looks more often, but must not become impatient
tiny_page, tiny_desk = page[::6, ::6], desk[::6, ::6]


def countdown(t, every):
    a = tiny_page.copy(); a[:, :16 + 50 * int(t / every)] //= 2
    return a


full, desk = desk, tiny_desk
steps("a fast computer: a countdown that changes every half second", lambda t: countdown(t, 0.5), 2.8, 3.4, 3)
steps("a fast computer: one that changes every second, as most do", lambda t: countdown(t, 1), 2.8, 3.4, 3)
steps("a fast computer: there after one second", lambda t: tiny_desk if t < 1 else tiny_page, 2, 3, 5)
desk = full

# ---- an app that reacts late: it is waited for, instead of asking the AI for nothing ----
hands.picture = lambda im, must=False: im
hands.shown[:] = Image.fromarray(desk).resize((1280, 720)), 1
for name, at, low, high in (("an app that reacts after 0.9 seconds", 0.9, 1, 1.9), ("one that does not react", 99, 1.2, 2.2)):
    began = time.time()
    hands.grab = lambda: Image.fromarray(desk if time.time() - began < at else page)
    seen = np.asarray(hands.after()).astype(int); took = time.time() - began
    good = low <= took <= high and ((seen[850:1000] - page[850:1000]) == 0).all() == (at < 9)
    n, bad = n + 1, bad + (not good)
    print("ok " if good else "BAD", f"{name}: {took:.1f} s", flush=True)
print(f"{n - bad} of {n} pass")
sys.stdout.flush()
os._exit(bool(bad))
