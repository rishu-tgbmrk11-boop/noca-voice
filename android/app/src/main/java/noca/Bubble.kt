package noca

import android.annotation.SuppressLint
import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.PixelFormat
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.view.Gravity
import android.view.MotionEvent
import android.view.View
import android.view.WindowManager
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.TextView
import java.util.concurrent.SynchronousQueue
import java.util.concurrent.TimeUnit
import kotlin.math.abs

const val INK = 0xFF1D0D09.toInt()
const val BLUE = 0xFF9CC0FF.toInt()
const val RED = 0xFFFF6242.toInt()
const val SUN = 0xFFFFD05C.toInt()

/** The five lines of the logo. They move while it listens. */
class Wave(c: Context, private val color: Int) : View(c) {
    var live = false
        set(v) { field = v; invalidate() }
    private val p = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = this@Wave.color; strokeCap = Paint.Cap.ROUND }

    override fun onDraw(g: Canvas) {
        val w = width.toFloat()
        val h = height.toFloat()
        p.strokeWidth = w * .1f
        val t = System.currentTimeMillis() / 130.0
        listOf(.32f, .62f, 1f, .58f, .32f).forEachIndexed { n, s ->
            val k = if (live) (s * (.55 + .45 * Math.sin(t + n * 1.3))).toFloat() else s
            val x = w * (.1f + .2f * n)
            g.drawLine(x, h / 2 - h * .42f * k, x, h / 2 + h * .42f * k, p)
        }
        if (live) postInvalidateDelayed(33)
    }
}

/** The small button that floats above all apps, what it says while it works, and its yes-or-no question. All of it is drawn by the accessibility service. */
@SuppressLint("ClickableViewAccessibility", "SetTextI18n")
class Bubble(private val hands: Hands) : Agent.Watcher {
    private val windows = hands.getSystemService(WindowManager::class.java)
    private val store = Store(hands)
    private val speech = Speech(hands).apply { apps = { hands.apps().map { it.label } }; patient = { Far.hearing }; loud = { !laptop && (audio.isMusicActive || audio.mode != android.media.AudioManager.MODE_NORMAL) }
        whole = { said -> if (Far.hearing) Instant.whole(Far.meant(said) ?: said, emptyList()) else Instant.whole(said, hands.apps().map { it.label }) } }
    private val status = Status(hands)
    private val d = hands.resources.displayMetrics.density
    private fun dp(n: Int) = (n * d).toInt()
    private fun round(color: Int, r: Int) = GradientDrawable().apply { setColor(color); cornerRadius = r * d }

    private val wave = Wave(hands, Color.WHITE)
    private val button = FrameLayout(hands).apply {
        background = round(INK, 28)
        contentDescription = "Ask ${store.name}"
        addView(wave, FrameLayout.LayoutParams(dp(26), dp(26), Gravity.CENTER))
    }
    private val text = TextView(hands).apply { setTextColor(Color.WHITE); textSize = 16f; typeface = Typeface.DEFAULT_BOLD; maxLines = 6 }
    private val stop = choice("Stop") { cancel() }
    private val yes = choice("Yes") { answer(true) }
    private val no = choice("No") { answer(false) }
    private val row = LinearLayout(hands).apply { addView(yes); addView(no); addView(stop) }
    private val card = LinearLayout(hands).apply {
        orientation = LinearLayout.VERTICAL
        background = round(INK, 22)
        setPadding(dp(20), dp(16), dp(16), dp(12))
        addView(text)
        addView(row, LinearLayout.LayoutParams(-2, -2).apply { topMargin = dp(8) })
        visibility = View.GONE
    }
    private val answers = SynchronousQueue<Boolean>()
    @Volatile private var asking = false
    private var up = false
    private val flags = WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS
    private val small = WindowManager.LayoutParams(dp(56), dp(56), WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY, flags, PixelFormat.TRANSLUCENT).apply { gravity = Gravity.END or Gravity.TOP; x = dp(6); y = hands.resources.displayMetrics.heightPixels * 6 / 10 }
    private val wide = WindowManager.LayoutParams(-1, -2, WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY, flags, PixelFormat.TRANSLUCENT).apply { gravity = Gravity.TOP or Gravity.CENTER_HORIZONTAL; y = dp(44); width = minOf(hands.resources.displayMetrics.widthPixels - dp(24), dp(560)) }

    private fun choice(name: String, act: () -> Unit) = TextView(hands).apply {
        text = name
        textSize = 17f
        typeface = Typeface.DEFAULT_BOLD
        gravity = Gravity.CENTER
        minWidth = dp(76); minHeight = dp(48)
        setPadding(dp(18), 0, dp(18), 0)
        setTextColor(if (name == "Yes") INK else Color.WHITE)
        background = if (name == "Yes") round(Color.WHITE, 24) else round(0, 24).apply { setStroke(dp(2), Color.WHITE) }
        layoutParams = LinearLayout.LayoutParams(-2, -2).apply { marginEnd = dp(10) }
        setOnClickListener { act() }
    }

    fun show() {
        if (up) return
        up = true
        windows.addView(card, wide)
        windows.addView(button, small)
        var from = 0f
        var began = 0
        button.setOnTouchListener { _, e ->             // drag it up or down, or tap it
            when (e.action) {
                MotionEvent.ACTION_DOWN -> { from = e.rawY; began = small.y }
                MotionEvent.ACTION_MOVE -> if (abs(e.rawY - from) > dp(8)) { small.y = (began + e.rawY - from).toInt().coerceIn(dp(40), hands.resources.displayMetrics.heightPixels - dp(120)); windows.updateViewLayout(button, small) }
                MotionEvent.ACTION_UP -> if (abs(e.rawY - from) <= dp(8)) button.performClick()
            }
            true
        }
        button.setOnClickListener {                     // a second tap must not stop what the first one started: Stop has a button of its own
            Diary.add(if (Agent.busy) "tapped while it works" else "tapped")
            if (!Agent.busy) listen()
            else if (!asking) { put("\u201c$command\u201d\n$doing", stoppable = true); hands.main.postDelayed(away, 5000) }
        }
    }

    fun hide() {
        if (!up) return
        up = false
        speech.close()
        runCatching { windows.removeView(card) }
        runCatching { windows.removeView(button) }
    }

    /** Something the user should know, for some seconds. */
    fun tell(words: String) { if (!Agent.busy && !wave.live) { put(words, stoppable = false); fade(6000) } }

    /** The phone was turned or unfolded: stay on the screen. */
    fun turned() {
        val m = hands.resources.displayMetrics
        small.y = small.y.coerceIn(dp(40), maxOf(dp(40), m.heightPixels - dp(120)))
        wide.width = minOf(m.widthPixels - dp(24), dp(560))
        if (up) for ((v, p) in listOf(card to wide, button to small)) runCatching { windows.updateViewLayout(v, p) }
    }

    /** Out of the way for a touch or a picture. Called from the thread that works. */
    fun aside(on: Boolean) {
        val done = java.util.concurrent.CountDownLatch(1)
        hands.main.post {
            for ((v, p) in listOf(card to wide, button to small)) {
                p.flags = if (on || v === card && through) flags or WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE else flags
                v.alpha = if (on) 0f else 1f
                if (up) runCatching { windows.updateViewLayout(v, p) }
            }
            done.countDown()
        }
        done.await(1, TimeUnit.SECONDS)
        if (on) android.os.SystemClock.sleep(35)
    }

    private var head = ""
    private var command = ""
    private var doing = ""
    private var round = 0                               // stopping ends the one it is in
    private val away = Runnable { if (!asking && !(speech.open && laptop) && !speech.talking) card.visibility = View.GONE }        // while it works, the screen belongs to the app it works in

    private fun put(words: String, question: Boolean = false, stoppable: Boolean = !question) {
        head = words
        hands.main.removeCallbacks(gone)                // meant for what was shown before
        hands.main.removeCallbacks(away)
        text.text = words
        yes.visibility = if (question) View.VISIBLE else View.GONE
        no.visibility = yes.visibility
        stop.visibility = if (stoppable) View.VISIBLE else View.GONE
        card.visibility = View.VISIBLE
        if (testing) android.util.Log.d("nocacard", words)      // Android does not tell other programs about a window that lets touches through
        val now = !question && !stoppable               // without a button on it, touches go through to the app below
        if (now != through) {
            through = now
            wide.flags = if (through) flags or WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE else flags
            if (up) runCatching { windows.updateViewLayout(card, wide) }
        }
    }
    private var through = false
    private val testing = hands.applicationInfo.flags and android.content.pm.ApplicationInfo.FLAG_DEBUGGABLE != 0

    fun cancel() {
        Diary.add("Stop was pressed")
        round++
        wave.live = false
        hush()
        speech.stop()
        Far.unheard()
        if (asking) answers.offer(false)
        card.visibility = View.GONE
        if (Agent.busy) Agent.stop() else status.clear()
    }

    // ---- one command ----
    private var laptop = false                          // these words are for the laptop
    private var before: String? = null                  // the last command of this listening, if it only opened something: what comes next belongs to it
    private var parts = 0
    private var there = ""                              // what the laptop does already
    private val audio = hands.getSystemService(android.media.AudioManager::class.java)
    private var music = false                           // something was playing before the user spoke
    private var speak: Runnable? = null                 // an answer that waits until the user is really finished

    private fun hush() { speak?.let { hands.main.removeCallbacks(it) }; speak = null }

    /** Listens until nothing more has come for a while. After each pause, what was said is done, and the next words belong to it. */
    fun listen(again: Int = 2) {
        if (Agent.busy) return
        val mine = ++round
        hush()
        Far.unheard()
        // While the user speaks, the line to the AI or the laptop is opened. It is needed in a moment.
        Thread { store.brain?.takeIf { store.ready }?.let { Ai(it, store.key).warm() } }.start()
        val far = store.far.isNotEmpty()
        if (far) Thread { Far.warm(store) }.start()
        if (!speech.canHear) {
            hands.startActivity(android.content.Intent(hands, MainActivity::class.java).putExtra("type", true).addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK))
            return
        }
        put(if (again == 2 || again == 0) "One moment" else "I did not catch that. Please say it again.")
        laptop = false; before = null; parts = 0; there = ""
        music = audio.isMusicActive
        speech.listenOn({
            wave.live = true
            if (head == "One moment") put("Listening")
            button.performHapticFeedback(if (android.os.Build.VERSION.SDK_INT >= 30) android.view.HapticFeedbackConstants.CONFIRM else android.view.HapticFeedbackConstants.KEYBOARD_TAP)
        }, { heard(it, far, mine) }, { if (laptop) Speech.LONG else if (music) 0 else Speech.SHORT }, false, { part(it, mine) }) { words, wrong ->
            wave.live = Agent.busy
            if (words == null || Far.meant(words) == null) Far.unheard() else Far.closed()
            if (words != null) run(words, speech.others)
            else if (parts > 0) { if (Agent.busy) { if (card.visibility == View.VISIBLE) hands.main.postDelayed(away, 1200) } else fade(1500) }      // nothing more came
            else if (wrong == Speech.NOTHING && again > 0) hands.main.postDelayed({ if (round == mine) listen(again - 1) }, 300)
            else { put(wrong, stoppable = false); fade(1500 + 50L * wrong.length) }
        }
    }

    /** The words so far. */
    private fun heard(said: String, far: Boolean, mine: Int) {
        hush()                                          // it does not talk while the user does
        if (card.visibility == View.VISIBLE && parts == 0) text.text = said + there else { put(said + there, stoppable = Agent.busy); wave.live = true }
        if (!far) return
        val meant = Far.meant(said) ?: if (laptop) said else return         // "on my laptop, ...": it hears them, too
        if (!laptop) {
            if (parts > 0) return                       // the first part was for the phone
            laptop = true
            Far.listen(store) { step -> hands.main.post { if (round == mine) { there = "\n$step"; if (Far.hearing) text.text = said + there } } }
        }
        Far.hear(meant)
    }

    /** What was said up to a pause. */
    private fun part(words: String, mine: Int) {
        Far.whole()
        there = ""
        hush()
        val first = parts++ == 0
        if (Agent.busy && STOP.matches(words.trim())) return cancel()
        if (laptop) {
            val command = Far.meant(words) ?: words
            if (!Agent.busy) run("On my laptop, $command")
            else Thread { val r = try { Far.more(store, command) } catch (e: Problem) { e.message!! }; if (r.isNotEmpty()) hands.main.post { if (round == mine) text.text = r } }.start()
            return
        }
        if (first) return run(words, speech.others)
        val rest = words.trim().replace(AND, "")
        if (rest.isEmpty()) return
        val others = speech.others
        fun next() = run(before?.let { "$it and $rest" } ?: rest, others, true)
        if (!Agent.busy) return next()
        put("\u201c$words\u201d", stoppable = false)
        hands.main.postDelayed(away, 1200)
        if (Agent.more(words.trim())) return                    // the AI hears it, too
        Thread {                                        // it is at something short: that first
            val end = android.os.SystemClock.uptimeMillis() + 15_000
            while (Agent.busy && android.os.SystemClock.uptimeMillis() < end) android.os.SystemClock.sleep(50)
            hands.main.post { if (round == mine && !Agent.busy) next() }
        }.start()
    }

    fun run(said: String, others: List<String> = emptyList(), follow: Boolean = false) {
        if (Agent.busy) return
        command = said.trim().replace(Regex("^(hey |ok |okay )?${Regex.escape(store.name)}\\b[ ,.!]*", RegexOption.IGNORE_CASE), "").ifEmpty { said }
        if (speech.open && laptop) put("\u201c$command\u201d\nYou can go on speaking") else put("\u201c$command\u201d", stoppable = false)
        hands.main.postDelayed(away, 1200)              // long enough to see whether it understood
        doing = "Thinking"
        val began = System.currentTimeMillis()
        this.began = began
        status.working(command, doing, began)
        wave.live = true
        val command = command
        Thread {
            told = ""
            val reply = try { Agent.run(hands, store, command, this, others, follow) } catch (e: Exception) { android.util.Log.e("noca", "run", e); Diary.add("crashed: ${e.javaClass.simpleName} at ${e.stackTrace.firstOrNull { "noca" in it.className }}"); "Something went wrong: ${e.message}" }
            val opened = Instant.opened
            store.add(command, reply.ifEmpty { "Done." })
            val had = store.update
            val newer = runCatching { Update.look(hands) }.getOrNull()?.takeIf { store.update != had }       // now and then, after the work is done
            hands.main.post {
                before = command.takeIf { opened }
                wave.live = speech.open
                if (reply.isEmpty()) { if (!speech.talking) card.visibility = View.GONE; status.clear(); return@post }
                status.done(command, reply)
                if (speech.open) answer(reply, command) else tellAll(reply)
                if (newer != null) hands.main.postDelayed({ tell("Version ${newer.name} is there. Open the app and tap Update.") }, 9000)
            }
        }.start()
    }

    /** The answer, when nobody is listening any more. */
    private fun tellAll(reply: String) {
        val more = reply.trimEnd().endsWith("?") && speech.canHear      // it asked something back
        if (more || !store.speaks || !speech.canSpeak) put(reply, stoppable = false) else card.visibility = View.GONE
        val begun = told.isNotEmpty() && reply.startsWith(told)       // the beginning is spoken already
        if (store.speaks) speech.say(if (begun) reply.substring(told.length).trim().ifEmpty { " " } else reply, begun) { if (more) listen(0) else fade(2500) } else fade(6000)
    }

    /** The answer, while the user may still go on speaking. It can be read at once. It is spoken when the user is really finished: at once after a question, otherwise after a longer pause. */
    private fun answer(reply: String, command: String) {
        if (speech.talking) return
        put(reply, stoppable = false)
        fade(6000)
        if (!store.speaks || !speech.canSpeak) return
        val asked = reply.trimEnd().endsWith("?") || ASKS.containsMatchIn(Far.meant(command) ?: command)
        speak = Runnable {
            speak = null
            if (!speech.open) tellAll(reply) else if (!speech.talking) { Diary.add("speaks, and listens on"); speech.between(reply) }
        }.also { hands.main.postDelayed(it, if (asked) 200L else (PATIENCE - speech.quiet).coerceIn(200L, PATIENCE)) }
    }

    private companion object {
        const val PATIENCE = 3500L                      // people pause for one or two seconds, and sometimes for three
        val STOP = Regex("(?:please )?(?:stop|cancel|stop it|stop that|ruko|ruk jao|bas|रुको|रुक जाओ|बस)(?: please| now)?[.!]?", RegexOption.IGNORE_CASE)
        val AND = Regex("^(?:(?:and then|and|then|also|aur|phir|और|फिर)(?:\\s+|$))+", RegexOption.IGNORE_CASE)
        val ASKS = Regex("^(?:(?:please|hey|and|so|jarvis),? )*(?:what|how|when|where|who|why|which|is|are|do|does|did|will|can i|tell me|time|date|battery|calculate|\\d|kya|kitn|kab|kahan|kaun|kyun|क्या|कितन|कब|कहाँ|कौन)|(?:kya|kitn[aei]|baje)\\b", RegexOption.IGNORE_CASE)
    }

    private val gone = Runnable { if (!Agent.busy && !wave.live) card.visibility = View.GONE }
    private fun fade(ms: Long) = hands.main.postDelayed(gone, ms)

    @Volatile private var told = ""                     // what was spoken of the answer while it was still being written
    override fun part(text: String) {
        if (speech.open) return
        val new = if (text.startsWith(told)) text.substring(told.length).trim() else return
        val first = told.isEmpty()
        told = text
        if (new.isNotEmpty() && store.speaks) hands.main.post { if (Agent.busy) speech.say(new, !first) }
    }

    override fun talking() = speech.open && speech.talking

    private var began = 0L
    override fun step(text: String) {
        hands.main.post {
            doing = text
            status.working(command, text, began)
            if (stop.visibility == View.VISIBLE && card.visibility == View.VISIBLE) this.text.text = "\u201c$command\u201d\n$text"
        }
    }

    override fun ask(question: String): Boolean {
        asking = true
        try {
            hands.main.post {
                hush()
                speech.stop()                           // or it would hear its own question
                Far.unheard()
                put(question, true)
                if (store.speaks) speech.say(question) { if (asking) hear() } else hear()
            }
            return answers.poll(90, TimeUnit.SECONDS) ?: false      // no answer is a no
        } finally {
            asking = false
            hands.main.post { speech.stop(); card.visibility = View.GONE; wave.live = Agent.busy }
        }
    }

    private fun hear(again: Int = 2) {
        if (!speech.canHear) return
        speech.listenShort({ wave.live = true }) { words, _ ->
            wave.live = false
            val said = Answers.of(words)
            Diary.add(if (said == true) "answered yes" else if (said == false) "answered no" else "the answer was not clear")
            if (said != null) answer(said)
            else if (asking && again > 0) speech.say("Yes, or no?") { if (asking) hear(again - 1) }      // the buttons are there all the time
        }
    }

    private fun answer(ok: Boolean) { if (asking) answers.offer(ok) }
}

/** Is this a clear yes or a clear no? Anything else is neither. */
object Answers {
    private const val START = "yes|yeah|yep|yup|sure|ok|okay|of course|go ahead|do it|send it|haan|haa|han|ha|theek hai|thik hai|bilkul|हाँ|हां|जी|ठीक है|बिल्कुल|si|sí|oui|ja"
    private const val MORE = "please|bro|bhai|yaar|ji|sir|you can|you may|i am sure|i'm sure|that's|that is|it's|it is|right|correct|fine|good|perfect|now|send|do|go|it|this|that|ahead|the message|the mail|to him|to her|to them|" +
        "kar do|kardo|karo|bhej do|bhejo|bhej de|de do|कर दो|करो|भेज दो|भेजो|भाई"
    // Every word must be one of these: "yes, but later" is no yes.
    private val yes = Regex("($START)( ($START|$MORE))*", RegexOption.IGNORE_CASE)
    private val no = Regex(".*\\b(no|nope|don't|dont|do not|stop|cancel|never|wait|wrong|nahi|nahin|mat|ruko|galat|non|nein)\\b.*|.*(नहीं|मत|रुको|गलत).*", RegexOption.IGNORE_CASE)
    fun of(words: String?): Boolean? {
        val w = (words ?: return null).replace(Regex("[.,!?]"), " ").replace(Regex("\\s+"), " ").trim()
        return if (no.matches(w)) false else if (yes.matches(w)) true else null
    }
}
