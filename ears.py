"""Cuts the sound of the microphone into clips of speech. No microphone, clock or AI in here, so it can be tested with recorded sound."""
import collections, threading
import numpy as np

RATE, BLOCK = 16000, 512                # one block is 32 ms


class Speech:
    """What the microphone heard up to a pause. It is dead if the person went on talking."""
    def __init__(self, audio, paused_at, over="", final=False, peek=False, volume=0.0, around=0.0):
        self.audio, self.paused_at, self.over, self.final, self.peek = audio, paused_at, over, final, peek
        self.volume, self.around = volume, around       # how loud the speaker was, and everything just before
        self.dead = self.taken = False


class Ears:
    """Feed it one block at a time. It hands out a clip at the first short pause, so the clip is already understood
    when the pause turns out to be long enough. If the person goes on talking, a longer clip replaces it."""
    PAUSE = 0.35                        # seconds of quiet before a clip is handed out
    LONGEST, LONGEST_ASLEEP = 15, 8     # seconds: then it is handed out even without a pause
    FAR = 0.45                          # less loud than the person speaking: may be someone or something behind them
    NEARER = 2.2                        # so much louder than the clip so far: someone nearer started to speak

    def __init__(self, turn=None):
        self.turn = turn or threading.Lock()
        self.levels = collections.deque(maxlen=160)     # loudness of the last 5 seconds
        self.before, self.sent, self.around = [], None, 0.0      # around: how loud it was before the clip
        self.start()

    def start(self, clip=(), volume=()):
        self.clip, self.volume = list(clip), list(volume)
        self.loud = self.quiet = 0
        self.over = ""

    def deaf(self):
        """Forget what was heard, for example while the microphone is off."""
        if self.sent:
            self.sent.dead = True
        self.before, self.sent = [], None
        self.start()

    def hearing(self):
        return bool(self.clip) and self.sent is None

    def speaking(self, level):
        """Is this block the person speaking? Room noise is the quiet moments of the last seconds, also during a clip:
        otherwise a fan that starts suddenly counts as speech without end. In a clip, the person speaking to the laptop
        is the loudest: people or a TV behind them would otherwise hide every pause."""
        noise = min(float(np.percentile(self.levels, 15)), 0.03) if len(self.levels) > 15 else 0.004
        need = max(0.006, noise * 2.5)
        if self.clip:                   # in a quiet room this stays low, so soft last words are not lost
            need = max(need, min(self.FAR * float(np.percentile(self.volume, 90)), 1.3 * self.around))
        return level > need

    def nearer(self):
        """The clip so far was a TV or people further away, and now somebody speaks to the laptop."""
        return len(self.volume) >= 12 and float(np.median(self.volume[-4:])) > max(0.02, self.NEARER * float(np.percentile(self.volume[:-4], 90)))

    def feed(self, block, now, talking="", asleep=False):
        """`now` in seconds; `talking` is what the app itself is saying at this moment. Returns the clips that are ready."""
        out = []
        if self.sent and self.sent.taken:
            # What the person said is not noise around them.
            self.levels = collections.deque((v for v in self.levels if v < self.FAR * self.sent.volume), 160)
            self.before, self.sent = [], None
            self.start()
        level = float(np.sqrt(np.mean(block * block)))
        self.levels.append(level)
        if not self.clip:
            self.before = (self.before + [block])[-12:]
            self.loud = self.loud + 1 if self.speaking(level) else 0
            if self.loud >= 3:
                self.around = float(np.percentile(list(self.levels)[:-3] or [0], 90))
                self.start(self.before, list(self.levels)[-3:])
            return out
        self.clip.append(block)
        self.volume.append(level)
        if self.nearer():
            if self.sent:
                self.sent.dead = not self.sent.taken
                self.sent = None
            self.around = float(np.percentile(self.volume[:-4], 90))
            self.start(self.clip[-10:], self.volume[-4:])
            return out
        speech = self.speaking(level)
        self.quiet = 0 if speech else self.quiet + 1
        if talking:
            self.over = talking         # its own voice may be mixed in
            if len(self.clip) % 25 == 0:    # every 0.8 s: is someone saying "stop" or its name over it?
                out.append(Speech(np.concatenate(self.clip[-80:]), 0, talking, True, peek=True))
        seconds, pause = len(self.clip) * BLOCK / RATE, self.quiet * BLOCK / RATE
        full = seconds > (self.LONGEST_ASLEEP if asleep else self.LONGEST)
        if self.sent and speech:        # went on talking: the longer clip replaces this one
            with self.turn:
                self.sent.dead = not self.sent.taken
                if self.sent.taken:
                    self.before = []
                    self.start([block], [level])
            self.sent = None
        elif not self.sent and (pause > self.PAUSE or full):
            if seconds - pause > 0.3:
                self.sent = Speech(np.concatenate(self.clip), now - pause, self.over, full, volume=float(np.percentile(self.volume, 90)), around=self.around)
                out.append(self.sent)
                if full:
                    self.before, self.sent = [], None
                    self.start()
            elif pause > 0.9:
                self.before = []
                self.start()
        return out
