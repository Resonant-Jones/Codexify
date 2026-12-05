package ai.resonantconstructs.codexify.scout.conversation

import ai.resonantconstructs.codexify.scout.connection.ScoutEndpointProfile
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.async
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.withContext

internal class ScoutFeedRow(val thread: ScoutThreadSummary, val receipt: ScoutReplyReceipt)
internal class ScoutFeedSnapshot(val rows: List<ScoutFeedRow>, val partial: Boolean)

internal class ScoutGuardianFeed(
    private val threads: (ScoutEndpointProfile) -> ScoutConversationRead<ScoutThreadPage>,
    private val receipts: (ScoutEndpointProfile, Long, Long) -> ScoutConversationRead<ScoutReplyReceiptPage>,
) {
    constructor(reads: ScoutConversationReads) : this({ reads.threads(it) }, reads::taskReceipts)

    suspend fun read(profile: ScoutEndpointProfile): ScoutConversationRead<ScoutFeedSnapshot> = coroutineScope {
        val threadPage = withContext(Dispatchers.IO) { threads(profile) }
        if (threadPage !is ScoutConversationRead.Page) return@coroutineScope threadPage.failureOnly()
        val rows = mutableListOf<ScoutFeedRow>()
        var partial = threadPage.value.nextOffset != null
        for (batch in threadPage.value.threads.chunked(3)) {
            val requests = batch.map { thread -> async(Dispatchers.IO) { readReceipts(profile, thread) } }
            for (request in requests) {
                when (val result = request.await()) {
                    is ScoutConversationRead.Page -> {
                        rows.addAll(result.value.rows)
                        partial = partial || result.value.partial
                    }
                    else -> {
                        if (result.needsFreshConnection()) {
                            requests.forEach { it.cancel() }
                            return@coroutineScope result.failureOnly()
                        }
                        partial = true
                    }
                }
            }
        }
        ScoutConversationRead.Page(ScoutFeedSnapshot(rows.distinctBy { it.thread.id to it.receipt.taskID }, partial))
    }

    private fun readReceipts(profile: ScoutEndpointProfile, thread: ScoutThreadSummary): ScoutConversationRead<ScoutFeedSnapshot> {
        val rows = mutableListOf<ScoutFeedRow>()
        var offset = 0L
        repeat(2) {
            val page = receipts(profile, thread.id, offset)
            if (page !is ScoutConversationRead.Page) {
                if (rows.isEmpty() || page.needsFreshConnection()) return page.failureOnly()
                return ScoutConversationRead.Page(ScoutFeedSnapshot(rows, partial = true))
            }
            rows += page.value.receipts.map { ScoutFeedRow(thread, it) }
            offset = page.value.nextOffset ?: return ScoutConversationRead.Page(ScoutFeedSnapshot(rows, partial = false))
        }
        return ScoutConversationRead.Page(ScoutFeedSnapshot(rows, partial = true))
    }
}
