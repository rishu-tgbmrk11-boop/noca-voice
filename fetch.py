"""Downloads what setup.ps1 needs, and shows how far it is: percent, size, speed and the time that is left.
python fetch.py speech base.en large-v3-turbo      python fetch.py voice      python fetch.py id"""
import os, sys, threading, time

BLOCKS = 28


def size(b):
    return f"{b / 1e9:.2f} GB" if b >= 1e9 else f"{b / 1e6:.0f} MB" if b >= 1e6 else f"{b / 1e3:.0f} KB"


def left(seconds):
    s = max(1, round(seconds))
    return f"{s} s left" if s < 90 else f"about {round(s / 60)} min left" if s < 5400 else f"about {s / 3600:.1f} hours left"


class Bar:
    """One line that is always up to date. Where nobody can see a line change, such as in a log, it writes a new one every 10 percent."""
    def __init__(self, total, out=None, clock=time.time):
        self.total, self.out, self.clock = max(1, total), out or sys.stdout, clock
        self.live = self.out.isatty()
        self.points, self.began, self.told, self.moved, self.at = [(clock(), 0)], clock(), -10, clock(), 0

    def show(self, done, end=False):
        now, done = self.clock(), min(done, self.total)
        if done != self.at:
            if not self.at and done > 0.02 * self.total:       # there from an earlier try: that says nothing about the speed
                self.points = [(now, done)]
            self.moved, self.at = now, done
        self.points = [p for p in self.points if now - p[0] < 8] or self.points[-1:]
        self.points.append((now, done))
        percent = 100 if end else min(99, int(100 * done / self.total))        # 100 only when it is really finished
        then = self.points[0]
        speed = (done - then[1]) / (now - then[0]) if now - then[0] > 0.7 else 0
        if end:
            more = f"done in {time_words(now - self.began)}"
        elif now - self.moved > 12:
            more = "waiting for the internet. It goes on by itself"
        else:
            more = f"{size(speed)}/s, {left((self.total - done) / speed)}" if speed > 1000 else "starting"
        text = f"{percent:3d}%  {size(self.total if end else done)} of {size(self.total)}   {more}"
        if self.live:
            full = round(BLOCKS * percent / 100)
            self.out.write("\r   " + "\u2588" * full + "\u2591" * (BLOCKS - full) + " " + text.ljust(66)[:66] + ("\n" if end else ""))
        elif end or percent >= self.told + 10:
            self.told = percent
            self.out.write("   " + text + "\n")
        self.out.flush()


def time_words(s):
    return f"{round(s)} s" if s < 90 else f"{int(s // 60)} min {round(s % 60)} s"


def weight(folder):
    """How much is there already, with files that are only half there. Links to a file are not counted twice."""
    n = 0
    for at, _, files in os.walk(folder):
        for f in files:
            p = os.path.join(at, f)
            try:
                n += 0 if os.path.islink(p) else os.lstat(p).st_size
            except OSError:
                pass                    # it was renamed a moment ago
    return n


def watch(work, total, folder, bar=None):
    """Runs work() and shows how `folder` grows meanwhile."""
    wrong, bar = [], bar or Bar(total)

    def run():
        try:
            work()
        except BaseException as e:
            wrong.append(e)
    t = threading.Thread(target=run, daemon=True)
    t.start()
    while t.is_alive():
        bar.show(weight(folder))
        t.join(0.25)
    if wrong:
        if bar.live:
            bar.out.write("\n")
        raise wrong[0]
    bar.show(total, True)


def model(repo, patterns, name, revision=None):
    """A model from Hugging Face, into the place where the app looks for it. What an earlier try has fetched is not fetched again."""
    from fnmatch import fnmatch
    from huggingface_hub import HfApi, snapshot_download
    from huggingface_hub.constants import HF_HUB_CACHE
    from huggingface_hub.utils import disable_progress_bars
    disable_progress_bars()
    get = lambda **more: snapshot_download(repo, revision=revision, allow_patterns=patterns, **more)
    files = [f for f in HfApi().model_info(repo, revision=revision, files_metadata=True).siblings if any(fnmatch(f.rfilename, p) for p in patterns)]
    total = sum(f.size or 0 for f in files)
    here = os.path.join(HF_HUB_CACHE, "models--" + repo.replace("/", "--"))
    if weight(here) >= total:
        get()                           # only looks whether everything is right
        return print(f"   {name}: is here already", flush=True)
    print(f"   {name}", flush=True)
    watch(get, total, here)


def main(what, *names):
    os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
    os.environ.setdefault("HF_HUB_DISABLE_XET", "1")        # its faster way books the whole file at once, so nobody could see how far it is
    for n in range(3):                  # a weak connection breaks off now and then
        try:
            if what == "speech":
                from faster_whisper.utils import _MODELS
                for k, m in enumerate(names):
                    model(_MODELS[m], ["config.json", "preprocessor_config.json", "model.bin", "tokenizer.json", "vocabulary.*"], f"Model {k + 1} of {len(names)}: {m}")
            elif what == "id":
                import voiceid
                model(voiceid.REPO, [voiceid.NAME], "To tell your voice from others", voiceid.REVISION)
                voiceid.model_path()
            elif what == "voice":
                import natural
                natural.fetch(bar=Bar)
            return
        except Exception as e:
            if n == 2 or isinstance(e, (KeyError, ImportError, TypeError)):
                raise SystemExit(f"   That did not work: {type(e).__name__}: {str(e)[:300]}\n   Check the internet connection and run it again. It goes on where it stopped.")
            print(f"   The connection broke off. Trying again ({n + 2} of 3).", flush=True)
            time.sleep(3)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main(*sys.argv[1:])
