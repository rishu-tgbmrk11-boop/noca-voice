package noca

import android.content.Intent
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.speech.RecognitionService
import android.speech.SpeechRecognizer
import android.util.Log
import java.io.File

/** Pretend ears for the tests, because an emulator has none. Each time it listens, it "hears" the next line of files/ears.txt. A line like "!13" is an error with that number, and after "~" it never notices that the sentence is over. */
class Parrot : RecognitionService() {
    private val main = Handler(Looper.getMainLooper())

    override fun onStartListening(i: Intent?, c: Callback) {
        val f = File(filesDir, "ears.txt")
        val lines = if (f.exists()) f.readLines() else emptyList()
        val line = lines.firstOrNull() ?: "!7"
        f.writeText(lines.drop(1).joinToString("\n"))
        Log.i("noca", "pretend ears: $line")
        c.readyForSpeech(Bundle())
        fun later(ms: Long, act: () -> Unit) = main.postAtTime({ runCatching(act) }, c, SystemClock.uptimeMillis() + ms)
        if (line.startsWith("!")) { later(150) { c.error(line.drop(1).toInt()) }; return }
        if (line.startsWith("~")) {                     // one that never notices the end of a sentence
            later(300) { c.partialResults(Bundle().apply { putStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION, arrayListOf(line.drop(1))) }) }
            return
        }
        fun words(s: String) = Bundle().apply { putStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION, ArrayList(s.split("|"))) }
        c.beginningOfSpeech()
        later(300) { c.partialResults(words(line.substringBefore('|').substringBefore(' '))) }
        later(900) { c.endOfSpeech(); c.results(words(line)) }
    }

    override fun onCancel(c: Callback) = main.removeCallbacksAndMessages(c)
    override fun onStopListening(c: Callback) {}
}
