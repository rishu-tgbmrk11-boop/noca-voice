"""A problem report to send to whoever helps you. It says what happened and when, but never what you said, what was typed, or what was on the screen.
Say "make a report", use the menu of the icon, or run: .venv\\Scripts\\python report.py"""
import ctypes, glob, json, os, re, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
LINE = re.compile(r"^(\d\d:\d\d:\d\d)  (\S+)\s*(.*)$")
WORDS = {"YOU", "HEARD", "ADDED", "AGENT", "ASK"}       # what people said, and what was said to them: only how long it was


PLAIN = {"subtype", "status", "error", "attempt", "error_status", "retry_delay_ms", "init", "requesting", "thinking", "thinking_tokens", "waiting", "code", "message", "retryable", "details",
         "reason", "invalid_target", "state_stale", "state_expired", "target_kind", "key", "server_error", "rate_limit", "overloaded"}      # harmless words of the programs themselves


def scrub(text):
    """Without names of people and folders, addresses, mails, numbers that may be secret, and anything in quotes."""
    text = re.sub(r'File "[^"]*[\\/]([\w.-]+\.py)"', r"File \1", text)
    # A path may have spaces in it, so it goes up to its ending, or else to the end of the line.
    text = re.sub(r"(?:[A-Za-z]:|\\)\\(?:[^\n'\"<>|:*?]*?\.[A-Za-z0-9]{1,5}(?![\w.])|[^\n'\"<>|]*)", lambda m: "<path>\\" + re.split(r"[\\/]", m[0])[-1] if re.search(r"[\\/][\w.-]+\.(py|exe|dll|ps1|vbs)$", m[0], re.I) else "<path>", text)
    text = re.sub(r"\b[a-z][a-z0-9+.-]*://[^\s'\"<>]+", "<address>", text, flags=re.I)
    text = re.sub(r"[\w.+-]+@[\w-]+\.[\w.]+", "<mail>", text)
    text = re.sub(r"\b(?:sk|gsk|AIza|ghp|gho|xox)[\w-]{8,}|\b[A-Za-z0-9_-]{32,}\b", "<key>", text)
    text = re.sub(r"'[^'\n]{1,400}'(?!\w)|\"[^\"\n]*\"|“[^”\n]*”", lambda m: m[0] if m[0][1:-1] in PLAIN else "<text>", text)
    user = os.environ.get("USERNAME") or ""
    if len(user) > 1:
        text = re.sub(rf"\b{re.escape(user)}\b", "<user>", text, flags=re.I)
    return re.sub(r"\d{6,}", "<number>", text)


def safe_line(line):
    """One line of the log without anything private."""
    m = LINE.match(line)
    if not m:                               # the rest of a longer entry, which may be anything
        return ""
    when, kind, text = m.groups()
    if kind == "HEARD" and text.startswith(("no clear words", "not the user's voice")):
        return line
    if kind in WORDS:
        return f"{when}  {kind:<6} [{len(text.split())} words]"
    if kind == "STEP":
        name, _, given = text.partition(" ")
        try:
            given = json.loads(given)
            steps = given.get("steps")
            if isinstance(steps, str):          # one step per line, and only its letter says nothing private
                steps = [{"do": l.strip()[:1]} for l in steps.splitlines() if re.match(r"\s*[NCTKSGW] ", l)]
            more = " " + ",".join(str(s.get("do")) for s in steps[:60] if isinstance(s, dict)) if isinstance(steps, list) else f" ({', '.join(sorted(map(str, given)))})" if given else ""
        except (ValueError, AttributeError):
            more = ""
        return f"{when}  STEP   {scrub(name)}{more}"
    text = re.sub(r"\(heard: .*?\)(?=;|$)", "(heard its name)", text)
    if text.startswith(("reminder:", "time to do:", "shortcut:")):
        text = text.split(":")[0]
    return f"{when}  {kind:<6} {scrub(text)[:400]}"


def laptop():
    def ask(*command):
        try:
            return subprocess.run(command, capture_output=True, text=True, timeout=10, creationflags=subprocess.CREATE_NO_WINDOW).stdout.strip()
        except (OSError, subprocess.TimeoutExpired):
            return ""
    ctypes.windll.user32.SetProcessDPIAware()
    u, memory = ctypes.windll.user32, (ctypes.c_ulonglong * 8)()
    memory[0] = 64
    ctypes.windll.kernel32.GlobalMemoryStatusEx(memory)
    sys.path.insert(0, HERE)
    import brain
    try:
        with open(os.path.join(HERE, "config.json"), encoding="utf-8") as f:
            config = {k: v for k, v in json.load(f).items() if k in ("language", "model", "effort", "auto_sleep_seconds", "sounds", "only_my_voice", "mouse_takeover", "voice")}
    except (OSError, ValueError):
        config = {}
    return [("Version", ask("git", "-C", HERE, "log", "-1", "--format=%h of %cs") or "unknown"), ("Windows", ".".join(map(str, sys.getwindowsversion()[:3]))), ("Processor", os.environ.get("PROCESSOR_IDENTIFIER", "unknown")), ("Memory", f"{memory[1] / 2 ** 30:.0f} GB"),
            ("Graphics card", ask("nvidia-smi", "--query-gpu=name,memory.total,driver_version", "--format=csv,noheader") or "no NVIDIA card"), ("Python", sys.version.split()[0]),
            ("Screens", f"{u.GetSystemMetrics(80)}, the main one {u.GetSystemMetrics(0)} x {u.GetSystemMetrics(1)}, enlarged {u.GetDpiForSystem() * 100 // 96}%"),
            ("AI", brain.name() + (" " + ", ".join(brain.chosen()["models"]) if brain.chosen() else f" ({ask('claude', '--version') or 'not installed'})")), ("Settings", json.dumps(config))]


def make(checks=True, lines=400):
    """The report as text."""
    out = [f"Problem report of the voice agent, {time.strftime('%Y-%m-%d %H:%M')}", "It holds no words that were said or typed, no pictures, and no names.", ""]
    out += [f"{k}: {v}" for k, v in laptop()]
    if checks:
        import doctor
        out += ["", "== Check"] + [f"{how:<8} {name}" + (f": {scrub(what)} -> {fix}" if fix else "") for name, how, what, fix in doctor.check([c for c in doctor.CHECKS if c[0] != "Microphone"])]
    logs = sorted(glob.glob(os.path.join(HERE, "logs", "20*.txt")))[-2:]
    whole = []
    for path in logs:
        with open(path, encoding="utf-8", errors="replace") as f:
            whole += [f"-- {os.path.basename(path)[:-4]}"] + [s for s in map(safe_line, f.read().splitlines()) if s]
    errors = [l for l in whole if "  ERROR" in l or "  CRASH" in l]
    out += ["", f"== Errors in the last two days: {len(errors)}"] + errors[-40:] + ["", "== What happened last"] + whole[-lines:]
    for name in ("crash.log", "stuck.log"):
        path = os.path.join(HERE, "logs", name)
        if os.path.exists(path) and os.path.getsize(path):
            with open(path, encoding="utf-8", errors="replace") as f:
                out += ["", f"== {name}"] + [scrub(l) for l in f.read().splitlines()[-120:]]
    return "\n".join(out) + "\n"


def save(checks=True):
    """Write it to the Desktop, and show it there. Returns the path."""
    import skills
    path = os.path.join(skills.FOLDERS["desktop"], f"Jarvis report {time.strftime('%Y-%m-%d %H.%M')}.txt")
    text = make(checks)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return path


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print("Saved:", save())
