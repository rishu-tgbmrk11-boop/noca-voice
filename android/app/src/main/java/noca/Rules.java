package noca;

/** Written by android/build_rules.py. Do not change it here: change gate.py, phone.py or brain.py and run that again. */
public final class Rules {
    public static final String[][] LISTS = {
        {"send", "send(?: (?:now|message|mail|email|reply|anyway|it|to .+))?|reply all|post(?: (?:now|reply|comment|it))?|tweet|publish(?: .+)?|share now|submit(?: .+)?|comment|\u092d\u0947\u091c\u0947\u0902|\u092d\u0947\u091c\u094b|enviar|envoyer|senden|absenden"},
        {"delete", "(?:permanently |yes,? )?(?:delete|erase|discard|uninstall|trash|wipe)(?: .+)?|move to (?:trash|bin|recycle bin)|empty (?:the )?(?:trash|bin|recycle bin|cart)|remove(?: (?:account|device|user|member|access|all|app|anyway|permanently|selected).*)?|clear (?:all|history|data|browsing data|everything).*|reset(?: (?:this pc|settings|all|everything|to default.*))?|don't save|close without saving|format disk.*|\u0939\u091f\u093e\u090f\u0902|\u0939\u091f\u093e\u090f\u0901|\u092e\u093f\u091f\u093e\u090f\u0902|eliminar|borrar|supprimer|l\u00f6schen"},
        {"pay", "(?:pay|buy|purchase|order)(?: (?:now|again|it|with .+|and .+)| \\W{0,3}[\\d.,]+.*)?|place (?:your |my |the )?order|(?:proceed to )?check ?out|proceed to (?:pay|buy|payment)|complete (?:your |my )?(?:purchase|order|payment|booking)|confirm (?:and pay|payment|order|purchase|booking)|book(?: now| it)?|reserve(?: now)?|donate(?: .+)?|start (?:my |your )?(?:free )?trial|subscribe(?: now)?|upgrade now|transfer(?: now| money)?|\u092d\u0941\u0917\u0924\u093e\u0928 \u0915\u0930\u0947\u0902|\u0905\u092d\u0940 \u0916\u0930\u0940\u0926\u0947\u0902|pagar|comprar|payer|acheter|bezahlen|kaufen"},
        {"call", "(?:(?:make|start) an? )?(?:(?:voice|video|audio|phone) )?call(?: (?!history|log|settings|details|info|waiting|forwarding|recording|me when).+)?|dial(?: .+)?"},
        {"account", "sign up(?: .+)?|create (?:an |my )?account|install(?: now| anyway)?|run anyway|authori[sz]e(?: .+)?|allow access|grant (?:access|permission).*|deactivate.*|close account"},
    };
    public static final String[][] GRAVE = {
        {"pay", "\\bpay\\b|payment|purchase|charged?\\b|order total"},
        {"delete", "\\bdelet|\\bremov|\\beras|cannot be undone|can't be undone|permanent|overwrit|replace it|\\bdiscard|lose (?:your|any)|unsaved"},
        {"send", "\\bsend\\b|\\bsubmit\\b|\\bpublish"},
        {"account", "\\binstall|\\buninstall|make changes to your device"},
    };
    public static final String YES = "(?:ok|okay|yes|confirm|continue|proceed|i'm sure|yes,? .+|\u0939\u093e\u0901|\u0920\u0940\u0915 \u0939\u0948)";
    public static final String ASKS = "allow|while using|only this time|install|update|yes|ok";
    public static final String SECRET = "passw|passcode|passphrase|\\bpin\\b|\\botp\\b|one.?time|\\bcvv\\b|\\bcvc\\b|card number|security code|verification code|recovery (?:code|key)|seed phrase|net ?banking|aadhaar|\\bssn\\b";
    public static final String CHAT = "(?:type|write|send|enter|add)\\b.{0,25}\\b(?:message|reply|comment)|message\\b|reply\\b|aa$|start a (?:new )?message";
    public static final String AI = "\\b(?:claude|chatgpt|gemini|copilot|perplexity|grok|deepseek)\\b";
    public static final String[][] SAY = {{"send", "sends or posts something"}, {"delete", "deletes something or throws work away"}, {"pay", "buys, books or pays something"}, {"call", "calls somebody"}, {"account", "installs something, changes an account or gives an app a permission"}};
    public static final String MONEY = "bank|\\bupi|paisa|phonepe|paytm|bhim|npci|wallet|icici|hdfc|\\bsbi\\b|statebank|axis\\.mobile|kotak|binance|coinbase|metamask|zerodha|\\bgroww\\b|upstox|paypal|venmo|cashapp|revolut|\\bwise\\b|monzo|\\bn26\\b|\\bpay(?:ment|ments)?\\b|\\bmoney\\b|financ|finserv|\\bloans?\\b|\\bcred\\b|dreamplug|mobikwik|freecharge|myairtelapp|com\\.version1|\\bpnb\\b|infrasoft|naviapp|\\bnavi\\b|\\bindwin\\b|jupiter|gokiwi|com\\.pop\\.club|angel ?(?:one|mobile|broking)|\\bdhan\\b|indwealth|indmoney|coindcx|wazirx|coinswitch|fampay|famapp|bajaj|kreditbee|dream11|\\brummy|\\btrading\\b|\\bcrypto|bitcoin|\\bkraken\\b|robinhood|etoro|webull|klarna|\\bzelle\\b";
    public static final String VAULTS = "password|1password|bitwarden|keepass|dashlane|lastpass|protonpass|enpass|authenticator|authy|\\baegis\\b";
    /** kind, name, address, page for a key, then the models, best first */
    public static final String[][] BRAINS = {
        {"gemini", "Google Gemini", "https://generativelanguage.googleapis.com/v1beta/openai", "https://aistudio.google.com/apikey", "gemini-4-hydrogen", "gemini-helium", "gemini-3.8-flash", "gemini-3.6-flash", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite"},
        {"openrouter", "OpenRouter", "https://openrouter.ai/api/v1", "https://openrouter.ai/settings/keys", "openrouter/free"},
    };
}
