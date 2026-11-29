package ai.resonantconstructs.codexify.scout.conversation

import ai.resonantconstructs.codexify.scout.connection.*
import java.net.URLEncoder
import kotlinx.serialization.json.*

internal class ScoutThreadDocument(val id: String, val title: String?, val relation: String?, val createdAt: String?)
internal class ScoutDocumentEvidence(val title: String?, val text: String?, val truncated: Boolean)

internal class ScoutTraceEvidence(
    val available: Boolean,
    val reason: String?,
    val documentCount: Int?,
    val graphCount: Int?,
    val fields: Map<String, JsonObject>,
)

internal class ScoutInspectorReads(vault: ScoutCredentialVault, transport: ScoutHttpsReads = ScoutHttpsReads()) {
    private val reads = ScoutGuardianScopedReads(vault, transport)

    fun documents(profile: ScoutEndpointProfile, threadID: Long): ScoutConversationRead<List<ScoutThreadDocument>> {
        if (threadID <= 0) return ScoutConversationRead.InvalidRequest
        return readGuardianObject(reads.get(profile, "/api/threads/$threadID/documents")) {
            require(it["ok"] == JsonPrimitive(true))
            val records = it["documents"] as? JsonArray ?: throw IllegalArgumentException()
            records.map { raw ->
                val row = raw as? JsonObject ?: throw IllegalArgumentException()
                val id = row.evidenceText("id") ?: throw IllegalArgumentException()
                ScoutThreadDocument(id, row.evidenceText("title"), row.evidenceText("relation"), row.evidenceText("created_at"))
            }
        }
    }

    fun trace(profile: ScoutEndpointProfile, threadID: Long): ScoutConversationRead<ScoutTraceEvidence> {
        if (threadID <= 0) return ScoutConversationRead.InvalidRequest
        return readGuardianObject(reads.get(profile, "/api/chat/debug/rag-trace/$threadID/latest")) { row ->
            val id = (row["thread_id"] as? JsonPrimitive)?.takeUnless { it.isString }?.longOrNull
            require(id == threadID)
            val available = (row["trace_available"] as? JsonPrimitive)
                ?.takeUnless { it.isString }?.booleanOrNull ?: throw IllegalArgumentException()
            val fields = listOf("retrieval_policy", "effective_policy", "retrieval_summary", "model_selection", "retrieval_provenance")
                .mapNotNull { field -> (row[field] as? JsonObject)?.let { field to it } }.toMap()
            ScoutTraceEvidence(available, row.evidenceText("trace_unavailable_reason"),
                (row["documents"] as? JsonArray)?.size, (row["graph"] as? JsonArray)?.size, fields)
        }
    }

    fun document(profile: ScoutEndpointProfile, id: String, preview: Boolean = true): ScoutConversationRead<ScoutDocumentEvidence> {
        if (id.isBlank() || id == "." || id == ".." || id.any { it.isISOControl() }) return ScoutConversationRead.InvalidRequest
        val segment = URLEncoder.encode(id, "UTF-8").replace("+", "%20")
        fun load(path: String): ScoutConversationRead<ScoutDocumentEvidence> {
            val response = if (preview) reads.get(profile, path) else {
                val endpoint = ScoutEndpointIdentity.from(profile) ?: return ScoutConversationRead.InvalidRequest
                reads.asset(profile, endpoint.scope.origin + endpoint.basePath.removeSuffix("/") + path, 16L * 1024 * 1024)
            }
            return readGuardianObject(response) {
                require((it.evidenceText("id") ?: it.evidenceText("document_id")) == id)
                ScoutDocumentEvidence(it.evidenceText("title") ?: it.evidenceText("filename"),
                    it.evidenceText("parsed_text") ?: it.evidenceText("content"),
                    it["text_preview_truncated"] == JsonPrimitive(true))
            }
        }
        val uploadedPath = "/api/documents/$segment" + if (preview) "?preview=true" else ""
        val uploaded = load(uploadedPath)
        // The linked-document list doesn't distinguish artifact types. Preserve
        // the uploaded preview and only try the scoped generated route on 404.
        return if (uploaded == ScoutConversationRead.HttpFailure(404))
            load("/api/media/document-artifacts/$segment?artifact_type=generated") else uploaded
    }
}

internal fun JsonObject.evidenceText(field: String): String? =
    (get(field) as? JsonPrimitive)?.takeIf { it.isString && it.content.isNotBlank() }?.content

internal fun <T> readGuardianObject(
    read: ScoutScopedRead, acceptedError: Int? = null, decode: (JsonObject) -> T,
): ScoutConversationRead<T> = when (read) {
    is ScoutScopedRead.CustodyFailure -> ScoutConversationRead.CustodyFailure(read.reason)
    ScoutScopedRead.CredentialsChanged -> ScoutConversationRead.CredentialsChanged
    is ScoutScopedRead.Completed -> when (val result = read.result) {
        is ScoutReadResult.Rejected -> ScoutConversationRead.Rejected(result.reason)
        is ScoutReadResult.Response -> if (result.status !in 200..299 && result.status != acceptedError) ScoutConversationRead.HttpFailure(result.status)
        else try {
            val row = Json.parseToJsonElement(result.body.decodeToString(throwOnInvalidSequence = true)) as? JsonObject
                ?: throw IllegalArgumentException()
            ScoutConversationRead.Page(decode(row))
        } catch (_: IllegalArgumentException) {
            ScoutConversationRead.InvalidResponse
        } catch (_: java.nio.charset.CharacterCodingException) {
            ScoutConversationRead.InvalidResponse
        }
        ScoutReadResult.BodyTooLarge -> ScoutConversationRead.InvalidResponse
        ScoutReadResult.Unavailable -> ScoutConversationRead.Unavailable
    }
}
