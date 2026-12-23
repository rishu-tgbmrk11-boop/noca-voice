"""How much of the user's Claude plan a command used. Claude Code reports these numbers by itself together with its answers,
so nothing extra is asked and no command takes longer."""
import re, time

PLAN = r"(?:(?:of|my|the|your|claude|claude's|5 hour|five hour|weekly|plan|session) )*"
UNIT = PLAN + r"(?:limits?|usage|credits?|tokens?|quota|percent(?:age)?)"
IT = r"(?:(?:that|this|it|you)|(?:(?:my|the|your|that|this) )?(?:(?:last|previous) )?(?:command|task|one|job))"
START = r"(?:(?:so|and|hey|bro|bhai|please|tell me|can you|check|now|just|okay) )*"
LAST = re.compile(START + rf"how (?:much|many)(?:(?: {UNIT})*(?: did| does| has| have)?(?: {UNIT})* {IT}(?: just)? (?:use|used|consumed?)(?: up)?(?: {UNIT})*"
                  # "How much does it cost" alone may be about something in a shop
                  rf"|(?: {UNIT})+(?: did| does)? {IT} (?:cost|take|took|spend|spent)|(?: {UNIT})+(?: was| were| is| got)? (?:used|spent) (?:by|in|for|on) {IT})")
NOW = re.compile(START + rf"(?:how (?:much|many) {PLAN}(?:limit|usage|quota)(?: is| do i have| have i| did i)?(?: still| already)? (?:left|used?|remaining)"
                 rf"|how much (?:is|do i have) left (?:of|in|on) {PLAN}(?:limit|usage|quota)|(?:what is|what's|show me) my (?:claude |plan )?(?:limit|usage|quota))(?: now| today)?")
MAYBE = re.compile(r"\b(limits?|usage|credits?|tokens?|quota|percent(age)?)\b|%", re.I)


def read(info):
    """{"five_hour": (percent used, when it starts again)} from the report. Empty with an API key, or if the report looks different one day."""
    try:
        windows = info.get("unifiedWindows") or {info.get("rateLimitType"): info}
        return {k: (round(100 * w["utilization"]), w.get("resetsAt") or 0) for k, w in windows.items()
                if k in ("five_hour", "seven_day") and isinstance(w.get("utilization"), (int, float))}
    except (AttributeError, TypeError, ValueError):
        return {}


class Meter:
    def __init__(self):
        self.limits, self.before = {}, None     # the newest report, and the one when the command began
        self.total = self.cost = 0.0            # dollars at API prices: of the whole session, and of this command
        self.requests = 0                       # with a key for another AI: free ones allow some number of these per day
        self.last = ""                          # what to say about the last command
        self.known, self.replies = False, 0     # did this session report yet, and how often did Claude reply to this command

    def connected(self):
        self.total, self.known = 0.0, False     # a new session counts from zero, and always sends a report first

    def begin(self):
        self.before, self.cost, self.replies, self.requests = None, 0.0, 0, 0

    def report(self, info):
        """Comes right after a reply of Claude, if the numbers changed. They are from before that reply."""
        new = read(info)
        if new:
            self.limits, self.known = {**self.limits, **new}, True
            self.before = self.before or self.limits

    def replying(self):
        self.replies += 1
        if self.replies > 1 and self.known:     # no report after the first reply: nothing had changed since the last one
            self.before = self.before or self.limits

    def result(self, m):
        if self.known:
            self.before = self.before or self.limits
        self.requests += m.get("requests") or 0
        total = m.get("total_cost_usd")
        if isinstance(total, (int, float)):
            self.cost, self.total = self.cost + max(0, total - self.total), total

    def share(self):
        """Percent of the 5-hour limit since the command began. None if unknown, or if the limit started again meanwhile."""
        a, b = (self.before or {}).get("five_hour"), self.limits.get("five_hour")
        return max(0, b[0] - a[0]) if a and b and abs(a[1] - b[1]) < 600 else None

    def finish(self, counts=True):
        """The command is done. Returns the text for the log. `counts` is False for words that were not a command."""
        five, week, share = self.limits.get("five_hour"), self.limits.get("seven_day"), self.share()
        if counts:
            if self.requests:
                self.last = f"That took {self.requests} request{'' if self.requests == 1 else 's'} to your AI. A free key allows only some number of them per day."
            elif not five:
                self.last = f"That was worth about {max(1, round(100 * self.cost))} cents." if self.cost else "Claude did not tell me."
            else:
                self.last = ("I can't tell exactly." if share is None else
                             f"{f'About {share}' if share else 'Less than 1'} percent of your 5-hour limit.") + f" {five[0]} percent of it is used now."
        parts = [f"5-hour limit {five[0]}%" + (f" (+{share})" if share is not None else "")] if five else []
        parts += [f"week {week[0]}%"] if week else []
        return ", ".join(parts + ([f"worth ${self.cost:.2f}"] if self.cost else []) + ([f"{self.requests} requests"] if self.requests else []))

    def without_claude(self):
        self.last = "Nothing. I did that without Claude."

    def now(self):
        five, week = self.limits.get("five_hour"), self.limits.get("seven_day")
        if not five:
            return "I only know that after a command for Claude."
        over = five[1] and five[1] < time.time()
        return (("Your 5-hour limit has started again since my last command." if over else f"{five[0]} percent of your 5-hour limit is used."
                 + (f" It starts again at {time.strftime('%I:%M %p', time.localtime(five[1])).lstrip('0')}." if five[1] else ""))
                + (f" For the week it is {week[0]} percent." if week else ""))

    def asked(self, text):
        """The answer to "how much did that use?" or "how much limit is left?", at once. None if it is about something else."""
        t = " ".join(re.sub(r"[^\w\s']", " ", text.lower().replace("%", " percent ").replace("’", "'")).split())
        if LAST.fullmatch(t):
            return self.last or "I have not done anything with Claude yet."
        return self.now() if NOW.fullmatch(t) else None

    def note(self, command):
        """For Claude, when the question was put in another way."""
        if not self.limits or not MAYBE.search(command):
            return ""
        return f"(If this is about how much of their Claude plan you used: the last command: {self.last or 'none yet'} Now: {self.now()})\n"
