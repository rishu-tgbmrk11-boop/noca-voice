package noca

import android.media.AudioFormat
import android.speech.tts.SynthesisCallback
import android.speech.tts.SynthesisRequest
import android.speech.tts.TextToSpeech
import android.speech.tts.TextToSpeechService
import android.util.Log

/** A pretend voice for the tests, because an emulator has none. It "says" everything as silence, and needs a real voice's time for it. */
class Mimic : TextToSpeechService() {
    @Volatile private var on = false
    override fun onIsLanguageAvailable(l: String?, c: String?, v: String?) = TextToSpeech.LANG_COUNTRY_AVAILABLE
    override fun onLoadLanguage(l: String?, c: String?, v: String?) = TextToSpeech.LANG_COUNTRY_AVAILABLE
    override fun onGetLanguage() = arrayOf("eng", "USA", "")
    override fun onStop() { on = false }

    override fun onSynthesizeText(r: SynthesisRequest, c: SynthesisCallback) {
        on = true
        Log.i("noca", "pretend voice begins: ${r.charSequenceText}")
        c.start(16_000, AudioFormat.ENCODING_PCM_16BIT, 1)
        val quiet = ByteArray(minOf(c.maxBufferSize, 3200))
        var left = 32_000 * (500 + 60 * r.charSequenceText.length) / 1000
        while (on && left > 0) { c.audioAvailable(quiet, 0, minOf(quiet.size, left)); left -= quiet.size }
        c.done()
        Log.i("noca", "pretend voice ends")
    }
}
