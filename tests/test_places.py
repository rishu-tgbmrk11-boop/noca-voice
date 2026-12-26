"""Does a click land where the AI sees it? Coloured buttons are looked for in the very picture that the AI gets, and clicked there, in the browser that works in the background.
Run: .venv\\Scripts\\python tests\\test_places.py        NOCA_VOICE_WIDTH=640 tries another size of the picture."""
import http.server, io, os, sys, tempfile, threading, time, urllib.parse
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.update(NOCA_VOICE_TAG=f"noca-test-places-{os.getpid()}", NOCA_VOICE_SANDBOX=tempfile.mkdtemp())
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import sealed_hands, hands as h
import numpy as np
from PIL import Image
bad, hit = 0, []
SPOTS = {"red": (3, 40, (220, 0, 0)), "green": (1240, 60, (0, 150, 0)), "blue": (640, 400, (0, 0, 220)), "pink": (8, 760, (230, 0, 230)), "orange": (1230, 770, (255, 140, 0)), "teal": (900, 230, (0, 170, 170))}
PAGE = "<!doctype html><meta charset=utf-8><title>Places</title><body style='margin:0'>" + "".join(
    f"<button aria-label='{n}' onclick=\"fetch('/hit?{n}')\" style='position:fixed;left:{x}px;top:{y}px;width:24px;height:18px;border:0;padding:0;background:rgb{c}'></button>" for n, (x, y, c) in SPOTS.items())


class Page(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def do_GET(self):
        if self.path.startswith("/hit?"):
            hit.append(self.path[5:])
        data = PAGE.encode() if self.path == "/" else b""
        self.send_response(200 if data else 204), self.send_header("Content-Type", "text/html"), self.send_header("Content-Length", str(len(data))), self.end_headers(), self.wfile.write(data)


def same(what, got, want):
    global bad
    bad += got != want
    print("ok " if got == want else "BAD", what, "" if got == want else f"| {got} instead of {want}", flush=True)


def message():
    message.n = getattr(message, "n", 0) + 1
    h.signals[20:28] = h.struct.pack("2i", message.n, 1)


def pressed(do):
    hit.clear(), message()
    try:
        do()
    except ValueError as e:
        return str(e)[:80]
    end = time.time() + 1
    while not hit and time.time() < end:
        time.sleep(0.02)
    return hit[:]


server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Page)
threading.Thread(target=server.serve_forever, daemon=True).start()
h.signals[:20] = h.struct.pack("5i", 1, 0, 0, 1, 0)
message(), h.work_behind("browser"), message()
answer = h.open_website(f"http://127.0.0.1:{server.server_port}/")
picture = Image.open(io.BytesIO(answer[1].data)).convert("RGB")
same("the picture has the size it should have", picture.width, min(h.WIDTH, h.browser.SIZE[0]))
seen = np.asarray(picture).astype(int)
for name, (_, _, colour) in SPOTS.items():
    ys, xs = np.nonzero(abs(seen - colour).max(axis=2) < 60)
    x, y = (float(xs.mean()), float(ys.mean())) if len(xs) else (-1, -1)
    same(f"{name}, seen at {x:.0f},{y:.0f}: a click there", pressed(lambda: h.click(x, y)), [name])
    same(f"{name}: and as one of several steps", pressed(lambda: h.do_steps([{"do": "click", "x": x, "y": y}])), [name])
for kind, name, _, x, y in h.window_items():
    if name in SPOTS:
        same(f"{name}, told in words at {x},{y}: a click there", pressed(lambda: h.click(x, y)), [name])
h.own_browser.close()
print("all pass" if not bad else f"{bad} wrong", flush=True)
os._exit(bad > 0)
