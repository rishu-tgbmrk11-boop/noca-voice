package noca

import java.util.regex.Pattern

/** What needs the user's yes, whatever the AI thinks. The same rules as gate.py on the laptop. */
object Gate {
    private fun p(s: String): Pattern = Pattern.compile(s, Pattern.CASE_INSENSITIVE or Pattern.UNICODE_CASE)
    private val lists = Rules.LISTS.map { it[0] to p(it[1]) }
    private val grave = Rules.GRAVE.map { it[0] to p(it[1]) }
    private val yes = p(Rules.YES)
    private val asks = p(Rules.ASKS)
    private val secrets = p(Rules.SECRET)
    private val chat = p(Rules.CHAT)
    private val ai = p(Rules.AI)
    private val money = p(Rules.MONEY)
    private val vaults = p(Rules.VAULTS)
    private val brackets = Regex("\\([^)]*\\)|[\\u200b-\\u200f\\u202a-\\u202e\\u2060-\\u2069]")
    private val signs = Regex("[^\\p{L}\\p{M}\\p{N}_\\s',.$€£₹]")
    val say = Rules.SAY.associate { it[0] to it[1] }

    fun bare(name: String) = name.replace(brackets, " ").replace(signs, " ").trim().split(Regex("\\s+")).joinToString(" ").trim(' ', '.', ',').lowercase()

    /** Why pressing this needs a yes, or null. around: the text of the question it answers. */
    fun click(kind: String, name: String, around: String = "", title: String = "", question: Boolean = false): String? {
        val n = bare(name)
        if (n.isEmpty() || kind in setOf("Text", "Image", "Heading", "Input", "Dropdown", "Tab") || n.split(" ").size > 7) return null
        if (question && asks.matcher(n).lookingAt()) return "account"
        val why = lists.firstOrNull { it.second.matcher(n).matches() }?.first
            ?: if (yes.matcher(n).matches() && around.length < 1500) grave.firstOrNull { it.second.matcher(around).find() }?.first else null
        return if (why == "send" && ai.matcher(title).find()) null else why
    }

    /** Pressing Enter in this field. */
    fun enter(field: String, title: String) = if (!ai.matcher(title).find() && chat.matcher(bare(field)).lookingAt()) "send" else null

    fun secret(name: String) = secrets.matcher(name).find()

    /** Why this app is off limits, or null. */
    fun blocked(app: String, label: String, hidden: Set<String>) = when {
        vaults.matcher("$app $label").find() -> "Blocked: this app holds the user's passwords. Leave it alone."
        money.matcher("$app $label").find() -> "Blocked: this is a money app. Only the user uses those. Tell them what is left to do there."
        app in hidden -> "$label is hidden from you: the user does not want you to see it. Leave it alone."
        else -> null
    }
}
