"""Commands for this laptop from the user's own phone, from anywhere.

Neither side opens a door. Both only call out to a relay (ntfy, and it can be one's own) and leave messages there which only the other one can open:
- Linking: the laptop shows a code with a secret in it. The phone answers under that secret, both agree on new keys (P-256), show the same six digits,
  and the user confirms on the laptop. A photo of the code is worth nothing afterwards.
- Every message is locked with AES-256-GCM, numbered and dated. What was changed, repeated or held back on the way is thrown away.
- The relay sees that something is sent, when and how much, but not what.
- In the same Wi-Fi they talk directly, which is much faster. For that the phone waits at an address that it sends, locked, through the relay, and this laptop
  calls it. This laptop still opens no door, and everything on that line is locked in the same way.
- While the user speaks into the phone, the words come one by one: see hear(). Then the work is half done when the sentence ends.
The rules are those of a spoken command: sending, paying and deleting need a yes, which then comes from the phone."""
import base64, ctypes, difflib, hashlib, io, ipaddress, json, logging, os, queue, re, secrets, socket, struct, threading, time, urllib.parse
import httpcore, httpx      # httpcore: otherwise httpx loads it later, in several threads at once
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

import brain, qr
from core import HERE, log

logging.getLogger("httpx").setLevel(logging.WARNING)            # it writes down addresses otherwise

RELAY = "https://ntfy.sh"
PAGE = "https://rishu-tgbmrk11-boop.github.io/noca-voice/link#"     # what stands after the # never leaves the phone
KNOWN = os.path.join(HERE, "creds", "phones.bin")
APP = "io.github.rishu_tgbmrk11_boop.nocavoice"
LATE = 120              # a command that took longer than this on the way is not carried out any more
LONGEST = 2400          # the relay takes 4096 bytes, and locking makes it a third longer


def b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def unb64(text):
    if not re.fullmatch(r"[A-Za-z0-9_-]+", text):
        raise ValueError("not a message")
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def grow(secret, salt, name, size=32):
    return HKDF(hashes.SHA256(), size, salt, b"noca-voice " + name).derive(secret)


def lines(secret, salt):
    """Both directions: where the messages lie, and the key for them."""
    return {f"{way}_{what}": "nv" + grow(secret, salt, f"{way} topic".encode(), 15).hex() if what == "topic" else b64(grow(secret, salt, f"{way} key".encode()))
            for way in ("up", "down") for what in ("topic", "key")}


def seal(key, way, data):
    nonce = secrets.token_bytes(12)
    return nonce + AESGCM(unb64(key)).encrypt(nonce, data, way)


def unseal(key, way, data):
    """What is in it, or ValueError if it was not locked with this key for this purpose."""
    try:
        return AESGCM(unb64(key)).decrypt(data[:12], data[12:], way)
    except InvalidTag:
        raise ValueError("locked by somebody else")


def digits(shared, salt):
    n = int.from_bytes(grow(shared, salt, b"digits", 8), "big") % 1_000_000
    return f"{n // 1000:03d} {n % 1000:03d}"


def short(text, most):
    """Not more than so many bytes, and no half letter at the end."""
    data = text.encode()
    return text if len(data) <= most else data[:most - 3].decode("utf-8", "ignore") + "..."


def same(a, b):
    """The same command, heard by two microphones."""
    a, b = (" ".join(re.findall(r"\w+", x.lower())) for x in (a, b))
    return bool(a and b) and difflib.SequenceMatcher(None, a, b).ratio() > 0.75


class Relay:
    """The post box between the two. It is not trusted with anything."""
    def __init__(self, base=RELAY):
        u = urllib.parse.urlsplit(base)
        if u.scheme != "https" and not (u.scheme == "http" and near(u.hostname)):
            raise ValueError("The relay needs an https address.")
        self.base = base.rstrip("/")
        # A new line to it takes almost a second, one that is still open a quarter of that.
        self.http = httpx.Client(timeout=httpx.Timeout(15, connect=5), follow_redirects=False, limits=httpx.Limits(keepalive_expiry=120))

    def leave(self, topic, text, keep=True):
        """keep: it waits there for some hours, for a phone that has no connection right now."""
        self.sent(self.http.post(f"{self.base}/{topic}", content=text, headers={"Firebase": "no", **({} if keep else {"Cache": "no"})}))

    def leave_file(self, topic, data):
        self.sent(self.http.put(f"{self.base}/{topic}", content=data, headers={"Filename": "p", "Firebase": "no"}, timeout=60))

    @staticmethod
    def sent(r):
        if r.status_code == 429:
            raise ValueError("The relay takes no more messages for now: its limit is used up.")
        r.raise_for_status()

    def read(self, topic, since=None):
        """Every message as it comes. None now and then, when there is nothing new. Ends when the connection does."""
        with self.http.stream("GET", f"{self.base}/{topic}/json", params={"since": since} if since else None, timeout=httpx.Timeout(15, read=60)) as r:
            r.raise_for_status()
            for line in r.iter_lines():
                try:
                    m = json.loads(line)
                except ValueError:
                    continue
                yield m if isinstance(m, dict) and m.get("event") == "message" else None


def near(host):
    """An address at home."""
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_private
    except ValueError:
        return False


def dial(address):
    """A line to a phone in the same network, or None. Never to anywhere else, whatever the phone says."""
    host, _, port = str(address).rpartition(":")
    try:
        ip = ipaddress.ip_address(host)
        if ip.version != 4 or not ip.is_private or ip.is_loopback or ip.is_link_local:
            return None
        return socket.create_connection((host, int(port)), timeout=1.5)
    except (OSError, ValueError, OverflowError):
        return None


class Near:
    """The straight line to a phone in the same Wi-Fi. One message a line, each of them locked."""
    HEARD = 1.5             # the phone says at once that it has a message. If not, it is gone, and the relay takes over

    def __init__(self, line, at):
        self.line, self.at, self.has, self.news, self.open = line, at, 0, threading.Condition(), True
        line.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        line.settimeout(None)
        line.setsockopt(socket.SOL_SOCKET, 0x1005, 5000)        # SO_SNDTIMEO: only for sending, reading may wait as long as it likes

    def read(self, link, got):
        try:
            with self.line.makefile("rb") as f:
                while self.open:
                    text = f.readline(16_000).decode("ascii", "replace").strip()
                    if not text:
                        break
                    if text[0] == "+":          # it has this message
                        try:
                            n = int(unseal(link["up_key"], b"got", unb64(text[1:])))
                        except ValueError:
                            continue
                        with self.news:
                            self.has = max(self.has, n)
                            self.news.notify_all()
                    else:
                        got(link, {"message": text})
        except (OSError, ValueError):
            pass
        self.close()

    def give(self, data, n):
        """True once the phone has it."""
        try:
            self.line.sendall((data if isinstance(data, str) else "P" + b64(data)).encode() + b"\n")
        except OSError:
            self.close()
            return False
        with self.news:
            self.news.wait_for(lambda: self.has >= n or not self.open, self.HEARD if isinstance(data, str) else 8)
            good = self.has >= n
        if not good:
            self.close()
        return good

    def close(self):
        self.open = False
        with self.news:
            self.news.notify_all()
        for end in (lambda: self.line.shutdown(socket.SHUT_RDWR), self.line.close):
            try:
                end()
            except OSError:
                pass


def screen_locked():
    """While Windows shows its lock screen, nothing can be seen or clicked."""
    u = ctypes.windll.user32
    u.OpenInputDesktop.restype = ctypes.c_void_p
    desk = u.OpenInputDesktop(0, False, 1)
    if not desk:
        return True
    try:
        name = ctypes.create_unicode_buffer(64)
        u.GetUserObjectInformationW(ctypes.c_void_p(desk), 2, name, 128, None)
        return name.value.lower() != "default"
    finally:
        u.CloseDesktop(ctypes.c_void_p(desk))


class Remote:
    LOCKED = "Your laptop is locked. I can only work on it while it is unlocked."
    LOST = 12               # so many seconds without the end of a sentence, and it never comes

    def __init__(self, app, relay=None):
        self.app, self.base = app, relay or RELAY
        self.links, self.linking, self.now = [], None, None     # now: the command from a phone that is being carried out
        self.lock, self.turn, self.relays = threading.RLock(), threading.Lock(), {}
        self.out, self.posting, self.latest = queue.Queue(), False, ("", 0.0)       # latest: the last command from a phone, and when
        self.told, self.telling, self.over = queue.Queue(), False, {}               # words of a command that is being spoken; the last command of each phone that is complete
        self.locked = screen_locked
        self.near, self.calling = {}, set()             # the straight lines to phones in the same Wi-Fi
        self.before = {}                                # for each phone: its last command, as (number, words, did it only open something)
        self.seen = {}                                  # for each phone: its last message before this start, and the numbers of those since then

    # ---- which phones ----
    def begin(self):
        try:
            with open(KNOWN, "rb") as f:
                self.links = json.loads(brain.locked(f.read(), False))["links"]
        except (OSError, ValueError, KeyError):
            self.links = []
        for link in self.links:
            link["m"] += 100                            # the phone ignores numbers that it has seen
            threading.Thread(target=self.listen, args=(link,), daemon=True).start()

    def save(self):
        with self.lock:
            if not self.links:
                if os.path.exists(KNOWN):
                    os.remove(KNOWN)
                return
            with open(KNOWN + ".new", "wb") as f:
                f.write(brain.locked(json.dumps({"links": self.links}).encode()))
            os.replace(KNOWN + ".new", KNOWN)

    def forget(self):
        """No phone may do anything any more."""
        gone, self.links = self.links, []
        self.save()
        for link in gone:
            self.send(link, {"bye": True})
        log("APP", f"forgot {len(gone)} linked phone(s)")
        return len(gone)

    def relay(self, base):
        with self.lock:
            if base not in self.relays:
                self.relays[base] = Relay(base)
            return self.relays[base]

    # ---- linking ----
    def pair(self):
        """Start linking a phone. The window shows self.linking: first the code, then the six digits."""
        secret = secrets.token_bytes(16)
        text = PAGE + b64(secret) + ("" if self.base == RELAY else "." + b64(self.base.removeprefix("https://").encode()))
        qr.matrix(text)                 # an address of a relay may be too long for it
        self.linking = L = {"text": text, "secret": b64(secret), "state": "show", "phone": "", "digits": "",
                            "end": time.time() + 300, "sure": threading.Event(), "yes": False}
        threading.Thread(target=self.wait_for_phone, args=(L, secret), daemon=True).start()
        return L

    def confirm(self, yes):
        L = self.linking
        if L and L["state"] == "check":
            L["yes"] = yes
            L["sure"].set()

    def cancel(self):
        L, self.linking = self.linking, None
        if L:
            L["state"] = "over"
            L["sure"].set()

    def wait_for_phone(self, L, secret):
        two, mine = lines(secret, b"link"), ec.generate_private_key(ec.SECP256R1())
        pub = mine.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
        relay = self.relay(self.base)
        while self.linking is L and L["state"] == "show" and time.time() < L["end"]:
            try:
                for m in relay.read(two["up_topic"], since="5m"):
                    if self.linking is not L or time.time() > L["end"]:
                        return
                    if m is None:
                        continue
                    try:
                        d = json.loads(unseal(two["up_key"], b"link up", unb64(m["message"])))
                        theirs = unb64(d["pub"])
                        shared = mine.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), theirs)) + secret
                        name = " ".join(re.sub(r"[^\w .()'-]", "", str(d["name"])).split())[:40] or "A phone"
                    except (ValueError, KeyError, TypeError):
                        continue
                    # Only the first one that answers under the code gets a chance. If that was a stranger, the digits differ.
                    salt = hashlib.sha256(pub + theirs).digest()
                    answer = lambda **k: relay.leave(two["down_topic"], b64(seal(two["down_key"], b"link down", json.dumps(k).encode())))
                    answer(pub=b64(pub))
                    L.update(phone=name, digits=digits(shared, salt), state="check")
                    L["sure"].wait(max(1, L["end"] - time.time()))
                    if not L["yes"]:
                        answer(ok=False)
                        L["state"] = "over"
                        log("APP", "linking a phone: not confirmed")
                        return
                    link = {"name": name, "relay": self.base, **lines(shared, salt), "n": 0, "m": 0}
                    with self.lock:
                        self.links.append(link)
                        self.save()
                    threading.Thread(target=self.listen, args=(link,), daemon=True).start()
                    answer(ok=True, name=socket.gethostname()[:40])
                    L["state"] = "done"
                    log("APP", "a phone was linked: it may give commands now")
                    return
            except (httpx.HTTPError, ValueError) as e:
                L["trouble"] = "I can't reach the relay. Is this laptop on the internet?"
                log("ERROR", f"linking a phone: {type(e).__name__}")
                time.sleep(3)
        if L["state"] == "show":
            L["state"] = "over"

    # ---- messages ----
    def listen(self, link):
        """Waits for messages of one phone, as long as it is linked."""
        pause, silent = 1, False
        while link in self.links:
            try:
                for m in self.relay(link["relay"]).read(link["up_topic"]):
                    if silent:
                        silent = False
                        log("APP", "commands from the phone: the relay answers again")
                    pause = 1
                    if link not in self.links:
                        return
                    if m:
                        self.got(link, m)
            except (httpx.HTTPError, ValueError) as e:
                if not silent and pause > 8:            # a short break is nothing special
                    silent = True
                    log("ERROR", f"commands from the phone: the relay does not answer ({type(e).__name__})")
            time.sleep(pause)
            pause = min(60, pause * 2)

    def got(self, link, m):
        try:
            d = json.loads(unseal(link["up_key"], b"up", unb64(m["message"])))
            n, sent, what = int(d["n"]), float(d["t"]) / 1000, str(d["do"])
        except (ValueError, KeyError, TypeError):
            return                                      # not from this phone
        with self.lock:
            # Two messages may overtake each other on the way. But each of them counts once, and none from before this start.
            before, seen = self.seen.setdefault(link["up_topic"], (link["n"], set()))
            if n < before or n < link["n"] - 200:
                return                                  # an old one, once more
            again = n == before or n in seen            # the phone did not hear that it arrived
            if not again:
                seen.add(n)
                link["n"] = max(link["n"], n)
                if len(seen) > 1000:
                    self.seen[link["up_topic"]] = link["n"] - 200, {k for k in seen if k > link["n"] - 200}
                if what != "hear":                      # they come many times a second
                    self.save()
        words = what in ("ears", "hear", "quiet")       # while the user speaks. Nobody waits for an answer to these
        if d.get("at"):
            threading.Thread(target=self.call, args=(link, d["at"]), daemon=True).start()
        if again:
            return None if words else self.send(link, {"re": n})
        if words:
            if abs(time.time() - sent) < 20:
                self.told.put((link, what, d, n))
                if not self.telling:
                    self.telling = True
                    threading.Thread(target=self.tell, daemon=True).start()
            return
        if abs(time.time() - sent) > LATE:
            log("APP", "a command from the phone came too late, so it was not carried out")
            return self.send(link, {"re": n, "late": round(time.time() - sent)})
        self.send(link, {"re": n, "name": self.app.cfg["name"], "state": self.app.state, "line": short(self.app.line, 200), "hears": True} if what == "hello" else {"re": n})
        threading.Thread(target=self.do, args=(link, n, what, d), daemon=True).start()

    def call(self, link, at):
        """The phone is in the same Wi-Fi, maybe: then everything goes straight there. at: its addresses, which came locked."""
        key, at = link["up_topic"], [str(a) for a in at][:4] if isinstance(at, list) else []
        with self.lock:
            now = self.near.get(key)
            if key in self.calling or now and now.open and now.at == at:
                return
            self.calling.add(key)
        try:
            for a in at:
                line = dial(a)
                if line and link in self.links:
                    near = Near(line, at)
                    threading.Thread(target=near.read, args=(link, self.got), daemon=True).start()
                    self.near[key] = near
                    self.send(link, {"near": True})             # only we can write this, so the phone knows who calls
                    if now:
                        now.close()
                    return
        finally:
            self.calling.discard(key)

    def straight(self, link):
        near = self.near.get(link["up_topic"])
        return near if near and near.open else None

    def send(self, link, what, picture=None):
        """To the phone, in the right order. What matters is tried again for three minutes, if the internet is gone for a moment."""
        with self.lock:
            link["m"] += 1
            if link in self.links:
                self.save()
            data = json.dumps({"m": link["m"], "t": round(time.time() * 1000), **what}, ensure_ascii=False).encode()
            if picture:
                data = seal(link["down_key"], b"picture", struct.pack(">I", len(data)) + data + picture)
            else:
                plain, data = data, "P"
                while data[0] == "P":           # on the straight line, this is the mark of a picture
                    data = b64(seal(link["down_key"], b"down", plain))
            self.out.put((link, data, time.time() + (0 if "near" in what else 180 if picture or "done" in what or "ask" in what or "bye" in what else 15), link["m"], "bye" in what))
            if not self.posting:
                self.posting = True
                threading.Thread(target=self.post, daemon=True).start()
        return True

    def post(self):
        while True:
            link, data, end, m, last = self.out.get()
            near = self.straight(link)
            if near and near.give(data, m) or not end:
                if last and near:
                    near.close()
                continue
            wait = 0.2                  # the first time, it was only the line that had rested for too long
            while True:
                try:
                    relay = self.relay(link["relay"])
                    (relay.leave if isinstance(data, str) else relay.leave_file)(link["down_topic"], data)
                    break
                except (httpx.HTTPError, ValueError) as e:
                    if time.time() + wait > end:
                        log("ERROR", f"an answer to the phone could not be sent: {type(e).__name__}")
                        break
                    time.sleep(wait)
                    wait = min(15, wait * 3)

    def echo(self, text):
        """The user stands next to the laptop and speaks into the phone: then this microphone hears the same command."""
        return time.time() - self.latest[1] < 15 and same(text, self.latest[0])

    # ---- what the phone wants ----
    def do(self, link, n, what, d):
        try:
            if what == "say":
                self.say(link, d["id"] if isinstance(d.get("id"), int) else n, str(d.get("text", ""))[:2000].strip(), d.get("after"))
            elif what == "stop":
                self.app.stop()
            elif what in ("yes", "no"):
                now = self.now
                if now and now["asked"] and now["asked"][0] == d.get("q"):
                    now["asked"][1]["far"] = True
                    self.app.answer(what == "yes")
            elif what == "look":
                self.look(link, n)
            elif what == "bye":
                with self.lock:
                    self.links = [l for l in self.links if l is not link]
                    self.save()
                if self.straight(link):
                    self.straight(link).close()
                log("APP", "a phone ended its link")
        except Exception as e:                          # the phone must not wait for nothing
            log("ERROR", f"from the phone: {type(e).__name__} {e}")
            self.send(link, {"of": n, "say": "Something went wrong on the laptop. The details are in its log.", "done": True})

    # ---- while the user is still speaking ----
    def joined(self, link, after, text):
        """After a pause the user goes on: "open YouTube" ... "and play a song". after: the number of the command before the pause.
        If that one only opened something, both are one command, and opening it twice does no harm. Otherwise the AI still knows the first one."""
        n, words, opened = self.before.get(link["up_topic"], (0, "", False))
        if not after or after != n:
            return text
        rest = re.sub(r"^(?:(?:and then|and|then|also|aur|phir|और|फिर)(?:\s+|$))+", "", text, flags=re.I)
        return (f"{words} and {rest}" if rest else words) if opened else rest or text

    def tell(self):
        """Their words, one after the other. If several are waiting, only the newest count."""
        newest = {}
        while True:
            link, what, d, n = self.told.get()
            if n < newest.get(link["up_topic"], 0):     # it was overtaken, and there are more words by now
                continue
            newest[link["up_topic"]] = n
            try:
                if what == "hear" and not self.told.empty() and self.told.queue[0][1] == "hear" and not d.get("still"):
                    continue
                if what == "ears":
                    if self.app.agent and not self.locked():
                        self.app.prepare()
                else:
                    self.hear(link, d.get("id"), self.joined(link, d.get("after"), str(d.get("text", ""))[:2000].strip()), what, bool(d.get("still")))
            except Exception as e:
                log("ERROR", f"words from the phone: {type(e).__name__} {e}")

    def hear(self, link, n, text, what, still):
        """The words of command n so far. still: the user makes a short pause, so they may be all. Then the work begins, but nothing that matters is done
        before say() brings the last word: see app.begin()."""
        app = self.app
        with self.turn:
            now = self.now
            mine = now and now.get("live") and now["n"] == n and now["link"] is link
            if what == "quiet":         # the user changed their mind
                if mine:
                    app.stop()
                return
            if not text or not isinstance(n, int) or n <= self.over.get(link["up_topic"], 0):
                return
            if mine:
                now["heard"], self.latest = time.time(), (text, time.time())
                if still:
                    app.go_on(text, False)
                return
            if now or app.pending or app.state == "working" or not app.agent or self.locked():
                return
            self.latest = text, time.time()
            if not still:
                return app.ahead_of(text)
            log("APP", "a command from the phone, while it is spoken")
            self.take(link, n)
            self.now.update(live=True, heard=time.time())
            app.start_early(text)
            threading.Thread(target=self.gone, args=(self.now,), daemon=True).start()

    def gone(self, now):
        """If the phone drops out in the middle of a sentence, that is no command."""
        while self.now is now and now.get("live"):
            if time.time() - now["heard"] > self.LOST:
                log("APP", "the end of a command from the phone never came, so nothing was done")
                return self.app.stop()
            time.sleep(0.2)

    def take(self, link, n):
        """From here on, what the app says and asks goes to this phone."""
        app = self.app
        self.now = {"link": link, "n": n, "asked": None, "slept": app.state == "asleep", "told": time.time() - 17, "step": ""}
        app.agent.far = True
        app.voice.silent = True                         # maybe nobody is there, or somebody sleeps next to it
        if app.state == "asleep":
            app.wake("from the phone", quiet=True)
        app.last = time.time()

    def say(self, link, n, text, after=None):
        app = self.app
        if not text:
            return
        end = lambda words: self.send(link, {"of": n, "say": words, "done": True})
        with self.turn:
            self.latest, self.over[link["up_topic"]] = (text, time.time()), n
            now = self.now
            whole = self.joined(link, after, text)
            if now and now.get("live") and now["n"] == n and now["link"] is link:       # begun already
                now["live"] = False
                return app.go_on(whole, True)
            if app.state == "working" and not self.now and same(text, app.command):
                self.now = {"link": link, "n": n, "asked": None, "slept": False, "told": time.time() - 12, "step": ""}
                return                                  # this laptop heard it, too, and is on it already
            if app.pending:
                return end("First answer the question, please.")
            if app.state == "working":
                if not self.now:
                    return end("Your laptop is busy with something else right now. Stop that first, or try again later.")
                if app.means_stop(text):
                    app.stop()
                    return end("Okay.")
                if app.agent.add(text):
                    app.line = "You: " + text
                    return self.send(link, {"of": n, "added": True})
                for _ in range(100):                    # it was over a moment ago
                    if app.state != "working" and not self.now:
                        break
                    time.sleep(0.05)
            if not app.agent:
                return end("Your laptop is still starting. Try again in a minute.")
            if self.locked():
                return end(self.LOCKED)
            log("APP", "a command from the phone")
            self.take(link, n)
            app.start(whole)

    # ---- called by the app ----
    def step(self, text):
        """What it is doing right now. Through the relay not each click: it allows a limited number of messages a day."""
        now = self.now
        if now and text != now["step"] and (self.straight(now["link"]) or time.time() - now["told"] > 20):
            now["told"], now["step"] = time.time(), text
            self.send(now["link"], {"of": now["n"], "step": short(text, 300)})     # it only puts it into the queue, so the steps stay in order

    def part(self, text):
        """An answer while it is still being written, so that nobody has to wait for all of it. Through the relay only its first sentence, because of the limit."""
        now = self.now
        if now and self.straight(now["link"]):
            now["part"] = (now.get("part") or "") + (" " if now.get("part") else "") + text
            self.send(now["link"], {"of": now["n"], "part": short(now["part"], LONGEST)})
        elif now and not now.get("part"):
            now["part"] = text

            def send():
                time.sleep(0.6)         # a short answer is over by now, and needs no message of its own
                if self.now is now:
                    self.send(now["link"], {"of": now["n"], "part": short(text, 600)})
            threading.Thread(target=send, daemon=True).start()

    def ask(self, p):
        """A question that needs the user's yes. True if the phone gets it."""
        now = self.now
        if not now:
            return False
        now["asked"] = (secrets.token_hex(6), p)
        return self.send(now["link"], {"of": now["n"], "q": now["asked"][0], "ask": short(p["text"], 1500)})

    def asked(self, p):
        """It is answered, or nobody did. If that was not by the phone, its question has to go away."""
        now = self.now
        if now and now["asked"] and now["asked"][1] is p:
            q, now["asked"] = now["asked"][0], None
            if not p.get("far"):
                self.send(now["link"], {"of": now["n"], "asked": q, "ok": bool(p["ok"])})

    def finished(self, reply):
        now = self.now
        if now:
            self.before[now["link"]["up_topic"]] = now["n"], self.app.command.rstrip(" ."), bool(getattr(self.app, "only_opened", False))
        self.now = None
        if not now:
            return
        if now["slept"] and self.app.state == "awake":
            self.app.sleep(quiet=True, keep=180)        # the next one often follows soon
        self.app.voice.silent = self.app.agent.far = False
        self.send(now["link"], {"of": now["n"], "say": short(reply or "Done.", LONGEST), "done": True})

    def look(self, link, n):
        """The screen, with the hidden apps painted black, as in every picture the AI gets."""
        from PIL import ImageGrab
        import skills
        if self.locked():
            return self.send(link, {"of": n, "say": self.LOCKED, "done": True})
        im = skills.cover(ImageGrab.grab(include_layered_windows=True)).convert("RGB")
        im.thumbnail((1600, 1600))
        jpg = io.BytesIO()
        im.save(jpg, "JPEG", quality=55, optimize=True)
        self.send(link, {"of": n}, jpg.getvalue())
        log("APP", "sent a picture of the screen to the phone")
