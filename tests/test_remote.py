"""Commands from the phone: linking, asking, stopping, pictures, and everything that a stranger or a bad relay could try.
The phone is played by a few lines here, the relay by relay.py. Nothing real is touched. Run: .venv\\Scripts\\python tests\\test_remote.py"""
import hashlib, io, json, os, socket, struct, sys, tempfile, threading, time
sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)), os.path.dirname(os.path.dirname(os.path.abspath(__file__)))]
sys.stdout.reconfigure(encoding="utf-8")
import httpx
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
import qr, relay, remote as r

r.KNOWN = os.path.join(tempfile.mkdtemp(), "phones.bin")
r.log = lambda kind, text: logged.append(f"{kind} {text}")
logged, bad, n = [], 0, 0
S = relay.Server()


def check(what, good, more=""):
    global bad, n
    n += 1
    bad += not good
    print("ok " if good else "BAD", what, "" if good else f"| {str(more)[:700]}", flush=True)


def until(f, seconds=6):
    end = time.time() + seconds
    while time.time() < end:
        got = f()
        if got:
            return got
        time.sleep(0.02)
    return f()


class Phone:
    """The other side, written a second time from the description, as in the Android app."""
    def __init__(self, code, name="My phone", pub=None):
        self.secret, self.n, self.seen, self.heard, self.link = r.unb64(code.split("#")[1].split(".")[0]), 0, 0, [], None
        self.two, self.key = r.lines(self.secret, b"link"), ec.generate_private_key(ec.SECP256R1())
        self.pub = self.key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
        self.first = []
        threading.Thread(target=self.read, args=(self.two["down_topic"], self.two["down_key"], b"link down", self.first), daemon=True).start()
        self.post(self.two["up_topic"], self.two["up_key"], b"link up", {"pub": r.b64(self.pub), "name": name}, keep=True)      # the laptop may not be listening yet
        until(lambda: self.first)
        theirs = r.unb64(self.first[0]["pub"]) if self.first else b""
        if theirs:
            shared, salt = self.key.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), theirs)) + self.secret, hashlib.sha256(theirs + self.pub).digest()
            self.digits, self.link = r.digits(shared, salt), r.lines(shared, salt)
            threading.Thread(target=self.read, args=(self.link["down_topic"], self.link["down_key"], b"down", self.heard), daemon=True).start()

    def post(self, topic, key, way, what, keep=False):
        text = r.b64(r.seal(key, way, json.dumps(what).encode()))
        httpx.post(f"{S.base}/{topic}", content=text, headers={} if keep else {"Cache": "no"})
        return text

    def read(self, topic, key, way, into):
        with httpx.stream("GET", f"{S.base}/{topic}/json?since=all", timeout=60) as x:
            for line in x.iter_lines():
                m = json.loads(line)
                if m["event"] != "message":
                    continue
                if m.get("attachment"):
                    data = r.unseal(key, b"picture", httpx.get(m["attachment"]["url"]).content)
                    size = struct.unpack(">I", data[:4])[0]
                    into.append({**json.loads(data[4:4 + size]), "jpg": data[4 + size:]})
                else:
                    into.append(json.loads(r.unseal(key, way, r.unb64(m["message"]))))

    def send(self, do, late=0, n=None, **k):
        self.n = n or self.n + 1
        return self.post(self.link["up_topic"], self.link["up_key"], b"up", {"n": self.n, "t": (time.time() - late) * 1000, "do": do, **k})

    def got(self, seconds=6, **want):
        return until(lambda: next((h for h in self.heard if all(h.get(k) == v if v is not any else k in h for k, v in want.items())), None), seconds)


# ---- the code ----
for text in ("x" * 50, r.PAGE + "A" * 22, "x" * 84, "y" * 106, "z" * 122):
    m = qr.matrix(text)
    check(f"a code with {len(text)} letters has {len(m)} points", len(m) == (33 if len(text) <= 62 else 37 if len(text) <= 84 else 41 if len(text) <= 106 else 45))
def scan(m):
    """Reads a code like a camera does, and checks that the words of help fit."""
    N, version = len(m), (len(m) - 17) // 4
    blocks, each, extra = {4: (2, 32, 18), 5: (2, 43, 24), 6: (4, 27, 16), 7: (4, 31, 18)}[version]
    fmt = sum(m[i if i < 6 else i + 1][8] << i for i in range(8)) | sum(m[N - 15 + i][8] << i for i in range(8, 15))
    mask = (fmt ^ 0x5412) >> 10 & 7
    rule = [lambda y, x: (y + x) % 2, lambda y, x: y % 2, lambda y, x: x % 3, lambda y, x: (y + x) % 3, lambda y, x: (y // 2 + x // 3) % 2, lambda y, x: y * x % 2 + y * x % 3, lambda y, x: (y * x % 2 + y * x % 3) % 2, lambda y, x: ((y + x) % 2 + y * x % 3) % 2][mask]
    fixed = lambda y, x: y < 9 and (x < 9 or x > N - 9) or y > N - 9 and x < 9 or 6 in (y, x) or (any(abs(y - a) < 3 and abs(x - b) < 3 for a, b in ((22, 6), (6, 22), (22, 22), (22, 38), (38, 22), (38, 38))) or y < 6 and x > N - 12 or x < 6 and y > N - 12 if version == 7 else abs(y - N + 7) < 3 and abs(x - N + 7) < 3)
    bits, x, up = [], N - 1, True
    while x > 0:
        x -= x == 6
        for k in range(N):
            y = N - 1 - k if up else k
            bits += [m[y][c] ^ (rule(y, c) == 0) for c in (x, x - 1) if not fixed(y, c)]
        x, up = x - 2, not up
    words = [int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits) // 8 * 8, 8)]
    assert len(words) == blocks * (each + extra) and len(bits) % 8 == (0 if version == 7 else 7)
    data, more = words[:blocks * each], words[blocks * each:]
    parts = [data[b::blocks] + more[b::blocks] for b in range(blocks)]
    exp = [1]
    while len(exp) < 255:
        exp.append(exp[-1] << 1 ^ (0x11D if exp[-1] > 127 else 0))
    log = {v: i for i, v in enumerate(exp)}
    for part in parts:
        for i in range(extra):          # every one of these sums is zero if nothing is wrong
            total = 0
            for w in part:
                total = (exp[(log[total] + i) % 255] if total else 0) ^ w
            assert total == 0
    line = "".join(f"{w:08b}" for part in parts for w in part[:each])
    size = int(line[4:12], 2)
    return bytes(int(line[12 + 8 * i:20 + 8 * i], 2) for i in range(size)).decode()
for text in ("WIFI:T:ADB;S:noca-1;P:2;;", r.PAGE + r.b64(os.urandom(16)), r.PAGE + "x" * 48, r.PAGE + "x" * 68):
    check(f"a code with {len(text)} letters can be read back", scan(qr.matrix(text)) == text)
try:
    qr.matrix("x" * 123); check("too long is refused", False)
except ValueError:
    check("too long is refused", True)

# ---- linking ----
for base, fits in (("https://ntfy.my-own-server.example", True), ("https://" + "x" * 60 + ".example", False)):
    try:
        L = r.Remote(relay.App(r, base), base).pair(); got = L["text"].split(".")[-1]; L["end"] = 0
        check("a relay of one's own fits into the code", fits and r.unb64(got).decode() == base[8:], got)
    except ValueError:
        check("one with a very long address is refused at once", not fits)
app = relay.App(r, S.base); R = app.remote; R.locked = lambda: False
R.begin()
check("nothing is linked at first, and nobody listens", not R.links and not S.lines)
L = R.pair()
check("the code opens the page of the project, and the secret stands behind the #", L["text"].startswith("https://rishu-tgbmrk11-boop.github.io/noca-voice/link#") and len(r.unb64(L["text"].split("#")[1].split(".")[0])) == 16, L["text"])
P = Phone(L["text"], "Redmi <b>x</b>\n")
check("both show the same six digits", until(lambda: L["state"] == "check") and P.digits == L["digits"], (L, getattr(P, "digits", None)))
check("the name of the phone is cleaned", L["phone"] == "Redmi bxb" or "<" not in L["phone"] and "\n" not in L["phone"], L["phone"])
time.sleep(0.3)
check("without the user's yes on the laptop, nothing is linked", not R.links and not os.path.exists(r.KNOWN))
R.confirm(True)
check("after it, it is", until(lambda: R.links) and until(lambda: any(f.get("ok") for f in P.first)), P.first)
check("the keys lie there encrypted by Windows", R.links[0]["up_key"].encode() not in open(r.KNOWN, "rb").read())
check("nothing readable went through the relay", not any(w in json.dumps(S.all) for w in ("Redmi", "pub", P.digits, r.b64(P.secret))))
until(lambda: any(P.link["up_topic"] in t for t, _ in S.lines))

L2 = R.pair()
thief = Phone(L2["text"], "Thief")
real = Phone.__new__(Phone); real.secret, real.first = thief.secret, []
until(lambda: L2["state"] == "check"); R.confirm(False)
check("a stranger who photographed the code gets nothing after a no", until(lambda: L2["state"] == "over") and len(R.links) == 1 and until(lambda: any(f.get("ok") is False for f in thief.first)))
thief.send("say", text="format the disk"); time.sleep(0.4)
check("and nothing he sends counts", not app.did)
L3 = R.pair(); R.cancel(); time.sleep(0.2)
late = Phone.__new__(Phone); late.secret = r.unb64(L3["text"].split("#")[1].split(".")[0])
check("a closed window ends the code", L3["state"] == "over" and R.linking is None)

# ---- a command ----
P.send("hello")
check("the phone hears that the laptop is there", (P.got(re=P.n) or {}).get("name") == "Jarvis", P.heard)
P.send("say", text="open YouTube"); mine = P.n
check("it arrives, and is carried out", P.got(re=mine) and until(lambda: app.did == ["open YouTube"]), app.did)
check("the laptop does not talk meanwhile", app.voice.silent)
P.send("say", text="and make it loud")
check("something said meanwhile is added", until(lambda: app.added == ["and make it loud"]) and P.got(of=P.n, added=True))
R.now["told"] = 0; R.step("Opening YouTube..."); R.step("Clicking...")
check("it says what it is doing, but not each click", P.got(step="Opening YouTube...") and not P.got(0.4, step="Clicking..."))
app.end.set()
check("the answer comes to the phone", (P.got(of=mine, done=True) or {}).get("say") == "It is done.", P.heard)
check("afterwards it sleeps again as before, without a word", app.state == "asleep" and not app.voice.said and not app.voice.silent, (app.state, app.voice.said))

# ---- questions ----
P.send("say", text="mail Meera"); until(lambda: R.now)
answers = []
t = threading.Thread(target=lambda: answers.append(app.question("Send this to Meera?"))); t.start()
q = P.got(ask="Send this to Meera?")
check("a question comes to the phone", q and q["q"])
P.send("say", text="yes"); time.sleep(0.3)
check("other words are no yes", not answers and "answer the question" in (P.got(of=P.n) or {}).get("say", ""))
P.send("yes", q="wrong"); time.sleep(0.3)
check("a yes to another question is no yes", not answers)
P.send("yes", q=q["q"]); t.join(3)
check("the yes counts", answers == [(True, True)], answers)
P.send("yes", q=q["q"]); t = threading.Thread(target=lambda: answers.append(app.question("Pay 500?", 0.8))); t.start(); t.join(3)
check("the same yes does not count for the next question", answers[1] == (True, False), answers)
check("when nobody answers, the question goes away on the phone", P.got(asked=any, ok=False))
t = threading.Thread(target=lambda: answers.append(app.question("Delete it?"))); t.start()
q = until(lambda: next((h for h in P.heard if h.get("ask") == "Delete it?"), None)); P.send("no", q=q["q"]); t.join(3)
check("a no is a no", answers[2] == (True, False))
app.end.set(); P.got(of=P.n, done=True); until(lambda: app.state == "asleep")
check("a question of somebody at the laptop is not sent to the phone", app.question("Local?", 0.1) == (False, False))

# ---- a long answer: its beginning comes at once ----
P.send("say", text="long story"); until(lambda: R.now)
R.part("Once upon a time."); R.part("There was a second sentence.")
check("the first sentence of a longer answer comes while the rest is still written", (P.got(of=P.n, part=any) or {}).get("part") == "Once upon a time.")
time.sleep(0.8)
check("but only one, because the relay counts", len([h for h in P.heard if h.get("part")]) == 1, P.heard[-3:])
app.end.set(); P.got(of=P.n, done=True); until(lambda: not R.now)
P.send("say", text="a short one"); until(lambda: R.now); count = len(P.heard)
R.part("Done."); app.end.set(); P.got(of=P.n, done=True); time.sleep(0.9)
check("a short answer needs no message of its own", not [h for h in P.heard[count:] if h.get("part")], P.heard[count:])
until(lambda: not R.now); app.state = "asleep"

# ---- the words come while the user is still speaking ----
app.did.clear(); P.heard.clear()
P.send("ears"); live = P.n
check("the laptop gets ready when the user begins to speak", until(lambda: app.did == ["(gets ready)"]), app.did)
P.send("hear", id=live, text="open Chrome and", still=False)
check("it hears the first words", until(lambda: app.did[-1] == "(hears) open Chrome and") and app.state == "asleep", app.did)
P.send("hear", id=live, text="open Chrome and play", still=True)
check("at a short pause it begins", until(lambda: app.did[-1] == "(begins) open Chrome and play") and R.now["n"] == live and app.voice.silent, app.did)
P.send("hear", id=live, text="open Chrome and play some", still=False); P.send("hear", id=live, text="open Chrome and play some music", still=True)
check("more words are added", until(lambda: app.did[-1] == "(more) open Chrome and play some music") and "(more) open Chrome and play some" not in app.did, app.did)
P.send("say", id=live, text="open Chrome and play some music please"); told = P.n
check("the last word ends it", until(lambda: app.did[-1] == "(all) open Chrome and play some music please") and P.got(re=told), app.did)
P.send("hear", id=live, text="open Chrome and play", still=True); time.sleep(0.3); app.end.set()
check("the answer belongs to the command, and words that come too late do nothing", (P.got(of=live, done=True) or {}).get("say") == "It is done." and app.did[-1].startswith("(all)"), (P.heard, app.did))
check("nobody answers to single words, because the relay counts", len(P.heard) == 2, P.heard); until(lambda: not R.now)
P.send("ears"); live = P.n; P.send("hear", id=live, text="delete every", still=True); until(lambda: R.now); P.send("quiet", id=live)
check("if the user thinks better of it, it stops", until(lambda: app.stopped == 1) and until(lambda: not R.now)); app.stopped = 0
r.Remote.LOST = 0.5; P.send("ears"); live = P.n; P.send("hear", id=live, text="delete every", still=True)
check("if the phone is gone in the middle of a sentence, nothing is done", until(lambda: app.stopped == 1) and until(lambda: not R.now)); app.stopped = 0; r.Remote.LOST = 12
count = len(app.did); P.send("hear", late=60, id=P.n, text="old words", still=True); R.locked = lambda: True; P.send("ears"); P.send("hear", id=P.n, text="unlock", still=True); time.sleep(0.4)
check("nor with old words, nor on a locked laptop", len(app.did) == count, app.did); R.locked = lambda: False
count = len(app.did); P.send("ears"); live = P.n; P.send("say", id=live, text="only the end"); until(lambda: len(app.did) > count + 1)
check("if the words got lost on the way, the whole sentence is enough", app.did[-1] == "only the end", app.did[-2:]); app.end.set()
check("and it is answered", P.got(of=live, done=True)); until(lambda: not R.now); app.state = "asleep"

# ---- a spoken stop ----
P.heard.clear(); app.stopped = 0; P.send("say", text="a long job"); job = P.n; until(lambda: R.now); P.send("say", text="stop stop"); last = P.n
check("stop, said as words, stops it too", (P.got(of=job, done=True) or {}).get("say") == "Stopped." and app.stopped == 1 and P.got(of=last, done=True) and "stop stop" not in app.added, (P.heard, app.added)); app.stopped = 0; until(lambda: not R.now); app.state = "asleep"

# ---- the user pauses, and goes on ----
P.heard.clear(); P.send("say", text="open YouTube"); first = P.n; until(lambda: app.did[-1] == "open YouTube"); app.only_opened = True; app.end.set(); P.got(of=first, done=True); until(lambda: not R.now)
P.send("ears"); live = P.n; P.send("hear", id=live, after=first, text="and", still=False)
check("a single \"and\" adds nothing yet", until(lambda: app.did[-1] == "(hears) open YouTube"), app.did[-3:])
P.send("hear", id=live, after=first, text="and play Hanuman", still=True)
check("what is said after a pause belongs to what was opened before it", until(lambda: app.did[-1] == "(begins) open YouTube and play Hanuman"), app.did[-3:])
P.send("say", id=live, after=first, text="and play Hanuman Chalisa")
check("also when it is complete", until(lambda: app.did[-1] == "(all) open YouTube and play Hanuman Chalisa"), app.did[-3:]); app.command = "open YouTube and play Hanuman Chalisa"; app.only_opened = False; app.end.set(); P.got(of=live, done=True); until(lambda: not R.now)
P.send("say", after=live, text="and then make it louder"); third = P.n
check("nothing else is done twice", until(lambda: app.did[-1] == "make it louder"), app.did[-3:]); app.only_opened = True; app.end.set(); P.got(of=third, done=True); until(lambda: not R.now)
P.send("say", after=first, text="and stop there"); until(lambda: R.now)
check("only the command right before the pause counts", app.did[-1] == "and stop there", app.did[-3:]); app.only_opened = False; app.end.set(); until(lambda: not R.now); app.state = "asleep"

# ---- in the same Wi-Fi: straight to the phone ----
check("the laptop calls only addresses at home, and never itself", all(r.dial(a) is None for a in ("8.8.8.8:80", "127.0.0.1:80", "169.254.1.1:80", "example.com:80", "localhost:80", "192.168.0.1", "", None, "10.0.0.1:x", "[::1]:80")))
real, r.dial = r.dial, lambda a: socket.create_connection(("127.0.0.1", int(a.rpartition(":")[2])), 1)


class Door:
    """The phone's end of the straight line, written a second time."""
    def __init__(self, deaf=False):
        self.s, self.raw, self.got, self.deaf, self.line = socket.create_server(("127.0.0.1", 0)), [], [], deaf, None
        self.at = f"192.168.1.5:{self.s.getsockname()[1]}"
        threading.Thread(target=self.wait, daemon=True).start()

    def wait(self):
        self.line, _ = self.s.accept()
        try:
            for text in self.line.makefile("r"):
                self.raw.append(text)
                if self.deaf:
                    continue
                if text[0] == "P":
                    data = r.unseal(P.link["down_key"], b"picture", r.unb64(text[1:].strip())); size = struct.unpack(">I", data[:4])[0]
                    d = {**json.loads(data[4:4 + size]), "jpg": data[4 + size:]}
                else:
                    d = json.loads(r.unseal(P.link["down_key"], b"down", r.unb64(text.strip())))
                self.got.append(d)
                self.line.sendall(b"+" + r.b64(r.seal(P.link["up_key"], b"got", str(d["m"]).encode())).encode() + b"\n")
        except OSError:
            pass

    def send(self, do, **k):
        P.n += 1
        self.line.sendall(r.b64(r.seal(P.link["up_key"], b"up", json.dumps({"n": P.n, "t": time.time() * 1000, "do": do, **k}).encode())).encode() + b"\n")


real_seal, tries = r.seal, []
r.seal = lambda key, way, data: tries.append(1) or (b"\x3c" + real_seal(key, way, data)[1:] if way == b"down" and len(tries) < 4 else real_seal(key, way, data))      # its first letter would be a P
R.send(R.links[0], {"of": 1}); r.seal = real_seal
check("no message looks like a picture", len(tries) == 4, tries)
D = Door(); P.send("ears", at=[D.at])
check("the laptop calls the phone, and shows that it knows the keys", until(lambda: any(d.get("near") for d in D.got)) and until(lambda: R.straight(R.links[0])), D.raw)
posts, count = len(S.all), len(app.did)
D.send("ears"); live = P.n
for words in ("open", "open Paint", "open Paint and"):
    D.send("hear", id=live, text=words, still=False)
D.send("hear", id=live, text="open Paint and draw", still=True); until(lambda: R.now)
began = time.time(); D.send("say", id=live, text="open Paint and draw a cat")
check("a whole command goes that way in no time", until(lambda: app.did[-1] == "(all) open Paint and draw a cat") and time.time() - began < 0.5, (app.did[count:], time.time() - began))
R.step("Clicking..."); R.step("Drawing the ears"); R.part("It has"); R.part("two ears.")
check("there, every step is told, and the answer as it grows", until(lambda: [d.get("step") or d.get("part") for d in D.got if "step" in d or "part" in d] == ["Clicking...", "Drawing the ears", "It has", "It has two ears."]), D.got)
app.end.set()
check("and the answer", until(lambda: any(d.get("of") == live and d.get("done") for d in D.got)), D.got[-2:])
check("nothing of all this went through the relay", len(S.all) == posts, S.all[posts:]); until(lambda: not R.now)
check("and nobody in the Wi-Fi can read it", not any(w in t for t in D.raw for w in ("Paint", "ears", "done")))
D.line.sendall(b"rubbish\n+rubbish\n" + D.raw[0].encode()); D.send("hello"); n1 = P.n
check("rubbish and its own messages on that line do no harm", until(lambda: any(d.get("re") == n1 for d in D.got)))
app.state = "asleep"
D.deaf = True; P.heard.clear(); began = time.time(); D.send("say", text="into the lift"); n1 = P.n; until(lambda: R.now); app.end.set()
check("if the phone leaves the Wi-Fi, the answer comes through the relay", P.got(of=n1, done=True) and time.time() - began < 4 and not R.straight(R.links[0]), P.heard)
D2 = Door(); P.send("hello", at=[D2.at]); until(lambda: R.straight(R.links[0]))
check("and when it is back, straight again", until(lambda: any(d.get("near") for d in D2.got)))
P3 = Door(); P.send("hello", at=[P3.at])
check("a phone that opened a new door is called there", until(lambda: any(d.get("near") for d in P3.got))); P3.line.close(); P3.s.close(); until(lambda: not R.straight(R.links[0]))
stranger = socket.create_server(("127.0.0.1", 0)); P.send("hello", at=[f"10.0.0.9:{stranger.getsockname()[1]}"]); s, _ = stranger.accept(); s.settimeout(3); first = s.recv(4000)
P.heard.clear(); P.send("hello"); s.sendall(b"+" + r.b64(os.urandom(40)).encode() + b"\n")
check("a stranger at that address gets only locked words, and cannot pretend to be the phone", first and b"near" not in first and P.got(re=P.n), P.heard)
s.close(); stranger.close(); until(lambda: not R.straight(R.links[0])); r.dial = real; until(lambda: not R.now); app.state = "asleep"

# ---- two messages that overtake each other ----
P.heard.clear(); first, second = P.n + 1, P.n + 2
P.send("hello", n=second); P.got(re=second); P.send("hello", n=first)
check("a message that was overtaken still counts", P.got(re=first)); P.n = second

# ---- standing next to the laptop ----
app.state, app.command = "working", "Play Hanuman Chalisa on YouTube"; count = len(app.did)
P.send("say", text="play Hanuman chalisa on YouTube."); until(lambda: R.now)
check("a command that the laptop itself heard is not done twice", R.now and len(app.did) == count)
app.state = "awake"; R.finished("It plays.")
check("and its answer comes to the phone", (P.got(of=P.n, done=True) or {}).get("say") == "It plays.")
check("the other way round, the laptop knows what the phone just said", R.echo("Play hanuman chalisa on youtube") and not R.echo("open Paint"))
app.state = "asleep"

# ---- stopping, busy, locked ----
P.send("say", text="long task"); job = P.n; until(lambda: R.now); P.send("stop")
check("stop from the phone stops it", (P.got(of=job, done=True) or {}).get("say") == "Stopped."); app.stopped = 0
until(lambda: not R.now); app.state = "working"
P.send("say", text="disturb"); time.sleep(0.2)
check("somebody who works at the laptop is not disturbed", "busy" in (P.got(of=P.n, done=True) or {}).get("say", "") and app.did[-1] != "disturb", P.heard[-2:])
app.state = "asleep"; R.locked = lambda: True
P.send("say", text="unlock")
check("a locked laptop does nothing, and says so", "locked" in (P.got(of=P.n, done=True) or {}).get("say", "") and app.did[-1] != "unlock")
P.send("look")
check("nor does it send a picture", "locked" in (P.got(of=P.n, done=True) or {}).get("say", ""))
R.locked = lambda: False

# ---- the picture ----
import skills
from PIL import Image, ImageGrab
grab, cover, covered = ImageGrab.grab, skills.cover, []
ImageGrab.grab = lambda **k: Image.new("RGBA", (2560, 1440), "red")
skills.cover = lambda im: covered.append(1) or im
P.send("look")
pic = P.got(of=P.n, jpg=any)
check("the picture of the screen arrives, smaller, with the hidden apps covered", pic and Image.open(io.BytesIO(pic["jpg"])).size == (1600, 900) and covered, pic and len(pic["jpg"]))
check("the relay has it only locked", all(b"JFIF" not in f for f in S.files.values()) and S.files)
ImageGrab.grab, skills.cover = grab, cover

# ---- a bad relay ----
count = len(app.did)
old = P.send("say", text="once"); until(lambda: len(app.did) == count + 1); app.end.set(); P.got(of=P.n, done=True); until(lambda: app.state == "asleep")
before = len([h for h in P.heard if h.get("re") == P.n])
S.give(P.link["up_topic"], old, False); time.sleep(0.4)
check("a repeated message is only acknowledged once more", len(app.did) == count + 1 and len([h for h in P.heard if h.get("re") == P.n]) == before + 1)
P.send("hello"); S.give(P.link["up_topic"], old, False); time.sleep(0.4)
check("an old one is ignored", len(app.did) == count + 1)
P.send("say", late=300, text="held back")
check("one that was held back is not carried out", (P.got(re=P.n, late=any) or {}).get("late", 0) >= 299 and len(app.did) == count + 1, P.heard[-2:])
broken = bytearray(r.unb64(old)); broken[20] ^= 1
for text in (r.b64(bytes(broken)), "hello", "", "{}", r.b64(b"x" * 40), json.dumps({"n": 999, "do": "say", "text": "x"})):
    S.give(P.link["up_topic"], text, False)
S.give(P.link["up_topic"], r.b64(r.seal(P.link["down_key"], b"up", b'{"n":9999,"t":0,"do":"say"}')), False)
S.give(P.link["up_topic"], r.b64(r.seal(P.link["up_key"], b"down", b'{"n":9999,"t":0,"do":"say"}')), False)
time.sleep(0.4)
check("changed, invented and wrongly locked ones are ignored", len(app.did) == count + 1 and R.links[0]["n"] < 999)
down = [m for m in S.all if m["topic"] == P.link["down_topic"]][-1]["message"]
S.give(P.link["up_topic"], down, False); time.sleep(0.3)
check("the laptop's own answers cannot be sent back to it as commands", len(app.did) == count + 1)
S.cut(); time.sleep(0.2)
check("after a broken connection it listens again by itself", until(lambda: any(P.link["up_topic"] in t for t, _ in S.lines), 5))
P2 = P.n; P.heard.clear()
threading.Thread(target=P.read, args=(P.link["down_topic"], P.link["down_key"], b"down", P.heard), daemon=True).start()
P.send("hello"); check("and works", P.got(re=P.n))
count = len(app.did); P.send("say", text="weak internet"); until(lambda: len(app.did) == count + 1); P.got(re=P.n)
S.full = True; began = time.time(); app.end.set(); until(lambda: not R.now); took = time.time() - began; time.sleep(4); S.full = False
check("without internet nothing hangs, and the answer comes as soon as it is back", took < 1 and (P.got(12, of=P.n, done=True) or {}).get("say") == "It is done.", (took, P.heard[-2:]))
until(lambda: app.state == "asleep")
check("a long answer is cut to what the relay takes", len(r.b64(r.seal(R.links[0]["down_key"], b"down", json.dumps({"say": r.short("ह" * 5000, r.LONGEST)}, ensure_ascii=False).encode()))) < 4096)
for base in ("http://example.com", "ftp://x", "http://8.8.8.8"):
    try:
        r.Relay(base); check(f"{base} is refused", False)
    except ValueError:
        check(f"{base} is refused", True)

# ---- the end of a link ----
again = r.Remote(app, S.base); again.begin()
check("after a restart the phone is still linked, and its counter goes on", again.links and again.links[0]["n"] == R.links[0]["n"] and again.links[0]["up_key"] == P.link["up_key"])
check("and it does not use numbers that the phone has seen", again.links[0]["m"] > R.links[0]["m"]); again.links = []
check("forgetting works", R.forget() == 1 and not os.path.exists(r.KNOWN) and P.got(bye=True))
P.send("say", text="after the end"); time.sleep(0.5)
check("then nothing counts any more", app.did[-1] != "after the end")
check("the log holds no words of a command", not any(w in " ".join(logged) for w in ("YouTube", "Meera", "disturb", "Redmi", "Hanuman")), logged)
check("the real screen lock can be asked for", r.screen_locked() in (True, False))
print(f"{bad} wrong" if bad else f"all {n} checks of the phone's commands pass")
sys.stdout.flush()
os._exit(bool(bad))
