"""A browser window of its own, for work on web pages while the user goes on using the laptop. It never needs the mouse, the keyboard or the
window in front: Chrome or Edge is controlled through a private pipe that no other program can reach. It has its own profile, so it is
signed in nowhere until the user signs in there."""
import base64, ctypes, io, json, msvcrt, os, queue, re, shutil, subprocess, threading, time
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
PROFILE = os.path.join(HERE, "browser")
SIZE = 1280, 800
PLACES = [os.path.join(os.environ.get(p, ""), *f) for f in (("Google", "Chrome", "Application", "chrome.exe"), ("Microsoft", "Edge", "Application", "msedge.exe"),
                                                           ("BraveSoftware", "Brave-Browser", "Application", "brave.exe")) for p in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA")]
CTRL = {"alt": 1, "ctrl": 2, "win": 4, "shift": 8}
KEYS = {"enter": ("Enter", 13, "\r"), "tab": ("Tab", 9, ""), "escape": ("Escape", 27, ""), "esc": ("Escape", 27, ""), "backspace": ("Backspace", 8, ""), "delete": ("Delete", 46, ""),
        "space": (" ", 32, " "), "up": ("ArrowUp", 38, ""), "down": ("ArrowDown", 40, ""), "left": ("ArrowLeft", 37, ""), "right": ("ArrowRight", 39, ""), "home": ("Home", 36, ""),
        "end": ("End", 35, ""), "pageup": ("PageUp", 33, ""), "page up": ("PageUp", 33, ""), "pagedown": ("PageDown", 34, ""), "page down": ("PageDown", 34, "")}
# Everything on the page that can be used or read: kind, name, value, place, and whether it is inside the visible part. The elements stay in
# a list of the page, so that one of them can be clicked later.
LOOK = r"""(() => {
  const kept = [], out = [], wide = innerWidth, high = innerHeight
  const clean = s => (s || '').replace(/\s+/g, ' ').trim()
  const without = e => { const c = e.cloneNode(true); c.querySelectorAll('input,select,textarea,button,script,style').forEach(x => x.remove()); return c.textContent }
  const kinds = {A: 'Link', BUTTON: 'Button', TEXTAREA: 'Input', SELECT: 'Dropdown', SUMMARY: 'Button', H1: 'Heading', H2: 'Heading', H3: 'Heading', IMG: 'Image'}
  const roles = {button: 'Button', link: 'Link', checkbox: 'Checkbox', radio: 'Option', switch: 'Checkbox', tab: 'Tab', menuitem: 'Menu item', option: 'Item', textbox: 'Input', searchbox: 'Input', combobox: 'Input', treeitem: 'Tree item'}
  const kindOf = e => {
    const r = roles[e.getAttribute('role')]
    if (r) return r
    if (e.tagName == 'INPUT') return {checkbox: 'Checkbox', radio: 'Option', submit: 'Button', button: 'Button', reset: 'Button', image: 'Button', hidden: ''}[e.type] ?? 'Input'
    if (e.isContentEditable && !e.parentElement?.isContentEditable) return 'Input'
    return kinds[e.tagName] || (e.hasAttribute('onclick') ? 'Button' : '')
  }
  const nameOf = (e, kind) => {
    const by = (e.getAttribute('aria-labelledby') || '').split(' ').map(i => e.getRootNode().getElementById?.(i)?.innerText).join(' ')
    const own = kind == 'Input' || kind == 'Dropdown' || kind == 'Checkbox' || kind == 'Option' ? [...(e.labels || [])].map(without).join(' ') : e.innerText
    return clean(e.getAttribute('aria-label') || clean(by) || clean(own) || (e.tagName == 'INPUT' && kind == 'Button' ? e.value : '') || e.alt || e.title || e.placeholder || e.querySelector?.('img[alt]')?.alt || e.name).slice(0, 200)
  }
  const walk = (root, dx, dy) => {
    for (const e of root.querySelectorAll('*')) {
      if (out.length > 1500) return
      if (e.shadowRoot) walk(e.shadowRoot, dx, dy)
      if (e.tagName == 'IFRAME') { try { const r = e.getBoundingClientRect(); walk(e.contentDocument, dx + r.x, dy + r.y) } catch {} continue }
      let kind = kindOf(e)
      const text = !kind && [...e.childNodes].some(n => n.nodeType == 3 && clean(n.data)) && !e.closest('a,button,select,textarea,script,style,noscript,h1,h2,h3,[role=button],[role=link]')
      if (!kind && !text) continue
      const r = e.getBoundingClientRect()
      if (r.width < 3 || r.height < 3 || !e.checkVisibility?.({checkOpacity: true, checkVisibilityCSS: true})) continue
      const name = kind ? nameOf(e, kind) : clean(e.querySelector('input,select,textarea,button') ? without(e) : e.innerText).slice(0, 300)
      const secret = e.type == 'password'
      let value = secret ? '' : kind == 'Dropdown' && e.selectedOptions ? clean(e.selectedOptions[0]?.text) + ' (of: ' + [...e.options].slice(0, 30).map(o => clean(o.text)).join(' | ') + ')'
        : kind == 'Checkbox' || kind == 'Option' ? (e.checked || e.getAttribute('aria-checked') == 'true' ? 'ticked' : 'not ticked') : kind == 'Input' ? clean(e.value ?? e.innerText).slice(0, 300) : e.getAttribute('aria-selected') == 'true' ? 'selected' : ''
      if (e.disabled || e.getAttribute('aria-disabled') == 'true') value = clean(value + ' disabled')
      if (!name && !value && kind != 'Input') continue
      const box = [r.x + dx, r.y + dy, r.right + dx, r.bottom + dy].map(Math.round)
      kept.push(e)
      out.push([kind || 'Text', name, value, box, secret])
      if (kind == 'Dropdown' && e.options) for (const o of [...e.options].slice(0, 300)) { kept.push(o); out.push(['Choice', clean(o.text), '', box, false]) }
    }
  }
  walk(document, 0, 0)
  window.__seen = kept
  return {items: out, wide, high}
})()"""


def tie(process):
    """Windows closes this program as soon as ours is gone, also if ours was stopped by force. Returns what has to be kept until then."""
    k32 = ctypes.WinDLL("kernel32")
    k32.CreateJobObjectW.restype = ctypes.c_void_p
    k32.CreateJobObjectW.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    k32.SetInformationJobObject.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32]
    k32.AssignProcessToJobObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    job, limits = k32.CreateJobObjectW(None, None), (ctypes.c_uint32 * 36)()       # 144 bytes: the extended limits
    limits[4] = 0x2000                  # close everything in it with the last handle to it
    k32.SetInformationJobObject(job, 9, limits, ctypes.sizeof(limits))
    k32.AssignProcessToJobObject(job, int(process._handle))
    ctypes.WinDLL("ntdll").NtResumeProcess(ctypes.c_void_p(int(process._handle)))      # it was started asleep, so that nothing it starts gets away
    return job


mine = [0]


def own():
    """The process id of this browser, 0 before it is started."""
    return mine[0]


class Browser:
    web = exact = True

    def __init__(self):
        self.proc, self.number, self.waiting, self.lock = None, 0, {}, threading.Lock()
        self.blind = 0.0                # until when no picture can be expected
        self.tabs, self.question, self.items_at, self.secret = [], None, [], set()     # tabs: [(target, session)], the last one is used

    # ---- the pipe ----
    def alive(self):
        return self.proc is not None and self.proc.poll() is None

    def start(self):
        if self.alive():
            return
        for left in (3, 2, 1, 0):       # the one of the session before may still be closing
            try:
                return self.launch()
            except ValueError:
                if not left:
                    raise
                time.sleep(1.5)

    def launch(self):
        exe = next((p for p in PLACES if os.path.isfile(p)), None)
        if not exe:
            raise ValueError("No Chrome, Edge or Brave is installed, so there is no browser for the background.")
        its_in, self.out = os.pipe()
        self.back, its_out = os.pipe()
        handles = [msvcrt.get_osfhandle(h) for h in (its_in, its_out)]
        for h in handles:
            os.set_handle_inheritable(h, True)
        start = subprocess.STARTUPINFO(lpAttributeList={"handle_list": handles})
        start.dwFlags, start.wShowWindow = subprocess.STARTF_USESHOWWINDOW, 4       # do not become the active window
        self.proc = subprocess.Popen([exe, "--remote-debugging-pipe", f"--remote-debugging-io-pipes={handles[0]},{handles[1]}", "--user-data-dir=" + PROFILE, "--no-first-run",
                                      "--no-default-browser-check", f"--window-size={SIZE[0] + 16},{SIZE[1] + 90}", "--window-position=40,40",
                                      # its pages must go on working while other windows cover them
                                      "--disable-features=CalculateNativeWinOcclusion", "--disable-backgrounding-occluded-windows", "--disable-renderer-backgrounding", "about:blank"], startupinfo=start, creationflags=0x4)
        mine[0], self.job = self.proc.pid, tie(self.proc)
        os.close(its_in), os.close(its_out)
        self.tabs, self.question, self.waiting = [], None, {}
        threading.Thread(target=self.listen, args=(self.back,), daemon=True).start()
        self.call("Target.setDiscoverTargets", {"discover": True}, seconds=20)
        end = time.time() + 15
        while not self.tabs:
            if time.time() > end or not self.alive():
                raise ValueError("The browser for the background did not start.")
            time.sleep(0.05)

    def listen(self, back):
        rest = b""
        while True:
            try:
                data = os.read(back, 1 << 16)
            except OSError:
                data = b""
            if not data:
                break
            *whole, rest = (rest + data).split(b"\0")
            for one in whole:
                m = json.loads(one)
                if "id" in m:
                    box = self.waiting.pop(m["id"], None)
                    if box:
                        box.put(m)
                else:
                    self.happened(m.get("method"), m.get("params") or {})
        os.close(back)

    def happened(self, what, p):
        info = p.get("targetInfo") or {}
        if what == "Target.targetCreated" and info.get("type") == "page":
            threading.Thread(target=self.attach, args=(info["targetId"],), daemon=True).start()     # a page that opens a new tab: go on there
        elif what == "Target.targetDestroyed":
            self.tabs = [t for t in self.tabs if t[0] != p["targetId"]]
        elif what == "Page.javascriptDialogOpening":
            self.question = p
        elif what == "Page.javascriptDialogClosed":
            self.question = None

    def attach(self, target):
        try:
            session = self.call("Target.attachToTarget", {"targetId": target, "flatten": True})["sessionId"]
            self.call("Page.enable", session=session)
            self.call("Emulation.setDeviceMetricsOverride", {"width": SIZE[0], "height": SIZE[1], "deviceScaleFactor": 1, "mobile": False}, session)
            self.call("Emulation.setFocusEmulationEnabled", {"enabled": True}, session)     # pages think they are in front
            self.tabs.append((target, session))
        except ValueError:
            pass                        # closed again at once

    def call(self, method, params=None, session=None, seconds=10):
        box = queue.Queue()
        with self.lock:
            self.number += 1
            n = self.number
            self.waiting[n] = box
            m = {"id": n, "method": method, "params": params or {}}
            if session:
                m["sessionId"] = session
            try:
                os.write(self.out, json.dumps(m).encode() + b"\0")
            except OSError:
                raise ValueError("The browser in the background was closed.")
        end, asking = time.time() + seconds, self.question
        while True:
            try:
                answer = box.get(timeout=0.05)
                break
            except queue.Empty:
                if self.question and self.question is not asking and method.startswith(("Input.", "Runtime.")):
                    return {"result": {}}       # this very click made the page ask something: it only goes on after the answer
                if time.time() > end or not self.alive():
                    self.waiting.pop(n, None)
                    raise ValueError("The page does not answer." if self.alive() else "The browser in the background was closed.")
        if "error" in answer:
            raise ValueError("The browser refused: " + answer["error"].get("message", "")[:200])
        return answer["result"]

    def page(self, method, params=None, seconds=10):
        if not self.alive() or not self.tabs:
            raise ValueError("The browser in the background was closed. Open a website to start it again.")
        return self.call(method, params, self.tabs[-1][1], seconds)

    def js(self, code):
        if self.question:
            raise ValueError("The page asks something first. Answer it with click_on: " + " or ".join(i[1] for i in self.elements()[1:]))
        r = self.page("Runtime.evaluate", {"expression": code, "returnByValue": True, "awaitPromise": True, "userGesture": True})
        if "exceptionDetails" in r:
            raise ValueError("The page refused: " + str(r["exceptionDetails"].get("text"))[:150])
        return r["result"].get("value")

    def close(self):
        if self.alive():
            try:
                self.call("Browser.close", seconds=3)
                self.proc.wait(5)
            except (ValueError, subprocess.TimeoutExpired):
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(self.proc.pid)], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
        self.proc = None

    # ---- what the hands use, the same as in behind.py ----
    def open(self, url):
        if not re.match(r"https?://", url, re.I):
            raise ValueError("Only http and https addresses.")
        self.start()
        r = self.page("Page.navigate", {"url": url}, 25)
        if r.get("errorText"):
            raise ValueError(f"The page did not open: {r['errorText']}")
        self.loaded(12)

    enough = ""                         # the page that was good enough before everything of it had come

    def loaded(self, most=6):
        """Wait until the page has loaded, also after a click that leads to another one."""
        end, there = time.time() + most, None
        while time.time() < end and not self.question:
            try:
                state = self.js("document.readyState + ' ' + performance.timeOrigin")
                if state.startswith("complete"):
                    return
                if state.startswith("interactive"):     # the page is there. What still comes are mostly pictures and advertisements: they get a moment, once
                    there = there or time.time()
                    if state == self.enough or time.time() > there + 1.5:
                        self.enough = state
                        return
            except ValueError:
                pass                    # between two pages
            time.sleep(0.1)

    def title(self):
        if self.question:
            return "the page asks: " + self.question.get("message", "")
        return self.js("document.title + ' | ' + location.href")[:300]

    def photo(self):
        if self.question:               # the page stands still while it asks something
            return Image.new("RGB", SIZE, "white")
        if self.blind > time.time():
            return None
        try:
            return Image.open(io.BytesIO(base64.b64decode(self.page("Page.captureScreenshot", {"format": "jpeg", "quality": 80, "optimizeForSpeed": True}, 5)["data"]))).convert("RGB")
        except ValueError:
            if not self.alive():
                raise
            self.blind = time.time() + 20       # Windows draws nothing now, for example because the screen is off: the text of the page has to do
            return None

    def elements(self, everything=False):
        """[(kind, name, value, box)]. Only what can be seen now, unless `everything` on the page is wanted."""
        if self.question:
            q = self.question
            return [("Text", q.get("message", ""), "", (300, 200, 900, 300)), ("Button", "OK", "", (700, 320, 800, 360))] + (
                [("Button", "Cancel", "", (820, 320, 920, 360))] if q.get("type") != "alert" else [])
        found = self.js(LOOK)
        self.items_at = [tuple(i[:3]) + (tuple(i[3]),) for i in found["items"]]
        self.secret = {n for n, i in enumerate(found["items"]) if i[4]}
        inside = lambda b: b[2] > 0 and b[3] > 0 and b[0] < found["wide"] and b[1] < found["high"]
        return list(self.items_at) if everything else [i for i in self.items_at if inside(i[3]) and i[0] != "Choice"]

    def press(self, item):
        if self.question:
            self.page("Page.handleJavaScriptDialog", {"accept": item[1] == "OK"})
            return
        n = self.items_at.index(item)
        if item[0] == "Choice":
            self.js(f"(o => {{ const e = o.closest('select'); e.focus(); if (e.multiple) o.selected = !o.selected; else e.value = o.value, o.selected = true;"
                    f" e.dispatchEvent(new Event('input', {{bubbles: true}})); e.dispatchEvent(new Event('change', {{bubbles: true}})) }})(window.__seen[{n}])")
            return
        if item[0] == "Dropdown" and self.js(f"window.__seen[{n}].tagName == 'SELECT'"):
            self.js(f"window.__seen[{n}].focus()")      # its list would open as a window of its own, which no picture shows
            return
        self.js(f"window.__seen[{n}]?.scrollIntoViewIfNeeded?.()")
        time.sleep(0.05)
        r = self.js(f"(() => {{ const e = window.__seen[{n}]; if (!e?.isConnected) return null; const r = e.getBoundingClientRect(); let x = r.x + r.width / 2, y = r.y + r.height / 2, w = e.ownerDocument.defaultView;"
                    " while (w.frameElement) { const f = w.frameElement.getBoundingClientRect(); x += f.x; y += f.y; w = w.parent } return [x, y] })()")
        if not r:
            raise ValueError(f"{item[1]!r} is gone. Look again.")
        try:
            if self.blind < time.time():
                return self.click(*r)
        except ValueError:
            if not self.alive():
                raise
            self.blind = time.time() + 20
        self.js(f"(e => {{ e.focus(); e.click() }})(window.__seen[{n}])")       # without drawing, a page takes no mouse either

    def click(self, x, y, button="left", count=1):
        self.page("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": x, "y": y})
        for n in range(1, count + 1):
            for kind in ("mousePressed", "mouseReleased"):
                self.page("Input.dispatchMouseEvent", {"type": kind, "x": x, "y": y, "button": button, "clickCount": n}, 4)
                if self.question:
                    return

    def focus(self):
        """(kind, name, is it for a password) of the field with the cursor, or None."""
        if self.question:
            return None
        r = self.js("(() => { let e = document.activeElement; while (e?.shadowRoot?.activeElement || e?.contentDocument?.activeElement) e = e.shadowRoot?.activeElement || e.contentDocument.activeElement;"
                    " if (!e || e == document.body) return null; return [e.tagName == 'SELECT' ? 'Dropdown' : 'value' in e && e.tagName != 'BUTTON' || e.isContentEditable ? 'Input' : 'Button',"
                    " (e.getAttribute('aria-label') || e.labels?.[0]?.innerText || e.placeholder || e.name || e.innerText || '').trim().slice(0, 100), e.type == 'password'] })()")
        return tuple(r) if r else None

    def type(self, text):
        where = self.focus()
        if not where or where[0] == "Button":
            raise ValueError("Nothing was typed: no field has the cursor. Click on the field first.")
        if where[0] == "Dropdown":
            if not self.js(f"(() => {{ const e = document.activeElement, w = {json.dumps(text.strip().lower())}, o = [...e.options].find(o => o.text.trim().toLowerCase() == w) || [...e.options].find(o => o.text.toLowerCase().includes(w));"
                           " if (!o) return false; e.value = o.value; e.dispatchEvent(new Event('input', {bubbles: true})); e.dispatchEvent(new Event('change', {bubbles: true})); return true })()"):
                raise ValueError("This list has no such choice.")
            return
        self.page("Input.insertText", {"text": text})

    def keys(self, keys):
        if self.question:
            raise ValueError("The page asks something. Answer it with click_on.")
        keys = [k.lower() for k in keys]
        held, last = sum(CTRL.get(k, 0) for k in keys[:-1]), keys[-1]
        if last not in KEYS and len(last) != 1:
            raise ValueError(f"The key {last!r} does not work here.")
        name, code, text = KEYS.get(last) or (last, ord(last.upper()), last)
        if held & 7:
            text = ""
        p = {"key": name, "code": name if len(name) > 1 else "Key" + name.upper() if name.isalpha() else "", "windowsVirtualKeyCode": code, "modifiers": held}
        if held == 2 and last == "a":
            p["commands"] = ["selectAll"]
        self.page("Input.dispatchKeyEvent", {"type": "keyDown" if text else "rawKeyDown", "text": text, **p}, 4)
        if not self.question:
            self.page("Input.dispatchKeyEvent", {"type": "keyUp", **p})

    def scroll(self, x, y, direction, amount):
        by = 100 * max(1, min(int(amount), 30)) * (1 if direction in ("down", "right") else -1)
        sideways = direction in ("left", "right")
        self.page("Input.dispatchMouseEvent", {"type": "mouseWheel", "x": x, "y": y, "deltaX": by if sideways else 0, "deltaY": 0 if sideways else by})

    def drag(self, x, y, x2, y2):
        self.page("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": x, "y": y})
        self.page("Input.dispatchMouseEvent", {"type": "mousePressed", "x": x, "y": y, "button": "left", "clickCount": 1})
        for k in range(1, 9):
            self.page("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": x + (x2 - x) * k / 8, "y": y + (y2 - y) * k / 8, "button": "left"})
        self.page("Input.dispatchMouseEvent", {"type": "mouseReleased", "x": x2, "y": y2, "button": "left", "clickCount": 1})

    def back_one(self):
        """The tab before this one, if a page opened a new one."""
        if len(self.tabs) > 1:
            self.call("Target.closeTarget", {"targetId": self.tabs[-1][0]})
