"""Everyday actions in the window in front, done at once without the AI: "scroll down", "next tab", "undo", "click Save".
Only whole phrases count, so "scroll down until you find the price" still goes to Claude."""
import ctypes, re, time
import hands, skills

BROWSERS = {"chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe"}
VK = {"ctrl": 0x11, "shift": 0x10, "alt": 0x12, "win": 0x5B, "tab": 9, "enter": 13, "escape": 27, "space": 32, "home": 0x24, "end": 0x23, "page up": 0x21, "page down": 0x22,
      "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28, "f4": 0x73, "f11": 0x7A, "print screen": 0x2C, "plus": 0xBB, "minus": 0xBD}
VK.update({c: ord(c.upper()) for c in "abcdefghijklmnopqrstuvwxyz0123456789"})
IT = r"(?: (?:this|that|it|here))?"
# phrase, keys, what the box shows, only in a browser
PHRASES = [
    (r"(?:go to )?(?:the )?next tab", ["ctrl", "tab"], "Next tab", True),
    (r"(?:go to )?(?:the )?(?:previous|last) tab", ["ctrl", "shift", "tab"], "Previous tab", True),
    (r"(?:open )?(?:a )?new tab", ["ctrl", "t"], "New tab", True),
    (r"close (?:this|the|that) tab", ["ctrl", "w"], "Tab closed", True),
    (r"(?:reopen|bring back) (?:the |that |my )?(?:last |closed )*tab", ["ctrl", "shift", "t"], "Tab is back", True),
    (r"go back(?: a page| one page)?", ["alt", "left"], "Back", True),
    (r"go forward(?: a page| one page)?", ["alt", "right"], "Forward", True),
    (r"(?:refresh|reload)(?: (?:this|the) page)?", ["ctrl", "r"], "Reloaded", True),
    (r"zoom in", ["ctrl", "plus"], "Bigger", True),
    (r"zoom out", ["ctrl", "minus"], "Smaller", True),
    (r"(?:reset|normal) zoom", ["ctrl", "0"], "Normal size", True),
    (r"undo" + IT, ["ctrl", "z"], "Undone", False),
    (r"redo" + IT, ["ctrl", "y"], "Redone", False),
    (r"copy" + IT, ["ctrl", "c"], "Copied", False),
    (r"paste" + IT, ["ctrl", "v"], "Pasted", False),
    (r"select (?:all|everything)", ["ctrl", "a"], "All selected", False),
    (r"page down", ["page down"], "Page down", False),
    (r"page up", ["page up"], "Page up", False),
    (r"(?:scroll|go) (?:all the way )?to the (?:top|beginning)", ["ctrl", "home"], "Top", False),
    (r"(?:scroll|go) (?:all the way )?to the (?:bottom|end)", ["ctrl", "end"], "Bottom", False),
    (r"close (?:this|the|that)(?: window| app)?", ["alt", "f4"], "Closed", False),
    (r"(?:full screen|exit full screen|leave full screen)", ["f11"], "Full screen", True),
    (r"press (enter|escape|space|tab)", None, "Pressed", False),
]
# A name like this may do something that cannot be undone, so Claude handles it and asks first.
RISKY = re.compile(r"\b(send|submit|post|publish|share|buy|pay|order|checkout|purchase|book|delete|remove|erase|discard|empty|uninstall|install|allow|accept|agree|approve|confirm|"
                   r"yes|ok|sign|log|unsubscribe|subscribe|transfer|reset|format|run|call|don't save)\b", re.I)
last = {"what": None, "at": 0}


def press(*names):
    codes = [VK[n] for n in names]
    for c in codes:
        ctypes.windll.user32.keybd_event(c, 0, 0, 0)
    for c in reversed(codes):
        ctypes.windll.user32.keybd_event(c, 0, 2, 0)


def is_desktop(hwnd):
    name = ctypes.create_unicode_buffer(32)
    ctypes.windll.user32.GetClassNameW(ctypes.c_void_p(hwnd), name, 32)
    return name.value in ("Progman", "WorkerW", "Shell_TrayWnd")


def show(hwnd, how):
    ctypes.windll.user32.ShowWindow(ctypes.c_void_p(hwnd), how)


def wheel(notches):
    ctypes.windll.user32.mouse_event(0x0800, 0, 0, ctypes.c_ulong(notches * 120 & 0xFFFFFFFF), 0)


def scroll(front, notches):
    """At the pointer if it is over the window in front, else in the middle of that window."""
    u, p, r = ctypes.windll.user32, ctypes.wintypes.POINT(), ctypes.wintypes.RECT()
    u.GetCursorPos(ctypes.byref(p))
    u.GetWindowRect(ctypes.c_void_p(front), ctypes.byref(r))
    if not (r.left <= p.x < r.right and r.top <= p.y < r.bottom):
        u.SetCursorPos((r.left + r.right) // 2, (r.top + r.bottom) // 2)
        time.sleep(0.03)
    wheel(notches)


def do(text):
    """Returns what to show, or None if Claude should handle it. Raises ValueError if the window is off limits."""
    plain = re.sub(r"[^\w\s']", " ", text.lower())
    t = " ".join(re.sub(r"\b(please|bro|bhai|can you|could you|just|for me)\b", " ", plain).split())
    if re.fullmatch(r"(again|once more|one more time|do it again|more|a (little|bit) more|keep going)", t):
        if not last["what"] or time.time() - last["at"] > 60:
            return None
        t = last["what"]
    if re.fullmatch(r"(show|go to) (me )?(the |my )?desktop|minimi[sz]e (everything|all( windows)?)", t):
        press("win", "d")
        return done(t, "Desktop")
    if re.fullmatch(r"(take|make) (a |one )?screenshot", t):
        press("win", "print screen")
        return done(t, "Screenshot saved in Pictures, Screenshots", True)
    if re.fullmatch(r"(switch|change) (the )?windows?|(go to )?(the )?(last|previous|other) window", t):
        press("alt", "tab")
        return done(t, "Other window")
    front = ctypes.windll.user32.GetForegroundWindow()
    scrolls = re.fullmatch(r"scroll (up|down)( more| again)?( a (?:little|bit)(?: more)?)?( a lot)?", t)
    window = re.fullmatch(r"(minimi[sz]e|maximi[sz]e|restore)( (?:this|the)(?: window| app)?| it)?", t)
    named = re.fullmatch(r"(?:click|press|tap)(?: on)?(?: the)? (.+?)(?: button| link| tab)?", t)
    types = re.fullmatch(r"\s*(?:please |just )?type[:,]? (.+?)\s*", text, re.I | re.S)
    phrase = next((p for p in PHRASES if re.fullmatch(p[0], t)), None)
    if not front or not (scrolls or window or named or types or phrase):
        return None
    hands.guard(front)                  # never in the Claude app, a terminal or the Registry Editor
    if scrolls:
        size = 2 if scrolls[3] else 20 if scrolls[4] else 6
        scroll(front, size if scrolls[1] == "up" else -size)
        return done(t, f"Scrolled {scrolls[1]}")
    if window:
        show(front, {"min": 6, "max": 3, "res": 9}[window[1][:3]])
        return done(t, window[1].capitalize() + "d")
    if phrase:
        if phrase[3] and hands.owner(front) not in BROWSERS:
            return None
        if phrase[2] == "Closed" and (is_desktop(front) or (hands.owner(front) in BROWSERS and not t.endswith("window"))):
            return None                 # a tab, or the whole browser with everything in it? And on the desktop it would shut down Windows
        press(*(phrase[1] or [re.fullmatch(phrase[0], t)[1]]))
        return done(t, phrase[2])
    if types:
        # "type hello and press enter" is more than typing
        if len(types[1]) > 500 or re.search(r"\b(and|then)\b.{0,12}\b(press|hit|send|search|click|save|open|submit|enter|go)\b", types[1], re.I):
            return None
        hands.seen[:] = hands.signal()[3], front
        hands.step("type", text=types[1])
        return done(None, "Typed")
    if RISKY.search(named[1]) or len(named[1].split()) > 5:
        return None
    hands.seen[:] = hands.signal()[3], front
    hits = skills.matching(hands.window_items(), named[1])
    exact = [h for h in hits if h[1].lower() == named[1] and h[0] not in ("Text", "Document", "Image", "Heading")]
    if len({h[3:] for h in exact}) != 1 or RISKY.search(exact[0][1]):
        return None                     # not sure which one: Claude looks
    hands.step("click", *exact[0][3:])
    return done(None, f'Clicked "{exact[0][1]}"')


def done(what, shown, aloud=False):
    last.update(what=what, at=time.time())
    return shown, aloud
