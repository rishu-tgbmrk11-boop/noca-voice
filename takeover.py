"""Notices that the user took the mouse. No hooks, so the mouse never becomes slower."""


class TakeOver:
    FAR, REST = 40, 0.15                # pixels that are not just a bump of the table; seconds after an action of its own

    def __init__(self):
        self.actions, self.since, self.place = None, 0, None

    def begin(self, actions):
        """A new command starts. Until it has clicked or typed something, the user may move the mouse freely."""
        self.first = self.actions = actions
        self.place = None

    def look(self, now, place, actions, asking=False):
        """`actions` counts up at the start and at the end of each action, so it is odd while one is going on.
        Returns True if the pointer moved while the agent did not move it."""
        if asking or actions % 2 or actions == self.first:
            self.place, self.since = None, now + (2 if asking else 0)     # a hand leaving the Yes button is fine too
            self.actions = actions
            return False
        if actions != self.actions:
            self.actions, self.place, self.since = actions, None, now
        if now - self.since < self.REST:
            return False
        if self.place is None:
            self.place = place
        return abs(place[0] - self.place[0]) + abs(place[1] - self.place[1]) > self.FAR
