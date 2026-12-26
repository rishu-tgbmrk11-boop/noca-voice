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

/** Pretend ears for the tests, because an emulator has none. Each time it listens, it "hears" the next line of files/ears.txt. A line like "!13" is an error with that number, after "~" it never notices that the sentence is over,
 *  and after ">" the words come one by one, as from a person: "..." is a pause, "#" starts some (silent) music, and it takes the last word when it is told to stop. A line after "?" waits until a yes or a no is asked for. */
class Parrot : RecognitionService() {
    private val main = Handler(Looper.getMainLooper())

    override fun onStartListening(i: Intent?, c: Callback) {
        val f = File(filesDir, "ears.txt")
        val lines = if (f.exists()) f.readLines() else emptyList()
        val wait = lines.firstOrNull()?.startsWith("?") == true && i?.hasExtra(android.speech.RecognizerIntent.EXTRA_PROMPT) != true
        val line = if (wait) "!7" else lines.firstOrNull()?.removePrefix("?") ?: "!7"
        if (!wait) f.writeText(lines.drop(1).joinToString("\n"))
        Log.i("noca", "pretend ears: $line")
        c.readyForSpeech(Bundle())
        fun later(ms: Long, act: () -> Unit) = main.postAtTime({ runCatching(act) }, c, SystemClock.uptimeMillis() + ms)
        if (line.startsWith("!")) { later(150) { c.error(line.drop(1).toInt()) }; return }
        if (line.startsWith("~")) {                     // one that never notices the end of a sentence
            later(300) { c.partialResults(Bundle().apply { putStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION, arrayListOf(line.drop(1))) }) }
            return
        }
        if (line.startsWith(">")) {
            var at = 300L
            var said = ""
            for (w in line.drop(1).split(' ')) {
                if (w == "...") { at += 700; continue }
                if (w == "#") { later(at) { music() }; continue }
                at += 260
                said = "$said $w".trim()
                val now = said
                later(at) { Log.i("noca", "pretend ears said: $now"); heard = now; c.partialResults(Bundle().apply { putStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION, arrayListOf(now)) }) }
            }
            return
        }
        fun words(s: String) = Bundle().apply { putStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION, ArrayList(s.split("|"))) }
        c.beginningOfSpeech()
        later(300) { c.partialResults(words(line.substringBefore('|').substringBefore(' '))) }
        later(900) { c.endOfSpeech(); c.results(words(line)) }
    }

    override fun onCancel(c: Callback) = main.removeCallbacksAndMessages(c)
    override fun onStopListening(c: Callback) {
        val now = heard ?: return
        heard = null
        main.postAtTime({ runCatching { c.results(Bundle().apply { putStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION, arrayListOf(now)) }) } }, c, SystemClock.uptimeMillis() + 120)
    }
    private var heard: String? = null

    /** Seven seconds that Android takes for music. */
    private fun music() {
        val t = android.media.AudioTrack.Builder().setAudioAttributes(android.media.AudioAttributes.Builder().setUsage(android.media.AudioAttributes.USAGE_MEDIA).setContentType(android.media.AudioAttributes.CONTENT_TYPE_MUSIC).build())
            .setAudioFormat(android.media.AudioFormat.Builder().setSampleRate(16_000).setEncoding(android.media.AudioFormat.ENCODING_PCM_16BIT).setChannelMask(android.media.AudioFormat.CHANNEL_OUT_MONO).build())
            .setTransferMode(android.media.AudioTrack.MODE_STATIC).setBufferSizeInBytes(32_000 * 7).build()
        t.write(ByteArray(32_000 * 7), 0, 32_000 * 7)
        t.play()
        Log.i("noca", "pretend music")
        main.postDelayed({ t.release() }, 7000)
    }
}
