package ai.resonantconstructs.codexify.scout.conversation

import ai.resonantconstructs.codexify.scout.connection.ScoutAccountSession
import ai.resonantconstructs.codexify.scout.connection.ScoutAuthMode
import ai.resonantconstructs.codexify.scout.connection.ScoutAuthPreparation
import ai.resonantconstructs.codexify.scout.connection.ScoutCredentialException
import ai.resonantconstructs.codexify.scout.connection.ScoutCredentialVault
import ai.resonantconstructs.codexify.scout.connection.ScoutEndpointIdentity
import ai.resonantconstructs.codexify.scout.connection.ScoutEndpointProfile
import ai.resonantconstructs.codexify.scout.connection.ScoutHostedAccess
import ai.resonantconstructs.codexify.scout.connection.ScoutHttpsReads
import ai.resonantconstructs.codexify.scout.connection.ScoutLocalAPIKey
import ai.resonantconstructs.codexify.scout.connection.ScoutReadResult
import ai.resonantconstructs.codexify.scout.connection.ScoutRequestAuthPolicy
import kotlinx.serialization.SerializationException
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.longOrNull
import kotlinx.serialization.json.put

internal enum class ScoutThreadShortcut(val action: String) {
    List("ai.resonantconstructs.codexify.scout.LIST_THREADS"),
    Create("ai.resonantconstructs.codexify.scout.CREATE_THREAD");

    companion object {
        fun parse(action: String?): ScoutThreadShortcut? = entries.singleOrNull { it.action == action }
    }
}

internal class ScoutShortcutThread(val id: Long, val title: String?)
internal class ScoutShortcutThreadPage(val rows: List<ScoutShortcutThread>, val mayHaveMore: Boolean)

internal sealed interface ScoutShortcutResult<out T> {
    class Confirmed<T>(val value: T) : ScoutShortcutResult<T>
    object Unavailable : ScoutShortcutResult<Nothing>
    object SelectionChanged : ScoutShortcutResult<Nothing>
    object WriteUnconfirmed : ScoutShortcutResult<Nothing>
}

internal class ScoutThreadShortcuts(
    private val vault: ScoutCredentialVault,
    private val transport: ScoutHttpsReads = ScoutHttpsReads(),
    private val now: () -> Long = System::currentTimeMillis,
) {
    class Scope internal constructor(
        val profile: ScoutEndpointProfile, val target: String,
        internal val local: ScoutLocalAPIKey?, internal val account: ScoutAccountSession?, internal val ingress: ScoutHostedAccess?,
    ) {
        internal fun same(other: Scope?): Boolean = other != null && profile == other.profile &&
            local?.value == other.local?.value && account?.userID == other.account?.userID &&
            account?.token == other.account?.token && account?.expiresAtMillis == other.account?.expiresAtMillis &&
            ingress?.token == other.ingress?.token && ingress?.expiresAtMillis == other.ingress?.expiresAtMillis
    }

    fun capture(profile: ScoutEndpointProfile): Scope? {
        return try {
            val endpoint = ScoutEndpointIdentity.from(profile) ?: return null
            val target = endpoint.scope.origin + endpoint.basePath.removeSuffix("/") + "/api/chat/threads"
            val localMode = profile.authenticationMode == ScoutAuthMode.localAPIKey
            val key = if (localMode) vault.loadLocalKey(profile)?.takeIf { it.value.isNotBlank() } ?: return null else null
            val account = if (localMode) null else vault.loadSession(profile)
            val ingress = if (!localMode && endpoint.isHostedOrigin) vault.loadAccess(profile)?.admission else null
            val prepared = ScoutRequestAuthPolicy.prepare(profile, profile.id, target, profile.authenticationMode, now(),
                localKey = key, session = account, access = ingress)
            if (prepared is ScoutAuthPreparation.Prepared) Scope(profile, target, key, account, ingress) else null
        } catch (_: ScoutCredentialException) {
            null
        }
    }

    fun list(scope: Scope): ScoutShortcutResult<ScoutShortcutThreadPage> {
        if (!scope.same(capture(scope.profile))) return ScoutShortcutResult.SelectionChanged
        val response = transport.get(scope.profile, scope.profile.id, scope.target + "?limit=50&offset=0",
            scope.profile.authenticationMode, scope.local, scope.account, scope.ingress)
        if (!validateAfter(scope, response)) return ScoutShortcutResult.SelectionChanged
        if (response !is ScoutReadResult.Response || response.status != 200) return ScoutShortcutResult.Unavailable
        val body = decode(response.body) ?: return ScoutShortcutResult.Unavailable
        if (body["ok"] != JsonPrimitive(true)) return ScoutShortcutResult.Unavailable
        val rows = body["threads"] as? JsonArray ?: return ScoutShortcutResult.Unavailable
        if (rows.size > 50) return ScoutShortcutResult.Unavailable
        val threads = rows.map { entry ->
            val row = entry as? JsonObject ?: return ScoutShortcutResult.Unavailable
            val id = row.positiveID() ?: return ScoutShortcutResult.Unavailable
            ScoutShortcutThread(id, row.title())
        }
        if (threads.distinctBy { it.id }.size != threads.size) return ScoutShortcutResult.Unavailable
        return ScoutShortcutResult.Confirmed(ScoutShortcutThreadPage(threads, body["has_more"] != JsonPrimitive(false)))
    }

    fun create(scope: Scope, input: String): ScoutShortcutResult<ScoutShortcutThread> {
        val title = input.trim().takeIf { it.isNotBlank() && it.length <= 1_024 } ?: return ScoutShortcutResult.Unavailable
        if (!scope.same(capture(scope.profile))) return ScoutShortcutResult.SelectionChanged
        val sent = buildJsonObject { put("title", title) }.toString().encodeToByteArray()
        val response = transport.post(scope.profile, scope.target, sent, scope.local, scope.account, scope.ingress)
        if (!validateAfter(scope, response)) return ScoutShortcutResult.SelectionChanged
        if (response is ScoutReadResult.Rejected) return ScoutShortcutResult.Unavailable
        if (response !is ScoutReadResult.Response || (response.status != 200 && response.status != 201)) {
            return ScoutShortcutResult.WriteUnconfirmed
        }
        val body = decode(response.body) ?: return ScoutShortcutResult.WriteUnconfirmed
        if (body["ok"] != JsonPrimitive(true)) return ScoutShortcutResult.WriteUnconfirmed
        val id = body.positiveID() ?: return ScoutShortcutResult.WriteUnconfirmed
        val thread = body["thread"]?.let { it as? JsonObject ?: return ScoutShortcutResult.WriteUnconfirmed }
        if (thread != null && "id" in thread && thread.positiveID() != id) return ScoutShortcutResult.WriteUnconfirmed
        return ScoutShortcutResult.Confirmed(ScoutShortcutThread(id, thread?.title()))
    }

    private fun validateAfter(scope: Scope, response: ScoutReadResult): Boolean {
        if (!scope.same(capture(scope.profile))) return false
        val rejected = scope.account
        if (response is ScoutReadResult.Response && response.guardianSessionInvalid && rejected != null) {
            try { vault.removeSessionIfMatching(scope.profile, rejected) } catch (_: ScoutCredentialException) { }
            return false
        }
        return true
    }

    private fun decode(data: ByteArray): JsonObject? = try {
        Json.parseToJsonElement(data.decodeToString(throwOnInvalidSequence = true)) as? JsonObject
    } catch (_: SerializationException) {
        null
    } catch (_: CharacterCodingException) {
        null
    }

    private fun JsonObject.positiveID(): Long? = (get("id") as? JsonPrimitive)?.takeUnless { it.isString }?.longOrNull?.takeIf { it > 0 }
    private fun JsonObject.title(): String? = (get("title") as? JsonPrimitive)?.takeIf { it.isString && it.content.isNotBlank() }?.content
}
