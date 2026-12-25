package noca

import android.content.Context
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.util.Base64
import org.json.JSONObject
import java.io.ByteArrayOutputStream
import java.io.IOException
import java.io.InputStream
import java.math.BigInteger
import java.net.HttpURLConnection
import java.net.Inet4Address
import java.net.InetAddress
import java.net.NetworkInterface
import java.net.ServerSocket
import java.net.Socket
import java.net.URL
import java.nio.ByteBuffer
import java.security.AlgorithmParameters
import java.security.GeneralSecurityException
import java.security.KeyFactory
import java.security.KeyPairGenerator
import java.security.MessageDigest
import java.security.SecureRandom
import java.security.interfaces.ECPublicKey
import java.security.spec.ECGenParameterSpec
import java.security.spec.ECParameterSpec
import java.security.spec.ECPoint
import java.security.spec.ECPublicKeySpec
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.CountDownLatch
import java.util.concurrent.LinkedBlockingQueue
import java.util.concurrent.SynchronousQueue
import java.util.concurrent.TimeUnit
import javax.crypto.Cipher
import javax.crypto.KeyAgreement
import javax.crypto.Mac
import javax.crypto.spec.GCMParameterSpec
import javax.crypto.spec.SecretKeySpec

/** The user's own laptop, from this phone and from anywhere. The other half is remote.py.
 *  Both only call out to a relay and leave messages there that nobody else can open: locked with AES-256-GCM, numbered and dated.
 *  In the same Wi-Fi the laptop calls this phone directly, which is much faster: see Door. And while the user speaks, the words go there one by one: see Live. */
object Far {
    private const val RELAY = "https://ntfy.sh"
    private const val SILENT = "Your laptop does not answer. Is it switched on, awake and on the internet, and is Jarvis running there?"

    class Link(val name: String, val relay: String, val up: String, val upKey: ByteArray, val down: String, val downKey: ByteArray)

    // ---- locking ----
    private const val FLAGS = Base64.URL_SAFE or Base64.NO_PADDING or Base64.NO_WRAP
    private fun b64(b: ByteArray): String = Base64.encodeToString(b, FLAGS)
    private fun unb64(s: String): ByteArray = Base64.decode(s, FLAGS)
    private fun mac(key: ByteArray, data: ByteArray) = Mac.getInstance("HmacSHA256").run { init(SecretKeySpec(key, "HmacSHA256")); doFinal(data) }
    /** HKDF-SHA256, for up to 32 bytes. */
    private fun grow(secret: ByteArray, salt: ByteArray, name: String, size: Int = 32) = mac(mac(salt, secret), "noca-voice $name".toByteArray() + 1).copyOf(size)
    private fun seal(key: ByteArray, way: String, data: ByteArray): ByteArray {
        val nonce = ByteArray(12).also { SecureRandom().nextBytes(it) }
        return nonce + Cipher.getInstance("AES/GCM/NoPadding").run { init(Cipher.ENCRYPT_MODE, SecretKeySpec(key, "AES"), GCMParameterSpec(128, nonce)); updateAAD(way.toByteArray()); doFinal(data) }
    }
    private fun unseal(key: ByteArray, way: String, data: ByteArray): ByteArray = Cipher.getInstance("AES/GCM/NoPadding").run {
        init(Cipher.DECRYPT_MODE, SecretKeySpec(key, "AES"), GCMParameterSpec(128, data, 0, 12)); updateAAD(way.toByteArray()); doFinal(data, 12, data.size - 12)
    }
    private fun lines(secret: ByteArray, salt: ByteArray, name: String, relay: String): Link {
        fun topic(way: String) = "nv" + grow(secret, salt, "$way topic", 15).joinToString("") { "%02x".format(it) }
        return Link(name, relay, topic("up"), grow(secret, salt, "up key"), topic("down"), grow(secret, salt, "down key"))
    }

    // ---- the relay ----
    private fun open(address: String): HttpURLConnection {
        val u = URL(address)
        if (u.protocol != "https" && !near(u.host)) throw Problem("The relay needs an https address.")
        return (u.openConnection() as HttpURLConnection).apply { connectTimeout = 8_000; readTimeout = 15_000; instanceFollowRedirects = false }
    }

    private fun leave(relay: String, topic: String, text: String, keep: Boolean, again: Boolean = true) {
        val c = open("$relay/$topic")
        val code = try {
            c.requestMethod = "POST"
            c.doOutput = true
            c.setRequestProperty("Content-Type", "text/plain")
            c.setRequestProperty("Firebase", "no")
            if (!keep) c.setRequestProperty("Cache", "no")
            c.outputStream.use { it.write(text.toByteArray()) }
            // Read to its end, the line stays open: the next message then needs a quarter of a second instead of a whole one.
            c.responseCode.also { (if (it < 400) c.inputStream else c.errorStream)?.use { s -> s.readBytes() } }
        } catch (e: IOException) {
            c.disconnect()
            if (again) return leave(relay, topic, text, keep, false)        // maybe only the line had rested for too long. The laptop does nothing twice
            throw Problem("This phone has no internet right now.")
        }
        if (code == 429) throw Problem("The relay between phone and laptop takes no more messages for now: its limit is used up.")
        if (code >= 300) throw Problem("The relay between phone and laptop does not work right now.")
    }

    /** Reads what comes in, and connects again whenever that breaks off. */
    private class Reader(val relay: String, val topic: String, var since: String, val got: (JSONObject) -> Unit) : Thread("far") {
        val there = CountDownLatch(1)
        @Volatile private var over = false
        @Volatile private var c: HttpURLConnection? = null

        override fun run() {
            var pause = 500L
            while (!over) {
                try {
                    val c = Far.open("$relay/$topic/json?since=$since").also { this.c = it }
                    c.readTimeout = 60_000
                    c.inputStream.bufferedReader().use { r ->
                        while (!over) {
                            val m = JSONObject(r.readLine() ?: break)
                            there.countDown()
                            pause = 500
                            if (m.optString("event") == "message") { since = m.getString("id"); if (!over) got(m) }
                        }
                    }
                } catch (e: Exception) { if (!over) android.util.Log.d("noca", "far: ${e.javaClass.simpleName}") }
                c?.disconnect()
                if (!over) SystemClock.sleep(pause)
                pause = minOf(15_000, pause * 2)
            }
        }

        fun close() { over = true; Thread { c?.disconnect() }.start() }
    }

    // ---- the straight line ----
    private val HOME = Regex("(wlan|swlan|ap|softap|eth|usb|rndis|ncm|bt-pan).*")      // not the mobile network
    private fun home(store: Store): List<InetAddress> = (if (store.testing) listOf(InetAddress.getByAddress(byteArrayOf(127, 0, 0, 1))) else emptyList()) + runCatching {
        NetworkInterface.getNetworkInterfaces().toList().filter { it.isUp && HOME.matches(it.name) }.flatMap { it.inetAddresses.toList() }.filter { it is Inet4Address && it.isSiteLocalAddress }
    }.getOrDefault(emptyList()).take(3)

    /** In the same Wi-Fi, the laptop calls this phone, at the address that it was told, locked, through the relay. It is open only while the link is used.
     *  Whoever else knocks gets nowhere: the first message must be a new one, locked with the keys of the link, or the line is closed. */
    private class Door(val store: Store, val l: Link, val addresses: List<InetAddress>) {
        private val doors = addresses.mapNotNull { runCatching { ServerSocket(0, 3, it) }.getOrNull() }
        val at = doors.map { "${it.inetAddress.hostAddress}:${it.localPort}" }
        private val knocking = java.util.concurrent.atomic.AtomicInteger()
        @Volatile var line: Socket? = null
            private set

        init { for (d in doors) Thread { runCatching { while (true) { val s = d.accept(); if (knocking.incrementAndGet() > 4) { knocking.decrementAndGet(); s.close() } else Thread { serve(s) }.start() } } }.apply { isDaemon = true }.start() }

        private fun read(i: InputStream, most: Int): String? {
            val b = ByteArrayOutputStream()
            while (true) {
                val c = i.read()
                if (c < 0 || b.size() > most) return null
                if (c == 10) return b.toString("US-ASCII")
                b.write(c)
            }
        }

        private fun serve(s: Socket) {
            var known = false
            try {
                s.tcpNoDelay = true
                s.soTimeout = 4000
                val i = s.getInputStream().buffered()
                while (true) {
                    val (n, new) = near(store, l, read(i, if (known) 8_000_000 else 8_000) ?: break) ?: if (known) continue else break
                    if (!known) {
                        if (!new) break                 // somebody recorded it
                        known = true
                        knocking.decrementAndGet()
                        s.soTimeout = 0
                        line?.close()
                        line = s
                        Diary.add("the laptop is in the same Wi-Fi")
                    }
                    write(s, "+" + b64(seal(l.upKey, "got", "$n".toByteArray())))
                }
            } catch (e: Exception) { } finally {
                if (!known) knocking.decrementAndGet()
                if (line === s) line = null
                runCatching { s.close() }
            }
        }

        @Synchronized private fun write(s: Socket, text: String) = s.getOutputStream().run { write((text + "\n").toByteArray()); flush() }

        /** False if there is no such line, or it broke. */
        fun give(text: String): Boolean {
            val s = line ?: return false
            return try { write(s, text); true } catch (e: IOException) { drop(); false }
        }

        fun drop() { line?.let { s -> line = null; Thread { runCatching { s.close() } }.start() } }
        fun close() { drop(); for (d in doors) runCatching { d.close() } }
    }

    // ---- linking ----
    /** What the code on the laptop says: a secret, and the relay if it is not the usual one. */
    private fun parts(code: String): Pair<ByteArray, String> {
        val p = code.substringAfter('#').trim().split('.')
        try {
            val secret = unb64(p[0])
            if (secret.size == 16 && p.size <= 2) return secret to (if (p.size == 2) String(unb64(p[1])).let { if ("://" in it) it else "https://$it" } else RELAY)
        } catch (e: IllegalArgumentException) { }
        throw Problem("That is not a code of noca-voice. Show a new one on the laptop.")
    }

    private fun bytes(n: BigInteger) = n.toByteArray().let { b -> if (b.size > 32) b.copyOfRange(b.size - 32, b.size) else ByteArray(32 - b.size) + b }

    /** Blocks until the user has confirmed on the laptop. digits: to compare with those on the laptop. */
    fun pair(store: Store, code: String, digits: (String) -> Unit): Link {
        val (secret, relay) = parts(code)
        val two = lines(secret, "link".toByteArray(), "", relay)
        val mine = KeyPairGenerator.getInstance("EC").apply { initialize(ECGenParameterSpec("secp256r1")) }.generateKeyPair()
        val pub = (mine.public as ECPublicKey).w.let { byteArrayOf(4) + bytes(it.affineX) + bytes(it.affineY) }
        val box = LinkedBlockingQueue<JSONObject>()
        val reader = Reader(relay, two.down, "5m") { m -> runCatching { box.put(JSONObject(String(unseal(two.downKey, "link down", unb64(m.getString("message")))))) } }.apply { start() }
        try {
            val name = listOf(Build.MANUFACTURER, Build.MODEL).joinToString(" ").trim().ifEmpty { "Android phone" }
            leave(relay, two.up, b64(seal(two.upKey, "link up", JSONObject().put("pub", b64(pub)).put("name", name).toString().toByteArray())), true)
            val theirs = unb64((box.poll(40, TimeUnit.SECONDS) ?: throw Problem("The laptop does not answer. Is the code still open there? Otherwise show a new one.")).optString("pub"))
            if (theirs.size != 65) throw Problem("It was not confirmed on the laptop.")
            val curve = AlgorithmParameters.getInstance("EC").apply { init(ECGenParameterSpec("secp256r1")) }.getParameterSpec(ECParameterSpec::class.java)
            val point = ECPoint(BigInteger(1, theirs.copyOfRange(1, 33)), BigInteger(1, theirs.copyOfRange(33, 65)))
            val shared = KeyAgreement.getInstance("ECDH").run { init(mine.private); doPhase(KeyFactory.getInstance("EC").generatePublic(ECPublicKeySpec(point, curve)), true); generateSecret() } + secret
            val salt = MessageDigest.getInstance("SHA-256").digest(theirs + pub)
            val n = BigInteger(1, grow(shared, salt, "digits", 8)).mod(BigInteger.valueOf(1_000_000)).toInt()
            digits("%03d %03d".format(n / 1000, n % 1000))
            val end = box.poll(300, TimeUnit.SECONDS)
            if (end?.optBoolean("ok") != true) throw Problem("It was not confirmed on the laptop.")
            val l = lines(shared, salt, end.optString("name").ifEmpty { "Laptop" }, relay)
            store.farCount = "0"; store.farSeen = "0"; store.farSince = ""
            synchronized(seen) { seen.clear(); before = 0 }
            store.far = JSONObject().put("name", l.name).put("relay", relay).put("up", l.up).put("upKey", b64(l.upKey)).put("down", l.down).put("downKey", b64(l.downKey)).toString()
            Diary.add("linked with a laptop")
            return l
        } catch (e: GeneralSecurityException) { throw Problem("Linking did not work. Show a new code on the laptop.") } finally { reader.close() }
    }

    fun link(store: Store): Link? = store.far.takeIf { it.isNotEmpty() }?.let { JSONObject(it).run { Link(getString("name"), getString("relay"), getString("up"), unb64(getString("upKey")), getString("down"), unb64(getString("downKey"))) } }

    fun forget(store: Store) {
        val l = link(store) ?: return
        val last = envelope(store, l, "bye", null).second
        store.far = ""
        synchronized(this) { reader?.close(); reader = null; door?.close(); door = null }
        talk.clear()
        picture = null
        Thread { runCatching { leave(l.relay, l.up, last, false) } }.start()
    }

    // ---- messages ----
    private val boxes = ConcurrentHashMap<Int, LinkedBlockingQueue<JSONObject>>()      // who waits for the answer to which message
    private var reader: Reader? = null
    @Volatile private var door: Door? = null
    private var users = 0
    private val seen = HashSet<Int>()                   // the numbers of the laptop's messages since this app was started, and the last one before that
    private var before = -1

    @Synchronized private fun envelope(store: Store, l: Link, what: String, more: JSONObject?): Pair<Int, String> {
        val n = (store.farCount.toIntOrNull() ?: 0) + 1
        store.farCount = "$n"
        store.keep()
        val d = (more ?: JSONObject()).put("n", n).put("t", System.currentTimeMillis()).put("do", what)
        return n to b64(seal(l.upKey, "up", d.toString().toByteArray()))
    }

    private fun picture(l: Link, data: ByteArray): JSONObject {
        val open = ByteBuffer.wrap(unseal(l.downKey, "picture", data))
        val head = ByteArray(open.int).also { open.get(it) }
        return JSONObject(String(head)).put("jpg", ByteArray(open.remaining()).also { open.get(it) })
    }

    /** A message on the straight line: its number, and whether it is new. Null if it is not from the laptop. */
    private fun near(store: Store, l: Link, text: String): Pair<Int, Boolean>? {
        fun words() = JSONObject(String(unseal(l.downKey, "down", unb64(text))))
        val d = try { if (text.startsWith("P")) try { picture(l, unb64(text.substring(1))) } catch (e: Exception) { words() } else words() } catch (e: Exception) { return null }
        return d.optInt("m") to take(store, d, null)
    }

    /** A message from the relay. */
    private fun got(store: Store, l: Link, m: JSONObject) {
        val d = try {
            val file = m.optJSONObject("attachment")
            if (file == null) JSONObject(String(unseal(l.downKey, "down", unb64(m.getString("message")))))
            else {
                val from = file.getString("url")
                if (!from.startsWith(l.relay + "/") || file.optLong("size") > 5_000_000) return
                val data = open(from).run { try { readTimeout = 30_000; inputStream.use { it.readBytes() } } finally { disconnect() } }
                picture(l, data)
            }
        } catch (e: Exception) { return }               // not from the laptop, or broken
        take(store, d, m.getString("id"))
    }

    /** False if it was here before. On two ways at once, a message may overtake another one. */
    private fun take(store: Store, d: JSONObject, id: String?): Boolean {
        val count = d.optInt("m")
        synchronized(seen) {
            if (before < 0) before = store.farSeen.toIntOrNull() ?: 0
            if (count <= before || !seen.add(count)) return false
            if (count > (store.farSeen.toIntOrNull() ?: 0)) store.farSeen = "$count"
            if (id != null) store.farSince = id
        }
        if (d.optBoolean("bye")) { store.far = ""; for (b in boxes.values) b.put(d); return true }
        val box = boxes[d.optInt("of", d.optInt("re", -1))]
        if (box != null) box.put(d)
        else if (d.optBoolean("done")) say(false, d.optString("say"))       // came while this app was closed
        return true
    }

    private var idle = 0L
    private const val STAYS = 60_000L                   // the line stays open for the next command, so that it goes out at once

    private fun rest() {
        Thread {
            SystemClock.sleep(STAYS + 200)
            synchronized(this) { if (users == 0 && changed == null && SystemClock.uptimeMillis() - idle >= STAYS) { reader?.close(); reader = null; door?.close(); door = null } }
        }.apply { isDaemon = true }.start()
    }

    /** The page "My laptop" is not seen any more. */
    fun hide() { if (changed != null) { changed = null; synchronized(this) { idle = SystemClock.uptimeMillis() }; rest() } }

    /** Open the line while the user is still speaking. Nothing is sent. */
    fun warm(store: Store) { runCatching { connected(store) { } } }

    /** Where the laptop can reach this phone directly, as long as it has not done so. */
    private fun JSONObject.where() = apply { door?.let { if (it.line == null && it.at.isNotEmpty()) put("at", org.json.JSONArray(it.at)) } }

    /** With an open line to the laptop, which several may use at once. */
    private fun <T> connected(store: Store, act: (Link) -> T): T {
        val l = link(store) ?: throw Problem("No laptop is linked. Open the app and tap My laptop.")
        val r = synchronized(this) {
            users++
            val here = home(store)
            if (door?.line == null && door?.addresses != here) { door?.close(); door = Door(store, l, here) }      // it is new, or the phone is in another Wi-Fi now
            reader ?: Reader(l.relay, l.down, store.farSince.ifEmpty { "1m" }) { got(store, l, it) }.also { reader = it; it.start() }
        }
        try {
            if (door?.line == null && !r.there.await(15, TimeUnit.SECONDS)) throw Problem("This phone does not reach the relay. Is it on the internet?")
            return act(l)
        } finally { synchronized(this) { users--; idle = SystemClock.uptimeMillis() }; rest() }
    }

    /** Sends it until the laptop says that it has it. Its box then gets everything that belongs to it. */
    private fun send(store: Store, l: Link, what: String, more: JSONObject? = null): Pair<Int, LinkedBlockingQueue<JSONObject>> {
        val (n, text) = envelope(store, l, what, (more ?: JSONObject()).where())
        val box = LinkedBlockingQueue<JSONObject>()
        boxes[n] = box
        var straight = true
        repeat(4) {
            straight = straight && door?.give(text) == true
            if (!straight) leave(l.relay, l.up, text, false)
            val d = box.poll(if (straight) 1500 else 6000, TimeUnit.MILLISECONDS)
            if (d == null) { if (straight) door?.drop(); straight = false; return@repeat }
            if (d.has("late")) { boxes.remove(n); throw Problem("The laptop says that this took too long on the way. Are the clocks of phone and laptop right?") }
            if (d.optBoolean("bye")) { boxes.remove(n); throw Problem("The laptop has ended the link.") }
            if (!d.has("re")) box.put(d) else if (what == "hello") box.put(d)
            return n to box
        }
        boxes.remove(n)
        throw Problem(SILENT)
    }

    // ---- while the user is still speaking ----
    /** A command while it is being spoken. The laptop hears the words as they come: it gets ready at the first one, opens what is clear, and lets its AI think.
     *  What matters waits there for the last word, which comes with run(). Through the relay only a few of them are sent, because it counts. */
    private class Live(val store: Store, val after: Int, val step: (String) -> Unit) {
        val box = LinkedBlockingQueue<JSONObject>()
        @Volatile var n = 0
        @Volatile private var over = false
        @Volatile private var sent = false
        @Volatile var whole = false                     // all of it was said, and run() takes it over
        private val lock = Object()
        private var words = ""
        private var at = 0L
        private val began = SystemClock.uptimeMillis()

        init { Thread { try { connected(store) { work(it) } } catch (e: Exception) { } }.apply { isDaemon = true }.start() }

        fun hear(now: String) = synchronized(lock) { if (now != words) { words = now; at = SystemClock.uptimeMillis(); lock.notifyAll() } }
        fun end() = synchronized(lock) { over = true; lock.notifyAll() }

        private fun post(l: Link, text: String) { if (door?.give(text) != true) leave(l.relay, l.up, text, false) }

        private fun work(l: Link) {
            val (id, text) = envelope(store, l, "ears", JSONObject().where())
            boxes[id] = box
            n = id
            post(l, text)
            var told = ""
            var paused = ""
            var pauses = 0
            var first = false
            while (true) {
                val now: String
                val still: Boolean
                synchronized(lock) {
                    if (!over) lock.wait(if (words == told && words == paused) 200 else 40)
                    if (over) return
                    now = words
                    still = SystemClock.uptimeMillis() - at >= STILL
                }
                if (SystemClock.uptimeMillis() - maxOf(at, began) > 20_000) { if (live === this) live = null; return cancel() }        // nobody listens any more
                box.removeAll { d -> d.has("step").also { if (it) step(d.getString("step")) } }
                if (now.isEmpty()) continue
                val straight = door?.line != null
                val pause = still && now != paused && !Speech.GOES_ON.matches(now) && !Speech.HALF.matches(now) && (straight || pauses < 3)
                if (!pause && (now == told || !straight && (first || !BEGUN.containsMatchIn(now)))) continue
                if (pause) { paused = now; pauses++ } else first = true
                told = now
                sent = true
                post(l, envelope(store, l, "hear", JSONObject().put("id", id).put("after", after).put("text", now.take(1500)).put("still", pause)).second)
            }
        }

        /** The user thought better of it, or nothing was understood in the end. */
        fun cancel() {
            end()
            boxes.remove(n)
            if (sent) Thread { runCatching { connected(store) { l -> post(l, envelope(store, l, "quiet", JSONObject().put("id", n)).second) } } }.start()
        }
    }

    private const val STILL = 330L                      // so long without a new word, and the sentence may be over: the laptop begins
    private val BEGUN = Regex("^(?:please )?(?:open|start|launch) .+ (?:and|then|aur|phir)\\b", RegexOption.IGNORE_CASE)       // what to open is clear, and more follows
    /** The ears of the phone are open for the laptop. There may be pauses between several commands: after is the last one, which the next may belong to. */
    private class Mic(val store: Store, val step: (String) -> Unit) { @Volatile var after = 0 }
    @Volatile private var mic: Mic? = null
    @Volatile private var live: Live? = null
    @Volatile private var running = false
    val hearing get() = mic != null

    /** The user begins to speak to the laptop. step: gets what it does meanwhile. */
    fun listen(store: Store, step: (String) -> Unit) { unheard(); if (store.far.isNotEmpty()) { mic = Mic(store, step); begin() } }
    private fun begin() { val m = mic ?: return; if (live == null && !running && doing.isEmpty()) live = Live(m.store, m.after, m.step) }
    fun hear(words: String) { if (words.any { it.isLetterOrDigit() }) { begin(); live?.hear(words.trim()) } }
    /** These words were all, and are carried out now. */
    fun whole() { live?.let { it.whole = true; it.end() } }
    fun closed() { mic = null }
    fun unheard() { if (live?.whole == false) { live?.cancel(); live = null }; mic = null }

    @Volatile private var stopAt = 0L

    /** Give the laptop a command and wait until it is done. Returns what it says. Not on the main thread. */
    fun run(store: Store, command: String, watch: Agent.Watcher): String { running = true; try { return carryOut(store, command, watch) } finally { running = false } }

    private fun carryOut(store: Store, command: String, watch: Agent.Watcher): String = connected(store) { l ->
        stopAt = 0
        val here = mic
        val begun = live?.also { live = null; it.end() }?.takeIf { it.n > 0 }
        if (begun == null) watch.step("Calling your laptop")
        val (own, first) = send(store, l, "say", JSONObject().put("text", command.take(1500)).put("after", here?.after ?: 0).apply { if (begun != null) put("id", begun.n) })
        if (begun != null) { boxes[own] = begun.box; first.drainTo(begun.box) }      // a laptop with an older version answers to this number
        val n = begun?.n ?: own
        val box = begun?.box ?: first
        here?.after = n
        if (box.none { it.has("step") }) watch.step("Your laptop is on it")
        var heard = SystemClock.uptimeMillis()
        try {
            while (true) {
                val d = box.poll(1, TimeUnit.SECONDS)
                if (d == null) {
                    if (stopAt == -1L) { stopAt = SystemClock.uptimeMillis(); send(store, l, "stop").let { boxes.remove(it.first) } }
                    if (stopAt > 0 && SystemClock.uptimeMillis() - stopAt > 12_000) return@connected "Stopped."
                    if (SystemClock.uptimeMillis() - heard > 180_000) {         // long tasks are silent for a while. Is it still there?
                        send(store, l, "hello").let { boxes.remove(it.first) }
                        heard = SystemClock.uptimeMillis()
                    }
                    continue
                }
                heard = SystemClock.uptimeMillis()
                when {
                    d.optBoolean("bye") -> return@connected "The laptop has ended the link."
                    d.has("ask") -> {
                        val yes = watch.ask(d.getString("ask"))
                        val gone = box.any { it.optString("asked") == d.getString("q") }      // answered at the laptop, or too late
                        if (!gone) send(store, l, if (yes) "yes" else "no", JSONObject().put("q", d.getString("q"))).let { boxes.remove(it.first) }
                    }
                    d.has("step") -> watch.step(d.getString("step"))
                    d.has("part") -> watch.part(d.getString("part"))
                    d.optBoolean("done") -> return@connected d.optString("say").ifEmpty { "Done." }
                    d.optBoolean("added") -> return@connected "Okay."
                }
            }
            @Suppress("UNREACHABLE_CODE") ""
        } finally { boxes.remove(n); boxes.remove(own) }
    }

    fun stop() { if (stopAt == 0L) stopAt = -1 }

    /** What is on the laptop's screen, as a JPEG. */
    fun look(store: Store): ByteArray = connected(store) { l ->
        val (n, box) = send(store, l, "look")
        try {
            val d = box.poll(45, TimeUnit.SECONDS) ?: throw Problem("The picture did not arrive.")
            d.opt("jpg") as? ByteArray ?: throw Problem(d.optString("say").ifEmpty { "The laptop sent no picture." })
        } finally { boxes.remove(n) }
    }

    /** Is it there? Also fetches what it said while the app was closed. */
    fun hello(store: Store): String = connected(store) { l ->
        val (n, box) = send(store, l, "hello")
        boxes.remove(n)
        val d = box.poll()
        when {
            d?.optString("state") == "working" -> "It is on, and busy."
            d?.optBoolean("hears") == false -> "It is on. To let it begin while you speak, run the install line on the laptop once more."      // an older version
            else -> "It is on."
        }
    }

    private val PLACE = "(?:my|the) (?:laptop|computer|pc)"
    private val FIRST = Regex("^(?:please )?(?:on|in|from|tell|ask) $PLACE(?: to)?[,:]? +(.+)", RegexOption.IGNORE_CASE)
    private val LAST = Regex("(.+?),? (?:on|in|from) $PLACE[.!?]?$", RegexOption.IGNORE_CASE)
    private val WITHIN = Regex("\\b(?:on|from) my (?:laptop|computer|pc)\\b", RegexOption.IGNORE_CASE)

    /** "On my laptop, open YouTube": what the laptop should do, or null if this is for the phone. */
    fun meant(store: Store, command: String): String? = if (store.far.isEmpty()) null else meant(command)

    fun meant(command: String): String? {
        val c = command.trim()
        return (FIRST.matchEntire(c) ?: LAST.matchEntire(c))?.groupValues?.get(1)?.trim() ?: c.takeIf { WITHIN.containsMatchIn(it) }
    }

    // ---- what the page "My laptop" shows. Lives longer than the page, so that nothing is lost when the phone is turned ----
    val talk = ArrayList<Pair<Boolean, String>>()       // true: the user
    var doing = ""
    var saying = ""                                     // its answer, while it is still being written
    var question: String? = null
    var picture: android.graphics.Bitmap? = null
    var state = ""
    var changed: (() -> Unit)? = null                   // the page, while it can be seen
    private val main = Handler(Looper.getMainLooper())
    private val answers = SynchronousQueue<Boolean>()

    private fun show(set: () -> Unit) = main.post { set(); changed?.invoke() }
    private fun say(mine: Boolean, text: String) { show { talk.add(mine to text); while (talk.size > 40) talk.removeAt(0) } }
    fun answer(yes: Boolean) { answers.offer(yes) }

    /** A command from the page. */
    fun start(c: Context, store: Store, command: String) {
        val status = Status(c.applicationContext)
        val began = System.currentTimeMillis()
        say(true, command)
        if (doing.isNotEmpty()) { Thread { val r = try { more(store, command) } catch (e: Problem) { e.message!! }; if (r.isNotEmpty()) say(false, r) }.start(); return }
        doing = "Calling your laptop"
        val watch = object : Agent.Watcher {
            override fun step(text: String) { show { doing = text }; status.working(command, text, began) }
            override fun part(text: String) { show { saying = text } }
            override fun ask(question: String): Boolean {
                show { Far.question = question }
                main.post { if (changed == null) status.question(question) }
                return try { answers.poll(140, TimeUnit.SECONDS) ?: false } finally { show { Far.question = null }; status.answered() }
            }
        }
        Thread {
            val reply = try { run(store, command, watch) } catch (e: Problem) { e.message!! } catch (e: Exception) { Diary.add("far: ${e.javaClass.simpleName}"); "Something went wrong here." }
            store.add("On my laptop: $command", reply)
            show { doing = ""; saying = "" }
            say(false, reply)
            main.post { if (changed == null) status.done(command, reply) else status.clear() }
        }.start()
    }

    /** Something said while it works. Returns what the laptop says to that, mostly nothing. */
    fun more(store: Store, text: String): String = connected(store) { l ->
        val (n, box) = send(store, l, "say", JSONObject().put("text", text.take(1500)))
        val d = box.poll(8, TimeUnit.SECONDS)
        boxes.remove(n)
        if (d?.optBoolean("done") == true) d.optString("say") else ""
    }
}
