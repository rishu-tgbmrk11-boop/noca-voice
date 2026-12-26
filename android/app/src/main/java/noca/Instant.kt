package noca

import android.media.AudioManager
import android.os.SystemClock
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

    /** Commands in Hindi or Hinglish, also in Hindi letters, become the words that the rules know. */
    private val hindi = mapOf("टॉर्च" to "torch", "टार्च" to "torch", "फ्लैशलाइट" to "flashlight", "चालू" to "chalu", "ऑन" to "on", "ऑफ" to "off", "बंद" to "band", "बन्द" to "band", "करो" to "karo", "कर" to "kar", "करना" to "karo", "दो" to "do", "दे" to "do",
        "खोलो" to "kholo", "खोल" to "khol", "यूट्यूब" to "youtube", "यूटयूब" to "youtube", "व्हाट्सएप" to "whatsapp", "व्हाट्सऐप" to "whatsapp", "वॉट्सऐप" to "whatsapp", "इंस्टाग्राम" to "instagram", "क्रोम" to "chrome", "कैमरा" to "camera", "बैटरी" to "battery",
        "कितनी" to "kitni", "कितना" to "kitna", "कितने" to "kitne", "बजे" to "baje", "है" to "hai", "हैं" to "hai", "हुआ" to "hua", "टाइम" to "time", "समय" to "time", "क्या" to "kya", "वॉल्यूम" to "volume", "वॉल्युम" to "volume", "आवाज़" to "volume", "आवाज" to "volume",
        "बढ़ाओ" to "badhao", "बढ़ा" to "badha", "बढाओ" to "badhao", "कम" to "kam", "गाना" to "gaana", "गाने" to "gaana", "रोको" to "roko", "रोक" to "rok", "अगला" to "agla", "पिछला" to "pichla", "पीछे" to "peeche", "वापस" to "wapas", "जाओ" to "jao", "होम" to "home",
        "स्क्रीनशॉट" to "screenshot", "लो" to "lo", "ले" to "le", "फोन" to "phone", "फ़ोन" to "phone", "लॉक" to "lock", "पर" to "par", "पे" to "pe", "में" to "mein", "चलाओ" to "chalao", "चला" to "chala", "बजाओ" to "bajao", "बजा" to "baja", "को" to "ko", "कॉल" to "call", "लगाओ" to "lagao", "लगा" to "laga", "का" to "ka", "की" to "ki", "मेरा" to "my", "मेरी" to "my")
    private fun latin(s: String) = if (s.none { it in '\u0900'..'\u097f' }) s else s.split(" ").joinToString(" ") { hindi[it] ?: it }
    private const val DO = "(?: (?:kar|kara|karo|do|dena|dijiye|please))*"

    private class Rule(pattern: String, val open: Boolean, val act: (Hands, Store, List<String>) -> String?) { val words = Regex(pattern) }
    private fun rule(pattern: String, act: (Hands, Store, List<String>) -> String?) = Rule(pattern, false, act)
    /** With free words in it, so nobody can tell while the user is still speaking whether it is complete. */
    private fun free(pattern: String, act: (Hands, Store, List<String>) -> String?) = Rule(pattern, true, act)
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
        // Hindi and Hinglish
        rule("$TORCH (on|off|chalu|band|jala|jalao|bujha|bujhao)$DO") { h, _, m -> val on = m[1] in setOf("on", "chalu", "jala", "jalao"); h.phone("flashlight ${if (on) "on" else "off"}", "", -1.0, ""); "The flashlight is ${if (on) "on" else "off"}." },
        rule("(?:battery|charge) kitn[ia](?: percent| charge)?(?: hai| bachi hai)?|kitn[ia] battery(?: hai| bachi hai)?") { h, _, _ -> h.phone("battery", "", -1.0, "") },
        rule("(?:kitne baje(?: hai| hain)?|(?:time|samay) (?:kya|kitna) (?:hai|hua|hua hai|ho raha hai))") { _, _, _ -> "It is ${SimpleDateFormat("h:mm a", Locale.ENGLISH).format(Date())}." },
        rule("(?:volume|sound) (badha|badhao|kam)$DO") { h, _, m ->
            repeat(3) { h.getSystemService(AudioManager::class.java).adjustStreamVolume(AudioManager.STREAM_MUSIC, if (m[1] == "kam") AudioManager.ADJUST_LOWER else AudioManager.ADJUST_RAISE, AudioManager.FLAG_SHOW_UI) }
            if (m[1] == "kam") "Quieter." else "Louder."
        },
        rule("(?:gaana|music|song|video) (?:rok|roko|band|pause|stop)$DO") { h, _, _ -> media(h, KeyEvent.KEYCODE_MEDIA_PAUSE) },
        rule("(agla|next|pichla|previous) (?:gaana|song)(?: (?:chala|chalao|baja|bajao|laga|lagao))?$DO") { h, _, m -> media(h, if (m[1] in setOf("agla", "next")) KeyEvent.KEYCODE_MEDIA_NEXT else KeyEvent.KEYCODE_MEDIA_PREVIOUS) },
        rule("(?:peeche|wapas) (?:jao|chalo|ja)") { h, s, m -> key("back", "Back.")(h, s, m) },
        rule("home (?:pe |par |screen )*(?:jao|chalo|ja)") { h, s, m -> key("home", "Home.")(h, s, m) },
        rule("screen ?shot (?:le|lo|lelo)$DO") { h, _, _ -> if (h.locked) "Unlock the phone first." else { h.shoot(); "" } },
        // sums
        rule("(?:what is |what's |whats |how much is |calculate |work out )?(-?[\\d.]+) ?(plus|and|\\+|minus|-|times|x|into|multiplied by|\\*|divided by|by|/) ?(-?[\\d.]+)(?: is what| equals)?") { _, _, m -> sum(m[1].toDoubleOrNull(), m[2], m[3].toDoubleOrNull()) },
        rule("(?:what is |what's |whats |how much is |calculate )?([\\d.]+) ?(?:%|percent) of ([\\d.]+)") { _, _, m -> m[1].toDoubleOrNull()?.let { a -> m[2].toDoubleOrNull()?.let { b -> say(a * b / 100) } } },
        // straight to the right place of an app
        free("(?:open |go to )?youtube (?:and )?play (.+)|play (.+?) (?:on|in|from) youtube|youtube (?:pe|par|mein) (.+?) (?:chala|chalao|baja|bajao|laga|lagao|play)$DO") { h, s, m -> play(h, s, m.drop(1).first { it.isNotEmpty() }) },
        free("(?:open |go to )?youtube (?:and )?(?:search|look|find)(?: for| up)? (.+)|(?:search|look|find)(?: for| up)? (.+?) (?:on|in) youtube|search youtube for (.+)") { h, s, m ->
            m.drop(1).first { it.isNotEmpty() }.let { go(h, s, TUBE, "https://www.youtube.com/results?search_query=" + words(it), "Here is $it on YouTube.") } },
        free("(?:navigate|take me|directions|show me the way|give me directions|how do i get|get directions) (?:to|for) (.+)") { h, s, m -> go(h, s, "com.google.android.apps.maps", "https://www.google.com/maps/dir/?api=1&destination=" + words(m[1]), "Here is the way to ${m[1]}.") },
        free("google (.+)|search (.+?) on google|search (?:google|the web|the internet|online) for (.+)") { h, s, m -> m.drop(1).first { it.isNotEmpty() }.let { go(h, s, "", "https://www.google.com/search?q=" + words(it), "Here is what Google found.") } },
        free("play (.+?) (?:on|in|from) spotify") { h, s, m ->
            if ("com.spotify.music" in s.hidden) "You hid Spotify from me." else if (h.locked) "Unlock the phone first."
            else { h.open(android.content.Intent("android.media.action.MEDIA_PLAY_FROM_SEARCH").setPackage("com.spotify.music").putExtra("android.intent.extra.focus", "vnd.android.cursor.item/*").putExtra(android.app.SearchManager.QUERY, m[1])); "Playing ${m[1]} on Spotify." }
        },
        rule("open (?:the )?(.+?) settings|open settings (?:of|for) (.+)") { h, _, m -> if (h.locked) "Unlock the phone first." else { h.leave(); h.open(Doors.settings(m.drop(1).first { it.isNotEmpty() })); "Here are the settings." } },
        rule("(?:turn|switch|put) (on|off) $THE$SWITCHES|(?:turn|switch|put) $THE$SWITCHES (on|off)|$SWITCHES (on|off|chalu|band)$DO") { h, s, m -> switch(h, s, m.drop(1).filter { it.isNotEmpty() }) },
        rule("(?:go )?(?:to )?${THE}home(?: screen)?") { h, s, m -> key("home", "Home.")(h, s, m) },
        rule("(?:open |show )?(?:me )?${THE}(?:recent apps|recents)") { h, s, m -> key("recents", "Your recent apps.")(h, s, m) },
        rule("(?:open |show |pull down )(?:me )?${THE}notifications?(?: panel| bar)?") { h, s, m -> key("notifications", "Your notifications.")(h, s, m) },
        rule("lock $THE(?:phone|screen)") { h, _, _ -> h.key("lock"); "Locked." },
        rule("(?:take|make) (?:a )?screen ?shot") { h, _, _ -> if (h.locked) "Unlock the phone first." else { h.shoot(); "" } },
        rule("scroll (up|down)|page (up|down)") { h, _, m -> if (h.locked) "Unlock the phone first." else { h.leave(); if (h.scroll(m.last { it.isNotEmpty() }, null)) "" else "This is the end." } },
        rule("(pause|stop)(?: ${THE}(?:music|song|video|playback|it))?|(play|resume)(?: ${THE}(?:music|song|video|playback))?|(?:play )?${THE}(next)(?: (?:song|track|one))?|skip(?: this| the)?(?: song| track)?|(?:play )?${THE}(previous|last) (?:song|track)") { h, _, m ->
            val what = m.drop(1).firstOrNull { it.isNotEmpty() } ?: "next"
            val code = when (what) { "pause", "stop" -> KeyEvent.KEYCODE_MEDIA_PAUSE; "next" -> KeyEvent.KEYCODE_MEDIA_NEXT; "previous", "last" -> KeyEvent.KEYCODE_MEDIA_PREVIOUS; else -> KeyEvent.KEYCODE_MEDIA_PLAY }
            media(h, code)
        },
        free("(?:open|start|launch) $THE(.+?)(?: app)?") { h, s, m -> open(h, s, m[1]) },
        free("(.+?)(?: app)? (?:kholo|khol|open|chalu|start)$DO") { h, s, m -> open(h, s, m[1]) },
    )

    var opened = false                                  // it only opened something: what the user says next may belong to it
    private val OPENS = Regex("(?:open|start|launch|go to) .+|.+ (?:kholo|khol|open|chalu|start)( .*)?|(?:go )?(?:to )?home.*")

    /** What to say after it was done, "" if there is nothing to say, or null if this is one for the AI. */
    fun run(hands: Hands, store: Store, command: String, watch: Agent.Watcher? = null): String? {
        val began = SystemClock.uptimeMillis()
        val said = plain(command)
        if (watch != null) (try { people(hands, store, command, watch) } catch (e: Problem) { Diary.add("0 requests, a person: failed"); return e.message })?.let { Diary.add("0 requests, ${(SystemClock.uptimeMillis() - began) / 1000.0} s, at once, a person"); return it }
        for (r in rules) {
            val m = r.words.matchEntire(said) ?: continue
            val reply = try { r.act(hands, store, m.groupValues) } catch (e: Problem) { Diary.add("0 requests, at once: failed"); return e.message } catch (e: RuntimeException) { null } ?: return null
            opened = OPENS.matches(said) && !Regex("play|search|chala|baja").containsMatchIn(said)
            Diary.add("0 requests, ${(SystemClock.uptimeMillis() - began) / 1000.0} s, at once")
            return reply
        }
        return null
    }

    private fun plain(command: String) = latin(command.lowercase().replace(Regex("\\b([ap])\\.\\s?m\\b\\.?"), "$1m").replace(Regex("[?!,]|[.\u0964]$"), " ").replace(Regex("\\s+"), " ").trim()).replace(polite, "").trim()

    /** Is this already a whole command, so that nobody has to wait for more words? Only for the fixed ones, and for apps with exactly this name. */
    fun whole(said: String, apps: List<String>): Boolean {
        val p = plain(said)
        if (p.isEmpty() || p.last().isDigit()) return false         // "volume 5" may become "volume 50"
        val r = rules.firstOrNull { it.words.matches(p) } ?: return false
        if (!r.open) return true
        val name = Regex("(?:open|start|launch) $THE(.+)|(.+?) (?:kholo|khol do)").matchEntire(p)?.groupValues?.drop(1)?.firstOrNull { it.isNotEmpty() } ?: return false
        return apps.count { it.lowercase().trim() == name } == 1 && apps.none { it.lowercase().startsWith("$name ") }      // "WhatsApp" may become "WhatsApp Business"
    }

    /** The first step of a longer command that is beyond doubt: "open WhatsApp and ...". Returns what to tell the AI, or "". */
    fun ahead(h: Hands, s: Store, command: String): String {
        val m = Regex("(?:open|start|launch) $THE(.+?)(?: app)?,? (?:and|then|and then|aur) .+").matchEntire(plain(command)) ?: return ""
        val app = h.apps().filter { it.label.lowercase().trim() == m.groupValues[1] }.distinctBy { it.id }.singleOrNull() ?: return ""
        if (h.locked || Gate.blocked(app.id, app.label, s.hidden) != null) return ""
        h.open(app)
        h.settle()
        return "(${app.label} was opened already. Go on from this screen.)\n"
    }

    // ---- helpers ----
    private const val TUBE = "com.google.android.youtube"
    private const val SWITCHES = "(wi ?-?fi|bluetooth|battery saver|power saver|dark mode|dark theme|airplane mode|aeroplane mode|flight mode|location|gps|nfc)(?: mode)?"
    private fun words(s: String) = java.net.URLEncoder.encode(s, "UTF-8")
    private fun say(d: Double) = if (d.isNaN() || d.isInfinite()) null else "That is ${java.text.DecimalFormat("#,##0.####", java.text.DecimalFormatSymbols(Locale.ENGLISH)).format(d)}."
    private fun sum(a: Double?, how: String, b: Double?): String? = if (a == null || b == null) null else when (how) {
        "plus", "and", "+" -> say(a + b); "minus", "-" -> say(a - b); "divided by", "by", "/" -> if (b == 0.0) "Nothing can be divided by zero." else say(a / b); else -> say(a * b)
    }

    private fun media(h: Hands, code: Int): String {
        val a = h.getSystemService(AudioManager::class.java)
        for (way in intArrayOf(KeyEvent.ACTION_DOWN, KeyEvent.ACTION_UP)) a.dispatchMediaKeyEvent(KeyEvent(way, code))
        return ""
    }

    private fun go(h: Hands, s: Store, app: String, link: String, say: String): String {
        if (app.isNotEmpty() && app in s.hidden) return "You hid ${h.label(app)} from me."
        if (h.locked) return "Unlock the phone first."
        h.leave()
        h.open(link)
        return say
    }

    /** Opens the results and presses the first video that is no advertisement. If none can be told apart, the AI goes on from there. */
    private val VIDEO = Regex("play video$", RegexOption.IGNORE_CASE)
    private val ADS = Regex("\\b(sponsored|ad|ads|shorts)\\b", RegexOption.IGNORE_CASE)
    private fun play(h: Hands, s: Store, what: String): String? {
        go(h, s, TUBE, "https://www.youtube.com/results?search_query=" + words(what), "").let { if (it.isNotEmpty()) return it }
        val end = SystemClock.uptimeMillis() + 9000
        while (SystemClock.uptimeMillis() < end) {
            SystemClock.sleep(150)
            val shown = h.read()
            if (shown.app != TUBE) { if (SystemClock.uptimeMillis() > end - 5000) break else continue }
            val first = shown.items.firstOrNull { it.kind != "Text" && it.kind != "Heading" && VIDEO.containsMatchIn(it.name) && !ADS.containsMatchIn(it.name) } ?: continue
            h.press(first)
            return "Playing ${first.name.substringBefore(" - ").take(80)}."
        }
        return if (s.ready) null else "Here is $what on YouTube. Please tap the one you want."
    }

    /** Opens the page with the switch and presses it, if there is exactly one that fits. Otherwise the AI finds it on that page. */
    private fun switch(h: Hands, s: Store, m: List<String>): String? {
        val on = (m.firstOrNull { it in setOf("on", "off", "chalu", "band") } ?: return null) in setOf("on", "chalu")
        val what = m.first { it !in setOf("on", "off", "chalu", "band") }
        if (h.locked) return "Unlock the phone first."
        val (page, name) = when {
            what.startsWith("wi") -> "wifi" to "wi-?fi|wlan"
            what == "bluetooth" -> "bluetooth" to "bluetooth"
            what.endsWith("saver") -> "battery saver" to "battery saver|power saving|low power|power saver"
            what.startsWith("dark") -> "dark theme" to "dark (theme|mode)"
            what == "location" || what == "gps" -> "location" to "location"
            what == "nfc" -> "nfc" to "nfc"
            else -> "airplane mode" to "(airplane|aeroplane|flight) mode"
        }
        h.leave()
        h.open(Doors.settings(page))
        val fits = Regex("^(use )?($name)\\b.*", RegexOption.IGNORE_CASE)
        fun one() = h.read().items.filter { it.kind == "Checkbox" && fits.matches(it.name) }.singleOrNull()
        var i = one()
        val end = SystemClock.uptimeMillis() + 2500
        while (i == null && SystemClock.uptimeMillis() < end) { SystemClock.sleep(150); i = one() }
        val label = what.replaceFirstChar { it.uppercase() }.replace("Wifi", "Wi-Fi").replace("Wi fi", "Wi-Fi")
        val word = if (on) "on" else "off"
        if (i == null) return if (s.ready) null else "Here is the page for it. Please tap the switch yourself."
        if (i.value == word) return "$label is already $word."
        h.press(i)
        val sure = SystemClock.uptimeMillis() + 3000
        while (SystemClock.uptimeMillis() < sure) { SystemClock.sleep(150); if (one()?.value == word) return "$label is $word." }
        return if (s.ready) null else "I tapped the switch, but I can't see that it changed. Please check."
    }

    // ---- the user's people: chosen once in the app, so that no access to the contacts is needed ----
    private fun people(h: Hands, s: Store, command: String, watch: Agent.Watcher): String? {
        val all = s.people.takeIf { it.isNotEmpty() } ?: return null
        val c = command.trim().trimEnd('.', '!', ' ').replace(Regex("^(?:please |hey |can you |could you )+", RegexOption.IGNORE_CASE), "")
        fun who(rest: String) = all.filter { p -> p.names.any { rest.equals(it, true) || rest.startsWith("$it ", true) || rest.startsWith("$it,", true) } }.maxByOrNull { it.name.length }
        fun after(rest: String, p: Store.Person) = rest.drop(p.names.filter { rest.startsWith(it, true) }.maxOf { it.length }).trim(' ', ',', ':')
        Regex("(?:call|phone|ring|dial)(?: up)? (?:my )?(.+)|(.+?) ko (?:call|phone)(?: (?:karo|kar do|lagao|laga do|kar))?", RegexOption.IGNORE_CASE).matchEntire(latin(c))?.let { m ->
            val rest = m.groupValues.drop(1).first { it.isNotEmpty() }
            val p = who(rest)?.takeIf { after(rest, it).isEmpty() } ?: return@let
            if (h.locked) return "Unlock the phone first."
            if (!watch.ask("Call ${p.name}?")) return "Okay, no call."
            h.leave()
            h.open(Doors.form("call", "", p.number, "", ""))
            return if (press(h, CALL, 4000, h.getSystemService(android.telecom.TelecomManager::class.java).defaultDialerPackage, p.number)) "Calling ${p.name}." else "The number of ${p.name} is there. Press the green button."
        }
        val m = Regex("(?:(text|message|whatsapp|sms|write to|write)|send (?:a )?(text|message|whatsapp|whatsapp message|text message|sms) to) (?:to )?(?:my )?(.+)", RegexOption.IGNORE_CASE).matchEntire(c) ?: return null
        val rest = m.groupValues[3]
        val p = who(rest) ?: return null
        val text = after(rest, p).replace(Regex("^(?:on (?:whatsapp|sms) )?(?:that|saying|and say|and tell (?:him|her|them)(?: that)?|to say(?: that)?)? ?", RegexOption.IGNORE_CASE), "").trim().replaceFirstChar { it.uppercase() }
        if (text.length < 2) return null
        if (h.locked) return "Unlock the phone first."
        val how = (m.groupValues[1] + m.groupValues[2]).lowercase()
        val wa = how != "sms" && "text message" != how && h.apps().any { it.id == "com.whatsapp" } && "com.whatsapp" !in s.hidden
        val number = if (!wa) p.number else android.telephony.PhoneNumberUtils.formatNumberToE164(p.number, h.getSystemService(android.telephony.TelephonyManager::class.java).run { simCountryIso.ifEmpty { networkCountryIso } }.ifEmpty { Locale.getDefault().country }.uppercase())?.trimStart('+') ?: return null
        h.leave()
        if (wa) h.open("https://wa.me/$number?text=" + words(text)) else h.open(Doors.form("message", "", number, text, ""))      // it is only a draft until the yes
        if (!watch.ask("Send \u201c$text\u201d to ${p.name}${if (wa) " on WhatsApp" else ""}?")) return "Okay, I did not send it."
        return if (press(h, SEND, 8000, if (wa) "com.whatsapp" else android.provider.Telephony.Sms.getDefaultSmsPackage(h), text)) "Sent to ${p.name}." else "The message to ${p.name} is ready, but I could not find the button. Please press Send."
    }

    private val CALL = Regex("(?:call|dial|audio call|voice call|sim ?1.*|call (?:with|using) .*)", RegexOption.IGNORE_CASE)
    private val SEND = Regex("send(?: sms| message| mms)?", RegexOption.IGNORE_CASE)
    /** Only in this app, and only if what was agreed on is really on its screen: the user may have gone somewhere else meanwhile. */
    private fun press(h: Hands, name: Regex, wait: Long, app: String?, agreed: String): Boolean {
        fun bare(s: String) = s.filter { it.isLetterOrDigit() }.lowercase()
        val sign = bare(agreed).takeLast(if (name === CALL) 7 else 60)
        val end = SystemClock.uptimeMillis() + wait
        while (SystemClock.uptimeMillis() < end) {
            val shown = h.read()
            val right = shown.app == app && shown.items.any { it.kind != "Heading" && sign in bare(it.name + it.value) }
            val i = if (!right) null else shown.items.firstOrNull { it.kind != "Text" && it.kind != "Heading" && it.kind != "Input" && name.matches(Gate.bare(it.name)) }
            if (i != null) { h.press(i); return true }
            SystemClock.sleep(150)
        }
        return false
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
