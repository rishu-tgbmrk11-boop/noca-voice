"""Checks everything the assistant needs, and says in plain words how to fix what is wrong. Say "check yourself", or run: .venv\\Scripts\\python doctor.py"""
import ctypes, json, os, shutil, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
HIDE = subprocess.CREATE_NO_WINDOW


def ai():
    import brain
    if brain.chosen():
        wrong = brain.try_out(brain.chosen())
        return (f"{brain.name()}: {wrong}", "Set the key up again: .venv\\Scripts\\python brain.py --setup") if wrong else None
    if not shutil.which("claude"):
        return "Claude Code is not installed", "Install it from code.claude.com, then sign in."
    env = {k: v for k, v in os.environ.items() if not k.startswith("CLAUDE")}
    try:
        r = subprocess.run(["claude", "-p", "--model", "haiku", "--tools", "", "--strict-mcp-config", "--setting-sources", "", "--no-session-persistence", "--system-prompt", "Answer with one word."],
                           input="Say ready.", cwd=HERE, env=env, capture_output=True, text=True, encoding="utf-8", timeout=40, creationflags=HIDE)
    except subprocess.TimeoutExpired:
        return "Claude does not answer", "Check the internet connection."
    if r.returncode:
        said = (r.stdout + r.stderr).strip()
        return ("Claude Code is not signed in", "Open a terminal, type claude, and sign in.") if "login" in said.lower() else (f"Claude refused: {said[:120]}", "Your limit may be used up. Say: how much limit is left?")


def microphone():
    import numpy as np, sounddevice as sd
    from microphone import WAYS, open_stream
    heard = {}
    for way in WAYS:
        blocks = []
        try:
            with open_stream(way, blocks.append):
                time.sleep(1.2)
            heard[way] = float(np.abs(np.concatenate(blocks)).max()) if blocks else 0
        except Exception:
            pass
    if not heard:
        return "Windows gives no microphone", "Plug one in, or allow it in Settings > Privacy & security > Microphone."
    if max(heard.values()) < 1e-4:
        return "The microphone gives no sound at all", "It may be switched off or muted: look for a microphone key on the keyboard."


def speakers():
    import sounddevice as sd
    if not any(d["max_output_channels"] for d in sd.query_devices()):
        return "There are no speakers", "Plug in speakers or a headset. Answers are also shown in the box on the screen."


def hands():
    if not os.path.isfile(os.path.join(HERE, "creds", "token")):
        return "The private key of the hands is missing", "Run setup.ps1 again."
    import core
    if not core.controller_ready():
        p = None
        try:
            p = core.start_controller()
        except SystemExit:
            return "The part that clicks and types does not start", "Run setup.ps1 again. Details are in server.log."
        finally:
            core.stop_tree(p)


def hearing():
    from faster_whisper import WhisperModel
    gpu = bool(shutil.which("nvidia-smi"))
    try:
        WhisperModel("base.en", device="cpu", compute_type="int8", local_files_only=True)
    except Exception:
        return "The speech model is missing", "Run setup.ps1 again with internet."
    if not gpu:
        return "", "No NVIDIA graphics card: understanding speech takes a second or two longer."


def browsers():
    from browser import PLACES
    if not any(os.path.isfile(p) for p in PLACES):
        return "No Chrome, Edge or Brave", "Install one of them, to let it work on web pages in the background."


def space():
    free = shutil.disk_usage(HERE).free / 1e9
    if free < 2:
        return f"Only {free:.1f} GB of disk space are left", "Free some space."


def screens():
    n = ctypes.windll.user32.GetSystemMetrics(80)
    if n > 1:
        return "", f"You have {n} screens. It sees and uses only the main one."


def telephone():
    """Only for people who use it with a phone."""
    import phone
    if not phone.adb_path() or not os.path.exists(os.path.join(HERE, "adb")):
        return None
    p = phone.Phone()
    try:
        p.start()
        return None if p.facts["touch"] else ("", 'Your phone works by names only. For more, switch on "USB debugging (Security settings)" in its developer options.')
    except ValueError:
        return "", "Your phone is not connected now."
    finally:
        p.close()


def autostart():
    if not os.path.exists(os.path.join(os.environ["APPDATA"], "Microsoft", "Windows", "Start Menu", "Programs", "Startup", "Voice Agent.lnk")):
        return "", "It does not start with Windows. You can turn that on in the menu of its icon."


CHECKS = [("AI", ai), ("Microphone", microphone), ("Speakers", speakers), ("Clicking and typing", hands), ("Understanding speech", hearing), ("Background browser", browsers),
          ("Disk space", space), ("Screens", screens), ("Phone", telephone), ("Start with Windows", autostart)]


def check(which=CHECKS):
    """[(name, "ok", "note" or "problem", what is wrong, what to do)], all checked at the same time."""
    from concurrent.futures import ThreadPoolExecutor

    def one(c):
        try:
            wrong = c[1]()
        except Exception as e:
            wrong = f"{type(e).__name__}: {str(e)[:120]}", "Run setup.ps1 again."
        return (c[0], "problem" if wrong and wrong[0] else "note" if wrong else "ok", *(wrong or ("", "")))
    with ThreadPoolExecutor(len(which)) as pool:
        return list(pool.map(one, which))


def in_words(results):
    """What to say aloud."""
    bad = [r for r in results if r[1] == "problem"]
    if not bad:
        return "Everything works." + "".join(" " + r[3] for r in results if r[1] == "note" and r[0] not in ("Start with Windows", "Phone"))
    return " ".join(f"{r[2]}. {r[3]}" for r in bad)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    found = check()
    for name, how, what, fix in found:
        print({"ok": " ok  ", "note": " --  ", "problem": "FIX  "}[how], name + (": " + " -> ".join(x for x in (what, fix) if x) if fix else ""))
    sys.exit(any(r[1] == "problem" for r in found))
