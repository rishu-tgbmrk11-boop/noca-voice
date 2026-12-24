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
    private var voice: TextToSpeech? = null
    private var ready = false
    private var next: Pair<String, () -> Unit>? = null
    private val main = android.os.Handler(android.os.Looper.getMainLooper())

    val canHear get() = SpeechRecognizer.isRecognitionAvailable(c)

    init {
        voice = TextToSpeech(c) { ok ->
            ready = ok == TextToSpeech.SUCCESS
            next?.let { (t, then) -> next = null; if (ready) say(t, then) else then() }
            if (!ready) voice = null
        }
    }

    /** heard: the words so far. done: all of them, or null if nothing was understood. */
    fun listen(heard: (String) -> Unit, done: (String?) -> Unit) {
        stop()
        // On the phone itself where it can, so that the voice goes nowhere.
        val e = if (Build.VERSION.SDK_INT >= 31 && SpeechRecognizer.isOnDeviceRecognitionAvailable(c)) SpeechRecognizer.createOnDeviceSpeechRecognizer(c) else SpeechRecognizer.createSpeechRecognizer(c)
        ears = e
        var over = false
        fun finish(words: String?) {
            if (over) return
            over = true
            if (ears === e) ears = null
            e.destroy()
            done(words)
        }
        e.setRecognitionListener(object : RecognitionListener {
            private fun best(b: Bundle?) = b?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)?.firstOrNull()?.trim().orEmpty()
            override fun onResults(b: Bundle?) = finish(best(b).ifEmpty { null })
            override fun onPartialResults(b: Bundle?) { best(b).let { if (it.isNotEmpty() && !over) heard(it) } }
            override fun onError(code: Int) = finish(null)
            override fun onReadyForSpeech(b: Bundle?) {}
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
        if (!ready) { next = text to then; return }
        v.setOnUtteranceProgressListener(object : UtteranceProgressListener() {
            override fun onStart(id: String?) {}
            override fun onDone(id: String?) { main.post(then) }
            @Deprecated("Deprecated in Java") override fun onError(id: String?) { main.post(then) }
        })
        if (v.speak(text.take(TextToSpeech.getMaxSpeechInputLength() - 1), TextToSpeech.QUEUE_FLUSH, null, "it") != TextToSpeech.SUCCESS) then()
    }

    fun quiet() { voice?.stop() }

    fun stop() {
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
