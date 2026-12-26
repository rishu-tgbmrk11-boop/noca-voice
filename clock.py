"""How long each part of a step takes: one line per part in logs/timing.jsonl, with its name and milliseconds, and never a word that was said, typed or read.
app.py, core.py and hands.py write to it, tests/bench.py makes a table of it."""
import contextlib, json, os, threading, time

FILE = os.environ.get("NOCA_VOICE_TIMING") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs", "timing.jsonl")
MOST = 3_000_000                        # bytes, then it begins anew and keeps the one before
lock = threading.Lock()


def note(part, ms, **more):
    """more: only numbers and names of tools."""
    try:
        with lock:
            if os.path.exists(FILE) and os.path.getsize(FILE) > MOST:
                os.replace(FILE, FILE + ".old")
            with open(FILE, "a", encoding="utf-8") as f:
                f.write(json.dumps({"at": round(time.time(), 3), "part": part, "ms": round(ms, 1), **more}, separators=(",", ":")) + "\n")
    except OSError:
        pass                            # measuring must never be in the way


@contextlib.contextmanager
def part(name, **more):
    began = time.perf_counter()
    try:
        yield more
    finally:
        note(name, (time.perf_counter() - began) * 1000, **more)


class Rounds:
    """The rounds of one command to the AI, read from what Claude Code reports while it streams."""
    def __init__(self):
        self.asked, self.now = time.time(), None

    def see(self, m):
        kind, t = m.get("type"), time.time()
        if kind == "stream_event":
            e = m["event"]
            what = e.get("type")
            if what == "message_start":
                said = e.get("message") or {}
                u = said.get("usage") or {}
                self.now = {"begun": t, "first": None, "read": u.get("cache_read_input_tokens") or 0, "new": (u.get("cache_creation_input_tokens") or 0) + (u.get("input_tokens") or 0), "out": 0, "model": said.get("model", "")}
            elif self.now and what == "content_block_delta" and self.now["first"] is None:
                self.now["first"] = t
            elif self.now and what == "message_delta":
                self.now["out"] = (e.get("usage") or {}).get("output_tokens") or self.now["out"]
            elif self.now and what == "message_stop":
                n, self.now = self.now, None
                note("model", (t - self.asked) * 1000, first_token=round(((n["first"] or t) - self.asked) * 1000), out=n["out"], read=n["read"], new=n["new"], model=n["model"])
                self.asked = t
        elif kind == "user" and not m.get("isReplay") and not self.now:
            self.asked = t              # the result of an action goes back to the AI: from here on, it is its turn again
