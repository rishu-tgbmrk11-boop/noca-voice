package noca

import android.media.AudioManager
import android.os.SystemClock
import android.util.Log
import android.view.KeyEvent
import java.text.SimpleDateFormat
import java.util.Calendar
import java.util.Date
import java.util.Locale

/** Everyday things that are plain enough to do at once, without the AI: it takes some seconds, these take none.
 *  Only whole sentences count, so "turn on the flashlight and call Dad" still goes to the AI. */
object Instant {
    private const val THE = "(?:the |my |this |your )?"
    private const val TORCH = "(?:flash ?light|torch(?: ?light)?)"
    private val polite = Regex("^(?:please |hey |ok |okay |can you |could you |will you |just )+|(?: please| now| for me| bro| bhai| yaar| thanks| thank you)+$")
    private val numbers = ("a an one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty").split(" ")
        .mapIndexed { n, w -> w to maxOf(1, n - 1).toDouble() }.toMap() + mapOf("half an" to .5, "half a" to .5, "thirty" to 30.0, "forty" to 40.0, "forty five" to 45.0, "fifty" to 50.0, "sixty" to 60.0)

    private class Rule(pattern: String, val act: (Hands, Store, List<String>) -> String?) { val words = Regex(pattern) }
    private fun rule(pattern: String, act: (Hands, Store, List<String>) -> String?) = Rule(pattern, act)
    private fun key(name: String, say: String) = { h: Hands, _: Store, _: List<String> -> if (h.locked) "Unlock the phone first." else { h.leave(); h.key(name); say } }

    private val rules = listOf(
        rule("(?:how (?:much|full)(?: is)?|what is|what's|whats|check|tell me|show me)? ?${THE}(?:phone(?:'s)? )?battery(?: level| percentage| percent| charge| status| left| is left| do i have| have i got| is there)*") { h, _, _ -> h.phone("battery", "", -1.0, "") },
        rule("(?:turn|switch|put) (on|off) $THE$TORCH|(?:(?:turn|switch|put) )?$THE$TORCH (on|off)") { h, _, m ->
            val on = m.last { it.isNotEmpty() }
            h.phone("flashlight $on", "", -1.0, "")
            "The flashlight is $on."
        },
        rule("(?:set |turn |put |make )?${THE}volume (?:up to |down to |to |at )?(\\d{1,3}) ?(?:%|percent)?") { h, _, m -> m[1].toInt().takeIf { it <= 100 }?.let { h.phone("volume", "", it.toDouble(), ""); "The volume is at $it percent." } },
        rule("(?:turn |put )?${THE}volume (up|down)|turn (up|down) ${THE}volume|(?:increase|raise) ${THE}volume|(?:decrease|lower|reduce) ${THE}volume|(?:make it )?(louder|quieter)") { h, _, m ->
            val up = Regex("\\b(up|increase|raise|louder)\\b").containsMatchIn(m[0])
            val a = h.getSystemService(AudioManager::class.java)
            repeat(3) { a.adjustStreamVolume(AudioManager.STREAM_MUSIC, if (up) AudioManager.ADJUST_RAISE else AudioManager.ADJUST_LOWER, AudioManager.FLAG_SHOW_UI) }
            if (up) "Louder." else "Quieter."
        },
        rule("(?:set |start )?${THE}(?:a )?timer (?:for |of )?(half an?|forty five|[\\w.]+) (second|minute|min|hour)s?|(?:set |start )?(?:a )?(half an?|forty five|[\\w.]+)[ -](second|minute|min|hour) timer") { h, _, m ->
            val (n, unit) = m.drop(1).filter { it.isNotEmpty() }
            val count = n.toDoubleOrNull() ?: numbers[n]
            val minutes = (count ?: 0.0) * when (unit) { "second" -> 1 / 60.0; "hour" -> 60.0; else -> 1.0 }
            if (minutes <= 0 || minutes > 1440) null
            else { h.phone("timer", "", minutes, ""); "The timer runs: $n ${if (unit == "min") "minute" else unit}${if (count == 1.0 || n.startsWith("half")) "" else "s"}." }
        },
        rule("(?:set |put |make )?${THE}(?:an )?alarm (?:for |at |to |on )?(?:tomorrow (?:at )?)?(\\d{1,2})(?:[: .](\\d{2}))? ?(a ?m|p ?m|in the morning|in the evening|at night)(?: tomorrow)?(?: morning| evening| night)?|" +
            "wake me up (?:tomorrow )?(?:at )?(\\d{1,2})(?:[: .](\\d{2}))? ?(a ?m|p ?m|in the morning|in the evening)(?: tomorrow)?") { h, _, m ->
            val (hour, minute, half) = if (m[1].isNotEmpty()) m.slice(1..3) else m.slice(4..6)
            alarm(h, hour.toInt(), minute.toIntOrNull() ?: 0, half, "tomorrow" in m[0])
        },
        rule("what(?:'s| is)? (?:the )?time(?: is it)?(?: right)?|what time is it|tell me the time") { _, _, _ -> "It is ${SimpleDateFormat("h:mm a", Locale.ENGLISH).format(Date())}." },
        rule("what(?:'s| is)? (?:the |today's )?(?:date|day)(?: is it)?(?: today)?|what day is (?:it|today)(?: today)?|what is today") { _, _, _ -> "It is ${SimpleDateFormat("EEEE, d MMMM", Locale.ENGLISH).format(Date())}." },
        rule("go back|back") { h, s, m -> key("back", "Back.")(h, s, m) },
        rule("(?:go )?(?:to )?${THE}home(?: screen)?") { h, s, m -> key("home", "Home.")(h, s, m) },
        rule("(?:open |show )?(?:me )?${THE}(?:recent apps|recents)") { h, s, m -> key("recents", "Your recent apps.")(h, s, m) },
        rule("(?:open |show |pull down )(?:me )?${THE}notifications?(?: panel| bar)?") { h, s, m -> key("notifications", "Your notifications.")(h, s, m) },
        rule("lock $THE(?:phone|screen)") { h, _, _ -> h.key("lock"); "Locked." },
        rule("(?:take|make) (?:a )?screen ?shot") { h, _, _ -> if (h.locked) "Unlock the phone first." else { h.shoot(); "" } },
        rule("scroll (up|down)|page (up|down)") { h, _, m -> if (h.locked) "Unlock the phone first." else { h.leave(); if (h.scroll(m.last { it.isNotEmpty() }, null)) "" else "This is the end." } },
        rule("(pause|stop)(?: ${THE}(?:music|song|video|playback|it))?|(play|resume)(?: ${THE}(?:music|song|video|playback))?|(?:play )?${THE}(next)(?: (?:song|track|one))?|skip(?: this| the)?(?: song| track)?|(?:play )?${THE}(previous|last) (?:song|track)") { h, _, m ->
            val what = m.drop(1).firstOrNull { it.isNotEmpty() } ?: "next"
            val code = when (what) { "pause", "stop" -> KeyEvent.KEYCODE_MEDIA_PAUSE; "next" -> KeyEvent.KEYCODE_MEDIA_NEXT; "previous", "last" -> KeyEvent.KEYCODE_MEDIA_PREVIOUS; else -> KeyEvent.KEYCODE_MEDIA_PLAY }
            val a = h.getSystemService(AudioManager::class.java)
            for (way in intArrayOf(KeyEvent.ACTION_DOWN, KeyEvent.ACTION_UP)) a.dispatchMediaKeyEvent(KeyEvent(way, code))
            ""
        },
        rule("(?:open|start|launch) $THE(.+?)(?: app)?") { h, s, m -> open(h, s, m[1]) },
    )

    /** What to say after it was done, "" if there is nothing to say, or null if this is one for the AI. */
    fun run(hands: Hands, store: Store, command: String): String? {
        val began = SystemClock.uptimeMillis()
        val said = command.lowercase().replace(Regex("\\b([ap])\\.\\s?m\\b\\.?"), "$1m").replace(Regex("[?!,]|\\.$"), " ").replace(Regex("\\s+"), " ").trim().replace(polite, "").trim()
        for (r in rules) {
            val m = r.words.matchEntire(said) ?: continue
            val reply = try { r.act(hands, store, m.groupValues) } catch (e: Problem) { return e.message } catch (e: RuntimeException) { null } ?: return null
            Log.i("noca", "0 requests, ${(SystemClock.uptimeMillis() - began) / 1000.0} s, at once")
            return reply
        }
        return null
    }

    private fun alarm(h: Hands, hour: Int, minute: Int, half: String, tomorrow: Boolean): String? {
        if (hour !in 1..12 || minute > 59 || "night" in half && hour < 6) return null       // 2 at night may mean anything
        val at = hour % 12 + if (half.startsWith("p") || "evening" in half || "night" in half && hour != 12) 12 else 0
        val now = Calendar.getInstance().run { get(Calendar.HOUR_OF_DAY) * 60 + get(Calendar.MINUTE) }
        if (tomorrow && at * 60 + minute > now) return null         // the clock would let it ring today already
        return h.phone("alarm", "%02d:%02d".format(at, minute), -1.0, "")
    }

    /** Only an app with exactly this name, and only one: everything else needs a thought. */
    private fun open(h: Hands, s: Store, name: String): String? {
        val app = h.apps().filter { it.label.lowercase().trim() == name }.distinctBy { it.id }.singleOrNull() ?: return null
        Gate.blocked(app.id, app.label, s.hidden)?.let { return if (app.id in s.hidden) "You hid ${app.label} from me." else "I do not open money or password apps. Please open ${app.label} yourself." }
        if (h.locked) return "Unlock the phone first."
        h.open(app)
        return "${app.label} is open."
    }
}
