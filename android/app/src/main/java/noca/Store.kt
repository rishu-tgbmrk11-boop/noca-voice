package noca

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import org.json.JSONArray
import org.json.JSONObject
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

/** What the app remembers, only on this phone. The AI key is encrypted with a key that Android's own key store never gives away. */
class Store(c: Context) {
    data class Brain(val kind: String, val name: String, val base: String, val page: String, val models: List<String>)

    companion object {
        fun several(models: String) = models.split(",").map { it.trim() }.filter { it.isNotEmpty() }
        val brains = Rules.BRAINS.map { Brain(it[0], it[1], it[2], it[3], it.drop(4)) }
    }

    private val p = c.applicationContext.getSharedPreferences("noca", Context.MODE_PRIVATE).also { Diary.p = it }
    val testing = c.applicationInfo.flags and android.content.pm.ApplicationInfo.FLAG_DEBUGGABLE != 0 && java.io.File(c.filesDir, "near.txt").exists()       // see android/tests/test_far.py
    var name by Text("name", "Jarvis")
    var kind by Text("kind", "")
    var address by Text("address", "")
    var model by Text("model", "")
    var pace by Text("pace", "")                        // how fast the models were: see Ai.kt
    var update by Text("update", "{}")                  // what the website said about the newest version
    var wanted by Text("wanted", "")                    // when the user tapped Update and went to allow it. Kept here, because Android ends the app when that is allowed
    private var lookedAt by Text("looked", "0")
    var looked: Long
        get() = lookedAt.toLongOrNull() ?: 0
        set(v) { lookedAt = v.toString() }
    var hears by Text("hears", "phone")                 // phone, mixed (Hindi and English), or ai (the AI gets the recording)
    var was by Text("was", "")                          // the version that ran last
    var farCount by Text("farCount", "0")               // messages to the laptop so far, those seen from it, and where to read on: see Far.kt
    var farSeen by Text("farSeen", "0")
    var farSince by Text("farSince", "")
    var speaks by Flag("speaks", true)
    var agreed by Flag("agreed", false)
    var simple by Flag("simple", false)                 // used without an AI: only what it can do at once
    var hidden: Set<String>
        get() = p.getStringSet("hidden", emptySet())!!.toSet()
        set(v) = p.edit().putStringSet("hidden", v).apply()

    private inner class Text(val k: String, val first: String) {
        operator fun getValue(o: Any?, x: Any?): String = p.getString(k, first)!!
        operator fun setValue(o: Any?, x: Any?, v: String) = p.edit().putString(k, v).apply()
    }

    private inner class Flag(val k: String, val first: Boolean) {
        operator fun getValue(o: Any?, x: Any?): Boolean = p.getBoolean(k, first)
        operator fun setValue(o: Any?, x: Any?, v: Boolean) = p.edit().putBoolean(k, v).apply()
    }

    /** The AI that was chosen, or null. */
    val brain: Brain?
        get() = if (kind == "own") Brain("own", "Your own AI", address, "", several(model)).takeIf { address.isNotEmpty() && model.isNotEmpty() }
        else brains.firstOrNull { it.kind == kind }?.let { if (model.isEmpty()) it else it.copy(models = several(model)) }
    val ready get() = brain != null && (kind == "own" || key.isNotEmpty())

    var key by Locked("key")
    var far by Locked("far")                            // the link with the user's laptop

    private inner class Locked(val k: String) {
        operator fun getValue(o: Any?, x: Any?): String = try {
            val b = Base64.decode(p.getString(k, ""), 0)
            if (b.isEmpty()) "" else String(Cipher.getInstance("AES/GCM/NoPadding").apply { init(Cipher.DECRYPT_MODE, lock(), GCMParameterSpec(128, b, 0, 12)) }.doFinal(b, 12, b.size - 12))
        } catch (e: Exception) { "" }
        operator fun setValue(o: Any?, x: Any?, v: String) {
            val c = Cipher.getInstance("AES/GCM/NoPadding").apply { init(Cipher.ENCRYPT_MODE, lock()) }
            p.edit().putString(k, if (v.isEmpty()) "" else Base64.encodeToString(c.iv + c.doFinal(v.toByteArray()), 0)).apply()
        }
    }

    private fun lock(): SecretKey {
        val s = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        (s.getKey("noca", null) as? SecretKey)?.let { return it }
        return KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore").apply {
            init(KeyGenParameterSpec.Builder("noca", KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM).setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE).setKeySize(256).build())
        }.generateKey()
    }

    /** Whom the user calls and writes to. Picked one by one in the app, so it never sees the other contacts. */
    class Person(val name: String, val full: String, val number: String) { val names get() = listOf(name, full).distinct() }
    var people: List<Person>
        get() = JSONArray(p.getString("people", "[]")).let { a -> (0 until a.length()).map { a.getJSONObject(it).run { Person(getString("name"), getString("full"), getString("number")) } } }
        set(v) = p.edit().putString("people", JSONArray(v.map { JSONObject().put("name", it.name).put("full", it.full).put("number", it.number) }).toString()).apply()

    /** The last commands and what came of them, newest first. */
    fun past(): List<Pair<String, String>> = JSONArray(p.getString("past", "[]")).let { a -> (0 until a.length()).map { a.getJSONObject(it).run { getString("you") to getString("it") } } }

    fun add(you: String, it: String) {
        val all = listOf(you to it) + past().take(29)
        p.edit().putString("past", JSONArray(all.map { x -> JSONObject().put("you", x.first).put("it", x.second) }).toString()).apply()
    }

    /** Really written, before anything goes out that must never be numbered twice. */
    fun keep() { p.edit().commit() }

    fun forget() = p.edit().remove("past").remove("diary").apply()
}
