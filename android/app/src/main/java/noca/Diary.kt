package noca

import android.content.SharedPreferences
import android.os.Build
import android.util.Log
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/** What happened and when, for finding out why something did not work. Never what was said, typed or on the screen. It stays on the phone until the user shares it. */
object Diary {
    @Volatile var p: SharedPreferences? = null
    private val time = SimpleDateFormat("d MMM HH:mm:ss", Locale.ENGLISH)

    @Synchronized fun add(what: String) {
        Log.i("noca", what)
        val p = p ?: return
        val lines = p.getString("diary", "")!!.lines().filter { it.isNotEmpty() }.takeLast(199) + "${time.format(Date())}  $what"
        p.edit().putString("diary", lines.joinToString("\n")).apply()
    }

    fun report(version: String?) = "noca-voice $version, ${Build.MANUFACTURER} ${Build.MODEL}, Android ${Build.VERSION.RELEASE}, ${Locale.getDefault().toLanguageTag()}\n" +
        "No words, texts or names are in here.\n\n" + p?.getString("diary", "").orEmpty()
}
