"""Writes Rules.java out of gate.py, phone.py and brain.py, so that the app asks before the same buttons and blocks the same apps as the laptop version."""
import json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import brain, gate, phone

text = lambda s: json.dumps(s, ensure_ascii=True)       # good for Java too
many = lambda l: "{" + ", ".join(text(x) for x in l) + "}"
OUT = os.path.join(HERE, "app", "src", "main", "java", "noca", "Rules.java")


def rules():
    return f"""package noca;

/** Written by android/build_rules.py. Do not change it here: change gate.py, phone.py or brain.py and run that again. */
public final class Rules {{
    public static final String[][] LISTS = {{
{chr(10).join(f"        {many((k, v.pattern))}," for k, v in gate.LISTS.items())}
    }};
    public static final String[][] GRAVE = {{
{chr(10).join(f"        {many((k, v.pattern))}," for k, v in gate.GRAVE)}
    }};
    public static final String YES = {text(gate.YES.pattern)};
    public static final String ASKS = {text(gate.ASKS.pattern)};
    public static final String SECRET = {text(gate.SECRET.pattern)};
    public static final String CHAT = {text(gate.CHAT.pattern)};
    public static final String AI = {text(gate.AI.pattern)};
    public static final String[][] SAY = {{{", ".join(many(i) for i in gate.SAY.items())}}};
    public static final String MONEY = {text(phone.MONEY.pattern)};
    public static final String VAULTS = {text(phone.VAULTS.pattern)};
    /** kind, name, address, page for a key, then the models, best first */
    public static final String[][] BRAINS = {{
{chr(10).join(f"        {many((k, b['name'], b['base'], b['page'], *b['models']))}," for k, b in brain.KINDS.items())}
    }};
}}
"""


if __name__ == "__main__":
    if "--check" in sys.argv:
        sys.exit(0 if open(OUT, encoding="utf-8").read() == rules() else "Rules.java is old: run android/build_rules.py")
    open(OUT, "w", encoding="utf-8", newline="\n").write(rules())
