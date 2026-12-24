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
    private val speech = Speech(hands)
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
            if (!Agent.busy) listen() else if (!asking) put(head)
        }
    }

    fun hide() {
        if (!up) return
        up = false
        speech.close()
        runCatching { windows.removeView(card) }
        runCatching { windows.removeView(button) }
    }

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
                p.flags = if (on) flags or WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE else flags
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
    private var since = 0L
    private var round = 0                               // stopping ends the one it is in
    private val tick = object : Runnable {              // so that nobody has to wonder whether it took the command
        override fun run() {
            if (!Agent.busy) return
            val s = (android.os.SystemClock.uptimeMillis() - since) / 1000
            if (!asking && s > 1) text.text = "$head\n$s s"
            hands.main.postDelayed(this, 1000)
        }
    }

    private fun put(words: String, question: Boolean = false, stoppable: Boolean = !question) {
        head = words
        hands.main.removeCallbacks(gone)                // meant for what was shown before
        text.text = words
        yes.visibility = if (question) View.VISIBLE else View.GONE
        no.visibility = yes.visibility
        stop.visibility = if (stoppable) View.VISIBLE else View.GONE
        card.visibility = View.VISIBLE
    }

    private fun cancel() {
        Diary.add("Stop was pressed")
        round++
        wave.live = false
        speech.stop()
        if (asking) answers.offer(false)
        if (Agent.busy) { text.text = "Stopping"; Agent.stop() } else card.visibility = View.GONE
    }

    // ---- one command ----
    fun listen(again: Int = 2) {
        if (Agent.busy) return
        val mine = ++round
        if (!store.ready) return put("First open the app and choose an AI.", stoppable = false).also { fade(4000) }
        if (!speech.canHear) {
            hands.startActivity(android.content.Intent(hands, MainActivity::class.java).putExtra("type", true).addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK))
            return
        }
        put(if (again == 2 || again == 0) "One moment" else "I did not catch that. Please say it again.")
        speech.listen({
            wave.live = true
            if (head == "One moment") put("Listening")
            button.performHapticFeedback(if (android.os.Build.VERSION.SDK_INT >= 30) android.view.HapticFeedbackConstants.CONFIRM else android.view.HapticFeedbackConstants.KEYBOARD_TAP)
        }, { text.text = it }) { words, wrong ->
            wave.live = false
            if (words != null) run(words)
            else if (wrong == Speech.NOTHING && again > 0) hands.main.postDelayed({ if (round == mine) listen(again - 1) }, 300)
            else { put(wrong, stoppable = false); fade(1500 + 50L * wrong.length) }
        }
    }

    fun run(said: String) {
        if (Agent.busy) return
        command = said.trim().replace(Regex("^(hey |ok |okay )?${Regex.escape(store.name)}\\b[ ,.!]*", RegexOption.IGNORE_CASE), "").ifEmpty { said }
        put("\u201c$command\u201d")
        since = android.os.SystemClock.uptimeMillis()
        val command = command
        Thread {
            val reply = try { Agent.run(hands, store, command, this) } catch (e: Exception) { android.util.Log.e("noca", "run", e); Diary.add("crashed: ${e.javaClass.simpleName} at ${e.stackTrace.firstOrNull { "noca" in it.className }}"); "Something went wrong: ${e.message}" }
            store.add(command, reply.ifEmpty { "Done." })
            hands.main.post {
                if (reply.isEmpty()) { card.visibility = View.GONE; return@post }
                put(reply, stoppable = false)
                val more = reply.trimEnd().endsWith("?") && speech.canHear      // it asked something back
                if (store.speaks) speech.say(reply) { if (more) listen(0) else fade(2500) } else fade(6000)
            }
        }.start()
        hands.main.removeCallbacks(tick)
        hands.main.postDelayed(tick, 1000)
    }

    private val gone = Runnable { if (!Agent.busy && !wave.live) card.visibility = View.GONE }
    private fun fade(ms: Long) = hands.main.postDelayed(gone, ms)

    override fun step(text: String) { hands.main.post { put("\u201c$command\u201d\n$text") } }

    override fun ask(question: String): Boolean {
        asking = true
        try {
            hands.main.post {
                put(question, true)
                if (store.speaks) speech.say(question) { if (asking) hear() } else hear()
            }
            return answers.poll(90, TimeUnit.SECONDS) ?: false      // no answer is a no
        } finally {
            asking = false
            hands.main.post { wave.live = false; speech.stop(); put("Working") }
        }
    }

    private fun hear() {
        if (!speech.canHear) return
        speech.listen({ wave.live = true }, {}) { words, _ ->
            wave.live = false
            when (Answers.of(words)) {
                true -> answer(true)
                false -> answer(false)
                null -> {}                      // the buttons are still there
            }
        }
    }

    private fun answer(ok: Boolean) { if (asking) answers.offer(ok) }
}

/** Is this a clear yes or a clear no? Anything else is neither. */
object Answers {
    private val yes = Regex("(yes|yeah|yep|sure|ok|okay|do it|go ahead|send it|haan|ha|हाँ|हां|जी|ठीक है|si|sí|oui|ja)( please| bro| bhai| ji| send it| do it| go ahead)*", RegexOption.IGNORE_CASE)
    private val no = Regex(".*\\b(no|nope|don't|do not|stop|cancel|never|nahi|nahin|mat|non|nein)\\b.*|.*(नहीं|मत).*", RegexOption.IGNORE_CASE)
    fun of(words: String?): Boolean? {
        val w = (words ?: return null).trim().trimEnd('.', '!', ',')
        return if (no.matches(w)) false else if (yes.matches(w)) true else null
    }
}
