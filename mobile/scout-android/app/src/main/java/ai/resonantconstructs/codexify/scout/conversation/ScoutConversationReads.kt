package ai.resonantconstructs.codexify.scout.conversation

import ai.resonantconstructs.codexify.scout.connection.ScoutAuthFailure
import ai.resonantconstructs.codexify.scout.connection.ScoutCredentialException
import ai.resonantconstructs.codexify.scout.connection.ScoutCredentialVault
import ai.resonantconstructs.codexify.scout.connection.ScoutEndpointProfile
import ai.resonantconstructs.codexify.scout.connection.ScoutGuardianScopedReads
import ai.resonantconstructs.codexify.scout.connection.ScoutHttpsReads
import ai.resonantconstructs.codexify.scout.connection.ScoutReadResult
import ai.resonantconstructs.codexify.scout.connection.ScoutScopedRead
import java.util.UUID
import kotlinx.serialization.json.*

internal sealed interface ScoutConversationRead<out T> {
    class Page<T>(val value: T) : ScoutConversationRead<T>
    data class Rejected(val reason: ScoutAuthFailure) : ScoutConversationRead<Nothing>
    data class CustodyFailure(val reason: ScoutCredentialException.Reason) : ScoutConversationRead<Nothing>
    data class HttpFailure(val status: Int) : ScoutConversationRead<Nothing>
    object InvalidResponse : ScoutConversationRead<Nothing>
    object InvalidRequest : ScoutConversationRead<Nothing>
    object Unavailable : ScoutConversationRead<Nothing>
    object CredentialsChanged : ScoutConversationRead<Nothing>
}

internal class ScoutProject(val id: Long, val name: String, val systemRole: String?, val archivedAt: String?) {
    val isGeneral: Boolean get() = systemRole?.let { it == "general" }
        ?: (name.trim().equals("general", ignoreCase = true) || name.trim().equals("loose threads", ignoreCase = true))
}

internal class ScoutThreadSummary(
    val id: Long,
    val title: String?,
    val summary: String?,
    val projectID: Long?,
    val originSystem: String?,
    val archivedAt: String?,
    val createdAt: String?,
    val updatedAt: String?,
)
internal class ScoutThreadPage(val threads: List<ScoutThreadSummary>, val nextOffset: Long?)
internal class ScoutMessage(
    val id: Long, val role: String, val content: String?, val createdAt: String?, val updatedAt: String?,
    val turnID: String?,
)
internal class ScoutMessagePage(val messages: List<ScoutMessage>, val nextOffset: Long?, val total: Long)

/** Blocking reads for a worker thread. A selection owner must discard replies for an obsolete UI request. */
internal class ScoutConversationReads(vault: ScoutCredentialVault, transport: ScoutHttpsReads = ScoutHttpsReads()) {
    private val reads = ScoutGuardianScopedReads(vault, transport)

    fun projects(profile: ScoutEndpointProfile): ScoutConversationRead<List<ScoutProject>> =
        read(profile, "/api/projects") { json ->
            val rows = if (json is JsonObject) json["projects"] else json
            require(rows is JsonArray)
            val projects = rows.map {
                require(it is JsonObject)
                val name = it.text("name")?.takeIf(String::isNotBlank) ?: throw IllegalArgumentException()
                ScoutProject(it.id(), name, it.text("system_role"), it.text("archived_at"))
            }
            require(projects.map { it.id }.toSet().size == projects.size)
            projects
        }

    fun threads(profile: ScoutEndpointProfile, offset: Long = 0): ScoutConversationRead<ScoutThreadPage> {
        if (offset < 0) return ScoutConversationRead.InvalidRequest
        return readChat(profile, "/api/chat/threads?limit=50&offset=$offset") { json ->
            val threads = json.rows("threads", 50) { row ->
                ScoutThreadSummary(row.id(), row.text("title"), row.text("summary"), row.number("project_id"),
                    row.text("origin_system"), row.text("archived_at"), row.text("created_at"), row.text("updated_at"))
            }
            require(threads.map { it.id }.toSet().size == threads.size)
            val next = if (json.flag("has_more")) {
                json.number("next_offset")?.takeIf { it > offset && threads.isNotEmpty() }
                    ?: throw IllegalArgumentException()
            } else null
            ScoutThreadPage(threads, next)
        }
    }

    fun taskReceipts(profile: ScoutEndpointProfile, threadID: Long, offset: Long = 0, expectedAccountSubject: String? = null):
        ScoutConversationRead<ScoutReplyReceiptPage> {
        if (threadID <= 0 || offset < 0) return ScoutConversationRead.InvalidRequest
        return readChat(profile, "/api/chat/threads/$threadID/tasks?limit=50&offset=$offset", expectedAccountSubject) { json ->
            require(json.idFrom("thread_id") == threadID)
            val receipts = json.rows("tasks", 50) { row ->
                val task = row.uuid("task_id")
                val turn = row.uuid("turn_id")
                val message = row.number("completed_message_id")
                require(message == null || message > 0)
                ScoutReplyReceipt(task, turn, row.text("event_type"), message, row.text("state"), row.text("reason"))
            }
            require(receipts.map { it.taskID }.toSet().size == receipts.size)
            val next = if (json.flag("has_more")) {
                json.number("next_offset")?.takeIf { it > offset && receipts.isNotEmpty() }
                    ?: throw IllegalArgumentException()
            } else null
            ScoutReplyReceiptPage(receipts, next)
        }
    }

    fun messages(profile: ScoutEndpointProfile, threadID: Long, offset: Long = 0, expectedAccountSubject: String? = null): ScoutConversationRead<ScoutMessagePage> {
        if (threadID <= 0 || offset !in 0..(Long.MAX_VALUE - 50)) return ScoutConversationRead.InvalidRequest
        return readChat(profile, "/api/chat/$threadID/messages?limit=50&offset=$offset", expectedAccountSubject) { json ->
            decodeMessages(json, threadID, offset, 50)
        }
    }

    private fun decodeMessages(json: JsonObject, threadID: Long, offset: Long, limit: Int): ScoutMessagePage {
        val messages = json.rows("messages", limit) { row ->
            val persistedThread = row.number("thread_id")
            val id = row.id()
            require(persistedThread == null || persistedThread == threadID)
            val role = row.text("role")?.takeIf { it.isNotBlank() } ?: throw IllegalArgumentException()
            ScoutMessage(id, role, row.text("content"), row.text("created_at"), row.text("updated_at"), row.text("turn_id"))
        }
        require(messages.map { it.id }.toSet().size == messages.size)
        val total = json.number("total")?.takeIf { it >= 0 } ?: throw IllegalArgumentException()
        val next = if (json.flag("has_more")) {
            require(messages.isNotEmpty())
            offset + messages.size
        } else null
        return ScoutMessagePage(messages, next, total)
    }

    // The mounted route returns chronological offset pages. Its total also counts
    // hidden fact-evidence rows, so it is only an upper bound on the visible tail.
    fun transcript(profile: ScoutEndpointProfile, threadID: Long, olderBeforeOffset: Long? = null,
        expectedAccountSubject: String? = null): ScoutConversationRead<ScoutMessagePage> {
        fun page(offset: Long, limit: Int = 50) = readChat(
            profile, "/api/chat/$threadID/messages?limit=$limit&offset=$offset", expectedAccountSubject,
        ) { json -> decodeMessages(json, threadID, offset, limit) }

        fun withOlder(result: ScoutConversationRead<ScoutMessagePage>, offset: Long) = when (result) {
            is ScoutConversationRead.Page -> ScoutConversationRead.Page(
                ScoutMessagePage(result.value.messages, offset.takeIf { it > 0 }, result.value.total),
            )
            else -> result
        }

        if (threadID <= 0 || (olderBeforeOffset != null && olderBeforeOffset !in 1..(Long.MAX_VALUE - 50)))
            return ScoutConversationRead.InvalidRequest
        if (olderBeforeOffset != null) {
            val start = (olderBeforeOffset - 50).coerceAtLeast(0)
            return withOlder(page(start, (olderBeforeOffset - start).toInt()), start)
        }

        val first = page(0)
        if (first !is ScoutConversationRead.Page || first.value.messages.size < 50) return withOlder(first, 0)
        var low = 0L
        var high = (first.value.total - 50).coerceAtLeast(0)
        var best = first
        while (low < high) {
            val offset = high
            val probe = page(offset)
            if (probe !is ScoutConversationRead.Page) return probe
            if (probe.value.messages.size == 50) return withOlder(probe, offset)
            if (probe.value.messages.isNotEmpty()) {
                val tail = (offset + probe.value.messages.size - 50).coerceAtLeast(low)
                return if (tail == low) withOlder(best, low) else withOlder(page(tail), tail)
            }
            high = offset - 1
            // Empty probes can occur when the total is inflated by hidden rows.
            // Bisect to find a nonempty page instead of scanning history.
            while (low < high) {
                val mid = low + (high - low + 1) / 2
                val candidate = page(mid)
                if (candidate !is ScoutConversationRead.Page) return candidate
                when (val count = candidate.value.messages.size) {
                    0 -> high = mid - 1
                    50 -> { low = mid; best = candidate }
                    else -> {
                        val tail = (mid + count - 50).coerceAtLeast(low)
                        return if (tail == low) withOlder(best, low) else withOlder(page(tail), tail)
                    }
                }
            }
        }
        return withOlder(best, low)
    }

    private fun <T> readChat(profile: ScoutEndpointProfile, path: String, expectedAccountSubject: String? = null,
        decode: (JsonObject) -> T): ScoutConversationRead<T> =
        read(profile, path, expectedAccountSubject) { json ->
            require(json is JsonObject && json.flag("ok"))
            decode(json)
        }

    private fun <T> read(profile: ScoutEndpointProfile, path: String, expectedAccountSubject: String? = null,
        decode: (JsonElement) -> T): ScoutConversationRead<T> =
        when (val result = reads.get(profile, path, expectedAccountSubject)) {
            is ScoutScopedRead.CustodyFailure -> ScoutConversationRead.CustodyFailure(result.reason)
            ScoutScopedRead.CredentialsChanged -> ScoutConversationRead.CredentialsChanged
            is ScoutScopedRead.Completed -> when (val response = result.result) {
                is ScoutReadResult.Rejected -> ScoutConversationRead.Rejected(response.reason)
                ScoutReadResult.Unavailable -> ScoutConversationRead.Unavailable
                ScoutReadResult.BodyTooLarge -> ScoutConversationRead.InvalidResponse
                is ScoutReadResult.Response -> if (response.status !in 200..299) {
                    ScoutConversationRead.HttpFailure(response.status)
                } else {
                    try {
                        val json = Json.parseToJsonElement(response.body.decodeToString(throwOnInvalidSequence = true))
                        ScoutConversationRead.Page(decode(json))
                    } catch (_: IllegalArgumentException) {
                        ScoutConversationRead.InvalidResponse
                    } catch (_: java.nio.charset.CharacterCodingException) {
                        ScoutConversationRead.InvalidResponse
                    }
                }
            }
        }

    private fun JsonObject.id() = idFrom("id")
    private fun JsonObject.idFrom(key: String) = number(key)?.takeIf { it > 0 } ?: throw IllegalArgumentException()
    private fun JsonObject.uuid(key: String): UUID {
        val candidate = text(key) ?: throw IllegalArgumentException()
        return UUID.fromString(candidate).also { require(it.toString().equals(candidate, ignoreCase = true)) }
    }
    private fun JsonObject.text(name: String): String? = when (val value = this[name]) {
        null, JsonNull -> null
        is JsonPrimitive -> value.takeIf { it.isString }?.content ?: throw IllegalArgumentException()
        else -> throw IllegalArgumentException()
    }
    private fun JsonObject.number(name: String): Long? = when (val value = this[name]) {
        null, JsonNull -> null
        is JsonPrimitive -> value.takeUnless { it.isString }?.longOrNull ?: throw IllegalArgumentException()
        else -> throw IllegalArgumentException()
    }
    private fun JsonObject.flag(name: String): Boolean = when (this[name]) {
        JsonPrimitive(true) -> true
        JsonPrimitive(false) -> false
        else -> throw IllegalArgumentException()
    }
    private fun <T> JsonObject.rows(name: String, limit: Int, decode: (JsonObject) -> T): List<T> {
        val rows = this[name] as? JsonArray ?: throw IllegalArgumentException()
        require(rows.size <= limit)
        return rows.map { decode(it as? JsonObject ?: throw IllegalArgumentException()) }
    }
}
