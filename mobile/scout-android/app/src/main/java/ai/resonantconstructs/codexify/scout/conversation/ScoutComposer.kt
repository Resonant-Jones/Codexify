package ai.resonantconstructs.codexify.scout.conversation

import ai.resonantconstructs.codexify.scout.connection.ScoutAuthMode
import ai.resonantconstructs.codexify.scout.connection.ScoutCredentialScope
import ai.resonantconstructs.codexify.scout.connection.ScoutEndpointIdentity
import ai.resonantconstructs.codexify.scout.connection.ScoutEndpointProfile
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import java.util.UUID

internal class ScoutComposer {
    data class Scope(val endpoint: ScoutCredentialScope, val basePath: String, val mode: ScoutAuthMode, val threadID: Long?, val credentialGeneration: Long)
    enum class Phase { Idle, Recovering, RecoveryUnavailable, Saving, Saved, Requesting, Accepted, NotSent, ResponseNotSent, UncertainMessage, UncertainResponse, ReplySaved, ReplyFailed, ReplyCancelled }

    class Turn {
        var text by mutableStateOf("")
        var phase by mutableStateOf(Phase.Idle)
        var cursor = "0-0"
        var progress by mutableStateOf<ScoutReplyProgress?>(null)
        var observing by mutableStateOf(false)
        var requestedTurnID: UUID? = null
        var accepted by mutableStateOf<ScoutAcceptedTurn?>(null)
        var pendingReply: ScoutPendingReplyRef? = null
        var messageID by mutableStateOf<Long?>(null)
        val editable get() = phase in setOf(Phase.Idle, Phase.Saved, Phase.NotSent, Phase.ReplySaved, Phase.ReplyFailed, Phase.ReplyCancelled)
        val canRequest get() = editable || phase == Phase.ResponseNotSent
        val canLeave get() = phase != Phase.Saving && phase != Phase.Requesting
    }

    class Submission(val scope: Scope, val turn: Turn, val text: String)
    class Completion(val scope: Scope, val turn: Turn, val turnID: UUID)
    class Recovery(val scope: Scope, val turn: Turn)

    private val turns = mutableStateMapOf<Scope, Turn>()
    var scope by mutableStateOf<Scope?>(null)
        private set
    val current: Turn? get() = scope?.let(turns::get)

    fun select(profile: ScoutEndpointProfile?, threadID: Long?, draft: Boolean = false, credentialGeneration: Long = 0) {
        val identity = profile?.let(ScoutEndpointIdentity::from)
        scope = if (profile != null && identity != null && (threadID != null || draft)) {
            Scope(identity.scope, identity.basePath, profile.authenticationMode, threadID, credentialGeneration).also {
                if (it !in turns) turns[it] = Turn()
            }
        } else null
    }

    fun send(): Submission? {
        val selected = scope ?: return null
        val turn = current ?: return null
        if (!turn.editable || turn.text.isBlank()) return null
        turn.phase = Phase.Saving
        turn.accepted = null
        turn.requestedTurnID = null
        turn.messageID = null
        turn.pendingReply = null
        return Submission(selected, turn, turn.text)
    }

    fun saved(submission: Submission, result: ScoutTurnWrite<ScoutPersistedUserMessage>): Boolean {
        if (turns[submission.scope] !== submission.turn || submission.turn.phase != Phase.Saving) return false
        val turn = submission.turn
        when (result) {
            is ScoutTurnWrite.Confirmed -> {
                val receipt = result.receipt
                turn.text = ""
                turn.messageID = receipt.messageID
                turn.phase = Phase.Saved
                if (submission.scope.threadID == null) {
                    val promoted = submission.scope.copy(threadID = receipt.threadID)
                    turns.remove(submission.scope)
                    turns[promoted] = turn
                    if (scope == submission.scope) scope = promoted
                }
                return current === turn
            }
            is ScoutTurnWrite.NotSent, ScoutTurnWrite.InvalidInput -> turn.phase = Phase.NotSent
            is ScoutTurnWrite.Uncertain -> turn.phase = Phase.UncertainMessage
        }
        return false
    }

    fun discardUnconfirmedMessage(expected: Turn): Boolean {
        val selected = scope ?: return false
        if (turns[selected] !== expected || expected.phase != Phase.UncertainMessage) return false
        turns[selected] = Turn()
        return true
    }

    fun request(): Completion? {
        val selected = scope?.takeIf { it.threadID != null } ?: return null
        val turn = current?.takeIf { it.canRequest } ?: return null
        turn.phase = Phase.Requesting
        turn.accepted = null
        val turnID = UUID.randomUUID()
        turn.cursor = "0-0"
        turn.progress = null
        turn.requestedTurnID = turnID
        return Completion(selected, turn, turnID)
    }

    fun recovering(): Recovery? {
        val selected = scope?.takeIf { it.threadID != null } ?: return null
        val turn = current?.takeIf { it.phase == Phase.Idle || it.phase == Phase.RecoveryUnavailable } ?: return null
        turn.phase = Phase.Recovering
        return Recovery(selected, turn)
    }

    fun restored(recovery: Recovery, pending: ScoutPendingReplyRef?, unavailable: Boolean): Boolean {
        val turn = recovery.turn
        if (turns[recovery.scope] !== turn || turn.phase != Phase.Recovering) return false
        when {
            unavailable -> turn.phase = Phase.RecoveryUnavailable
            pending != null -> holdPending(turn, pending)
            else -> turn.phase = Phase.Idle
        }
        return current === turn
    }

    fun existing(completion: Completion, pending: ScoutPendingReplyRef): Boolean {
        val turn = completion.turn
        if (turns[completion.scope] !== turn || turn.phase != Phase.Requesting) return false
        holdPending(turn, pending)
        return current === turn
    }

    fun recoveryUnavailable(completion: Completion) {
        if (turns[completion.scope] === completion.turn && completion.turn.phase == Phase.Requesting) {
            completion.turn.phase = Phase.RecoveryUnavailable
        }
    }

    private fun holdPending(turn: Turn, pending: ScoutPendingReplyRef) {
        turn.accepted = null
        turn.pendingReply = pending
        turn.requestedTurnID = pending.pending.turnID
        turn.cursor = "0-0"
        turn.phase = Phase.UncertainResponse
    }

    fun watched(): ScoutWatchedReply? {
        val selected = scope ?: return null
        val turn = current ?: return null
        val threadID = selected.threadID ?: return null
        if (turn.phase != Phase.Accepted && turn.phase != Phase.UncertainResponse) return null
        return ScoutWatchedReply(threadID, turn.accepted?.taskID ?: turn.pendingReply?.pending?.taskID, turn.requestedTurnID ?: return null)
    }

    fun bindRecoveredTask(watched: ScoutWatchedReply, taskID: UUID): ScoutWatchedReply? {
        if (watched.taskID != null || watched() != watched) return null
        val turn = current ?: return null
        val reference = turn.pendingReply ?: return null
        if (reference.pending.turnID != watched.turnID) return null
        turn.pendingReply = ScoutPendingReplyRef(reference.scope, reference.pending.copy(taskID = taskID))
        return watched()
    }

    fun resolved(watched: ScoutWatchedReply, evidence: ScoutReplyEvidence, persisted: List<ScoutMessage> = emptyList()): Boolean {
        if (watched() != watched) return false
        val turn = current ?: return false
        turn.phase = when (evidence) {
            ScoutReplyEvidence.Pending, is ScoutReplyEvidence.LocatedTask -> return false
            ScoutReplyEvidence.Failed -> Phase.ReplyFailed
            ScoutReplyEvidence.Cancelled -> Phase.ReplyCancelled
            is ScoutReplyEvidence.Completed -> {
                if (!evidence.hasPersistedReply(persisted)) return false
                Phase.ReplySaved
            }
        }
        turn.progress = null
        return true
    }

    fun requested(completion: Completion, result: ScoutTurnWrite<ScoutAcceptedTurn>) {
        val turn = completion.turn
        if (turns[completion.scope] !== turn || turn.phase != Phase.Requesting) return
        when (result) {
            is ScoutTurnWrite.Confirmed -> {
                turn.accepted = result.receipt
                turn.phase = Phase.Accepted
            }
            is ScoutTurnWrite.NotSent, ScoutTurnWrite.InvalidInput -> turn.phase = Phase.ResponseNotSent
            is ScoutTurnWrite.Uncertain -> turn.phase = Phase.UncertainResponse
        }
    }
}
