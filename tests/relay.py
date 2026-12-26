"""A pretend relay for the tests: takes and gives messages like ntfy does, and can lose, repeat or refuse them. python tests/relay.py [port]"""
import json, secrets, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, port=0, host="127.0.0.1"):
        super().__init__((host, port), Handler)
        self.kept, self.files, self.lines, self.all, self.lose, self.full, self.wait = [], {}, [], [], 0, False, threading.Condition()
        self.far = 0, 0             # as if it were on another continent: seconds for a message on a new line, and on one that is open already
        self.base = f"http://127.0.0.1:{self.server_port}"
        threading.Thread(target=self.serve_forever, daemon=True).start()

    def give(self, topic, text, keep=True, more=None):
        m = {"id": secrets.token_urlsafe(9), "time": int(time.time()), "event": "message", "topic": topic, "message": text, **(more or {})}
        with self.wait:
            self.all.append(m)
            if keep:
                self.kept.append(m)
            for topics, box in self.lines:
                if topic in topics:
                    box.append(m)
            self.wait.notify_all()
        return m

    def cut(self):
        """All connections break."""
        with self.wait:
            for _, box in self.lines:
                box.append(None)
            self.wait.notify_all()


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def answer(self, code, data=b"{}"):
        self.send_response(code)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def take(self):
        s, data = self.server, self.rfile.read(int(self.headers.get("Content-Length") or 0))
        time.sleep(s.far[getattr(self, "used", 0)])
        self.used = 1
        if s.full:
            return self.answer(429)
        topic = self.path.strip("/")
        if self.headers.get("Filename") or len(data) > 4096:
            name = secrets.token_hex(6)
            s.files[name] = data
            m = s.give(topic, "You received a file", more={"attachment": {"name": "p", "size": len(data), "url": f"http://{self.headers['Host']}/file/{name}.bin"}})
        elif s.lose:
            s.lose -= 1
            m = {"id": "lost"}
        else:
            m = s.give(topic, data.decode(), self.headers.get("Cache") != "no")
        self.answer(200, json.dumps(m).encode())
    do_POST = do_PUT = take

    def do_GET(self):
        s, u = self.server, urlsplit(self.path)
        if u.path.startswith("/file/"):
            data = s.files.get(u.path[6:].split(".")[0])
            return self.answer(200 if data else 404, data or b"")
        q, topics, box = parse_qs(u.query), u.path.strip("/").removesuffix("/json").split(","), []
        since, poll = q.get("since", [""])[0], "poll" in q
        with s.wait:
            old = [m for m in s.kept if m["topic"] in topics]
            if since and since[-1] in "smh" and since[:-1].isdigit():
                box += [m for m in old if m["time"] >= time.time() - int(since[:-1]) * {"s": 1, "m": 60, "h": 3600}[since[-1]]]
            elif since and since != "all" and any(m["id"] == since for m in old):
                box += old[[m["id"] for m in old].index(since) + 1:]
            elif since or poll:
                box += old
            mine = (topics, box)
            s.lines.append(mine)
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson")
        self.send_header("Connection", "close")
        self.end_headers()
        try:
            here = lambda m: {**m, "attachment": {**m["attachment"], "url": f"http://{self.headers['Host']}/file/" + m["attachment"]["url"].split("/file/")[1]}} if "attachment" in m else m
            say = lambda m: (self.wfile.write(json.dumps(here(m)).encode() + b"\n"), self.wfile.flush())
            say({"id": "o", "event": "open", "topic": topics[0]})
            while True:
                with s.wait:
                    if not box and not poll:
                        s.wait.wait(1)
                    now, box[:] = list(box), []
                for m in now:
                    if m is None:
                        return
                    say(m)
                if poll:
                    return
                if not now:
                    say({"id": "k", "event": "keepalive", "topic": topics[0]})
        except OSError:
            pass
        finally:
            with s.wait:
                s.lines.remove(mine)
            self.close_connection = True


class Voice:
    silent, said = False, []

    def say(self, text, part=False):
        if not self.silent:
            self.said.append(text)


class App:
    """As much of the app as remote.py uses. A command runs until the test lets it end."""
    def __init__(self, r, base):
        self.cfg, self.state, self.line, self.pending, self.voice, self.agent = {"name": "Jarvis"}, "asleep", "", None, Voice(), self
        self.command = ""
        self.times = []
        self.did, self.added, self.end, self.stopped, self.remote = [], [], threading.Event(), 0, r.Remote(self, base)

    def wake(self, why, quiet=False):
        self.state = "awake"

    def sleep(self, quiet=False, keep=0):
        self.state = "asleep"
        self.voice.say("Going to sleep.")

    def start(self, text):
        self.state, self.command = "working", text.removeprefix("(begins) ")
        self.did.append(text)
        self.times.append((time.time(), text))
        self.end.clear()
        threading.Thread(target=self.work, daemon=True).start()

    @staticmethod
    def means_stop(text):
        return text in ("stop", "stop stop")

    def prepare(self):
        self.did.append("(gets ready)")
        self.times.append((time.time(), self.did[-1]))

    def ahead_of(self, text):
        self.did.append("(hears) " + text)
        self.times.append((time.time(), self.did[-1]))

    def start_early(self, text):
        self.start("(begins) " + text)

    def go_on(self, text, over):
        self.did.append(("(all) " if over else "(more) ") + text)
        self.times.append((time.time(), self.did[-1]))

    def work(self):
        self.end.wait(20)
        self.state = "awake"
        self.voice.say("aloud")
        self.remote.finished("Stopped." if self.stopped else getattr(self, "finish", "It is done."))

    def add(self, text):
        self.added.append(text)
        return True

    def stop(self):
        self.stopped += 1
        self.end.set()

    def answer(self, ok):
        p = self.pending
        if p and not p["done"].is_set():
            p["ok"] = ok
            p["done"].set()

    def question(self, text, wait=5):
        """What app.permissions() does."""
        p = self.pending = {"text": text, "done": threading.Event(), "ok": False}
        asked = self.remote.ask(p)
        p["done"].wait(wait)
        self.pending = None
        self.remote.asked(p)
        return asked, p["ok"]


if __name__ == "__main__":
    s = Server(int(sys.argv[1]) if len(sys.argv) > 1 else 8765, "127.0.0.1")
    print(s.base, flush=True)
    threading.Event().wait()
