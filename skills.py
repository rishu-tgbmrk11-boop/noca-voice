"""What the assistant can do without the mouse: files, reminders, memory, sound and power, and reading a window's own text.
Faster and more exact than clicking. hands.py offers these to Claude; app.py uses some of them directly."""
import ctypes, datetime, difflib, html, json, os, re, subprocess, sys, threading, time, uuid, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
REMINDERS, MEMORY, PLAN = os.path.join(HERE, "reminders"), os.path.join(HERE, "memory.txt"), os.path.join(HERE, "task.json")
SHORTCUTS, SHOW, ROUTINES = os.path.join(HERE, "shortcuts.json"), os.path.join(HERE, "show.json"), os.path.join(HERE, "routines.json")
WIDTH = int(os.environ.get("NOCA_VOICE_WIDTH", 896))      # how wide the pictures for the AI are
# The actions that answer with a picture. If a message holds several, only the last one of these sends it.
WITH_PICTURE = {"look", "wait", "click", "type_text", "press_keys", "scroll", "drag", "click_on", "do_steps", "open_app", "open_file", "open_website", "work_behind", "use_phone", "phone_do"}
HIDE = subprocess.CREATE_NO_WINDOW


# ---- files ----
def launch(what, seconds=8):
    """Let Windows open something. If Windows shows a message of its own, such as "the program is missing",
    its call only returns when somebody closes that message. So never wait for it for long."""
    done, wrong = threading.Event(), []

    def go():
        ctypes.windll.ole32.CoInitializeEx(None, 2)
        try:
            os.startfile(what)
        except OSError as e:
            wrong.append(e)
        done.set()
        time.sleep(10)                  # Windows may still need this thread for a moment
    threading.Thread(target=go, daemon=True).start()
    if not done.wait(seconds):
        raise ValueError("Windows does not open it. It probably shows a message about it: look at the screen. Do not try the same again.")
    if wrong:
        raise ValueError(f"Windows could not open it: {wrong[0].strerror or wrong[0]}. Do not try the same again.")


def folder(number, fallback):
    """A folder such as the Desktop, also when OneDrive has moved it."""
    buf = ctypes.create_unicode_buffer(260)
    ok = ctypes.windll.shell32.SHGetFolderPathW(None, number, None, 0, buf) == 0 and buf.value
    return buf.value if ok else os.path.join(os.path.expanduser("~"), fallback)


FOLDERS = {"desktop": folder(0x10, "Desktop"), "documents": folder(5, "Documents"), "downloads": os.path.join(os.path.expanduser("~"), "Downloads"),
           "pictures": folder(0x27, "Pictures"), "videos": folder(0xE, "Videos"), "music": folder(0xD, "Music")}
TEXT = {".txt", ".md", ".csv", ".log", ".json", ".html", ".xml", ".py", ".js", ".ts", ".css", ".java", ".c", ".cpp", ".ini", ".yaml", ".yml", ".srt", ".docx"}
MAY_SAVE = {".txt", ".md", ".csv", ".html"}
made = set()                            # files saved by save_file
# Opening a file must never start a program, so only these kinds are opened.
MAY_OPEN = {".txt", ".md", ".csv", ".log", ".json", ".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".odt", ".rtf", ".jpg", ".jpeg", ".png", ".gif",
            ".webp", ".bmp", ".heic", ".svg", ".mp3", ".wav", ".m4a", ".flac", ".ogg", ".mp4", ".mkv", ".mov", ".avi", ".webm", ".zip", ".psd", ".blend"}
SECRET = re.compile(r"(^|[\\/])\.[^\\/]+|passw|secret|credential|token|id_rsa|private.?key|recovery.?code|seed.?phrase|\.(env|pem|key|pfx|p12|kdbx)$", re.I)


def allowed(path):
    """The full path, if it is inside the user's own folders and does not look like a secret."""
    full = os.path.realpath(os.path.expandvars(os.path.expanduser(path)))
    for base in FOLDERS.values():
        base = os.path.realpath(base)
        if full.lower() == base.lower() or full.lower().startswith(base.lower() + os.sep):
            if SECRET.search(full[len(base):]):
                raise ValueError("That looks like a password or key file, so it is off limits. Tell the user.")
            return full
    raise ValueError("Only files in Desktop, Documents, Downloads, Pictures, Videos and Music can be used.")


def find_files(words="", where="", seconds=4):
    """Newest first: (path, when changed, bytes)."""
    want = re.findall(r"[^\W_]+", words.lower())
    bases = [FOLDERS[where.lower()]] if where.lower() in FOLDERS else list(FOLDERS.values())
    end, found, seen = time.time() + seconds, [], set()
    for base in bases:
        for root, dirs, names in os.walk(base):
            dirs[:] = [d for d in dirs if not d.startswith(".") and d.lower() not in ("node_modules", "site-packages", "__pycache__", "venv")]
            if time.time() > end:
                break
            if os.path.realpath(root).lower() in seen:
                dirs[:] = []
                continue
            seen.add(os.path.realpath(root).lower())
            for n in names:
                low = n.lower()
                if n.startswith((".", "~$")) or low == "desktop.ini" or not all(w in low or w in root[len(base):].lower() for w in want):
                    continue
                path = os.path.join(root, n)
                try:
                    if not SECRET.search(path[len(base):]):
                        s = os.stat(path)
                        found.append((path, s.st_mtime, s.st_size))
                except OSError:
                    pass
    return sorted(found, key=lambda f: -f[1])


def read_file(path, most=20000):
    path = allowed(path)
    kind = os.path.splitext(path)[1].lower()
    if kind not in TEXT:
        raise ValueError(f"Cannot read {kind or 'this kind of'} files as text. Open it instead.")
    if kind == ".docx":
        with zipfile.ZipFile(path) as z:
            info = z.getinfo("word/document.xml")
            if info.file_size > 20_000_000:
                raise ValueError("That document is too large.")
            xml = z.read(info).decode("utf-8", "replace")
        text = html.unescape(re.sub(r"<[^>]+>", "", re.sub(r"</w:p>|<w:br/>", "\n", xml)))
    else:
        with open(path, "rb") as f:
            raw = f.read(4 * most + 4)
        text = raw.decode("utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig", "replace").replace("\r\n", "\n")
    return text[:most] + ("\n[The file goes on.]" if len(text) > most else "")


def save_file(name, text, where="documents"):
    """Always a new file: nothing is ever replaced."""
    if where.lower() not in FOLDERS:
        raise ValueError("where must be one of: " + ", ".join(FOLDERS))
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", name).strip(" .")[:100] or "Note"
    stem, kind = os.path.splitext(name)
    if kind.lower() not in MAY_SAVE:
        stem, kind = (name, ".txt")
    base = FOLDERS[where.lower()]
    for n in range(1, 1000):
        path = allowed(os.path.join(base, stem + (f" ({n})" if n > 1 else "") + kind))
        try:
            with open(path, "x", encoding="utf-8-sig" if kind.lower() == ".csv" else "utf-8", newline="\r\n") as f:
                f.write(text)
            made.add(path)
            return path
        except FileExistsError:
            continue
    raise ValueError("Too many files with that name.")


def open_file(path):
    path = allowed(path)
    if os.path.isdir(path):
        launch(path)
    elif os.path.splitext(path)[1].lower() not in MAY_OPEN and path not in made:
        raise ValueError("Opening that kind of file could start a program, so it is off limits. Tell the user.")
    elif not os.path.exists(path):
        raise ValueError("There is no such file. Use find_files.")
    else:
        launch(path)
    return path


# ---- reminders: one small file each, so the app and the hands never write the same file ----
def when(minutes=None, at=""):
    now = datetime.datetime.now()
    if at:
        m = re.fullmatch(r"\s*(?:(\d{4}-\d\d-\d\d)[ T])?(\d{1,2}):(\d\d)\s*", at)
        if not m or int(m[2]) > 23 or int(m[3]) > 59:
            raise ValueError('at must look like "17:30" or "2026-12-31 09:00".')
        t = now.replace(hour=int(m[2]), minute=int(m[3]), second=0, microsecond=0)
        if m[1]:
            t = datetime.datetime.combine(datetime.date.fromisoformat(m[1]), t.time())
        elif t <= now:
            t += datetime.timedelta(days=1)
    elif minutes is not None and minutes > 0:
        t = now + datetime.timedelta(minutes=minutes)
    else:
        raise ValueError("Give minutes or at.")
    if t <= now or t > now + datetime.timedelta(days=366):
        raise ValueError("That time is in the past or more than a year away.")
    return t


def remind(text, minutes=None, at="", do=False):
    t = when(minutes, at)
    os.makedirs(REMINDERS, exist_ok=True)
    if len(os.listdir(REMINDERS)) >= 100:
        raise ValueError("There are already 100 reminders.")
    path = os.path.join(REMINDERS, uuid.uuid4().hex)
    with open(path + ".new", "w", encoding="utf-8") as f:
        json.dump({"time": t.timestamp(), "text": text[:500], "do": bool(do)}, f, ensure_ascii=False)
    os.replace(path + ".new", path + ".json")
    return t


def reminders():
    """All that are waiting, soonest first: (path, {"time", "text", "do"})."""
    out = []
    for n in os.listdir(REMINDERS) if os.path.isdir(REMINDERS) else []:
        if n.endswith(".json"):
            try:
                with open(os.path.join(REMINDERS, n), encoding="utf-8") as f:
                    r = json.load(f)
                out.append((os.path.join(REMINDERS, n), {"time": float(r["time"]), "text": str(r["text"]), "do": bool(r["do"])}))
            except (OSError, ValueError, KeyError, TypeError):
                pass
    return sorted(out, key=lambda r: r[1]["time"])


def cancel(words=""):
    """Remove the reminders that contain these words, or all of them if none are given."""
    gone = [(p, r) for p, r in reminders() if words.lower() in r["text"].lower()]
    for p, _ in gone:
        os.remove(p)
    return [r["text"] for _, r in gone]


# ---- the plan of a long task, so that it survives an interruption ----
def save_plan(parts, done, remember=""):
    parts = [" ".join(str(p).split())[:120] for p in parts][:20]
    if not parts:
        raise ValueError("Give the parts of the task.")
    p = {"time": time.time(), "parts": parts, "done": max(0, min(int(done), len(parts))), "remember": str(remember)[:2000]}
    with open(PLAN + ".new", "w", encoding="utf-8") as f:
        json.dump(p, f, ensure_ascii=False)
    os.replace(PLAN + ".new", PLAN)
    return p


def plan_text(newer_than):
    """The plan as Claude should read it, if it was written in the last so many seconds."""
    try:
        with open(PLAN, encoding="utf-8") as f:
            p = json.load(f)
        if time.time() - p["time"] > newer_than:
            return ""
        return (f"Your own plan from {time.strftime('%H:%M', time.localtime(p['time']))}, if it belongs to this task:\n"
                + "".join(f"{'[done]' if i < p['done'] else '[open]'} {part}\n" for i, part in enumerate(p["parts"]))
                + (f"Your notes: {p['remember']}\n" if p["remember"] else ""))
    except (OSError, ValueError, KeyError, TypeError):
        return ""


# ---- what Claude never gets to see ----
VAULTS = {"1password.exe", "bitwarden.exe", "keepass.exe", "keepassxc.exe", "dashlane.exe", "lastpass.exe", "protonpass.exe", "nordpass.exe", "enpass.exe", "roboform.exe",
          "credentialuibroker.exe"}     # password managers, and the box in which Windows itself asks for a password
HIDDEN = os.path.join(HERE, "hidden.txt")       # further apps the user does not want to be seen, one per line
programs = {}                           # process id: name of the program


def program(hwnd):
    k32, pid = ctypes.windll.kernel32, ctypes.c_ulong()
    ctypes.windll.user32.GetWindowThreadProcessId(ctypes.c_void_p(hwnd), ctypes.byref(pid))
    if pid.value not in programs:
        if len(programs) > 500:         # numbers are used again
            programs.clear()
        buf, n = ctypes.create_unicode_buffer(1024), ctypes.c_ulong(1024)
        opening = k32.OpenProcess
        opening.restype = ctypes.c_void_p
        h = ctypes.c_void_p(opening(0x1000, False, pid.value))
        if h.value:
            k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n))
            k32.CloseHandle(h)
        programs[pid.value] = os.path.basename(buf.value).lower()
    return programs[pid.value]


def hidden():
    try:
        with open(HIDDEN, encoding="utf-8") as f:
            return [l.strip().lower() for l in f if l.strip()]
    except OSError:
        return []


def hide(app, on=True):
    app = " ".join(app.lower().split())
    if len(app) < 3:
        raise ValueError("Give the name of the app.")
    apps = [a for a in hidden() if a != app] + ([app] if on else [])
    with open(HIDDEN, "w", encoding="utf-8") as f:
        f.write("".join(a + "\n" for a in apps))


def private(hwnd, apps=None):
    """Is this a window that Claude must not see, read or use?"""
    exe, apps = program(hwnd), hidden() if apps is None else apps
    if exe in VAULTS:
        return True
    if not apps:
        return False
    title = ctypes.create_unicode_buffer(300)
    ctypes.windll.user32.GetWindowTextW(ctypes.c_void_p(hwnd), title, 300)
    return any(a.replace(" ", "") in exe.removesuffix(".exe").replace(" ", "") or re.search(rf"\b{re.escape(a)}\b", title.value.lower()) for a in apps)


def cover(im):
    """Paint the visible parts of those windows black, before the picture goes anywhere."""
    from ctypes import wintypes
    u32, apps, windows = ctypes.windll.user32, hidden(), []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def each(h, _):
        if u32.IsWindowVisible(ctypes.c_void_p(h)) and not u32.IsIconic(ctypes.c_void_p(h)):
            gone, r = ctypes.c_ulong(), wintypes.RECT()
            ctypes.windll.dwmapi.DwmGetWindowAttribute(ctypes.c_void_p(h), 14, ctypes.byref(gone), 4)
            # the real edge, without the shadow around it
            if not gone.value and ctypes.windll.dwmapi.DwmGetWindowAttribute(ctypes.c_void_p(h), 9, ctypes.byref(r), 16) == 0 and r.right > r.left:
                windows.append((private(h, apps), (r.left, r.top, r.right, r.bottom), u32.GetWindowLongW(ctypes.c_void_p(h), -20) & 0x80020))
        return True
    u32.EnumWindows(each, 0)
    if not any(w[0] for w in windows):
        return im
    from PIL import Image, ImageDraw
    mask = Image.new("L", im.size)
    draw = ImageDraw.Draw(mask)
    for secret, box, glass in reversed(windows):        # from the back to the front
        if secret or not glass:         # one can often see through the others
            draw.rectangle((box[0], box[1], box[2] - 1, box[3] - 1), fill=255 if secret else 0)
    im = im.convert("RGB")
    im.paste((0, 0, 0), (0, 0, *im.size), mask)
    return im


# ---- the user's own commands: "when I say good morning, open my mail" ----
def plain(text):
    return " ".join(re.findall(r"[^\W_]+(?:'[^\W_]+)?", text.lower()))


def shortcuts():
    try:
        with open(SHORTCUTS, encoding="utf-8") as f:
            return {str(k): str(v) for k, v in json.load(f).items()}
    except (OSError, ValueError, AttributeError):
        return {}


def save_shortcut(say, do=""):
    """Without `do` it is forgotten."""
    key, all_ = plain(say), shortcuts()
    if not key or len(key) > 80:
        raise ValueError("Give a short phrase.")
    if key in ("stop", "cancel", "yes", "no", "sleep", "go to sleep", "wake up", "listen", "jarvis"):
        raise ValueError("That phrase already has a meaning. Ask for another one.")
    if do:
        if plain(do) == key or plain(do) in all_:
            raise ValueError("A shortcut cannot call itself or another one.")
        all_[key] = do[:500]
    elif all_.pop(key, None) is None:
        raise ValueError("There is no such shortcut. These exist: " + "; ".join(all_))
    with open(SHORTCUTS, "w", encoding="utf-8") as f:
        json.dump(all_, f, ensure_ascii=False, indent=1)


# ---- tasks that are done again step by step, without the AI ----
def routines():
    try:
        with open(ROUTINES, encoding="utf-8") as f:
            return {str(k): v for k, v in json.load(f).items() if isinstance(v, dict) and isinstance(v.get("steps"), list) and v.get("do")}
    except (OSError, ValueError, AttributeError):
        return {}


def save_routine(say, do="", steps=()):
    """Without steps it is forgotten."""
    key, all_ = plain(say), routines()
    if steps:
        if not key or len(key) > 80 or key in ("stop", "cancel", "yes", "no", "sleep", "go to sleep", "wake up", "listen", "jarvis"):
            raise ValueError("Give another short phrase.")
        all_[key] = {"do": do[:500], "steps": list(steps)}
    elif all_.pop(key, None) is None:
        return False
    with open(ROUTINES, "w", encoding="utf-8") as f:
        json.dump(all_, f, ensure_ascii=False, indent=1)
    return True


# ---- pointing at something on the screen: the app draws it ----
def show_where(left, top, right, bottom, label):
    with open(SHOW + ".new", "w", encoding="utf-8") as f:
        json.dump({"time": time.time(), "box": [int(left), int(top), int(right), int(bottom)], "label": label[:120]}, f, ensure_ascii=False)
    os.replace(SHOW + ".new", SHOW)


# ---- memory: only what the user asked it to remember ----
def memory():
    try:
        with open(MEMORY, encoding="utf-8") as f:
            return [l.strip() for l in f if l.strip()]
    except OSError:
        return []


def remember(fact):
    fact = " ".join(fact.split())[:300]
    if re.search(r"passw|\botp\b|\bpin\b|\bcvv\b|secret|(?:\d[ -]?){12,}", fact, re.I):
        raise ValueError("Never store passwords, codes, card or ID numbers. Tell the user.")
    facts = [f for f in memory() if f.lower() != fact.lower()] + [fact]
    if len(facts) > 100:
        raise ValueError("The memory is full (100 facts). Ask the user what to forget.")
    with open(MEMORY, "w", encoding="utf-8") as f:
        f.write("\n".join(facts) + "\n")


def forget(words):
    facts = memory()
    keep = [f for f in facts if words.lower() not in f.lower()] if words.strip() else facts
    with open(MEMORY, "w", encoding="utf-8") as f:
        f.write("\n".join(keep) + "\n" if keep else "")
    return [f for f in facts if f not in keep]


# ---- sound, screen and power ----
KEYS = {"play or pause": 0xB3, "next track": 0xB0, "previous track": 0xB1, "mute or unmute": 0xAD, "volume down": 0xAE, "volume up": 0xAF}


def press(code, times=1):
    for _ in range(times):
        for up in (0, 2):
            ctypes.windll.user32.keybd_event(code, 0, up, 0)
        time.sleep(0.01)


def powershell(command):
    r = subprocess.run(["powershell", "-NoProfile", "-Command", command], capture_output=True, text=True, creationflags=HIDE, timeout=15, stdin=subprocess.DEVNULL)
    if r.returncode:
        raise ValueError("Windows refused: " + (r.stderr or r.stdout).strip()[:200])
    return r.stdout.strip()


def volume(percent):
    """Windows moves the volume by 2 with every key press: all the way down, then up to where it should be."""
    percent = max(0, min(100, int(percent)))
    press(KEYS["volume down"], 50)
    press(KEYS["volume up"], round(percent / 2))
    return f"The volume is {round(percent / 2) * 2} percent."


def brightness(percent):
    percent = max(5, min(100, int(percent)))
    powershell(f"$m=Get-CimInstance -Namespace root/wmi -ClassName WmiMonitorBrightnessMethods -ErrorAction Stop; Invoke-CimMethod -InputObject $m -MethodName WmiSetBrightness -Arguments @{{Timeout=[uint32]1;Brightness=[byte]{percent}}} -ErrorAction Stop | Out-Null")
    return f"The brightness is {percent} percent."


class Power(ctypes.Structure):
    _fields_ = [("plugged", ctypes.c_byte), ("flag", ctypes.c_byte), ("percent", ctypes.c_ubyte), ("saver", ctypes.c_byte), ("left", ctypes.c_ulong), ("full", ctypes.c_ulong)]


def battery():
    p = Power()
    ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(p))
    return "This computer has no battery." if p.percent > 100 else f"The battery is at {p.percent} percent, {'charging' if p.plugged == 1 and p.percent < 100 else 'plugged in' if p.plugged == 1 else 'not plugged in'}."


def spoken_time(t=None):
    t = t or datetime.datetime.now()
    return f"{t.hour % 12 or 12}:{t.minute:02d} {'AM' if t.hour < 12 else 'PM'}"


# ---- a window's own list of buttons and texts ----
KINDS = {50000: "Button", 50002: "Checkbox", 50003: "Dropdown", 50004: "Input", 50005: "Link", 50006: "Image", 50007: "Item", 50011: "Menu item", 50013: "Option",
         50019: "Tab", 50020: "Text", 50024: "Tree item", 50029: "Row", 50030: "Document", 50031: "Split button", 50035: "Heading"}


def wake_pages(hwnd):
    """Browsers and apps made with web pages list their buttons only after somebody has asked for them."""
    from comtypes import GUID
    u32, pages = ctypes.windll.user32, []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def each(h, _):
        name = ctypes.create_unicode_buffer(64)
        u32.GetClassNameW(ctypes.c_void_p(h), name, 64)
        if name.value == "Chrome_RenderWidgetHostHWND" and h not in awake:
            pages.append(h)
        return True
    u32.EnumChildWindows(ctypes.c_void_p(hwnd), each, None)
    for h in pages:
        awake.add(h)
        try:
            ctypes.oledll.oleacc.AccessibleObjectFromWindow(ctypes.c_void_p(h), 0xFFFFFFFC, ctypes.byref(GUID("{618736E0-3C3D-11CF-810C-00AA00389B71}")), ctypes.byref(ctypes.c_void_p()))
        except OSError:
            pass
    return bool(pages)


awake = set()


def ask_windows(job, seconds):
    """Run job(uia, U, out) in a thread of its own, because some apps never answer. Returns out, errors, and whether it still waits."""
    out, error = [], []

    def work():
        try:
            import comtypes, comtypes.client
            comtypes.CoInitializeEx(0)
            comtypes.client.GetModule("UIAutomationCore.dll")
            from comtypes.gen import UIAutomationClient as U
            job(comtypes.client.CreateObject("{ff48dba4-60ef-4201-aa87-54103eef594e}", interface=U.IUIAutomation), U, out)
        except Exception as e:
            error.append(e)
    t = threading.Thread(target=work, daemon=True)
    t.start()
    t.join(seconds)
    return out, error, t.is_alive()


FACTS = (30001, 30003, 30005, 30019, 30045, 30010, 30086, 30079)    # place, kind, name, password, value, enabled, ticked, chosen


def describe(e):
    """(kind, name, value, (left, top, right, bottom)) of one element, or None if it is nothing to read or use."""
    kind, r = KINDS.get(e.CachedControlType), e.CachedBoundingRectangle
    if not kind or r.right - r.left < 3 or r.bottom - r.top < 3:
        return None
    name = " ".join((e.CachedName or "").split())
    value = "" if e.GetCachedPropertyValue(30019) else " ".join(str(e.GetCachedPropertyValue(30045) or "").split())
    if kind in ("Checkbox", "Button") and e.GetCachedPropertyValue(30086) in (0, 1) and (kind == "Checkbox" or e.GetCachedPropertyValue(30086)):
        value = "ticked" if e.GetCachedPropertyValue(30086) else "not ticked"
    if kind in ("Option", "Tab", "Item") and e.GetCachedPropertyValue(30079) is True:
        value = "selected"
    if not e.GetCachedPropertyValue(30010) and kind not in ("Text", "Image"):
        value = (value + " disabled").strip()
    if kind in ("Link", "Document"):
        value = ""                      # a long web address
    return (kind, name, value if value != name else "", (r.left, r.top, r.right, r.bottom)) if name or value else None


def facts(uia):
    ask = uia.CreateCacheRequest()
    for p in FACTS:
        ask.AddProperty(p)
    return ask


def named(uia, U, hwnd, seconds):
    """(live element, kind, name, value, box) of what is visible in the window."""
    if wake_pages(hwnd):
        time.sleep(min(0.4, seconds / 3))
    visible = uia.CreateAndCondition(uia.CreatePropertyCondition(30022, False), uia.CreatePropertyCondition(30016, True))
    found = uia.ElementFromHandle(hwnd).FindAllBuildCache(4, visible, facts(uia))
    for i in range(min(found.Length, 3000)):
        e = found.GetElement(i)
        what = describe(e)
        if what:
            yield (e, *what)


def elements(hwnd, seconds=5):
    """[(kind, name, value, (left, top, right, bottom))] of what is visible in the window, in screen pixels."""
    out, error, busy = ask_windows(lambda uia, U, out: out.extend(i[1:] for i in named(uia, U, hwnd, seconds)), seconds)
    if busy or (error and not out):
        raise ValueError("This window does not give its text. Use the picture instead.")
    return list(dict.fromkeys(out))


CLICKABLE = {"Choice", "Button", "Checkbox", "Dropdown", "Input", "Link", "Item", "Menu item", "Option", "Tab", "Tree item", "Split button"}


def under(x, y, seconds=0.5):
    """What can be clicked at this place of the screen, as (kind, name), or None."""
    def work(uia, U, out):
        ask, walk = facts(uia), uia.ControlViewWalker
        e = uia.ElementFromPointBuildCache(U.tagPOINT(int(x), int(y)), ask)
        for _ in range(4):              # often it is the text or picture on a button
            what = describe(e) if e else None
            if what and what[0] in CLICKABLE:
                out.append(what[:2])
                return
            e = walk.GetParentElementBuildCache(e, ask) if e else None
    out, _, _ = ask_windows(work, seconds)
    return out[0] if out else None


def typing_into(seconds=0.5):
    """(kind, name, is it for a password) of the field with the cursor, or None."""
    def work(uia, U, out):
        e = uia.GetFocusedElementBuildCache(facts(uia))
        out.append((KINDS.get(e.CachedControlType, ""), " ".join((e.CachedName or "").split()), bool(e.GetCachedPropertyValue(30019))))
    out, _, _ = ask_windows(work, seconds)
    return out[0] if out else None


def matching(items, name):
    """The elements with this name: exact ones, else those that contain it, else those that are nearly the same."""
    want = " ".join(name.lower().split())
    for good in (lambda n: n == want, lambda n: want in n, lambda n: difflib.SequenceMatcher(None, n, want).ratio() > 0.85):
        hits = [i for i in items if want and i[1] and good(i[1].lower())]
        if hits:
            can_click = [i for i in hits if i[0] not in ("Text", "Document", "Image", "Heading")]
            return can_click or hits
    return []


# ---- things to say that need no AI ----
NUMBERS = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split())}
NUMBERS.update({"a": 1, "an": 1, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "ninety": 90, "half an": 0.5})


def number(word):
    return float(word) if re.fullmatch(r"\d+(\.\d+)?", word) else NUMBERS.get(word)


def clipboard(words=None):
    """What was copied on this laptop, or put something there."""
    run = lambda c, **k: subprocess.run(["powershell", "-NoProfile", "-Command", "[Console]::InputEncoding=[Console]::OutputEncoding=[Text.Encoding]::UTF8;" + c], capture_output=True, timeout=15, creationflags=0x08000000, **k)
    if words is None:
        return run("Get-Clipboard -Raw").stdout.decode("utf-8", "replace").rstrip("\r\n")
    run("Set-Clipboard -Value ([Console]::In.ReadToEnd())", input=words.encode())


mirror = [None]


def show_phone():
    """The phone live in a window of its own, for the user."""
    import phone
    if mirror[0] and mirror[0].poll() is None:
        return "The window with the phone is open already."
    phone.Phone().find()                # says what is missing
    exe = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    mirror[0] = subprocess.Popen([exe if os.path.exists(exe) else sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "mirror.py")], creationflags=0x08000000)
    return "Here is your phone."


def quick(text):
    """Do a plain everyday command at once. Returns what to say, or None if Claude should handle it."""
    t = re.sub(r"[^\w\s.%:']", " ", text.lower())
    t = " ".join(re.sub(r"\b(please|bro|bhai|can you|could you|just|now|for me)\b", " ", t).split()).strip(" .")
    if re.fullmatch(r"(what time is it|what is the time|what's the time|tell me the time|time)", t):
        return f"It's {spoken_time()}."
    if re.fullmatch(r"(what is|what's) (the date|today's date|the date today)|what (day|date) is it( today)?", t):
        return f"It's {datetime.date.today():%A, %d %B}."
    if re.fullmatch(r"(how much|what is|what's|check)?( the| my)? ?battery( level| percentage| left| is left| status| do i have)*", t):
        return battery()
    m = re.fullmatch(r"(?:set |turn |put |make )?(?:the )?volume (?:to |at )?(\d{1,3}) ?(?:%|percent)?", t)
    if m and int(m[1]) <= 100:
        return volume(m[1])
    if re.fullmatch(r"(turn up the volume|turn the volume up|volume up|increase the volume|louder|make it louder)", t):
        press(KEYS["volume up"], 5)
        return "Louder."
    if re.fullmatch(r"(turn down the volume|turn the volume down|volume down|decrease the volume|lower the volume|quieter|make it quieter)", t):
        press(KEYS["volume down"], 5)
        return "Quieter."
    if re.fullmatch(r"(pause|resume|pause the (music|song|video)|resume the (music|song|video)|pause (music|video))", t):
        press(KEYS["play or pause"])
        return "Okay."
    if re.fullmatch(r"(next song|next track|skip this song|skip the song|play the next song)", t):
        press(KEYS["next track"])
        return "Next one."
    if re.fullmatch(r"(show|mirror|open)( me)? my phone( screen| here| live| on the (laptop|screen))*|show( me)? the screen of my phone", t) or re.fullmatch(r"(find|ring|call) my phone|where( is|'s) my phone|make my phone ring|let my phone ring", t):
        import phone
        try:
            if t.startswith(("show", "mirror", "open")):
                return show_phone()
            phone.Phone().ring()
            return "It is ringing."
        except ValueError:
            return None                 # it is not connected: then Claude helps
    m = re.fullmatch(r"(?:what is |what's |whats |how much is |calculate |work out )?(-?[\d.]+) ?(plus|and|minus|times|x|into|multiplied by|divided by|by|over|percent of|% of|% ?of) ?(-?[\d.]+)(?: is what)?", t)
    if m:
        try:
            a, b, how = float(m[1]), float(m[3]), m[2]
            if b == 0 and how in ("divided by", "by", "over"):
                return "Nothing can be divided by zero."
            r = a + b if how in ("plus", "and") else a - b if how == "minus" else a / b if how in ("divided by", "by", "over") else a * b / 100 if "of" in how else a * b
            return f"That is {round(r, 4):,.4f}".rstrip("0").rstrip(".") + "."
        except ValueError:
            return None
    m = re.fullmatch(r"(?:set |start )?(?:a |the )?timer (?:for |of )?(half an|[\w.]+) (second|minute|hour)s?|(?:set |start )?(?:a )?([\w.]+) (second|minute|hour) timer", t)
    if m:
        n, unit = number(m[1] or m[3]), m[2] or m[4]
        if n and n > 0:
            remind("Your timer is done.", minutes=n * {"second": 1 / 60, "minute": 1, "hour": 60}[unit])
            return f"Timer set for {n:g} {unit}{'' if n == 1 else 's'}." if n != 0.5 else f"Timer set for half {'an' if unit == 'hour' else 'a'} {unit}."
    return None
