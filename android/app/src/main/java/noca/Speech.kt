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
        private val HALF = Regex(".+ (and|or|the|a|an|my|your|of|with|play|aur|ka|ke|ki|और|का|के|की)$", RegexOption.IGNORE_CASE)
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

    /** For a yes or a no: always the phone itself, which is faster. */
    fun listenShort(ready: () -> Unit, done: (String?, String) -> Unit) = listen(ready, {}, done, 3, more = 0)

    /** before: the first half of the sentence. more: how often it may go on after such a half. */
    private fun listen(ready: () -> Unit, heard: (String) -> Unit, done: (String?, String) -> Unit, tries: Int, before: String = "", more: Int = 2) {
        stop()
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
                heard("$before $now".trim())
                val at = android.os.SystemClock.uptimeMillis()
                if (came > 0) gap = maxOf(gap, at - came)
                came = at
                val pause = if (patient()) (gap * 3 / 2).coerceIn(PAUSE_PATIENT, PAUSE_PATIENT_SLOW) else (gap * 3 / 2).coerceIn(PAUSE, PAUSE_SLOW)
                main.removeCallbacks(enough)
                main.postDelayed(enough, if (GOES_ON.matches(now)) pause * 2 else if (whole(now)) PAUSE_WHOLE else pause)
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
                    main.postDelayed({ if (turn == mine) listen(ready, heard, done, tries - 1, before, more) }, 400)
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
