"""Can it tell the Windows voices apart? Needs the full installation. Run: .venv\\Scripts\\python tests\\test_voice.py"""
import os, sys, tempfile
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_listening as t
import voiceid

t.make_sounds()
make = lambda name, noise: np.concatenate([np.zeros(4800), t.sound(name, 0.12), np.zeros(6400)]).astype("float32")


def clip(name, kind):
    x = make(name, kind)
    return (x + t.background(kind, len(x))).astype("float32")


bad, me = 0, voiceid.VoiceId(os.path.join(tempfile.mkdtemp(), "voice.npz"))
me.learn([me.print_of(clip(f"c{i}", "quiet room")) for i in (1, 3, 4)])
for kind in ("quiet room", "fan", "people talking"):
    mine = [me.is_me(clip(f"c{i}", kind)) for i in (0, 2, 5)]
    others = [me.is_me(clip(f"t{i}", kind)) for i in range(len(t.CHATTER))]
    ok = sum(m for m, _ in mine) >= 2 + (kind == "quiet room") and not any(o for o, _ in others)
    bad += not ok
    print("ok " if ok else "BAD", kind, "me", [round(s, 2) for _, s in mine], "others", [round(s, 2) for _, s in others])
again = voiceid.VoiceId(me.file)
bad += not again.known()
print("FAILED" if bad else "all pass", flush=True)
os._exit(bad > 0)
