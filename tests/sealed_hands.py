"""The real hands for tasks.py, but sealed: they work only in their own browser, in one test window and in a folder of their own.
The screen, the mouse, the keyboard and the files of whoever runs the tests cannot be reached."""
import ctypes, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import browser, skills
BOX = os.environ["NOCA_VOICE_SANDBOX"]
browser.PROFILE = os.path.join(BOX, "profile")
skills.FOLDERS = {k: os.path.join(BOX, k) for k in skills.FOLDERS}
for name in ("REMINDERS", "MEMORY", "PLAN", "SHORTCUTS", "ROUTINES", "SHOW", "HIDDEN"):
    setattr(skills, name, os.path.join(BOX, os.path.basename(getattr(skills, name))))
import hands
from PIL import Image


def sealed(*a, **k):
    raise ValueError("The screen of the user cannot be used now. Work in the background: work_behind.")


skills.launch = skills.press = skills.powershell = hands.bring = hands.do = sealed
for name in ("keybd_event", "mouse_event", "SendInput", "SetCursorPos", "LockWorkStation"):
    setattr(ctypes.windll.user32, name, sealed)
hands.grab = lambda: Image.new("RGB", (1920, 1080), "white")
real = hands.owner
hands.owner = lambda w: "testapp.exe" if hands.title_of(w).startswith(("Jarvis test window", "Sure?")) else real(w)      # PowerShell itself is off limits
if not os.environ.get("NOCA_VOICE_PHONE", "").startswith("emulator-"):      # never the user's own phone
    hands.my_phone.start = sealed
if __name__ == "__main__":
    try:
        hands.mcp.run()
    finally:
        hands.own_browser.close()
