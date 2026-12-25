package noca

import android.os.SystemClock
import org.json.JSONArray
import org.json.JSONException
import org.json.JSONObject
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL
import java.util.Calendar
import java.util.TimeZone

/** Nothing will change this soon. The text is for the user. */
class Refused(message: String) : Exception(message)
class Stopped : Exception()

/** Any AI with an OpenAI-like address and a key. The same rules for limits and errors as brain.py on the laptop. */
class Ai(private val brain: Store.Brain, private val key: String, private val store: Store? = null) {
    companion object {
        private val resting = HashMap<String, Long>()          // models whose limit is used up, and until when
        private const val SLOW = 5_000L                        // slower than this, and the next model gets its chance
        private const val LONG = 15_000
        private val whole: MutableSet<String> = java.util.Collections.synchronizedSet(HashSet())      // AIs that cannot stream: they are asked for the whole answer
    }

    /** How long each model took lately, in ms, and when that was. Free models can be fast one hour and very slow the next. */
    private val pace = HashMap<String, Pair<Long, Long>>().apply {
        for (l in store?.pace.orEmpty().lines()) l.split("\t").let { if (it.size == 3) put(it[0], (it[1].toLongOrNull() ?: 0) to (it[2].toLongOrNull() ?: 0)) }
    }

    private fun took(model: String, ms: Long) {
        val now = System.currentTimeMillis()
        pace[model] = (pace[model]?.takeIf { now - it.second < 3_600_000 }?.let { (it.first + ms) / 2 } ?: ms) to now
        store?.pace = pace.entries.joinToString("\n") { "${it.key}\t${it.value.first}\t${it.value.second}" }
    }

    private fun slow(model: String) = pace[model]?.let { it.first > SLOW && System.currentTimeMillis() - it.second < 3_600_000 } ?: false

    /** The best one that is not slow just now, or else the fastest. */
    private fun choose(now: Long) = brain.models.filter { (resting[it] ?: 0) < now }.let { can -> can.firstOrNull { !slow(it) } ?: can.minByOrNull { pace[it]?.first ?: 0 } }

    /** For the diary: why it does not start with the best model. */
    fun skipped(): String? {
        val now = System.currentTimeMillis()
        val next = choose(now)
        return brain.models.takeWhile { it != next }.joinToString("; ") { m -> "$m " + if ((resting[m] ?: 0) > now) "has reached its limit" else "is slow (${pace[m]?.first} ms)" }.ifEmpty { null }?.let { "not used: $it" }
    }

    @Volatile private var line: HttpURLConnection? = null
    @Volatile var stopped = false
    private var think = brain.kind == "gemini"
    var model: String? = null
    var requests = 0

    fun stop() {
        stopped = true
        Thread { try { line?.disconnect() } catch (_: Exception) {} }.start()
    }

    /** The message of the AI. Changes `messages` if another model has to take over: it cannot use the notes of the one before. */
    fun ask(messages: JSONArray, tools: JSONArray?, live: (String) -> Unit = {}): JSONObject {
        var broken = 0
        while (true) {
            val now = System.currentTimeMillis()
            val next = choose(now)
            if (next == null) {
                val wait = brain.models.minOf { resting[it] ?: 0 } - now
                if (wait > 45_000) throw Refused("The limit of your ${brain.name} key is used up for now. " + if (wait > 7_200_000) "Try again tomorrow." else "Try again in ${maxOf(1, wait / 60_000)} minutes.")
                sleep(wait + 500)
                continue
            }
            if (model != null && model != next) inWords(messages)
            model = next
            requests++
            val q = JSONObject().put("model", next).put("messages", messages)
            if (tools != null) q.put("tools", tools)
            if (think) q.put("reasoning_effort", "low")
            if (streams) q.put("stream", true)
            val began = SystemClock.uptimeMillis()
            val another = !slow(next) && brain.models.any { it != next && (resting[it] ?: 0) < now && !slow(it) }
            val (code, said, after, streamed) = try { send(q.toString(), if (another) LONG else 90_000, live) } catch (e: IOException) {
                if (stopped) throw Stopped()
                if (e is java.net.SocketTimeoutException && another && SystemClock.uptimeMillis() - began >= LONG - 500) {      // it is there, but far too slow
                    pace.remove(next)
                    took(next, 2L * LONG)
                    continue
                }
                if (++broken > 2) throw Refused("I can't reach ${brain.name}. Please check the internet.")
                sleep(if (broken == 1) 100 else 1000L * broken)         // a line that was kept open may have been closed at the other end: a new one works at once
                continue
            }
            val ms = SystemClock.uptimeMillis() - began
            Diary.add("$next: $code after $ms ms")
            if (code == 200) took(next, ms)
            if (code == 200 && streamed != null && !sound(streamed)) {
                Diary.add("$next: its stream was broken, asking for the whole answer")
                streams = false
                continue
            }
            if (code == 200) {
                try {
                    val m = streamed ?: JSONObject(said).getJSONArray("choices").getJSONObject(0).getJSONObject("message")
                    if ((m.optJSONArray("tool_calls")?.length() ?: 0) > 0 || words(m).isNotEmpty()) return m
                } catch (_: JSONException) {}
                if (++broken > 2) throw Refused("${brain.name} gave no answer.")
                continue
            }
            val several = brain.models.size > 1
            when {
                code == 429 || code == 402 && several -> resting[next] = System.currentTimeMillis() + rest(said, after)
                code == 401 || code == 403 || code == 400 && "API key" in said -> throw Refused("${brain.name} does not accept your key. A new key needs a minute. Otherwise enter it again.")
                code == 404 && several -> resting[next] = System.currentTimeMillis() + 86_400_000      // this model does not exist any more
                code == 400 && think && "reasoning_effort" in said -> think = false
                code == 400 && streams && "stream" in said.lowercase() -> streams = false
                code == 400 && "signature" in said.lowercase() && !told(messages) -> inWords(messages)
                code >= 500 || code == 408 -> {
                    if (++broken > 1 && several) {
                        resting[next] = System.currentTimeMillis() + 60_000
                        broken = 0
                    }
                    if (broken > 3) throw Refused("${brain.name} is too busy. Try again soon.")
                    sleep(1500L * broken)
                }
                else -> throw Refused("${brain.name} refused with error $code: " + Regex("\"message\"\\s*:\\s*\"([^\"]{1,160})").find(said)?.groupValues?.get(1).orEmpty())
            }
        }
    }

    /** What is said in this recording, or "" for nothing. */
    fun hear(wav: ByteArray, apps: List<String>): String {
        val ask = "Write down exactly what is said in this recording, word for word. It is a spoken command for a phone, often in Indian English, Hindi, or both mixed. Write Hindi in Latin letters. " +
            "Apps on this phone, for their spelling: ${apps.take(80).joinToString(", ")}. Do not answer it, do not carry it out, add nothing. If no words can be understood, write only: NOTHING"
        val m = JSONObject().put("role", "user").put("content", JSONArray().put(JSONObject().put("type", "text").put("text", ask))
            .put(JSONObject().put("type", "input_audio").put("input_audio", JSONObject().put("data", android.util.Base64.encodeToString(wav, android.util.Base64.NO_WRAP)).put("format", "wav"))))
        return words(ask(JSONArray().put(m), null)).trim().trim('"').let { if (it.trimEnd('.').equals("nothing", true)) "" else it }
    }

    private data class Answer(val code: Int, val said: String, val after: String?, val whole: JSONObject? = null)
    private var streams: Boolean
        get() = brain.base !in whole
        set(on) { if (on) whole.remove(brain.base) else whole.add(brain.base) }

    /** Did a streamed answer arrive in one piece? */
    private fun sound(m: JSONObject): Boolean {
        val calls = m.optJSONArray("tool_calls") ?: return words(m).isNotEmpty()
        return (0 until calls.length()).all { n -> runCatching { calls.getJSONObject(n).getJSONObject("function").run { getString("name").isNotEmpty() && optString("arguments").ifBlank { "{}" }.let { JSONObject(it); true } } }.getOrDefault(false) }
    }

    /** Open the line while the user is still speaking: finding the server and agreeing on a lock takes up to half a second. Says nothing, not even the key. */
    fun warm() {
        try {
            val url = URL(brain.base.trimEnd('/') + "/")
            if (url.protocol != "https" && !near(url.host)) return
            val c = url.openConnection() as HttpURLConnection
            c.connectTimeout = 5_000
            c.readTimeout = 5_000
            c.instanceFollowRedirects = false
            (if (c.responseCode < 400) c.inputStream else c.errorStream)?.use { it.readBytes() }      // read to the end, so that Android keeps the line open for the next question
        } catch (_: Exception) {}
    }

    /** Puts a piece of a streamed answer to what is there already. */
    private fun grow(all: JSONObject, piece: JSONObject) {
        for (k in piece.keys()) {
            val new = piece.get(k)
            val old = all.opt(k)
            when {
                new == JSONObject.NULL || k == "index" -> {}
                k == "tool_calls" -> {
                    val calls = old as? JSONArray ?: JSONArray().also { all.put(k, it) }
                    val more = new as JSONArray
                    for (i in 0 until more.length()) {
                        val p = more.getJSONObject(i)
                        val at = p.optInt("index", maxOf(0, calls.length() - 1))
                        val id = p.optString("id")
                        // Gemini gives every call the same number, but an id of its own
                        val same = calls.optJSONObject(at)?.takeIf { id.isEmpty() || it.optString("id").let { was -> was.isEmpty() || was == id } }
                        if (same != null) grow(same, p) else calls.put(JSONObject().also { grow(it, p) })
                    }
                }
                old is JSONObject && new is JSONObject -> grow(old, new)
                old is JSONArray && new is JSONArray -> for (i in 0 until new.length()) old.put(new.get(i))
                old is String && new is String && k in setOf("content", "arguments", "reasoning", "reasoning_content", "refusal") -> all.put(k, old + new)
                k == "name" && old is String && old.isNotEmpty() -> {}
                else -> all.put(k, if (new is JSONObject) JSONObject().also { grow(it, new) } else new)
            }
        }
    }

    /** The answer piece by piece. live gets the words so far, as long as it is an answer and not an action. */
    private fun stream(c: HttpURLConnection, live: (String) -> Unit): Answer {
        val all = JSONObject().put("role", "assistant")
        c.inputStream.bufferedReader().use { r ->
            while (true) {
                val l = r.readLine() ?: break
                if (stopped) throw Stopped()
                if (!l.startsWith("data:")) continue
                val d = l.substring(5).trim()
                if (d == "[DONE]") continue             // the end follows: read it, so that the line can be used again
                val o = try { JSONObject(d) } catch (_: JSONException) { continue }
                o.optJSONObject("error")?.let { return Answer(it.optInt("code", 500).takeIf { n -> n in 400..599 } ?: 500, d, null) }
                val piece = o.optJSONArray("choices")?.optJSONObject(0)?.optJSONObject("delta") ?: continue
                grow(all, piece)
                if (piece.has("content") && !all.has("tool_calls") && "<think" !in all.optString("content") && "<thought" !in all.optString("content")) live(all.optString("content"))
            }
        }
        return Answer(200, "", null, all)
    }

    private fun send(body: String, patience: Int, live: (String) -> Unit): Answer {
        if (stopped) throw Stopped()
        val url = URL(brain.base.trimEnd('/') + "/chat/completions")
        if (url.protocol != "https" && !near(url.host)) throw Refused("Without https, only an AI in your own network can be used.")
        val c = url.openConnection() as HttpURLConnection
        line = c
        try {
            c.connectTimeout = 15_000
            c.readTimeout = patience
            c.instanceFollowRedirects = false                  // the key goes to this address and nowhere else
            c.requestMethod = "POST"
            c.doOutput = true
            c.setRequestProperty("Content-Type", "application/json")
            if (key.isNotEmpty()) c.setRequestProperty("Authorization", "Bearer $key")
            c.outputStream.use { it.write(body.toByteArray()) }
            val code = c.responseCode
            val answer = if (code == 200 && c.contentType.orEmpty().startsWith("text/event-stream")) stream(c, live)
                else Answer(code, (if (code < 400) c.inputStream else c.errorStream)?.bufferedReader()?.use { it.readText() } ?: "", c.getHeaderField("Retry-After"))
            if (stopped) throw Stopped()
            return answer                               // not disconnected: the next question then goes out at once on the same line
        } catch (e: Exception) {
            c.disconnect()
            throw e
        } finally {
            line = null
        }
    }


    private fun sleep(ms: Long) {
        val end = SystemClock.uptimeMillis() + ms
        while (SystemClock.uptimeMillis() < end) if (stopped) throw Stopped() else SystemClock.sleep(50)
    }

    /** How long a model has to rest after "too many requests". */
    private fun rest(said: String, after: String?): Long {
        if (Regex("per.?day|daily", RegexOption.IGNORE_CASE).containsMatchIn(said)) {      // Google counts anew at midnight in California, about 8:00 UTC
            val c = Calendar.getInstance(TimeZone.getTimeZone("UTC"))
            val h = Math.floorMod(8 - c[Calendar.HOUR_OF_DAY], 24).let { if (it == 0) 24 else it }
            return h * 3_600_000L - c[Calendar.MINUTE] * 60_000L
        }
        val m = Regex("retryDelay\\W{1,8}([\\d.]+)s|retry in ([\\d.]+)\\s*s", RegexOption.IGNORE_CASE).find(said)
        val s = m?.groupValues?.drop(1)?.firstOrNull { it.isNotEmpty() }?.toDoubleOrNull() ?: after?.toDoubleOrNull() ?: 60.0
        return (maxOf(2.0, s) * 1000).toLong()
    }

    private fun told(messages: JSONArray) = (0 until messages.length()).none { messages.getJSONObject(it).has("tool_calls") }

    /** The same conversation without the parts that only the model that wrote them can read. */
    private fun inWords(messages: JSONArray) {
        val names = HashMap<String, String>()
        for (i in 0 until messages.length()) {
            val m = messages.getJSONObject(i)
            val calls = m.optJSONArray("tool_calls")
            if (calls != null) {
                val did = (0 until calls.length()).joinToString("; ") { n -> calls.getJSONObject(n).let { c -> c.getJSONObject("function").let { f -> names[c.optString("id")] = f.getString("name"); f.getString("name") + " " + f.optString("arguments") } } }
                messages.put(i, JSONObject().put("role", "assistant").put("content", (words(m) + "\n(I used: $did)").trim()))
            } else if (m.getString("role") == "tool") {
                messages.put(i, JSONObject().put("role", "user").put("content", "(Result of ${names[m.optString("tool_call_id")] ?: "that"}: ${m.optString("content")})"))
            }
        }
    }

    fun words(m: JSONObject): String {
        val c = m.opt("content")
        val s = if (c is JSONArray) (0 until c.length()).joinToString("") { c.optJSONObject(it)?.optString("text") ?: "" } else if (c == null || c == JSONObject.NULL) "" else c.toString()
        return s.replace(Regex("<(think|thought)>.*?</\\1>", RegexOption.DOT_MATCHES_ALL), "").trim()
    }
}

/** An address at home: only there, messages may travel without https. */
fun near(host: String) = host == "localhost" || Regex("(127|10)\\.\\d+\\.\\d+\\.\\d+|192\\.168\\.\\d+\\.\\d+|172\\.(1[6-9]|2\\d|3[01])\\.\\d+\\.\\d+").matches(host)
