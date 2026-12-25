"""A natural voice that is made on this computer (Piper). Nothing is sent anywhere, and a short answer is ready in about 0.06 s.
If it is not there, app.py uses the voice of Windows. Get it with: .venv\\Scripts\\python natural.py"""
import hashlib, os, sys, time
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
FOLDER = os.path.join(HERE, "voices")
RATE = 22050
FROM = "https://huggingface.co/rhasspy/piper-voices/resolve/97f2183611472245675bc257b5849a85ad0e853e/en/en_US/{0}/medium/en_US-{0}-medium.onnx"
# Free for everyone: joe is CC0, john is in the public domain. With the fingerprints of the files.
VOICES = {"joe": ("abf4b998e34045cbd00eaf050de2de620f81ded6eb8b85a24b022a1c2b3f08d2", "9b91a652090ffa8a49e36569afa9acc8ead2b3a22a950e8e6ca11914f3e85d56"),
          "john": ("789c6c875726e627ddee93d51d8727859abe9c091c3d141591f4b83c2072e988", "af60f177b6b550f3d7a302720c0fb89e7f94a82b5dca464775ef63b1c69ba09a")}


def path(name):
    return os.path.join(FOLDER, f"en_US-{name}-medium.onnx")


def there(name):
    return name in VOICES and os.path.isfile(path(name)) and os.path.isfile(path(name) + ".json")


def fetch(name="joe", bar=None):
    """Download a voice (63 MB) once, and make sure that it is the right file."""
    import httpx
    os.makedirs(FOLDER, exist_ok=True)
    for ending, right in zip(("", ".json"), VOICES[name]):
        to = path(name) + ending
        if os.path.isfile(to):
            continue
        got = hashlib.sha256()
        with httpx.stream("GET", FROM.format(name) + ending, follow_redirects=True, timeout=60) as r, open(to + ".part", "wb") as f:
            r.raise_for_status()
            total, done, shown = int(r.headers.get("content-length") or 0), 0, 0.0
            line = bar(total) if bar and total > 1e6 else None
            for piece in r.iter_bytes():
                got.update(piece)
                f.write(piece)
                done += len(piece)
                if line and time.time() - shown > 0.2:
                    shown = time.time()
                    line.show(done)
            if line:
                line.show(total, True)
        if got.hexdigest() != right:
            os.remove(to + ".part")
            raise ValueError("The downloaded voice is not the expected file. Nothing was kept.")
        os.replace(to + ".part", to)


class Natural:
    def __init__(self, name="joe"):
        try:
            from piper_tts import PiperVoice
        except ImportError:             # its name until version 2
            from piper import PiperVoice
        self.voice = PiperVoice.load(path(name))
        self.make("Yes?")               # the first time takes longer

    def make(self, text):
        """The words as sound, 22050 values a second."""
        parts = [c.audio_float_array for c in self.voice.synthesize(text)]
        return np.concatenate(parts).astype("float32") * 0.85 if parts else np.zeros(0, "float32")


if __name__ == "__main__":
    for one in sys.argv[1:] or ["joe"]:
        fetch(one)
        print(f"The voice {one} is there.")
