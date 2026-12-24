package noca

import android.accessibilityservice.AccessibilityService
import android.accessibilityservice.GestureDescription
import android.content.ComponentName
import android.content.Intent
import android.graphics.Bitmap
import android.graphics.Path
import android.graphics.Rect
import android.net.Uri
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.provider.AlarmClock
import android.view.Display
import android.view.accessibility.AccessibilityEvent
import android.view.accessibility.AccessibilityNodeInfo
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import kotlin.math.max

/** Says what went wrong, in words for the AI. */
class Problem(message: String) : Exception(message)

/** Sees and touches the screen. Android runs it as long as the user leaves it switched on in the accessibility settings. */
class Hands : AccessibilityService() {
    companion object {
        @Volatile var me: Hands? = null
    }

    data class App(val label: String, val id: String, val activity: String)

    lateinit var bubble: Bubble
    @Volatile private var moved = 0L                    // when something on the screen last changed
    val main = Handler(Looper.getMainLooper())

    override fun onServiceConnected() {
        me = this
        bubble = Bubble(this)
        bubble.show()
        Thread { runCatching { installed = names() } }.start()
        registerReceiver(news, android.content.IntentFilter().apply { for (a in listOf(Intent.ACTION_PACKAGE_ADDED, Intent.ACTION_PACKAGE_REMOVED, Intent.ACTION_PACKAGE_CHANGED)) addAction(a); addDataScheme("package") })
        val now = packageManager.getPackageInfo(packageName, 0).versionName.orEmpty()
        val store = Store(this)
        if (store.was.isNotEmpty() && store.was != now) bubble.tell("I am updated to version $now.")
        store.was = now
    }

    override fun onAccessibilityEvent(e: AccessibilityEvent) {
        if (e.packageName != packageName) moved = SystemClock.uptimeMillis()
    }

    override fun onInterrupt() {}

    override fun onConfigurationChanged(c: android.content.res.Configuration) {
        super.onConfigurationChanged(c)
        if (me === this) main.post { bubble.turned() }
    }

    override fun onUnbind(intent: Intent?): Boolean {
        Agent.stop()
        me = null
        runCatching { unregisterReceiver(news) }
        bubble.hide()
        return super.onUnbind(intent)
    }

    private val size get() = resources.displayMetrics.let { getSystemService(android.view.WindowManager::class.java).run {
        if (Build.VERSION.SDK_INT >= 30) maximumWindowMetrics.bounds else Rect(0, 0, it.widthPixels, it.heightPixels) } }

    /** How many pixels of the phone one pixel of a picture stands for. */
    val scale get() = size.let { max(1f, max(it.width(), it.height()) / 1200f) }

    val locked get() = getSystemService(android.app.KeyguardManager::class.java).isKeyguardLocked

    // ---- seeing ----
    fun read(): Screen = size.let { Screen.read(windows, rootInActiveWindow, it.width(), it.height(), packageName) }

    /** Our own app never helps with a task, so put it away if it is open. */
    fun leave() {
        fun open() = windows.any { it.type == android.view.accessibility.AccessibilityWindowInfo.TYPE_APPLICATION && it.root?.packageName == packageName }
        if (!open()) return
        key("home")
        val end = SystemClock.uptimeMillis() + 2000
        while (open() && SystemClock.uptimeMillis() < end) SystemClock.sleep(50)
        settle()
    }

    /** After an action: wait until the screen is another one than before, or until it is clear that nothing changes, and then until it is quiet. */
    fun changed(before: String, began: Long) {
        while (SystemClock.uptimeMillis() - began < 1500) {
            SystemClock.sleep(80)
            if (read().signature() != before) break
            if (SystemClock.uptimeMillis() - began > 600 && moved < began) return       // nothing at all has moved
        }
        settle(120, 240, 1500)
    }

    /** Wait for something that is loading: until the screen is another one, but no longer than this. */
    fun await(ms: Long) {
        val before = read().signature()
        val began = SystemClock.uptimeMillis()
        SystemClock.sleep(minOf(ms, 700))
        while (SystemClock.uptimeMillis() - began < ms && read().signature() == before) SystemClock.sleep(200)
    }

    /** Wait until the screen is quiet, but not for long: some screens never are. */
    fun settle(least: Long = 200, quiet: Long = 220, most: Long = 2500) {
        val began = SystemClock.uptimeMillis()
        SystemClock.sleep(least)
        while (SystemClock.uptimeMillis() - moved < quiet && SystemClock.uptimeMillis() - began < most) SystemClock.sleep(40)
    }

    /** The screen as a picture, with the numbers of the list on it. */
    fun picture(shown: Screen? = null): Bitmap {
        if (Build.VERSION.SDK_INT < 30) throw Problem("This phone is too old to give pictures. Use the words.")
        var got: Bitmap? = null
        var wrong = 0
        val done = CountDownLatch(1)
        bubble.aside(true)
        try {
            SystemClock.sleep(60)
            takeScreenshot(Display.DEFAULT_DISPLAY, { it.run() }, object : TakeScreenshotCallback {
                override fun onSuccess(s: ScreenshotResult) {
                    got = Bitmap.wrapHardwareBuffer(s.hardwareBuffer, s.colorSpace)?.copy(Bitmap.Config.ARGB_8888, false)
                    s.hardwareBuffer.close()
                    done.countDown()
                }

                override fun onFailure(code: Int) {
                    wrong = code
                    done.countDown()
                }
            })
            done.await(4, TimeUnit.SECONDS)
        } finally {
            bubble.aside(false)
        }
        val b = got ?: throw Problem("The phone gives no picture of this screen" + if (wrong == 3) ", it was asked too often. Wait a second." else ". Use the words.")
        val k = max(1f, max(b.width, b.height) / 1200f)
        val small = Bitmap.createScaledBitmap(b, (b.width / k).toInt(), (b.height / k).toInt(), true).copy(Bitmap.Config.ARGB_8888, true)
        val g = android.graphics.Canvas(small)
        val line = android.graphics.Paint().apply { color = RED; style = android.graphics.Paint.Style.STROKE; strokeWidth = 2f }
        val tag = android.graphics.Paint().apply { color = RED }
        val word = android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG).apply { color = android.graphics.Color.WHITE; textSize = 17f; isFakeBoldText = true }
        shown?.items?.forEachIndexed { n, i ->
            if (i.kind == "Text" || i.kind == "Heading" || i.box.isEmpty) return@forEachIndexed
            val (l, t, r, d) = listOf(i.box.left / k, i.box.top / k, i.box.right / k, i.box.bottom / k)
            g.drawRect(l, t, r, d, line)
            val s = (n + 1).toString()
            g.drawRect(l, t, l + word.measureText(s) + 6, t + 19, tag)
            g.drawText(s, l + 3, t + 16, word)
        }
        return small
    }

    // ---- touching ----
    private fun gesture(path: Path, ms: Long): Boolean {
        val done = CountDownLatch(1)
        var ok = false
        bubble.aside(true)                              // or the touch lands on our own button
        try {
            val g = GestureDescription.Builder().addStroke(GestureDescription.StrokeDescription(path, 0, ms)).build()
            val taken = dispatchGesture(g, object : GestureResultCallback() {
                override fun onCompleted(d: GestureDescription?) { ok = true; done.countDown() }
                override fun onCancelled(d: GestureDescription?) = done.countDown()
            }, main)
            if (taken) done.await(ms + 3000, TimeUnit.MILLISECONDS)
        } finally {
            bubble.aside(false)
        }
        return ok
    }

    fun tapAt(x: Int, y: Int, longer: Boolean = false) {
        if (!gesture(Path().apply { moveTo(x.toFloat(), y.toFloat()) }, if (longer) 750 else 60)) throw Problem("The phone did not take the touch.")
    }

    fun press(i: Screen.Item, longer: Boolean = false) {
        // Lists use the same part again for another entry while they load or scroll: it must still be the one that was meant.
        if (!i.node.refresh() || i.kind != "Input" && i.name.isNotEmpty() && Screen.name(i.node, i.kind).let { it.isNotEmpty() && it != i.name && Screen.words(i.node.text) != i.name }) throw Problem("${i.name} is gone. The screen has changed: look at the new one.")
        if (i.kind == "Input") {
            i.node.performAction(AccessibilityNodeInfo.ACTION_FOCUS)
            i.node.performAction(AccessibilityNodeInfo.ACTION_CLICK)
            return
        }
        if (Screen.press(i.node, longer)) return
        val r = Rect().also { i.node.getBoundsInScreen(it) }
        if (r.isEmpty) throw Problem("${i.name} is not on the screen now. Scroll to it.")
        tapAt(r.centerX(), r.centerY(), longer)
    }

    fun write(i: Screen.Item, text: String, replace: Boolean) {
        press(i)
        for (n in 0..10) if (i.node.refresh() && i.node.isFocused) break else SystemClock.sleep(50)
        if (replace) Screen.select(i.node, 0, i.node.text?.length ?: 0)
        if (!Screen.write(i.node, text)) throw Problem("This field does not take the text.")
        SystemClock.sleep(80)
        i.node.refresh()
        val now = Screen.words(i.node.text)
        val plain = { s: String -> s.filter { it.isLetterOrDigit() } }       // some fields write a number as (987) 654-3210
        if (plain(text).isNotEmpty() && !i.secret && !plain(now).contains(plain(text).take(16))) throw Problem("The text did not arrive in the field. It has now: $now")
    }

    fun enter(): Boolean {
        val f = Screen.cursor(windows, rootInActiveWindow) ?: throw Problem("No field has the cursor.")
        return Build.VERSION.SDK_INT >= 30 && f.performAction(AccessibilityNodeInfo.AccessibilityAction.ACTION_IME_ENTER.id)
    }

    fun field() = Screen.cursor(windows, rootInActiveWindow)

    /** One page further. False at the end. */
    fun scroll(direction: String, within: Screen.Item?): Boolean {
        val s = size
        val at = within?.box ?: s
        var part: AccessibilityNodeInfo? = null
        for (w in windows.sortedByDescending { it.layer })
            if (part == null && w.type != 2 && w.root?.packageName != packageName) part = Screen.scrollable(w.root, at.centerX(), at.centerY(), 0)
        val on = direction == "down" || direction == "right"
        val level = direction == "left" || direction == "right"
        if (part != null && Screen.move(part, direction)) return true
        val r = Rect().also { part?.getBoundsInScreen(it) }
        if (part == null || !r.intersect(0, s.height() / 12, s.width(), s.height() * 11 / 12)) r.set(0, s.height() / 5, s.width(), s.height() * 4 / 5)
        val k = if (on) .36f else -.36f
        val dx = if (level) r.width() * k else 0f
        val dy = if (level) 0f else r.height() * k
        return gesture(Path().apply { moveTo(r.exactCenterX() + dx, r.exactCenterY() + dy); lineTo(r.exactCenterX() - dx, r.exactCenterY() - dy) }, 300)
    }

    private var asked = false                           // the notifications are open because of a command
    /** The user has pulled down the notifications, for example to see how far it is. Nothing is pressed until they are closed again. */
    fun waitForUser(go: () -> Boolean) {
        fun open() = rootInActiveWindow?.packageName == "com.android.systemui"
        if (asked || !open()) return
        val end = SystemClock.uptimeMillis() + 20_000
        while (open() && go() && !locked && SystemClock.uptimeMillis() < end) SystemClock.sleep(250)
        settle()
    }

    fun key(name: String) {
        asked = name == "notifications" || name == "quick settings"
        val number = when (name) {
            "back" -> GLOBAL_ACTION_BACK
            "home" -> GLOBAL_ACTION_HOME
            "recents" -> GLOBAL_ACTION_RECENTS
            "notifications" -> GLOBAL_ACTION_NOTIFICATIONS
            "quick settings" -> GLOBAL_ACTION_QUICK_SETTINGS
            "lock" -> GLOBAL_ACTION_LOCK_SCREEN
            else -> throw Problem("There is no key $name. There are: back, home, recents, notifications, quick settings, lock.")
        }
        val before = rootInActiveWindow?.windowId
        if (!performGlobalAction(number)) throw Problem("The phone did not do it.")
        // A slow phone needs a moment before the panel or the other page is there. At home already, nothing changes.
        val end = SystemClock.uptimeMillis() + when (name) { "notifications", "quick settings", "recents" -> 2500; "home" -> 900; else -> 0 }
        while (SystemClock.uptimeMillis() < end && rootInActiveWindow?.windowId.let { it == null || it == before }) SystemClock.sleep(60)
    }

    /** A screenshot for the user, without our own button on it. */
    fun shoot() {
        bubble.aside(true)
        try {
            SystemClock.sleep(80)
            if (!performGlobalAction(GLOBAL_ACTION_TAKE_SCREENSHOT)) throw Problem("The phone did not take a screenshot.")
            SystemClock.sleep(900)
        } finally {
            bubble.aside(false)
        }
    }

    // ---- apps ----
    @Volatile private var installed: List<App> = emptyList()       // reading all their names takes a second or two
    private val news = object : android.content.BroadcastReceiver() { override fun onReceive(c: android.content.Context, i: Intent) { Thread { runCatching { installed = names() } }.start() } }

    fun apps(): List<App> = installed.ifEmpty { names().also { installed = it } }

    private fun names(): List<App> = packageManager.queryIntentActivities(Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER), 0)
        .map { App(it.loadLabel(packageManager).toString(), it.activityInfo.packageName, it.activityInfo.name) }.filter { it.id != packageName }

    fun label(id: String): String = try {
        packageManager.getApplicationLabel(packageManager.getApplicationInfo(id, 0)).toString()
    } catch (e: Exception) { id }

    fun find(name: String, fresh: Boolean = true): App {
        val all = apps()
        val want = name.lowercase().trim()
        val word = Regex("\\b${Regex.escape(want)}\\b")
        val tests = listOf<(String) -> Boolean>({ it == want }, { word.containsMatchIn(it) }, { want in it }, { near(it, want) })
        for (good in tests) all.filter { good(it.label.lowercase()) }.minByOrNull { it.label.length }?.let { return it }
        if (fresh) return find(name, false.also { installed = names() })
        throw Problem("No app is called \"$name\". There are: " + all.map { it.label }.distinct().sorted().joinToString(", ").take(1500))
    }

    private fun near(a: String, b: String): Boolean {       // "watsapp" is WhatsApp
        val d = Array(a.length + 1) { i -> IntArray(b.length + 1) { j -> if (i == 0) j else if (j == 0) i else 0 } }
        for (i in 1..a.length) for (j in 1..b.length) d[i][j] = minOf(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + if (a[i - 1] == b[j - 1]) 0 else 1)
        return d[a.length][b.length] <= max(a.length, b.length) / 4
    }

    fun open(app: App) {
        asked = false
        startActivity(Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER).setComponent(ComponentName(app.id, app.activity)).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_RESET_TASK_IF_NEEDED))
        val end = SystemClock.uptimeMillis() + 6000
        while (SystemClock.uptimeMillis() < end && rootInActiveWindow?.packageName != app.id) SystemClock.sleep(80)
    }

    /** Everyday things that need no screen. Returns what to tell the AI. */
    fun phone(what: String, time: String, number: Double, label: String): String {
        when (what.lowercase()) {
            "alarm" -> {
                val (h, m) = Regex("(\\d{1,2}):(\\d{2})").matchEntire(time.trim())?.destructured?.let { (h, m) -> h.toInt() to m.toInt() } ?: throw Problem("Give the time as 06:30.")
                if (h > 23 || m > 59) throw Problem("There is no such time.")
                clock(Intent(AlarmClock.ACTION_SET_ALARM).putExtra(AlarmClock.EXTRA_HOUR, h).putExtra(AlarmClock.EXTRA_MINUTES, m), label)
                val now = java.util.Calendar.getInstance().run { get(java.util.Calendar.HOUR_OF_DAY) * 60 + get(java.util.Calendar.MINUTE) }
                return "The alarm is set for %02d:%02d %s.".format(h, m, if (h * 60 + m > now) "today" else "tomorrow")
            }
            "timer" -> {
                if (number <= 0 || number > 1440) throw Problem("Give the minutes in number.")
                clock(Intent(AlarmClock.ACTION_SET_TIMER).putExtra(AlarmClock.EXTRA_LENGTH, (number * 60).toInt()), label)
                return "The timer runs."
            }
            "flashlight on", "flashlight off" -> {
                val c = getSystemService(android.hardware.camera2.CameraManager::class.java)
                val id = c.cameraIdList.firstOrNull { c.getCameraCharacteristics(it).get(android.hardware.camera2.CameraCharacteristics.FLASH_INFO_AVAILABLE) == true } ?: throw Problem("This phone has no flashlight.")
                c.setTorchMode(id, what.endsWith("on"))
                return "Done."
            }
            "volume" -> {
                if (number < 0 || number > 100) throw Problem("Give the volume in number, 0 to 100.")
                val a = getSystemService(android.media.AudioManager::class.java)
                a.setStreamVolume(android.media.AudioManager.STREAM_MUSIC, Math.round(number / 100 * a.getStreamMaxVolume(android.media.AudioManager.STREAM_MUSIC)).toInt(), android.media.AudioManager.FLAG_SHOW_UI)
                return "Done."
            }
            "about" -> return Doors.about(this)
            "battery" -> return getSystemService(android.os.BatteryManager::class.java).let { "The battery is at ${it.getIntProperty(android.os.BatteryManager.BATTERY_PROPERTY_CAPACITY)} percent" + if (it.isCharging) ", and it is charging." else "." }
        }
        throw Problem("phone can only do: alarm, timer, flashlight on, flashlight off, volume, battery, about.")
    }

    private fun clock(i: Intent, label: String) {
        if (label.isNotEmpty()) i.putExtra(AlarmClock.EXTRA_MESSAGE, label)
        i.putExtra(AlarmClock.EXTRA_SKIP_UI, true).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        try { startActivity(i) } catch (e: android.content.ActivityNotFoundException) { throw Problem("No clock app here takes this. Open the clock app instead.") }
    }

    /** A page of the settings or a filled-in form. */
    fun open(i: Intent) {
        asked = false
        val before = rootInActiveWindow?.windowId
        try { startActivity(i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP)) } catch (e: android.content.ActivityNotFoundException) { throw Problem("No app on this phone opens this. Do it in the app itself.") }
        val end = SystemClock.uptimeMillis() + 3000
        while (SystemClock.uptimeMillis() < end && rootInActiveWindow?.windowId.let { it == null || it == before }) SystemClock.sleep(80)
        settle(600, 350)                                // an app that was open already first shows its old page for a moment
    }

    fun open(link: String) = startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(link)).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
}
