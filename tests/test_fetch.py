"""The line that shows how far a download is. Nothing is downloaded here."""
import io, os, sys, tempfile, threading, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import fetch
bad = n = 0


def check(what, good, more=""):
    global bad, n
    n += 1
    bad += not good
    print("ok " if good else "BAD", what, "" if good else f"| {str(more)[:500]}")


class Screen(io.StringIO):
    def isatty(self):
        return True


def play(out, total, steps):
    """steps: (seconds later, bytes there)"""
    now = [100.0]
    bar = fetch.Bar(total, out, lambda: now[0])
    for wait, there in steps:
        now[0] += wait
        bar.show(there)
    return bar, now


out = Screen()
bar, now = play(out, 1_600_000_000, [(1, 0)] + [(1, k * 10_000_000) for k in range(1, 81)])
line = out.getvalue().split("\r")[-1]
check("percent, size, speed and time left", " 50%  800 MB of 1.60 GB   10 MB/s, 80 s left" in line, line)
check("the bar is half full", line.count("\u2588") == 14 and line.count("\u2591") == 14, line)
check("it stays on one line", "\n" not in out.getvalue())
now[0] += 1
bar.show(1_600_000_000)
check("100 percent only when it is really finished", " 99%" in out.getvalue().split("\r")[-1], out.getvalue()[-90:])
bar.show(1, True)
check("the end says so, and how long it took", "100%  1.60 GB of 1.60 GB   done in " in out.getvalue() and out.getvalue().endswith("\n"), out.getvalue()[-90:])

out = Screen()
play(out, 100_000_000, [(1, 0), (1, 5_000_000), (1, 10_000_000)] + [(1, 10_000_000)] * 14)
check("a dead connection is said, not hidden", "waiting for the internet" in out.getvalue().split("\r")[-1], out.getvalue()[-90:])

out = Screen()
play(out, 1_000_000_000, [(1, 600_000_000), (1, 601_000_000), (1, 602_000_000)])
check("what was there before does not count as speed", "1 MB/s, about 7 min left" in out.getvalue().split("\r")[-1], out.getvalue()[-90:])

out = io.StringIO()
bar, now = play(out, 50_000_000, [(1, k * 1_000_000) for k in range(50)])
bar.show(0, True)
rows = out.getvalue().splitlines()
check("a log gets a line every 10 percent, and no more", 9 <= len(rows) <= 12 and "\r" not in out.getvalue(), rows)

folder = tempfile.mkdtemp()


def slow():
    with open(os.path.join(folder, "model.bin.incomplete"), "wb") as f:
        for _ in range(12):
            f.write(b"x" * 250_000)
            f.flush()
            time.sleep(0.1)


out = Screen()
fetch.watch(slow, 3_000_000, folder, fetch.Bar(3_000_000, out))
shown = [int(x.split("%")[0].split()[-1]) for x in out.getvalue().split("\r") if "%" in x]
check("a growing file is followed while it comes in", shown == sorted(shown) and shown[-1] == 100 and any(15 < p < 85 for p in shown), shown)


def fails():
    raise OSError("no route")


try:
    fetch.watch(fails, 10, folder, fetch.Bar(10, Screen()))
    check("a failure is passed on", False)
except OSError as e:
    check("a failure is passed on", "no route" in str(e))
print(f"{n - bad} of {n} pass")
sys.exit(bool(bad))
