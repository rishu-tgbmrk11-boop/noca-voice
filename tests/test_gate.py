"""Which buttons, keys and fields need the user's yes."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.stdout.reconfigure(encoding="utf-8")
import gate

ASKS = {"send": ["Send", "Send (Ctrl-Enter)", "Send \u202a(Ctrl-Enter)\u202c", "Post", "Tweet", "Submit application", "Publish", "Send to Asha", "भेजें", "Enviar"],
        "delete": ["Delete", "Delete 3 items", "Delete permanently", "Don't save", "Remove", "Move to Trash", "Empty Recycle Bin", "Uninstall", "Clear browsing data", "Yes, delete", "हटाएं"],
        "pay": ["Buy now", "Place your order", "Pay ₹499", "Pay now", "Checkout", "Check out", "Proceed to Buy", "Subscribe", "Order now", "Confirm booking", "Start free trial"],
        "call": ["Call", "Voice call", "Make a call", "Start a video call", "Call Dad", "Call Mobile (987) 654-3210"],
        "account": ["Install", "Sign up", "Create account", "Run anyway", "Allow access"]}
FREE = ["Calls", "Call history", "Call settings", "Recall", "Reply", "Share", "Save", "Open", "Orders", "Blog posts", "Remove filter", "Format", "Sign in", "Next", "Order history", "Delivery", "Payments", "Booking details", "Sent", "Add to cart",
        "Comments", "OK", "Yes", "Reset filters", "Buyers guide", "Posts", "Download", "Clear", "Cancel", "Search", "Send feedback to us about how this very page works"]
bad = 0


def same(what, got, want):
    global bad
    if got != want:
        bad += 1
        print("BAD", what, "|", got, "instead of", want)


n = 0
for why, names in ASKS.items():
    for name in names:
        n += 1
        same(name, gate.click("Button", name), why)
for name in FREE:
    n += 1
    same(name, gate.click("Button", name), None)
for what, got, want in [
        ("a question about deleting", gate.click("Button", "Yes", "Delete it? This cannot be undone."), "delete"), ("replacing a file", gate.click("Button", "Yes", "report.txt already exists. Do you want to replace it?"), "delete"),
        ("a harmless message", gate.click("Button", "OK", "The file was saved."), None), ("only a text on the page", gate.click("Text", "Delete"), None),
        ("a task for another AI", gate.click("Button", "Send", title="ChatGPT - Google Chrome"), None), ("but not deleting there", gate.click("Button", "Delete", title="ChatGPT - Google Chrome"), "delete"),
        ("enter in a chat", gate.keys(["enter"], ("Input", "Type a message", False), title="WhatsApp"), "send"), ("enter in a search", gate.keys(["enter"], ("Input", "Search or start a new chat", False)), None),
        ("enter in an address", gate.keys(["enter"], ("Input", "Address and search bar", False)), None), ("ctrl+enter in a mail", gate.keys(["ctrl", "enter"], None, title="Compose - Gmail"), "send"),
        ("ctrl+enter in a spreadsheet", gate.keys(["ctrl", "enter"], None, title="Budget - Excel"), None), ("the delete key on a file", gate.keys(["delete"], ("Item", "photo.jpg", False), "explorer.exe"), "delete"),
        ("the delete key in a text", gate.keys(["delete"], ("Input", "Notes", False), "notepad.exe"), None), ("enter on a button", gate.keys(["enter"], ("Button", "Delete", False)), "delete"),
        ("shift+delete", gate.keys(["shift", "delete"]), "delete"), ("a chat with an AI", gate.keys(["enter"], ("Input", "Message ChatGPT", False), title="ChatGPT"), None),
        ("a phone asks for an app", gate.click("Button", "While using the app", title="Permission question of the phone"), "account"), ("refusing it", gate.click("Button", "Don't allow", title="Permission question of the phone"), None),
        ("a password", gate.secret(("Input", "", True)), True), ("a card number", gate.secret(("Input", "Card number", False)), True), ("an address", gate.secret(("Input", "Shipping address", False)), False),
        ("spinning", gate.secret(("Input", "Shopping list", False)), False)]:
    n += 1
    same(what, got, want)
print(f"{bad} wrong" if bad else f"all {n} rules pass")
sys.exit(bool(bad))
