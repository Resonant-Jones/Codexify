package ai.resonantconstructs.codexify.scout.conversation

import ai.resonantconstructs.codexify.scout.connection.ScoutCredentialVault
import ai.resonantconstructs.codexify.scout.connection.ScoutEndpointProfile
import ai.resonantconstructs.codexify.scout.connection.ScoutGuardianScopedReads
import ai.resonantconstructs.codexify.scout.connection.ScoutHttpsReads
import ai.resonantconstructs.codexify.scout.connection.ScoutScopedRead
import java.io.IOException
import kotlinx.serialization.SerializationException
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.longOrNull
import okio.BufferedSource

internal enum class ScoutReplyProgress { Preparing, Writing }
internal class ScoutTaskNotification(val cursor: String, val progress: ScoutReplyProgress?, val terminalHint: Boolean)

internal class ScoutTaskEventStream(vault: ScoutCredentialVault, transport: ScoutHttpsReads = ScoutHttpsReads()) {
    private val reads = ScoutGuardianScopedReads(vault, transport)

    suspend fun observe(profile: ScoutEndpointProfile, watched: ScoutWatchedReply, lastID: String,
        expectedAccountSubject: String? = null, receive: (ScoutTaskNotification) -> Unit): ScoutScopedRead? {
        val task = watched.taskID ?: return null
        val cursor = lastID.takeIf { redisID(it) != null } ?: "0-0"
        return reads.stream(profile, "/api/tasks/$task/events?last_id=$cursor", expectedAccountSubject) {
            consumeScoutTaskEvents(it, watched, cursor, receive)
        }
    }
}

/** Inspect committed SSE frames only. Raw deltas and event payloads never become transcript data. */
internal fun consumeScoutTaskEvents(source: BufferedSource, watched: ScoutWatchedReply, lastID: String,
    receive: (ScoutTaskNotification) -> Unit) {
    var after = redisID(lastID) ?: StreamID(0u, 0u)
    var id = ""
    var event = ""
    val data = StringBuilder()
    var frameSize = 0
    while (!source.exhausted()) {
        val line = source.readUtf8LineStrict(65_536)
        frameSize += line.length + 1
        if (frameSize > 65_536) throw IOException("Task event frame exceeds limit")
        if (line.isEmpty()) {
            val next = redisID(id)
            if (next != null && next > after) {
                val notice = notification(id, event, data.toString(), watched)
                if (notice != null) {
                    after = next
                    receive(notice)
                    if (notice.terminalHint) return
                }
            }
            id = ""
            event = ""
            data.clear()
            frameSize = 0
            continue
        }
        val field = line.substringBefore(':')
        val value = line.substringAfter(':', "").removePrefix(" ")
        when (field) {
            "id" -> id = value
            "event" -> event = value
            "data" -> {
                if (data.isNotEmpty()) data.append('\n')
                data.append(value)
            }
        }
    }
}

private fun notification(id: String, event: String, raw: String, watched: ScoutWatchedReply): ScoutTaskNotification? {
    val terminal = event in setOf("task.completed", "task.failed", "task.cancelled")
    if (!terminal && event != "task.state") return ScoutTaskNotification(id, null, false)
    val payload = try { Json.parseToJsonElement(raw) as? JsonObject } catch (_: SerializationException) { null }
        ?: return null
    fun text(key: String) = (payload[key] as? JsonPrimitive)?.takeIf { it.isString }?.content
    val thread = (payload["thread_id"] as? JsonPrimitive)?.takeUnless { it.isString }?.longOrNull
    val turn = text("turn_id")
    if (!text("task_id").equals(watched.taskID.toString(), ignoreCase = true) || thread != watched.threadID ||
        (turn != null && !turn.equals(watched.turnID.toString(), ignoreCase = true))
    ) return null
    val progress = when (text("state")) {
        "AWAITING_FIRST_TOKEN" -> ScoutReplyProgress.Preparing
        "STREAMING" -> ScoutReplyProgress.Writing
        else -> null
    }
    return ScoutTaskNotification(id, progress, terminal)
}

private data class StreamID(val time: ULong, val sequence: ULong) : Comparable<StreamID> {
    override fun compareTo(other: StreamID) = compareValuesBy(this, other, StreamID::time, StreamID::sequence)
}

private val streamIDPattern = Regex("[0-9]{1,20}-[0-9]{1,20}")
private fun redisID(id: String): StreamID? {
    if (!streamIDPattern.matches(id)) return null
    val time = id.substringBefore('-').toULongOrNull() ?: return null
    val sequence = id.substringAfter('-').toULongOrNull() ?: return null
    return StreamID(time, sequence)
}
