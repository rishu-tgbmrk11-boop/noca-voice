package noca

import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.os.Build
import android.os.Bundle
import android.speech.RecognitionListener
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener

/** Its ears and its voice, both from the phone itself. Use it only on the main thread. */
class Speech(private val c: Context) {
    private var ears: SpeechRecognizer? = null
    private var turn = 0                                // which time it listens; stopping ends it
    private var voice: TextToSpeech? = null
    private var ready = false
    private var next: Pair<String, () -> Unit>? = null
    private val main = android.os.Handler(android.os.Looper.getMainLooper())

    companion object {
        private var here = true                         // whether the phone itself understands speech; false after it turned out that it lacks the language
        private fun itself(c: Context) = here && Build.VERSION.SDK_INT >= 31 && SpeechRecognizer.isOnDeviceRecognitionAvailable(c)
        fun canHear(c: Context) = c.checkSelfPermission(android.Manifest.permission.RECORD_AUDIO) == android.content.pm.PackageManager.PERMISSION_GRANTED
            && (SpeechRecognizer.isRecognitionAvailable(c) || itself(c))
        private var mix = true                          // false after the phone turned out to lack one of the two languages
        private var misses = 0                          // how often in a row the phone itself understood nothing
        // So long without a new word, and the sentence is over. The phone itself often waits 3 to 6 seconds. If words come slowly, because of the phone, the internet or the speaker, it waits longer.
        private const val PAUSE = 850L
        private const val PAUSE_SLOW = 1400L
        private const val PAUSE_WHOLE = 420L            // nobody says more after "turn on the flashlight"
        private const val PAUSE_PATIENT = 1300L         // while somebody works on it already, waiting costs nothing
        private const val PAUSE_PATIENT_SLOW = 2000L
        // Nobody ends a sentence with these. If the speech recognition does, it is asked to go on listening, and both halves count.
        val HALF = Regex(".+ (and|or|the|a|an|my|your|of|with|play|aur|ka|ke|ki|और|का|के|की)|(.* )?(do one thing|one more thing|ek kaam karo|ek kaam kar|suno|listen|एक काम करो|सुनो)", RegexOption.IGNORE_CASE)
        private const val PAUSE_HALF = 4000L
        const val LONG = 6500L                          // so long after the last word the ears stay open for more: for the laptop, and for the phone itself, which plays sounds of its own
        const val SHORT = 4000L

        /** What is new in these words, of which some were handed out already. The speech recognition may have corrected one of those meanwhile. */
        fun rest(now: String, given: String): String {
            if (given.isEmpty()) return now
            if (now.startsWith("$given ", true) || now.equals(given, true)) return now.substring(given.length).trim()
            val w = now.split(' ')
            val k = given.split(' ').size
            fun off(j: Int) = far(w.take(j).joinToString(" ").lowercase(), given.lowercase()).toFloat() / given.length
            val j = (maxOf(0, k - 2)..minOf(w.size, k + 2)).minByOrNull { off(it) } ?: return now
            return if (off(j) <= 0.4f) w.drop(j).joinToString(" ") else now         // otherwise it has begun anew
        }

        private fun far(a: String, b: String): Int {
            var row = IntArray(b.length + 1) { it }
            for (i in 1..a.length) {
                val next = IntArray(b.length + 1)
                next[0] = i
                for (j in 1..b.length) next[j] = minOf(row[j] + 1, next[j - 1] + 1, row[j - 1] + if (a[i - 1] == b[j - 1]) 0 else 1)
                row = next
            }
            return row[b.length]
        }
        val GOES_ON = Regex(".*\\b(and|or|to|the|a|an|for|with|that|of|in|on|at|my|is|say|saying|aur|ki|ko|ka|ke|se|mein|और|कि|को|का|के|से|में)$", RegexOption.IGNORE_CASE)
        const val NOTHING = "I did not hear anything."
        private val WRONG = mapOf(
            SpeechRecognizer.ERROR_NETWORK to "I need the internet to understand you.", SpeechRecognizer.ERROR_NETWORK_TIMEOUT to "I need the internet to understand you.",
            SpeechRecognizer.ERROR_AUDIO to "The microphone did not work. Maybe another app is using it.",
            SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS to "The speech recognition of your phone may not use the microphone. Allow it in the settings of that app, such as Google.",
            SpeechRecognizer.ERROR_SPEECH_TIMEOUT to NOTHING, SpeechRecognizer.ERROR_NO_MATCH to NOTHING)
        private val BUSY = setOf(SpeechRecognizer.ERROR_CLIENT, SpeechRecognizer.ERROR_RECOGNIZER_BUSY, 11)       // 11: disconnected
        private const val OTHER = "The speech recognition of your phone did not work. Try again, or type it in the app."
    }

    val canHear get() = canHear(c)
    val canSpeak get() = voice != null

    init {
        var none = false
        voice = TextToSpeech(c) { ok ->
            ready = ok == TextToSpeech.SUCCESS
            none = !ready
            if (ready) voice?.setSpeechRate(1.1f)
            if (none) voice = null
            next?.let { (t, then) -> next = null; if (ready) say(t, false, then) else then() }
        }
        if (none) voice = null                          // a phone without any voice says so before the line above is done
    }

    /** What else it may have been, best first: the AI often knows better what makes sense. */
    var others = emptyList<String>()
        private set
    var whole: (String) -> Boolean = { false }          // is this already a complete command?
    var apps: () -> List<String> = { emptyList() }      // their names are hard to understand without a hint
    var patient: () -> Boolean = { false }              // does somebody work on it already, while the user is still speaking?
    private val store = Store(c)

    /** The AI itself listens: the best at mixed languages, but the recording of the command goes to it. */
    private fun record(ready: () -> Unit, heard: (String) -> Unit, done: (String?, String) -> Unit) {
        val mine = turn
        Thread {
            val began = android.os.SystemClock.uptimeMillis()
            var wrong = NOTHING
            if (c.applicationInfo.flags and android.content.pm.ApplicationInfo.FLAG_DEBUGGABLE != 0) java.io.File(c.filesDir, "voice.pcm").let { if (it.exists()) Ears.pretend = it.inputStream() }
            val said = try {
                Ears.record({ main.post { if (turn == mine) ready() } }) { turn == mine }?.let { wav ->
                    main.post { if (turn == mine) heard("...") }
                    Ai(store.brain ?: throw Problem("First choose an AI in the app."), store.key, store).hear(wav, apps())
                }.orEmpty()
            } catch (e: Exception) {
                wrong = if (e is Problem || e is Refused) e.message!! else OTHER
                ""
            }
            main.post {
                if (turn != mine) return@post
                Diary.add("${if (said.isEmpty()) "heard nothing" else "heard ${said.split(' ').size} words"} after ${android.os.SystemClock.uptimeMillis() - began} ms, by the AI")
                done(said.ifEmpty { null }, wrong)
            }
        }.start()
    }

    /** ready: now it really hears. heard: the words so far. done: all of them, or null and why not. */
    fun listen(ready: () -> Unit, heard: (String) -> Unit, done: (String?, String) -> Unit) : Unit {
        others = emptyList()
        if (store.hears == "ai") { stop(); record(ready, heard, done) } else listen(ready, heard, done, 3)
    }

    /** Speech with pauses in it. given: what was handed out in this round of the speech recognition. half: the beginning of a sentence that has not gone on yet. fresh: not handed out yet. */
    private class Flow(val stay: () -> Long, val slow: Boolean, val part: (String) -> Unit) {
        var given = ""
        var half = ""
        var fresh = ""
        var any = false
        var at = android.os.SystemClock.uptimeMillis()
        var held = false                                // closed for a moment, because it speaks itself
        var loud = 0
        var again = {}
        val stays get() = stay() > 0
    }
    private var flow: Flow? = null
    private var shut: (() -> Unit)? = null              // ends it, and hands out what is left
    /** Are the ears still open, although a part of the speech was handed out already? */
    val open get() = flow?.any == true
    /** Is the user in the middle of a sentence? And how long ago was the last word? */
    val talking get() = flow?.fresh?.isNotEmpty() == true
    val quiet get() = flow?.let { android.os.SystemClock.uptimeMillis() - it.at } ?: Long.MAX_VALUE
    var loud: () -> Boolean = { false }                 // music, a video or a call: what the ears hear now is not the user

    /** Like listen(), but a pause ends only a part of what is said. The ears stay open for the next one until nothing has come for stay() milliseconds; 0: not at all. Then done gets null.
     *  slow: the user may also take that long before the first word. */
    fun listenOn(ready: () -> Unit, heard: (String) -> Unit, stay: () -> Long, slow: Boolean, part: (String) -> Unit, done: (String?, String) -> Unit) {
        others = emptyList()
        if (store.hears == "ai") { stop(); return record(ready, heard, done) }
        val f = Flow(stay, slow, part)
        f.again = { listen({}, heard, done, 3, flow = f) }
        listen(ready, heard, done, 3, flow = f)
        shut = {
            val left = f.fresh.ifEmpty { f.half }
            stop()
            if (left.isNotEmpty()) part(left)
            done(null, if (f.any || left.isNotEmpty()) "" else NOTHING)
        }
        main.postDelayed(object : Runnable {
            override fun run() {
                if (flow !== f) return
                if (!f.held) {
                    f.loud = if (f.any && loud()) f.loud + 1 else 0
                    if (f.loud >= 3) { Diary.add("there is sound now, so the ears are closed"); stop(); return done(null, "") }
                    if ((f.any || slow) && android.os.SystemClock.uptimeMillis() - f.at >= (if (f.any) stay() else LONG)) { Diary.add("nothing more was said"); shut?.invoke(); return }
                }
                main.postDelayed(this, 300)
            }
        }, 300)
    }

    /** Say something while the ears are open: they are closed for that long, or it would hear itself. */
    fun between(text: String) {
        val f = flow ?: return say(text)
        val end = shut
        stop()
        flow = f
        shut = end
        f.held = true
        f.given = ""
        f.fresh = ""
        say(text) {
            if (flow === f) {
                f.held = false
                f.at = android.os.SystemClock.uptimeMillis()
                f.again()
            }
        }
    }

    /** The user is finished, and does not want to wait for the end of the pause. */
    fun enough() { shut?.invoke() }

    /** For a yes or a no: always the phone itself, which is faster. */
    fun listenShort(ready: () -> Unit, done: (String?, String) -> Unit) = listen(ready, {}, done, 3, more = 0, short = true)

    /** before: the first half of the sentence. more: how often it may go on after such a half. */
    private fun listen(ready: () -> Unit, heard: (String) -> Unit, done: (String?, String) -> Unit, tries: Int, before: String = "", more: Int = 2, flow: Flow? = null, short: Boolean = false) {
        val end = shut
        stop()
        if (flow != null) { this.flow = flow; shut = end }
        val mine = turn
        // On the phone itself where it can, so that the voice goes nowhere.
        val own = itself(c)
        val e = try { if (own && Build.VERSION.SDK_INT >= 31) SpeechRecognizer.createOnDeviceSpeechRecognizer(c) else SpeechRecognizer.createSpeechRecognizer(c) } catch (x: UnsupportedOperationException) {
            here = false                                // some phones say that they can do it, and then cannot
            SpeechRecognizer.createSpeechRecognizer(c)
        }
        val mixed = mix && store.hears == "mixed" && Build.VERSION.SDK_INT >= 34
        ears = e
        val began = android.os.SystemClock.uptimeMillis()
        fun after() = "after ${android.os.SystemClock.uptimeMillis() - began} ms${if (own) ", on the phone itself" else ""}"
        var over = false
        var last = ""
        var came = 0L                                   // when the last word came, and the longest wait between two
        var gap = 0L
        lateinit var enough: Runnable
        fun finish(words: String?, wrong: String = NOTHING) {
            if (over) return
            over = true
            main.removeCallbacks(enough)
            if (ears === e) ears = null
            e.destroy()
            if (flow != null && (flow.any || flow.stays && (words != null || flow.slow))) {
                val new = "${flow.half} ${if (words == null) "" else rest(words, flow.given)}".trim()
                flow.given = ""
                flow.fresh = ""
                Diary.add("${if (new.isEmpty()) "nothing new" else "${new.split(' ').size} words"} ${after()}, the ears stay open")
                if (new.isNotEmpty() && (HALF.matches(new) || words == null)) flow.half = new
                else if (new.isNotEmpty()) { flow.half = ""; flow.any = true; flow.at = android.os.SystemClock.uptimeMillis(); flow.part(new) }
                if (turn != mine || this.flow !== flow) return
                if (words == null && wrong != NOTHING) {        // no internet, no microphone
                    stop()
                    if (new.isNotEmpty()) flow.part(new)
                    return done(null, if (flow.any || new.isNotEmpty()) "" else wrong)
                }
                main.postDelayed({ if (turn == mine) listen({}, heard, done, 3, flow = flow) }, if (words != null) 40 else 250)
                return
            }
            this.flow = null
            shut = null
            val all = "$before ${words.orEmpty()}".trim()
            if (words != null && more > 0 && turn == mine && HALF.matches(all) && !whole(all)) {
                Diary.add("half a sentence ${after()}, listening on")
                heard(all)
                return listen({}, heard, done, 3, all, more - 1)
            }
            if (before.isNotEmpty()) { others = emptyList(); Diary.add("heard ${all.split(' ').size} words in halves ${after()}"); return done(all, wrong) }
            if (words != null) misses = 0
            else if (own && wrong == NOTHING && ++misses > 1 && SpeechRecognizer.isRecognitionAvailable(c)) here = false      // it does not know this language or voice well
            Diary.add(if (words != null) "heard ${words.split(' ').size} words ${after()}" else "heard nothing ${after()}")
            done(words, wrong)
        }
        enough = Runnable {
            if (over || turn != mine) return@Runnable
            if (flow != null && flow.stays) {           // only a part of it. The ears stay open
                val new = flow.fresh
                flow.given = last
                flow.half = ""
                flow.fresh = ""
                flow.any = true
                Diary.add("a part of ${new.split(' ').size} words ${after()}")
                if (new.isNotEmpty()) flow.part(new)
                return@Runnable
            }
            e.stopListening()                           // it gives its last word now, or else we take what we have
            main.postDelayed({ if (!over && turn == mine) finish(last) }, 450)
        }
        e.setRecognitionListener(object : RecognitionListener {
            private fun best(b: Bundle?) = b?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)?.firstOrNull()?.trim().orEmpty()
            override fun onResults(b: Bundle?) {
                val all = b?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION).orEmpty().map { it.trim() }.filter { it.isNotEmpty() }.distinctBy { it.lowercase().filter { c -> c.isLetterOrDigit() } }
                others = all.drop(1).take(3)
                finish(all.firstOrNull())
            }
            override fun onPartialResults(b: Bundle?) {
                val now = best(b)
                if (now.isEmpty() || now == last || over) return
                last = now
                if (flow != null) others = b?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION).orEmpty().drop(1).filter { it.isNotBlank() }.take(3)
                val at = android.os.SystemClock.uptimeMillis()
                val new = if (flow == null) now else "${flow.half} ${rest(now, flow.given)}".trim()
                if (flow != null) {
                    if (new.isEmpty() || new == flow.half || new == flow.fresh) return
                    flow.fresh = new
                    flow.at = at
                }
                heard("$before $new".trim())
                if (came > 0) gap = maxOf(gap, at - came)
                came = at
                val pause = if (patient()) (gap * 3 / 2).coerceIn(PAUSE_PATIENT, PAUSE_PATIENT_SLOW) else (gap * 3 / 2).coerceIn(PAUSE, PAUSE_SLOW)
                main.removeCallbacks(enough)
                main.postDelayed(enough, if (flow != null && flow.stays && HALF.matches(new)) PAUSE_HALF else if (GOES_ON.matches(new)) pause * 2 else if (whole(new)) PAUSE_WHOLE else pause)
            }
            override fun onError(code: Int) {
                if (last.isNotEmpty() && !over) return finish(last)          // it had understood something before
                Diary.add("speech: error $code${if (own) " on the phone itself" else ""}")
                if (mixed && code !in WRONG && code !in BUSY) mix = false
                // Many phones say that they can do it themselves, but were never given the language. Then the usual service does it.
                if (own && !mixed && code !in WRONG && (code !in BUSY || tries < 3) && SpeechRecognizer.isRecognitionAvailable(c)) here = false
                // Either of them may still be busy with the last time, and needs a moment.
                if (!over && tries > 0 && (own && !here || mixed && !mix || code in BUSY)) {
                    over = true
                    if (ears === e) ears = null
                    e.destroy()
                    main.postDelayed({ if (turn == mine) listen(ready, heard, done, tries - 1, before, more, flow, short) }, 400)
                    return
                }
                finish(null, WRONG[code] ?: OTHER)
            }
            override fun onReadyForSpeech(b: Bundle?) { if (!over) { Diary.add("ready ${after()}"); ready() } }
            override fun onBeginningOfSpeech() {}
            override fun onRmsChanged(v: Float) {}
            override fun onBufferReceived(b: ByteArray?) {}
            override fun onEndOfSpeech() {}
            override fun onEvent(n: Int, b: Bundle?) {}
        })
        e.startListening(Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
            .putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true).putExtra(RecognizerIntent.EXTRA_CALLING_PACKAGE, c.packageName).putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 4).apply {
                if (short) putExtra(RecognizerIntent.EXTRA_PROMPT, "Yes or no?")
                if (Build.VERSION.SDK_INT >= 33) putStringArrayListExtra(RecognizerIntent.EXTRA_BIASING_STRINGS, ArrayList(apps().take(100) + store.name))
                if (mixed && Build.VERSION.SDK_INT >= 34) putExtra(RecognizerIntent.EXTRA_ENABLE_LANGUAGE_SWITCH, RecognizerIntent.LANGUAGE_SWITCH_HIGH_PRECISION)
                    .putStringArrayListExtra(RecognizerIntent.EXTRA_LANGUAGE_SWITCH_ALLOWED_LANGUAGES, arrayListOf("en-IN", "hi-IN"))
            })
        if (before.isNotEmpty()) main.postDelayed({ if (!over && last.isEmpty() && turn == mine) finish(null) }, 2800)        // nothing more came
    }

    /** more: after what it is saying already, instead of in its place. */
    fun say(text: String, more: Boolean = false, then: () -> Unit = {}) {
        val v = voice ?: return then()
        if (!ready) {                                   // it is still starting. If that takes too long, go on without a voice
            val wait = text to then
            next = wait
            main.postDelayed({ if (next === wait) { next = null; then() } }, 4000)
            return
        }
        v.setOnUtteranceProgressListener(object : UtteranceProgressListener() {
            override fun onStart(id: String?) {}
            override fun onDone(id: String?) { main.post(then) }
            @Deprecated("Deprecated in Java") override fun onError(id: String?) { main.post(then) }
        })
        if (v.speak(text.take(TextToSpeech.getMaxSpeechInputLength() - 1), if (more) TextToSpeech.QUEUE_ADD else TextToSpeech.QUEUE_FLUSH, null, "it") != TextToSpeech.SUCCESS) then()
    }

    fun quiet() { voice?.stop() }

    fun stop() {
        turn++
        flow = null
        shut = null
        ears?.destroy()
        ears = null
        quiet()
    }

    fun close() {
        stop()
        voice?.shutdown()
        voice = null
    }
}
