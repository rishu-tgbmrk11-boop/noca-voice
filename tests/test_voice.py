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
# ---- a lesson: one person only, and the voice from before can be taken back ----
mine, theirs = [me.print_of(clip(f"c{i}", "quiet room")) for i in range(4)], [me.print_of(clip(f"t{i}", "quiet room")) for i in range(len(t.CHATTER))]


def check(what, good):
    global bad
    bad += not good
    print("ok " if good else "BAD", what)


check("every sentence of one person fits to those before", all(me.fits(mine[:i], mine[i]) for i in range(4)))
check("somebody else in between is noticed at once", not any(me.fits(mine[:k], o) for k in (1, 2, 3) for o in theirs))
check("a mixed lesson is not learned", not me.learn(mine[:3] + theirs[:1]) and me.is_me(clip("c0", "quiet room"))[0])
check("no other voice may change whose voice counts", not any(me.surely_me(clip(f"t{i}", k)) for i in range(len(theirs)) for k in ("quiet room", "fan")) and me.surely_me(clip("c0", "quiet room")))
one = voiceid.VoiceId(os.path.join(tempfile.mkdtemp(), "voice.npz"))
check("nothing to take back yet", not one.back())
one.learn(mine), one.learn([theirs[0]] * 3)
check("after another lesson the other one counts", one.is_me(clip("t0", "quiet room"))[0] and not one.is_me(clip("c0", "quiet room"))[0])
check("taken back: yours counts again", one.back() and one.is_me(clip("c0", "quiet room"))[0] and not one.is_me(clip("t0", "quiet room"))[0])
check("and once more the other way", one.back() and one.is_me(clip("t0", "quiet room"))[0])
one = voiceid.VoiceId(os.path.join(tempfile.mkdtemp(), "voice.npz"))
one.learn(mine)
blend = lambda k, other=0.5: (1 - other) * mine[k] + other * theirs[0]          # a brother: half your voice
near = [blend(k) / np.linalg.norm(blend(k)) for k in range(4)]
real, one.print_of = one.print_of, lambda a: a
check("a brother gets through as long as his voice is not known", one.is_me(near[3])[0])
apart = one.learn_other(near[:3])
check("once it is known he does not", not one.is_me(near[3])[0] and not one.surely_me(near[3]))
check("and you still do", all(one.is_me(m)[0] for m in mine))
check(f"it knows how far apart you are ({apart:.2f})", apart is not None and apart > 0)
check("your own voice cannot be shut out", one.learn_other(mine[:3]) is None and one.is_me(mine[3])[0])
again = voiceid.VoiceId(one.file); again.print_of = one.print_of
check("still so after a restart", not again.is_me(near[3])[0] and again.is_me(mine[0])[0])
one.learn_other(near[:3]); check("the same person twice is kept once", len(one.others) == 1)
one.forget_others(); check("forgotten: he gets through again", one.is_me(near[3])[0] and not os.path.exists(one.file_others))
one.learn_other(near[:3]); one.print_of = real
one.forget()
check("forgotten means both are gone", not one.known() and not one.back() and os.listdir(os.path.dirname(one.file)) == [])
again = voiceid.VoiceId(me.file)
bad += not again.known()
print("FAILED" if bad else "all pass", flush=True)
os._exit(bad > 0)
