"""A page on which something always moves, in the real browser that works in the background: how long each action takes, and whether a late change is still seen.
Your screen, mouse and keyboard are not touched. Run: .venv\\Scripts\\python tests\\test_moving.py"""
import http.server, os, sys, tempfile, threading, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path[:0] = [os.path.join(ROOT, "tests"), ROOT]; sys.stdout.reconfigure(encoding="utf-8")
box = tempfile.mkdtemp(); [os.makedirs(os.path.join(box, f)) for f in ("documents", "desktop", "downloads", "pictures", "videos", "music")]
os.environ.update(NOCA_VOICE_SANDBOX=box, NOCA_VOICE_TAG="noca-test-moving-" + str(os.getpid()))
import sealed_hands; h = sealed_hands.hands
PAGE = b"""<!doctype html><title>Films</title><style>body{font:20px sans-serif;margin:20px}canvas{display:block}button{font-size:22px;margin:8px}</style><h1>Films</h1><canvas id=c width=900 height=420></canvas>
<button onclick="p.textContent='Playing song 1'">Song one</button><button onclick="setTimeout(()=>p.textContent='Playing song 2',700)">Song two</button><button onclick="setTimeout(()=>p.textContent='Playing song 3',1200)">Song three</button><button onclick="1">Nothing</button><p id=p>Nothing yet</p><img src="/slow.png" width=20>
<script>const x=c.getContext('2d');setInterval(()=>{for(let i=0;i<60;i++){x.fillStyle=`hsl(${Math.random()*360},80%,50%)`;x.fillRect(Math.random()*900,Math.random()*420,90,60)}},33)</script>"""
class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        if self.path.startswith("/slow"): time.sleep(9)
        try: self.send_response(200); self.send_header("Content-Type", "image/png" if "slow" in self.path else "text/html"); self.end_headers(); self.wfile.write(b"" if "slow" in self.path else PAGE)
        except OSError: pass
s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H); threading.Thread(target=s.serve_forever, daemon=True).start(); at = f"http://127.0.0.1:{s.server_port}/"
c = [0]
def cmd(): c[0] += 1; h.signals[:20] = h.struct.pack("5i", 1, 0, 0, c[0], 0)
cmd(); h.work_behind("browser"); out = []
seen = []
def t(name, f, *a, want=None):
    b = time.time(); r = f(*a); out.append((name, time.time() - b))
    if want: seen.append((name, want in h.own_browser.js("p.textContent")))
    return r
for n in range(3):
    t("open the page", h.open_website, at + str(n)); t("click, it changes at once", h.click_on, ["Song one"], want="song 1"); t("click, it changes after 0.7 s", h.click_on, ["Song two"], want="song 2"); t("click, it changes after 1.2 s", h.click_on, ["Song three"], want="song 3"); t("click, nothing happens", h.click_on, ["Nothing"]); t("scroll down", h.press_keys, ["end"])
import statistics as st
bad = 0
for name, most in (("open the page", 6), ("click, it changes at once", 2.5), ("click, it changes after 0.7 s", 2.5), ("click, it changes after 1.2 s", 3), ("click, nothing happens", 3.5), ("scroll down", 2.5)):
    took, late = st.median(v for q, v in out if q == name), [g for q, g in seen if q == name].count(False)
    bad += took > most or late > 0
    print("ok " if took <= most and not late else "BAD", f"{name}: {took:.1f} s", f"| the change was not seen {late} times" if late else "" if took <= most else f"| at most {most}")
print("all pass" if not bad else f"{bad} wrong")
sys.stdout.flush(); h.own_browser.close(); os._exit(bool(bad))
