"""The short way to write steps means exactly the same as the long one, and passes the same checks. Nothing touches the real screen."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.stdout.reconfigure(encoding="utf-8")
import hands as h
bad = 0


def same(what, got, want):
    global bad
    if got != want:
        bad += 1
        print("BAD", what, "|", got, "instead of", want)


def wrong(lines):
    try:
        return h.in_steps(lines)
    except ValueError as e:
        return str(e)[:28]


W = h.WIDTH
short = "N Save as\nC 10 20\nC 10 20 2\nC 10 20 right\nT  C:\\notes and a \\n, two spaces  \nT one⏎two\nK ctrl+s\nK +\nS down\nS up 3\nS left 2 30 40\nG 1 2 3 4\nW 1500\n\n"
long = [{"do": "click_on", "name": "Save as"}, {"do": "click", "x": 10, "y": 20}, {"do": "click", "x": 10, "y": 20, "count": 2}, {"do": "click", "x": 10, "y": 20, "button": "right"},
        {"do": "type", "text": " C:\\notes and a \\n, two spaces  "}, {"do": "type", "text": "one\ntwo"}, {"do": "keys", "keys": "ctrl+s"}, {"do": "keys", "keys": "+"},
        {"do": "scroll", "direction": "down", "amount": 5, "x": W / 2, "y": W * 0.28}, {"do": "scroll", "direction": "up", "amount": 3, "x": W / 2, "y": W * 0.28}, {"do": "scroll", "direction": "left", "amount": 2, "x": 30, "y": 40},
        {"do": "drag", "x": 1, "y": 2, "x2": 3, "y2": 4}, {"do": "wait", "seconds": 1.5}]
same("every letter", h.in_steps(short), long)
same("and all of them are steps that the checks know", [h.tidy(s)[0] for s in h.in_steps(short)], ["click_on"] + ["click"] * 3 + ["type"] * 2 + ["keys"] * 2 + ["scroll"] * 3 + ["drag", "wait"])
for line in ("X 1 2", "C 1", "C one two", "C 1 2 twice", "N", "T", "K", "S sideways", "S down fast", "S down 5 1", "G 1 2 3", "W", "W soon", "click 1 2", "c 1 2"):
    same(f"not a step: {line!r}", wrong("K enter\n" + line), "Nothing was done. Line 2 is ")

# the whole way: each step goes to step(), where the checks are, in the short form as in the long one
went = []
h.signals[:20] = h.struct.pack("5i", 1, 0, 0, 5, 0)
h.step = lambda kind, **k: went.append((kind, k))
h.after = lambda *a: "Done."
h.away = lambda: None
h.rest = lambda seconds, before, began: went.append(("wait", {"seconds": seconds}))
h.grab = lambda: __import__("PIL.Image", fromlist=["Image"]).new("RGB", (1920, 1080))
h.pause = lambda *a: None
do = getattr(h.do_steps, "fn", h.do_steps)
do(short)
first, went[:] = list(went), []
do(long)
same("the same goes to the checks", first, went)
same("as many as were written", len(first), 13)
went.clear()
try:
    do("K enter\n" * 61)
    same("61 steps", "done", "refused")
except ValueError as e:
    same("61 steps", (str(e)[:10], went), ("At most 60", []))
try:
    do("K enter\nN Send\nPRESS IT")
    same("a mistake in line 3", "done", "refused")
except ValueError as e:
    same("a mistake in line 3 stops all of them", went, [])
print("all pass" if not bad else f"{bad} wrong")
sys.exit(bool(bad))
