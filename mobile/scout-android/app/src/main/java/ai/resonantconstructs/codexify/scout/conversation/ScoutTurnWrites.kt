package ai.resonantconstructs.codexify.scout.conversation

import ai.resonantconstructs.codexify.scout.connection.ScoutAuthFailure
import ai.resonantconstructs.codexify.scout.connection.ScoutAuthMode
import ai.resonantconstructs.codexify.scout.connection.ScoutCredentialVault
import ai.resonantconstructs.codexify.scout.connection.ScoutEndpointProfile
import ai.resonantconstructs.codexify.scout.connection.ScoutGuardianScopedReads
import ai.resonantconstructs.codexify.scout.connection.ScoutHttpsReads
import ai.resonantconstructs.codexify.scout.connection.ScoutReadResult
import ai.resonantconstructs.codexify.scout.connection.ScoutScopedRead
import ai.resonantconstructs.codexify.scout.library.isSavedWidgetID
import java.util.UUID
import kotlinx.serialization.json.*

internal sealed interface ScoutTurnWrite<out T> {
    class Confirmed<T>(val receipt: T) : ScoutTurnWrite<T>
    object InvalidInput : ScoutTurnWrite<Nothing>
    data class NotSent(val reason: ScoutAuthFailure) : ScoutTurnWrite<Nothing>
    // Unknown or untrusted response. Callers must not replay the submitted intent.
    data class Uncertain(val status: Int? = null) : ScoutTurnWrite<Nothing>
}

internal class ScoutPersistedUserMessage(val threadID: Long, val messageID: Long, val createdThread: Boolean)
internal data class ScoutWidgetSource(val threadID: Long, val messageID: Long, val markerIndex: Int)
internal sealed interface ScoutWidgetDestination {
    data class New(val name: String) : ScoutWidgetDestination
    data class Version(val widgetID: String, val baseRevision: Long) : ScoutWidgetDestination
}
internal data class ScoutSavedWidgetReceipt(val widgetID: String, val revision: Long)

internal class ScoutAcceptedTurn(val threadID: Long, val taskID: UUID, val turnID: UUID, val degraded: Boolean)

/** A blocking worker client. A receipt identifies just the server operation it was issued for. */
internal class ScoutTurnWrites(vault: ScoutCredentialVault, transport: ScoutHttpsReads = ScoutHttpsReads()) {
    private val writes = ScoutGuardianScopedReads(vault, transport)

    fun send(
        profile: ScoutEndpointProfile,
        content: String,
        threadID: Long? = null,
        projectID: Long? = null,
    ): ScoutTurnWrite<ScoutPersistedUserMessage> {
        val text = content.trim()
        if (text.isEmpty() || (threadID != null && (threadID <= 0 || projectID != null)) ||
            (projectID != null && projectID <= 0)
        ) return ScoutTurnWrite.InvalidInput
        val body = buildJsonObject {
            put("role", "user")
            put("content", text)
            if (threadID == null) {
                val title = text.lineSequence().first().trim()
                put("title", title.take(60).trimEnd().ifBlank { "New Thread" })
                // Omission invokes the legacy default. Null leaves ownership to Guardian.
                put("user_id", JsonNull)
                if (projectID != null) put("project_id", projectID)
            }
        }
        val path = if (threadID == null) "/api/chat/messages" else "/api/chat/$threadID/messages"
        return post(profile, path, body) { json ->
            val row = json["message"] as? JsonObject ?: throw IllegalArgumentException()
            val messageID = row.id("id")
            val receiptThread = (json["thread"] as? JsonObject)?.id("id")
            val targetThread = threadID ?: json.id("thread_id")
            require(receiptThread == null || targetThread == receiptThread)
            if (row.containsKey("thread_id")) require(row.id("thread_id") == targetThread)
            if (threadID == null) require(json["created_thread"] == JsonPrimitive(true))
            ScoutPersistedUserMessage(targetThread, messageID, threadID == null)
        }
    }

    fun complete(
        profile: ScoutEndpointProfile,
        threadID: Long,
        turnID: UUID,
        expectedAccountSubject: String? = null,
    ): ScoutTurnWrite<ScoutAcceptedTurn> {
        if (threadID <= 0) return ScoutTurnWrite.InvalidInput
        return post(profile, "/api/chat/$threadID/complete", buildJsonObject { put("turn_id", turnID.toString()) },
            expectedAccountSubject = expectedAccountSubject) { json ->
            require(json.id("thread_id") == threadID && json.uuid("turn_id") == turnID)
            val status = json.string("acceptance_status")
            require(status == "accepted" || status == "accepted_degraded")
            ScoutAcceptedTurn(threadID, json.uuid("task_id"), turnID, status == "accepted_degraded")
        }
    }

    fun createProject(profile: ScoutEndpointProfile, name: String): ScoutTurnWrite<ScoutProject> {
        val title = name.trim()
        if (title.isBlank()) return ScoutTurnWrite.InvalidInput
        return post(profile, "/api/projects", buildJsonObject { put("name", title) }, requireOk = false) {
            val canonicalName = it.string("name")
            require(canonicalName.isNotBlank())
            ScoutProject(it.id("id"), canonicalName, null, null)
        }
    }

    fun renameThread(profile: ScoutEndpointProfile, threadID: Long, title: String): ScoutTurnWrite<String> {
        val name = title.trim()
        if (threadID <= 0 || name.isBlank()) return ScoutTurnWrite.InvalidInput
        return post(profile, "/api/chat/threads/$threadID", buildJsonObject { put("title", name) }, patch = true) {
            val thread = it["thread"] as? JsonObject ?: throw IllegalArgumentException()
            require(thread.id("id") == threadID)
            thread.string("title").also { canonical -> require(canonical.isNotBlank()) }
        }
    }

    fun saveWidget(profile: ScoutEndpointProfile, source: ScoutWidgetSource, destination: ScoutWidgetDestination):
        ScoutTurnWrite<ScoutSavedWidgetReceipt> {
        if (profile.authenticationMode != ScoutAuthMode.remoteSession || source.threadID <= 0 ||
            source.messageID <= 0 || source.markerIndex < 0) return ScoutTurnWrite.InvalidInput

        val name = (destination as? ScoutWidgetDestination.New)?.name?.trim()
        val version = destination as? ScoutWidgetDestination.Version
        if (name != null && (name.isBlank() || name.codePointCount(0, name.length) > 255)) return ScoutTurnWrite.InvalidInput
        if (version != null && (!version.widgetID.isSavedWidgetID() || version.baseRevision !in 1 until Long.MAX_VALUE)) {
            return ScoutTurnWrite.InvalidInput
        }
        val path = if (version == null) "/api/saved-widgets" else "/api/saved-widgets/${version.widgetID}/revisions"
        val body = buildJsonObject {
            put("thread_id", source.threadID)
            put("message_id", source.messageID)
            put("artifact_index", source.markerIndex)
            if (name != null) put("name", name)
            if (version != null) put("base_revision", version.baseRevision)
        }
        return post(profile, path, body, requireOk = version != null) { json ->
            val id = json.string("widget_id")
            val revision = json.id("revision")
            require(id.isSavedWidgetID())
            if (version == null) {
                require(revision == 1L)
                val provenance = json["provenance"] as? JsonObject ?: throw IllegalArgumentException()
                require(provenance.id("source_thread_id") == source.threadID &&
                    provenance.id("source_message_id") == source.messageID)
            } else {
                require(id == version.widgetID && revision == version.baseRevision + 1)
            }
            ScoutSavedWidgetReceipt(id, revision)
        }
    }

    private fun <T> post(
        profile: ScoutEndpointProfile, path: String, body: JsonObject,
        requireOk: Boolean = true, patch: Boolean = false, expectedAccountSubject: String? = null,
        decode: (JsonObject) -> T,
    ): ScoutTurnWrite<T> {
        val payload = body.toString().encodeToByteArray()
        if (payload.size > 2_097_152) return ScoutTurnWrite.InvalidInput
        val outcome = if (patch) writes.patch(profile, path, payload) else writes.post(profile, path, payload, expectedAccountSubject)
        val scoped = outcome as? ScoutScopedRead.Completed ?: return ScoutTurnWrite.Uncertain()
        val result = scoped.result
        if (result is ScoutReadResult.Rejected) return ScoutTurnWrite.NotSent(result.reason)
        if (result !is ScoutReadResult.Response) return ScoutTurnWrite.Uncertain()
        if (result.status !in 200..299) return ScoutTurnWrite.Uncertain(result.status)
        return try {
            val json = Json.parseToJsonElement(result.body.decodeToString(throwOnInvalidSequence = true))
            require(json is JsonObject && if (requireOk) json["ok"] == JsonPrimitive(true) else json["ok"] != JsonPrimitive(false))
            ScoutTurnWrite.Confirmed(decode(json))
        } catch (_: IllegalArgumentException) {
            ScoutTurnWrite.Uncertain(result.status)
        } catch (_: java.nio.charset.CharacterCodingException) {
            ScoutTurnWrite.Uncertain(result.status)
        }
    }

    private fun JsonObject.id(name: String): Long =
        (this[name] as? JsonPrimitive)?.takeUnless { it.isString }?.longOrNull?.takeIf { it > 0 }
            ?: throw IllegalArgumentException()

    private fun JsonObject.string(name: String): String =
        (this[name] as? JsonPrimitive)?.takeIf { it.isString }?.content ?: throw IllegalArgumentException()

    private fun JsonObject.uuid(name: String): UUID {
        val text = string(name)
        return UUID.fromString(text).also { require(it.toString().equals(text, ignoreCase = true)) }
    }
}
