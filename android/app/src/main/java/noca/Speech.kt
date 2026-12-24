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
        private var misses = 0                          // how often in a row the phone itself understood nothing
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

    init {
        var none = false
        voice = TextToSpeech(c) { ok ->
            ready = ok == TextToSpeech.SUCCESS
            none = !ready
            if (none) voice = null
            next?.let { (t, then) -> next = null; if (ready) say(t, then) else then() }
        }
        if (none) voice = null                          // a phone without any voice says so before the line above is done
    }

    /** ready: now it really hears. heard: the words so far. done: all of them, or null and why not. */
    fun listen(ready: () -> Unit, heard: (String) -> Unit, done: (String?, String) -> Unit) = listen(ready, heard, done, 3)

    private fun listen(ready: () -> Unit, heard: (String) -> Unit, done: (String?, String) -> Unit, tries: Int) {
        stop()
        val mine = turn
        // On the phone itself where it can, so that the voice goes nowhere.
        val own = itself(c)
        val e = if (own && Build.VERSION.SDK_INT >= 31) SpeechRecognizer.createOnDeviceSpeechRecognizer(c) else SpeechRecognizer.createSpeechRecognizer(c)
        ears = e
        val began = android.os.SystemClock.uptimeMillis()
        fun after() = "after ${android.os.SystemClock.uptimeMillis() - began} ms${if (own) ", on the phone itself" else ""}"
        var over = false
        fun finish(words: String?, wrong: String = NOTHING) {
            if (over) return
            over = true
            if (ears === e) ears = null
            e.destroy()
            if (words != null) misses = 0
            else if (own && wrong == NOTHING && ++misses > 1 && SpeechRecognizer.isRecognitionAvailable(c)) here = false      // it does not know this language or voice well
            Diary.add(if (words != null) "heard ${words.split(' ').size} words ${after()}" else "heard nothing ${after()}")
            done(words, wrong)
        }
        e.setRecognitionListener(object : RecognitionListener {
            private fun best(b: Bundle?) = b?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)?.firstOrNull()?.trim().orEmpty()
            override fun onResults(b: Bundle?) = finish(best(b).ifEmpty { null })
            override fun onPartialResults(b: Bundle?) { best(b).let { if (it.isNotEmpty() && !over) heard(it) } }
            override fun onError(code: Int) {
                Diary.add("speech: error $code${if (own) " on the phone itself" else ""}")
                // Many phones say that they can do it themselves, but were never given the language. Then the usual service does it.
                if (own && code !in WRONG && (code !in BUSY || tries < 3) && SpeechRecognizer.isRecognitionAvailable(c)) here = false
                // Either of them may still be busy with the last time, and needs a moment.
                if (!over && tries > 0 && (own && !here || code in BUSY)) {
                    over = true
                    if (ears === e) ears = null
                    e.destroy()
                    main.postDelayed({ if (turn == mine) listen(ready, heard, done, tries - 1) }, 400)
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
            .putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true).putExtra(RecognizerIntent.EXTRA_CALLING_PACKAGE, c.packageName))
    }

    fun say(text: String, then: () -> Unit = {}) {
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
        if (v.speak(text.take(TextToSpeech.getMaxSpeechInputLength() - 1), TextToSpeech.QUEUE_FLUSH, null, "it") != TextToSpeech.SUCCESS) then()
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
