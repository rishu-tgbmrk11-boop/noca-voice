"""Plays spoken commands over a fan, music and people talking, through the real hearing code and speech models.
Needs the full installation and about a minute. Run: .venv\\Scripts\\python tests\\test_listening.py"""
import os, subprocess, sys, wave
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.stdout.reconfigure(encoding="utf-8")
import app, ears

SOUNDS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sounds")
COMMANDS = [("Open YouTube.", "youtube"), ("Open Paint and draw a house.", "house"), ("What time is it?", "time"),
            ("Search for piano music on Google.", "google"), ("Open the calculator.", "calculator"), ("Tell me a joke.", "joke")]
CHATTER = ["So yesterday we went to the market and it was completely full, there was no place to park at all.",
           "The government announced on Tuesday that the new railway line will be finished before the end of next year.",
           "I think the match was good, but they should have changed the bowler much earlier in the second half."]
MAKE = r"""
[void][Windows.Media.SpeechSynthesis.SpeechSynthesizer,Windows.Media.SpeechSynthesis,ContentType=WindowsRuntime]
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$as=([System.WindowsRuntimeSystemExtensions].GetMethods()|?{$_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'})[0].MakeGenericMethod([Windows.Media.SpeechSynthesis.SpeechSynthesisStream])
$all=[Windows.Media.SpeechSynthesis.SpeechSynthesizer]::AllVoices | ? {$_.Language -like 'en-*'}
function Say($text,$voice,$file){ $s=New-Object Windows.Media.SpeechSynthesis.SpeechSynthesizer; $s.Voice=$voice; $r=$as.Invoke($null,@($s.SynthesizeTextToStreamAsync($text))).Result; $o=[IO.File]::Create($file); [IO.WindowsRuntimeStreamExtensions]::AsStreamForRead($r).CopyTo($o); $o.Close() }
$me=@($all | ? {$_.Language -eq 'en-IN' -and $_.Gender -eq 'Male'})+@($all) | select -First 1
$others=@($all | ? {$_.DisplayName -ne $me.DisplayName})
"""


def make_sounds():
    if os.path.exists(os.path.join(SOUNDS, f"t{len(CHATTER) - 1}.wav")):
        return
    os.makedirs(SOUNDS, exist_ok=True)
    say = [f"Say '{t}' $me '{SOUNDS}\\c{i}.wav'" for i, (t, _) in enumerate(COMMANDS)]
    say += [f"Say '{t}' $others[{i} % $others.Count] '{SOUNDS}\\t{i}.wav'" for i, t in enumerate(CHATTER)]
    subprocess.run(["powershell", "-NoProfile", "-Command", MAKE + "\n".join(say)], check=True)


def sound(name, loudness):
    with wave.open(os.path.join(SOUNDS, name + ".wav")) as w:
        a = np.frombuffer(w.readframes(10 ** 8), "<i2").astype("float32").reshape(-1, w.getnchannels()).mean(1) / 32768
        n = int(len(a) * ears.RATE / w.getframerate())
        a = np.interp(np.arange(n) * w.getframerate() / ears.RATE, np.arange(len(a)), a)
    a = a[np.nonzero(np.abs(a) > 0.01)[0][0]:np.nonzero(np.abs(a) > 0.01)[0][-1]]
    return (a * loudness / np.sqrt(np.mean(a[np.abs(a) > 0.02] ** 2))).astype("float32")


def background(kind, n):
    rng, t = np.random.default_rng(1), np.arange(n) / ears.RATE
    fan = np.convolve(rng.normal(size=n), np.ones(12) / 12, "same") * 3.46
    talk = np.concatenate([sound(f"t{i}", 1) for i in range(len(CHATTER))] * 9)[:n]
    if kind == "music":                 # chords with a beat
        x = sum(np.sin(2 * np.pi * f * t) for f in (220, 277, 330, 440)) * (0.35 + 0.65 * np.exp(-(t % 0.5) * 6))
        return 0.03 * x / np.sqrt(np.mean(x * x))
    return {"quiet room": 0.002 * fan, "fan": 0.018 * fan, "loud fan": 0.035 * fan, "people talking": 0.002 * fan + 0.03 * talk,
            "people talking close by": 0.002 * fan + 0.045 * talk, "fan and people": 0.018 * fan + 0.03 * talk}[kind]


def scene(kind, voice=0.15, gap=3.5, fade=1.0):
    """The commands with `gap` seconds between them, each fading to `fade` at its end. Returns the sound and when each command ends."""
    parts, ends = [np.zeros(ears.RATE * 3, "float32")], []
    for i in range(len(COMMANDS)):
        c = sound(f"c{i}", voice)
        parts.append(c * np.linspace(1, fade, len(c), dtype="float32"))
        ends.append(sum(map(len, parts)) / ears.RATE)
        parts.append(np.zeros(int(ears.RATE * gap), "float32"))
    x = np.concatenate(parts)
    return (x + background(kind, len(x))).astype("float32"), ends


def listen(ear, x, hear):
    """What app.py does with the clips, but on the clock of the sound, so it runs faster than real time."""
    got, waiting = [], None
    for i in range(len(x) // ears.BLOCK):
        now = (i + 1) * ears.BLOCK / ears.RATE
        for c in ear.feed(x[i * ears.BLOCK:(i + 1) * ears.BLOCK], now):
            waiting = (c, hear(c.audio, True))
        if waiting:
            c, text = waiting
            if c.dead:
                waiting = None
            elif c.final or now - c.paused_at >= app.pause_needed(text):
                c.taken, waiting = True, None
                if text:
                    got.append((now, text, c.volume))
    return got


def score(got, ends, near=0.0):
    """Returns how many commands arrived alone and whole, the seconds each took, and other things taken as commands."""
    fine, delays, extra = 0, [], []
    keys = [k for _, k in COMMANDS]
    for now, text, volume in got:
        said = [i for i, k in enumerate(keys) if k in text.lower().replace("lo-fi", "lofi") and -0.5 < now - ends[i] < 20]
        if len(said) == 1 and len(text.split()) <= len(COMMANDS[said[0]][0].split()) + 3:
            fine += 1
            delays.append(now - ends[said[0]])
        elif not said and volume >= near:
            extra.append(text)
    return fine, delays, extra


if __name__ == "__main__":
    make_sounds()
    a = app.App.__new__(app.App)
    a.cfg = dict(app.DEFAULTS)
    a.load()
    kinds, bad = ["quiet room", "fan", "loud fan", "music", "people talking", "people talking close by", "fan and people"], 0
    for kind in kinds:
        x, ends = scene(kind)
        fine, delays, extra = score(listen(ears.Ears(), x, a.hear), ends)
        ok = fine >= len(COMMANDS) - (kind != "quiet room")
        bad += not ok
        print("ok " if ok else "BAD", f"{kind:24} {fine} of {len(COMMANDS)} commands, {np.mean(delays or [0]):.1f} s after the last word, {len(extra)} other", flush=True)
    print("FAILED" if bad else "all pass", flush=True)
    os._exit(bad > 0)
