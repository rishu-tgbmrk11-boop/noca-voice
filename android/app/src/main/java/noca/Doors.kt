package noca

import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Environment
import android.os.StatFs
import android.provider.CalendarContract
import android.provider.ContactsContract
import android.provider.Settings
import java.text.SimpleDateFormat
import java.util.Locale

/** Ways straight to a page of the settings or to a form that is already filled in, instead of tapping through menus. Nothing is changed, sent or saved by them. */
object Doors {
    private val pages = mapOf(
        "display" to Settings.ACTION_DISPLAY_SETTINGS, "dark theme" to "android.settings.DARK_THEME_SETTINGS", "wifi" to Settings.ACTION_WIFI_SETTINGS, "bluetooth" to Settings.ACTION_BLUETOOTH_SETTINGS,
        "battery" to Intent.ACTION_POWER_USAGE_SUMMARY, "battery saver" to Settings.ACTION_BATTERY_SAVER_SETTINGS, "sound" to Settings.ACTION_SOUND_SETTINGS, "storage" to Settings.ACTION_INTERNAL_STORAGE_SETTINGS,
        "location" to Settings.ACTION_LOCATION_SOURCE_SETTINGS, "apps" to Settings.ACTION_MANAGE_APPLICATIONS_SETTINGS, "date and time" to Settings.ACTION_DATE_SETTINGS, "language" to Settings.ACTION_LOCALE_SETTINGS,
        "keyboard" to Settings.ACTION_INPUT_METHOD_SETTINGS, "airplane mode" to Settings.ACTION_AIRPLANE_MODE_SETTINGS, "mobile network" to Settings.ACTION_NETWORK_OPERATOR_SETTINGS, "data usage" to Settings.ACTION_DATA_USAGE_SETTINGS,
        "nfc" to Settings.ACTION_NFC_SETTINGS, "cast" to Settings.ACTION_CAST_SETTINGS, "accounts" to Settings.ACTION_SYNC_SETTINGS, "about phone" to Settings.ACTION_DEVICE_INFO_SETTINGS, "do not disturb" to "android.settings.ZEN_MODE_SETTINGS",
        "all" to Settings.ACTION_SETTINGS)
    val names = pages.keys.joinToString(", ")

    fun settings(page: String): Intent {
        val want = page.lowercase().replace("-", "").replace(" settings", "").trim()
        val found = pages[want] ?: pages.entries.firstOrNull { it.key.replace(" ", "") == want.replace(" ", "") || want.contains(it.key) }?.value ?: throw Problem("There is no page \"$page\". There are: $names.")
        return Intent(found)
    }

    /** kind: contact, message, mail, call or event. */
    fun form(kind: String, name: String, number: String, text: String, time: String): Intent = when (kind.lowercase()) {
        "contact" -> Intent(ContactsContract.Intents.Insert.ACTION).setType(ContactsContract.RawContacts.CONTENT_TYPE).putExtra(ContactsContract.Intents.Insert.NAME, name).putExtra(ContactsContract.Intents.Insert.PHONE, number)
        "message" -> Intent(Intent.ACTION_SENDTO, Uri.fromParts("smsto", need(number, "number"), null)).putExtra("sms_body", text)
        "call" -> Intent(Intent.ACTION_DIAL, Uri.fromParts("tel", need(number, "number"), null))
        "mail" -> Intent(Intent.ACTION_SENDTO, Uri.parse("mailto:")).putExtra(Intent.EXTRA_EMAIL, arrayOf(number)).putExtra(Intent.EXTRA_SUBJECT, name).putExtra(Intent.EXTRA_TEXT, text)
        "event" -> Intent(Intent.ACTION_INSERT, CalendarContract.Events.CONTENT_URI).putExtra(CalendarContract.Events.TITLE, name).putExtra(CalendarContract.Events.DESCRIPTION, text).apply {
            val at = try { SimpleDateFormat("yyyy-MM-dd HH:mm", Locale.ENGLISH).parse(time)!!.time } catch (e: Exception) { throw Problem("Give the time as 2027-01-31 17:00.") }
            putExtra(CalendarContract.EXTRA_EVENT_BEGIN_TIME, at).putExtra(CalendarContract.EXTRA_EVENT_END_TIME, at + 3_600_000)
        }
        else -> throw Problem("There are forms for: contact, message, mail, call, event.")
    }

    private fun need(s: String, what: String) = s.ifBlank { throw Problem("The $what is missing.") }

    fun about(c: Context): String {
        val s = StatFs(Environment.getDataDirectory().path)
        val gb = { b: Long -> "%.0f GB".format(Locale.ENGLISH, b / 1e9) }
        return "${Build.MANUFACTURER} ${Build.MODEL}, Android ${Build.VERSION.RELEASE}, language ${Locale.getDefault().displayName}. Storage: ${gb(s.totalBytes)} for apps and files, ${gb(s.totalBytes - s.availableBytes)} used, ${gb(s.availableBytes)} free."
    }
}
