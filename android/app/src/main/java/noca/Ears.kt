package noca

import android.annotation.SuppressLint
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.MediaRecorder
import java.io.ByteArrayOutputStream
import java.nio.ByteBuffer
import java.nio.ByteOrder
import kotlin.math.max
import kotlin.math.sqrt

/** Records one spoken command, for the setting where the AI itself listens. Only sound with a voice in it is kept, and nothing is stored. */
object Ears {
    private const val RATE = 16_000
    private const val FRAME = RATE / 50                 // 20 ms
    var pretend: java.io.InputStream? = null            // for the tests: sound out of a file, because an emulator hears nothing

    /** The command as a WAV file, or null if nobody spoke. Blocks, so not on the main thread. */
    @SuppressLint("MissingPermission")
    fun record(ready: () -> Unit, go: () -> Boolean): ByteArray? {
        val r = AudioRecord(MediaRecorder.AudioSource.VOICE_RECOGNITION, RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT, max(AudioRecord.getMinBufferSize(RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT), FRAME * 20))
        if (r.state != AudioRecord.STATE_INITIALIZED) { r.release(); throw Problem("The microphone did not work. Maybe another app is using it.") }
        val sound = ByteArrayOutputStream()
        val before = ArrayDeque<ByteArray>()            // the beginning of the first word is quiet: keep a little from before
        val frame = ShortArray(FRAME)
        var floor = 0.0
        var frames = 0
        var voiced = 0
        var quiet = 0
        var loud = 0
        try {
            r.startRecording()
            val file = pretend?.readBytes()?.let { ByteBuffer.wrap(it).order(ByteOrder.LITTLE_ENDIAN).asShortBuffer() }
            pretend = null
            while (go()) {
                if (r.read(frame, 0, FRAME) < FRAME) break
                if (file != null) for (n in 0 until FRAME) frame[n] = if (file.hasRemaining()) file.get() else (n % 7 * 6 - 18).toShort()
                val level = sqrt(frame.sumOf { it.toDouble() * it } / FRAME)
                if (++frames == 8) ready()              // the first moments of a microphone are often silent
                floor = if (frames < 8) max(floor, level) else if (level < floor) floor * .9 + level * .1 else floor * .998 + level * .002
                val voice = frames > 8 && level > max(floor * 2.5, 180.0)
                loud = if (voice) loud + 1 else max(0, loud - 1)
                val bytes = ByteBuffer.allocate(FRAME * 2).order(ByteOrder.LITTLE_ENDIAN).apply { asShortBuffer().put(frame) }.array()
                if (voiced == 0 && loud < 4) {
                    before.addLast(bytes)
                    if (before.size > 20) before.removeFirst()
                    if (frames > 50 * 7) return null
                    continue
                }
                if (voiced == 0) before.forEach { sound.write(it) }
                sound.write(bytes)
                if (voice) { voiced++; quiet = 0 } else quiet++
                if (quiet > (if (voiced < 15) 70 else 50) || frames > 50 * 40) break       // a second of silence, or 40 seconds in all
            }
        } finally {
            runCatching { r.stop() }
            r.release()
        }
        return if (voiced < 6 || !go()) null else wav(sound.toByteArray())
    }

    fun wav(pcm: ByteArray): ByteArray = ByteBuffer.allocate(44 + pcm.size).order(ByteOrder.LITTLE_ENDIAN).put("RIFF".toByteArray()).putInt(36 + pcm.size).put("WAVEfmt ".toByteArray()).putInt(16)
        .putShort(1).putShort(1).putInt(RATE).putInt(RATE * 2).putShort(2).putShort(16).put("data".toByteArray()).putInt(pcm.size).put(pcm).array()
}
