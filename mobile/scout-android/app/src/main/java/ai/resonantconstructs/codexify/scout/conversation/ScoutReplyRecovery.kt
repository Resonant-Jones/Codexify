package ai.resonantconstructs.codexify.scout.conversation

import java.util.UUID

internal class ScoutReplyReceipt(
    val taskID: UUID, val turnID: UUID, val event: String?, val messageID: Long?,
    val state: String? = null, val reason: String? = null,
)
internal class ScoutReplyReceiptPage(val receipts: List<ScoutReplyReceipt>, val nextOffset: Long?)
internal data class ScoutWatchedReply(val threadID: Long, val taskID: UUID?, val turnID: UUID)

internal sealed interface ScoutReplyEvidence {
    object Pending : ScoutReplyEvidence
    class LocatedTask(val taskID: UUID) : ScoutReplyEvidence
    object Failed : ScoutReplyEvidence
    object Cancelled : ScoutReplyEvidence
    class Completed(val turnID: UUID, val messageID: Long?) : ScoutReplyEvidence {
        fun hasPersistedReply(messages: List<ScoutMessage>): Boolean = messages.any {
            it.role == "assistant" && if (messageID != null) it.id == messageID &&
                (it.turnID == null || it.turnID.equals(turnID.toString(), ignoreCase = true))
            else it.turnID.equals(turnID.toString(), ignoreCase = true)
        }
    }
}

internal fun scoutReplyEvidence(watched: ScoutWatchedReply, receipts: List<ScoutReplyReceipt>): ScoutReplyEvidence {
    val receipt = receipts.singleOrNull {
        it.turnID == watched.turnID && (watched.taskID == null || it.taskID == watched.taskID)
    } ?: return ScoutReplyEvidence.Pending
    return when (receipt.event) {
        "task.failed" -> ScoutReplyEvidence.Failed
        "task.cancelled" -> ScoutReplyEvidence.Cancelled
        "task.completed" -> ScoutReplyEvidence.Completed(receipt.turnID, receipt.messageID)
        else -> if (watched.taskID == null) ScoutReplyEvidence.LocatedTask(receipt.taskID) else ScoutReplyEvidence.Pending
    }
}
