"""A problem report must never hold what was said, typed or seen."""
import os, re, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.stdout.reconfigure(encoding="utf-8")
import report

os.environ["USERNAME"] = "asha"
LOG = r"""10:00:01  APP    woke up (heard: Jarvis wake up my darling); while asleep it heard 3 other things
10:00:02  YOU    Send Rahul the secret plan
10:00:03  STEP   type_text {"text": "the secret plan is ready"}
10:00:04  STEP   do_steps {"steps": [{"do": "click_on", "name": "Rahul Sharma"}, {"do": "type", "text": "hello Rahul"}]}
10:00:05  ERROR  Nothing in this window is called 'Rahul Sharma'. It has: Button "Priya's chat" 1,2; Link "bank.example" 3,4
10:00:06  ERROR  OSError: [Errno 2] No such file: C:\Users\Asha\Documents\secret plan.docx
10:00:07  ERROR  401 key sk-abcdefgh12345678 of asha@mail.example at https://bank.example/account?id=99887766
10:00:08  ERROR  Claude was silent for 12 seconds. Last reports: [{'subtype': 'requesting'}, {'subtype': 'thinking_tokens'}]
10:00:09  HEARD  no clear words (0.7s, loudness 0.003)
10:00:10  HEARD  not a command: my password is tiger
10:00:11  AGENT  I sent the secret plan.
the second line of a long answer about Rahul
10:00:12  APP    reminder: call the doctor about the test
10:00:13  TIME   2.8s, 1 turns, 5-hour limit 12% (+0), week 52%
10:00:13  ERROR  PermissionError: C:\Users\Asha\My private folder
10:00:14  CRASH  Traceback | File "C:\Users\Asha\noca-voice\app.py", line 12, in work | ValueError: bad"""
text = "\n".join(filter(None, map(report.safe_line, LOG.splitlines())))
bad = [w for w in ("darling", "Rahul", "secret", "Priya", "bank", "Asha", "asha", "sk-abc", "99887766", "tiger", "password", "doctor", "hello", "plan", "folder") if w in text]
useful = [w for w in ("[5 words]", "do_steps click_on,type", "type_text (text)", "'requesting'", "loudness 0.003", "app.py", "line 12", "OSError", "5-hour limit 12%", "heard its name") if w not in text]
print(text)
print("private words that got through:", bad, "| useful things that are missing:", useful)
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
slow = [f for f in os.listdir(root) if f.endswith(".py") and re.search(r"\bplatform\.(node|uname|version|processor|system|release|win32_ver)\(", open(os.path.join(root, f), encoding="utf-8").read())]
print("these ask Windows in a way that takes a second and has crashed Python 3.12:", slow)
print("all pass" if not bad and not useful and not slow else "FAILED")
sys.exit(bool(bad or useful or slow))
