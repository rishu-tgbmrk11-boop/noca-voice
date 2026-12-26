"""Another AI than Claude, with a pretend server in the place of Google and others: what is sent, limits, errors, stop and corrections.
Nothing goes to the internet, and nothing on the screen is touched."""
import copy, http.server, io, json, os, queue, sys, tempfile, threading, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.stdout.reconfigure(encoding="utf-8")
import brain, core
from PIL import Image, ImageGrab

bad, asked, script = 0, [], queue.Queue()


def same(what, got, want):
    global bad
    bad += got != want
    print("ok " if got == want else "BAD", what, "|", str(got)[:170], flush=True)


class Server(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_POST(self):
        m = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        asked.append((self.path, self.headers.get("Authorization"), m))
        status, body = script.get(timeout=5)
        if callable(body):
            body = body(m)
        if status == "stream":          # piece by piece, with a pause in seconds before each
            self.send_response(200), self.send_header("Content-Type", "text/event-stream"), self.end_headers()
            for wait, piece in body:
                time.sleep(wait)
                self.wfile.write(f"data: {piece if isinstance(piece, str) else json.dumps({'choices': [{'delta': piece}]})}\n\n".encode()), self.wfile.flush()
            return
        data = (body if isinstance(body, str) else json.dumps(body)).encode()
        try:
            self.send_response(status), self.send_header("Content-Length", str(len(data))), self.end_headers(), self.wfile.write(data)
        except OSError:
            pass                        # it was told to stop, and no longer listens


server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Server)
threading.Thread(target=server.serve_forever, daemon=True).start()
said = lambda text=None, *calls: (200, {"choices": [{"message": {"role": "assistant", "content": text, **({"tool_calls": list(calls)} if calls else {})}}]})
call = lambda name, n=1, **given: {"id": f"c{n}", "type": "function", "function": {"name": name, "arguments": json.dumps(given)}, "extra_content": {"google": {"thought_signature": f"note{n}"}}}
full = lambda what: (429, json.dumps({"error": {"code": 429, "message": what}}))
brain.CHOICE = os.path.join(tempfile.mkdtemp(), "creds", "brain.json")
os.environ["TEST_CHOICE"] = brain.CHOICE
kind = {"name": "Test AI", "base": f"http://127.0.0.1:{server.server_port}/v1", "models": ["best", "simple"], "more": {"reasoning_effort": "low"}}

# ---- the key ----
same("nothing chosen: Claude", (brain.chosen(), brain.name()), (None, "Claude"))
brain.save(kind, "secret-key-123")
same("the key is not readable in the file", "secret-key-123" in open(brain.CHOICE, encoding="utf-8").read(), False)
same("but Windows opens it again for this user", brain.key(brain.chosen()), "secret-key-123")
same("simple tool descriptions", brain.plainer({"title": "x", "type": "object", "properties": {"x": {"anyOf": [{"type": "number"}, {"type": "null"}], "default": None}, "steps": {"items": {"additionalProperties": True, "type": "object"}, "type": "array"}}})["properties"]["x"], {"type": "number"})
same("how long to wait", (brain.rest('"retryDelay": "17s"', {}), brain.rest("x", {"retry-after": "9"}), brain.rest("GenerateRequestsPerDayPerProjectPerModel-FreeTier", {}) > 600), (17.0, 9.0, True))

# ---- in the place of Claude Code: core.py itself does the talking ----
ImageGrab.grab = lambda **k: Image.new("RGB", (192, 108))
_mmap = core.mmap.mmap
core.mmap.mmap = lambda a, b, tagname=None: _mmap(a, b)
core.log = lambda *a: None
core.skills.PLAN = os.path.join(tempfile.mkdtemp(), "task.json")
real = core.subprocess.Popen


def popen(args, **k):
    """The brain from this folder, with pretend hands."""
    if str(args[1]).endswith("brain.py"):
        code = f"import os, sys, runpy; sys.path.insert(0, {os.path.dirname(HERE)!r}); import brain; brain.CHOICE = os.environ['TEST_CHOICE']; import asyncio; [s.reconfigure(encoding='utf-8') for s in (sys.stdin, sys.stdout)]; asyncio.run(brain.Session(brain.chosen(), sys.argv[1], {os.path.join(HERE, 'fake_hands.py')!r}).run())"
        args = [sys.executable, "-c", code, args[3]]
    return real(args, **k)


core.subprocess.Popen = popen
heard, steps = [], []
a = core.Agent("x", on_text=heard.append, on_step=lambda n, g: steps.append((n, g)))
a.warm(); time.sleep(2.5)


def run(words, *answers):
    asked.clear(), heard.clear(), steps.clear()
    for one in answers:
        script.put(one)
    return a.run(words)


r = run("what time is it", said("It is noon."))
first = asked[0][2]
same("a question", (r, "".join(heard), a.turns), ("It is noon.", "It is noon.", 1))
same("where it goes, with the key", (asked[0][0], asked[0][1], first["model"], first["reasoning_effort"]), ("/v1/chat/completions", "Bearer secret-key-123", "best", "low"))
same("it gets the rules, the picture and the words", (first["messages"][0]["role"], [p["type"] for p in first["messages"][1]["content"]], "what time is it" in first["messages"][1]["content"][1]["text"]), ("system", ["image_url", "text"], True))
same("no words about tools it does not have", "use WebSearch and WebFetch and answer" in first["messages"][0]["content"], False)
same("the tools, also the steps in full", ([t["function"]["name"] for t in first["tools"]], "name" in next(t for t in first["tools"] if t["function"]["name"] == "do_steps")["function"]["parameters"]["properties"]["steps"]["items"]["properties"]), (["click_on", "do_steps", "show_where", "wait"], True))
same("what it used", a.meter.last, "That took 1 request to your AI. A free key allows only some number of them per day.")

r = run("press go", said(None, call("click_on", names=["Go"]), call("do_steps", 2, steps=[{"do": "wait"}])), said("Done, pressed."))
m = asked[1][2]["messages"][-4:]
same("two tools at once", (r, steps), ("Done, pressed.", [("click_on", {"names": ["Go"]}), ("do_steps", {"steps": [{"do": "wait"}]})]))
same("the results go back in order, the picture after them", [x["role"] for x in m], ["assistant", "tool", "tool", "user"])
same("with its own notes, unchanged", (m[0]["tool_calls"][0]["extra_content"], m[1]["tool_call_id"], m[2]["content"]), ({"google": {"thought_signature": "note1"}}, "c1", "1 steps done"))
r = run("press missing", said(None, call("click_on", names=["Missing"])), said("There is no such button."))
same("a tool that fails: it is told why", (r, "ERROR" in asked[1][2]["messages"][-1]["content"] and "Nothing in this window" in asked[1][2]["messages"][-1]["content"]), ("There is no such button.", True))
r = run("bad json", said(None, {"id": "c1", "type": "function", "function": {"name": "click_on", "arguments": "{oops"}}), said("Sorry."))
same("a call that makes no sense does no harm", (r, steps), ("Sorry.", []))

# ---- limits and errors ----
r = run("again", said(None, call("click_on", names=["Go"])), full("Quota exceeded: GenerateRequestsPerDayPerProjectPerModel-FreeTier"), said("Done."))
same("the best model is used up for today: the next one goes on", (r, [x[2]["model"] for x in asked]), ("Done.", ["best", "best", "simple"]))
last = asked[2][2]["messages"]
same("and gets the conversation in words, without the notes of the other", (any(x.get("tool_calls") or x["role"] == "tool" for x in last), any("(I used: click_on" in str(x["content"]) for x in last)), (False, True))
r = run("and now", full("Quota exceeded: requests per day"))
same("all are used up: it says so, and does not try again and again", ("limit of your Test AI key is used up" in r, len(asked)), (True, 1))
a.cool(); time.sleep(0.5)
r = run("hello", full('"retryDelay": "2s"'), full('"retryDelay": "2s"'), said("Hello."))
same("only too fast: waits a moment", (r, len(asked)), ("Hello.", 3))
a.cool(); r = run("hello", (503, "busy"), said("Hi."))
same("a busy server is asked again", (r, len(asked)), ("Hi.", 2))
r = run("hello", (400, "Unknown field: reasoning_effort"), said("Hi."))
same("an AI that does not know the effort", (r, "reasoning_effort" in asked[1][2]), ("Hi.", False))
r = run("hello", (400, "Function call is missing a thought_signature"), said("Hi.")) if any(x.get("tool_calls") for x in asked[-1][2]["messages"]) else "Hi."
same("notes it does not accept", r, "Hi.")
r = run("hello", (401, "no"))
same("a wrong key", "does not accept your key" in r, True)

# ---- while it works ----
a.cool()
threading.Timer(0.3, lambda: a.add("make it blue")).start()       # early: the wait ends as soon as something moves on the screen
r = run("draw", said(None, call("wait", seconds=3)), said("It is blue."))
same("a correction halfway reaches it", (r, "make it blue" in str([m.get("content") for m in asked[-1][2]["messages"][1:]])), ("It is blue.", True))
threading.Timer(1.5, a.stop).start()
began = time.time(); r = run("draw", said(None, call("wait", seconds=6)))
same("stop, during a tool", (r, time.time() - began < 4), ("Stopped.", True))
time.sleep(0.3); a.cool()
thinks = threading.Event()              # how long a cold start takes is another matter
slow = lambda m: (thinks.set(), time.sleep(4), said("Too late.")[1])[2]
threading.Thread(target=lambda: (thinks.wait(30), time.sleep(0.5), stopped.append(time.time()), a.stop()), daemon=True).start(); stopped = []; r = run("think", (200, slow))
same("stop, while it thinks", (r, time.time() - stopped[0] < 2.5), ("Stopped.", True))
a.cool(); time.sleep(2)
script.queue.clear()
r = run("go on", said("Here I am."))
same("and it goes on working afterwards", r, "Here I am.")

# ---- waking up, and trying a key ----
script.put(said("WAKE")); asked.clear()
same("asked whether it should wake up", (core.asks_to_wake("Jarvis are you alive", "Jarvis"), asked[0][2]["model"], "tools" in asked[0][2]), (True, "simple", False))
script.put(said(None, call("report", colour="Red")))
same("a key that works", brain.try_out(brain.chosen()), None)
script.put(said("It is red."))
same("an AI that cannot use tools is not taken", "does not use tools" in brain.try_out(brain.chosen()), True)
script.put((401, "no"))
same("nor a wrong key", "does not accept your key" in brain.try_out(brain.chosen()), True)
a.cool(at_once=True)
# ---- the answer while it is being written ----
times = []
heard_at = a.on_text
a.on_text = lambda t: (times.append(time.time()), heard.append(t))
words = ["The first sentence ", "is here. ", "The second one ", "takes longer."]
began = time.time()
reply = run("tell me something long", ("stream", [(0, {"role": "assistant", "content": None})] + [(0.5, {"content": w}) for w in words] + [(0.6, "[DONE]")]))
same("a streamed answer is complete", (reply, "".join(heard).strip()), ("".join(words), "".join(words)))
same("its first sentence is spoken while the rest is still coming", len(times) >= 2 and times[-1] - times[0] > 0.7, True)
half = json.dumps({"action": "x" * 30})
reply = run("do two things", ("stream", [(0, {"content": "I look first. "}), (0, {"tool_calls": [{"index": 0, "id": "s1", "type": "function", "function": {"name": "no_such_tool", "arguments": half[:9]}, "extra_content": {"google": {"thought_signature": "n1"}}}]}),
             (0, {"tool_calls": [{"index": 0, "function": {"arguments": half[9:]}}]}), (0, {"tool_calls": [{"index": 0, "id": "s2", "type": "function", "function": {"name": "no_such_tool", "arguments": "{}"}}]}), (0, "[DONE]")]), said("Both done."))
back = [m for m in asked[-1][2]["messages"] if m.get("tool_calls")][-1]["tool_calls"]
same("streamed calls are put together", [(c["id"], c["function"]["arguments"], "index" in c) for c in back], [("s1", half, False), ("s2", "{}", False)])
same("with the notes of Gemini", back[0]["extra_content"], {"google": {"thought_signature": "n1"}})
same("one sentence before an action is not spoken", (reply, "".join(heard).strip()), ("Both done.", "Both done."))
reply = run("and one that cannot stream", (400, json.dumps({"error": {"message": "stream is not supported"}})), said("Fine."))
same("an AI that cannot stream is asked again without it", (reply, asked[-1][2].get("stream")), ("Fine.", None))
a.cool(); a.warm(); time.sleep(2.5)       # a new one, which streams again
reply = run("with a broken stream", ("stream", [(0, {"tool_calls": [{"index": 0, "id": "b1", "function": {"name": "wait", "arguments": '{"secon'}}]})]), said("In one piece."))
same("a broken stream is asked for again in one piece", (reply, len(asked), asked[-1][2].get("stream")), ("In one piece.", 2, None))
a.on_text = heard_at

print(f"{bad} wrong" if bad else "all pass", flush=True)
os._exit(bad > 0)
