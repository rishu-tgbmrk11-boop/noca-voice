"""Knows the user's voice, so that a TV or other people cannot give commands. Everything stays on this computer.
The model is WeSpeaker's ResNet34 (CC BY 4.0), see README.md."""
import hashlib, os, threading
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
FILE = os.path.join(HERE, "voice.npz")
REPO, NAME = "Wespeaker/wespeaker-voxceleb-resnet34-LM", "voxceleb_resnet34_LM.onnx"
REVISION = "f0c48c298fd835726c27956a5d617bad7115627e"
SHA256 = "7bb2f06e9df17cdf1ef14ee8a15ab08ed28e8d0ef5054ee135741560df2ec068"
SENTENCES = ["{0}, wake up. {0}, can you hear me?", "Open YouTube and search for my favourite music.",
             "Remind me tomorrow morning to finish my project.", "What is the weather going to be like this evening?",
             "{0}, wake up.", "Open YouTube."]          # the short ones too: most commands are, and a voice sounds different in them
RATE = 16000


def model_path():
    from huggingface_hub import hf_hub_download
    try:
        path = hf_hub_download(REPO, NAME, revision=REVISION, local_files_only=True)
    except Exception:                   # not downloaded yet
        path = hf_hub_download(REPO, NAME, revision=REVISION)
    with open(path, "rb") as f:
        if hashlib.sha256(f.read()).hexdigest() != SHA256:
            raise ValueError("The voice model is not the expected file.")
    return path


def mel_filters():
    mel = lambda f: 1127 * np.log(1 + f / 700)
    edges = np.linspace(mel(20.0), mel(RATE / 2), 82)
    bins = mel(np.arange(256) * RATE / 512)[None, :]
    left, middle, right = edges[:-2, None], edges[1:-1, None], edges[2:, None]
    return np.maximum(0, np.minimum((bins - left) / (middle - left), (right - bins) / (right - middle)))


MEL, WINDOW = mel_filters(), 0.54 - 0.46 * np.cos(2 * np.pi * np.arange(400) / 399)


def features(audio):
    """80 loudness bands every 10 ms, computed as in Kaldi, which the model was trained with."""
    x = np.asarray(audio, "float64") * 32768
    if len(x) < 400:
        x = np.pad(x, (0, 400 - len(x)))
    frames = np.lib.stride_tricks.sliding_window_view(x, 400)[::160].copy()
    frames -= frames.mean(1, keepdims=True)
    frames = np.concatenate([frames[:, :1] * 0.03, frames[:, 1:] - 0.97 * frames[:, :-1]], 1) * WINDOW
    power = np.abs(np.fft.rfft(frames, 512)[:, :256]) ** 2
    f = np.log(np.maximum(power @ MEL.T, 1.1920929e-07))
    return (f - f.mean(0)).astype("float32")


class VoiceId:
    # How alike two clips must be, from 0 to 1. Short ones say less about who speaks.
    ALIKE, SHORT = 0.42, 0.34
    SURE = 0.6                          # for what would open the door to others: learning another voice, forgetting this one, listening to everyone
    SAME, SAME_SHORT = 0.53, 0.35       # so alike must the sentences of one lesson be: read by one person, one after the other, near the laptop
    MORE = 0.02                         # brothers can sound so alike that both are above ALIKE. If the other voice is known, it has to be more like the user than like that one
    OTHERS = 5

    def __init__(self, file=FILE):
        self.file, self.model, self.mine, self.lock = file, None, None, threading.Lock()
        self.before = file[:-len(".npz")] + ".before.npz"       # the voice that was known until the last lesson
        self.file_others, self.others, self.rival = file[:-len(".npz")] + ".others.npz", [], 0.0       # voices that do not count; rival: how much the last clip was like one of them
        self.load()
        try:
            with np.load(self.file_others) as f:
                self.others = [f[k] for k in sorted(f.files)]
        except (OSError, ValueError, KeyError):
            pass

    def load(self):
        try:
            with np.load(self.file) as f:
                self.mine = f["mine"]
        except (OSError, ValueError, KeyError):
            pass

    def known(self):
        return self.mine is not None

    def print_of(self, audio):
        """256 numbers that describe who is speaking, whatever the words."""
        with self.lock:
            if self.model is None:
                import onnxruntime
                o = onnxruntime.SessionOptions()
                o.intra_op_num_threads = 4
                self.model = onnxruntime.InferenceSession(model_path(), o, providers=["CPUExecutionProvider"])
            v = self.model.run(None, {"feats": features(audio[-8 * RATE:])[None]})[0][0]
        return v / np.linalg.norm(v)

    @staticmethod
    def alike(prints, v):
        whole = prints.mean(0)
        return max(float(v @ (whole / np.linalg.norm(whole))), float(np.sort(prints @ v)[-2:].mean()))

    def score(self, audio):
        """How much this sounds like the user."""
        v = self.print_of(audio)
        self.rival = max((self.alike(o, v) for o in self.others), default=0.0)
        return self.alike(self.mine, v)

    def is_me(self, audio, easier=0.0):
        s = self.score(audio)
        return s >= (self.SHORT if len(audio) < 1.6 * RATE else self.ALIKE) - easier and s > self.rival + self.MORE, s

    def surely_me(self, audio):
        s = self.score(audio)
        return s >= self.SURE and s > self.rival + self.MORE

    def fits(self, prints, one, short=False):
        """Is this the same person as in the sentences before?"""
        return not prints or float(np.mean([one @ p for p in prints])) >= (self.SAME_SHORT if short else self.SAME)

    def learn_other(self, prints):
        """A voice that does not count. Returns how clearly the two can be told apart, or None if it is the user's own: the same person a second time
        is above 0.9 and hardly differs (0.00 to 0.03), two computer voices that sound nearly the same were at 0.87 and 0.06."""
        p = np.stack(prints)
        rest = lambda m, i: np.delete(m, i, 0)
        apart = float(np.mean([self.alike(rest(self.mine, i), v) - self.alike(p, v) for i, v in enumerate(self.mine)]
                              + [self.alike(rest(p, i), v) - self.alike(self.mine, v) for i, v in enumerate(p)]))
        if apart < 0.04 or self.alike(self.mine, p.mean(0) / np.linalg.norm(p.mean(0))) > 0.89:
            return None
        self.others = [o for o in self.others if self.alike(o, p.mean(0) / np.linalg.norm(p.mean(0))) < 0.8][-(self.OTHERS - 1):] + [p]
        np.savez(self.file_others, **{f"o{i}": o for i, o in enumerate(self.others)})
        return apart

    def forget_others(self):
        self.others, self.rival = [], 0.0
        if os.path.exists(self.file_others):
            os.remove(self.file_others)

    def learn(self, prints):
        """Keep these as the user's voice. False if they do not sound like one and the same person. The voice known until now is kept, see back()."""
        p = np.stack(prints)
        if len(p) > 1 and min(float(np.delete(p, i, 0).dot(v).mean()) for i, v in enumerate(p)) < self.SAME_SHORT:
            return False
        if os.path.exists(self.file):
            os.replace(self.file, self.before)
        self.mine = p
        np.savez(self.file, mine=p)
        return True

    def back(self):
        """The voice from before the last lesson counts again, and the one of now takes its place. False if there is none."""
        if not os.path.exists(self.before):
            return False
        aside = self.before + ".aside"
        os.replace(self.before, aside)
        if os.path.exists(self.file):
            os.replace(self.file, self.before)
        os.replace(aside, self.file)
        self.load()
        return True

    def forget(self):
        self.mine = None
        self.forget_others()
        for f in (self.file, self.before):
            if os.path.exists(f):
                os.remove(f)
