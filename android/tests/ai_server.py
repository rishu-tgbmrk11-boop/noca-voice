"""An AI for testing the app without a key. It talks like OpenAI's API on this computer; an emulator reaches it at http://10.0.2.2:<port>/v1.
Scripted: a list of steps, each a function (messages) -> answer. Or real: Claude Code on this computer gives the answers (uses your own Claude limit)."""
import base64, http.server, json, os, re, subprocess, threading, time

HIDE = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def text(words):
    return {"role": "assistant", "content": words}


def use(*calls):
    """use(("tap", {"name": "Send"}), ...)"""
    return {"role": "assistant", "content": None, "tool_calls": [{"id": f"c{n}", "type": "function", "function": {"name": a, "arguments": json.dumps(b)}} for n, (a, b) in enumerate(calls)]}


def said(messages):
    """The text of the last message: the result of the last action, and the screen after it."""
    c = messages[-1]["content"]
    return c if isinstance(c, str) else " ".join(p.get("text", "") for p in c)


def number(messages, what):
    """The number of the first line on the screen that fits, such as 'Button "Send'."""
    m = re.search(rf"^(\d+) {what}", said(messages), re.M | re.I)
    return int(m[1]) if m else 0


class Server:
    def __init__(self, port=8765):
        self.hears = lambda wav: "NOTHING"
        self.steps, self.asked, self.model, self.port, self.status = [], [], None, port, []
        self.streams, self.wait, self.pace, self.lines = True, 0, 0, 0      # seconds until its first word, and between two pieces; how many lines were opened to it
        me = self

        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"       # the line stays open for the next question, as with the real ones

            def setup(self):
                me.lines += 1
                super().setup()

            def do_GET(self):               # the app opens its line before it has something to ask
                self.send_response(404)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def stream(self, m):
                """Piece by piece, as Gemini and OpenRouter do it."""
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Transfer-Encoding", "chunked")
                self.end_headers()

                def put(d):
                    b = f"data: {d if isinstance(d, str) else json.dumps({'choices': [{'index': 0, 'delta': d}]})}\n\n".encode()
                    self.wfile.write(f"{len(b):x}\r\n".encode() + b + b"\r\n")
                    self.wfile.flush()
                    time.sleep(me.pace)
                put({"role": "assistant", "content": None})
                if m.get("breaks"):
                    put({"tool_calls": [{"index": 0, "id": "b", "function": {"name": "wait", "arguments": '{"secon'}}]})
                    self.wfile.write(b"0\r\n\r\n")
                    return
                for w in re.findall(r"\S+\s*", m.get("content") or ""):
                    put({"content": w})
                for k, c in enumerate(m.get("tool_calls") or []):
                    f = c["function"]
                    if c.get("odd"):            # Gemini: all calls are number 0, each comes whole, with a note of its own
                        put({"tool_calls": [{"index": 0, "id": c["id"], "type": "function", "function": f, "extra_content": {"google": {"thought_signature": "sig" + c["id"]}}}]})
                        continue
                    put({"tool_calls": [{"index": k, "id": c["id"], "type": "function", "function": {"name": f["name"], "arguments": ""}}]})
                    for a in re.findall(r"(?s).{1,9}", f["arguments"]):
                        put({"tool_calls": [{"index": k, "function": {"arguments": a}}]})
                put("[DONE]")
                self.wfile.write(b"0\r\n\r\n")

            def do_POST(self):
                q = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                me.asked.append(q)
                me.key = self.headers.get("Authorization")
                code, answer = me.status.pop(0) if me.status else (200, None)
                if code == 200:
                    m = me.answer(q)
                    time.sleep(me.wait)
                    if q.get("stream") and me.streams:
                        try:
                            return self.stream(m)
                        except OSError:
                            return
                    answer = {"choices": [{"message": m}]}
                body = json.dumps(answer).encode()
                try:
                    self.send_response(code)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                except OSError:
                    pass                # the app was told to stop

            def log_message(self, *a):
                pass
        self.http = http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler)
        threading.Thread(target=self.http.serve_forever, daemon=True).start()

    def answer(self, q):
        if not q.get("tools"):
            sound = [p for m in q["messages"] if isinstance(m["content"], list) for p in m["content"] if p["type"] == "input_audio"]
            return text(self.hears(base64.b64decode(sound[0]["input_audio"]["data"])) if sound else "ready")
        if self.model:
            return claude(q, self.model)
        step = self.steps.pop(0) if self.steps else (lambda m: text("The script is over."))
        return step(q["messages"]) if callable(step) else step

    def close(self):
        self.http.shutdown()


FORM = """You are the brain behind an API with tool calls. The conversation so far is below. Answer with only one JSON object and nothing else:
{"tool_calls": [{"name": "...", "arguments": {...}}, ...]} to use tools, or {"text": "..."} for your last message to the user.
The tools:
"""


def claude(q, model):
    messages, parts = q["messages"], []
    for m in messages[1:]:
        c = m.get("content")
        if m.get("tool_calls"):
            parts.append("YOU used: " + json.dumps([{"name": t["function"]["name"], "arguments": t["function"]["arguments"]} for t in m["tool_calls"]], ensure_ascii=False))
        elif isinstance(c, list):
            for p in c:
                parts.append(p["text"] if p["type"] == "text" else {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": p["image_url"]["url"].split(",", 1)[1]}})
        else:
            parts.append({"user": "USER: ", "assistant": "YOU said: ", "tool": "RESULT: "}[m["role"]] + (c or ""))
    content = [p if isinstance(p, dict) else {"type": "text", "text": p} for p in parts] + [{"type": "text", "text": "Your next message, as JSON:"}]
    system = messages[0]["content"] + "\n\n" + FORM + json.dumps([t["function"] for t in q["tools"]], ensure_ascii=False)
    env = {k: v for k, v in os.environ.items() if not k.startswith("CLAUDE")}
    r = subprocess.run(["claude", "-p", "--model", model, "--tools", "", "--strict-mcp-config", "--setting-sources", "", "--no-session-persistence", "--system-prompt", system,
                        "--input-format", "stream-json", "--output-format", "stream-json", "--verbose"], input=json.dumps({"type": "user", "message": {"role": "user", "content": content}}) + "\n",
                       capture_output=True, text=True, encoding="utf-8", env=env, timeout=80, creationflags=HIDE)
    lines = [json.loads(l) for l in r.stdout.splitlines() if l.startswith("{")]
    out = next((l.get("result") for l in lines if l.get("type") == "result"), "") or ""
    m = re.search(r"\{.*\}", out, re.S)
    try:
        a = json.loads(m[0])
    except (TypeError, ValueError):
        return text(out or "The brain gave no answer.")
    return use(*[(t["name"], t.get("arguments") or {}) for t in a["tool_calls"]]) if a.get("tool_calls") else text(a.get("text", "Done."))
