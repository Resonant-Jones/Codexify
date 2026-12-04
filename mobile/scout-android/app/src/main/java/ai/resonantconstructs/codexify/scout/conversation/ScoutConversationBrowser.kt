package ai.resonantconstructs.codexify.scout.conversation

import android.app.Application
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import ai.resonantconstructs.codexify.scout.connection.ScoutAuthMode
import ai.resonantconstructs.codexify.scout.connection.ScoutCredentialException
import ai.resonantconstructs.codexify.scout.connection.ScoutEndpointProfile
import ai.resonantconstructs.codexify.scout.connection.ScoutHttpsReads
import ai.resonantconstructs.codexify.scout.connection.androidScoutCredentialVault
import ai.resonantconstructs.codexify.scout.connection.workspaceScope
import ai.resonantconstructs.codexify.scout.library.ScoutLibraryReads
import ai.resonantconstructs.codexify.scout.library.ScoutLibrarySource
import java.io.IOException
import java.util.UUID
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

internal class ScoutPages<T>(private val id: (T) -> Long) {
    var rows by mutableStateOf<List<T>>(emptyList())
        private set
    var failure by mutableStateOf<ScoutConversationRead<Nothing>?>(null)
        private set
    var nextOffset by mutableStateOf<Long?>(null)
        private set
    var loaded by mutableStateOf(false)
        private set
    private var pending by mutableStateOf<Request?>(null)
    val loading get() = pending != null

    class Request(val offset: Long)

    fun reset() {
        pending = null
        rows = emptyList()
        failure = null
        nextOffset = null
        loaded = false
    }

    fun begin(append: Boolean): Request? {
        val offset = if (append) nextOffset ?: return null else 0
        if (append && loading) return null
        if (!append) reset()
        failure = null
        return Request(offset).also { pending = it }
    }

    fun complete(request: Request, page: List<T>, next: Long?, prepend: Boolean = false) {
        if (pending !== request) return
        val merged = LinkedHashMap<Long, T>()
        if (prepend) page.forEach { merged[id(it)] = it }
        rows.forEach { merged[id(it)] = it }
        if (!prepend) page.forEach { merged[id(it)] = it }
        rows = merged.values.toList()
        nextOffset = next
        pending = null
        loaded = true
    }

    fun failed(request: Request, error: ScoutConversationRead<Nothing>) {
        if (pending !== request) return
        pending = null
        failure = error
    }

    fun replace(row: T) {
        rows = rows.map { if (id(it) == id(row)) row else it }
    }

    fun owns(request: Request) = pending === request
}

internal enum class ScoutThreadSource(val origin: String?) {
    All(null), Codexify("codexify"), OpenAI("openai"), Anthropic("anthropic"),
}

internal enum class ScoutManagementNotice { ProjectCreated, Renamed, NotSent, Uncertain }

internal class ScoutConversationBrowserState {
    var profile by mutableStateOf<ScoutEndpointProfile?>(null)
        private set
    var thread by mutableStateOf<ScoutThreadSummary?>(null)
        private set
    var credentialGeneration by mutableLongStateOf(0L)
        private set
    var drafting by mutableStateOf(false)
        private set
    val composer = ScoutComposer()
    private var management by mutableStateOf<Any?>(null)
    var managementNotice by mutableStateOf<ScoutManagementNotice?>(null)
        private set
    val turnsWorking get() = management != null || composer.current?.canLeave == false
    val threads = ScoutPages(ScoutThreadSummary::id)
    val messages = ScoutPages(ScoutMessage::id)
    var feed by mutableStateOf<ScoutConversationRead<ScoutFeedSnapshot>?>(null)
        private set
    private var feedTicket by mutableStateOf<Any?>(null)
    val feedLoading get() = feedTicket != null

    fun beginFeed(): Any? {
        if (profile == null || feedLoading) return null
        feed = null
        return Any().also { feedTicket = it }
    }

    fun completeFeed(ticket: Any, result: ScoutConversationRead<ScoutFeedSnapshot>) {
        if (feedTicket !== ticket) return
        if (result.needsFreshConnection()) {
            threads.reset()
            projects.reset()
            projectID = null
            closeThread()
        }
        feedTicket = null
        feed = result
    }

    fun clearFeed() {
        feedTicket = null
        feed = null
    }

    val projects = ScoutPages(ScoutProject::id)
    var projectID by mutableStateOf<Long?>(null)
        private set
    var source by mutableStateOf(ScoutThreadSource.All)
    var query by mutableStateOf("")

    val activeProjects: List<ScoutProject> get() = projects.rows.filter { it.archivedAt == null }

    fun selectProject(id: Long?) {
        if (id == null || activeProjects.any { it.id == id }) projectID = id
    }

    fun completeProjects(request: ScoutPages.Request, received: List<ScoutProject>) {
        if (!projects.owns(request)) return
        val general = received.firstOrNull { it.archivedAt == null && it.isGeneral }
        val normalized = received.filter { !it.isGeneral || it.id == general?.id }
        projects.complete(request, normalized, null)
        if (normalized.none { it.id == projectID && it.archivedAt == null }) projectID = general?.id
    }

    fun visibleThreads(untitled: String): List<ScoutThreadSummary> {
        val knownIDs = projects.rows.mapTo(hashSetOf()) { it.id }
        val available = activeProjects
        val general = available.firstOrNull { it.isGeneral }?.id
        val selected = projectID?.takeIf { id -> available.any { it.id == id } }
        val term = query.trim()
        return threads.rows.filter { item ->
            val bucket = item.projectID?.takeIf { it in knownIDs } ?: general
            item.archivedAt == null && (selected == null || bucket == selected) &&
                (source.origin == null || item.originSystem == source.origin) &&
                (term.isEmpty() || (item.title?.takeIf(String::isNotBlank) ?: untitled).contains(term, ignoreCase = true))
        }
    }

    fun active(selected: ScoutEndpointProfile?, generation: Long): Boolean {
        val scope = selected.workspaceScope(generation) ?: return false
        return scope == profile.workspaceScope(credentialGeneration)
    }

    fun connection(selected: ScoutEndpointProfile?, generation: Long = 0) {
        if (active(selected, generation) || (profile == null && selected == null && credentialGeneration == generation)) return
        // Retain the request profile snapshot across display edits so existing result guards stay valid.
        profile = selected
        credentialGeneration = generation
        management = null
        managementNotice = null
        clearFeed()
        threads.reset()
        projects.reset()
        projectID = null
        source = ScoutThreadSource.All
        query = ""
        closeThread()
    }

    fun openThread(selected: ScoutThreadSummary) {
        if (profile == null) return
        val fromFeed = (feed as? ScoutConversationRead.Page)?.value?.rows?.any { it.thread.id == selected.id } == true
        if (!fromFeed && threads.rows.none { it.id == selected.id }) return
        if (thread?.id == selected.id || turnsWorking) return
        messages.reset()
        drafting = false
        thread = selected
        composer.select(profile, selected.id, credentialGeneration = credentialGeneration)
    }

    fun openDraft() {
        if (profile == null || turnsWorking) return
        messages.reset()
        thread = null
        drafting = true
        composer.select(profile, null, draft = true, credentialGeneration = credentialGeneration)
    }

    fun promote(receipt: ScoutPersistedUserMessage, projectID: Long?) {
        drafting = false
        thread = ScoutThreadSummary(receipt.threadID, null, null, projectID, "codexify", null, null, null)
        messages.reset()
    }

    fun closeThread() {
        drafting = false
        thread = null
        messages.reset()
        composer.select(null, null)
    }

    fun beginManagement(): Any? {
        if (profile == null || turnsWorking) return null
        managementNotice = null
        return Any().also { management = it }
    }

    fun finishManagement(ticket: Any, result: ScoutManagementNotice): Boolean {
        if (management !== ticket) return false
        management = null
        managementNotice = result
        return true
    }

    fun projectCreated(receipt: ScoutProject) {
        projects.reset()
        projectID = receipt.id
        query = ""
    }

    fun threadRenamed(threadID: Long, title: String) {
        val current = thread?.takeIf { it.id == threadID } ?: return
        val renamed = ScoutThreadSummary(current.id, title, current.summary, current.projectID, current.originSystem,
            current.archivedAt, current.createdAt, current.updatedAt)
        thread = renamed
        threads.replace(renamed)
    }

    fun <T> reject(pages: ScoutPages<T>, request: ScoutPages.Request, error: ScoutConversationRead<Nothing>) {
        if (!pages.owns(request)) return
        if (error.needsFreshConnection()) {
            management = null
            managementNotice = null
            threads.reset()
            projects.reset()
            projectID = null
            clearFeed()
            closeThread()
            threads.begin(append = false)?.let { threads.failed(it, error) }
        } else pages.failed(request, error)
    }
}

internal class ScoutConversationBrowser(application: Application, createTransport: () -> ScoutHttpsReads) : AndroidViewModel(application) {
    constructor(application: Application) : this(application, { ScoutHttpsReads() })

    private val vault by lazy { androidScoutCredentialVault(application) }
    private val inspector by lazy { ScoutInspectorReads(vault, createTransport()) }
    private val reads by lazy { ScoutConversationReads(vault, createTransport()) }
    private val feedReader by lazy { ScoutGuardianFeed(reads) }
    private var feedJob: Job? = null
    private val events by lazy { ScoutTaskEventStream(vault, createTransport()) }
    private val replyJournal by lazy { androidScoutReplyJournal(application) }
    private val writes by lazy { ScoutTurnWrites(vault, createTransport()) }
    private val widgetReads by lazy { ScoutLibraryReads(vault, createTransport()) }
    val state = ScoutConversationBrowserState()
    private var foreground = false
    private var replyJob: Job? = null
    private var observationRevision = 0L

    suspend fun inspectorDocuments(profile: ScoutEndpointProfile, id: Long) =
        withContext(Dispatchers.IO) { inspector.documents(profile, id) }

    suspend fun inspectorTrace(profile: ScoutEndpointProfile, id: Long) =
        withContext(Dispatchers.IO) { inspector.trace(profile, id) }

    suspend fun inspectorTasks(profile: ScoutEndpointProfile, id: Long, offset: Long) =
        withContext(Dispatchers.IO) { reads.taskReceipts(profile, id, offset) }

    suspend fun inspectorDocument(profile: ScoutEndpointProfile, id: String, preview: Boolean) =
        withContext(Dispatchers.IO) { inspector.document(profile, id, preview) }

    suspend fun widgetTargets(profile: ScoutEndpointProfile, offset: Long) =
        withContext(Dispatchers.IO) { widgetReads.page(profile, ScoutLibrarySource.Widgets, offset) }

    suspend fun saveWidget(profile: ScoutEndpointProfile, generation: Long, source: ScoutWidgetSource,
        message: ScoutMessage, destination: ScoutWidgetDestination): ScoutTurnWrite<ScoutSavedWidgetReceipt> {
        fun ownsSource() = state.active(profile, generation) &&
            state.thread?.id == source.threadID && state.messages.rows.any {
                it.id == source.messageID && it.role == "assistant" && it.content == message.content
            }
        if (!ownsSource()) return ScoutTurnWrite.InvalidInput
        val receipt = withContext(Dispatchers.IO) { writes.saveWidget(profile, source, destination) }
        return if (ownsSource()) receipt else ScoutTurnWrite.Uncertain()
    }

    fun setForeground(visible: Boolean) {
        foreground = visible
        if (visible) checkReply() else stopObservation()
    }

    private fun stopObservation() {
        observationRevision++
        replyJob?.cancel()
        replyJob = null
        state.composer.current?.observing = false
    }

    fun connect(profile: ScoutEndpointProfile, credentialGeneration: Long = 0, loadConversation: Boolean = true) {
        if (state.active(profile, credentialGeneration)) return
        stopObservation()
        leaveFeed()
        state.connection(profile, credentialGeneration)
        if (loadConversation) {
            loadProjects()
            loadThreads()
        }
    }

    fun exit() {
        stopObservation()
        leaveFeed()
        state.connection(null)
    }

    fun loadFeed() {
        val profile = state.profile ?: return
        val ticket = state.beginFeed() ?: return
        feedJob = viewModelScope.launch {
            state.completeFeed(ticket, feedReader.read(profile))
        }
    }

    fun openFeedThread(thread: ScoutThreadSummary) {
        open(thread)
        if (state.thread?.id != thread.id) return
        leaveFeed()
        loadProjects()
        loadThreads(keepSelection = true)
    }

    fun leaveFeed() {
        feedJob?.cancel()
        feedJob = null
        state.clearFeed()
    }

    fun closeThread() {
        if (state.turnsWorking) return
        stopObservation()
        state.closeThread()
    }

    fun createProject(name: String) = manage(ScoutManagementNotice.ProjectCreated,
        operation = { writes.createProject(it, name) }) { receipt ->
        state.projectCreated(receipt)
        loadProjects()
        loadThreads(keepSelection = true)
    }

    fun renameThread(name: String) {
        val threadID = state.thread?.id ?: return
        manage(ScoutManagementNotice.Renamed, operation = { writes.renameThread(it, threadID, name) }) { title ->
            state.threadRenamed(threadID, title)
            loadThreads(keepSelection = true)
        }
    }

    private fun <T> manage(success: ScoutManagementNotice, operation: (ScoutEndpointProfile) -> ScoutTurnWrite<T>,
        publish: (T) -> Unit) {
        val profile = state.profile ?: return
        val ticket = state.beginManagement() ?: return
        viewModelScope.launch {
            val result = withContext(Dispatchers.IO) { operation(profile) }
            val notice = when (result) {
                is ScoutTurnWrite.Confirmed -> success
                is ScoutTurnWrite.NotSent, ScoutTurnWrite.InvalidInput -> ScoutManagementNotice.NotSent
                is ScoutTurnWrite.Uncertain -> ScoutManagementNotice.Uncertain
            }
            if (state.finishManagement(ticket, notice) && result is ScoutTurnWrite.Confirmed) publish(result.receipt)
        }
    }

    fun newDraft() {
        if (state.turnsWorking) return
        stopObservation()
        state.openDraft()
    }

    fun send(requestReply: Boolean) {
        if (state.turnsWorking) return
        val profile = state.profile ?: return
        val submission = state.composer.send() ?: return
        val projectID = state.projectID.takeIf { submission.scope.threadID == null }
        viewModelScope.launch {
            val result = withContext(Dispatchers.IO) {
                writes.send(profile, submission.text, submission.scope.threadID, projectID)
            }
            if (!state.composer.saved(submission, result) || state.profile != profile) return@launch
            val receipt = (result as ScoutTurnWrite.Confirmed).receipt
            if (receipt.createdThread) {
                state.promote(receipt, projectID)
                loadThreads(keepSelection = true)
            }
            loadMessages()
            if (requestReply) requestReply()
        }
    }

    fun requestReply() {
        if (state.turnsWorking) return
        val profile = state.profile ?: return
        val completion = state.composer.request() ?: return
        val threadID = completion.scope.threadID ?: return
        viewModelScope.launch {
            val claimed = withContext(Dispatchers.IO) {
                replyStorage {
                    val scope = replyScope(profile, threadID)
                    scope to replyJournal.claim(scope, completion.turnID)
                }
            }
            if (claimed == null) {
                state.composer.recoveryUnavailable(completion)
                return@launch
            }
            val (scope, claim) = claimed
            if (claim is ScoutReplyClaim.Existing) {
                if (state.composer.existing(completion, ScoutPendingReplyRef(scope, claim.pending))) checkReply()
                return@launch
            }
            if (state.profile != profile || state.composer.current !== completion.turn) {
                withContext(Dispatchers.IO) { replyStorage { replyJournal.clear(scope, completion.turnID) } }
                return@launch
            }
            completion.turn.pendingReply = ScoutPendingReplyRef(scope, ScoutPendingReply(completion.turnID))
            var cleared = false
            val result = withContext(Dispatchers.IO) {
                val write = writes.complete(profile, threadID, completion.turnID, expectedAccountSubject = scope.accountSubject)
                when (write) {
                    is ScoutTurnWrite.Confirmed -> replyStorage {
                        replyJournal.accepted(scope, completion.turnID, write.receipt.taskID)
                    }
                    is ScoutTurnWrite.NotSent, ScoutTurnWrite.InvalidInput -> {
                        cleared = replyStorage { replyJournal.clear(scope, completion.turnID) } == true
                    }
                    is ScoutTurnWrite.Uncertain -> Unit
                }
                write
            }
            if (cleared) completion.turn.pendingReply = null
            else if (result is ScoutTurnWrite.NotSent || result is ScoutTurnWrite.InvalidInput) {
                state.composer.recoveryUnavailable(completion)
                return@launch
            }
            state.composer.requested(completion, result)
            if (state.composer.current === completion.turn) checkReply()
        }
    }

    fun open(thread: ScoutThreadSummary) {
        if (state.thread?.id == thread.id || state.turnsWorking) return
        stopObservation()
        state.openThread(thread)
        loadMessages()
        recoverReply()
    }

    fun recoverReply() {
        val profile = state.profile ?: return
        val recovery = state.composer.recovering()
        if (recovery == null) {
            checkReply()
            return
        }
        val threadID = recovery.scope.threadID ?: return
        viewModelScope.launch {
            val recovered = withContext(Dispatchers.IO) {
                replyStorage {
                    val scope = replyScope(profile, threadID)
                    scope to replyJournal.read(scope)
                }
            }
            val pending = recovered?.let { (scope, entry) -> entry?.let { ScoutPendingReplyRef(scope, it) } }
            if (state.composer.restored(recovery, pending, unavailable = recovered == null)) checkReply()
        }
    }

    private fun replyScope(profile: ScoutEndpointProfile, threadID: Long): ScoutReplyJournalScope {
        val subject = if (profile.authenticationMode == ScoutAuthMode.remoteSession) vault.loadSession(profile)?.userID else null
        return ScoutReplyJournalScope.from(profile, threadID, subject) ?: throw IOException("Reply scope unavailable")
    }

    private inline fun <T> replyStorage(operation: () -> T): T? = try {
        operation()
    } catch (_: IOException) {
        null
    } catch (_: ScoutCredentialException) {
        null
    }

    fun checkReply() {
        val profile = state.profile ?: return
        val initial = state.composer.watched() ?: return
        val turn = state.composer.current ?: return
        if (!foreground || turn.observing) return
        turn.observing = true
        val revision = ++observationRevision
        replyJob = viewModelScope.launch {
            val observer = this
            suspend fun observe(watched: ScoutWatchedReply) {
                if (watched.taskID != null && isCurrent(profile, turn, watched)) {
                    events.observe(profile, watched, turn.cursor, turn.pendingReply?.scope?.accountSubject) { notice ->
                        observer.launch {
                            if (observationRevision == revision && isCurrent(profile, turn, watched)) {
                                turn.cursor = notice.cursor
                                notice.progress?.let { turn.progress = it }
                            }
                        }
                    }
                }
            }
            try {
                var watched = initial
                observe(watched)
                val delays = listOf(0L, 1_000, 2_000, 4_000, 8_000, 10_000, 10_000, 10_000, 10_000)
                for (pause in delays) {
                    delay(pause)
                    if (!isCurrent(profile, turn, watched)) break
                    val evidence = findReply(profile, turn, watched) ?: break
                    if (!isCurrent(profile, turn, watched)) break
                    when (evidence) {
                        is ScoutReplyEvidence.LocatedTask -> {
                            watched = bindRecoveredTask(profile, turn, watched, evidence.taskID) ?: break
                            observe(watched)
                        }
                        is ScoutReplyEvidence.Completed -> if (readBackReply(profile, turn, watched, evidence)) break
                        ScoutReplyEvidence.Failed, ScoutReplyEvidence.Cancelled ->
                            if (settleReply(profile, turn, watched, evidence)) break
                        ScoutReplyEvidence.Pending -> Unit
                    }
                }
            } finally {
                if (observationRevision == revision) turn.observing = false
            }
        }
    }

    private fun isCurrent(profile: ScoutEndpointProfile, turn: ScoutComposer.Turn, watched: ScoutWatchedReply) =
        foreground && state.profile == profile && state.composer.current === turn && state.composer.watched() == watched

    private suspend fun bindRecoveredTask(profile: ScoutEndpointProfile, turn: ScoutComposer.Turn,
        watched: ScoutWatchedReply, taskID: UUID): ScoutWatchedReply? {
        val reference = turn.pendingReply ?: return null
        val stored = withContext(Dispatchers.IO) {
            replyStorage { replyJournal.accepted(reference.scope, watched.turnID, taskID) } == true
        }
        if (!stored || !isCurrent(profile, turn, watched)) return null
        return state.composer.bindRecoveredTask(watched, taskID)
    }

    private suspend fun findReply(profile: ScoutEndpointProfile, turn: ScoutComposer.Turn, watched: ScoutWatchedReply):
        ScoutReplyEvidence? {
        var offset = 0L
        val found = mutableListOf<ScoutReplyReceipt>()
        repeat(8) {
            if (!isCurrent(profile, turn, watched)) return null
            val receipt = withContext(Dispatchers.IO) { reads.taskReceipts(profile, watched.threadID, offset, turn.pendingReply?.scope?.accountSubject) }
            if (!isCurrent(profile, turn, watched)) return null
            if (receipt !is ScoutConversationRead.Page) {
                if (receipt.needsFreshConnection()) {
                    discardConnectionReadback(receipt.failureOnly())
                    return null
                }
                if (receipt is ScoutConversationRead.HttpFailure && receipt.status in setOf(400, 404, 422)) return null
                return ScoutReplyEvidence.Pending
            }
            found += receipt.value.receipts.filter { it.turnID == watched.turnID &&
                (watched.taskID == null || it.taskID == watched.taskID) }
            if (watched.taskID != null && found.isNotEmpty()) return scoutReplyEvidence(watched, found)
            offset = receipt.value.nextOffset ?: return scoutReplyEvidence(watched, found)
        }
        return ScoutReplyEvidence.Pending
    }

    private suspend fun readBackReply(profile: ScoutEndpointProfile, turn: ScoutComposer.Turn, watched: ScoutWatchedReply,
        evidence: ScoutReplyEvidence.Completed): Boolean {
        if (evidence.hasPersistedReply(state.messages.rows)) {
            return settleReply(profile, turn, watched, evidence, state.messages.rows)
        }
        var olderBefore: Long? = null
        var messages = emptyList<ScoutMessage>()
        repeat(20) {
            if (!isCurrent(profile, turn, watched)) return false
            val result = withContext(Dispatchers.IO) { reads.transcript(profile, watched.threadID, olderBefore, turn.pendingReply?.scope?.accountSubject) }
            if (!isCurrent(profile, turn, watched)) return false
            if (result !is ScoutConversationRead.Page) {
                if (result.needsFreshConnection()) discardConnectionReadback(result.failureOnly())
                return false
            }
            messages = (result.value.messages + messages).distinctBy { it.id }
            if (evidence.hasPersistedReply(result.value.messages)) {
                val page = state.messages.begin(append = false) ?: return false
                state.messages.complete(page, messages, result.value.nextOffset)
                return settleReply(profile, turn, watched, evidence, result.value.messages)
            }
            olderBefore = result.value.nextOffset ?: return false
        }
        return false
    }

    private suspend fun settleReply(profile: ScoutEndpointProfile, turn: ScoutComposer.Turn, watched: ScoutWatchedReply,
        evidence: ScoutReplyEvidence, persisted: List<ScoutMessage> = emptyList()): Boolean {
        if (!isCurrent(profile, turn, watched) ||
            (evidence is ScoutReplyEvidence.Completed && !evidence.hasPersistedReply(persisted))
        ) return false
        val reference = turn.pendingReply
        if (reference != null) {
            val cleared = withContext(Dispatchers.IO) {
                replyStorage { replyJournal.clear(reference.scope, watched.turnID) } == true
            }
            if (!cleared || !isCurrent(profile, turn, watched)) return false
        }
        val resolved = state.composer.resolved(watched, evidence, persisted)
        if (resolved) turn.pendingReply = null
        return resolved
    }

    private fun discardConnectionReadback(error: ScoutConversationRead<Nothing>) {
        val request = state.messages.begin(append = false) ?: return
        state.reject(state.messages, request, error)
    }

    fun loadProjects() {
        val profile = state.profile ?: return
        val pages = state.projects
        if (pages.loading) return
        val request = pages.begin(append = false) ?: return
        viewModelScope.launch {
            when (val result = withContext(Dispatchers.IO) { reads.projects(profile) }) {
                is ScoutConversationRead.Page -> state.completeProjects(request, result.value)
                else -> state.reject(pages, request, result.failureOnly())
            }
        }
    }

    fun loadThreads(append: Boolean = false, keepSelection: Boolean = false) {
        val profile = state.profile ?: return
        val pages = state.threads
        val initial = pages.begin(append) ?: return
        if (!append && !keepSelection) closeThread()
        viewModelScope.launch {
            var request = initial
            while (pages.owns(request)) {
                when (val result = withContext(Dispatchers.IO) { reads.threads(profile, request.offset) }) {
                    is ScoutConversationRead.Page -> {
                        if (!pages.owns(request)) break
                        pages.complete(request, result.value.threads, result.value.nextOffset)
                        request = pages.begin(append = true) ?: break
                    }
                    else -> {
                        state.reject(pages, request, result.failureOnly())
                        break
                    }
                }
            }
        }
    }

    fun loadMessages(append: Boolean = false) {
        val profile = state.profile ?: return
        val thread = state.thread ?: return
        val pages = state.messages
        val request = pages.begin(append) ?: return
        viewModelScope.launch {
            when (val result = withContext(Dispatchers.IO) {
                reads.transcript(profile, thread.id, request.offset.takeIf { append })
            }) {
                is ScoutConversationRead.Page -> pages.complete(
                    request, result.value.messages, result.value.nextOffset, prepend = append,
                )
                else -> state.reject(pages, request, result.failureOnly())
            }
        }
    }

}

internal fun ScoutConversationRead<*>.failureOnly(): ScoutConversationRead<Nothing> = when (val failure = this) {
        is ScoutConversationRead.Page -> error("Expected a read failure")
        is ScoutConversationRead.CustodyFailure -> ScoutConversationRead.CustodyFailure(failure.reason)
        is ScoutConversationRead.HttpFailure -> ScoutConversationRead.HttpFailure(failure.status)
        is ScoutConversationRead.Rejected -> ScoutConversationRead.Rejected(failure.reason)
        ScoutConversationRead.CredentialsChanged -> ScoutConversationRead.CredentialsChanged
        ScoutConversationRead.InvalidRequest -> ScoutConversationRead.InvalidRequest
        ScoutConversationRead.InvalidResponse -> ScoutConversationRead.InvalidResponse
        ScoutConversationRead.Unavailable -> ScoutConversationRead.Unavailable
    }

internal fun ScoutConversationRead<*>.needsFreshConnection(): Boolean =
    this is ScoutConversationRead.Rejected || this is ScoutConversationRead.CustodyFailure ||
        this is ScoutConversationRead.CredentialsChanged ||
        (this is ScoutConversationRead.HttpFailure && status in setOf(401, 403))
