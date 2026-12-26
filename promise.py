"""Most commands end with one action, and then the AI is asked once more, only to say "Done". So it may give its last sentence together with that action (say),
and what will newly be seen if it worked (shows). This decides whether that has really happened. Only then does the user hear the sentence at once.
The AI still looks at the result afterwards and corrects itself. When in doubt the answer here is no, and everything goes on as it always did."""
import inspect, json, re

TOLD = "The user has just been told: "
TOOLS = {"click", "click_on", "type_text", "press_keys", "do_steps", "open_app", "open_file", "open_website", "save_file", "remind", "laptop"}
OWN = {"open_app": "name", "open_file": "path"}         # what has to be in the title of the window then, if shows is left out
SURE = {"save_file", "remind"}                          # these check their work themselves, and fail loudly


def plain(text):
    return " " + " ".join(re.findall(r"\w+", str(text).lower())) + " "


def came_true(content, say):
    """Do the hands report that this sentence of the AI has come true? content: the result as Claude Code hands it over. Only the sentence that came with
    this very action counts, so that no page or file can put words into the assistant's mouth."""
    if isinstance(content, list):
        content = next((x.get("text", "") for x in content if x.get("type") == "text"), "")
    text = str(content or "")
    if text.startswith("{"):            # plain text comes wrapped as {"result": "..."}
        try:
            text = str(json.loads(text).get("result", ""))
        except (ValueError, AttributeError):
            return False
    return bool(say) and text.startswith(TOLD + say)


def lines(title, items):
    """What a window says: its title, and its items if it tells them. Items as in the answers for the AI, such as: Checkbox "Weekly report" = ticked"""
    return {"title": plain(title), "items": None if items is None else {plain(f"{i[0]} {i[1]} {i[2] or ''}") for i in items}}


def kept(tool, given, shows, before, after, windows):
    """before, after: lines(). windows: the titles of all windows now. True only if what was promised is there now and was not there before."""
    if tool in SURE:
        return True
    if tool == "laptop":
        return str(given.get("action", "")).lower().strip() in ("volume", "brightness")
    if not shows and tool in OWN:
        name = str(given.get(OWN[tool], "")).replace("\\", "/").rstrip("/").split("/")[-1]
        shows = re.sub(r"\.\w{1,5}$", "", name) if tool == "open_file" else name
    gone, want = shows.strip().startswith("-"), plain(shows)
    if not want.strip():
        return False
    if gone:                            # a window that is closed. A question such as "Save changes?" in front of it does not count
        return want in before["title"] and not any(want in plain(w) for w in windows)
    if want in before["title"] or before["items"] and any(want in l for l in before["items"]):
        return False                    # it was there already, so it proves nothing
    if want in after["title"]:
        return True
    return before["items"] is not None and any(want in l for l in after["items"] or ())


def with_promise(f, counted):
    """Gives a tool the two things more that the AI may fill in."""
    old = inspect.signature(f)
    more = [inspect.Parameter(n, inspect.Parameter.KEYWORD_ONLY, default="", annotation=str) for n in ("say", "shows")]
    counted.__signature__ = old.replace(parameters=[*old.parameters.values(), *more])
    counted.__annotations__ = {**getattr(f, "__annotations__", {}), "say": str, "shows": str}
    return counted
