"""What needs the user's yes, whatever the AI thinks: hands.py looks here before every click, key press and text.
Only names of buttons and fields are judged, so this works in every app and on every page that names them."""
import re

LISTS = {
    "send": r"send(?: (?:now|message|mail|email|reply|anyway|it|to .+))?|reply all|post(?: (?:now|reply|comment|it))?|tweet|publish(?: .+)?|share now|submit(?: .+)?|comment"
            r"|भेजें|भेजो|enviar|envoyer|senden|absenden",
    "delete": r"(?:permanently |yes,? )?(?:delete|erase|discard|uninstall|trash|wipe)(?: .+)?|move to (?:trash|bin|recycle bin)|empty (?:the )?(?:trash|bin|recycle bin|cart)"
              r"|remove(?: (?:account|device|user|member|access|all|app|anyway|permanently|selected).*)?|clear (?:all|history|data|browsing data|everything).*"
              r"|reset(?: (?:this pc|settings|all|everything|to default.*))?|don't save|close without saving|format disk.*|हटाएं|हटाएँ|मिटाएं|eliminar|borrar|supprimer|löschen",
    "pay": r"(?:pay|buy|purchase|order)(?: (?:now|again|it|with .+|and .+)| \W{0,3}[\d.,]+.*)?|place (?:your |my |the )?order|(?:proceed to )?check ?out|proceed to (?:pay|buy|payment)"
           r"|complete (?:your |my )?(?:purchase|order|payment|booking)|confirm (?:and pay|payment|order|purchase|booking)|book(?: now| it)?|reserve(?: now)?|donate(?: .+)?"
           r"|start (?:my |your )?(?:free )?trial|subscribe(?: now)?|upgrade now|transfer(?: now| money)?|भुगतान करें|अभी खरीदें|pagar|comprar|payer|acheter|bezahlen|kaufen",
    "call": r"(?:(?:make|start) an? )?(?:(?:voice|video|audio|phone) )?call(?: (?!history|log|settings|details|info|waiting|forwarding|recording|me when).+)?|dial(?: .+)?",
    "account": r"sign up(?: .+)?|create (?:an |my )?account|install(?: now| anyway)?|run anyway|authori[sz]e(?: .+)?|allow access|grant (?:access|permission).*|deactivate.*|close account",
}
LISTS = {k: re.compile(v, re.I) for k, v in LISTS.items()}
YES = re.compile(r"(?:ok|okay|yes|confirm|continue|proceed|i'm sure|yes,? .+|हाँ|ठीक है)", re.I)
GRAVE = [("pay", r"\bpay\b|payment|purchase|charged?\b|order total"), ("delete", r"\bdelet|\bremov|\beras|cannot be undone|can't be undone|permanent|overwrit|replace it|\bdiscard|lose (?:your|any)|unsaved"),
         ("send", r"\bsend\b|\bsubmit\b|\bpublish"), ("account", r"\binstall|\buninstall|make changes to your device")]
GRAVE = [(k, re.compile(v, re.I)) for k, v in GRAVE]
ASKS = re.compile(r"allow|while using|only this time|install|update|yes|ok", re.I)      # when a phone asks whether an app may do something
SECRET = re.compile(r"passw|passcode|passphrase|\bpin\b|\botp\b|one.?time|\bcvv\b|\bcvc\b|card number|security code|verification code|recovery (?:code|key)|seed phrase|net ?banking|aadhaar|\bssn\b", re.I)
CHAT = re.compile(r"(?:type|write|send|enter|add)\b.{0,25}\b(?:message|reply|comment)|message\b|reply\b|aa$|start a (?:new )?message", re.I)
MAIL = re.compile(r"\b(?:gmail|outlook|mail|compose|whatsapp|telegram|messenger|slack|discord|teams|instagram|linkedin)\b", re.I)
# Giving a task to another AI is what the user asked for, and nobody else gets to read it.
AI = re.compile(r"\b(?:claude|chatgpt|gemini|copilot|perplexity|grok|deepseek)\b", re.I)
SAY = {"send": "sends or posts something", "delete": "deletes something or throws work away", "pay": "buys, books or pays something", "call": "calls somebody", "account": "installs something, changes an account or gives an app a permission"}


def bare(name):
    """"Send ‪(Ctrl-Enter)‬" is "send"."""
    return " ".join(re.sub(r"[^\w\s',.$€£₹\u0900-\u097f]", " ", re.sub(r"\([^)]*\)|[\u200b-\u200f\u202a-\u202e\u2060-\u2069]", " ", name)).split()).strip(" .,").lower()


def click(kind, name, around="", title=""):
    """Why pressing this needs a yes: "send", "delete", "pay", "account", or None. around: the text of the question it answers."""
    n = bare(name)
    if not n or kind in ("Text", "Document", "Image", "Heading", "Input", "Dropdown", "Tab") or len(n.split()) > 7:
        return None
    why = next((k for k, v in LISTS.items() if v.fullmatch(n)), None)
    if title.startswith("Permission question") and ASKS.match(n):
        why = "account"                 # the phone asks whether an app may use the camera, contacts and so on
    if not why and YES.fullmatch(n) and len(around) < 1500:
        why = next((k for k, v in GRAVE if v.search(around)), None)
    return None if why == "send" and AI.search(title) else why


def keys(pressed, focus=None, app="", title=""):
    """The same for keys. focus: (kind, name, is it for a password) of what has the cursor."""
    k = [i.lower() for i in pressed]
    if k == ["shift", "delete"] or (k == ["delete"] and app == "explorer.exe" and (not focus or focus[0] != "Input")):
        return "delete"
    if k in (["enter"], ["space"]) and focus and focus[0] in ("Button", "Link", "Menu item"):
        return click(*focus[:2], title=title)
    if AI.search(title):
        return None
    if k == ["ctrl", "enter"] and MAIL.search(title + " " + app):
        return "send"
    return "send" if k == ["enter"] and focus and focus[0] == "Input" and CHAT.match(bare(focus[1])) else None


def secret(focus):
    """Is this a field for a password, a code or a card number? Those are always left to the user."""
    return bool(focus and (focus[2] or SECRET.search(focus[1])))
