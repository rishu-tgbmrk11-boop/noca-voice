"""Works in a window that stays behind the others, so the user keeps the mouse, the keyboard and the window in front.
Buttons are pressed and fields are filled the way screen readers do it (Windows UI Automation), and the window is photographed by itself."""
import collections, ctypes, threading, time
from ctypes import wintypes
import numpy as np
from PIL import Image
import browser, skills

u32, g32 = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32")
P = ctypes.c_void_p
for f, gives, takes in ((u32.GetForegroundWindow, P, []), (u32.GetLastActivePopup, P, [P]), (u32.GetWindowDC, P, [P]), (u32.ReleaseDC, ctypes.c_int, [P, P]),
                        (u32.PrintWindow, wintypes.BOOL, [P, P, wintypes.UINT]), (u32.GetWindowRect, wintypes.BOOL, [P, ctypes.POINTER(wintypes.RECT)]),
                        (u32.PostMessageW, wintypes.BOOL, [P, wintypes.UINT, ctypes.c_size_t, ctypes.c_ssize_t]), (u32.IsWindow, wintypes.BOOL, [P]),
                        (u32.IsWindowVisible, wintypes.BOOL, [P]), (u32.IsIconic, wintypes.BOOL, [P]), (u32.ShowWindow, wintypes.BOOL, [P, ctypes.c_int]),
                        (u32.SetWindowPos, wintypes.BOOL, [P, P, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]),
                        (u32.GetClassNameW, ctypes.c_int, [P, wintypes.LPWSTR, ctypes.c_int]), (u32.GetParent, P, [P]), (u32.GetDlgCtrlID, ctypes.c_int, [P]),
                        (u32.GetWindowThreadProcessId, wintypes.DWORD, [P, P]), (u32.MapVirtualKeyW, wintypes.UINT, [wintypes.UINT, wintypes.UINT]), (u32.SetForegroundWindow, wintypes.BOOL, [P]),
                        (u32.GetDpiForWindow, wintypes.UINT, [P]), (u32.PeekMessageW, wintypes.BOOL, [P, P, wintypes.UINT, wintypes.UINT, wintypes.UINT]),
                        (u32.AttachThreadInput, wintypes.BOOL, [wintypes.DWORD, wintypes.DWORD, wintypes.BOOL]),
                        (g32.CreateCompatibleDC, P, [P]), (g32.CreateCompatibleBitmap, P, [P, ctypes.c_int, ctypes.c_int]), (g32.SelectObject, P, [P, P]),
                        (g32.DeleteObject, wintypes.BOOL, [P]), (g32.DeleteDC, wintypes.BOOL, [P]),
                        (g32.GetDIBits, ctypes.c_int, [P, P, wintypes.UINT, wintypes.UINT, P, P, wintypes.UINT])):
    f.restype, f.argtypes = gives, takes

INPUTS = ("Input", "Dropdown", "Document")
KEYS = {"enter": 13, "tab": 9, "escape": 27, "esc": 27, "space": 32, "backspace": 8, "delete": 46, "home": 36, "end": 35, "pageup": 33, "page up": 33, "pagedown": 34,
        "page down": 34, "left": 37, "up": 38, "right": 39, "down": 40, **{f"f{n}": 111 + n for n in range(1, 13)}}


class Focus(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("flags", wintypes.DWORD), *[(n, P) for n in ("active", "focus", "capture", "menu", "move", "caret")], ("place", wintypes.RECT)]


def class_of(hwnd):
    name = ctypes.create_unicode_buffer(64)
    u32.GetClassNameW(hwnd, name, 64)
    return name.value


def top(hwnd):
    """The window itself, or the question or dialog it has open."""
    if not u32.IsWindow(hwnd):
        raise ValueError("That window was closed.")
    popup = u32.GetLastActivePopup(hwnd)
    return popup if popup and popup != hwnd and u32.IsWindowVisible(popup) else hwnd


def bounds(hwnd):
    r = wintypes.RECT()
    u32.GetWindowRect(hwnd, ctypes.byref(r))
    return r.left, r.top, r.right, r.bottom


def unfold(hwnd):
    """A minimized window has no picture. Open it, but behind everything else."""
    if u32.IsIconic(hwnd):
        u32.ShowWindow(hwnd, 4)                         # without making it the active one
        u32.SetWindowPos(hwnd, 1, 0, 0, 0, 0, 0x13)     # to the back; neither move, resize nor activate
        time.sleep(0.4)


def photo(hwnd):
    """The window as it looks by itself, whatever covers it."""
    left, up, right, down = bounds(hwnd)
    w, h = max(1, right - left), max(1, down - up)
    screen = u32.GetWindowDC(hwnd)
    memory = g32.CreateCompatibleDC(screen)
    bitmap = g32.CreateCompatibleBitmap(screen, w, h)
    old = g32.SelectObject(memory, bitmap)
    try:
        u32.PrintWindow(hwnd, memory, 2)                # 2: also windows drawn by the graphics card, such as browsers
        head = np.array([40, w, -h, 1 | 32 << 16, 0, 0, 0, 0, 0, 0], "int32").tobytes()
        data = ctypes.create_string_buffer(w * h * 4)
        g32.GetDIBits(memory, bitmap, 0, h, data, ctypes.create_string_buffer(head, 40), 0)
        im = Image.frombuffer("RGBX", (w, h), data.raw, "raw", "BGRX").convert("RGB")
        # Older apps do not know that Windows enlarges everything, and draw themselves smaller than they look on the screen.
        k = u32.GetDpiForWindow(hwnd) / (u32.GetDpiForSystem() or 96)
        return im.crop((0, 0, round(w * k), round(h * k))).resize((w, h)) if 0 < k < 0.99 else im
    finally:
        g32.SelectObject(memory, old)
        g32.DeleteObject(bitmap)
        g32.DeleteDC(memory)
        u32.ReleaseDC(hwnd, screen)


def process(hwnd):
    pid = wintypes.DWORD()
    u32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value


keeping = {"until": 0.0, "app": 0, "thread": None, "given back": 0, "folded": 0, "trace": collections.deque(maxlen=20)}      # app: process id


def switching():
    """Is the user going to another window right now: a mouse click, Alt+Tab or the Windows key?
    When the last input was does not tell: browsers make up an input of their own to get the focus."""
    down = lambda k: ctypes.windll.user32.GetAsyncKeyState(k) & 0x8000
    return bool(down(1) or (down(0x12) and down(9)) or down(0x5B))


def keep_front(hwnd, seconds=3):
    """For the next seconds: if the app pushes itself to the front, give the user's window back at once. Questions of an app do that."""
    keeping.update(until=time.time() + seconds, app=process(hwnd) if hwnd else browser.own())
    if keeping["thread"] and keeping["thread"].is_alive():
        return

    def watch():
        mine, me = u32.GetForegroundWindow(), ctypes.windll.kernel32.GetCurrentThreadId()
        u32.PeekMessageW(ctypes.byref(wintypes.MSG()), None, 0, 0, 0)       # gives this thread the message queue that attaching needs
        switched, refused, yours = 0.0, 0, [mine]     # yours: the windows the user was in, the last one at the end
        while time.time() < keeping["until"]:
            now = u32.GetForegroundWindow()
            keeping["app"] = keeping["app"] or browser.own()        # it is just being started
            if switching():
                switched = time.time()
            if now and now != mine:
                while yours and not (yours[-1] and u32.IsWindow(yours[-1]) and u32.IsWindowVisible(yours[-1])):
                    yours.pop()                         # closed meanwhile, such as a small message
                mine = yours[-1] if yours else None
                if now != mine and (process(now) != keeping["app"] or not mine or process(mine) == keeping["app"] or time.time() - switched < 0.6):
                    keeping["trace"].append(f"the user is in {class_of(now)} of {process(now)} (own: {keeping['app']})")
                    mine = now                          # the user went there
                    yours.append(now)
                elif now == mine:
                    pass
                else:
                    both = [u32.GetWindowThreadProcessId(w, None) for w in (now, mine)]
                    for t in both:                      # Windows refuses this unless it belongs to both
                        u32.AttachThreadInput(me, t, True)
                    u32.SetForegroundWindow(mine)
                    for t in both:
                        u32.AttachThreadInput(me, t, False)
                    time.sleep(0.03)
                    still = u32.GetForegroundWindow()
                    refused = refused + 1 if still != mine and process(still) == keeping["app"] else 0
                    keeping["given back"] += not refused
                    keeping["trace"].append(f"{class_of(now)} came forward, " + ("sent back" if not refused else "refused"))
                    if refused >= (1 if keeping["folded"] else 3):      # some computers never allow it. Folding a window up is always allowed, and brings the next one forward
                        keeping["folded"] += 1
                        u32.ShowWindow(still, 6)
                        time.sleep(0.05)
                        u32.ShowWindow(still, 4)        # unfold it again without making it the active one, behind the others
                        u32.SetWindowPos(still, 1, 0, 0, 0, 0, 0x13)
                        refused = 0
            time.sleep(0.015)
    keeping["thread"] = threading.Thread(target=watch, daemon=True)
    keeping["thread"].start()


def on(hwnd, item, job, seconds=1.5):
    """Run job(element, uia types) on the live element that `item` = (kind, name, value, box) describes.
    False if it is gone. A press that opens a question may not return before the question is answered, so do not wait for long."""
    def same(what):
        return what and (what[0], what[1], what[3]) == (item[0], item[1], item[3])

    def work(uia, U, out):
        number = next(n for n, kind in skills.KINDS.items() if kind == item[0])
        found = uia.ElementFromHandle(hwnd).FindAllBuildCache(4, uia.CreateAndCondition(uia.CreatePropertyCondition(30005, item[1]), uia.CreatePropertyCondition(30003, number)), skills.facts(uia))
        one = next((e for e in map(found.GetElement, range(found.Length)) if same(skills.describe(e))), None)
        if one is None:                 # its name has odd spaces: go through all of them
            one = next((e for e, *what in skills.named(uia, U, hwnd, seconds) if same(what)), None)
        if one is not None:
            out.append(True)
            job(one, U)
    out, error, busy = skills.ask_windows(work, seconds)
    if error and not busy:
        raise ValueError(f"It does not work from behind: {str(error[0])[:120]}")
    return bool(out)


def pattern(e, number, kind):
    p = e.GetCurrentPattern(number)
    return p.QueryInterface(kind) if p else None


def press(hwnd, item):
    """Press a button, link, tick box, tab or menu item without the mouse."""
    def job(e, U):
        own = e.CurrentNativeWindowHandle
        if own and "button" in class_of(own).lower():   # an older kind of button: a message, because asking it to act would wait for its dialogs
            parent = u32.GetParent(own)
            if class_of(parent) == "#32770":
                u32.PostMessageW(parent, 0x0111, u32.GetDlgCtrlID(own) & 0xFFFF, own)
            else:
                u32.PostMessageW(own, 0x00F5, 0, 0)
            return
        for number, kind, act in ((10000, U.IUIAutomationInvokePattern, "Invoke"), (10015, U.IUIAutomationTogglePattern, "Toggle"), (10010, U.IUIAutomationSelectionItemPattern, "Select"),
                                  (10005, U.IUIAutomationExpandCollapsePattern, "Expand"), (10018, U.IUIAutomationLegacyIAccessiblePattern, "DoDefaultAction")):
            p = pattern(e, number, kind)
            if p:
                getattr(p, act)()
                return
        raise ValueError("this cannot be pressed")
    if not on(hwnd, item, job):
        raise ValueError(f"{item[1]!r} is gone. Look again.")


def write(hwnd, item, text, replace=False):
    """Put text into a field, after what is there."""
    def job(e, U):
        p = pattern(e, 10002, U.IUIAutomationValuePattern)
        if not p or p.CurrentIsReadOnly:
            raise ValueError("this field takes no text from behind")
        p.SetValue(text if replace else (p.CurrentValue or "") + text)
    if not on(hwnd, item, job, 3):
        raise ValueError("The field is gone. Look again.")


def has_focus(hwnd):
    """The part of the window that would get the keys."""
    f = Focus(size=ctypes.sizeof(Focus))
    ctypes.windll.user32.GetGUIThreadInfo(u32.GetWindowThreadProcessId(hwnd, None), ctypes.byref(f))
    return f.focus or hwnd


def key(hwnd, name):
    code = KEYS.get(name) or (ord(name.upper()) if len(name) == 1 and name.isalnum() else None)
    if not code:
        raise ValueError(f"The key {name!r} does not work from behind.")
    where, scan = has_focus(hwnd), u32.MapVirtualKeyW(code, 0)
    u32.PostMessageW(where, 0x0100, code, 1 | scan << 16)
    u32.PostMessageW(where, 0x0101, code, (1 | scan << 16 | 0xC0000000) - (1 << 32))


def scroll(hwnd, x, y, direction, amount):
    """Scroll the smallest part around x,y (on the screen) that can be scrolled."""
    down, sideways = direction in ("down", "right"), direction in ("left", "right")

    def work(uia, U, out):
        can = uia.CreatePropertyCondition(30034, True)
        best = None
        found = uia.ElementFromHandle(hwnd).FindAll(7, can)
        for i in range(min(found.Length, 200)):
            e = found.GetElement(i)
            r = e.CurrentBoundingRectangle
            size = (r.right - r.left) * (r.bottom - r.top)
            if r.left <= x < r.right and r.top <= y < r.bottom and (best is None or size < best[0]):
                p = pattern(e, 10004, U.IUIAutomationScrollPattern)
                if p and (p.CurrentHorizontallyScrollable if sideways else p.CurrentVerticallyScrollable):
                    best = size, p
        if best:
            step = 4 if down else 1                     # small steps down or up
            for _ in range(max(1, min(int(amount), 30)) * 3):
                best[1].Scroll(step if sideways else 2, 2 if sideways else step)
            out.append(True)
    out, _, _ = skills.ask_windows(work, 3)
    if not out:
        raise ValueError("Nothing there can be scrolled from behind.")


class Window:
    """An app window that stays behind. The same things as browser.Browser, for hands.py."""
    web = False

    def __init__(self, hwnd):
        self.hwnd, self.field = hwnd, None
        unfold(hwnd)

    def now(self):
        return top(self.hwnd)

    def title(self):
        name = ctypes.create_unicode_buffer(300)
        ctypes.windll.user32.GetWindowTextW(P(self.now()), name, 300)
        return name.value

    def photo(self):
        return photo(self.now())

    def loaded(self, most=0):
        pass

    def elements(self, everything=False):
        w = self.now()
        left, up, _, _ = bounds(w)
        return [(k, n, v, (b[0] - left, b[1] - up, b[2] - left, b[3] - up)) for k, n, v, b in skills.elements(w)]

    def really(self, item):
        w = self.now()
        left, up, _, _ = bounds(w)
        b = item[3]
        return w, (item[0], item[1], item[2], (b[0] + left, b[1] + up, b[2] + left, b[3] + up))

    def press(self, item):
        keep_front(self.hwnd)
        if item[0] in INPUTS:
            self.field = item               # really clicking on it would take the focus away from the user
        else:
            press(*self.really(item))

    def click(self, x, y, button="left", count=1):
        if button != "left" or count > 2:
            raise ValueError("From behind only plain clicks work.")
        size = lambda i: (i[3][2] - i[3][0]) * (i[3][3] - i[3][1])
        here = [i for i in self.elements() if i[0] in skills.CLICKABLE | {"Document"} and i[3][0] <= x < i[3][2] and i[3][1] <= y < i[3][3]]
        if not here:
            raise ValueError("Nothing there has a name, so it cannot be clicked from behind. Use click_on, or come back to the screen with work_behind(\"\").")
        self.press(min(here, key=size))

    def focus(self):
        return (*self.field[:2], False) if self.field else None

    def type(self, text):
        if not self.field:
            raise ValueError("Nothing was typed: click on the field first.")
        keep_front(self.hwnd)
        write(*self.really(self.field), text)

    def keys(self, keys):
        if len(keys) != 1:
            raise ValueError("Shortcuts do not work from behind. Use the menus and buttons with click_on.")
        keep_front(self.hwnd)
        key(self.now(), keys[0].lower())

    def scroll(self, x, y, direction, amount):
        left, up, _, _ = bounds(self.now())
        keep_front(self.hwnd)
        scroll(self.now(), x + left, y + up, direction, amount)

    def drag(self, *_):
        raise ValueError("Dragging does not work from behind. Come back to the screen with work_behind(\"\").")
