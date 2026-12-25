"""Another brain than Claude Code, for people without a Claude plan: any AI with an OpenAI-like API and a key, such as a free one from Google Gemini.
It takes the place of the `claude` program: core.py talks to both in the same way, so stopping, corrections and the safety checks are the same.
Choose it with: .venv\\Scripts\\python brain.py --setup      Go back to Claude with: .venv\\Scripts\\python brain.py --claude"""
import argparse, asyncio, base64, ctypes, getpass, json, os, re, sys, threading, time
from ctypes import wintypes
import httpx

HERE = os.path.dirname(os.path.abspath(__file__))
CHOICE = os.path.join(HERE, "creds", "brain.json")      # never leaves this computer; the key in it only opens for this Windows user
KINDS = {
    "gemini": {"name": "Google Gemini", "base": "https://generativelanguage.googleapis.com/v1beta/openai", "page": "https://aistudio.google.com/apikey",
               # Best first. Each has a limit of its own, so when one is used up for now, the next one goes on.
               "models": ["gemini-4-hydrogen", "gemini-helium", "gemini-3.8-flash", "gemini-3.6-flash", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite"], "more": {"reasoning_effort": "low"}},
    "openrouter": {"name": "OpenRouter", "base": "https://openrouter.ai/api/v1", "page": "https://openrouter.ai/settings/keys", "models": ["openrouter/free"], "more": {}},
}
NOTICE = """
Before you use a free key, you should know:
  - What Jarvis sees and hears as a command is sent to that company: also PICTURES OF YOUR WHOLE SCREEN.
  - Google says that it may use what is sent with a free key to improve its products, and that people may read it.
    It asks you not to send anything private. So close private things first, or say "never look at my ..." to hide an app.
  - Google's free keys are for adults, and not for use in the EU/EEA, the UK or Switzerland.
  - Free keys allow only a limited number of requests a day. One task takes about 2 to 20.
  - Jarvis was built and tested with Claude. Other AIs make more mistakes. Watch it while it works."""
PICTURES = 3                        # how many pictures of the screen it keeps in mind
STEP = {"do": {"type": "string", "enum": ["click_on", "click", "type", "keys", "scroll", "drag", "wait"]}, "name": {"type": "string"}, "text": {"type": "string"},
        "keys": {"type": "array", "items": {"type": "string"}}, **{k: {"type": "number"} for k in ("x", "y", "x1", "y1", "x2", "y2", "seconds", "count", "amount")},
        "button": {"type": "string"}, "direction": {"type": "string"}}


# ---- the key ----
class Blob(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_char))]


def locked(data, lock=True):
    """Encrypted by Windows, so that only this user on this computer can open it again."""
    given, got = Blob(len(data), ctypes.create_string_buffer(data, len(data))), Blob()
    ctypes.windll.kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    act = ctypes.windll.crypt32.CryptProtectData if lock else ctypes.windll.crypt32.CryptUnprotectData
    if not act(ctypes.byref(given), None, None, None, None, 1, ctypes.byref(got)):
        raise ValueError("Windows could not open the saved key. Set it up again: brain.py --setup")
    try:
        return ctypes.string_at(got.data, got.size)
    finally:
        ctypes.windll.kernel32.LocalFree(got.data)


def chosen():
    """{name, base, models, more} of the AI that was set up instead of Claude, or None."""
    try:
        with open(CHOICE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def name():
    return (chosen() or {}).get("name", "Claude")


def key(choice):
    return locked(base64.b64decode(choice["key"]), False).decode() if choice.get("key") else ""


def save(kind, secret):
    os.makedirs(os.path.dirname(CHOICE), exist_ok=True)
    with open(CHOICE, "w", encoding="utf-8") as f:
        json.dump({**{k: kind[k] for k in ("name", "base", "models", "more")}, "key": base64.b64encode(locked(secret.encode())).decode() if secret else ""}, f, indent=1)


# ---- asking the AI ----
def grow(whole, piece):
    """Puts a piece of a streamed answer to what is there already."""
    for k, new in piece.items():
        old = whole.get(k)
        if new is None or k == "index":
            continue
        if k == "tool_calls":
            calls = whole.setdefault(k, [])
            for p in new:
                at = p.get("index", max(0, len(calls) - 1))
                same = calls[at] if at < len(calls) else None
                if same is not None and p.get("id") and same.get("id") and same["id"] != p["id"]:
                    same = None         # Gemini gives every call the same number, but an id of its own
                if same is None:
                    same = {}
                    calls.append(same)
                grow(same, p)
        elif isinstance(old, dict) and isinstance(new, dict):
            grow(old, new)
        elif isinstance(old, list) and isinstance(new, list):
            old.extend(new)
        elif isinstance(old, str) and isinstance(new, str) and k in ("content", "arguments", "reasoning", "reasoning_content", "refusal"):
            whole[k] = old + new
        elif not (k == "name" and old):
            whole[k] = new if not isinstance(new, dict) else {}
            if isinstance(new, dict):
                grow(whole[k], new)


def sound(whole):
    """Did a streamed answer arrive in one piece?"""
    try:
        for c in whole.get("tool_calls") or []:
            json.loads(c["function"].get("arguments") or "{}")
            if not c["function"]["name"]:
                return False
    except (ValueError, LookupError, TypeError, AttributeError):
        return False
    return bool(whole.get("tool_calls") or whole.get("content"))


class Refused(Exception):
    """Nothing will change this soon. The text is for the user."""


class AI:
    def __init__(self, choice, alive=lambda: None):
        self.choice, self.alive, self.model, self.requests = choice, alive, None, 0
        self.more, self.resting = dict(choice.get("more") or {}), {}      # resting: models whose limit is used up, and until when
        self.http = httpx.AsyncClient(headers={"Authorization": "Bearer " + key(choice)} if choice.get("key") else {}, timeout=httpx.Timeout(90, connect=15), limits=httpx.Limits(keepalive_expiry=240))      # the line stays open between commands
        self.streams = True

    def next_model(self):
        """The best one that is not used up, or None."""
        return next((m for m in self.choice["models"] if self.resting.get(m, 0) < time.time()), None)

    async def send(self, q, live):
        """(the reply, the whole message if it came piece by piece). live gets the words so far."""
        async with self.http.stream("POST", self.choice["base"].rstrip("/") + "/chat/completions", json=q) as r:
            if r.status_code != 200 or not r.headers.get("content-type", "").startswith("text/event-stream"):
                await r.aread()
                return r, None
            whole = {"role": "assistant"}
            async for line in r.aiter_lines():
                try:
                    d = json.loads(line[5:]) if line.startswith("data:") else {}
                    if "error" in d:    # it broke off in the middle
                        raise httpx.ReadError(str(d["error"])[:200])
                    piece = (d.get("choices") or [{}])[0].get("delta") or {}
                except (ValueError, AttributeError):
                    continue            # [DONE]
                grow(whole, piece)
                words = whole.get("content")
                if live and piece.get("content") and isinstance(words, str) and not whole.get("tool_calls") and "<think" not in words and "<thought" not in words:
                    live(words)
            return r, whole

    async def ask(self, messages, tools=None, live=None):
        """Returns the message of the AI. Changes `messages` if another model has to take over: it cannot use the notes of the one before."""
        broken = 0
        while True:
            model = self.next_model()
            if not model:
                soonest = min(self.resting.values()) - time.time()
                if soonest > 45:
                    raise Refused(f"The limit of your {self.choice['name']} key is used up for now. " + ("Try again tomorrow." if soonest > 7200 else f"Try again in {max(1, round(soonest / 60))} minutes."))
                await self.sleep(soonest + 0.5)
                continue
            if self.model and model != self.model:
                messages[:] = in_words(messages)
            self.model = model
            self.requests += 1
            try:
                r, whole = await self.send({"model": model, "messages": messages, **self.more, **({"tools": tools} if tools else {}), **({"stream": True} if self.streams else {})}, live)
            except httpx.HTTPError as e:
                broken += 1
                if broken > 2:
                    raise ConnectionError(f"{type(e).__name__}")
                await self.sleep(broken)
                continue
            if whole is not None and not sound(whole):
                self.streams = False        # it cannot stream properly: from now on it is asked for the whole answer
                continue
            if r.status_code == 200:
                try:
                    answer = whole or r.json()["choices"][0]["message"]
                    if answer.get("content") or answer.get("tool_calls"):
                        return answer
                except (ValueError, LookupError, TypeError, AttributeError):
                    pass
                broken += 1                 # an empty answer
                if broken > 2:
                    raise ConnectionError("it gave no answer")
                continue
            said = r.text[:3000]
            if r.status_code == 429 or (r.status_code == 402 and len(self.choice["models"]) > 1):
                self.resting[model] = time.time() + rest(said, r.headers)
            elif r.status_code in (401, 403):
                raise Refused(f"{self.choice['name']} does not accept your key. A new key needs a minute. Otherwise set it up again.")
            elif r.status_code == 404 and len(self.choice["models"]) > 1:
                self.resting[model] = time.time() + 86400       # this model does not exist any more
            elif r.status_code == 400 and "reasoning_effort" in said and "reasoning_effort" in self.more:
                del self.more["reasoning_effort"]
            elif r.status_code == 400 and "stream" in said.lower() and self.streams:
                self.streams = False
            elif r.status_code == 400 and "signature" in said.lower() and any(m.get("tool_calls") for m in messages):
                messages[:] = in_words(messages)
            elif r.status_code >= 500 or r.status_code == 408:
                broken += 1
                if broken > 1 and len(self.choice["models"]) > 1:
                    self.resting[model] = time.time() + 60      # too busy: another one may not be
                    broken = 0
                await self.sleep(1.5 * broken)
            else:
                raise ConnectionError(f"{r.status_code} {said[:300]}")

    async def sleep(self, seconds):
        end = time.time() + seconds
        while time.time() < end:
            self.alive()
            await asyncio.sleep(min(2, max(0.05, end - time.time())))


def rest(said, headers):
    """How many seconds a model has to rest after "too many requests"."""
    if re.search(r"per.?day|daily", said, re.I):
        now = time.gmtime()                                 # Google counts anew at midnight in California, about 8:00 UTC
        return ((8 - now.tm_hour) % 24 or 24) * 3600 - now.tm_min * 60
    wait = re.search(r'retryDelay\W{1,8}([\d.]+)s|retry in ([\d.]+)\s*s', said, re.I)
    try:
        return max(2.0, float(next(filter(None, wait.groups())) if wait else headers.get("retry-after") or 60))
    except ValueError:
        return 60.0


def in_words(messages):
    """The same conversation without the parts that only the model that wrote them can read."""
    out, names = [], {}
    for m in messages:
        if m.get("tool_calls"):
            for c in m["tool_calls"]:
                names[c.get("id")] = c["function"]["name"]
            did = "; ".join(f"{c['function']['name']} {c['function'].get('arguments') or ''}" for c in m["tool_calls"])
            out.append({"role": "assistant", "content": ((m.get("content") or "") + f"\n(I used: {did})").strip()})
        elif m["role"] == "tool":
            out.append({"role": "user", "content": f"(Result of {names.get(m.get('tool_call_id'), 'that')}: {m['content']})"})
        elif m["role"] == "assistant":
            out.append({"role": "assistant", "content": m.get("content") or "(nothing)"})
        else:
            out.append(m)
    return out


def plainer(schema):
    """Tool descriptions in the simple form that every AI understands."""
    if not isinstance(schema, dict):
        return schema
    if "anyOf" in schema:               # "a number or nothing"
        schema = {**next((s for s in schema["anyOf"] if s.get("type") != "null"), {}), **({"description": schema["description"]} if "description" in schema else {})}
    out = {k: v for k, v in schema.items() if k in ("type", "description", "enum", "required")}
    if "properties" in schema:
        out["properties"] = {k: plainer(v) for k, v in schema["properties"].items()}
    if "items" in schema:
        inner = schema["items"]
        out["items"] = {"type": "object", "properties": STEP, "required": ["do"]} if inner.get("type") == "object" and "properties" not in inner else plainer(inner)
    return out


# ---- in the place of the `claude` program ----
SEARCH = 'look it up in your own browser: work_behind("browser"), then open_website("https://duckduckgo.com/?q=..."), then read_window, and open the best result if you need more'


class Session:
    def __init__(self, choice, system, hands):
        self.hands, self.out = hands, threading.Lock()
        system = system.replace("use WebSearch and WebFetch and answer", SEARCH + ". Then answer").replace("- Use only the tools you have:", "- Call the tools, do not write about them. Use only the tools you have:")
        self.messages, self.new, self.stopped = [{"role": "system", "content": system}], asyncio.Queue(), asyncio.Event()
        self.ai = AI(choice, lambda: self.say(type="system", subtype="waiting"))

    def say(self, **m):
        with self.out:
            sys.stdout.write(json.dumps(m, separators=(",", ":")) + "\n")
            sys.stdout.flush()

    def listen(self, loop):
        for line in sys.stdin:
            try:
                m = json.loads(line)
            except ValueError:
                continue
            if m.get("type") == "control_request":
                loop.call_soon_threadsafe(self.stopped.set)
            elif m.get("type") == "user":
                loop.call_soon_threadsafe(self.new.put_nowait, m)
        loop.call_soon_threadsafe(self.new.put_nowait, None)

    def take(self, m):
        """Words of the user, with or without a picture."""
        parts = m["message"]["content"]
        parts = [{"type": "text", "text": parts}] if isinstance(parts, str) else parts
        self.messages.append({"role": "user", "content": [{"type": "text", "text": p["text"]} if p["type"] == "text" else picture(p["source"]["data"], p["source"]["media_type"]) for p in parts]})
        self.say(type="user", isReplay=True, uuid=m.get("uuid"), message={"content": ""})

    def tidy(self):
        """Forget all pictures but the last ones: they cost the most, and only the newest shows how the screen is."""
        left = PICTURES
        for m in reversed(self.messages):
            if isinstance(m.get("content"), list):
                for i in range(len(m["content"]) - 1, -1, -1):
                    if m["content"][i]["type"] == "image_url":
                        left -= 1
                        if left < 0:
                            m["content"][i] = {"type": "text", "text": "(an older picture of the screen)"}
        for m in self.messages[:-8]:
            if m["role"] == "tool" and len(m["content"]) > 1500:
                m["content"] = m["content"][:1500] + " ..."

    async def until_stopped(self, job):
        """The result of the job, or None if the user says stop meanwhile."""
        job, stop = asyncio.ensure_future(job), asyncio.ensure_future(self.stopped.wait())
        while not job.done() and not stop.done():
            await asyncio.wait({job, stop}, timeout=3, return_when=asyncio.FIRST_COMPLETED)
            if not job.done():
                self.say(type="system", subtype="waiting")
        stop.cancel()
        if not job.done():
            job.cancel()
            return None
        return job.result()

    async def use(self, client, call, number):
        """Carry out one tool. Returns its text and pictures."""
        what = call["function"]["name"]
        call["id"] = call.get("id") or f"call_{int(time.time() * 1000)}_{number}"
        try:
            given = json.loads(call["function"].get("arguments") or "{}")
            if not isinstance(given, dict):
                raise ValueError
        except ValueError:
            return "That was not valid JSON. Nothing was done. Call the tool again.", [], True
        self.say(type="assistant", message={"content": [{"type": "tool_use", "id": call["id"], "name": "mcp__hands__" + what, "input": given}]})
        try:
            r = await client.call_tool(what, given)
        except Exception as e:
            return f"{type(e).__name__}: {e}"[:500], [], True
        words = "\n".join(c.text for c in r.content if c.type == "text")
        return words, [picture(c.data, c.mimeType) for c in r.content if c.type == "image"], bool(r.isError)

    async def answer(self, client, tools):
        """Work until the AI has nothing left to do. Returns its last words."""
        rounds = 0
        while True:
            while not self.new.empty():
                m = self.new.get_nowait()
                if m is None:
                    raise EOFError
                self.take(m)
            self.tidy()
            told = [0]                  # how much of the answer core.py has got already

            def live(words):
                """Whole sentences are spoken as soon as another one follows. One sentence alone may only announce an action."""
                done = max((m.end() for m in re.finditer(r"[.!?\u0964]\s+(?=\S)", words)), default=0)
                if done > told[0]:
                    if not told[0]:
                        self.say(type="stream_event", event={"type": "message_start"})
                    self.say(type="stream_event", event={"type": "content_block_delta", "delta": {"type": "text_delta", "text": words[told[0]:done]}})
                    told[0] = done
            said = await self.until_stopped(self.ai.ask(self.messages, tools, live))
            if said is None:
                return "Stopped.", rounds
            rounds += 1
            words, calls = said.get("content") or "", said.get("tool_calls") or []
            if isinstance(words, list):
                words = "".join(p.get("text", "") for p in words if isinstance(p, dict))
            words = re.sub(r"<(think|thought)>.*?</\1>", "", words, flags=re.S).strip()
            # Everything the AI gave is given back to it unchanged: Gemini puts its own notes into the calls, and wants to see them again.
            self.messages.append({**{k: v for k, v in said.items() if v is not None and k != "refusal"}, "role": "assistant"})
            if not told[0]:
                self.say(type="stream_event", event={"type": "message_start"})
            if words and not calls:
                self.say(type="stream_event", event={"type": "content_block_delta", "delta": {"type": "text_delta", "text": words[told[0]:]}})
                self.say(type="stream_event", event={"type": "content_block_stop"})
            for c in calls:
                self.say(type="stream_event", event={"type": "content_block_start", "content_block": {"type": "tool_use", "name": "mcp__hands__" + c["function"]["name"]}})
            if not calls:
                if self.new.empty():
                    return words or "Done.", rounds
                continue
            seen = []
            for n, c in enumerate(calls):
                r = await self.until_stopped(self.use(client, c, n)) if not self.stopped.is_set() else None
                text, pictures, wrong = r or ("Stopped by the user.", [], True)
                self.say(type="user", message={"content": [{"type": "tool_result", "tool_use_id": c.get("id"), "is_error": wrong, "content": text}]})
                self.messages.append({"role": "tool", "tool_call_id": c.get("id"), "content": (text or "Done. The picture follows.") if not wrong else "ERROR: " + text})
                seen += pictures
            if seen:                    # most AIs take pictures only from the user
                self.messages.append({"role": "user", "content": [{"type": "text", "text": "(The screen after that.)"}, *seen]})
            if self.stopped.is_set():
                return "Stopped.", rounds
            if rounds >= 60:
                return "I am going round in circles, so I stopped. Please tell me the next step.", rounds

    async def run(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client
        with open(os.devnull, "w") as quiet:
            async with stdio_client(StdioServerParameters(command=sys.executable, args=[self.hands], env=dict(os.environ)), errlog=quiet) as (r, w), ClientSession(r, w) as client:
                await client.initialize()
                tools = [{"type": "function", "function": {"name": t.name, "description": (t.description or "")[:1000], "parameters": plainer(t.inputSchema)}} for t in (await client.list_tools()).tools]
                threading.Thread(target=self.listen, args=(asyncio.get_running_loop(),), daemon=True).start()
                self.say(type="system", subtype="init")
                while True:
                    first = await self.new.get()
                    if first is None:
                        return
                    self.stopped.clear()
                    self.take(first)
                    before, rounds = self.ai.requests, 0
                    try:
                        words, rounds = await self.answer(client, tools)
                    except EOFError:
                        return
                    except Refused as e:
                        words = str(e)
                    except ConnectionError as e:        # core.py starts a new session, which goes on where this one stopped
                        words = f"API Error: {self.ai.choice['name']}: {e}"
                    self.say(type="result", subtype="success", result=words, num_turns=rounds, requests=self.ai.requests - before)


def picture(data, kind="image/jpeg"):
    return {"type": "image_url", "image_url": {"url": f"data:{kind};base64,{data}"}}


def once(system, text):
    """One short question, without tools. Raises Refused or ConnectionError."""
    choice = chosen()
    choice["models"] = choice["models"][::-1]           # the simplest one is good enough

    async def go():
        ai = AI(choice)
        try:
            return (await ai.ask([{"role": "system", "content": system}, {"role": "user", "content": text}])).get("content") or ""
        finally:
            await ai.http.aclose()
    return asyncio.run(asyncio.wait_for(go(), 25))


# ---- choosing it ----
def try_out(choice):
    """Does it answer, does it see, and can it use a tool? Returns what is wrong, or None."""
    from PIL import Image
    import io
    im = io.BytesIO()
    Image.new("RGB", (64, 64), "red").save(im, "JPEG")
    tool = {"type": "function", "function": {"name": "report", "description": "Report the colour of the picture.", "parameters": {"type": "object", "properties": {"colour": {"type": "string"}}, "required": ["colour"]}}}

    async def go():
        ai = AI(choice)
        try:
            return await ai.ask([{"role": "user", "content": [{"type": "text", "text": "Call report with the colour of this picture, as one English word."}, picture(base64.b64encode(im.getvalue()).decode())]}], [tool])
        finally:
            await ai.http.aclose()
    try:
        said = asyncio.run(asyncio.wait_for(go(), 100))
    except (Refused, ConnectionError, asyncio.TimeoutError) as e:
        return str(e) or "it does not answer"
    if not said.get("tool_calls"):
        return "it answers, but it does not use tools, so it could not click anything. Choose another model"
    if "red" not in str(said["tool_calls"][0]["function"].get("arguments")).lower():
        return "it does not see pictures correctly. Choose another model"


def setup():
    print(NOTICE)
    print("""
Which one?
  1  Google Gemini, free key       (get it at https://aistudio.google.com/apikey)
  2  OpenRouter, free models       (get it at https://openrouter.ai/settings/keys)
  3  Another one with an OpenAI-like address, also one on this computer, such as Ollama""")
    while True:
        which = input("\n1, 2 or 3: ").strip()
        if which in ("1", "2", "3"):
            break
    kind = dict(list(KINDS.values())[int(which) - 1]) if which != "3" else {"name": "Your AI", "more": {}}
    if which == "3":
        kind["base"] = input("Address, for example http://127.0.0.1:11434/v1: ").strip()
        if not re.match(r"https://|http://(127\.0\.0\.1|localhost|\[::1\])[:/]", kind["base"]):
            sys.exit("Use an address with https, or one on this computer. Nothing was saved.")
        kind["models"] = [input("Name of the model (it must see pictures and use tools): ").strip()]
    for _ in range(3):
        secret = getpass.getpass("Paste your key and press Enter (it stays invisible" + ("; empty if it needs none" if which == "3" else "") + "): ").strip()
        if not secret and which != "3":
            continue
        save(kind, secret)
        print("Trying it out...")
        wrong = try_out(chosen())
        if not wrong:
            print(f"\nIt works. Jarvis uses {kind['name']} now. The key is saved encrypted, on this computer only.")
            return
        os.remove(CHOICE)
        print("\nThat did not work: " + wrong.rstrip(".") + ".")
    sys.exit("Nothing was saved. Run it again with: .venv\\Scripts\\python brain.py --setup")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--setup", action="store_true")
    p.add_argument("--claude", action="store_true")
    p.add_argument("--system-prompt", default="")
    p.add_argument("--hands", default=os.path.join(HERE, "hands.py"))
    a = p.parse_args()
    if a.setup:
        setup()
    elif a.claude:
        if os.path.exists(CHOICE):
            os.remove(CHOICE)
        print("Jarvis uses Claude Code again. The saved key was deleted.")
    else:
        for s in (sys.stdin, sys.stdout):
            s.reconfigure(encoding="utf-8")
        asyncio.run(Session(chosen(), a.system_prompt, a.hands).run())
