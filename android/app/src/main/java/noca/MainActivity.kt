package noca

import android.Manifest
import android.annotation.SuppressLint
import android.app.Activity
import android.app.AlertDialog
import android.content.ComponentName
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.RippleDrawable
import android.content.res.ColorStateList
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import android.text.InputType
import android.view.Gravity
import android.view.View
import android.view.WindowInsets
import android.view.inputmethod.EditorInfo
import android.widget.CheckBox
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import org.json.JSONArray
import org.json.JSONObject

/** The app itself: setting it up, telling it something in writing, and what it did lately. */
@SuppressLint("SetTextI18n")
class MainActivity : Activity() {
    private lateinit var store: Store
    private lateinit var page: LinearLayout
    private var where = "home"
    private val SAVES = Build.MANUFACTURER.lowercase() in setOf("xiaomi", "redmi", "poco")
    private val d get() = resources.displayMetrics.density
    private fun dp(n: Int) = (n * d).toInt()

    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        store = Store(this)
        page = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        val scroll = ScrollView(this).apply { setBackgroundColor(BLUE); isFillViewport = true; addView(page) }
        scroll.setOnApplyWindowInsetsListener { v, i ->
            if (Build.VERSION.SDK_INT >= 30) i.getInsets(WindowInsets.Type.systemBars() or WindowInsets.Type.ime() or WindowInsets.Type.displayCutout()).let { v.setPadding(it.left, it.top, it.right, it.bottom) }
            else @Suppress("DEPRECATION") v.setPadding(i.systemWindowInsetLeft, i.systemWindowInsetTop, i.systemWindowInsetRight, i.systemWindowInsetBottom)
            i
        }
        setContentView(scroll)
        if (b != null) where = b.getString("where", "home")
        if (Build.VERSION.SDK_INT >= 33) onBackInvokedDispatcher.registerOnBackInvokedCallback(0) { back() }
    }

    override fun onSaveInstanceState(b: Bundle) { super.onSaveInstanceState(b); b.putString("where", where) }
    override fun onNewIntent(i: Intent) { super.onNewIntent(i); intent = i }
    override fun onResume() {
        super.onResume()
        draw()
        if (System.currentTimeMillis() - (store.wanted.toLongOrNull() ?: 0) < 600_000 && packageManager.canRequestPackageInstalls()) { store.wanted = ""; Update.known(this)?.let { update(it) } }
        else Update.known(this)?.code.let { before ->   // drawn anew only if there is something new: a tap at that moment would be lost
            Thread {
                runCatching { Update.look(this) }
                if (Update.known(this)?.code != before) runOnUiThread { if (where == "home" && (currentFocus as? EditText)?.text.isNullOrEmpty()) draw() }
            }.start()
        }
    }

    // ---- a newer version ----
    private var told: TextView? = null
    private fun update(n: Update.New) {
        if (Agent.busy) { told?.text = "First let me finish what I am doing."; return }
        if (!packageManager.canRequestPackageInstalls()) {
            store.wanted = System.currentTimeMillis().toString()
            android.widget.Toast.makeText(this, "Allow noca-voice to update itself, then come back.", android.widget.Toast.LENGTH_LONG).show()
            return open(Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:$packageName")))
        }
        told?.text = "Updating. The app closes for a moment."
        Thread {
            try { Update.install(this, n) } catch (e: Exception) { Diary.add("the update failed: ${e.javaClass.simpleName}"); runOnUiThread {
                val why = (e as? Problem)?.message ?: "That did not work. Please check the internet."
                told?.text = why                        // that may be further down on the page, so say it on top of it, too
                android.widget.Toast.makeText(this, why, android.widget.Toast.LENGTH_LONG).show()
            } }
        }.start()
    }
    private fun LinearLayout.offer(): Boolean {
        val n = Update.known(this@MainActivity) ?: return false
        put(words("Version ${n.name} is here", 21f, true), 22)
        if (n.news.isNotEmpty()) put(words(n.news), 2)
        put(button("Update") { update(Update.known(this@MainActivity) ?: n) }, 12, false)
        told = words("", 17f, true)
        put(told!!, 8)
        return true
    }
    override fun onRequestPermissionsResult(n: Int, p: Array<String>, r: IntArray) { super.onRequestPermissionsResult(n, p, r); draw() }
    @SuppressLint("GestureBackNavigation") @Deprecated("Deprecated in Java") override fun onBackPressed() = back()      // up to Android 12; newer ones use the callback above
    private fun back() { if (where == "home") moveTaskToBack(true) else go("home") }
    private fun go(to: String) { where = to; draw(); (page.parent as ScrollView).scrollTo(0, 0) }

    // ---- building blocks ----
    private fun round(color: Int, r: Int, line: Int = 0) = GradientDrawable().apply { setColor(color); cornerRadius = r * d; if (line != 0) setStroke(dp(2), line) }
    private fun words(s: String, size: Float = 17f, bold: Boolean = false, color: Int = INK) = TextView(this).apply {
        text = s; textSize = size; setTextColor(color); setLineSpacing(0f, if (size > 25) 1f else 1.18f)
        if (bold) typeface = if (Build.VERSION.SDK_INT >= 28) Typeface.create(Typeface.DEFAULT, if (size > 25) 800 else 700, false) else Typeface.DEFAULT_BOLD
        if (size > 25) { letterSpacing = -.025f; if (Build.VERSION.SDK_INT >= 28) isAccessibilityHeading = true }
    }
    private fun button(s: String, strong: Boolean = true, act: () -> Unit) = words(s, 17f, true, if (strong) Color.WHITE else INK).apply {
        gravity = Gravity.CENTER
        minHeight = dp(52)
        setPadding(dp(24), dp(10), dp(24), dp(10))
        background = RippleDrawable(ColorStateList.valueOf(0x40888888), if (strong) round(INK, 26) else round(0, 26, INK), round(Color.WHITE, 26))
        isClickable = true; isFocusable = true
        accessibilityDelegate = object : View.AccessibilityDelegate() { override fun onInitializeAccessibilityNodeInfo(v: View, n: android.view.accessibility.AccessibilityNodeInfo) { super.onInitializeAccessibilityNodeInfo(v, n); n.className = "android.widget.Button" } }
        setOnClickListener { act() }
    }
    private fun field(hint: String, type: Int, first: String = "", ground: Int = 0xFFF3EEEC.toInt()) = EditText(this).apply {
        this.hint = hint; setText(first); textSize = 17f; setTextColor(INK); setHintTextColor(0xFF6B5A55.toInt()); inputType = type; typeface = Typeface.DEFAULT
        background = round(ground, 18); setPadding(dp(18), dp(14), dp(18), dp(14)); minHeight = dp(56)
    }
    private fun LinearLayout.put(v: View, top: Int = 0, wide: Boolean = true, weight: Float = 0f): View {
        addView(v, LinearLayout.LayoutParams(if (wide) -1 else -2, -2, weight).apply { topMargin = dp(top) })
        return v
    }
    private fun part(color: Int, fill: Boolean = false, build: LinearLayout.() -> Unit) = LinearLayout(this).apply {
        orientation = LinearLayout.VERTICAL
        setBackgroundColor(color)
        setPadding(dp(22), dp(24), dp(22), dp(28))
        build()
        page.addView(this, LinearLayout.LayoutParams(-1, -2, if (fill) 1f else 0f))
    }
    private fun open(link: String) = open(Intent(Intent.ACTION_VIEW, Uri.parse(link)))
    /** Not every phone has every page of the settings. */
    private fun open(i: Intent) = try { startActivity(i) } catch (e: Exception) { if (i.action != Intent.ACTION_VIEW) startActivity(Intent(Settings.ACTION_SETTINGS)) else Unit }

    // ---- what it still needs ----
    private val mayHear get() = checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED
    private val hasHands: Boolean
        get() = Hands.me != null || Settings.Secure.getString(contentResolver, Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES).orEmpty().split(':').any { ComponentName.unflattenFromString(it) == ComponentName(this, Hands::class.java) }

    private fun draw() {
        page.removeAllViews()
        when {
            where == "key" -> drawKey()
            where == "settings" -> drawSettings()
            where == "hide" -> drawHide()
            !store.ready || !hasHands -> drawSetup()
            else -> drawHome()
        }
    }

    private fun LinearLayout.top(title: String, back: Boolean = false, more: (() -> Unit)? = null) {
        val row = LinearLayout(this@MainActivity).apply { gravity = Gravity.CENTER_VERTICAL }
        if (back) row.addView(button("Back", false) { back() })
        else {
            row.addView(Wave(this@MainActivity, INK), LinearLayout.LayoutParams(dp(26), dp(26)))
            row.addView(words("noca-voice", 19f, true), LinearLayout.LayoutParams(0, -2, 1f).apply { marginStart = dp(10) })
            more?.let { row.addView(button("Settings", false, it)) }
        }
        put(row)
        put(words(title, 38f, true), 26)
    }

    // ---- setting it up ----
    private fun drawSetup() {
        part(BLUE) {
            top("Three steps, then talk to it.")
        }
        part(Color.WHITE, true) {
            step("Choose its brain", "It thinks with an AI of your choice. A free key from Google Gemini or OpenRouter is enough to start.", store.ready, store.brain?.name ?: "", "Choose") { go("key") }
            step("Let it hear you", "The microphone is used only after you tap its button, and the speech recognition of your phone turns it into text. You can also type instead.", mayHear, "Allowed", "Allow microphone") {
                if (!mayHear && getPreferences(0).getBoolean("asked", false) && !shouldShowRequestPermissionRationale(Manifest.permission.RECORD_AUDIO)) open(Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.parse("package:$packageName")))
                else { getPreferences(0).edit().putBoolean("asked", true).apply(); requestPermissions(arrayOf(Manifest.permission.RECORD_AUDIO), 1) }
            }
            step("Let it use the phone", "Switch on noca-voice in the accessibility settings. This is how it sees buttons and presses them.", hasHands, "On", "Switch on") { explain() }
            if (!hasHands && Build.VERSION.SDK_INT >= 33) {
                put(words("Does Android say \"Restricted setting\"?", 17f, true), 26)
                put(words("That happens with every app that is not from the Play Store. Open the app info, tap the three dots at the top right, and choose \"Allow restricted settings\". The three dots only appear after you tried to switch it on once."), 6)
                put(button("Open app info", false) { open(Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.parse("package:$packageName"))) }, 12, false)
            }
        }
    }

    private fun LinearLayout.step(title: String, about: String, done: Boolean, state: String, act: String, go: () -> Unit) {
        put(words(title, 21f, true), if (childCount == 0) 0 else 26)
        put(words(about), 4)
        if (done) put(words("\u2713 $state", 17f, true), 8) else put(button(act) { go() }, 12, false)
    }

    /** Said plainly before the switch, because it is a big one. */
    private fun explain() {
        AlertDialog.Builder(this).setTitle("What you allow here")
            .setMessage("noca-voice uses Android's accessibility service to do what you ask for: it reads the names and texts on your screen, and taps, types and scrolls for you.\n\n" +
                "\u2022 It does this only while it works on a command of yours.\n" +
                "\u2022 What is on the screen then goes to the AI you chose (${store.brain?.name ?: "not chosen yet"}), sometimes as a picture. Nobody else gets it, and there is no server of ours.\n" +
                "\u2022 Password and money apps are blocked, and password fields are never typed into.\n" +
                "\u2022 It can make mistakes. Watch it, and tap Stop if something looks wrong.\n\nIn the next list, choose noca-voice and switch it on.")
            .setPositiveButton("Agree and continue") { _, _ -> store.agreed = true; open(Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS)) }
            .setNegativeButton("Not now", null).show()
    }

    // ---- the AI ----
    private fun drawKey() {
        part(BLUE) {
            top("Choose its brain", true)
        }
        part(Color.WHITE, true) {
            var kind = store.kind.ifEmpty { "gemini" }
            val row = LinearLayout(this@MainActivity).apply { orientation = LinearLayout.VERTICAL }
            val form = LinearLayout(this@MainActivity).apply { orientation = LinearLayout.VERTICAL }
            fun show() {
                row.removeAllViews()
                for ((k, name) in Store.brains.map { it.kind to it.name } + ("own" to "Another address"))
                    row.put(button((if (k == kind) "\u2713 " else "") + name, k == kind) { kind = k; show() }, 8)
                form.removeAllViews()
                val b = Store.brains.firstOrNull { it.kind == kind }
                val same = kind == store.kind
                val address = field("Address, such as http://192.168.1.5:11434/v1", InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_URI, if (same) store.address else "")
                val model = field(if (b == null) "Name of the model, or several with commas" else "Model (empty: the best free ones)", InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS, if (same) store.model else "")
                val key = field(if (b == null) "Key, if it needs one" else "Paste your key here", InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_PASSWORD)
                if (kind == "gemini") form.put(words("Google says that it may use what is sent with a free key to improve its products, and that people may read it. So keep private things off the screen, or use a paid key. Free keys are for adults, and not for the EU, the UK or Switzerland."), 20)
                if (kind == "openrouter") form.put(words("One key for many AIs, also Claude. Without a model it uses the free ones. What is on your screen goes through OpenRouter to the company that runs the model."), 20)
                if (kind == "own") form.put(words("Any AI with an OpenAI-like address, also one on your own computer, such as Ollama. It must be able to use tools."), 20)
                if (b != null) form.put(button("Get a key", false) { open(b.page) }, 14, false) else form.put(address, 14)
                form.put(key, 14)
                form.put(model, 10)
                val told = words("", 17f, true)
                form.put(button("Test and save") {
                    val k = key.text.toString().trim().ifEmpty { if (same) store.key else "" }
                    val m = model.text.toString().trim()
                    val a = address.text.toString().trim()
                    if (b != null && k.isEmpty()) { told.text = "Paste the key first."; return@button }
                    if (b == null && (a.isEmpty() || m.isEmpty())) { told.text = "It needs the address and the model."; return@button }
                    told.text = "Testing..."
                    val use = b?.let { if (m.isEmpty()) it else it.copy(models = Store.several(m)) } ?: Store.Brain("own", "Your own AI", a, "", Store.several(m))
                    Thread {
                        val wrong = try { Ai(use, k).ask(JSONArray().put(JSONObject().put("role", "user").put("content", "Answer with one word: ready")), null); null } catch (e: Exception) { e.message ?: "It did not work." }
                        runOnUiThread {
                            if (wrong != null) told.text = wrong
                            else { store.kind = kind; store.address = a; store.model = m; store.key = k; go("home") }
                        }
                    }.start()
                }, 16)
                form.put(told, 12)
            }
            show()
            put(row)
            put(form)
        }
    }

    // ---- every day ----
    private fun drawHome() {
        val typing = intent.getBooleanExtra("type", false).also { intent.removeExtra("type") }
        part(BLUE) {
            top("What should I do?") { go("settings") }
            offer()
            if (!getSystemService(android.app.NotificationManager::class.java).areNotificationsEnabled()) {
                put(words("While it works, it shows what it is doing up with your notifications, and nothing covers your screen.", 17f), 22)
                put(button("Allow its notification", false) {
                    if (Build.VERSION.SDK_INT >= 33 && !getPreferences(0).getBoolean("asked2", false)) { getPreferences(0).edit().putBoolean("asked2", true).apply(); requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), 2) }
                    else open(Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS).putExtra(Settings.EXTRA_APP_PACKAGE, packageName))
                }, 10, false)
            }
            val f = field("For example: turn on the flashlight", InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_CAP_SENTENCES or InputType.TYPE_TEXT_FLAG_AUTO_CORRECT, ground = Color.WHITE)
            f.imeOptions = EditorInfo.IME_ACTION_SEND
            f.contentDescription = "Your command"
            fun send() { val t = f.text.toString().trim(); if (t.isNotEmpty()) start(t) }
            f.setOnEditorActionListener { _, _, _ -> send(); true }
            put(f, 20)
            val row = LinearLayout(this@MainActivity)
            row.addView(button("Do it") { send() })
            if (Speech.canHear(this@MainActivity)) row.addView(button("Speak", false) { Hands.me?.bubble?.listen() }, LinearLayout.LayoutParams(-2, -2).apply { marginStart = dp(10) })
            put(row, 14)
            if (typing) { f.requestFocus(); f.postDelayed({ getSystemService(android.view.inputmethod.InputMethodManager::class.java).showSoftInput(f, 0) }, 200) }
            if (Hands.me == null) put(words("Android has paused it. Switch noca-voice off and on again in the accessibility settings." + if (SAVES) " If it happens again: open the app info, allow Autostart, and set the battery saver to No restrictions. Phones of this brand switch apps off to save power." else "", 17f, true), 16)
        }
        part(Color.WHITE, true) {
            val past = store.past()
            if (past.isEmpty()) {
                put(words("You could say", 21f, true))
                for (s in listOf("Text Dad that I'll be late", "Turn on battery saver", "Set an alarm for 6:30 tomorrow", "Find a good biryani recipe and open it"))
                    put(button(s, false) { start(s) }, 10, false)
                put(words("The button at the edge of the screen works in every app. To call it by holding the power button, or the button of your earbuds, choose it as the assistant of your phone in the settings here."), 22)
            } else {
                put(words("Lately", 21f, true))
                for ((you, it) in past.take(12)) {
                    put(words(you, 17f, true), 18)
                    put(words(it), 2)
                }
            }
        }
    }

    private fun start(command: String) {
        val h = Hands.me ?: return draw()
        getSystemService(android.view.inputmethod.InputMethodManager::class.java).hideSoftInputFromWindow(page.windowToken, 0)
        h.bubble.run(command)
    }

    private fun drawSettings() {
        part(BLUE) { top("Settings", true) }
        part(Color.WHITE, true) {
            put(words("Its name", 21f, true))
            val f = field("Jarvis", InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_CAP_WORDS, store.name)
            f.setOnFocusChangeListener { _, on -> if (!on) store.name = f.text.toString().trim().ifEmpty { "Jarvis" } }
            put(f, 8)
            put(CheckBox(this@MainActivity).apply { text = "Speak its answers"; textSize = 17f; setTextColor(INK); isChecked = store.speaks; minHeight = dp(52); setOnCheckedChangeListener { _, on -> store.speaks = on } }, 12)
            put(words("How it hears you", 21f, true), 22)
            val ways = LinearLayout(this@MainActivity).apply { orientation = LinearLayout.VERTICAL }
            fun show() {
                ways.removeAllViews()
                for ((k, title, about) in listOf(
                    Triple("phone", "The phone", "Your voice becomes text on the phone, or by the speech service of the phone."),
                    Triple("mixed", "The phone, Hindi and English mixed", "For people who switch between the two. Android 14 or newer."),
                    Triple("ai", "Your AI listens", "Best with mixed languages and names. The recording of each command then goes to ${store.brain?.name ?: "the AI you chose"}. With a free key, the company may keep it."))) {
                    ways.put(button((if (store.hears == k) "\u2713 " else "") + title, store.hears == k) { store.hears = k; show() }, 10)
                    if (store.hears == k) ways.put(words(about), 6)
                }
            }
            show()
            put(ways, 2)
            put(words("Its brain", 21f, true), 22)
            put(words(store.brain?.name ?: "Not chosen"), 2)
            put(button("Change", false) { go("key") }, 10, false)
            put(words("Call it with a button", 21f, true), 26)
            put(words("Choose noca-voice as your phone's digital assistant. Then hold the power or home button, or the button of your earbuds, and speak."), 2)
            put(button("Choose the assistant", false) { open(Intent(Settings.ACTION_VOICE_INPUT_SETTINGS)) }, 10, false)
            put(words("Apps it must not look into", 21f, true), 26)
            put(words("Password and money apps are always hidden from it." + if (store.hidden.isEmpty()) "" else " You hid ${store.hidden.size} more."), 2)
            put(button("Choose apps", false) { go("hide") }, 10, false)
            put(words("What it did", 21f, true), 26)
            put(words("The last 30 commands are kept on this phone only."), 2)
            put(button("Forget them", false) { store.forget(); go("home") }, 10, false)
            put(words("Something does not work?", 21f, true), 26)
            put(words("Share a report with whoever helps you. It says what happened and when, but nothing that you said or typed, and nothing from your screen."), 2)
            put(button("Share a report", false) {
                startActivity(Intent.createChooser(Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_SUBJECT, "noca-voice report")
                    .putExtra(Intent.EXTRA_TEXT, Diary.report(packageManager.getPackageInfo(packageName, 0).versionName)), null))
            }, 10, false)
            put(words("Version ${packageManager.getPackageInfo(packageName, 0).versionName}. Free and open source, MIT licence.", 15f), 30)
            if (!offer()) {
                val said = words("", 17f, true)
                put(button("Look for an update", false) {
                    said.text = "Looking"
                    Thread {
                        val n = runCatching { Update.look(this@MainActivity, true) }
                        runOnUiThread { if (n.getOrNull() != null) draw() else said.text = if (n.isSuccess) "This is the newest version." else "I can't reach the website. Please check the internet." }
                    }.start()
                }, 10, false)
                put(said, 8)
            }
            put(button("Open the project", false) { open("https://github.com/rishu-tgbmrk11-boop/noca-voice") }, 10, false)
        }
    }

    private fun drawHide() {
        part(BLUE) { top("Apps it must not look into", true) }
        part(Color.WHITE, true) {
            for (r in packageManager.queryIntentActivities(Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER), 0).map { it.loadLabel(packageManager).toString() to it.activityInfo.packageName }.distinctBy { it.second }.sortedBy { it.first.lowercase() }) {
                if (r.second == packageName) continue
                val always = Gate.blocked(r.second, r.first, emptySet()) != null
                put(CheckBox(this@MainActivity).apply {
                    text = r.first + if (always) " (always hidden)" else ""
                    textSize = 17f; setTextColor(INK); minHeight = dp(50)
                    isChecked = always || r.second in store.hidden; isEnabled = !always
                    setOnCheckedChangeListener { _, on -> store.hidden = if (on) store.hidden + r.second else store.hidden - r.second }
                })
            }
        }
    }
}

/** Opened by holding the power or home button, or the button of earbuds: starts listening above whatever is open. */
class AskActivity : Activity() {
    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        val h = Hands.me
        if (h == null) startActivity(Intent(this, MainActivity::class.java)) else h.main.postDelayed({ h.bubble.listen() }, 250)
        finish()
    }
}
