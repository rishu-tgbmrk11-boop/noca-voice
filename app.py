"""Voice agent as a tray app: tell it to wake up, give commands, tell it to go to sleep."""
import atexit, difflib, faulthandler, json, os, queue, re, shutil, subprocess, sys, threading, time, tkinter as tk, traceback
from multiprocessing.connection import Listener
import ctypes, ctypes.wintypes
import numpy as np
import sounddevice as sd
import brain, clock, core, ears, hands, instant, microphone, natural, qr, remote, skills, speaker, takeover, usage, voiceid
from faster_whisper.vad import VadOptions, get_speech_timestamps
from core import HERE, CREDS, log

CONFIG = os.path.join(HERE, "config.json")
DEFAULTS = {"name": "Jarvis", "language": "en", "model": "sonnet", "effort": "", "auto_sleep_seconds": 120, "sounds": True,
            "only_my_voice": True, "mouse_takeover": True, "voice": "joe", "stay_awake": False}      # the first of these works once it has learned your voice
RATE, BLOCK = 16000, 512
ASLEEP, AWAKE, WORKING = "asleep", "awake", "working"
COLORS = {ASLEEP: "#6b7280", AWAKE: "#22c55e", WORKING: "#f59e0b"}
NOISE = {"you", "thank you", "thanks for watching", "bye", "thank you for watching", "okay", "ok", "hmm", "yeah", "so", "oh"}
FILLER = {"hey", "hi", "hello", "ok", "okay", "yo", "please", "bro"}
WAKE = "wake up"
_THIS = r"(?:this|my|your|the) (?:laptop|computer|pc)"
LINK = re.compile(rf"(?:let|allow) my phone (?:to )?(?:control|use) {_THIS}|(?:i want to )?(?:control|use) {_THIS} (?:from|with|through|by) my phone|(?:link|pair) my phone(?: app)?(?: (?:to|with) {_THIS})?|use my phone as (?:a |my )?remote(?: control)?")
UNLINK = re.compile(r"(?:forget|unlink|remove) (?:my |the |all )*(?:linked )?phones?")
# Teaches Whisper the name. From unclear sounds it can repeat these words, so none of them may wake it or be a command.
HINT = "{0}, hello. {0}, thanks. {0}, okay."
REST = {"sleep", "rest", "jao", "ja"}
REST_WORDS = REST | set("go to and now you can just please a take again back okay ok so good night i will i'll tell when wake up for some time the until call hope want need it's sleeping".split())
THANKS = {"fine", "nice", "great", "cool", "thank", "you", "thanks", "so", "very", "much", "okay", "ok", "bye", "good"}


def wants_rest(text):
    """True when it plainly means "go to sleep", so it can be done at once. Claude decides the unclear ones: see SLEEP in core.py."""
    w = words(text)
    return bool(w) and set(w) <= REST_WORDS and bool(REST & set(w[:5])) and (not {"jao", "ja"} & set(w) or "so" in w)


STOP = re.compile(r"^(stop|cancel|stop it|stop that|stop now|leave it|ruko|ruk jao)$")
# During a task also these. Only then: at other times "cancel this" may mean a button.
HALT = re.compile(r"^(?:(?:no|please|just|and|bro|man|stop) )*(?:(?:stop|cancel|leave|forget|abort)(?: doing)?(?: it| that| this| everything| about it| about that)?(?: (?:(?:the|this|that|your) )?(?:task|work|job))?"
                  r"|(?:don't|do not|dont) (?:do|continue|open)(?: it| this| that| anything)?(?: (?:the|this|that)? ?(?:task|work|job))?|never ?mind|rehne do|mat karo|band karo)"
                  r"(?: now| please| right now| anymore| bro| man)*$")
BUSY_WITH = re.compile(r"^(?:(?:hey|so|and|but|man|bro|please) )*(?:what (?:are|were) you doing|what(?:'s| is) (?:happening|going on|taking so long)|what happened|tell me what happened|how far are you"
                       r"|are you (?:stuck|working|doing it)|why (?:is it|are you) (?:taking so long|so slow|stuck))(?: now| man| bro| right now| exactly| there)*$")
RENAME = re.compile(r"^(?:from now(?: on)? )?(?:change your name to|your (?:new )?name is(?: now)?|i will call you|i'll call you|rename yourself to)\s+(.+)$")


# Done without the AI, but only when the whole of it was said: "volume to 4" may become "volume to 40".
WHOLE = re.compile(r"(?:(?:please|can you|could you|now|hey|ok|okay|bro|bhai|just) )*(?:(?:set |turn |put |make |increase |decrease |lower )?(?:up |down )?(?:the |my )?(?:volume|sound)|louder|quieter|make it (?:louder|quieter)|mute|unmute|pause|resume|stop|cancel"
                   r"|next|skip|play the next|(?:set |start )?(?:a |the )?timer|(?:how much |what is |what's |check )?(?:my |the )?battery|what(?: is|'s)? (?:the |today's )?(?:time|day|date)|\d|(?:what is|what's|how much is|calculate|work out) \d"
                   r"|scroll|click|press|tap|type|minimi|maximi|restore|switch|close|new tab|go back|again|once more|(?:take|make) (?:a )?screenshot|show (?:me )?(?:my |the )?(?:phone|screen|desktop)|find my phone|ring|check|are you|lock|good (?:morning|night)|(?:run|do) (?:a )?self ?check|(?:make|save|create|write) (?:me )?(?:a |the )?(?:problem |error |bug )?report)\b")


class Live:
    """A command while the user is still speaking it, into the phone. What it is so far, and whether that is all."""
    def __init__(self, text):
        self.text, self.over, self.redo, self.news = text, False, False, threading.Condition()

    def tell(self, text, over):
        with self.news:
            self.text, self.over = text, over
            self.news.notify_all()

    def rest(self, text, given_up):
        """Wait until there is more than this text, or it is all."""
        with self.news:
            while not self.over and skills.plain(self.text) == skills.plain(text) and not given_up():
                self.news.wait(0.2)


def words(text):
    return re.findall(r"[^\W_]+(?:'[^\W_]+)?", text.lower())


def split_name(text, name):
    """Return (was the name said near the start or as the last word, the rest of the sentence)."""
    w, n = words(text), words(name)
    k = len(n)
    for i in range(len(w) - k + 1):
        if (i <= 2 or i + k == len(w)) and difflib.SequenceMatcher(None, " ".join(w[i:i + k]), " ".join(n)).ratio() >= 0.8:
            rest = w[:i] + w[i + k:]
            while rest and rest[0] in FILLER:
                rest = rest[1:]
            return True, " ".join(rest)
    while w and w[0] in FILLER:
        w = w[1:]
    return False, " ".join(w)


def says_wake(text, name):
    """True when it plainly means "wake up", also repeated or slightly misheard. Claude decides the unclear ones: see asks_to_wake."""
    named, rest = split_name(text, name)
    if not named:
        return False
    while split_name(rest, name)[0]:
        rest = split_name(rest, name)[1]
    said, want = "".join(w for w in rest.split() if w not in ("please", "now", "it's", "waking", "time", "to", "bro", "bhai", "yaar", "man")), WAKE.replace(" ", "")
    times = max(1, round(len(said) / len(want)))
    return difflib.SequenceMatcher(None, said, want * times).ratio() >= 0.8


CALLING = re.compile(r"(?:(?:please |now |can you |just )*(?:listen|wake|get up|come back|suno|utho|uth jao)(?: to me| now| please| up)*"
                     r"|(?:are you|you) (?:there|listening|awake|sleeping|asleep|hearing me|listening to me)|(?:can|do) you (?:hear|listen to) me"
                     r"|why (?:are you not|aren't you|you are not|you're not) (?:responding|listening|answering|replying|waking up|working)(?: to me| anymore| me)*"
                     r"|where are you)")


def without_name(text, name):
    named, rest = split_name(text, name)
    while named:
        named, rest = split_name(rest, name)
    return rest


def is_calling(text, name):
    """True for the usual ways to ask whether it is there: "listen", "can you hear me", "why are you not responding"."""
    rest = without_name(text, name)
    return re.fullmatch(f"(?:{CALLING.pattern} ?)+", rest) is not None


def starts_with_name(text, name):
    w = words(text)
    while w and w[0] in FILLER:
        w = w[1:]
    k = len(words(name))
    return len(w) >= k and split_name(" ".join(w[:k]), name)[0]


def after_wake(text, name):
    """The command in "Jarvis, wake up and open YouTube". Empty if there is none."""
    m = re.match(r"(.{0,40}?)\bwake ?up\b[\s,.!]*(?:(?:and|then|please|now|bro|bhai)\b[\s,.!]*)*(.*)$", text.strip(), re.I | re.S)
    if not m or not starts_with_name(m[1], name) or without_name(m[1], name):
        return ""
    w = words(m[2])                     # "wake up at six" and "wake up my brother" are not commands for it
    if len(w) < 2 or w[0] in ("at", "in", "on", "my", "me", "him", "her", "them", "call", "alarm", "it's", "it", "is") or split_name(m[2], name)[0]:
        return ""
    return m[2].strip()


def called_later(text, name):
    """True when a clear call comes after other words, as in "why is it not working, Jarvis, wake up"."""
    w, k = words(text), len(words(name))
    for i in range(1, len(w) - k + 1):
        end = " ".join(w[i:])
        if starts_with_name(end, name) and w[i] not in FILLER and (says_wake(end, name) or is_calling(end, name)):
            return without_name(end, name) != ""
    return False


def decide(state, text, name, asking=False):
    """Turn what was heard into (action, detail). Pure, so it can be tested without a microphone."""
    named, rest = split_name(text, name)
    if asking:                          # needs the name, so a video or another person can't approve
        if named and re.fullmatch(r"(yes|yeah|yep|haan|allow|yes (allow|do it|go ahead|please)|go ahead|do it)", rest):
            return "yes", ""
        # Anything else said to it by name means no: "no" is easily misheard as "know"
        return ("no", "") if (named and rest) or STOP.match(rest) else ("ignore", "")
    if state == WORKING:
        if STOP.match(rest) or HALT.match(rest):
            return "stop", ""
        if named and not without_name(text, name):      # only its name, perhaps misheard: never a reason to stop
            return "wake", ""
        if wants_rest(rest):
            return "sleep", ""
        if BUSY_WITH.match(rest) or (named and is_calling(text, name)):
            return "status", ""
        # Anything else joins the running task: a correction, an addition or a question
        return ("ignore", "") if not named and (rest in NOISE or set(rest.split()) <= THANKS) else ("add", text.strip())
    if state == ASLEEP:
        if says_wake(text, name) or (starts_with_name(text, name) and is_calling(text, name)) or called_later(text, name):
            return "wake", ""
        if after_wake(text, name):
            return "wake and run", after_wake(text, name)
        if starts_with_name(text, name) and not without_name(text, name):       # its name alone does not wake it, but it says why
            return "asleep", ""
        # Only words said to it by name are worth asking about.
        return ("maybe wake", text.strip()) if named and rest and not wants_rest(rest) else ("ignore", "")
    if wants_rest(rest):
        return "sleep", ""
    if STOP.match(rest):                # nothing is running
        return "ignore", ""
    if named and (not rest or says_wake(text, name) or (starts_with_name(text, name) and is_calling(text, name))):  # already awake: it just answers
        return "wake", ""
    m = RENAME.match(rest)
    if m:
        return "rename", " ".join(m.group(1).split()[:2]).title()
    if not named and (rest in NOISE or set(rest.split()) <= THANKS):
        return "ignore", ""
    return "run", text.strip()


VERBS = set("open close play pause search save undo go scroll type click start show next back".split())
UNFINISHED = set("and or to the a an of for with in on at then but my is are so because if that into from by about like also i it's".split())


AT_ONCE = re.compile(r"^(?:scroll (?:up|down)|again|next tab|previous tab|go back|undo|pause|louder|quieter)$")


def pause_needed(text):
    """Seconds of silence that mean the sentence is over: longer when it stops in the middle."""
    w = words(text)
    if STOP.match(" ".join(w)) or AT_ONCE.match(" ".join(w)):
        return 0.4                      # nobody says more after these, and they should feel immediate
    return 1.1 if not w or w[-1] in UNFINISHED or text.rstrip().endswith(("...", "…", ",", "-")) else 0.6


def without_echo(text, spoken, name=""):
    """Remove the app's own voice, heard back through the microphone. Returns "" if nothing else was said."""
    heard, own = words(text), words(spoken)
    if not own or not heard:
        return text
    keep = [True] * len(heard)
    for m in difflib.SequenceMatcher(None, heard, own, autojunk=False).get_matching_blocks():
        if m.size >= 2 or (m.size and len(own) == 1):
            keep[m.a:m.a + m.size] = [False] * m.size
    left = [w for w, k in zip(heard, keep) if k]
    run = max((len(r) for r in "".join("x" if k else " " for k in keep).split()), default=0)
    if len(left) == len(heard):
        # Misheard echo still sounds alike. A clear "stop" always counts.
        same = difflib.SequenceMatcher(None, " ".join(heard), " ".join(own)).ratio()
        if STOP.match(" ".join(heard)) or name in heard:
            return text
        return text if same <= 0.6 and (len(heard) >= 3 or heard[0] in VERBS) else ""
    # One or two odd words are misheard echo ("km" comes back as "kilometers"); three in a row are a person.
    return " ".join(left) if run >= 3 or name in left or STOP.match(" ".join(left)) else ""


def speakable(text):
    """An answer as a person would say it: no web addresses, lists of sources or formatting."""
    lines = [l for l in text.split("\n") if not re.fullmatch(r"\W*(sources?|links?)\W*|[\s\-*\d.]*\[[^\]]*\]\(http[^)]*\)\W*", l, re.I)]
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", "\n".join(lines))
    text = re.sub(r"\(?https?://[^\s)]+\)?", "", text)
    return re.sub(r"[*_#`>\[\]]", "", text).strip()[:500]


class Voice(threading.Thread):
    """Speaks replies: with the natural voice if it is there, else with the one of Windows."""
    def __init__(self, name="windows"):
        super().__init__(daemon=True)
        self.name, self.natural = name, None
        self.q, self.busy, self.cancel, self.quiet_until, self.text = queue.Queue(), False, False, 0, ""
        self.speaker = speaker.Speaker()
        self.hushed = False             # told to be quiet: the rest of this answer is not spoken either
        self.silent = False             # it works for somebody who is not here

    def say(self, text, part=False):
        """part: a piece of an answer that is still being written."""
        text = speakable(text)
        if text and not self.silent and not (part and self.hushed):
            self.q.put(text)

    def hush(self):
        self.hushed = True
        while True:
            try:
                self.q.get_nowait()
            except queue.Empty:
                break
        self.cancel = True

    def talking(self):
        return self.busy or not self.q.empty() or time.time() < self.quiet_until

    LOUDNESS = 100                      # 0 in the tests

    def load_voice(self):
        name, self.natural = self.name, None
        if natural.there(name):
            try:
                self.natural = natural.Natural(name)
            except Exception as e:
                log("ERROR", f"natural voice: {type(e).__name__} {e}")
        return name

    def make(self, voice, text):
        """The sentence as sound, without silence around it."""
        if self.natural:
            try:
                a = self.natural.make(text)
                loud = np.nonzero(np.abs(a) > 0.005)[0]
                return a[max(0, loud[0] - 400):loud[-1] + 2500] * self.LOUDNESS / 100 if len(loud) else a[:0]
            except Exception as e:
                log("ERROR", f"natural voice: {type(e).__name__} {e}")
                self.natural = None
        import comtypes.client
        stream, kind = comtypes.client.CreateObject("SAPI.SpMemoryStream"), comtypes.client.CreateObject("SAPI.SpAudioFormat")
        kind.Type = 22                  # 22 kHz, 16 bit, mono
        stream.Format = kind
        voice.AudioOutputStream = stream
        voice.Speak(text)
        a = np.frombuffer(bytes(stream.GetData()), "<i2").astype("float32") / 32768
        loud = np.nonzero(np.abs(a) > 0.005)[0]
        return a[max(0, loud[0] - 1000):loud[-1] + 2500] * self.LOUDNESS / 100 if len(loud) else a[:0]

    def run(self):
        import comtypes, comtypes.client
        comtypes.CoInitialize()
        voice, loaded = comtypes.client.CreateObject("SAPI.SpVoice"), self.load_voice()
        while True:
            text = self.q.get()
            if loaded != self.name:         # "use the Windows voice"
                loaded = self.load_voice()
            self.busy, self.cancel = True, False
            # Sentences of one answer follow each other, and the microphone may hear several of them.
            self.text = (self.text + " " + text if time.time() < self.quiet_until + 2 else text)[-1500:]
            try:
                sound = self.make(voice, text)
                if not self.cancel:
                    # Played by ourselves: Windows' own voice says it is finished only two seconds after the last word,
                    # and never, if it is told to stop more than once.
                    self.speaker.play(sound)
                    end = time.time() + len(sound) / speaker.RATE + 3       # never wait forever
                    while self.speaker.sounding() and time.time() < end and not self.cancel:
                        time.sleep(0.02)
                    self.speaker.stop()
            except Exception as e:
                log("ERROR", f"voice: {type(e).__name__} {e}")
                self.speaker.close()
            self.quiet_until = time.time() + 0.4
            self.busy = False


class App:
    def __init__(self):
        self.cfg = dict(DEFAULTS)
        if os.path.exists(CONFIG):
            with open(CONFIG, encoding="utf-8") as f:
                self.cfg.update(json.load(f))
        self.state, self.line, self.muted = ASLEEP, "Starting...", False
        self.told_asleep = 0
        self.chiming = 0.0              # until when the microphone hears our own soft sound
        self.ignored = 0                # how often it heard words while asleep that were not for it
        self.last, self.server, self.pending = time.time(), None, None
        self.starting, self.command = threading.Lock(), ""
        self.remote = remote.Remote(self, self.cfg.get("relay"))        # commands from the user's own phone
        self.me, self.lesson = voiceid.VoiceId(), None  # lesson: the clips so far, while it learns the user's voice
        self.told_stranger, self.taken = 0, False
        self.mouse = takeover.TakeOver()
        self.looked = 0                 # when it last looked for reminders
        self.want_box, self.wordless = threading.Event(), False
        self.doing = ""                 # the last action it started
        self.progress = ""              # where a long task is, from Claude's own plan
        self.near = 0.0                 # how loud the user speaks
        self.quiet_since, self.patience = time.time(), 20
        self.agent, self.voice = core.Agent(self.cfg["model"], self.show_step, self.speak_part, self.restart_controller, self.trouble, self.cfg["effort"]), Voice(self.cfg["voice"] if self.cfg["language"] == "en" else "windows")
        self.clips, self.turn = queue.Queue(), threading.Lock()
        self.ears = ears.Ears(self.turn)
        self.voice.start()

    # ---- hearing ----
    def load(self):
        site = os.path.join(HERE, ".venv", "Lib", "site-packages", "nvidia")
        for lib in ("cublas", "cudnn"):
            path = os.path.join(site, lib, "bin")
            if os.path.isdir(path):
                os.environ["PATH"] = path + os.pathsep + os.environ["PATH"]
                os.add_dll_directory(path)
        from faster_whisper import WhisperModel as Model

        def WhisperModel(name, **kw):
            try:                        # checking for updates online made loading take over a minute
                return Model(name, local_files_only=True, **kw)
            except Exception:           # not downloaded yet
                return Model(name, **kw)
        try:                            # graphics card: fast enough for the large, more accurate model
            self.good = WhisperModel("large-v3-turbo", device="cuda", compute_type="int8_float16")
            list(self.good.transcribe(np.zeros(RATE, "float32"), language="en")[0])
            # The large model invents sentences from noise, so the small one listens for the name.
            self.fast = WhisperModel("base.en" if self.cfg["language"] == "en" else "base", device="cuda", compute_type="int8_float16")
            list(self.fast.transcribe(np.zeros(RATE, "float32"), language=self.cfg["language"])[0])
            self.device = "graphics card"
        except Exception as e:          # no usable NVIDIA card: slower, but still works
            log("ERROR", f"graphics card not used for speech: {e}")
            self.fast = WhisperModel("base.en" if self.cfg["language"] == "en" else "base", device="cpu", compute_type="int8", cpu_threads=4)
            self.good = WhisperModel("small", device="cpu", compute_type="int8", cpu_threads=8)
            self.device = "processor"

    def chime(self):
        """A soft sound the moment a command was understood, so you know it heard you before it answers."""
        if not self.cfg["sounds"] or self.voice.talking():
            return
        t = np.arange(int(speaker.RATE * 0.12)) / speaker.RATE
        tone = 0.12 * np.sin(2 * np.pi * np.where(t < 0.05, 660, 990) * t) * np.minimum(1, np.minimum(t, t[::-1]) / 0.01)

        def play():
            self.chiming = time.time() + 2      # opening the line may take a moment
            try:
                self.voice.speaker.play(tone)
                while self.voice.speaker.sounding():
                    time.sleep(0.01)
            except Exception as e:
                log("ERROR", f"sound: {e}")
            self.chiming = time.time() + 0.25
        threading.Thread(target=play, daemon=True).start()

    def hear(self, audio, good, once=False):
        # Silence at both ends, and no silence filter: that filter cut off a name said right at the start.
        pad = np.zeros(RATE // 2, "float32")
        audio = audio * min(6.0, max(1.0, 0.3 / max(1e-4, float(np.abs(audio).max()))))     # some microphones are quiet; more would turn hiss into words
        audio = np.concatenate([pad, audio, pad])
        if not get_speech_timestamps(audio, VadOptions(threshold=0.4, min_speech_duration_ms=120)):
            return ""                   # no human voice in it
        hint = HINT.format(self.cfg["name"])

        def write(model, hint, once):
            segs, _ = model.transcribe(
                audio, language=self.cfg["language"], beam_size=5 if model is self.good else 1, condition_on_previous_text=False,
                # On mixed voices Whisper can repeat itself without end, then retry five times: nobody says over 10 word parts a second.
                max_new_tokens=int(20 + 10 * len(audio) / RATE), temperature=0 if once else [0, 0.4, 0.8], initial_prompt=hint)
            return " ".join(s.text.strip() for s in segs if s.no_speech_prob < 0.5).strip()
        text = write(self.good if good else self.fast, hint, once)
        if good and self.cfg["language"] == "en" and re.search("[ðþæ]", text.lower()):
            return self.hear(audio, False, once)    # from unclear English, the large model sometimes makes Icelandic
        said, hinted = " ".join(words(text)), " ".join(words(hint))
        if len(said.split()) > 2 and said in hinted:
            return ""
        # The hint also makes it hear its name where nobody said it: that woke it up. Without the hint it then hears nothing at all.
        doubt = set(said.split()) <= set(hinted.split()) if good else split_name(text, self.cfg["name"])[0]
        return "" if said and doubt and not write(self.fast, None, True) else text

    def show_phone(self):
        try:
            skills.show_phone()
        except ValueError:
            self.voice.say("No phone is connected. Say: connect my phone.")

    def microphone(self):
        """Listen all the time, also while the app works or talks, and queue the clips of speech."""
        failed, way, silent, devices = 0, 0, set(), ()       # silent: the ways that gave no sound at all
        while True:
            name = microphone.WAYS[way]
            try:
                blocks, alive, looked = queue.Queue(), microphone.Alive(), 0
                if devices is None:             # only this makes the sound system see what is connected now
                    self.voice.speaker.close()
                    sd._terminate()
                    sd._initialize()
                devices = speaker.default_devices()
                with microphone.open_stream(name, blocks.put):
                    self.ears = ears.Ears(self.turn)
                    log("APP", f"microphone: {name}")
                    while True:
                        block = blocks.get(timeout=5)
                        if failed:
                            log("APP", "the microphone works again")
                            back, failed = failed >= len(microphone.WAYS) and way > 0 and microphone.WAYS[0] not in silent, 0
                            if back:        # there was none at all, so this is only the way whose turn it was: start with the best one again
                                way = -1
                                break
                        ok = alive.check(block)
                        if ok:
                            silent.clear()
                        elif ok is False and not self.muted and name not in silent:
                            silent.add(name)
                            log("ERROR", f"microphone: the way {name!r} gives no sound at all")
                            if len(silent) < len(microphone.WAYS):
                                break           # try the next way
                            self.line = "Your microphone gives no sound at all. Is it switched off or muted?"
                            self.voice.say("I can't hear anything. Your microphone gives no sound at all.")
                        looked += 1
                        if looked % 150 == 0 and speaker.default_devices() != devices:      # about every 5 seconds
                            log("APP", "another microphone or speaker was connected")
                            devices, way = None, -1
                            silent.clear()
                            break
                        if time.time() < self.chiming:      # our own soft sound must not count as somebody speaking
                            block = np.zeros_like(block)
                        talking = self.voice.talking()
                        # Asleep or asking for permission, it must never react to its own voice saying the name or "yes",
                        # and never learn its own voice instead of the user's.
                        if self.muted or (talking and (self.state == ASLEEP or self.pending or self.lesson is not None)):
                            self.ears.deaf()
                            continue
                        for clip in self.ears.feed(block, time.time(), self.voice.text if talking else "", self.state == ASLEEP):
                            self.clips.put(clip)
                way = (way + 1) % len(microphone.WAYS)
            except Exception as e:              # microphone unplugged, laptop resumed from sleep, or this way does not exist here
                self.ears.deaf()
                failed += 1
                if failed in (1, 10) or failed % 100 == 0:
                    log("ERROR", f"microphone ({name}): {type(e).__name__} {e}")
                if failed == 2 * len(microphone.WAYS):
                    self.line = "I can't use the microphone. Is it plugged in, and allowed in Windows Settings > Privacy > Microphone?"
                way = (way + 1) % len(microphone.WAYS)
                time.sleep(0.2 if failed < len(microphone.WAYS) else 3)
                devices = None                  # otherwise it never sees a microphone that was plugged in later

    # ---- deciding ----
    def brain(self):
        began = time.time()
        os.makedirs(os.path.join(HERE, "logs"), exist_ok=True)
        stuck = open(os.path.join(HERE, "logs", "stuck.log"), "w")     # shows where, if starting ever hangs
        faulthandler.dump_traceback_later(90, file=stuck)
        try:
            hands.loading.start()       # the list of installed apps
            self.load()
            self.ensure_controller()
        except (Exception, SystemExit) as e:
            log("ERROR", f"start: {e}")
            self.line = "Could not start. See the log."
            self.voice.say("I could not start. Please check the log.")
            return
        faulthandler.cancel_dump_traceback_later()
        if not brain.chosen() and not shutil.which("claude"):
            log("ERROR", "Claude Code is not installed")
            self.line = "Claude Code is missing. Install it from code.claude.com, sign in, and start me again. Without a Claude plan, see \"Free key\" in the README."
            self.voice.say("Claude Code is not installed yet. Please install it, sign in, and start me again.")
            return
        log("APP", f"ready in {time.time() - began:.0f}s, speech on the {self.device}")
        self.line = f'Say "{self.cfg["name"]}, {WAKE}" to wake me'
        self.remote.begin()
        self.voice.say(f"{self.cfg['name']} is ready. Say my name and {WAKE}.")
        if getattr(self, "crashed", False):
            log("APP", "the last run ended with a crash")
            self.line += ". I crashed the last time. Right-click my icon and choose \"Save a problem report\"."
        threading.Thread(target=self.microphone, daemon=True).start()
        while True:
            self.reassure()
            self.due()
            self.keep_line_open()
            try:
                speech = self.clips.get(timeout=1)
            except queue.Empty:
                if self.state == AWAKE and not self.voice.talking() and time.time() - self.last > self.cfg["auto_sleep_seconds"]:
                    self.sleep(quiet=True)
                continue
            try:
                if not speech.dead:
                    self.handle(speech.audio, speech)
            except Exception as e:
                log("ERROR", f"handling speech: {e}")

    def finished(self, speech, text):
        """Wait until the pause is long enough for these words. False if the person went on talking."""
        while not speech.final and time.time() - speech.paused_at < pause_needed(text):
            if speech.dead:
                return False
            time.sleep(0.02)
        with self.turn:
            speech.taken = not speech.dead
        return speech.taken

    def handle(self, audio, speech=None):
        name = self.cfg["name"]
        if speech and speech.peek:
            if self.voice.talking():
                left = without_echo(self.hear(audio, good=False, once=True), speech.over, name.lower())
                if split_name(left, name)[0] or re.search(r"\b(stop|cancel|ruko)\b", left.lower()):
                    self.voice.hush()       # the rest is understood at the pause
            return
        with clock.part("speech to text", sound=round(1000 * len(audio) / RATE)):
            text = self.hear(audio, good=self.state != ASLEEP and not self.pending)
        if speech:
            if not self.finished(speech, text):
                return
            if speech.over:
                text = without_echo(text, speech.over, name.lower())
        if not text:
            if self.state == AWAKE:
                log("HEARD", f"no clear words ({len(audio) / RATE:.1f}s, loudness {speech.volume if speech else 0:.3f}{', while talking' if speech and speech.over else ''})")
                if len(audio) > RATE:
                    self.line = "I heard something, but no clear words."
            return
        if self.lesson is not None:
            self.learn(audio, text)
            return
        me, how = self.sounds_like_me(audio, speech, text)
        if speech and self.only_me():
            clock.note("whose voice", 0, alike=round(float(how), 2), other=round(float(getattr(self.me, "rival", 0)), 2), seconds=round(len(audio) / RATE, 1), taken=bool(me))
        if not me:
            self.stranger(text, how)
            return
        if not self.only_me() and self.not_near(speech, text):
            log("HEARD", f"someone further away: {text}")
            self.line = f'That sounded far away. If it was you, start with "{name}".'
            return
        if speech and speech.over and self.state == AWAKE and STOP.match(split_name(text, name)[1]):
            self.voice.hush()           # "stop" said over its answer only means: stop talking
            return
        action, detail = decide(self.state, text, name, bool(self.pending))
        if self.remote.now and action in ("run", "add", "status", "sleep", "rename") and not split_name(text, name)[0]:
            log("HEARD", "somebody near the laptop, while a command from the phone runs")      # mostly the same words, understood in another way
            return
        if action in ("run", "add", "wake and run") and self.remote.echo(split_name(detail, name)[1]):
            log("HEARD", "the same command that just came from the phone")
            return
        if action == "maybe wake":      # Claude needs some seconds: keep listening meanwhile
            threading.Thread(target=self.maybe_wake, args=(detail, starts_with_name(text, name), speech), daemon=True).start()
            return
        if action == "asleep":
            self.say_asleep()
            return
        if action == "ignore":
            if self.state == ASLEEP:    # not meant for the agent: never logged
                self.ignored += 1
            elif self.state == AWAKE:
                log("HEARD", f"not a command: {text}")
            return
        if speech and speech.volume and action not in ("yes", "no"):    # this is how loud the user is
            self.near = speech.volume if "wake" in action or not self.near else 0.7 * self.near + 0.3 * speech.volume
        if action == "wake and run":
            self.wake("heard: " + text, quiet=True)
            action = "run"
        self.last = time.time()
        self.voice.hush()               # you spoke, so it stops talking
        if action in ("run", "add", "status"):
            self.voice.hushed = False   # the coming answer is a new one
        while action == "add" and not self.agent.add(detail):
            if self.state != WORKING:
                action = "run"          # the task ended a moment ago
            time.sleep(0.02)
        if action == "run":
            said = self.about_voices(split_name(detail, name)[1], audio)
            if said is not None:
                if said:
                    self.line = said
                    self.voice.say(said)
                return
        if action in ("run", "add"):
            self.chime()
        if action in ("yes", "no"):
            self.answer(action == "yes")
        elif action == "add":
            self.line = "You: " + detail
        elif action == "stop":
            self.stop()
        elif action == "status":
            self.say_busy()
        elif action == "wake":
            if self.state != ASLEEP:    # the command often follows at once: do not talk over it
                self.line = "Listening..."
                self.chime()
            else:
                self.wake("heard: " + text)
        elif action == "sleep":
            if self.state == WORKING:
                self.stop()
                while self.state == WORKING:
                    time.sleep(0.02)
            self.sleep()
        elif action == "rename":
            self.rename(detail)
        elif action == "run":
            self.start(detail)

    # ---- whose voice it is ----
    def only_me(self):
        return self.cfg["only_my_voice"] and self.me.known()

    def sounds_like_me(self, audio, speech, text):
        """(yes or no, how much). Anyone may say "stop"."""
        if not speech or not self.only_me() or STOP.match(split_name(text, self.cfg["name"])[1]):
            return True, 1.0
        try:                            # its own voice may be mixed in when it is talking
            return self.me.is_me(audio, easier=0.1 if speech.over else 0)
        except Exception as e:          # never lock the user out because of a broken model
            log("ERROR", f"voice check: {e}")
            return True, 0.0

    def stranger(self, text, how):
        name = self.cfg["name"]
        if self.state == ASLEEP and not split_name(text, name)[0]:
            self.ignored += 1
            return
        log("HEARD", f"not the user's voice ({how:.2f})")     # not the words: they are somebody else's
        self.line = 'That did not sound like you. If it was, say it again a little longer, or click my icon.'
        if split_name(text, name)[0] and time.time() - self.told_stranger > 60:
            self.told_stranger = time.time()
            self.voice.say("That didn't sound like you.")

    def start_lesson(self, by_hand=False, other=False):
        """by_hand: from the menu of its icon, so somebody sits at the laptop. Otherwise only the voice that it knows may go on.
        other: it is somebody else who reads, and that voice will not count."""
        self.lesson, self.state, self.last, self.lesson_other = [], AWAKE, time.time(), other
        self.lesson_of, self.wrong_reader = None if by_hand or other or not self.me.known() else self.me, 0
        self.ask_sentence("Okay. Now the other person reads, and I will not listen to that voice." if other else "Okay, I will learn your voice. Please read this aloud.")

    def surely_me(self, audio):
        """For what decides who may command it. Nobody but the known voice may change that by speaking, also while it listens to everyone."""
        if not self.me.known():
            return True
        try:
            return self.me.surely_me(audio)
        except Exception as e:
            log("ERROR", f"voice check: {e}")
            return False

    def ask_sentence(self, first=""):
        s = voiceid.SENTENCES[len(self.lesson)].format(self.cfg["name"])
        self.line = f"{len(self.lesson) + 1} of {len(voiceid.SENTENCES)}. Please read aloud:\n{s}"
        self.voice.say(f"{first} {s}")

    def learn(self, audio, text):
        self.last = time.time()
        want, said = words(voiceid.SENTENCES[len(self.lesson)].format(self.cfg["name"])), words(text)
        if STOP.match(" ".join(said)):
            self.lesson, self.line = None, "Okay, I did not learn it."
            self.voice.say(self.line)
        elif difflib.SequenceMatcher(None, want, said).ratio() < 0.5:
            self.ask_sentence("I heard something else. Please read this again.")
        else:
            one = self.me.print_of(audio)
            if not self.me.fits(self.lesson, one, short=len(want) < 5) or self.lesson_of and not self.me.is_me(audio)[0]:
                self.wrong_reader += 1
                log("APP", "another voice read a sentence of the lesson")
                if self.wrong_reader < 3:
                    self.ask_sentence("That was another voice. Only one person may read. Please read this again.")
                    return
                self.lesson, self.line = None, "I keep hearing different voices, so I changed nothing. To teach me again, click my icon and choose: Learn my voice again."
                self.voice.say(self.line)
                return
            self.lesson.append(one)
            if len(self.lesson) < len(voiceid.SENTENCES):
                self.ask_sentence("Good. Next.")
                return
            prints, self.lesson = self.lesson, None
            if self.lesson_other:
                apart = self.me.learn_other(prints)
                if apart is None:
                    self.line = "That was your own voice, so I changed nothing. The other person has to read."
                else:
                    self.save("only_my_voice", True)
                    log("APP", f"learned a voice that does not count (apart: {apart:.2f})")
                    self.line = "Done. I will not listen to that voice." if apart > 0.12 else "Done. But your voices are very much alike, so I may still mix you up."
            elif self.me.learn(prints):
                self.save("only_my_voice", True)
                log("APP", "learned the user's voice")
                self.line = 'Done. Now I only listen to you. Say "listen to everyone" to change that.'
            else:
                self.line = 'Those did not sound like one person. In a quieter place, say "learn my voice" again.'
            self.voice.say(self.line)

    def about_voices(self, command, audio=None):
        """"Learn my voice", "listen to everyone", "only listen to me", "forget my voice". Returns what to say, or None."""
        t = " ".join(w for w in words(command) if w not in FILLER)
        m = re.fullmatch(r"(?:use|take|switch to|go back to) (?:the |your )?(windows|old|robot|natural|new|normal|other|another) voice|(change) (?:the |your )?voice", t)
        if m:
            have = [v for v in natural.VOICES if natural.there(v)] + ["windows"]
            now = self.cfg["voice"] if self.cfg["voice"] in have else "windows"
            new = "windows" if m[1] in ("windows", "old", "robot") else have[0] if m[1] in ("natural", "new", "normal") else have[(have.index(now) + 1) % len(have)]
            if new == "windows" and m[1] in ("natural", "new", "normal"):
                return "The natural voice is not installed. Please run the setup again."
            self.save("voice", new)
            self.voice.name = new
            return "Okay, this is my voice now."
        t = re.sub(r"^(do one thing|now|then|so|and) ", "", t)
        other = re.fullmatch(r"(learn|remember|know) (my [\w']+|the other|another|his|her) voice( too)?|(do not|don't|never) listen to (my [\w']+|him|her|this voice|that voice)", t)
        ours = other or re.fullmatch(r"(learn|remember|know|train) my voice( again)?|(listen to|hear) (everyone|everybody|anyone|all voices|other people( too)?)|forget my voice", t)
        if ours and not self.surely_me(audio):
            log("APP", "somebody wanted to change whose voice counts")
            return "Only the voice I know can change that. If it was you, click my icon near the clock and choose it there."
        if other:
            if not self.me.known():
                return "First I have to learn your own voice. Say: learn my voice."
            self.start_lesson(other=True)
            return ""
        if re.fullmatch(r"(learn|remember|know|train) my voice( again)?", t) or (re.fullmatch(r"(only|just) (listen to|hear) (me|my voice)|(listen to|hear) (only|just) (me|my voice)|(listen to|hear) (me|my voice) only", t) and not self.me.known()):
            self.start_lesson()
            return ""
        if re.fullmatch(r"(only|just) (listen to|hear) (me|my voice)|(listen to|hear) (only|just) (me|my voice)|(listen to|hear) (me|my voice) only", t):
            self.save("only_my_voice", True)
            return "Okay, only you."
        if re.fullmatch(r"(listen to|hear) (everyone|everybody|anyone|all voices|other people( too)?)", t):
            self.save("only_my_voice", False)
            return "Okay, I listen to everyone."
        if re.fullmatch(r"forget my voice", t):
            self.me.forget()
            return "I forgot your voice. Now I listen to everyone."
        return None

    def stay_awake(self):
        """A laptop that sleeps hears no phone. Only if the user wants it, and never on battery. The screen may still go dark."""
        on = False
        while True:
            power = (ctypes.c_ubyte * 12)()
            want = bool(self.cfg["stay_awake"] and self.remote.links and ctypes.windll.kernel32.GetSystemPowerStatus(power) and power[0] == 1)
            if want != on:
                on = want
                ctypes.windll.kernel32.SetThreadExecutionState(0x80000001 if on else 0x80000000)
            time.sleep(20)

    # ---- the mouse belongs to the user ----
    def watch_mouse(self):
        place, was = ctypes.wintypes.POINT(), None
        while True:
            time.sleep(0.03 if self.state == WORKING else 0.2)
            if self.state != WORKING or not self.cfg["mouse_takeover"] or self.halt:
                was = None
                continue
            if was != self.quiet_id:
                was = self.quiet_id
                self.mouse.begin(self.first_action)
            ctypes.windll.user32.GetCursorPos(ctypes.byref(place))
            if self.mouse.look(time.time(), (place.x, place.y), self.agent.actions(), bool(self.pending)):
                self.take_over("the mouse moved")

    def take_over(self, why):
        if self.state == WORKING and not self.halt:
            log("APP", f"the user took over: {why}")
            self.taken = True
            self.stop()

    def not_near(self, speech, text):
        """Other people or a TV in the background: much less loud than the user, and no louder than what was there before."""
        return bool(speech and self.state != ASLEEP and not self.pending and self.near and speech.volume < 0.45 * self.near
                    and speech.volume < 1.6 * speech.around and not split_name(text, self.cfg["name"])[0])

    def maybe_wake(self, text, to_it, speech):
        yes = core.asks_to_wake(text, self.cfg["name"])
        if self.state != ASLEEP:        # woken meanwhile
            return
        if yes:
            self.near = speech.volume if speech else 0
            self.wake("heard: " + text)
        elif to_it:
            self.say_asleep()

    def say_asleep(self):
        """Its name was said while it sleeps. Silence would look as if it were broken."""
        name = self.cfg["name"]
        log("APP", "heard its name while asleep, but not a request to wake up")    # not the words
        self.line = f'I\'m asleep. Say "{name}, {WAKE}"'
        if time.time() - self.told_asleep > 60:             # not each time people talk about it
            self.told_asleep = time.time()
            self.voice.say(f"I'm asleep. Say {name}, {WAKE}.")

    def due(self):
        """Reminders, timers and commands for later whose time has come."""
        if self.state == WORKING or self.pending or time.time() - self.looked < 1:
            return
        self.looked = time.time()
        for path, r in skills.reminders():
            late = time.time() - r["time"]
            if late < 0:
                return
            os.remove(path)
            log("APP", f"{'time to do' if r['do'] else 'reminder'}: {r['text']}")
            if late > 600:              # the laptop was off: never start something hours later
                self.voice.say(f"While I was off, I missed this: {r['text']}")
            elif r["do"]:
                self.voice.say(f"It's time. {r['text']}")
                self.halt, self.voice.hushed = False, False
                self.start(r["text"])
                return
            else:
                self.line = r["text"]
                self.voice.say(r["text"] if r["text"].startswith("Your timer") else f"Reminder: {r['text']}")

    def start(self, command, live=None):
        """live: the user is still speaking it."""
        self.command, self.live, self.only_opened = command, live, False
        self.taken, self.first_action, self.quiet_id = False, (self.agent.actions() + 1) // 2 * 2, time.time()
        self.state, self.line, self.halt = WORKING, "You: " + command, False
        self.quiet_since, self.patience, self.progress, self.doing = time.time(), 20, "", ""
        threading.Thread(target=self.work, args=(command,), daemon=True).start()

    # ---- a command that is still being spoken into the phone ----
    live, opened, cooling, only_opened = None, "", 0, False

    @staticmethod
    def means_stop(text):
        rest = " ".join(words(text))
        return bool(STOP.match(rest) or HALT.match(rest))

    def start_early(self, text):
        self.start(text, Live(text))

    def prepare(self):
        """The user begins to speak: what takes seconds starts now, and not after the last word."""
        self.opened = ""
        threading.Thread(target=self.agent.warm, daemon=True).start()
        threading.Thread(target=self.ready_hands, daemon=True).start()
        self.cool_later(60)

    def ready_hands(self):
        try:
            self.ensure_controller()
        except (Exception, SystemExit) as e:
            log("ERROR", f"controller: {e}")

    def cool_later(self, seconds):
        """Asleep, the AI's session is closed, but not at once: after a command from the phone, often another one follows."""
        self.cooling = mine = time.time() + seconds

        def cool():
            time.sleep(seconds)
            if self.cooling == mine and self.state == ASLEEP:
                self.agent.cool()
        threading.Thread(target=cool, daemon=True).start()

    def ahead_of(self, text):
        """Before the last word: in "open Chrome and ...", Chrome can be opened already."""
        first = hands.early(split_name(text, self.cfg["name"])[1])
        if first and first != self.opened and self.state != WORKING:
            self.opened = first
            threading.Thread(target=self.open_early, args=(first,), daemon=True).start()

    def open_early(self, first):
        with self.opening:
            hands.speaking[0] = True
            try:
                hands.quick_open(first)
            except Exception as e:      # then it is done with the rest
                log("ERROR", f"while it was spoken: {type(e).__name__} {e}")
            finally:
                hands.speaking[0] = False

    opening = threading.Lock()

    def go_on(self, text, over):
        """More words of the command that has begun, or, with over, all of them."""
        live = self.live
        if not live or live.over:
            return
        self.command, self.line, self.quiet_since = text, "You: " + text, time.time()
        spoken = split_name(text, self.cfg["name"])[1]
        if over and self.agent.busy and self.special(spoken):       # it has become something that is not for the AI
            live.redo = True
            live.tell(text, True)
            return self.agent.stop()
        live.tell(text, over)
        self.agent.more(text, over)

    def special(self, spoken):
        """Needs its last word before anything is done, and then no AI."""
        said = skills.plain(spoken)
        return bool(WHOLE.match(said) and len(said.split()) < 9 or said in skills.shortcuts() or said in skills.routines() or UNLINK.fullmatch(said) or usage.LAST.fullmatch(said) or usage.NOW.fullmatch(said))

    def begin(self, live):
        """Work on a command while the user is still speaking it. Only what harms nobody is done before the last word: opening an app or a page, and thinking.
        Returns what to say, or None if it is to be done in the usual way, now that all of it is known."""
        while not self.halt:
            text = live.text
            spoken = split_name(text, self.cfg["name"])[1]
            if live.over:
                return None
            if self.special(spoken):
                live.rest(text, lambda: self.halt)
                continue
            began = time.time()
            with self.opening:
                hands.speaking[0] = True
                try:
                    said = hands.quick_open(spoken) or hands.quick_search(spoken)
                    first = None if said else hands.ahead(spoken)
                except Exception as e:
                    said = first = log("ERROR", f"while it was spoken: {type(e).__name__} {e}")
                finally:
                    hands.speaking[0] = False
            if said:
                self.line = said
                self.remote.step(said)
                live.rest(text, lambda: self.halt)
                if live.over and skills.plain(live.text) == skills.plain(text):
                    self.only_opened = True     # if the user goes on, the next words belong to it
                    log("YOU", live.text)
                    log("AGENT", said + "  (without the AI, while it was spoken)")
                    log("TIME", f"{time.time() - began:.1f}s\n")
                    self.agent.told.append(f"{live.text} -> {said}")
                    self.agent.meter.without_claude()
                    return said
                self.agent.told.append(f"{said} It was opened for the first words of this command.")
                continue
            if first:
                self.agent.told.append(first)
                self.remote.step(first.split(". ")[0] + ".")
            with live.news:             # nothing may change between looking and asking
                same, held = skills.plain(live.text) == skills.plain(text), not live.over
                if same and held:
                    self.agent.hold(text)
            if same:
                reply = self.agent.run(text, held=True) if held else self.agent.run(live.text)
                return None if live.redo and not self.halt else reply
        return "Stopped."

    def trouble(self):
        """Claude dropped out in the middle of a task, and a new session goes on with it."""
        self.line = "That got stuck. I'm picking the task up where it stopped..."

    def typed(self, text):
        """A command that was typed instead of spoken. It needs no name, wake word or known voice."""
        text = text.strip()
        if not text:
            return
        self.last = time.time()
        self.voice.hush()
        self.voice.hushed = False
        if self.pending:
            self.answer(re.fullmatch(r"(yes|y|ok|okay|allow)", text.lower()) is not None)
        elif self.state == WORKING:
            if decide(WORKING, text, self.cfg["name"])[0] == "stop":
                self.stop()
            elif self.agent.add(text):
                self.line = "You: " + text
        else:
            if self.state == ASLEEP:
                self.wake("typed", quiet=True)
            self.start(text)

    def say_busy(self):
        """Asked what it is doing. Claude could only answer after the action it is waiting for."""
        self.agent.hurry()
        self.quiet_since = time.time()
        self.line = f"I'm here. {self.progress or self.doing or 'Thinking about it'}."
        self.voice.say(self.line)

    def reassure(self):
        """During a long task, say now and then that it is still going on."""
        if self.voice.talking() or self.pending:
            self.quiet_since = time.time()
        elif self.state == WORKING and time.time() - self.quiet_since > self.patience:
            self.patience, self.quiet_since = 60, time.time()
            self.voice.say(f"Still working. {self.progress}." if self.progress else "Still working on it.")

    def stop(self):
        self.halt = True
        self.agent.stop()
        self.answer(False)              # frees the hands if they are waiting for a yes

    def speak_part(self, text):
        """A finished sentence of an answer Claude is still writing."""
        text = re.sub(r"\b(IGNORE|SLEEP)\W*$", "", text)       # signals for work(), not words
        if text.strip():
            self.line = text.strip()
            self.voice.say(text, part=True)
            self.remote.part(text.strip())

    def show_step(self, name, given):
        """Show what it is doing in the box on screen, instead of talking about it."""
        if name == "plan":
            parts, done = given.get("parts") or [], given.get("done") or 0
            if isinstance(parts, list) and isinstance(done, int) and 0 <= done < len(parts):
                self.progress = f"Step {done + 1} of {len(parts)}: {parts[done]}"
                self.line = self.progress
        elif name == "do_steps":
            steps = given.get("steps") or []
            self.line = f"Doing {len(steps.strip().splitlines()) if isinstance(steps, str) else len(steps)} steps..."
        elif name in ("open_app", "open_website"):
            self.line = f"Opening {given.get('name') or given.get('url')}..."
        elif name != "ask_permission":
            self.line = {"click": "Clicking...", "type_text": "Typing...", "press_keys": "Pressing keys...",
                         "WebSearch": "Searching the web...", "WebFetch": "Reading a web page...", "read_window": "Reading...", "click_on": "Clicking...",
                         "show_where": "Look at the orange box.", "close_up": "Looking closer...", "find_files": "Looking for files...", "read_file": "Reading...", "save_file": "Saving...", "scroll": "Scrolling...", "drag": "Dragging...", "look": "Looking..."}.get(name, "Working...")
        if name != "ask_permission":
            self.doing = self.line.strip(". ")
            self.remote.step(self.progress or self.line)

    def wake(self, why, quiet=False):
        self.state, self.line, self.last = AWAKE, "Listening...", time.time()
        log("APP", f"woke up ({why}); while asleep it heard {self.ignored} other things")      # only how many, not the words
        self.ignored = 0
        if not quiet:
            self.voice.say("Yes?")
        threading.Thread(target=self.agent.warm, daemon=True).start()

    no_sound = 0                        # since when the speakers do not work

    def keep_line_open(self):
        """Answers start almost a second sooner when the line to the speakers is already open."""
        try:
            if self.state != ASLEEP:
                if time.time() - self.no_sound < 10:        # trying takes a second or two, in which it would not hear the user
                    return
                self.voice.speaker.open()
                if self.no_sound:
                    log("APP", "the speakers work again")
                self.no_sound = 0
            elif self.voice.speaker.stream is not None and not self.voice.talking() and time.time() - self.last > 20:
                self.voice.speaker.close()
        except Exception as e:
            if not self.no_sound:           # once, and not every time
                log("ERROR", f"speakers: {e}")
            self.no_sound = time.time()

    def sleep(self, quiet=False, keep=0):
        """keep: so many seconds the AI stays ready."""
        if keep:
            self.cool_later(keep)
        else:
            threading.Thread(target=self.agent.cool, daemon=True).start()
        self.lesson = None
        self.state, self.line = ASLEEP, f'Say "{self.cfg["name"]}, {WAKE}" to wake me'
        log("APP", "went to sleep" + (" by itself" if quiet else ""))
        # Said out loud also when it sleeps by itself: with only a beep, people thought it had stopped working.
        self.voice.say("Going to sleep." if quiet else "Okay, going to sleep.")

    def save(self, key, value):
        self.cfg[key] = value
        with open(CONFIG, "w", encoding="utf-8") as f:
            json.dump(self.cfg, f, ensure_ascii=False, indent=2)

    def rename(self, name):
        self.save("name", name)
        self.state, self.line = AWAKE, f"My name is now {name}"
        self.voice.say(f"Okay, my name is now {name}.")

    def work(self, command):
        try:
            reply = self.carry_out(command)
        except BaseException:
            self.remote.finished("Something went wrong. I saved the details in the log.")
            raise
        self.remote.finished(reply)

    def carry_out(self, command):
        """Do it, say what came of it, and return that."""
        self.wordless = False           # the action itself is the answer
        self.agent.told_user, live = "", self.live
        if live:
            try:
                reply = self.begin(live)
            except (Exception, SystemExit) as e:
                log("ERROR", str(e))
                reply = "Something went wrong. I saved the details in the log."
            command = live.text
            if reply:
                return self.tell_reply(command, reply)
        said = skills.plain(split_name(command, self.cfg["name"])[1])
        mine, saved = skills.shortcuts().get(said), skills.routines().get(said)
        if mine:
            log("APP", f"shortcut: {command} -> {mine}")
            command = mine
        self.agent.told_user = ""
        try:
            reply = self.replay(command, saved) if saved else self.quick(command)
            if not reply:
                command = saved["do"] if saved else command
                self.ensure_controller()
                if not saved and not self.halt:
                    try:                # the clear first step at once, while a round to the AI would take some seconds
                        first = hands.ahead(split_name(command, self.cfg["name"])[1])
                    except Exception as e:
                        first = log("ERROR", f"the first step: {type(e).__name__} {e}")
                    if first:
                        self.agent.told.append(first)
                reply = "Stopped." if self.halt else self.agent.run(command)
        except (Exception, SystemExit) as e:
            log("ERROR", str(e))
            reply = "Something went wrong. I saved the details in the log."
        return self.tell_reply(command, reply)

    def tell_reply(self, command, reply):
        self.answer(False)
        if reply == "Stopped." and self.taken:
            reply = "You have the mouse. Say carry on when I should continue."
            if self.remote.now:
                reply = "Somebody moved the mouse of your laptop, so I stopped. Say carry on, and I will continue."
        told = self.agent.told_user     # already spoken while it was being written
        left = reply[len(told):] if told and reply.startswith(told) else reply
        rest = re.search(r"\bSLEEP\W*$", reply)
        if rest:                        # Claude understood that it should go to sleep
            self.voice.say(re.sub(r"\bSLEEP\W*$", "", left), part=True)
            self.sleep()
            return re.sub(r"\bSLEEP\W*$", "", reply).strip() or "Okay."
        if self.state == WORKING:
            threading.Thread(target=self.agent.warm, daemon=True).start()
        if reply.strip(" .") == "IGNORE":       # it was not talking to us
            self.state = AWAKE
            if split_name(command, self.cfg["name"])[0]:    # said to it by name, so never leave it unanswered
                self.line = "Sorry, I didn't understand that. Please say it again."
                self.voice.say(self.line)
            else:
                self.line = f'I heard "{command[:120]}", but it did not sound like a command.'
            return self.line
        self.state, self.line, self.last = AWAKE, reply, time.time() + min(len(reply), 500) / 14
        if left == "Stopped.":
            left = "Okay."              # "stopped" comes back through the microphone as a new "stop"
        if not self.wordless:
            self.voice.say(left, part=left != "Okay." and not self.taken)
        return reply

    def link_phone(self):
        """Show the code that lets a phone give commands to this laptop."""
        try:
            L = self.remote.pair()
        except ValueError:
            return "The address of your relay is too long for the code."

        def straight():                 # a phone that is connected to this laptop anyway needs no camera
            import phone
            try:
                P = phone.Phone()
                P.find(0)
                P.shell("cmd", "activity", "start-activity", "-a", "android.intent.action.VIEW", "-d", "nocavoice://link/" + L["text"].split("#")[1], "-p", remote.APP)
            except (ValueError, OSError):
                pass
        threading.Thread(target=straight, daemon=True).start()
        return "Scan the code with the camera of your phone. The noca-voice app has to be on it."

    def make_report(self, command=None):
        """A text file on the Desktop that the user can send to whoever helps them."""
        import report
        if command:
            log("YOU", command)
        path = report.save()
        log("APP", "saved a problem report")
        subprocess.Popen(["explorer", "/select,", path])
        self.line = "The report is on your Desktop. It holds nothing you said or typed. Send it to whoever helps you."
        return "The report is on your Desktop. It holds nothing you said."

    def check_all(self, command):
        """"Check yourself". Its own microphone and hands are open already, so those are judged by how they do now."""
        import doctor
        log("YOU", command)
        found = doctor.check([c for c in doctor.CHECKS if c[0] not in ("Microphone", "Understanding speech", "Clicking and typing")])
        try:
            self.ensure_controller()
        except SystemExit:
            found.append(("Clicking and typing", "problem", "The part that clicks and types does not start", "Run setup.ps1 again."))
        for r in found:
            log("CHECK", f"{r[0]}: {r[1]}" + (f" ({' -> '.join(x for x in r[2:] if x)})" if r[3] else ""))
        said = doctor.in_words(found)
        log("AGENT", said + "\n")
        return said

    def replay(self, command, saved):
        """Do a saved task again step by step, without the AI. Returns what to say, or None if Claude has to take over from there."""
        self.ensure_controller()
        began = time.time()
        log("YOU", command)
        self.line = "Doing it the way it was saved..."
        self.agent.signal(running=1, front=ctypes.windll.user32.GetForegroundWindow() or 0)
        try:
            wrong = hands.replay(saved["steps"])
        finally:
            self.agent.signal(running=0)
        if self.halt:
            return "Stopped."
        if not wrong:
            log("AGENT", f"Done.  ({len(saved['steps'])} saved steps, without the AI)")
            log("TIME", f"{time.time() - began:.1f}s\n")
            self.agent.told.append(f"{command} -> {saved['do']}")
            self.agent.meter.without_claude()
            return "Done."
        log("APP", f"saved step {len(wrong[1]) + 1} of {len(saved['steps'])} does not fit any more: {wrong[0][:300]}")
        self.agent.told.append("These steps of the task that follows: " + ("; ".join(wrong[1])[-1500:] or "none") + f". The next one did not work: {wrong[0][:300]}. Go on from there, and do not repeat what is done.")
        return None

    def quick(self, command):
        """Plain "open <app>" is done at once without the AI. Returns what to say, or None."""
        began, start = time.time(), split_name(command, self.cfg["name"])[1]
        try:
            if re.fullmatch(r"(?:run a |do a )?(?:self ?check|check yourself|check (?:that|if) everything (?:works|is working|is ok(?:ay)?)|are you (?:okay|ok|working properly))", skills.plain(start)):
                self.voice.say("One moment.")
                return self.check_all(command)
            if re.fullmatch(r"(?:make|save|create|write)(?: me)? (?:a |the )?(?:problem |error |bug )?report(?: about (?:a |the )?(?:problem|error|bug))?", skills.plain(start)):
                self.voice.say("One moment.")
                return self.make_report(command)
            if LINK.fullmatch(skills.plain(start)) and not self.remote.now:     # not from a phone: whoever has one could add another
                return self.link_phone()
            if UNLINK.fullmatch(skills.plain(start)):
                return "No phone can give me commands any more." if self.remote.forget() else "No phone was linked."
            asked = self.agent.meter.asked(start)
            did = None if asked else instant.do(start)
            if asked:
                said = asked
            elif did:
                said, self.wordless = did[0], not did[1]
            else:
                said = skills.quick(start)
                if not said:
                    said = hands.quick_open(start) or hands.quick_search(start)
                    self.only_opened = bool(said)
        except Exception as e:          # then Claude does it
            log("ERROR", f"without the AI: {type(e).__name__} {e}")
            said = asked = None
        if said:
            log("YOU", command)
            log("AGENT", said + "  (without the AI)")
            log("TIME", f"{time.time() - began:.1f}s\n")
            self.agent.told.append(f"{command} -> {said}")
            if not asked:
                self.agent.meter.without_claude()
        return said

    def restart_controller(self):
        """The part of NOCA that clicks and types stopped during a task."""
        def start():
            try:
                self.ensure_controller()
                log("APP", "started NOCA's controller again")
            except (Exception, SystemExit) as e:
                log("ERROR", f"controller: {e}")
        threading.Thread(target=start, daemon=True).start()

    def ensure_controller(self):
        with self.starting:             # two at once would get in each other's way
            if not core.controller_ready():
                core.stop_tree(self.server)
                self.server = core.start_controller()

    # ---- permission: the agent's hands are frozen until this is answered ----
    def permissions(self):
        with open(os.path.join(CREDS, "token"), "rb") as f:
            key = f.read().strip()
        with Listener(("127.0.0.1", 18004), authkey=key) as server:
            while True:
                try:
                    with server.accept() as c:
                        p = {"text": c.recv(), "done": threading.Event(), "ok": False}
                        self.pending = p
                        log("ASK", p["text"])
                        if not self.remote.ask(p):
                            self.voice.say(f"{p['text']}. Say {self.cfg['name']} yes, or {self.cfg['name']} no.")
                        p["done"].wait(150 if self.remote.now else 90)
                        self.pending = None
                        self.remote.asked(p)
                        log("ANSWER", "yes" if p["ok"] else "no")
                        c.send(p["ok"])
                except Exception as e:
                    self.pending = None
                    log("ERROR", f"permission: {e}")

    def answer(self, ok):
        p = self.pending
        if p and not p["done"].is_set():
            p["ok"] = ok
            p["done"].set()

    # ---- what you see ----
    def ui(self):
        import pystray
        from pystray import MenuItem as Item
        from PIL import Image, ImageDraw

        def icon_image(color):
            im = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
            ImageDraw.Draw(im).ellipse((6, 6, 58, 58), fill=color)
            return im

        def toggle():
            if self.state == ASLEEP:
                self.wake("icon clicked")
            elif self.state == AWAKE:
                self.sleep()
            else:
                self.stop()

        def mute():
            self.muted = not self.muted

        def only_mine():
            if not self.me.known():
                self.start_lesson()
            else:
                self.save("only_my_voice", not self.cfg["only_my_voice"])

        def again():
            if ctypes.windll.user32.MessageBoxW(None, "Learn a new voice now? It takes the place of the one I know. Only one person should read the sentences.", "Voice Agent", 0x1 | 0x20 | 0x40000 | 0x10000) == 1:
                self.start_lesson(by_hand=True)

        def take_back():
            if self.me.back():
                self.save("only_my_voice", True)
                log("APP", "took back the voice from before")
                self.voice.say("Okay. The voice from before counts again.")

        def open_log():
            path = os.path.join(HERE, "logs", time.strftime("%Y-%m-%d") + ".txt")
            log("APP", "log opened")
            os.startfile(path)

        startup = os.path.join(os.environ["APPDATA"], "Microsoft", "Windows", "Start Menu", "Programs", "Startup", "Voice Agent.lnk")

        def autostart():
            if os.path.exists(startup):
                os.remove(startup)
            else:
                make_shortcut(startup)

        quitting = threading.Event()
        icon = pystray.Icon("voice-agent", icon_image(COLORS[ASLEEP]), "Voice Agent", pystray.Menu(
            Item(lambda i: {ASLEEP: "Wake up", AWAKE: "Go to sleep", WORKING: "Stop"}[self.state], toggle, default=True),
            Item("Microphone off", mute, checked=lambda i: self.muted),
            Item("Type a command (Ctrl+Alt+J)", lambda: self.want_box.set()),
            Item("Only my voice", only_mine, checked=lambda i: self.only_me()),
            Item("Learn my voice again", lambda: threading.Thread(target=again, daemon=True).start(), visible=lambda i: self.me.known()),
            Item("Learn a voice I should not listen to", lambda: self.start_lesson(by_hand=True, other=True), visible=lambda i: self.me.known()),
            Item("Forget the voices I should not listen to", lambda: self.me.forget_others(), visible=lambda i: bool(self.me.others)),
            Item("Take back the voice from before", take_back, visible=lambda i: os.path.exists(self.me.before)),
            Item("Show my phone", lambda: threading.Thread(target=self.show_phone, daemon=True).start()),
            Item("Control this laptop from my phone", lambda: self.link_phone()),
            Item("Forget linked phones", lambda: threading.Thread(target=self.remote.forget, daemon=True).start(), visible=lambda i: bool(self.remote.links)),
            Item("Stay awake for my phone when plugged in", lambda: self.save("stay_awake", not self.cfg["stay_awake"]), checked=lambda i: self.cfg["stay_awake"], visible=lambda i: bool(self.remote.links)),
            Item("Start with Windows", autostart, checked=lambda i: os.path.exists(startup)),
            Item("Open today's log", open_log),
            Item("Save a problem report", lambda: threading.Thread(target=lambda: self.voice.say(self.make_report()), daemon=True).start()),
            Item("Quit", quitting.set)))
        icon.run_detached()

        root = tk.Tk()
        root.overrideredirect(True)
        root.attributes("-topmost", True, "-alpha", 0.93)
        root.configure(bg="#111827")
        dot = tk.Label(root, text="●", bg="#111827", font=("Segoe UI", 14))
        dot.pack(side="left", padx=(12, 6), pady=8, anchor="n")
        label = tk.Label(root, fg="white", bg="#111827", font=("Segoe UI", 11), wraplength=330, justify="left")
        label.pack(side="left", padx=(0, 14), pady=10)
        root.update()
        u = ctypes.windll.user32
        hwnd = u.GetParent(root.winfo_id()) or root.winfo_id()
        # never takes focus, clicks pass through it, and it stays out of the agent's screenshots
        u.SetWindowLongW(hwnd, -20, u.GetWindowLongW(hwnd, -20) | 0x80000 | 0x20 | 0x8000000 | 0x80)
        u.SetWindowDisplayAffinity(hwnd, 0x11)
        shown, boxes, pointed = [None], {}, [time.time()]

        def ask_text():
            """A small box to type a command in. Afterwards the window you were in is in front again."""
            before = u.GetForegroundWindow()
            b = boxes["type"] = tk.Toplevel(root)
            b.title(f"Tell {self.cfg['name']}")
            b.attributes("-topmost", True)
            e = tk.Entry(b, width=56, font=("Segoe UI", 13))
            e.pack(padx=12, pady=12, ipady=4)

            def close(text=""):
                boxes.pop("type", None)
                b.destroy()
                root.update()
                u.SetForegroundWindow(before)
                if text.strip():
                    threading.Timer(0.3, self.typed, (text,)).start()       # when the other window is in front again
            e.bind("<Return>", lambda _: close(e.get()))
            e.bind("<Escape>", lambda _: close())
            b.protocol("WM_DELETE_WINDOW", close)
            b.update()
            b.geometry(f"+{(root.winfo_screenwidth() - b.winfo_width()) // 2}+{root.winfo_screenheight() // 3}")
            b.focus_force()
            e.focus_set()

        def point():
            """The ring and label that show_where asked for. Clicks pass through, and Claude does not see it."""
            try:
                if os.path.getmtime(skills.SHOW) <= pointed[0]:
                    return
                pointed[0] = os.path.getmtime(skills.SHOW)
                with open(skills.SHOW, encoding="utf-8") as f:
                    p = json.load(f)
                l, t, r, b = p["box"]
            except (OSError, ValueError, KeyError):
                return
            if "ring" in boxes:
                boxes.pop("ring").destroy()
            w = boxes["ring"] = tk.Toplevel(root)
            w.overrideredirect(True)
            w.attributes("-topmost", True, "-transparentcolor", "#010203")
            sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
            w.geometry(f"{sw}x{sh}+0+0")
            c = tk.Canvas(w, bg="#010203", highlightthickness=0)
            c.pack(fill="both", expand=True)
            c.create_rectangle(l - 8, t - 8, r + 8, b + 8, outline="#f97316", width=5)
            below = b + 60 < sh
            note = c.create_text(max(20, min(l, sw - 420)), b + 18 if below else t - 18, text=p["label"], anchor="nw" if below else "sw",
                                 fill="white", font=("Segoe UI", 15, "bold"), width=400)
            x1, y1, x2, y2 = c.bbox(note)
            c.tag_lower(c.create_rectangle(x1 - 8, y1 - 5, x2 + 8, y2 + 5, fill="#f97316", outline=""), note)
            w.update()
            h = u.GetParent(w.winfo_id()) or w.winfo_id()
            u.SetWindowLongW(h, -20, u.GetWindowLongW(h, -20) | 0x80000 | 0x20 | 0x8000000 | 0x80)
            u.SetWindowDisplayAffinity(h, 0x11)
            root.after(8000, lambda: boxes.pop("ring").destroy() if boxes.get("ring") is w else None)

        def linking():
            """The window that links a phone: the code, then the six digits, which only the user can compare."""
            L, w = self.remote.linking, boxes.get("link")
            if w and (not L or w.about is not L or L["state"] == "over"):
                boxes.pop("link").destroy()
                w = None
            if not L or L["state"] == "over":
                self.remote.linking = None
                return
            now = (L["state"], L.get("trouble"))
            if w and w.shows == now:
                return
            if not w:
                w = boxes["link"] = tk.Toplevel(root, bg="white", padx=34, pady=24)
                w.title("Control this laptop from your phone")
                w.attributes("-topmost", True)
                w.about = L
                w.protocol("WM_DELETE_WINDOW", self.remote.cancel)
                w.update()
                u.SetWindowDisplayAffinity(u.GetParent(w.winfo_id()) or w.winfo_id(), 0x11)      # the code is a secret: not in any picture
            w.shows = now
            for c in w.winfo_children():
                c.destroy()
            say = lambda text, size=12, bold=False, **k: tk.Label(w, text=text, font=("Segoe UI", size, "bold" if bold else "normal"), bg="white", fg="#1d0d09", justify="left", wraplength=430).pack(anchor="w", **k)
            if L["state"] == "show":
                say("Scan this with your phone's camera", 19, True)
                qr.draw(w, L["text"], 8).pack()
                say(L.get("trouble") or "It opens the noca-voice app, which has to be on the phone. Then come back here and compare six digits.")
                say("Only for your own phone: it can then give this laptop commands from anywhere.", pady=(8, 0))
            elif L["state"] == "check":
                say(f"{L['phone']} wants to control this laptop.", 15, True)
                say("Does your phone show the same digits?", pady=(10, 0))
                say(L["digits"], 40, True, pady=10)
                row = tk.Frame(w, bg="white")
                row.pack(anchor="w")
                for t, ok in (("Yes, link it", True), ("No", False)):
                    tk.Button(row, text=t, font=("Segoe UI", 12), padx=16, pady=4, command=lambda ok=ok: self.remote.confirm(ok)).pack(side="left", padx=(0, 12))
            elif L["state"] == "done":
                say("Linked.", 19, True)
                say("Open noca-voice on the phone, tap My laptop, and tell it what to do. This laptop has to be on and unlocked.", pady=(6, 0))
                root.after(9000, lambda: self.remote.linking is L and self.remote.cancel())

        def tick():
            if quitting.is_set():
                self.stop()
                self.agent.cool()
                core.stop_tree(self.server)
                icon.stop()
                root.destroy()
                return
            name = self.cfg["name"]
            text = self.line if len(self.line) < 260 else self.line[:257] + "..."
            hearing = self.state != ASLEEP and self.ears.hearing() and len(self.ears.clip) > 12 and not self.voice.talking()
            if hearing and self.state == AWAKE:
                text = "Hearing you..."
            now = (self.state, text, name, self.muted, hearing)
            if now != shown[0]:
                shown[0] = now
                icon.icon = icon_image("#ef4444" if self.muted else COLORS[self.state])
                icon.title = f"{name}: {'microphone off' if self.muted else self.state}"
                icon.update_menu()
                dot.config(fg="#38bdf8" if hearing else COLORS[self.state])
                label.config(text=f"{name}\n{text}")
                root.update_idletasks()
                root.geometry(f"+{root.winfo_screenwidth() - root.winfo_reqwidth() - 20}+{root.winfo_screenheight() - root.winfo_reqheight() - 70}")
                told = text.startswith("I'm asleep")
                hide = self.state == ASLEEP and (told or text.startswith("Say "))
                if told:
                    root.deiconify()        # shown for a few seconds, then hidden again
                root.after(4000 if hide else 0, lambda s=now: (root.withdraw() if hide else root.deiconify()) if shown[0] == s else None)
            point()
            linking()
            if self.want_box.is_set():
                self.want_box.clear()
                if "type" not in boxes:
                    ask_text()
            p = self.pending
            if p and "box" not in boxes:
                b = boxes["box"] = tk.Toplevel(root)
                b.title(f"{name} needs your OK")
                b.attributes("-topmost", True)
                tk.Label(b, text=p["text"] + f'\n\nSay "{name} yes" or "{name} no".', font=("Segoe UI", 12), wraplength=420, justify="left").pack(padx=20, pady=16)
                for t, ok in (("Yes", True), ("No", False)):
                    tk.Button(b, text=t, width=12, command=lambda ok=ok: self.answer(ok)).pack(side="left", padx=20, pady=12)
                b.protocol("WM_DELETE_WINDOW", lambda: self.answer(False))
            elif not p and "box" in boxes:
                boxes.pop("box").destroy()
            root.after(150, tick)

        tick()
        root.mainloop()


def make_shortcut(path):
    """Shortcut that opens the app without a terminal."""
    q = lambda s: "'" + s.replace("'", "''") + "'"
    ps = (f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut({q(path)});$s.TargetPath='wscript.exe';"
          f"$s.Arguments={q(chr(34) + os.path.join(HERE, 'app.vbs') + chr(34))};$s.IconLocation='imageres.dll,189';"
          f"$s.Description='Voice Agent';$s.Save()")
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=True, creationflags=core.HIDE)


def watch_crashes():
    """Errors that nobody caught go into the log, and hard crashes into crash.log. Returns True if the last run ended that way."""
    logs = os.path.join(HERE, "logs")
    os.makedirs(logs, exist_ok=True)
    mark, crash = os.path.join(logs, "running"), os.path.join(logs, "crash.log")
    # Switching the laptop off also ends it without a word: that is no crash.
    since_start = ctypes.windll.kernel32.GetTickCount64
    since_start.restype = ctypes.c_ulonglong
    crashed = os.path.exists(mark) and time.time() - os.path.getmtime(mark) < since_start() / 1000 and os.path.exists(crash)
    if crashed:                             # Windows also reports things there that do no harm
        with open(crash, errors="replace") as f:
            crashed = re.search("access violation|Fatal Python error|stack overflow", f.read()) is not None

    def caught(kind, error, trace, *_):
        if kind is not SystemExit:
            log("CRASH", " | ".join(l.strip() for l in traceback.format_exception(kind, error, trace) for l in l.splitlines())[-1500:])
    sys.excepthook = caught
    threading.excepthook = lambda a: caught(a.exc_type, a.exc_value, a.exc_traceback)
    if crashed:
        os.replace(crash, crash + ".old")
    faulthandler.enable(open(crash, "w"))
    with open(mark, "w") as f:
        f.write(str(os.getpid()))
    atexit.register(lambda: os.path.exists(mark) and os.remove(mark))
    return crashed


def main():
    if len(sys.argv) == 3 and sys.argv[1] == "--shortcut":
        return make_shortcut(sys.argv[2])
    ctypes.windll.kernel32.CreateMutexW(None, False, "noca-voice-agent")
    if ctypes.windll.kernel32.GetLastError() == 183:
        ctypes.windll.user32.MessageBoxW(None, "The voice agent is already running. Look for its icon near the clock.", "Voice Agent", 0x40)
        return
    ctypes.windll.user32.SetProcessDPIAware()
    crashed = watch_crashes()
    app = App()
    app.crashed = crashed
    threading.Thread(target=app.permissions, daemon=True).start()
    threading.Thread(target=app.brain, daemon=True).start()
    threading.Thread(target=app.watch_mouse, daemon=True).start()
    threading.Thread(target=app.stay_awake, daemon=True).start()
    import keyboard
    keyboard.add_hotkey("f10", lambda: threading.Thread(target=app.stop).start())
    keyboard.add_hotkey("ctrl+alt+j", app.want_box.set)
    escapes = [0.0]

    def escape(_):                      # twice Esc, unless Claude itself is pressing keys
        if app.state == WORKING and app.agent.actions() % 2 == 0:
            if 0.05 < time.time() - escapes[0] < 0.6:
                threading.Thread(target=app.take_over, args=("Esc was pressed twice",)).start()
            escapes[0] = time.time()
    keyboard.on_press_key("esc", escape)
    app.ui()


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        log("ERROR", f"app: {e!r}")
        raise
