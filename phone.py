"""The user's Android phone, used from the laptop over a cable or Wi-Fi. For hands.py it is one more place to work in, like the background browser.

Google's `adb` makes the connection. It starts hand.jar on the phone (its code: android/hand/Hand.java), which is not installed, opens no port, and ends with the connection."""
import base64, contextlib, difflib, hashlib, io, json, os, queue, re, secrets, subprocess, sys, threading, time, urllib.parse, urllib.request, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
HIDE = getattr(subprocess, "CREATE_NO_WINDOW", 0)
JAR = os.path.join(HERE, "hand.jar")
KNOWN = os.path.join(HERE, "creds", "phone.json")           # its address in the Wi-Fi, or that it was linked by a code
ADB = "https://dl.google.com/android/repository/platform-tools-latest-windows.zip"
HIGH = 1200                                                 # pictures are this high; all places are pixels in them

# Off limits: whoever can use these can take the user's money or passwords. Their pages are black for a computer anyway.
MONEY = re.compile(r"bank|\bupi|paisa|phonepe|paytm|bhim|npci|wallet|icici|hdfc|\bsbi\b|statebank|axis\.mobile|kotak|binance|coinbase|metamask|zerodha|\bgroww\b|upstox|paypal|venmo|cashapp|revolut|\bwise\b|monzo|\bn26\b"
                   r"|\bpay(?:ment|ments)?\b|\bmoney\b|financ|finserv|\bloans?\b|\bcred\b|dreamplug|mobikwik|freecharge|myairtelapp|com\.version1|\bpnb\b|infrasoft|naviapp|\bnavi\b|\bindwin\b|jupiter|gokiwi|com\.pop\.club"
                   r"|angel ?(?:one|mobile|broking)|\bdhan\b|indwealth|indmoney|coindcx|wazirx|coinswitch|fampay|famapp|bajaj|kreditbee|dream11|\brummy|\btrading\b|\bcrypto|bitcoin|\bkraken\b|robinhood|etoro|webull|klarna|\bzelle\b", re.I)
# These take payments too, but are for something else. Buttons that pay in them need a yes, like everywhere.
NOT_ONLY_MONEY = re.compile(r"^(?:com\.whatsapp(?:\.w4b)?|in\.amazon\.mShop\.android\.shopping|com\.flipkart\.android|com\.truecaller|org\.telegram\.messenger|com\.android\.chrome|com\.google\.android\.gms)$")
VAULTS = re.compile(r"password|1password|bitwarden|keepass|dashlane|lastpass|protonpass|enpass|authenticator|authy|\baegis\b", re.I)

HELP = {
    "none": "No phone is connected. Call set_up_phone: it shows a code that the phone scans, without a cable. If the phone was never used here before, the user first opens its developer options: "
            "Settings, About phone, tap Build number seven times (on Xiaomi: MIUI or OS version). Phones before Android 11 need a USB cable and USB debugging instead.",
    "unauthorized": "The phone is waiting for the user: it asks 'Allow USB debugging?' on its own screen. Ask the user to unlock the phone, tick 'Always allow from this computer' and tap Allow. Then try again.",
    "offline": "The phone does not answer. Ask the user to unplug it and plug it in again.",
    "asleep": "The user's phone is linked with this laptop, but it is not in the Wi-Fi right now. Mostly it only sleeps: ask the user to unlock it, then try again. If that does not help, it is in another Wi-Fi, "
              "or Wireless debugging is off (Settings, Developer options). It need not be set up again.",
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
    behind = 0                  # the number of its own, invisible screen on the phone; 0: it works on the one the user sees
    used = 0.0

    def __init__(self, hidden=lambda: []):
        self.hidden, self.p, self.answers, self.serial = hidden, None, None, None
        self.lock, self.facts, self.apps, self.page, self.words = threading.RLock(), {}, None, {}, None
        self.pays = None                # the apps that take payments, as the phone itself names them
        self.k, self.how = 1, ""        # how: "names" in tests, as on a phone that forbids touching

    # ---- the connection ----
    def adb(self, *a, seconds=15, data=None):
        path = adb_path()
        if not path:
            raise ValueError("adb is missing. Call set_up_phone first.")
        which = ["-s", self.serial] if self.serial and a[0] not in ("devices", "connect", "start-server", "kill-server", "mdns", "pair") else []
        try:
            r = subprocess.run([path, *which, *a], capture_output=True, timeout=seconds, creationflags=HIDE, input=data, stdin=None if data else subprocess.DEVNULL)
        except subprocess.TimeoutExpired:
            raise ValueError("The phone did not answer in time. Ask the user to check the cable or the Wi-Fi.")
        return (r.stdout + (r.stderr if r.returncode else b"")).decode("utf-8", "replace").strip()

    def devices(self):
        return dict(re.findall(r"^([^\t\n]+)\t(device|unauthorized|offline)\b", self.adb("devices"), re.M))

    def find(self, patience=5):
        """The phone to use: a cable first, else the one known from the Wi-Fi."""
        self.serial, wanted = None, os.environ.get("NOCA_VOICE_PHONE")
        found, known = self.devices(), {}
        with contextlib.suppress(OSError, ValueError):
            known = json.load(open(KNOWN))
        at = known.get("at")
        if at and not any(s == "device" for s in found.values()) and found.get(at) != "unauthorized":
            self.adb("connect", at, seconds=6)
            found = self.devices()
        began, again = time.time(), False
        end = began + (patience if known.get("linked") else 0)
        while not found:                                        # one that was linked by a code before, and is in the Wi-Fi; it needs a moment when it wakes up
            for at in re.findall(r"_adb-tls-connect\S*\s+(\S+:\d+)", self.adb("mdns", "services"))[:4]:
                self.adb("connect", at, seconds=5)
            found = self.devices()
            if not found and known.get("last"):                 # often the phone is there, and only its announcement got lost
                with contextlib.suppress(ValueError):
                    self.adb("connect", known["last"], seconds=3)
                found = self.devices()
            if found or time.time() >= end:
                break
            if not again and time.time() > began + 2:           # a fresh start of adb asks everybody in the Wi-Fi once more
                again = True
                self.adb("kill-server")
                self.adb("start-server")
            time.sleep(0.5)
        ready = sorted((s for s, state in found.items() if state == "device" and (not wanted or s == wanted)), key=over_wifi)
        if not ready:
            raise ValueError(HELP["unauthorized" if "unauthorized" in found.values() else "offline" if found else "asleep" if known.get("linked") else "none"])
        self.serial = ready[0]
        if over_wifi(self.serial) and not self.serial.endswith(":5555"):
            with contextlib.suppress(OSError, ValueError):
                address = re.compile(r"\d+\.\d+\.\d+\.\d+:\d+")
                last = self.serial if address.fullmatch(self.serial) else next((at for name, at in re.findall(r"^(\S.*?)\s+_adb-tls-connect\S*\s+(\S+:\d+)", self.adb("mdns", "services"), re.M) if self.serial.startswith(name)), None)
                if not last:
                    said = self.adb("shell", "getprop service.adb.tls.port; ip -f inet addr show wlan0")
                    port, ip = re.search(r"^(\d{4,5})\s*$", said, re.M), re.search(r"inet (\d+\.\d+\.\d+\.\d+)", said)
                    last = f"{ip[1]}:{port[1]}" if port and ip else None
                now = {**known, "linked": True, **({"last": last} if last else {})}
                if last and at:                                 # the router gave the phone another address
                    now["at"] = last.split(":")[0] + ":5555"
                if now != known:
                    json.dump(now, open(KNOWN, "w"))

    def pair(self, seconds=170):
        """Show a code on the laptop for the phone to scan. From then on it is linked over the Wi-Fi, also after a restart, and only with this laptop."""
        name, word = "noca-" + secrets.token_hex(4), secrets.token_hex(6)
        look = time.time() + 3
        window, end = subprocess.Popen([sys.executable, os.path.join(HERE, "qr.py"), f"WIFI:T:ADB;S:{name};P:{word};;"], creationflags=HIDE), time.time() + seconds
        try:
            while time.time() < end:
                m = re.search(rf"^{name}\S*\s+_adb-tls-pairing\S*\s+(\S+:\d+)", self.adb("mdns", "services"), re.M)
                if m:
                    if "Successfully paired" not in self.adb("pair", m[1], word, seconds=30):
                        raise ValueError("The phone did not take the code. Try it once more.")
                    for _ in range(12):
                        with contextlib.suppress(ValueError):
                            return self.find()
                        time.sleep(1)
                    raise ValueError("The phone took the code but does not answer. Ask the user to leave Wireless debugging switched on, and try once more.")
                if time.time() > look:                          # linked before, and only its Wireless debugging was off: then there is nothing to scan
                    look = time.time() + 3
                    with contextlib.suppress(ValueError):
                        self.find(0)
                        if over_wifi(self.serial):
                            return
                if window.poll() is not None:
                    raise ValueError("The window with the code was closed. No phone was connected.")
                time.sleep(0.8)
        finally:
            window.kill()
        raise ValueError("No phone scanned the code. It must be in the same Wi-Fi as the laptop: Developer options, Wireless debugging, Pair device with QR code.")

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
        self.used = time.time()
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
        p, self.p, self.behind = self.p, None, 0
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
    def payers(self):
        """Whatever is installed for UPI payments, also apps that nobody put on a list."""
        if self.pays is None and self.serial:
            with contextlib.suppress(ValueError):
                found = self.shell("cmd", "package", "query-activities", "--brief", "-a", "android.intent.action.VIEW", "-d", "upi://pay?pa=a@b")
                self.pays = {m for m in re.findall(r"^\s*([\w.]+)/", found, re.M) if not NOT_ONLY_MONEY.match(m)}
        return self.pays or ()

    def allowed(self, package, label=""):
        name = f"{package} {label}"
        if VAULTS.search(name):
            raise ValueError("Blocked: this app holds the user's passwords. Leave it alone.")
        if MONEY.search(name) or package in self.payers():
            raise ValueError("Blocked: this is a money app. Only the user uses those. Tell them what is left to do there.")
        for h in self.hidden():
            if h.replace(" ", "") in package.lower() or re.search(rf"\b{re.escape(h)}\b", label.lower()):
                raise ValueError(f"{label or package} is hidden from you: the user does not want you to see it. Leave it alone.")

    # ---- what hands.py uses ----
    def read(self):
        r = self.ask("read")
        for _ in range(30 if self.behind else 0):       # between two pages there is nothing on it for a moment
            if r["items"]:
                break
            time.sleep(0.2)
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
        return ("Phone, on its second screen: " if self.behind else "Phone: ") + name + (f", {self.page['title']}" if self.page["title"] and self.page["title"] != name else "")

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
        self.names()
        want = " ".join(name.lower().split())
        for good in (lambda n: n == want, lambda n: re.search(rf"\b{re.escape(want)}\b", n), lambda n: want in n, lambda n: difflib.SequenceMatcher(None, n, want).ratio() > 0.8):
            hits = [a for a in self.apps if good(a[0].lower())]
            if hits:
                return min(hits, key=lambda a: len(a[0]))
        raise ValueError(f"No app on the phone is called {name!r}. It has: " + ", ".join(sorted({a[0] for a in self.apps}, key=str.lower))[:1500])

    # ---- its own screen, which the user does not see ----
    def go_behind(self, on):
        """Work on a second screen of the phone, so that the user can go on using the first one. What is open there ends 5 minutes after the last use."""
        if bool(self.behind) == bool(on):
            return
        r = self.ask("screen", own=bool(on))
        self.behind, self.words, self.page = r["display"], None, {}
        self.fit(r)
        if on:
            def tidy(p=self.p):
                while self.p is p and self.behind:
                    time.sleep(15)
                    if self.p is p and self.behind and time.time() - self.used > 300:
                        with contextlib.suppress(ValueError):
                            self.go_behind(False)
            threading.Thread(target=tidy, daemon=True).start()

    def tasks(self):
        """What is open: (number, screen, app, whether it is visible)."""
        out, screen = [], 0
        for l in self.adb("shell", "cmd activity stack list").splitlines():
            m = re.search(r"displayId=(\d+)", l)
            screen = int(m[1]) if m else screen
            m = re.search(r"taskId=(\d+): ([\w.]+)/", l)
            if m:
                out.append((int(m[1]), screen, m[2], "visible=true" in l))
        return out

    def launch_app(self, package, *words):
        """Start something, on the screen that it works on. An app that is open already would come up in front of the user, so it is moved first."""
        if not package:
            package = self.taker(*words)
            if package:
                self.allowed(package)
                words = (*words, "-p", package)
        if not self.behind:
            self.shell("cmd", "activity", "start-activity", *words)
            self.words = None
            return
        tasks = self.tasks()
        for number, screen, app, visible in tasks:
            if app == package and screen == 0:
                if visible:
                    raise ValueError("The user has this app open on the phone right now. Ask whether you may use it there; then call use_phone with behind=False.")
                self.move(number)
        before = {number for number, screen, _, visible in tasks if screen == 0 and visible}
        there = lambda tasks: any(screen == self.behind and visible and app == (package or app) for _, screen, app, visible in tasks)
        for _ in range(2):
            self.shell("cmd", "activity", "start-activity", "--display", str(self.behind), *words)
            self.words = None
            calm, end, moved = 0, time.time() + 4, False
            while calm < 4 and time.time() < end:       # some hand over to another page of theirs, and that one goes where it likes: bring it back at once
                tasks = self.tasks()
                lost = [number for number, screen, app, visible in tasks if screen == 0 and visible and number not in before]
                if lost:
                    self.move(lost[0])
                    moved = True
                calm = 0 if lost else calm + there(tasks)
                time.sleep(0.12)
            if there(self.tasks()) and (not moved or self.speaks()):
                return
            for number, screen, app, visible in self.tasks():       # it went to sleep behind the user's screen: once more, from here
                if app == package and screen == 0 and not visible:
                    self.move(number)
        raise ValueError("This app does not want to open on the second screen. Call use_phone with behind=False and open it there, if the user agrees.")

    USUAL = ("com.google.android.gm", "com.google.android.calendar", "com.xiaomi.calendar", "com.android.calendar", "com.google.android.apps.messaging", "com.android.chrome")

    def taker(self, *words):
        """Which app will open this? A link can open an app as well. Where several could, phones like Xiaomi's ask first: then a usual one, else None and the phone asks."""
        first = lambda what: re.findall(r"^\s*([\w.]+)/([\w.$]+)", self.shell("cmd", "package", what, "--brief", *words), re.M)
        found = first("resolve-activity")
        if not found:
            return None
        if "Resolver" not in found[0][1] and found[0][0] != "android":
            return found[0][0]
        can = {package for package, _ in first("query-activities")}
        return next((p for p in self.USUAL if p in can), can.pop() if len(can) == 1 else None)

    def speaks(self):
        """After a move, Android sometimes no longer says what is on the page. Then it has to be opened once more, from there."""
        end = time.time() + 1.5
        while time.time() < end:
            if self.ask("read")["items"]:
                return True
            time.sleep(0.15)
        return False

    def move(self, number):
        self.adb("shell", f"cmd activity display move-stack {number} {self.behind}")

    # ---- straight to a page or a filled-in form ----
    PAGES = {"display": "DISPLAY_SETTINGS", "dark theme": "DARK_THEME_SETTINGS", "wifi": "WIFI_SETTINGS", "bluetooth": "BLUETOOTH_SETTINGS", "battery saver": "BATTERY_SAVER_SETTINGS", "sound": "SOUND_SETTINGS", "storage": "INTERNAL_STORAGE_SETTINGS",
             "location": "LOCATION_SOURCE_SETTINGS", "apps": "MANAGE_APPLICATIONS_SETTINGS", "date and time": "DATE_SETTINGS", "language": "LOCALE_SETTINGS", "airplane mode": "AIRPLANE_MODE_SETTINGS", "data usage": "DATA_USAGE_SETTINGS", "about phone": "DEVICE_INFO_SETTINGS",
             "do not disturb": "ZEN_MODE_SETTINGS", "notifications": "ALL_APPS_NOTIFICATION_SETTINGS", "all": "SETTINGS"}

    def form(self, kind, name="", number="", text="", time_=""):
        go = lambda *w: self.launch_app(None, *w)
        if kind == "settings":
            page = next((v for k, v in self.PAGES.items() if k == name.lower().strip()), None)
            if not page:
                raise ValueError("The pages are: " + ", ".join(self.PAGES))
            package = self.taker("-a", "android.settings." + page)
            if not package:
                raise ValueError("This phone has no direct way to that page. Open the settings (name \"all\") and look for it there, with the search field on top.")
            return self.launch_app(package, "-a", "android.settings." + page)       # not always the settings app: Xiaomi has the notifications elsewhere
        if kind in ("message", "call") and not number:
            raise ValueError("The number is missing. Look it up in the contacts of the phone.")
        if kind == "contact":
            return go("-a", "android.intent.action.INSERT", "-t", "vnd.android.cursor.dir/raw_contact", "--es", "name", name, "--es", "phone", number)
        if kind == "message":
            return go("-a", "android.intent.action.SENDTO", "-d", "smsto:" + re.sub(r"[^\d+]", "", number), "--es", "sms_body", text)
        if kind == "call":
            return go("-a", "android.intent.action.DIAL", "-d", "tel:" + re.sub(r"[^\d+*#]", "", number))
        if kind == "mail":
            q = urllib.parse.urlencode({"subject": name, "body": text}, quote_via=urllib.parse.quote)
            return go("-a", "android.intent.action.SENDTO", "-d", f"mailto:{number}?{q}")
        if kind == "event":
            at = int(time.mktime(time.strptime(time_, "%Y-%m-%d %H:%M")) * 1000)
            return go("-a", "android.intent.action.INSERT", "-d", "content://com.android.calendar/events", "--es", "title", name, "--es", "description", text, "--el", "beginTime", str(at), "--el", "endTime", str(at + 3600000))
        raise ValueError("kind is one of: settings, contact, message, mail, call, event.")

    # ---- what the phone has to say ----
    CODE = re.compile(r"\b(otp|code|passcode|pin|password|verification|verify)\b", re.I)

    def notifications(self):
        """The newest first: (app, title, text, minutes ago). Codes for logging in are left out, and so are money apps, password apps and hidden ones."""
        self.start()
        names = {a[1]: a[0] for a in self.names()}
        out, now = [], time.time()
        for part in self.adb("shell", "dumpsys notification --noredact").replace("\r", "").split("NotificationRecord(")[1:]:
            get = lambda pattern: (re.search(pattern, part, re.S) or [None, ""])[1].strip()
            app, extra = get(r"pkg=([\w.]+)"), get(r"extras=\{(.*?)\n\s+\}")
            if not extra or "GROUP_SUMMARY" in get(r"flags=(\S*)") or not app:
                continue
            value = lambda key: re.sub(r"\s+", " ", (re.search(rf"android\.{key}=(?:\w+) \((.*?)\)(?=\n\s+(?:android|\w+)[\w.]*=|\s*$)", extra, re.S) or [None, ""])[1]).strip()
            title, text = value("title"), value("bigText") or value("text")
            try:
                self.allowed(app, names.get(app, ""))
            except ValueError:
                continue
            if self.CODE.search(title + " " + text):
                title, text = (re.sub(r"(?<![\d.,:/-])\d(?:[ -]?\d){3,7}(?![\d.,:/-]\d|\d)", "(hidden code)", x) for x in (title, text))
            at = get(r"mCreationTimeMs=(\d+)")
            if title or text:
                out.append((names.get(app, app), title, text[:600], max(0, round((now - int(at) / 1000) / 60)) if at else None))
        return sorted(dict.fromkeys(out), key=lambda n: n[3] if n[3] is not None else 9999)

    def names(self):
        if self.apps is None:
            self.apps = self.ask("apps")["apps"]
        return self.apps

    def ring(self):
        """Loud, also when the phone is silent, until somebody taps it: a timer that is over at once."""
        if self.alive():
            with contextlib.suppress(ValueError):
                self.ask("loud")
        else:
            self.find()
        self.shell("cmd", "activity", "start-activity", "-a", "android.intent.action.SET_TIMER", "--ei", "android.intent.extra.alarm.LENGTH", "1", "--es", "android.intent.extra.alarm.MESSAGE", "Here I am", "--ez", "android.intent.extra.alarm.SKIP_UI", "true")

    def open_app(self, name):
        label, package, activity = self.find_app(name)
        self.allowed(package, label)
        self.launch_app(package, "-a", "android.intent.action.MAIN", "-c", "android.intent.category.LAUNCHER", "-f", "0x10200000", "-n", f"{package}/{activity}")
        end = time.time() + 6
        while time.time() < end:        # until it is really in front
            self.words = None
            r = self.ask("read")
            if r["app"] == package or r["asks"]:    # some first ask whether they may use this or that
                return
            time.sleep(0.15)

    def close_app(self, name):
        """Like a swipe in the list of open apps."""
        self.start()
        label, package, _ = self.find_app(name)
        self.allowed(package, label)
        mine = [number for number, _, app, _ in self.tasks() if app == package]
        if not mine:
            return f"{label} is not open on the phone."
        for number in mine:
            self.shell("cmd", "activity", "stack", "remove", str(number))
        self.words = None
        for _ in range(10):
            if not any(app == package for _, _, app, _ in self.tasks()):
                return f"{label} is closed on the phone."
            time.sleep(0.15)
        raise ValueError(f"{label} is still open. Close it by hand: press recents, then drag its picture up or to the side.")

    def open(self, url):
        self.launch_app(None, "-a", "android.intent.action.VIEW", "-d", url)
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
        """From now on over the Wi-Fi, also when Wireless debugging switches itself off. The phone then listens in the network until it restarts, but only answers computers that it knows.
        Needs USB debugging to be on. What goes over this line is not encrypted, so it is for the Wi-Fi at home."""
        self.start()
        if self.serial.endswith(":5555"):
            return "It already works without the cable."
        known = {}
        with contextlib.suppress(OSError, ValueError):
            known = json.load(open(KNOWN))
        at = re.search(r"^(\d+\.\d+\.\d+\.\d+):", known.get("last", "") if over_wifi(self.serial) else "") or re.search(r"\bsrc (\d+\.\d+\.\d+\.\d+)", self.adb("shell", "ip route get 1.1.1.1 2>/dev/null; ip route")) or re.search(r"inet (\d+\.\d+\.\d+\.\d+)", self.adb("shell", "ip -f inet addr show wlan0"))
        if not at:
            raise ValueError("The phone is not in a Wi-Fi. Ask the user to connect it to the same Wi-Fi as this laptop.")
        self.close()
        self.adb("tcpip", "5555")
        at = at[1] + ":5555"
        for _ in range(6):
            time.sleep(1)
            if "connected to" in self.adb("connect", at, seconds=8):
                json.dump({**known, "at": at}, open(KNOWN, "w"))
                return "It works without the cable now, in this Wi-Fi, until the phone is restarted. Then this has to be done once more."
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
