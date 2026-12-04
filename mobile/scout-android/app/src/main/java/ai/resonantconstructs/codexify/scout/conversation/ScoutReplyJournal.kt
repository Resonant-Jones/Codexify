package ai.resonantconstructs.codexify.scout.conversation

import ai.resonantconstructs.codexify.scout.connection.ScoutAuthMode
import ai.resonantconstructs.codexify.scout.connection.ScoutEndpointIdentity
import ai.resonantconstructs.codexify.scout.connection.ScoutEndpointProfile
import android.content.Context
import android.util.AtomicFile
import java.io.File
import java.io.FileNotFoundException
import java.io.IOException
import java.security.MessageDigest
import java.util.UUID
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonPrimitive

private const val MAX_RECORD_BYTES = 75

internal class ScoutReplyJournalScope private constructor(val key: String, val accountSubject: String?) {
    companion object {
        fun from(profile: ScoutEndpointProfile, threadID: Long, subject: String?): ScoutReplyJournalScope? {
            val endpoint = ScoutEndpointIdentity.from(profile) ?: return null
            val remote = profile.authenticationMode == ScoutAuthMode.remoteSession
            if (threadID <= 0 || (remote && subject.isNullOrBlank()) || (!remote && subject != null)) return null
            val parts = JsonArray(listOf(profile.id.toString(), endpoint.scope.origin, endpoint.basePath.removeSuffix("/"),
                profile.authenticationMode.name, threadID.toString(), subject.orEmpty()).map(::JsonPrimitive))
            val key = MessageDigest.getInstance("SHA-256").digest(parts.toString().encodeToByteArray())
                .joinToString("") { "%02x".format(it) }
            return ScoutReplyJournalScope(key, subject)
        }
    }
}

internal data class ScoutPendingReply(val turnID: UUID, val taskID: UUID? = null)
internal class ScoutPendingReplyRef(val scope: ScoutReplyJournalScope, val pending: ScoutPendingReply)

internal interface ScoutReplyJournalFiles {
    fun read(key: String): ByteArray?
    fun write(key: String, bytes: ByteArray)
    fun delete(key: String)
}

internal sealed interface ScoutReplyClaim {
    object Added : ScoutReplyClaim
    class Existing(val pending: ScoutPendingReply) : ScoutReplyClaim
}

/** Crash recovery locators only. Task and message disposition always comes from Guardian. */
internal class ScoutReplyJournal(private val files: ScoutReplyJournalFiles) {
    fun read(scope: ScoutReplyJournalScope): ScoutPendingReply? = synchronized(lock) { readRecord(scope.key) }

    fun claim(scope: ScoutReplyJournalScope, turnID: UUID): ScoutReplyClaim = synchronized(lock) {
        val current = readRecord(scope.key)
        if (current != null) return@synchronized ScoutReplyClaim.Existing(current)
        writeRecord(scope.key, ScoutPendingReply(turnID))
        ScoutReplyClaim.Added
    }

    fun accepted(scope: ScoutReplyJournalScope, turnID: UUID, taskID: UUID): Boolean = synchronized(lock) {
        val record = readRecord(scope.key) ?: return@synchronized false
        if (record.turnID != turnID || (record.taskID != null && record.taskID != taskID)) return@synchronized false
        writeRecord(scope.key, ScoutPendingReply(turnID, taskID))
        true
    }

    fun clear(scope: ScoutReplyJournalScope, turnID: UUID): Boolean = synchronized(lock) {
        val record = readRecord(scope.key) ?: return@synchronized true
        if (record.turnID != turnID) return@synchronized false
        files.delete(scope.key)
        if (readRecord(scope.key) != null) throw IOException("Pending reply was not cleared")
        true
    }

    private fun readRecord(key: String): ScoutPendingReply? {
        val bytes = files.read(key) ?: return null
        if (bytes.size > MAX_RECORD_BYTES) throw IOException("Invalid pending reply")
        val fields = bytes.toString(Charsets.US_ASCII).split('\n')
        if (fields.size != 3 || fields[0] != "1") throw IOException("Invalid pending reply")
        val turn = uuid(fields[1])
        val task = fields[2].takeIf(String::isNotEmpty)?.let(::uuid)
        return ScoutPendingReply(turn, task)
    }

    private fun writeRecord(key: String, reply: ScoutPendingReply) {
        files.write(key, "1\n${reply.turnID}\n${reply.taskID?.toString().orEmpty()}".encodeToByteArray())
        if (readRecord(key) != reply) throw IOException("Pending reply could not be verified")
    }

    private fun uuid(value: String): UUID = try {
        UUID.fromString(value).also { if (it.toString() != value) throw IOException("Invalid pending reply") }
    } catch (_: IllegalArgumentException) {
        throw IOException("Invalid pending reply")
    }

    private companion object { val lock = Any() }
}

internal fun androidScoutReplyJournal(context: Context): ScoutReplyJournal {
    val directory = File(context.applicationContext.noBackupFilesDir, "scout-pending-replies")
    return ScoutReplyJournal(object : ScoutReplyJournalFiles {
        private fun file(key: String) = AtomicFile(File(directory, key))

        override fun read(key: String): ByteArray? {
            val record = file(key)
            return try {
                record.openRead().use {
                    if (it.channel.size() > MAX_RECORD_BYTES.toLong()) throw IOException("Invalid pending reply")
                    it.readBytes()
                }
            } catch (error: FileNotFoundException) {
                if (listOf("", ".bak", ".new").any { File(record.baseFile.path + it).exists() }) throw error
                null
            }
        }

        override fun write(key: String, bytes: ByteArray) {
            val record = file(key)
            val output = record.startWrite()
            try {
                output.write(bytes)
                output.fd.sync()
            } catch (error: IOException) {
                record.failWrite(output)
                throw error
            }
            record.finishWrite(output)
        }

        override fun delete(key: String) { file(key).delete() }
    })
}
