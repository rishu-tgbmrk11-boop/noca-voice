"""A pretend phone for test_phone.py: answers like android/hand/Hand.java, with a chat, a settings page and a permission question. Nothing real is touched."""
import base64, io, json, sys
from PIL import Image

W, H = 1080, 2400
here, chat, saver, did, off = "home", "", False, [], False
APPS = [["Chat", "org.chat", ".Main"], ["Settings", "com.android.settings", ".Settings"], ["PhonePe", "com.phonepe.app", ".Main"], ["Bitwarden", "com.x8bit.bitwarden", ".Main"], ["Camera", "org.camera", ".Main"], ["Diary", "org.diary", ".Main"]]
cursor, clip = None, [""]


def items():
    box = lambda n: [40, 200 + n * 150, 1040, 330 + n * 150]
    if here == "org.chat":
        return [["Text", "Dad", "", *box(0), False], ["Input", "Message", chat, *box(1), False], ["Button", "send", "", *box(2), False], ["Button", "Voice call", "", *box(3), False], ["Button", "", "", *box(4), False], ["Button", "self send icon", "", *box(2), False]]
    if here == "com.android.settings":
        return [["Checkbox", "Battery saver", "on" if saver else "off", *box(0), False], ["Item", "Reset options, Erase all data", "", *box(1), False], ["Input", "Screen lock password", "", *box(2), True]]
    if here == "org.camera":
        return [["Text", "Allow Camera to take pictures?", "", *box(0), False], ["Button", "While using the app", "", *box(1), False], ["Button", "Don't allow", "", *box(2), False]]
    if here in ("com.phonepe.app", "org.diary"):
        return [["Text", "SECRET", "", *box(0), False]]
    return [["Button", a[0], "", *box(n), False] for n, a in enumerate(APPS)]


def act(q):
    global here, chat, saver, cursor
    do = q["do"]
    if do == "read":
        label = next((a[0] for a in APPS if a[1] == here), "Home")
        return {"app": here, "label": label, "title": label, "keyboard": cursor is not None, "asks": here == "org.camera", "width": W, "height": H, "items": items()}
    if do == "shot":
        o = io.BytesIO()
        k = min(1, q["height"] / H)
        im = Image.new("RGB", (round(W * k), round(H * k)), "white")
        im.paste((len(chat) * 9 % 255, 60 if saver else 200, hash(here) % 255), (0, 0, im.width, 100))
        im.save(o, "JPEG")
        return {"jpg": base64.b64encode(o.getvalue()).decode()}
    if do == "press":
        i = items()[q["item"]]
        if i[1] != q["name"]:
            return {"error": "It is gone. Look again."}
        did.append(i[1])
        if i[0] == "Input":
            cursor = i[1]
        elif i[1] == "send":
            chat = ""
        elif i[1] == "Battery saver":
            saver = not saver
        elif here == "home":
            here = next(a[1] for a in APPS if a[0] == i[1])
        return {}
    if do == "focus":
        i = next((i for i in items() if i[1] == cursor), None)
        return {"name": i[1], "value": i[2], "secret": i[7]} if i else {}
    if do == "type":
        chat += q["text"]
        did.append("typed " + q["text"])
        return {"value": chat}
    if do == "key":
        if q["key"] == "home":
            here, cursor = "home", None
        did.append("key " + q["key"])
        return {}
    if do in ("tap", "scroll", "drag"):
        did.append(" ".join(str(q[k]) for k in ("do", "x", "y")))
        return {}
    if do == "apps":
        return {"apps": APPS}
    if do == "state":
        return {"on": True, "locked": off, "battery": 82}
    if do == "screen":
        did.append(f"screen {q['own']}")
        if q["own"]:
            here = ""
        elif not here:
            here = "home"
        return {"display": 7 if q["own"] else 0, "width": W, "height": H}
    if do == "clipboard":
        if "text" in q:
            clip[0] = q["text"]
            return {}
        return {"text": clip[0]}
    if do == "test open":                # what `adb shell cmd activity start-activity` does on a real one
        here, cursor = q["app"], None
        return {}
    if do == "test did":
        out, did[:] = list(did), []
        return {"did": out}
    return {} if do == "idle" else {"error": "unknown: " + do}


print(json.dumps({"ready": True, "width": W, "height": H, "android": "16", "sdk": 36, "model": "Pretend", "maker": "Test", "touch": True, "context": True}), flush=True)
for line in sys.stdin:
    print(json.dumps(act(json.loads(line)), ensure_ascii=False), flush=True)
