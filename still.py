"""When has the screen come to rest after an action? A video, a preview or a spinner never stops moving, so whoever waits for a picture that stands still waits for nothing.
So the screen is looked at in regions: one that changes again and again plays by itself and does not count any more. What counts is what is new.
(That most of a screen stays the same, and only what changed matters, is an idea from FlashCUA, Carnegie Mellon University 2026. The code here is our own.)"""
import numpy as np

W, H, TILE = 320, 180, 20               # 16 x 9 regions
ROWS, COLUMNS = H // TILE, W // TILE
NOTHING = 60                            # so many points of 57600 may change: a blinking cursor, a clock


def small(im):
    return np.asarray(im.convert("L").resize((W, H)), "int16")


def moved(a, b):
    """How many points of each region changed between two small pictures."""
    return (abs(a - b) > 12).reshape(ROWS, TILE, COLUMNS, TILE).sum(axis=(1, 3))


class Eye:
    known = {}                              # for the last windows and pages: which regions played there

    def __init__(self, place=None):
        """place: which window or page this is. Where a video played before, one more movement is enough to recognise it again."""
        self.last, self.calm, self.stirred, self.place = None, 0, False, place
        self.often = np.where(self.known.get(place, np.zeros((ROWS, COLUMNS), int)) >= 3, 2, 0)
        self.plays = np.zeros((ROWS, COLUMNS), bool)        # regions that move by themselves, and those next to them

    def look(self, now):
        """now: a small picture. True if nothing new has happened since the last look."""
        last, self.last = self.last, now
        if last is None:
            return False
        change = moved(last, now)
        new = change[~self.plays].sum() >= NOTHING
        self.often = np.where(change > 3, np.minimum(self.often + 1, 6), np.maximum(self.often - 1, 0))
        wide = np.pad(self.often >= 3, 1)
        self.plays = wide[1:-1, 1:-1] | wide[:-2, 1:-1] | wide[2:, 1:-1] | wide[1:-1, :-2] | wide[1:-1, 2:]
        if self.place is not None:
            self.known.pop(self.place, None)
            self.known[self.place] = self.often
            while len(self.known) > 8:
                self.known.pop(next(iter(self.known)))
        self.calm, self.stirred = 0 if new else self.calm + 1, self.stirred or new
        return self.calm >= (1 if change.sum() < NOTHING and not self.stirred else 2)       # a page that builds up in steps stands still for a moment, too

    def empty(self):
        """Is there almost nothing in the middle of the screen? Then a page or an app is still loading. A turning wheel is too small to count,
        and the grey placeholders of a page that loads are flat, even if they pulse. A video is neither."""
        t = self.last.reshape(ROWS, TILE, COLUMNS, TILE)
        return (t.max(axis=(1, 3)) - t.min(axis=(1, 3)) > 60)[2:ROWS - 1].mean() < 0.1
