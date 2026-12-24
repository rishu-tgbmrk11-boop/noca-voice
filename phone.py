"""The user's Android phone, used from the laptop over a cable or Wi-Fi. For hands.py it is one more place to work in, like the background browser.

Google's `adb` makes the connection. It starts hand.jar on the phone (its code: android/hand/Hand.java), which is not installed, opens no port, and ends with the connection."""
import base64, difflib, hashlib, io, json, os, queue, re, subprocess, sys, threading, time, urllib.request, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
HIDE = getattr(subprocess, "CREATE_NO_WINDOW", 0)
JAR = os.path.join(HERE, "hand.jar")
KNOWN = os.path.join(HERE, "creds", "phone.json")           # its address in the Wi-Fi
ADB = "https://dl.google.com/android/repository/platform-tools-latest-windows.zip"
HIGH = 1200                                                 # pictures are this high; all places are pixels in them

# Off limits: whoever can use these can take the user's money or passwords. Their pages are black for a computer anyway.
MONEY = re.compile(r"bank|\bupi|paisa|phonepe|paytm|bhim|npci|wallet|icici|hdfc|\bsbi\b|statebank|axis\.mobile|kotak|binance|coinbase|metamask|zerodha|\bgroww\b|upstox|paypal|venmo|cashapp|revolut|\bwise\b|monzo|\bn26\b", re.I)
VAULTS = re.compile(r"password|1password|bitwarden|keepass|dashlane|lastpass|protonpass|enpass|authenticator|authy|\baegis\b", re.I)

HELP = {
    "none": "No phone is connected. Tell the user, in short: connect the Android phone with a USB cable. If it was never used here before, first switch on USB debugging in it: "
            "Settings, About phone, tap Build number seven times (on Xiaomi: MIUI or OS version), then Developer options, USB debugging.",
    "unauthorized": "The phone is waiting for the user: it asks 'Allow USB debugging?' on its own screen. Ask the user to unlock the phone, tick 'Always allow from this computer' and tap Allow. Then try again.",
    "offline": "The phone does not answer. Ask the user to unplug it and plug it in again.",
    "locked": "The phone is locked. Ask the user to unlock it, then try again. Never ask for the PIN and never type it.",
}


def adb_path():
    """Google's connection program: ours, or one that is already on this computer."""
    own = os.path.join(HERE, "adb", "platform-tools", "adb.exe")
    if os.path.exists(own):
        return own
    from shutil import which
    places = [which("adb"), os.path.join(os.environ.get("ANDROID_HOME", ""), "platform-tools", "adb.exe" if os.name == "nt" else "adb"), os.path.expandvars(r"%LOCALAPPDATA%\Android\Sdk\platform-tools\adb.exe")]
    return next((p for p in places if p and os.path.exists(p)), None)


def over_wifi(serial):
    """Phones without a cable have an address as their name, or one like adb-1234-abc._adb-tls-connect._tcp (Android's "Wireless debugging")."""
    return ":" in serial or "._adb-tls" in serial


def get_adb():
    """Download it from Google (8 MB). Only after the user agreed."""
    with urllib.request.urlopen(ADB, timeout=60) as r:
        z = zipfile.ZipFile(io.BytesIO(r.read()))
    if any(n.startswith(("/", "\\")) or ".." in n or ":" in n for n in z.namelist()):
        raise ValueError("The download is damaged.")
    z.extractall(os.path.join(HERE, "adb"))
    return adb_path()


class Item(tuple):
    """(kind, name, value, box), as everywhere in hands.py, and its number on the phone."""
    number = -1
    secret = False


class Nowhere:
    """In the place of a phone that is not ready: whatever was meant for the phone must not happen on the laptop."""
    web, exact = False, True

    def __init__(self, why):
        self.why = why

    def __getattr__(self, name):
        raise ValueError(f"Nothing was done, the phone is not ready. {self.why} To work on the laptop instead, call use_phone with on=False.")


class Phone:
    web = False
    exact = True                # places are pixels of the picture
    tells = True                # it names what is on the screen, so words can take the place of a picture
    question = None

    def __init__(self, hidden=lambda: []):
        self.hidden, self.p, self.answers, self.serial = hidden, None, None, None
        self.lock, self.facts, self.apps, self.page, self.words = threading.RLock(), {}, None, {}, None
        self.k, self.how = 1, ""        # how: "names" in tests, as on a phone that forbids touching

    # ---- the connection ----
    def adb(self, *a, seconds=15, data=None):
        path = adb_path()
        if not path:
            raise ValueError("adb is missing. Call set_up_phone first.")
        which = ["-s", self.serial] if self.serial and a[0] not in ("devices", "connect", "start-server") else []
        try:
            r = subprocess.run([path, *which, *a], capture_output=True, timeout=seconds, creationflags=HIDE, input=data, stdin=None if data else subprocess.DEVNULL)
        except subprocess.TimeoutExpired:
            raise ValueError("The phone did not answer in time. Ask the user to check the cable or the Wi-Fi.")
        return (r.stdout + (r.stderr if r.returncode else b"")).decode("utf-8", "replace").strip()

    def devices(self):
        return dict(re.findall(r"^([^\t\n]+)\t(device|unauthorized|offline)\b", self.adb("devices"), re.M))

    def find(self):
        """The phone to use: a cable first, else the one known from the Wi-Fi."""
        self.serial, wanted = None, os.environ.get("NOCA_VOICE_PHONE")
        found = self.devices()
        if not any(s == "device" for s in found.values()) and os.path.exists(KNOWN):
            at = json.load(open(KNOWN))["at"]
            if found.get(at) != "unauthorized":
                self.adb("connect", at, seconds=6)
                found = self.devices()
        ready = sorted((s for s, state in found.items() if state == "device" and (not wanted or s == wanted)), key=over_wifi)
        if not ready:
            raise ValueError(HELP["unauthorized" if "unauthorized" in found.values() else "offline" if found else "none"])
        self.serial = ready[0]

    def alive(self):
        return self.p is not None and self.p.poll() is None

    def start(self):
        """Connect and start the hand on the phone. Takes about a second."""
        with self.lock:
            if self.alive():
                return
            self.find()
            with open(JAR, "rb") as f:
                jar = f.read()
            size, there = len(jar), f"/data/local/tmp/noca-hand-{hashlib.sha256(jar).hexdigest()[:12]}.jar"
            if str(size) not in self.adb("shell", f"stat -c %s {there} 2>/dev/null"):
                self.adb("push", JAR, there, seconds=30)
            try:
                self.launch(there)
            except ValueError as e:
                if "already registered" not in str(e):
                    raise
                self.adb("shell", "pkill -f '[n]oca.Hand'")     # one that was left over
                time.sleep(0.5)
                try:
                    self.launch(there)
                except ValueError as e:
                    raise ValueError("Another program on the computer or phone is already controlling this phone. Ask the user to close it." if "already registered" in str(e) else str(e))

    def launch(self, there):
        self.p = subprocess.Popen([adb_path(), "-s", self.serial, "shell", "-T", f"CLASSPATH={there} exec app_process /system/bin noca.Hand {self.how}"],
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=HIDE)
        self.answers, self.noise = queue.Queue(), []

        def read(p=self.p, q=self.answers):
            for line in p.stdout:
                if line.startswith(b"{"):
                    q.put(line)
            q.put(None)

        def rest(p=self.p, n=self.noise):
            for line in p.stderr:
                n.append(line.decode("utf-8", "replace").strip())
                del n[:-20]
        threading.Thread(target=read, daemon=True).start()
        threading.Thread(target=rest, daemon=True).start()
        self.facts = self.hear(20)
        self.fit(self.facts)

    def fit(self, r):
        self.size = r["width"], r["height"]
        self.k = max(1, max(self.size) / HIGH)

    def hear(self, seconds):
        try:
            line = self.answers.get(timeout=seconds)
        except queue.Empty:
            self.close()
            raise ValueError("The phone stopped answering. Try once more.")
        if line is None:
            why = " ".join(self.noise[-3:])[-300:]
            self.close()
            raise ValueError("The connection to the phone is gone. " + (why or "Ask the user to check the cable or the Wi-Fi."))
        r = json.loads(line)
        if "error" in r:
            raise ValueError("On the phone: " + r["error"])
        return r

    def ask(self, what, seconds=12, **more):
        with self.lock:
            self.start()
            try:
                self.p.stdin.write(json.dumps({"do": what, **more}).encode() + b"\n")
                self.p.stdin.flush()
            except OSError:
                self.close()
                raise ValueError("The connection to the phone is gone. Try once more.")
            return self.hear(seconds)

    def close(self):
        p, self.p = self.p, None
        if p:
            for end in (p.stdin.close, lambda: p.wait(2)):
                try:
                    end()
                except (OSError, subprocess.TimeoutExpired):
                    pass
            if p.poll() is None:
                p.kill()

    def wake(self):
        """Switch the screen on. Without a PIN or pattern it also opens the lock."""
        s = self.ask("state")
        if not s["on"]:
            self.adb("shell", "input keyevent KEYCODE_WAKEUP")
            time.sleep(0.4)
            s = self.ask("state")
        if s["locked"]:
            self.adb("shell", "wm dismiss-keyguard")
            time.sleep(0.5)
            if self.ask("state")["locked"]:
                raise ValueError(HELP["locked"])

    # ---- what is off limits ----
    def allowed(self, package, label=""):
        name = f"{package} {label}"
        if VAULTS.search(name):
            raise ValueError("Blocked: this app holds the user's passwords. Leave it alone.")
        if MONEY.search(name):
            raise ValueError("Blocked: this is a money app. Only the user uses those. Tell them what is left to do there.")
        for h in self.hidden():
            if h.replace(" ", "") in package.lower() or re.search(rf"\b{re.escape(h)}\b", label.lower()):
                raise ValueError(f"{label or package} is hidden from you: the user does not want you to see it. Leave it alone.")

    # ---- what hands.py uses ----
    def read(self):
        r = self.ask("read")
        self.fit(r)
        self.allowed(r["app"], r["label"])
        self.page, items = r, []
        for n, (kind, name, value, a, b, c, d, secret) in enumerate(r["items"]):
            i = Item((kind, name, value if value != name else "", tuple(round(v / self.k) for v in (a, b, c, d))))
            i.number, i.secret = n, secret
            items.append(i)
        self.words = items
        return items

    def elements(self, everything=False):
        return [i for i in self.read() if i[1] or i[2]]

    def title(self):
        if not self.page or self.words is None:
            self.read()
        if self.page["asks"]:
            return "Permission question of the phone"
        name = self.page["label"] or self.page["app"]
        return "Phone: " + name + (f", {self.page['title']}" if self.page["title"] and self.page["title"] != name else "")

    def loaded(self, most=1.5):
        self.words = None
        self.ask("idle", quiet=160, most=round(most * 1000) or 1500)

    def photo(self):
        from PIL import Image
        if self.words is None:          # never a picture of an app that is off limits
            self.read()
        return Image.open(io.BytesIO(base64.b64decode(self.ask("shot", height=HIGH)["jpg"]))).convert("RGB")

    def sharp(self):
        """The same picture with every detail, for close_up."""
        from PIL import Image
        self.read()
        return Image.open(io.BytesIO(base64.b64decode(self.ask("shot", height=4000, quality=90)["jpg"]))).convert("RGB")

    def press(self, item, longer=False):
        self.ask("press", item=item.number, name=self.page["items"][item.number][1], long=longer)
        self.words = None

    def click(self, x, y, button="left", count=1):
        if button == "middle":
            raise ValueError("A phone has no middle button. Right means a long press.")
        self.ask("tap", x=round(x * self.k), y=round(y * self.k), count=count, long=button == "right")
        self.words = None

    def focus(self):
        f = self.ask("focus")
        return ("Input", f["name"], f["secret"]) if f else None

    def type(self, text):
        self.ask("type", text=text)
        self.words = None

    def keys(self, keys):
        k = "+".join(i.lower() for i in keys)
        if k == "lock" and self.facts.get("sdk", 0) < 28:
            raise ValueError("This phone is too old for that.")
        self.ask("key", key=k)
        self.words = None

    def scroll(self, x, y, direction, amount):
        self.ask("scroll", x=round(x * self.k), y=round(y * self.k), direction=direction, amount=amount, seconds=20)
        self.words = None

    def drag(self, x, y, x2, y2):
        self.ask("drag", x=round(x * self.k), y=round(y * self.k), x2=round(x2 * self.k), y2=round(y2 * self.k))
        self.words = None

    # ---- the phone as a whole ----
    def find_app(self, name):
        if self.apps is None:
            self.apps = self.ask("apps")["apps"]
        want = " ".join(name.lower().split())
        for good in (lambda n: n == want, lambda n: re.search(rf"\b{re.escape(want)}\b", n), lambda n: want in n, lambda n: difflib.SequenceMatcher(None, n, want).ratio() > 0.8):
            hits = [a for a in self.apps if good(a[0].lower())]
            if hits:
                return min(hits, key=lambda a: len(a[0]))
        raise ValueError(f"No app on the phone is called {name!r}. It has: " + ", ".join(sorted({a[0] for a in self.apps}, key=str.lower))[:1500])

    def open_app(self, name):
        label, package, activity = self.find_app(name)
        self.allowed(package, label)
        self.shell("cmd", "activity", "start-activity", "-a", "android.intent.action.MAIN", "-c", "android.intent.category.LAUNCHER", "-f", "0x10200000", "-n", f"{package}/{activity}")
        end = time.time() + 6
        while time.time() < end:        # until it is really in front
            self.words = None
            r = self.ask("read")
            if r["app"] == package or r["asks"]:    # some first ask whether they may use this or that
                return
            time.sleep(0.15)

    def open(self, url):
        self.shell("cmd", "activity", "start-activity", "-a", "android.intent.action.VIEW", "-d", url)
        time.sleep(0.6)
        self.words = None

    def shell(self, *words):
        """Run one fixed command on the phone. Every word is quoted, so that nothing in it can become a second command."""
        out = self.adb("shell", " ".join("'" + w.replace("'", "'\\''") + "'" for w in words))
        if re.search(r"^Error|Exception occurred|SecurityException", out, re.M):
            raise ValueError("The phone refused: " + out[-300:])
        return out

    def about(self):
        s = self.ask("state")
        f = self.facts
        return f"{f['maker']} {f['model']}, Android {f['android']}, battery {s['battery']} percent, connected by {'Wi-Fi' if over_wifi(self.serial) else 'cable'}"

    def without_cable(self):
        """From now on over the Wi-Fi. The phone then listens in the network until it restarts, but only answers computers that it knows."""
        self.start()
        if over_wifi(self.serial):
            return "It already works without the cable."
        at = re.search(r"\bsrc (\d+\.\d+\.\d+\.\d+)", self.adb("shell", "ip route get 1.1.1.1 2>/dev/null; ip route")) or re.search(r"inet (\d+\.\d+\.\d+\.\d+)", self.adb("shell", "ip -f inet addr show wlan0"))
        if not at:
            raise ValueError("The phone is not in a Wi-Fi. Ask the user to connect it to the same Wi-Fi as this laptop.")
        self.close()
        self.adb("tcpip", "5555")
        at = at[1] + ":5555"
        for _ in range(6):
            time.sleep(1)
            if "connected to" in self.adb("connect", at, seconds=8):
                json.dump({"at": at}, open(KNOWN, "w"))
                return "It works without the cable now, in this Wi-Fi, until the phone is restarted. Then the cable is needed once more."
        raise ValueError("The laptop does not reach the phone over the Wi-Fi. Both must be in the same one, and some guest networks do not allow it. The cable still works.")

    # ---- files ----
    KINDS = {"photo": ("/sdcard/DCIM/Camera", ".jpg .jpeg .png .heic"), "video": ("/sdcard/DCIM/Camera", ".mp4 .3gp .mkv"), "screenshot": ("/sdcard/Pictures/Screenshots /sdcard/DCIM/Screenshots", ".png .jpg"),
             "download": ("/sdcard/Download", "")}

    def newest(self, kind, how_many):
        where, ends = self.KINDS[kind]
        self.start()
        lines = self.adb("shell", f"for d in {where}; do [ -d $d ] && find $d -maxdepth 1 -type f -exec stat -c '%Y|%n' {{}} +; done").splitlines()
        files = sorted(((int(t), n) for t, _, n in (l.partition("|") for l in lines) if t.isdigit() and (not ends or n.lower().endswith(tuple(ends.split())))), reverse=True)
        return [n for _, n in files[:how_many]]

    def fetch(self, files, folder):
        done = []
        for f in files:
            name, n = os.path.basename(f), 1
            while os.path.exists(os.path.join(folder, name)):       # nothing is ever replaced
                stem, dot = os.path.splitext(os.path.basename(f))
                n += 1
                name = f"{stem} ({n}){dot}"
            self.adb("pull", "-a", f, os.path.join(folder, name), seconds=180)
            if not os.path.exists(os.path.join(folder, name)):
                raise ValueError(f"{os.path.basename(f)} could not be copied.")
            done.append(name)
        return done

    def bring(self, path):
        self.start()
        name = re.sub(r'[\\/:*?"<>|\']', "_", os.path.basename(path))
        there = f"/sdcard/Download/{name}"
        if "yes" in self.adb("shell", f"[ -e '{there}' ] && echo yes"):
            stem, dot = os.path.splitext(name)
            there = f"/sdcard/Download/{stem} {time.strftime('%H%M%S')}{dot}"
        out = self.adb("push", path, there, seconds=300)
        if self.adb("shell", f"stat -c %s '{there}'") != str(os.path.getsize(path)):
            raise ValueError("The file could not be copied. " + out[-200:])
        self.adb("shell", f"am broadcast -a android.intent.action.MEDIA_SCANNER_SCAN_FILE -d 'file://{there}' >/dev/null")
        return os.path.basename(there)


if __name__ == "__main__":
    phone = Phone()
    if not adb_path():
        if input("Download Google's phone connection program (adb, 8 MB, from dl.google.com)? Its terms: https://developer.android.com/studio/releases/platform-tools  y/n ").strip().lower() != "y":
            sys.exit()
        get_adb()
    try:
        phone.start()
        print(phone.about())
        if not phone.facts["touch"]:
            print('It does not let a computer touch the screen. It works by names then. For more, switch on "USB debugging (Security settings)" in its developer options.')
        for i in phone.elements() if "--read" in sys.argv else []:
            print(*i)
    except ValueError as e:
        sys.exit(str(e))
    finally:
        phone.close()
