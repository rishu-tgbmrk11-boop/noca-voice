package noca

import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.pm.ApplicationInfo
import android.content.pm.PackageInstaller
import android.os.Build
import android.widget.Toast
import org.json.JSONObject
import java.io.File
import java.net.HttpURLConnection
import java.net.URL
import java.security.MessageDigest

/** New versions of the app itself. It looks when it is opened and now and then after a command, and installs nothing before the user has tapped Update.
 *  Android takes an update only if it is signed with the same key as this app. */
object Update {
    class New(val code: Long, val name: String, val url: String, val sha: String, val news: String)

    private const val PAGE = "https://rishu-tgbmrk11-boop.github.io/noca-voice/phone.json"
    private const val FROM = "https://github.com/rishu-tgbmrk11-boop/noca-voice/releases/download/"
    const val SOON = 1_800_000L                         // when the app is opened: whoever does that wants the newest one
    private const val LATER = 6 * 3_600_000L            // after a command

    private fun testing(c: Context) = c.applicationInfo.flags and ApplicationInfo.FLAG_DEBUGGABLE != 0
    private fun test(c: Context) = if (testing(c)) File(c.filesDir, "update.txt").takeIf { it.exists() }?.readText()?.trim() else null
    fun mine(c: Context): Long = c.packageManager.getPackageInfo(c.packageName, 0).longVersionCode

    /** The newer version that is known, or null. */
    fun known(c: Context, store: Store = Store(c)): New? = try {
        JSONObject(store.update).run { New(getLong("code"), getString("name"), getString("url"), getString("sha256").lowercase(), optString("news")) }
            .takeIf { it.code > mine(c) && (it.url.startsWith(FROM) || test(c) != null) }
    } catch (e: Exception) { null }

    /** Ask the website whether there is a newer one. Not on the main thread. */
    fun look(c: Context, now: Boolean = false, every: Long = LATER): New? {
        val store = Store(c)
        if (!now && System.currentTimeMillis() - store.looked < every) return known(c, store)
        store.looked = System.currentTimeMillis()       // also if it does not work: then again later, not after every command
        store.update = String(get(test(c) ?: PAGE, 20_000))
        return known(c, store).also { Diary.add(if (it == null) "no newer version" else "version ${it.name} is there") }
    }

    private fun get(address: String, most: Int): ByteArray {
        val l = URL(address).openConnection() as HttpURLConnection
        try {
            l.connectTimeout = 15_000
            l.readTimeout = 30_000
            l.useCaches = false
            if (l.responseCode != 200) throw Problem("The download did not work (${l.responseCode}). Please try again later.")
            val all = l.inputStream.use { it.readBytes() }
            if (all.size > most) throw Problem("The download is not what it should be.")
            return all
        } finally { l.disconnect() }
    }

    /** Download it, check it, and hand it to Android. Not on the main thread. */
    fun install(c: Context, n: New) {
        val apk = get(n.url, 50_000_000)
        if (MessageDigest.getInstance("SHA-256").digest(apk).joinToString("") { "%02x".format(it) } != n.sha) {
            Store(c).looked = 0                         // the website may know better by now
            throw Problem("The download is damaged. Please open the app again and try once more.")
        }
        val installer = c.packageManager.packageInstaller
        for (old in installer.mySessions) runCatching { installer.abandonSession(old.sessionId) }
        val p = PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL)
        p.setAppPackageName(c.packageName)
        p.setSize(apk.size.toLong())
        if (Build.VERSION.SDK_INT >= 31) p.setRequireUserAction(PackageInstaller.SessionParams.USER_ACTION_NOT_REQUIRED)       // the user has just tapped Update
        val id = installer.createSession(p)
        installer.openSession(id).use { s ->
            s.openWrite("app", 0, apk.size.toLong()).use { it.write(apk); s.fsync(it) }
            val back = PendingIntent.getBroadcast(c, id, Intent(c, Updated::class.java), PendingIntent.FLAG_UPDATE_CURRENT or if (Build.VERSION.SDK_INT >= 31) PendingIntent.FLAG_MUTABLE else 0)
            s.commit(back.intentSender)
        }
        Diary.add("installing version ${n.name}")
    }
}

/** What Android says about the update. */
class Updated : BroadcastReceiver() {
    override fun onReceive(c: Context, i: Intent) {
        Store(c)                                        // opens the diary
        when (val status = i.getIntExtra(PackageInstaller.EXTRA_STATUS, 99)) {
            PackageInstaller.STATUS_PENDING_USER_ACTION -> @Suppress("DEPRECATION") i.getParcelableExtra<Intent>(Intent.EXTRA_INTENT)?.let { c.startActivity(it.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)) }
            PackageInstaller.STATUS_SUCCESS -> {}
            else -> {
                Diary.add("the update failed: $status ${i.getStringExtra(PackageInstaller.EXTRA_STATUS_MESSAGE).orEmpty().take(120)}")
                if (status != PackageInstaller.STATUS_FAILURE_ABORTED) Toast.makeText(c, "The phone did not take the update. The app stays as it was.", Toast.LENGTH_LONG).show()
            }
        }
    }
}
