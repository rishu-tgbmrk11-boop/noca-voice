"""Starts the installed app for real on a machine where nobody uses it, with a pretend AI, and looks whether it comes up and stays up.
Only for test machines: it would talk and listen. Run: .venv\\Scripts\\python tests\\test_fresh.py --really"""
import glob, os, subprocess, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.stdout.reconfigure(encoding="utf-8")
if "--really" not in sys.argv:
    sys.exit(__doc__)
import brain, core, report

if core.controller_ready():
    sys.exit("The app is running here already. This test is only for a test machine.")
if not brain.chosen():
    brain.save({"name": "Pretend AI", "base": "http://127.0.0.1:9/v1", "models": ["none"], "more": {}}, "no-key")
log = lambda: "".join(open(p, encoding="utf-8").read() for p in sorted(glob.glob(os.path.join(ROOT, "logs", "20*.txt"))))
app = subprocess.Popen([os.path.join(ROOT, ".venv", "Scripts", "pythonw.exe"), os.path.join(ROOT, "app.py")], cwd=ROOT)
began = time.time()
while "ready in" not in log() and time.time() < began + 240 and app.poll() is None:
    time.sleep(1)
took = time.time() - began
time.sleep(20)
text = log()
checks = [("it came up", "ready in" in text), ("it is still running", app.poll() is None), ("nothing crashed", "CRASH" not in text), ("its hands answer", core.controller_ready()),
          ("a report can be made", "== What happened last" in report.make(checks=False))]
subprocess.run(["taskkill", "/T", "/F", "/PID", str(app.pid)], capture_output=True)
print(f"up after {took:.0f} s\n--- log ---\n{text[-3000:]}\n-----------")
for what, good in checks:
    print("ok " if good else "BAD", what)
print("all pass" if all(g for _, g in checks) else "FAILED")
sys.exit(not all(g for _, g in checks))
