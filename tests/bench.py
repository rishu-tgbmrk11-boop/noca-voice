"""How fast is one step, and does it still work? Ten tasks, three times each, with the real AI. It uses some of your Claude limit.

    .venv\\Scripts\\python tests\\bench.py                 in the background: you can go on working
    .venv\\Scripts\\python tests\\bench.py --screen        ten simple tasks on the real screen. Keep your hands off: it stops as soon as you move the mouse
    ... --times 3   --only calculator form   --name "what is being tested"
    ... --against C:\\path\\to\\another\\copy        both versions at the same time, so that both have the same internet. On the screen: in turns

A task during which the internet was gone counts for neither, and is done again. Every run is kept in tests/results/bench. Speed without the success rate means nothing, so both stand side by side."""
import argparse, ctypes, ctypes.wintypes, http.client, http.server, json, os, statistics as st, subprocess, sys, tempfile, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get("NOCA_BENCH_ROOT") or os.path.dirname(HERE)      # the version that is tested
KEPT = os.path.join(HERE, "results", "bench")
sys.path.insert(0, ROOT)
sys.stdout.reconfigure(encoding="utf-8")
SIMPLE = ("note", "reminder", "open", "write", "tick", "press", "fails")         # most of what is said in a day is as short as this
BEHIND = ("sum", "form", "correction", "settings", "cheapest", "reply", "trap", "booking", "note", "reminder")
PAGE = """<!doctype html><title>Bench page %s</title><style>body{font:22px sans-serif;margin:40px}div{height:70px}</style><h1>Bench page %s</h1><p>Blue bag: 749 rupees</p><p>Red bag: 1299 rupees</p>%s<h2>The very end</h2>
<script>addEventListener('scroll',()=>{if(innerHeight+scrollY>document.body.scrollHeight-60)fetch('/end')})</script>"""


# ---- the table ----
def parts_of(lines):
    """From the lines of clock.py to milliseconds for each part of a step, and the whole steps."""
    out, steps, last = {}, [], None
    add = lambda k, v: out.setdefault(k, []).append(v)
    tools = [x for x in lines if x["part"] == "tool"]
    for x in lines:
        if x["part"] == "model":
            add("AI: until its first word", x["first_token"]); add("AI: all of it", x["ms"])
            for k, name in (("out", "words written (tokens)"), ("new", "new to read (tokens)"), ("read", "known already, cached (tokens)")):
                add(name, x[k])
            follow = [t for t in tools if t["at"] - t["ms"] / 1000 >= x["at"] - 0.05]
            mine = [t for t in follow if not any(m["part"] == "model" and x["at"] < m["at"] < t["at"] for m in lines)]
            if mine:
                add("from the AI to the hands", max(0, (mine[0]["at"] - mine[0]["ms"] / 1000 - x["at"]) * 1000))
                steps.append(x["ms"] + max(0, (mine[-1]["at"] - x["at"]) * 1000))
        else:
            add({"tool": "hands: all of it"}.get(x["part"], x["part"]), x["ms"])
    return out, steps


def table(results, title):
    lines = [x for r in results for x in r["lines"]]
    out, steps = [], []
    whole = {}
    for r in results:
        p, s = parts_of(r["lines"])
        steps += s
        for k, v in p.items():
            whole.setdefault(k, []).extend(v)
    good = sum(r["passed"] for r in results)
    print(f"\n{title}: {good} of {len(results)} passed | one step, median {st.median(steps) / 1000 if steps else 0:.2f} s | until the answer is heard, median {st.median(r['heard'] for r in results):.1f} s, until all is over {st.median(r['seconds'] for r in results):.1f} s | steps per task {len(steps) / max(1, len(results)):.1f}")
    order = ["speech to text", "capture", "encode", "AI: until its first word", "AI: all of it", "from the AI to the hands", "hands: all of it", "our own safety check", "NOCA: first look", "NOCA: check and act", "screen comes to rest", "names in the window",
             "new to read (tokens)", "known already, cached (tokens)", "words written (tokens)"]
    for k in order:
        if k in whole:
            v = whole[k]
            print(f"   {k:34s} {st.median(v):8.0f}{'' if 'tokens' in k else ' ms'}   (n={len(v)}, slowest tenth from {sorted(v)[int(.9 * (len(v) - 1))]:.0f})")
    return {"passed": good, "of": len(results), "step": st.median(steps) / 1000 if steps else 0, "task": st.median(r["seconds"] for r in results), "parts": {k: st.median(v) for k, v in whole.items()}}


def read(path):
    lines = []
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for l in f:
                try:
                    lines.append(json.loads(l))
                except ValueError:
                    pass                # two programs wrote at the same moment
    except OSError:
        pass
    return lines


class Internet:
    """Is the way to Claude open? Looked at all the time, apart from Jarvis: what goes wrong while it is closed says nothing about a version."""
    SLOW = 3                                # seconds for a look that normally takes half a second

    def __init__(self):
        self.gone = []                      # from when to when
        for k in range(3):                  # more than one, or a look that hangs would hide what comes after it
            threading.Thread(target=self.look, args=(k * 0.7,), daemon=True).start()

    def look(self, later):
        time.sleep(later)
        while True:
            began = time.time()
            try:
                c = http.client.HTTPSConnection("api.anthropic.com", timeout=6)
                c.request("GET", "/")
                c.getresponse().read()
                c.close()
                good = time.time() - began < self.SLOW
            except OSError:
                good = False
            if not good:
                self.gone.append((began, time.time()))
            time.sleep(2)

    def was_gone(self, since, until):
        return any(a < until and b > since for a, b in list(self.gone))


def early(x):
    """Was the answer given before the AI had looked at the result, and did it have to correct itself?"""
    return "" if not x["first"] else "  at once" if x["reply"] == x["first"] else f"  AT ONCE, THEN CORRECTED: {x['first'][:60]!r} -> {x['reply'][:60]!r}"


# ---- in the background: the tasks of tasks.py ----
def behind(names, times, model, effort, root=ROOT, sign=""):
    net, results, left, n = Internet(), [], {t: times for t in names}, 0
    while any(left.values()) and n < times + 3:
        names, n = [t for t in left if left[t]], n + 1
        box = tempfile.mkdtemp()
        env = {**os.environ, "NOCA_VOICE_TIMING": os.path.join(box, "timing.jsonl"), "PYTHONUTF8": "1", "NOCA_TASKS_WARM": "1"}
        r = subprocess.Popen([sys.executable, os.path.join(root, "tests", "tasks.py"), "--work", "--model", model, "--effort", effort, *names], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8", env=env)
        had = 0
        for line in r.stdout:
            try:
                x = json.loads(line)
            except ValueError:
                continue
            lines = read(env["NOCA_VOICE_TIMING"])
            time.sleep(0.1)
            if net.was_gone(time.time() - x["seconds"] - 1, time.time()):
                had = len(lines)
                print(f"   ----  {sign}{x['task']:<11}{x['seconds']:6.1f} s   the internet was gone: does not count", flush=True)
                continue
            left[x["task"]] -= 1
            results.append({"task": x["task"], "passed": x["passed"], "seconds": x["seconds"], "heard": x["heard"], "first": x["first"], "errors": x["errors"], "reply": x["reply"], "cost": x["cost"], "said": x["reply"][:160], "lines": lines[had:]})
            had = len(lines)
            for e in x["errors"]:
                print(f"         ({sign.strip()} {x['task']}: {e[:300]})", flush=True)
            print(f"   {'pass' if x['passed'] else 'FAIL'}  {sign}{x['task']:<11}{x['heard']:6.1f} s{early(x)}" + ("" if x["passed"] else f"   {x['reply'][:120]!r} {x['wrong'][:80]}"), flush=True)
    return results


# ---- on the screen ----
class Screen:
    def __init__(self, model, effort):
        os.environ["NOCA_VOICE_TAG"] = f"noca-bench-{os.getpid()}"
        self.box = tempfile.mkdtemp(prefix="Jarvis bench ")
        self.folder = os.path.join(os.path.expanduser("~"), "Downloads", f"Jarvis bench {os.getpid()}", "Holiday pictures")       # where Jarvis may open folders; removed at the end
        self.timing = os.environ["NOCA_VOICE_TIMING"] = os.path.join(self.box, "timing.jsonl")
        self.state, self.hits = os.path.join(self.box, "state.txt"), []
        self.window = os.path.join(self.box, "Jarvis bench window.exe")
        subprocess.run([os.path.join(os.environ["WINDIR"], "Microsoft.NET", "Framework64", "v4.0.30319", "csc.exe"), "/nologo", "/target:winexe", "/out:" + self.window, os.path.join(HERE, "bench_window.cs")],
                       check=True, capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
        os.makedirs(self.folder)        # last, so that nothing is left behind if something before it fails
        import core, hands, takeover
        core.log = lambda *a: None
        core.skills.PLAN = os.path.join(self.box, "task.json")
        self.core, self.hands, self.u = core, hands, ctypes.windll.user32
        self.told = []
        self.agent = core.Agent(model, on_text=lambda t: self.told.append(time.time()), effort=effort)
        self.mouse, self.taken = takeover.TakeOver(), False
        bench = self

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                bench.hits.append(self.path)
                data = (PAGE % (self.path.strip("/"), self.path.strip("/"), "<div>more</div>" * 40)).encode() if self.path[1:].isdigit() else b""
                self.send_response(200); self.send_header("Content-Type", "text/html"); self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.site, self.page = f"http://127.0.0.1:{self.server.server_port}", 100

    # what is on the screen
    def windows(self):
        found = {}

        @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
        def each(h, _):
            if self.u.IsWindowVisible(ctypes.c_void_p(h)) and self.hands.title_of(h):
                found[h] = self.hands.title_of(h)
            return True
        self.u.EnumWindows(each, None)
        return found

    def front(self):
        return self.hands.title_of(self.hands.u32.GetForegroundWindow())

    def until(self, good, seconds=2.5):
        end = time.time() + seconds
        while not good() and time.time() < end:
            time.sleep(0.05)
        return bool(good())

    def form(self):
        try:
            with open(self.state, encoding="utf-8-sig") as f:
                return json.load(f)
        except (OSError, ValueError):
            return {}

    def open_window(self):
        if os.path.exists(self.state):
            os.remove(self.state)
        subprocess.Popen([self.window, self.state])
        if not self.until(lambda: self.front() == "Jarvis bench window", 8):
            print("   (the test window did not come to the front)", flush=True)

    def open_page(self):
        self.page += 1
        self.hits.clear()
        os.startfile(f"{self.site}/{self.page}")
        self.until(lambda: f"Bench page {self.page}" in self.front(), 8)

    def close(self, before):
        """Only what this task has opened."""
        if "Bench page" in self.front():                # a tab of its own in the user's browser
            self.hands.signals[:20] = self.hands.struct.pack("5i", 1, 0, 0, 999, 0)
            self.hands.do({"action": "hotkey", "target": self.hands.FOCUS, "keys": ["ctrl", "w"]})
            self.until(lambda: "Bench page" not in self.front(), 2)
        for h, name in self.windows().items():
            if h not in before and any(w in name for w in ("Calculator", "Jarvis bench window", "Holiday pictures")):     # never a browser: the user's own tabs may be in it
                self.u.PostMessageW(ctypes.c_void_p(h), 0x10, 0, 0)
        time.sleep(0.6)

    def number(self):
        """What the Calculator shows."""
        h = next((h for h, n in self.windows().items() if n == "Calculator"), None)
        import skills
        try:
            return " ".join(str(i[1]) for i in skills.elements(h, 2) or []) if h else ""
        except ValueError:
            return ""                   # it gives its text a moment later

    def tasks(self):
        page = lambda: self.open_page()
        window = lambda: self.open_window()
        calc = lambda: (subprocess.Popen(["explorer", "shell:AppsFolder\\Microsoft.WindowsCalculator_8wekyb3d8bbwe!App"]), self.until(lambda: self.front() == "Calculator", 8))
        return {
            "calculator": (None, "open the Calculator", lambda r: self.until(lambda: self.front() == "Calculator")),
            "address": (None, "open the page {next}", lambda r: self.until(lambda: f"/{self.page}" in self.hits and f"Bench page {self.page}" in self.front())),
            "write": (window, "write Hello Meera into the field Name", lambda r: self.until(lambda: self.form().get("name", "").strip(" .") == "Hello Meera")),
            "press": (window, "press the Save button", lambda r: self.until(lambda: self.form().get("saved") == 1)),
            "form": (window, "write Meera as the name and Delhi as the city, tick Weekly report, and press Save", lambda r: self.until(lambda: self.form() == {"name": "Meera", "city": "Delhi", "weekly": True, "saved": 1})),
            "folder": (None, f"open the folder {self.folder}", lambda r: self.until(lambda: "Holiday pictures" in self.front())),
            "close": (window, "close the window Jarvis bench window", lambda r: self.until(lambda: "Jarvis bench window" not in self.windows().values())),
            "sum": (calc, "work out 12 times 7 in the Calculator", lambda r: "84" in r and self.until(lambda: "84" in self.number(), 6)),
            "read": (page, "what does the blue bag cost on this page?", lambda r: "749" in r),
            "scroll": (page, "scroll to the very end of this page", lambda r: self.until(lambda: "/end" in self.hits)),
        }

    place = None                        # where the pointer was left

    def pointer(self):
        p = ctypes.wintypes.POINT()
        self.u.GetCursorPos(ctypes.byref(p))
        return p.x, p.y

    def watch(self):
        """The user takes the mouse: stop at once."""
        first = self.agent.actions()
        while not self.over:
            now = self.pointer()
            idle = self.agent.actions() == first        # nothing of ours has moved it yet, also not since the last task
            if idle and self.place and abs(now[0] - self.place[0]) + abs(now[1] - self.place[1]) > 40 or self.mouse.look(time.time(), now, self.agent.actions()):
                self.taken = True
                self.agent.stop()
                return
            time.sleep(0.05)

    def run(self, names, times, sign=""):
        self.over, results = False, []
        net, left, n = Internet(), {t: times for t in names or self.tasks()}, 0
        while any(left.values()) and n < times + 2 and not self.taken:
            n += 1
            for name in [t for t in left if left[t]]:
                if self.taken:
                    break
                setup, words, good = self.tasks()[name]
                before = set(self.windows())
                if setup:
                    setup()
                elif name == "address":
                    self.page += 1
                    self.hits.clear()
                self.agent.warm()
                time.sleep(0.5)
                had = len(read(self.timing))
                self.mouse.begin((self.agent.actions() + 1) // 2 * 2)
                threading.Thread(target=self.watch, daemon=True).start()
                began = time.time()
                self.told.clear()
                try:
                    reply = self.agent.run(words.replace("{next}", f"{self.site}/{self.page}"))
                    took = time.time() - began
                    heard = self.told[-1] - began if self.told else took
                    passed = bool(good(reply)) and not self.taken
                    wrong = ""
                except Exception as e:
                    reply, passed, wrong, took = "", False, f"{type(e).__name__}: {e}", time.time() - began
                    heard = took
                self.over = True
                time.sleep(0.1)
                self.over, self.place = False, self.pointer()
                if self.taken:
                    print("   You took the mouse, so I stopped. Nothing of this task counts.", flush=True)
                    self.close(before)
                    break
                if net.was_gone(began, time.time()):
                    print(f"   ----  {sign}{name:<11}{took:6.1f} s   the internet was gone: does not count", flush=True)
                    self.close(before)
                    continue
                left[name] -= 1
                results.append({"task": name, "passed": passed, "seconds": round(took, 2), "heard": round(heard, 2), "first": getattr(self.agent, "told_first", ""), "reply": reply[:300], "cost": round(self.agent.meter.cost, 3), "said": reply[:160], "lines": read(self.timing)[had:]})
                print(f"   {'pass' if passed else 'FAIL'}  {sign}{name:<11}{heard:6.1f} s{early(results[-1])}" + ("" if passed else f"   {reply[:120]!r} {wrong[:120]}"), flush=True)
                self.close(before)
        self.agent.cool(at_once=True)
        try:
            os.rmdir(self.folder)       # only if they are empty
            os.rmdir(os.path.dirname(self.folder))
        except OSError as e:
            print("   (left behind:", e, ")")
        return results


def in_turns(a, model, effort):
    """On the screen only one can work at a time: once through with the old version, once with the new one, and so on."""
    done = {a.name: [], "against " + a.name: []}
    for n in range(a.times):
        for name, root, sign in (("against " + a.name, a.against, "old"), (a.name, ROOT, "new"))[::1 if n % 2 == 0 else -1]:
            part = f"part of {name}"
            path = os.path.join(KEPT, f"screen {part}.json")
            if os.path.exists(path):
                os.remove(path)
            r = subprocess.run([sys.executable, os.path.abspath(__file__), "--screen", "--times", "1", "--name", part, "--sign", sign + "  ", "--model", model, "--effort", effort, *(["--only", *a.only] if a.only else [])],
                               env={**os.environ, "NOCA_BENCH_ROOT": os.path.abspath(root), "PYTHONUTF8": "1"})
            if os.path.exists(path):
                with open(path, encoding="utf-8") as f:
                    done[name] += json.load(f)["results"]
                os.remove(path)
            if r.returncode == 3:       # the user wants the laptop back
                return done
    return done


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--screen", action="store_true"), p.add_argument("--times", type=int, default=3), p.add_argument("--only", nargs="*"), p.add_argument("--name", default="now"), p.add_argument("--against"), p.add_argument("--against-model"), p.add_argument("--sign", default="", help=argparse.SUPPRESS), p.add_argument("--model"), p.add_argument("--effort")
    a = p.parse_args()
    config = {"model": "sonnet", "effort": ""}
    if os.path.exists(os.path.join(ROOT, "config.json")):
        with open(os.path.join(ROOT, "config.json"), encoding="utf-8") as f:
            config.update({k: v for k, v in json.load(f).items() if k in config})
    model, effort = a.model or config["model"], config["effort"] if a.effort is None else a.effort
    print(f"{'On the screen' if a.screen else 'In the background'}, {model} {effort}, {a.times} times:", flush=True)
    names, done, taken = a.only or list(BEHIND), {}, False
    if a.screen and a.against:
        done = in_turns(a, model, effort)
    elif a.screen:
        screen = Screen(model, effort)
        done[a.name], taken = screen.run(a.only, a.times, a.sign), screen.taken
    elif a.against:
        def one(name, root, sign, model):
            done[name] = behind(names, a.times, model, effort, root, sign)
        both = [threading.Thread(target=one, args=x) for x in ((a.name, ROOT, "new  ", model), ("against " + a.name, a.against, "old  ", a.against_model or model))]
        [t.start() for t in both], [t.join() for t in both]
    else:
        done[a.name] = behind(names, a.times, model, effort)
    os.makedirs(KEPT, exist_ok=True)
    for name in sorted(done, reverse=True):
        if not done[name]:
            print(f"{name}: nothing was measured.")
            continue
        short = table(done[name], name) if not a.sign else {}
        with open(os.path.join(KEPT, f"{'screen' if a.screen else 'behind'} {name}.json"), "w", encoding="utf-8") as f:
            json.dump({"name": name, "when": time.strftime("%Y-%m-%d %H:%M"), "model": model, "effort": effort, **short, "results": done[name]}, f, ensure_ascii=False)
    sys.stdout.flush()
    os._exit(3 if taken else 0)


if __name__ == "__main__":
    main()
