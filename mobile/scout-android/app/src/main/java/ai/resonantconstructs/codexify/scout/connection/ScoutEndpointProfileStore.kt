package ai.resonantconstructs.codexify.scout.connection

import java.io.IOException
import java.util.UUID
import kotlinx.serialization.SerializationException
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put

sealed interface ScoutProfileLoad {
    object Absent : ScoutProfileLoad
    object Unreadable : ScoutProfileLoad
    object Unavailable : ScoutProfileLoad
    data class Loaded(val profile: ScoutEndpointProfile) : ScoutProfileLoad
}

enum class ScoutProfileSave { Saved, InvalidProfile, Unavailable }

internal interface ScoutProfileFile {
    fun read(): ByteArray?
    fun write(bytes: ByteArray)
}

class ScoutEndpointProfileStore internal constructor(private val file: ScoutProfileFile) {
    fun load(): ScoutProfileLoad = synchronized(lock) {
        try {
            val record = file.read() ?: return@synchronized ScoutProfileLoad.Absent
            if (record.size > MAX_RECORD_BYTES) return@synchronized ScoutProfileLoad.Unreadable
            val profile = decode(record)
            if (profile == null) ScoutProfileLoad.Unreadable else ScoutProfileLoad.Loaded(profile)
        } catch (_: IOException) {
            ScoutProfileLoad.Unavailable
        } catch (_: SecurityException) {
            ScoutProfileLoad.Unavailable
        }
    }

    fun save(profile: ScoutEndpointProfile): ScoutProfileSave = synchronized(lock) {
        val canonical = canonicalProfile(profile) ?: return@synchronized ScoutProfileSave.InvalidProfile
        val record = buildJsonObject {
            put("version", 1)
            put("id", canonical.id.toString())
            put("name", canonical.name)
            put("baseURL", canonical.baseURL)
            put("transport", canonical.transport.name)
            put("authenticationMode", canonical.authenticationMode.name)
        }.toString().encodeToByteArray()
        if (record.size > MAX_RECORD_BYTES) return@synchronized ScoutProfileSave.InvalidProfile
        try {
            file.write(record)
            if (file.read()?.contentEquals(record) == true) ScoutProfileSave.Saved else ScoutProfileSave.Unavailable
        } catch (_: IOException) {
            ScoutProfileSave.Unavailable
        } catch (_: SecurityException) {
            ScoutProfileSave.Unavailable
        }
    }

    private fun decode(bytes: ByteArray): ScoutEndpointProfile? {
        val json = try {
            Json.parseToJsonElement(bytes.decodeToString(throwOnInvalidSequence = true)) as? JsonObject
        } catch (_: SerializationException) {
            null
        } catch (_: java.nio.charset.CharacterCodingException) {
            null
        } ?: return null
        if (json.keys != fields || json["version"] != JsonPrimitive(1)) return null
        val idText = json.string("id") ?: return null
        val id = try { UUID.fromString(idText) } catch (_: IllegalArgumentException) { return null }
        if (!id.toString().equals(idText, ignoreCase = true)) return null
        val transport = ScoutTransport.values().find { it.name == json.string("transport") } ?: return null
        val mode = ScoutAuthMode.values().find { it.name == json.string("authenticationMode") } ?: return null
        return canonicalProfile(ScoutEndpointProfile(id, json.string("name") ?: return null,
            json.string("baseURL") ?: return null, transport, mode))
    }

    private fun JsonObject.string(name: String): String? =
        (get(name) as? JsonPrimitive)?.takeIf { it.isString }?.content

    private companion object {
        private val lock = Any()
        val fields = setOf("version", "id", "name", "baseURL", "transport", "authenticationMode")
        const val MAX_RECORD_BYTES = 16_384
    }
}

internal fun canonicalProfile(profile: ScoutEndpointProfile): ScoutEndpointProfile? {
    val name = profile.name.trim()
    if (name.isEmpty() || name.any(Char::isISOControl)) return null
    val identity = ScoutEndpointIdentity.from(profile) ?: return null
    return profile.copy(name = name, baseURL = identity.scope.origin + identity.basePath)
}
