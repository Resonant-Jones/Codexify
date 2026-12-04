package ai.resonantconstructs.codexify.scout

import ai.resonantconstructs.codexify.scout.connection.ScoutAccountSession
import ai.resonantconstructs.codexify.scout.connection.ScoutAuthMode
import ai.resonantconstructs.codexify.scout.connection.ScoutConnectionSettings
import ai.resonantconstructs.codexify.scout.connection.ScoutEndpointIdentity
import ai.resonantconstructs.codexify.scout.connection.ScoutEndpointProfile
import ai.resonantconstructs.codexify.scout.connection.ScoutHttpsReads
import ai.resonantconstructs.codexify.scout.connection.ScoutProfileLoad
import ai.resonantconstructs.codexify.scout.connection.ScoutProfileSave
import ai.resonantconstructs.codexify.scout.connection.ScoutReadResult
import ai.resonantconstructs.codexify.scout.connection.ScoutTransport
import ai.resonantconstructs.codexify.scout.connection.androidScoutCredentialVault
import ai.resonantconstructs.codexify.scout.connection.androidScoutEndpointProfileStore
import ai.resonantconstructs.codexify.scout.conversation.ScoutComposer
import ai.resonantconstructs.codexify.scout.conversation.ScoutConversationBrowser
import ai.resonantconstructs.codexify.scout.conversation.ScoutManagementNotice
import ai.resonantconstructs.codexify.scout.conversation.ScoutPendingReply
import ai.resonantconstructs.codexify.scout.conversation.ScoutReplyJournalScope
import ai.resonantconstructs.codexify.scout.conversation.ScoutTurnWrite
import ai.resonantconstructs.codexify.scout.conversation.ScoutTurnWrites
import ai.resonantconstructs.codexify.scout.conversation.ScoutThreadShortcuts
import ai.resonantconstructs.codexify.scout.conversation.androidScoutReplyJournal
import ai.resonantconstructs.codexify.scout.design.ScoutAppearance
import ai.resonantconstructs.codexify.scout.design.ScoutTokenTheme
import ai.resonantconstructs.codexify.scout.library.ScoutLibraryModel
import ai.resonantconstructs.codexify.scout.library.decodeScoutLibraryImage
import ai.resonantconstructs.codexify.scout.ui.ScoutConnectionRoot
import ai.resonantconstructs.codexify.scout.ui.ScoutConversationScreen
import android.app.Activity
import android.app.Application
import android.app.KeyguardManager
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.Rect
import android.os.Bundle
import android.os.ParcelFileDescriptor
import android.os.Process
import android.util.AtomicFile
import android.util.Base64
import android.view.accessibility.AccessibilityNodeInfo
import androidx.activity.compose.setContent
import androidx.compose.ui.graphics.toPixelMap
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.test.ComposeTimeoutException
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.assertIsEnabled
import androidx.compose.ui.test.captureToImage
import androidx.compose.ui.test.hasContentDescription
import androidx.compose.ui.test.hasAnyAncestor
import androidx.compose.ui.test.hasAnyDescendant
import androidx.compose.ui.test.hasClickAction
import androidx.compose.ui.test.hasScrollToIndexAction
import androidx.compose.ui.test.hasContentDescription
import androidx.compose.ui.test.hasSetTextAction
import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.isDialog
import androidx.compose.ui.test.isDisplayed
import androidx.compose.ui.test.isSelectable
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.compose.ui.test.onAllNodesWithText
import androidx.compose.ui.test.onAllNodesWithTag
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.onNodeWithContentDescription
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollTo
import androidx.compose.ui.test.performScrollToKey
import androidx.compose.ui.test.performScrollToNode
import androidx.compose.ui.test.performSemanticsAction
import androidx.compose.ui.test.performTextInput
import androidx.compose.ui.test.performTextReplacement
import androidx.compose.ui.test.printToString
import androidx.compose.ui.text.AnnotatedString
import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.ViewModelStore
import androidx.test.platform.app.InstrumentationRegistry
import java.io.ByteArrayOutputStream
import java.io.File
import java.net.Proxy
import java.security.cert.CertificateFactory
import java.security.cert.X509Certificate
import java.util.UUID
import java.util.concurrent.ConcurrentLinkedQueue
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicInteger
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.boolean
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.long
import kotlinx.serialization.json.put
import okhttp3.ConnectionPool
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.HttpUrl.Companion.toHttpUrl
import okhttp3.MultipartBody
import okhttp3.OkHttpClient
import okhttp3.Protocol
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import okhttp3.Response
import okhttp3.ResponseBody.Companion.toResponseBody
import okhttp3.tls.HandshakeCertificates
import okio.Buffer
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Assume.assumeTrue
import org.junit.Rule
import org.junit.Test

class ScoutGuardianAccountDeviceTest {
    @get:Rule
    val compose = createAndroidComposeRule<MainActivity>()

    @Test
    fun savesAndReopensAnAccountOwnedTranscriptAgainstGuardian() {
        val args = InstrumentationRegistry.getArguments()
        val port = args.getString("scout_guardian_port")?.toInt()
        assumeTrue("Run through tools/qualify_guardian_account.py", port != null)
        val base = "https://127.0.0.1:${checkNotNull(port)}"

        val (auth, transport) = fixtureTransport(checkNotNull(args.getString("scout_guardian_certificate")))

        val profileA = ScoutEndpointProfile(UUID.randomUUID(), "Fixture A", base, ScoutTransport.custom, ScoutAuthMode.remoteSession)
        val profileB = profileA.copy(id = UUID.randomUUID(), name = "Fixture B")
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        val vault = androidScoutCredentialVault(context)
        val originalStore = ViewModelStore()
        val reopenedStore = ViewModelStore()
        try {
            val anonymous = Request.Builder().url("$base/api/chat/threads?limit=50&offset=0").build()
            auth.newCall(anonymous).execute().use { assertEquals(401, it.code) }

            val accountA = fixtureLogin(auth, profileA, "a")
            val accountB = fixtureLogin(auth, profileB, "b")
            vault.saveSession(profileA, accountA)
            vault.saveSession(profileB, accountB)

            val browser = mount(originalStore, profileA, transport)
            awaitText("What’s on your mind?")

            val editor = hasSetTextAction() and hasContentDescription("Message Guardian")
            compose.onNode(editor).performTextInput(MESSAGE)
            compose.messageOption("Save message only").performClick()
            awaitText("Guardian saved the message.")
            val thread = compose.runOnIdle { checkNotNull(browser.state.thread).id }
            val message = awaitPersistedMessage(browser)

            val forbidden = transport.get(profileB, profileB.id, "$base/api/chat/$thread/messages?limit=50&offset=0",
                profileB.authenticationMode, session = accountB)
            assertEquals(403, (forbidden as ScoutReadResult.Response).status)

            mount(originalStore, profileB, transport)
            awaitText("What’s on your mind?")
            compose.waitUntil(timeoutMillis = 10_000) {
                compose.runOnIdle { browser.state.threads.loaded }
            }
            compose.runOnIdle {
                assertNull(browser.state.thread)
                assertFalse(browser.state.threads.rows.any { it.id == thread })
            }
            compose.onNodeWithText(MESSAGE).assertDoesNotExist()

            compose.runOnIdle { originalStore.clear() }
            compose.activityRule.scenario.recreate()
            val reopened = mount(reopenedStore, profileA, transport)
            compose.waitUntil(timeoutMillis = 10_000) {
                compose.runOnIdle { reopened.state.threads.rows.any { it.id == thread } }
            }
            compose.openScoutDrawer()
            compose.onNode(hasScrollToIndexAction() and hasAnyDescendant(hasText("Threads")))
                .performScrollToKey(thread)
            compose.onNodeWithText(TITLE).performClick()
            compose.awaitScoutTranscript()
            assertEquals(message, awaitPersistedMessage(reopened))
            compose.onNodeWithTag("guardian-transcript")
                .performScrollToKey(message)
            compose.onNodeWithText(MESSAGE).assertIsDisplayed()
        } finally {
            compose.runOnIdle {
                originalStore.clear()
                reopenedStore.clear()
            }
            vault.removeSession(profileA)
            vault.removeSession(profileB)
            assertNull(vault.loadSession(profileA))
            assertNull(vault.loadSession(profileB))
        }
    }

    @Test
    fun managesOwnedProjectsAndThreadTitlesThroughGuardian() {
        val args = InstrumentationRegistry.getArguments()
        assumeTrue("Run through tools/qualify_guardian_account.py --management",
            args.getString("scout_guardian_management") == "true")
        val port = checkNotNull(args.getString("scout_guardian_port")).toInt()
        val owner = ScoutEndpointProfile(UUID.randomUUID(), "Management owner", "https://127.0.0.1:$port",
            ScoutTransport.custom, ScoutAuthMode.remoteSession)
        val other = owner.copy(id = UUID.randomUUID(), name = "Other management account")
        val vault = androidScoutCredentialVault(InstrumentationRegistry.getInstrumentation().targetContext)
        val (auth, initialTransport) = fixtureTransport(checkNotNull(args.getString("scout_guardian_certificate")))
        val store = ViewModelStore()

        try {
            val account = fixtureLogin(auth, owner, "management-owner")
            val otherAccount = fixtureLogin(auth, other, "management-other")
            vault.saveSession(owner, account)
            vault.saveSession(other, otherAccount)
            val writes = ScoutTurnWrites(vault, initialTransport)
            val referenceName = "Scout reference drawer"
            val referenceTitle = "Scout reference thread"
            val reference = (writes.createProject(owner, referenceName) as ScoutTurnWrite.Confirmed).receipt.id
            val referenceThread = (writes.send(owner, referenceTitle, null, reference) as ScoutTurnWrite.Confirmed)
                .receipt.threadID

            val projectName = "Scout management cabinet"
            val message = "Scout management first message"
            val renamed = "Scout revised ledger"
            val requests = ConcurrentLinkedQueue<Pair<String, String>>()
            val wrongSelectors = AtomicBoolean(false)
            // This case uses fresh TLS connections through adb reverse for each management read.
            val managementClient = auth.newBuilder().connectionPool(ConnectionPool(0, 1, TimeUnit.SECONDS))
            val transport = ScoutHttpsReads(managementClient.addInterceptor { chain ->
                val request = chain.request()
                val path = request.url.encodedPath
                val field = when {
                    request.method == "POST" && path == "/api/projects" -> "name"
                    request.method == "PATCH" && path.startsWith("/api/chat/threads/") -> "title"
                    else -> return@addInterceptor chain.proceed(request)
                }
                requests.add(request.method to path)
                val body = Buffer()
                checkNotNull(request.body).writeTo(body)
                val value = if (field == "name") projectName else renamed
                if (Json.parseToJsonElement(body.readUtf8()) != buildJsonObject { put(field, value) } ||
                    request.header("Authorization") != "Bearer ${account.token}" ||
                    request.header("X-API-Key") != null || request.header("X-Guardian-Account-Session") != null) {
                    wrongSelectors.set(true)
                }
                chain.proceed(request)
            }, System::currentTimeMillis)
            val (settings, browser) = mountRoot(store, owner, transport)
            val list = compose.onNode(hasScrollToIndexAction() and hasAnyDescendant(hasText("Threads")))

            fun until(condition: () -> Boolean) {
                compose.waitUntil(timeoutMillis = 10_000) { compose.runOnIdle(condition) }
            }

            fun press(label: String) {
                compose.onNode(hasClickAction() and hasText(label)).assertIsDisplayed()
                    .performSemanticsAction(SemanticsActions.OnClick) { assertTrue(it()) }
            }

            fun enterName(name: String) {
                val dialog = hasAnyAncestor(isDialog())
                compose.onNode(dialog and hasSetTextAction() and hasText("Name")).performTextReplacement(name)
                compose.onNode(dialog and hasClickAction() and hasText("Save")).assertIsEnabled()
                    .performSemanticsAction(SemanticsActions.OnClick) { assertTrue(it()) }
            }

            fun selectProject(from: String, search: String, expected: String, hidden: String) {
                compose.openScoutDrawer()
                list.performScrollToNode(hasText("Project: $from"))
                press("Projects")
                compose.onNode(hasSetTextAction() and hasText("Search projects")).performTextReplacement(search)
                compose.onNodeWithText(hidden).assertDoesNotExist()
                press(expected)
                compose.onNodeWithText("Project: $expected").assertIsDisplayed()
            }

            compose.openScoutDrawer()
            press("Projects")
            until { browser.state.profile?.id == owner.id && browser.state.projects.loaded && browser.state.threads.loaded }
            list.performScrollToNode(hasText("New project"))
            press("New project")
            enterName(projectName)
            until {
                browser.state.activeProjects.any { it.name == projectName && it.id == browser.state.projectID } &&
                    browser.state.threads.loaded
            }
            press("Threads")
            list.performScrollToNode(hasText("Project: $projectName"))
            val project = compose.runOnIdle { checkNotNull(browser.state.projectID) }

            list.performScrollToNode(hasContentDescription("New conversation"))
            compose.onNodeWithContentDescription("New conversation").performClick()
            compose.onNodeWithText("Guardian created the project.").assertIsDisplayed()
            compose.onNode(hasSetTextAction() and hasContentDescription("Message Guardian")).performTextInput(message)
            compose.messageOption("Save message only").performClick()
            until { browser.state.thread?.projectID == project && browser.state.messages.rows.any { it.content == message } }
            compose.onNodeWithText("Guardian saved the message.").assertExists()
            val thread = compose.runOnIdle { checkNotNull(browser.state.thread).id }
            compose.onNodeWithContentDescription("Rename thread").performClick()
            enterName(renamed)
            until {
                browser.state.managementNotice == ScoutManagementNotice.Renamed &&
                    browser.state.thread?.title == renamed &&
                    browser.state.threads.rows.any { it.id == thread && it.title == renamed }
            }
            compose.onNodeWithText("Guardian renamed the thread.").assertIsDisplayed()
            compose.onNodeWithContentDescription("More options").performClick()
            press("Back to threads")

            selectProject(projectName, "ReFErEnce DraWer", referenceName, projectName)
            list.performScrollToKey(referenceThread)
            compose.onNode(hasClickAction() and hasText(referenceTitle)).assertIsDisplayed()
            compose.onNode(hasClickAction() and hasText(renamed)).assertDoesNotExist()

            selectProject(referenceName, "ManaGEMent Cabinet", projectName, referenceName)
            list.performScrollToNode(hasText("Search threads"))
            val search = compose.onNode(hasSetTextAction() and hasText("Search threads"))
            search.performTextReplacement("unmatched fixture title")
            until { browser.state.query == "unmatched fixture title" && browser.state.visibleThreads("Untitled").isEmpty() }
            // The compact pane can put the empty state below the fold.
            val compactList = list
            compactList.performScrollToNode(hasText("No conversations returned."))
            compose.onNodeWithText("No conversations returned.").assertIsDisplayed()
            compactList.performScrollToNode(hasText("Search threads"))
            search.performTextReplacement("ReVISED LEDGER")
            compactList.performScrollToKey(thread)
            compose.onNode(hasClickAction() and hasText(referenceTitle)).assertDoesNotExist()
            press(renamed)
            compose.awaitScoutTranscript()
            until { browser.state.thread?.id == thread && browser.state.messages.rows.any { it.content == message } }
            val userMessage = compose.runOnIdle {
                val selected = checkNotNull(browser.state.thread)
                assertEquals(thread, selected.id)
                assertEquals(project, selected.projectID)
                assertEquals(renamed, selected.title)
                val row = browser.state.messages.rows.single()
                assertEquals("user", row.role)
                assertEquals(message, row.content)
                row.id
            }

            compose.runOnIdle { settings.state.loaded(ScoutProfileLoad.Loaded(other)) }
            until { browser.state.profile?.id == other.id && browser.state.projects.loaded && browser.state.threads.loaded }
            compose.onNode(scoutEndpointLabel("Endpoint: ${other.name}")).assertIsDisplayed()
            compose.openScoutDrawer()
            list.performScrollToNode(hasText("No conversations returned."))
            compose.onNodeWithText("No conversations returned.").assertIsDisplayed()
            compose.runOnIdle {
                assertTrue(browser.state.activeProjects.none { it.id in setOf(project, reference) })
                assertTrue(browser.state.threads.rows.isEmpty())
                assertNull(browser.state.thread)
            }
            compose.onNodeWithText(renamed).assertDoesNotExist()
            compose.onNodeWithText(message).assertDoesNotExist()

            val deniedRename = Request.Builder().url("${other.baseURL}/api/chat/threads/$thread")
                .header("Authorization", "Bearer ${otherAccount.token}")
                .patch("""{"title":"Forbidden test rename"}""".toRequestBody("application/json".toMediaType())).build()
            auth.newCall(deniedRename).execute().use { assertEquals(403, it.code) }
            assertEquals(listOf("POST" to "/api/projects", "PATCH" to "/api/chat/threads/$thread"), requests.toList())
            assertFalse(wrongSelectors.get())
            status("scout_management_identity", "$project,$thread,$userMessage,$reference,$referenceThread")
        } finally {
            compose.runOnIdle { store.clear() }
            vault.removeSession(owner)
            vault.removeSession(other)
        }
    }

    @Test
    fun reconnectsToTheSameGuardianWorkerReplyAfterProcessDeath() {
        val args = InstrumentationRegistry.getArguments()
        val phase = args.getString("scout_worker_phase")
        assumeTrue("Run through tools/qualify_guardian_worker.py", phase != null)
        val port = checkNotNull(args.getString("scout_guardian_port")).toInt()
        val profile = ScoutEndpointProfile(
            UUID.fromString(args.getString("scout_worker_profile")), "Worker proof",
            "https://127.0.0.1:$port", ScoutTransport.custom, ScoutAuthMode.remoteSession,
        )
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        val vault = androidScoutCredentialVault(context)
        val journal = androidScoutReplyJournal(context)
        val thread = args.getString("scout_worker_thread")?.toLong()

        if (phase == "cleanup") {
            val subject = vault.loadSession(profile)?.userID
            if (thread != null && subject != null) {
                val scope = checkNotNull(ScoutReplyJournalScope.from(profile, thread, subject))
                journal.read(scope)?.let { assertTrue(journal.clear(scope, it.turnID)) }
                assertNull(journal.read(scope))
            }
            vault.removeSession(profile)
            assertNull(vault.loadSession(profile))
            return
        }

        val (auth, transport) = fixtureTransport(checkNotNull(args.getString("scout_guardian_certificate")))
        val store = ViewModelStore()
        try {
            if (phase == "interrupt") {
                assertNull(vault.loadSession(profile))
                val account = fixtureLogin(auth, profile, "worker")
                vault.saveSession(profile, account)
                val browser = mount(store, profile, transport)
                awaitText("What’s on your mind?")

                compose.onNode(hasSetTextAction() and hasContentDescription("Message Guardian")).performTextInput(WORKER_QUESTION)
                compose.messageOption("Save message only").performClick()
                awaitText("Guardian saved the message.")
                val savedThread = compose.runOnIdle { checkNotNull(browser.state.thread).id }
                compose.messageOption("Request a reply").performClick()
                awaitText("Guardian is writing a reply…", 25_000)
                val scope = checkNotNull(ScoutReplyJournalScope.from(profile, savedThread, account.userID))
                val pending = checkNotNull(journal.read(scope))
                compose.onNodeWithText("Guardian saved the reply.").assertDoesNotExist()
                compose.runOnIdle { assertTrue(browser.state.messages.rows.none { it.role == "assistant" }) }
                status("scout_worker_interrupted", "${Process.myPid()},$savedThread,${pending.turnID},${checkNotNull(pending.taskID)}")
                CountDownLatch(1).await(55, TimeUnit.SECONDS)
                error("Host did not stop the first Scout process")
            }

            check(phase == "recover")
            val selectedThread = checkNotNull(thread)
            val turn = UUID.fromString(args.getString("scout_worker_turn"))
            val task = UUID.fromString(args.getString("scout_worker_task"))
            check(Process.myPid() != checkNotNull(args.getString("scout_worker_previous_pid")).toInt())
            val account = checkNotNull(vault.loadSession(profile))
            val scope = checkNotNull(ScoutReplyJournalScope.from(profile, selectedThread, account.userID))
            assertEquals(ScoutPendingReply(turn, task), journal.read(scope))

            val browser = mount(store, profile, transport)
            compose.waitUntil(timeoutMillis = 10_000) {
                compose.runOnIdle { browser.state.threads.rows.any { it.id == selectedThread } }
            }
            compose.openScoutDrawer()
            compose.onNode(hasScrollToIndexAction() and hasAnyDescendant(hasText("Threads")))
                .performScrollToKey(selectedThread)
            compose.onNodeWithText(WORKER_QUESTION).performClick()
            awaitText("Guardian is writing a reply…", 15_000)
            compose.onNodeWithText("Guardian saved the reply.").assertDoesNotExist()
            compose.runOnIdle { assertTrue(browser.state.messages.rows.none { it.role == "assistant" }) }
            status("scout_worker_reconnected", Process.myPid().toString())

            awaitText("Guardian saved the reply.", 30_000)
            val assistant = compose.runOnIdle {
                val rows = browser.state.messages.rows
                assertEquals(listOf("user", "assistant"), rows.map { it.role })
                assertEquals(WORKER_QUESTION, rows.first().content)
                rows.last().also {
                    assertEquals(WORKER_REPLY, workerReplyText(it.content))
                }
            }
            compose.onNodeWithTag("guardian-transcript")
                .performScrollToKey(assistant.id)
            awaitText(WORKER_REPLY)
            compose.onNodeWithText(WORKER_REPLY).assertIsDisplayed()
            assertNull(journal.read(scope))
            status("scout_worker_saved", assistant.id.toString())
        } finally {
            compose.runOnIdle { store.clear() }
        }
    }

    @Test
    fun observesTheCancelledGuardianWorkerReplyWithoutAddingAnAssistantMessage() {
        val args = InstrumentationRegistry.getArguments()
        assumeTrue("Run through tools/qualify_guardian_worker.py --cancel", args.getString("scout_worker_phase") == "cancel")
        val port = checkNotNull(args.getString("scout_guardian_port")).toInt()
        val owner = ScoutEndpointProfile(UUID.randomUUID(), "Cancellation owner", "https://127.0.0.1:$port",
            ScoutTransport.custom, ScoutAuthMode.remoteSession)
        val other = owner.copy(id = UUID.randomUUID(), name = "Other cancellation account")
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        val vault = androidScoutCredentialVault(context)
        val journal = androidScoutReplyJournal(context)
        val (auth, transport) = fixtureTransport(checkNotNull(args.getString("scout_guardian_certificate")))
        val store = ViewModelStore()
        var journalScope: ScoutReplyJournalScope? = null

        try {
            val account = fixtureLogin(auth, owner, "cancel-owner")
            val otherAccount = fixtureLogin(auth, other, "cancel-other")
            vault.saveSession(owner, account)
            val browser = mount(store, owner, transport)
            awaitText("What’s on your mind?")

            compose.onNode(hasSetTextAction() and hasContentDescription("Message Guardian")).performTextInput(WORKER_QUESTION)
            compose.messageOption("Save message only").performClick()
            awaitText("Guardian saved the message.")
            val thread = compose.runOnIdle { checkNotNull(browser.state.thread).id }
            val scope = checkNotNull(ScoutReplyJournalScope.from(owner, thread, account.userID))
            journalScope = scope
            compose.waitUntil(timeoutMillis = 10_000) {
                compose.runOnIdle { browser.state.messages.rows.singleOrNull()?.content == WORKER_QUESTION }
            }
            val userMessage = compose.runOnIdle {
                browser.state.messages.rows.single().also { assertEquals("user", it.role) }.id
            }

            compose.messageOption("Request a reply").performClick()
            awaitText("Guardian is writing a reply…", 25_000)
            val pending = checkNotNull(journal.read(scope))
            val task = checkNotNull(pending.taskID)
            val cancel = Request.Builder().url("${owner.baseURL}/api/tasks/$task/cancel")
                .post(ByteArray(0).toRequestBody())
                .header("Authorization", "Bearer ${otherAccount.token}").build()
            auth.newCall(cancel).execute().use { assertEquals(403, it.code) }
            assertEquals(ScoutPendingReply(pending.turnID, task), journal.read(scope))
            compose.onNodeWithText("The reply task was cancelled.").assertDoesNotExist()

            // The fixture invokes the existing Guardian operation. Scout itself only observes the result.
            val ownerCancel = cancel.newBuilder().header("Authorization", "Bearer ${account.token}").build()
            auth.newCall(ownerCancel).execute().use { response ->
                assertEquals(200, response.code)
                val receipt = Json.parseToJsonElement(checkNotNull(response.body).string()).jsonObject
                assertEquals(task.toString(), receipt.getValue("task_id").jsonPrimitive.content)
                assertTrue(receipt.getValue("cancel_requested").jsonPrimitive.boolean)
            }
            status("scout_worker_cancel_requested", "$thread,${pending.turnID},$task,$userMessage")

            awaitText("The reply task was cancelled.", 30_000)
            compose.onNodeWithText("Guardian saved the reply.").assertDoesNotExist()
            compose.runOnIdle { assertEquals(listOf(userMessage), browser.state.messages.rows.map { it.id }) }
            assertNull(journal.read(scope))

            compose.onNodeWithTag("guardian-transcript").assertIsDisplayed()
                .performSemanticsAction(SemanticsActions.OnClick) { assertTrue(it()) }
            compose.openScoutDrawer()
            compose.onNode(hasScrollToIndexAction() and hasAnyDescendant(hasText("Threads")))
                .performScrollToKey(thread)
            compose.onNode(hasClickAction() and hasText(WORKER_QUESTION)).performClick()
            compose.waitUntil(timeoutMillis = 10_000) {
                compose.runOnIdle {
                    browser.state.thread?.id == thread && browser.state.messages.rows.singleOrNull()?.id == userMessage
                }
            }
            compose.runOnIdle {
                val row = browser.state.messages.rows.single()
                assertEquals("user", row.role)
                assertEquals(WORKER_QUESTION, row.content)
                val composer = browser.state.composer
                assertEquals(ScoutComposer.Phase.ReplyCancelled, composer.current?.phase)
                assertNull(composer.watched())
                assertNull(composer.current?.pendingReply)
            }
            compose.onNodeWithText(WORKER_REPLY).assertDoesNotExist()
            assertNull(journal.read(scope))
            status("scout_worker_cancel_observed", task.toString())
        } finally {
            compose.runOnIdle { store.clear() }
            journalScope?.let { scope -> journal.read(scope)?.let { journal.clear(scope, it.turnID) } }
            vault.removeSession(owner)
        }
    }

    @Test
    fun followsTheOwnedGuardianFeedReceiptIntoThreadInspector() {
        val args = InstrumentationRegistry.getArguments()
        assumeTrue("Run through tools/qualify_guardian_worker.py --inspect", args.getString("scout_worker_phase") == "inspect")
        val port = checkNotNull(args.getString("scout_guardian_port")).toInt()
        val selectedThread = checkNotNull(args.getString("scout_worker_thread")).toLong()
        val task = UUID.fromString(args.getString("scout_worker_task")).toString()
        val profile = ScoutEndpointProfile(
            UUID.fromString(args.getString("scout_worker_profile")), "Worker proof",
            "https://127.0.0.1:$port", ScoutTransport.custom, ScoutAuthMode.remoteSession,
        )
        val otherProfile = profile.copy(id = UUID.randomUUID(), name = "Other account")
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        val vault = androidScoutCredentialVault(context)
        val (auth, transport) = fixtureTransport(checkNotNull(args.getString("scout_guardian_certificate")))
        val store = ViewModelStore()
        try {
            val account = checkNotNull(vault.loadSession(profile))
            val otherAccount = fixtureLogin(auth, otherProfile, "inspector-other")
            vault.saveSession(otherProfile, otherAccount)
            val traceURL = "${profile.baseURL}/api/chat/debug/rag-trace/$selectedThread/latest"
            val traceResponse = transport.get(profile, profile.id, traceURL, profile.authenticationMode, session = account)
                as ScoutReadResult.Response
            assertEquals(200, traceResponse.status)
            val trace = Json.parseToJsonElement(traceResponse.body.decodeToString()).jsonObject
            assertEquals(selectedThread, trace.getValue("thread_id").jsonPrimitive.long)
            val traceAvailable = trace.getValue("trace_available").jsonPrimitive.boolean
            val traceLabel = if (traceAvailable) "Trace available" else "Trace unavailable"
            val hasProvenance = trace["retrieval_provenance"] is JsonObject

            val (settings, browser) = mountRoot(store, profile, transport)

            compose.pickScoutDestination("Guardian Feed")
            awaitText(task)
            compose.onNode(hasClickAction() and hasText(task) and hasText("task.completed") and hasText(WORKER_QUESTION))
                .assertIsDisplayed().performClick()
            compose.awaitScoutTranscript()
            compose.runOnIdle { assertEquals(selectedThread, browser.state.thread?.id) }
            compose.waitUntil(timeoutMillis = 10_000) {
                compose.runOnIdle { browser.state.messages.rows.any { it.role == "assistant" && workerReplyText(it.content) == WORKER_REPLY } }
            }
            assertTrue(compose.runOnIdle { browser.state.messages.rows.size == 2 })

            openInspector()
            val dialog = hasAnyAncestor(isDialog())
            val inspector = compose.onNode(isDialog(), useUnmergedTree = true)
            inspector.assertExists()
            try {
                awaitText(traceLabel)
            } catch (error: ComposeTimeoutException) {
                throw AssertionError("Expected $traceLabel\n${inspector.printToString(maxDepth = 6)}", error)
            }
            compose.onNode(dialog and hasText(traceLabel)).performScrollTo().assertIsDisplayed()
            if (hasProvenance) {
                compose.onNode(dialog and hasText("retrieval_provenance")).performScrollTo().assertIsDisplayed()
            }
            compose.onNode(dialog and hasText("Thread documents")).performScrollTo().assertIsDisplayed()
            compose.onNode(dialog and hasText("No evidence available.")).performScrollTo().assertIsDisplayed()
            awaitText(task)
            compose.onNode(dialog and hasText("task.completed")).performScrollTo().assertIsDisplayed()
            compose.onNode(dialog and hasText(task)).performScrollTo().assertIsDisplayed()
            compose.onNode(dialog and hasText("Close")).performClick()

            compose.onNodeWithText("Back to Scout").performClick()
            compose.runOnIdle { settings.state.loaded(ScoutProfileLoad.Loaded(otherProfile)) }
            compose.pickScoutDestination("Guardian Feed")
            awaitText("No recent task receipts.")
            compose.onNodeWithText(task).assertDoesNotExist()
            compose.onNodeWithText(WORKER_QUESTION).assertDoesNotExist()
            val deniedTrace = transport.get(otherProfile, otherProfile.id, traceURL,
                otherProfile.authenticationMode, session = otherAccount) as ScoutReadResult.Response
            assertEquals(403, deniedTrace.status)
            status("scout_inspector_trace", "available=$traceAvailable,provenance=$hasProvenance")
        } finally {
            compose.runOnIdle { store.clear() }
            vault.removeSession(otherProfile)
            assertNull(vault.loadSession(otherProfile))
        }
    }

    @Test
    fun readsTheOwnedDocumentFromLibraryAndThreadInspector() {
        val args = InstrumentationRegistry.getArguments()
        assumeTrue("Run through tools/qualify_guardian_account.py --document", args.getString("scout_guardian_document") == "true")
        val port = checkNotNull(args.getString("scout_guardian_port")).toInt()
        val owner = ScoutEndpointProfile(
            UUID.randomUUID(), "Document owner", "https://127.0.0.1:$port",
            ScoutTransport.custom, ScoutAuthMode.remoteSession,
        )
        val other = owner.copy(id = UUID.randomUUID(), name = "Other document account")
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        val vault = androidScoutCredentialVault(context)
        val (auth, transport) = fixtureTransport(checkNotNull(args.getString("scout_guardian_certificate")))
        val store = ViewModelStore()

        try {
            val account = fixtureLogin(auth, owner, "document-owner")
            val otherAccount = fixtureLogin(auth, other, "document-other")
            vault.saveSession(owner, account)
            vault.saveSession(other, otherAccount)
            val (settings, browser, library) = mountRoot(store, owner, transport)

            compose.openScoutDrawer()
            compose.onNodeWithText("Projects").performClick()
            val threads = hasScrollToIndexAction() and hasAnyDescendant(hasText("Threads"))
            compose.onNode(threads).performScrollToNode(hasText("New project"))
            compose.onNodeWithText("New project").assertIsDisplayed().performClick()
            val dialog = hasAnyAncestor(isDialog())
            compose.onNode(dialog and hasSetTextAction() and hasText("Name")).performTextInput(DOCUMENT_PROJECT)
            compose.onNode(dialog and hasText("Save")).performClick()
            compose.waitUntil(timeoutMillis = 10_000) {
                compose.runOnIdle { browser.state.activeProjects.any { it.name == DOCUMENT_PROJECT && it.id == browser.state.projectID } }
            }
            val project = compose.runOnIdle { checkNotNull(browser.state.projectID) }
            compose.onNodeWithText("Threads").performClick()
            compose.onNode(threads).performScrollToNode(hasContentDescription("New conversation"))
            compose.onNodeWithContentDescription("New conversation").performClick()
            awaitText("Guardian created the project.")
            compose.onNode(hasSetTextAction() and hasContentDescription("Message Guardian")).assertIsDisplayed().performTextInput(DOCUMENT_THREAD)
            compose.messageOption("Save message only").assertIsEnabled().assertIsDisplayed().performClick()
            try {
                compose.waitUntil(timeoutMillis = 10_000) { compose.runOnIdle { browser.state.thread != null } }
            } catch (error: ComposeTimeoutException) {
                val phase = compose.runOnIdle { browser.state.composer.current?.phase }
                throw AssertionError("Draft in the fixture project did not promote, composer phase=$phase", error)
            }
            val thread = compose.runOnIdle {
                val saved = checkNotNull(browser.state.thread)
                assertEquals(project, saved.projectID)
                saved.id
            }
            val document = uploadFixtureDocument(auth, owner, account, project, thread)

            openLibraryDocuments()
            awaitText(DOCUMENT_NAME)
            compose.onNode(hasClickAction() and hasText(DOCUMENT_NAME)).assertIsDisplayed().performClick()
            compose.waitUntil(timeoutMillis = 10_000) {
                compose.runOnIdle { library.previewResource?.sourceID == document && library.previewText == DOCUMENT_TEXT }
            }
            val opening = hasText(DOCUMENT_OPENING, substring = true)
            compose.onNode(opening).assertIsDisplayed()
            compose.onNodeWithText(DOCUMENT_END, substring = true).assertDoesNotExist()
            compose.onNodeWithText("Next page").assertIsEnabled().performClick()
            compose.onNodeWithText(DOCUMENT_END).assertIsDisplayed()
            compose.onNodeWithText("Previous page").performClick()
            compose.onNode(opening).assertIsDisplayed()

            compose.onNodeWithText("Back to Library").performClick()
            compose.onNodeWithText("Back to Scout").performClick()
            compose.openScoutDrawer()
            compose.waitUntil(timeoutMillis = 10_000) {
                compose.runOnIdle { browser.state.threads.rows.any { it.id == thread } }
            }
            compose.onNode(threads).performScrollToKey(thread)
            compose.onNode(hasClickAction() and hasText(DOCUMENT_THREAD)).assertIsDisplayed().performClick()
            compose.awaitScoutTranscript()
            openInspector()
            awaitText(DOCUMENT_NAME)
            compose.onNode(dialog and hasClickAction() and hasText(DOCUMENT_NAME)).performScrollTo().performClick()
            awaitText("Read full document")
            compose.onNode(dialog and opening).assertIsDisplayed()
            compose.onNodeWithText(DOCUMENT_END, substring = true).assertDoesNotExist()
            compose.onNode(dialog and hasText("Read full document")).performScrollTo().assertIsDisplayed().performClick()
            awaitText("Next page")
            compose.onNode(dialog and hasText("Next page")).performScrollTo().assertIsDisplayed().performClick()
            compose.onNode(dialog and hasText(DOCUMENT_END)).assertIsDisplayed()
            compose.onNode(dialog and hasText("Back to Inspector")).performClick()
            compose.onNode(dialog and hasText("Close")).performClick()

            compose.runOnIdle { settings.state.loaded(ScoutProfileLoad.Loaded(other)) }
            openLibraryDocuments()
            awaitText("No resources returned.")
            compose.onNodeWithText(DOCUMENT_NAME).assertDoesNotExist()
            compose.runOnIdle {
                assertTrue(library.items.isEmpty())
                assertNull(library.previewResource)
                assertNull(library.previewText)
            }
            val deniedPaths = mapOf(
                "/api/media/document-artifacts/$document?artifact_type=uploaded" to 404,
                "/api/threads/$thread/documents" to 403,
                "/api/documents/$document?preview=true" to 403,
            )
            for ((path, status) in deniedPaths) {
                val response = transport.get(other, other.id, other.baseURL + path,
                    other.authenticationMode, session = otherAccount) as ScoutReadResult.Response
                assertEquals(path, status, response.status)
            }
            status("scout_document_identity", "$project,$thread,$document")
        } finally {
            compose.runOnIdle { store.clear() }
            vault.removeSession(owner)
            vault.removeSession(other)
            assertNull(vault.loadSession(owner))
            assertNull(vault.loadSession(other))
        }
    }

    @Test
    fun displaysAnOwnedGalleryThumbnailAndRetriesItsPreviewAgainstGuardian() {
        val args = InstrumentationRegistry.getArguments()
        assumeTrue("Run through tools/qualify_guardian_account.py --gallery", args.getString("scout_guardian_gallery") == "true")
        val port = checkNotNull(args.getString("scout_guardian_port")).toInt()
        val owner = ScoutEndpointProfile(UUID.randomUUID(), "Gallery owner", "https://127.0.0.1:$port",
            ScoutTransport.custom, ScoutAuthMode.remoteSession)
        val other = owner.copy(id = UUID.randomUUID(), name = "Other gallery account")
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        val vault = androidScoutCredentialVault(context)
        val (auth, initialTransport) = fixtureTransport(checkNotNull(args.getString("scout_guardian_certificate")))
        val store = ViewModelStore()

        try {
            val account = fixtureLogin(auth, owner, "gallery-owner")
            val otherAccount = fixtureLogin(auth, other, "gallery-other")
            vault.saveSession(owner, account)
            vault.saveSession(other, otherAccount)
            val writes = ScoutTurnWrites(vault, initialTransport)
            val project = (writes.createProject(owner, "Scout gallery fixture") as ScoutTurnWrite.Confirmed).receipt.id
            val thread = (writes.send(owner, "Scout gallery fixture thread", null, project) as ScoutTurnWrite.Confirmed).receipt.threadID
            val imageName = "Scout gallery fixture.jpg"
            val jpeg = galleryJpeg(orientation = 6)
            val body = MultipartBody.Builder().setType(MultipartBody.FORM)
                .addFormDataPart("project_id", project.toString())
                .addFormDataPart("thread_id", thread.toString())
                .addFormDataPart("file", imageName, jpeg.toRequestBody("image/jpeg".toMediaType()))
                .build()
            val upload = Request.Builder().url("${owner.baseURL}/api/media/upload/image")
                .header("Authorization", "Bearer ${account.token}").post(body).build()
            val uploaded = auth.newCall(upload).execute().use { response ->
                assertEquals(200, response.code)
                Json.parseToJsonElement(checkNotNull(response.body).string()).jsonObject
            }
            val imageID = UUID.fromString(uploaded.getValue("id").jsonPrimitive.content).toString()
            val signed = checkNotNull(owner.baseURL.toHttpUrl().resolve(uploaded.getValue("src_url").jsonPrimitive.content))
            assertTrue(signed.encodedPath.startsWith("/media/images/"))
            assertTrue(!signed.queryParameter("sig").isNullOrBlank())

            val interrupt = AtomicBoolean(false)
            val holdNextThumbnail = AtomicBoolean(false)
            val thumbnailStarted = CountDownLatch(1)
            val releaseThumbnail = CountDownLatch(1)
            val wrongSelectors = AtomicBoolean(false)
            val successfulAssets = AtomicInteger()
            val transport = ScoutHttpsReads(auth.newBuilder().addInterceptor { chain ->
                val request = chain.request()
                if (request.url.encodedPath != signed.encodedPath) return@addInterceptor chain.proceed(request)
                if (request.header("Authorization") != "Bearer ${account.token}" ||
                    request.header("X-API-Key") != null || request.header("X-Guardian-Account-Session") != null ||
                    request.url.queryParameter("sig") != signed.queryParameter("sig")) wrongSelectors.set(true)
                if (interrupt.compareAndSet(true, false)) {
                    Response.Builder().request(request).protocol(Protocol.HTTP_1_1).code(503).message("Fixture interruption")
                        .body(ByteArray(0).toResponseBody()).build()
                } else {
                    if (holdNextThumbnail.compareAndSet(true, false)) {
                        thumbnailStarted.countDown()
                        check(releaseThumbnail.await(12, TimeUnit.SECONDS)) { "Fixture did not release the image request" }
                    }
                    chain.proceed(request).also { if (it.isSuccessful) successfulAssets.incrementAndGet() }
                }
            }, System::currentTimeMillis)
            val (settings, _, library) = mountRoot(store, owner, transport)
            openGallery()
            awaitText(imageName)
            compose.waitUntil(timeoutMillis = 10_000) {
                compose.onAllNodesWithTag("library-image-thumbnail", useUnmergedTree = true).fetchSemanticsNodes().isNotEmpty()
            }
            val thumb = compose.onNodeWithTag("library-image-thumbnail", useUnmergedTree = true)
            val thumbnail = thumb.assertIsDisplayed().captureToImage().toPixelMap()
            val fittedWidth = thumbnail.height * 768 / 1280
            val rightQuarter = thumbnail.width / 2 + fittedWidth / 4
            val upper = thumbnail[rightQuarter, thumbnail.height / 4]
            val lower = thumbnail[rightQuarter, thumbnail.height * 3 / 4]
            assertTrue("Expected the EXIF-rotated red quadrant above the blue quadrant",
                upper.red > 0.9f && upper.green < 0.1f && upper.blue < 0.1f)
            assertTrue("Expected blue in the lower right", lower.blue > 0.9f && lower.red < 0.1f && lower.green < 0.1f)
            assertEquals(1, successfulAssets.get())

            interrupt.set(true)
            compose.onNode(hasClickAction() and hasText(imageName)).assertIsDisplayed().performClick()
            awaitText("Try again")
            compose.onNodeWithText("Preview unavailable.").assertIsDisplayed()
            compose.onNodeWithText("Try again").assertIsDisplayed().performClick()
            compose.waitUntil(timeoutMillis = 10_000) { compose.runOnIdle { library.previewImage != null } }
            compose.onNode(hasContentDescription(imageName)).assertIsDisplayed()
            compose.runOnIdle {
                val preview = checkNotNull(library.previewImage)
                assertEquals(768, preview.width)
                assertEquals(1280, preview.height)
                val red = preview.getPixel(preview.width * 3 / 4, preview.height / 4)
                val blue = preview.getPixel(preview.width * 3 / 4, preview.height * 3 / 4)
                assertTrue("Expected red in the upper right", Color.red(red) > 230 && Color.green(red) < 26 && Color.blue(red) < 26)
                assertTrue("Expected blue in the lower right", Color.blue(blue) > 230 && Color.red(blue) < 26 && Color.green(blue) < 26)
            }
            assertEquals(2, successfulAssets.get())
            assertFalse(interrupt.get() || wrongSelectors.get())

            holdNextThumbnail.set(true)
            try {
                compose.onNodeWithText("Back to Library").assertIsDisplayed()
                    .performSemanticsAction(SemanticsActions.OnClick) { assertTrue(it()) }
                awaitText("Gallery")
                compose.waitUntil(timeoutMillis = 8_000) { thumbnailStarted.count == 0L }
                compose.runOnIdle { settings.state.loaded(ScoutProfileLoad.Loaded(other)) }
                awaitText("Gallery")
                compose.onNode(hasText("Gallery") and isSelectable()).performScrollTo().performClick()
                awaitText("No resources returned.")
            } finally {
                releaseThumbnail.countDown()
            }
            compose.waitUntil(timeoutMillis = 10_000) { successfulAssets.get() == 3 }
            compose.onNodeWithText(imageName).assertDoesNotExist()
            compose.onNodeWithTag("library-image-thumbnail", useUnmergedTree = true).assertDoesNotExist()
            assertFalse(wrongSelectors.get())
            val denied = Request.Builder().url("${other.baseURL}/api/media/images/$imageID")
                .header("Authorization", "Bearer ${otherAccount.token}").build()
            auth.newCall(denied).execute().use { assertEquals(403, it.code) }
            val unsigned = Request.Builder().url(signed.newBuilder().removeAllQueryParameters("sig").build())
                .header("Authorization", "Bearer ${account.token}").build()
            auth.newCall(unsigned).execute().use { assertEquals(401, it.code) }
            status("scout_gallery_identity", "$project,$thread,$imageID")
        } finally {
            compose.runOnIdle { store.clear() }
            vault.removeSession(owner)
            vault.removeSession(other)
        }
    }

    @Test
    fun displaysAGeneratedGalleryImageThroughScopedGuardianReads() {
        val args = InstrumentationRegistry.getArguments()
        assumeTrue("Run through tools/qualify_guardian_account.py --generated-gallery",
            args.getString("scout_guardian_generated_gallery") == "true")
        val port = checkNotNull(args.getString("scout_guardian_port")).toInt()
        val owner = ScoutEndpointProfile(UUID.randomUUID(), "Generated Gallery owner", "https://127.0.0.1:$port",
            ScoutTransport.custom, ScoutAuthMode.remoteSession)
        val other = owner.copy(id = UUID.randomUUID(), name = "Other generated Gallery account")
        val vault = androidScoutCredentialVault(InstrumentationRegistry.getInstrumentation().targetContext)
        val (auth, initialTransport) = fixtureTransport(checkNotNull(args.getString("scout_guardian_certificate")))
        val store = ViewModelStore()

        try {
            val account = fixtureLogin(auth, owner, "generated-owner")
            val otherAccount = fixtureLogin(auth, other, "generated-other")
            vault.saveSession(owner, account)
            vault.saveSession(other, otherAccount)
            val writes = ScoutTurnWrites(vault, initialTransport)
            val project = (writes.createProject(owner, "Scout generated Gallery") as ScoutTurnWrite.Confirmed).receipt.id
            val thread = (writes.send(owner, "Generated Gallery fixture thread", null, project) as ScoutTurnWrite.Confirmed)
                .receipt.threadID
            val prompt = "Scout generated Gallery fixture"
            val body = buildJsonObject {
                put("prompt", prompt)
                put("model", "scout-fixture")
                put("project_id", project)
                put("thread_id", thread)
            }
            val generation = Request.Builder().url("${owner.baseURL}/api/media/generate/image")
                .header("Authorization", "Bearer ${account.token}")
                .post(body.toString().toRequestBody("application/json".toMediaType())).build()
            val generated = auth.newCall(generation).execute().use { response ->
                assertEquals("Scratch image generation", 200, response.code)
                Json.parseToJsonElement(checkNotNull(response.body).string()).jsonObject
            }
            val imageID = UUID.fromString(generated.getValue("id").jsonPrimitive.content)
            val signed = checkNotNull(owner.baseURL.toHttpUrl().resolve(generated.getValue("src_url").jsonPrimitive.content))
            assertTrue(signed.encodedPath.startsWith("/media/generated_images/"))
            assertTrue(!signed.queryParameter("sig").isNullOrBlank())

            val wrongSelectors = AtomicBoolean(false)
            val ownerLists = AtomicInteger()
            val otherLists = AtomicInteger()
            val imageReads = AtomicInteger()
            val transport = ScoutHttpsReads(auth.newBuilder().addInterceptor { chain ->
                val request = chain.request()
                val target = request.url
                val isImage = target.encodedPath == signed.encodedPath
                val isGeneratedList = target.encodedPath == "/api/media/images" && target.queryParameter("tag") == "generated"
                if (!isImage && !isGeneratedList) return@addInterceptor chain.proceed(request)

                val bearer = request.header("Authorization")
                val ownerBearer = bearer == "Bearer ${account.token}"
                val otherBearer = bearer == "Bearer ${otherAccount.token}"
                if (request.method != "GET" || request.header("X-API-Key") != null ||
                    request.header("X-Guardian-Account-Session") != null || !ownerBearer && !otherBearer ||
                    isImage && (!ownerBearer || target.queryParameter("sig").isNullOrBlank())) wrongSelectors.set(true)

                chain.proceed(request).also { response ->
                    if (response.isSuccessful) when {
                        isImage -> imageReads.incrementAndGet()
                        ownerBearer -> ownerLists.incrementAndGet()
                        otherBearer -> otherLists.incrementAndGet()
                    }
                }
            }, System::currentTimeMillis)
            val (settings, _, library) = mountRoot(store, owner, transport)
            openGallery()
            awaitText(prompt)
            compose.onNodeWithText("Generated images").assertIsDisplayed()
            compose.waitUntil(timeoutMillis = 10_000) {
                compose.onAllNodesWithTag("library-image-thumbnail", useUnmergedTree = true).fetchSemanticsNodes().isNotEmpty()
            }
            val thumbnail = compose.onNodeWithTag("library-image-thumbnail", useUnmergedTree = true)
                .assertIsDisplayed().captureToImage().toPixelMap()
            val pixel = thumbnail[thumbnail.width / 2, thumbnail.height / 2]
            assertTrue("Expected magenta pixels from Guardian's generated PNG",
                pixel.red > 0.9f && pixel.green < 0.1f && pixel.blue > 0.9f)
            assertTrue(ownerLists.get() > 0)

            compose.onNode(hasClickAction() and hasText(prompt)).assertIsDisplayed().performClick()
            compose.waitUntil(timeoutMillis = 10_000) { compose.runOnIdle { library.previewImage != null } }
            compose.onNode(hasContentDescription(prompt)).assertIsDisplayed()
            compose.runOnIdle {
                val preview = checkNotNull(library.previewImage)
                assertEquals(1280, preview.width)
                assertEquals(768, preview.height)
                assertEquals(Color.MAGENTA, preview.getPixel(preview.width / 2, preview.height / 2))
                settings.state.loaded(ScoutProfileLoad.Loaded(other))
            }
            awaitText("Gallery")
            compose.onNode(hasText("Gallery") and isSelectable()).performScrollTo().performClick()
            awaitText("No resources returned.")
            compose.onNodeWithText(prompt).assertDoesNotExist()
            compose.onNodeWithTag("library-image-thumbnail", useUnmergedTree = true).assertDoesNotExist()
            assertTrue(otherLists.get() > 0)
            assertTrue(imageReads.get() >= 2)
            assertFalse(wrongSelectors.get())

            val otherProject = Request.Builder().url("${other.baseURL}/api/media/images?tag=generated&project_id=$project")
                .header("Authorization", "Bearer ${otherAccount.token}").build()
            auth.newCall(otherProject).execute().use { assertEquals(403, it.code) }
            val unsigned = Request.Builder().url(signed.newBuilder().removeAllQueryParameters("sig").build())
                .header("Authorization", "Bearer ${account.token}").build()
            auth.newCall(unsigned).execute().use { assertEquals(401, it.code) }
            status("scout_generated_gallery_identity", "$project,$thread,$imageID")
        } finally {
            compose.runOnIdle { store.clear() }
            vault.removeSession(owner)
            vault.removeSession(other)
        }
    }

    @Test
    fun galleryDecoderAppliesExifRotationsAndMirrorsWithinTheThumbnailBound() {
        val red = Color.RED
        val blue = Color.BLUE
        val yellow = Color.YELLOW
        val cyan = Color.CYAN
        val normal = listOf(red, blue, yellow, cyan)
        val expectedCorners = mapOf(
            null to normal,
            1 to normal,
            2 to listOf(blue, red, cyan, yellow),
            3 to listOf(cyan, yellow, blue, red),
            4 to listOf(yellow, cyan, red, blue),
            5 to listOf(red, yellow, blue, cyan),
            6 to listOf(yellow, red, cyan, blue),
            7 to listOf(cyan, blue, yellow, red),
            8 to listOf(blue, cyan, red, yellow),
            9 to normal, // Invalid orientation leaves the sampled image unchanged.
        )
        for ((orientation, expected) in expectedCorners) {
            val bitmap = checkNotNull(decodeScoutLibraryImage(galleryJpeg(orientation), maxEdge = 600))
            try {
                val swapped = orientation != null && orientation in 5..8
                assertEquals("Width for EXIF $orientation", if (swapped) 192 else 320, bitmap.width)
                assertEquals("Height for EXIF $orientation", if (swapped) 320 else 192, bitmap.height)
                val actual = listOf(
                    bitmap.getPixel(bitmap.width / 4, bitmap.height / 4),
                    bitmap.getPixel(bitmap.width * 3 / 4, bitmap.height / 4),
                    bitmap.getPixel(bitmap.width / 4, bitmap.height * 3 / 4),
                    bitmap.getPixel(bitmap.width * 3 / 4, bitmap.height * 3 / 4),
                )
                actual.zip(expected).forEachIndexed { index, (pixel, color) ->
                    for (channel in listOf(Color::red, Color::green, Color::blue)) {
                        assertEquals("Channel at corner $index for EXIF $orientation",
                            channel(color).toDouble(), channel(pixel).toDouble(), 12.0)
                    }
                }
            } finally {
                bitmap.recycle()
            }
        }
        assertNull(decodeScoutLibraryImage(byteArrayOf(0, 1, 2)))
    }

    private fun galleryJpeg(orientation: Int?): ByteArray {
        val bitmap = Bitmap.createBitmap(1280, 768, Bitmap.Config.ARGB_8888)
        val jpeg = try {
            bitmap.eraseColor(Color.BLUE)
            val canvas = Canvas(bitmap)
            val paint = Paint().apply { color = Color.RED }
            canvas.drawRect(0f, 0f, 640f, 384f, paint)
            paint.color = Color.YELLOW
            canvas.drawRect(0f, 384f, 640f, 768f, paint)
            paint.color = Color.CYAN
            canvas.drawRect(640f, 384f, 1280f, 768f, paint)
            ByteArrayOutputStream().use {
                assertTrue(bitmap.compress(Bitmap.CompressFormat.JPEG, 100, it))
                it.toByteArray()
            }
        } finally {
            bitmap.recycle()
        }
        if (orientation == null) return jpeg
        // JPEG APP1 segment with one little-endian TIFF orientation entry.
        val exif = byteArrayOf(
            0xff.toByte(), 0xe1.toByte(), 0, 34,
            69, 120, 105, 102, 0, 0,
            73, 73, 42, 0, 8, 0, 0, 0,
            1, 0, 0x12, 1, 3, 0, 1, 0, 0, 0, orientation.toByte(), 0, 0, 0,
            0, 0, 0, 0,
        )
        return jpeg.copyOfRange(0, 2) + exif + jpeg.copyOfRange(2, jpeg.size)
    }

    private fun openGuardianServerStatus() {
        compose.onNodeWithContentDescription("More options").performClick()
        compose.onNodeWithText("Server status").performClick()
    }

    private fun openGallery() {
        compose.pickScoutDestination("Library")
        awaitText("Gallery")
        compose.onNode(hasText("Gallery") and isSelectable()).performScrollTo().assertIsDisplayed().performClick()
    }

    private fun uploadFixtureDocument(auth: OkHttpClient, profile: ScoutEndpointProfile, account: ScoutAccountSession,
        project: Long, thread: Long): String {
        val body = MultipartBody.Builder().setType(MultipartBody.FORM)
            .addFormDataPart("project_id", project.toString())
            .addFormDataPart("thread_id", thread.toString())
            .addFormDataPart("file", DOCUMENT_NAME, DOCUMENT_TEXT.encodeToByteArray().toRequestBody("text/plain".toMediaType()))
            .build()
        val request = Request.Builder().url("${profile.baseURL}/api/media/upload/document")
            .header("Authorization", "Bearer ${account.token}").post(body).build()
        return auth.newCall(request).execute().use { response ->
            val result = Json.parseToJsonElement(checkNotNull(response.body).string()).jsonObject
            assertEquals("Fixture upload detail: ${result["detail"]}", 200, response.code)
            assertEquals(project, result.getValue("project_id").jsonPrimitive.long)
            assertEquals(thread, result.getValue("thread_id").jsonPrimitive.long)
            UUID.fromString(result.getValue("document_id").jsonPrimitive.content).toString()
        }
    }

    private fun openLibraryDocuments() {
        compose.pickScoutDestination("Library")
        awaitText("Documents")
        compose.onNode(hasText("Documents") and isSelectable()).performScrollTo().assertIsDisplayed().performClick()
    }

    private fun openInspector() {
        compose.onNodeWithContentDescription("Thread Inspector").assertIsEnabled().assertIsDisplayed().performClick()
    }

    private data class FixtureRoot(val settings: ScoutConnectionSettings, val browser: ScoutConversationBrowser,
        val library: ScoutLibraryModel)

    private fun mountRoot(store: ViewModelStore, profile: ScoutEndpointProfile?, transport: ScoutHttpsReads): FixtureRoot {
        lateinit var root: FixtureRoot
        compose.activityRule.scenario.onActivity { activity ->
            val models = ViewModelProvider(store, activity.defaultViewModelProviderFactory, activity.defaultViewModelCreationExtras)
            val factory = object : ViewModelProvider.Factory {
                override fun <T : ViewModel> create(modelClass: Class<T>): T =
                    checkNotNull(modelClass.cast(ScoutLibraryModel(activity.application) { transport }))
            }
            val library = ViewModelProvider(store, factory)[ScoutLibraryModel::class.java]
            root = FixtureRoot(models[ScoutConnectionSettings::class.java], browserFor(store, activity.application, transport), library)
            root.browser.setForeground(true)
            val appearance = ScoutAppearance(activity.applicationContext)
            activity.setContent {
                ScoutTokenTheme(appearance.accent) {
                    ScoutConnectionRoot(root.settings, root.browser, root.library, appearance) { transport }
                }
            }
        }
        compose.waitUntil(timeoutMillis = 10_000) { compose.runOnIdle { !root.settings.state.busy } }
        // Supply the fixture profile through normal settings state without replacing the saved endpoint file.
        if (profile != null) compose.runOnIdle { root.settings.state.loaded(ScoutProfileLoad.Loaded(profile)) }
        return root
    }

    @Test
    fun personalNodeKeyInSettingsRecoversTheSameWorkerReplyAfterProcessDeath() {
        val args = InstrumentationRegistry.getArguments()
        assumeTrue("Run through tools/qualify_guardian_worker.py --personal-node",
            args.getString("scout_worker_personal") == "true")
        val phase = checkNotNull(args.getString("scout_worker_phase"))
        val port = checkNotNull(args.getString("scout_guardian_port")).toInt()
        val base = "https://127.0.0.1:$port"
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        val profiles = androidScoutEndpointProfileStore(context)
        val vault = androidScoutCredentialVault(context)
        val journal = androidScoutReplyJournal(context)
        if (phase == "cleanup") {
            val profile = (profiles.load() as? ScoutProfileLoad.Loaded)?.profile ?: return
            if (profile.baseURL != base || profile.name != "Personal node fixture" ||
                profile.authenticationMode != ScoutAuthMode.localAPIKey) return
            args.getString("scout_worker_thread")?.toLong()?.let { thread ->
                val scope = checkNotNull(ScoutReplyJournalScope.from(profile, thread, null))
                journal.read(scope)?.let { assertTrue(journal.clear(scope, it.turnID)) }
            }
            vault.removeLocalKey(profile)
            assertNull(vault.loadLocalKey(profile))
            return
        }
        val store = ViewModelStore()
        val (auth, _) = fixtureTransport(checkNotNull(args.getString("scout_guardian_certificate")))
        val personalKey = if (phase == "interrupt") {
            assertEquals(ScoutProfileLoad.Absent, profiles.load())
            checkNotNull(args.getString("scout_worker_fixture_key"))
        } else {
            check(phase == "recover")
            val profile = (profiles.load() as ScoutProfileLoad.Loaded).profile
            assertEquals(base, profile.baseURL)
            assertEquals(ScoutAuthMode.localAPIKey, profile.authenticationMode)
            checkNotNull(vault.loadLocalKey(profile)).value
        }
        val unkeyed = AtomicBoolean(false)
        val wrongSelector = AtomicBoolean(false)
        val keyedResponses = AtomicInteger()
        val anonymousDenials = AtomicInteger()
        val responses = ConcurrentLinkedQueue<String>()
        val transport = ScoutHttpsReads(auth.newBuilder().addNetworkInterceptor { chain ->
            val request = chain.request()
            val selected = request.header("X-API-Key")
            if (request.header("Authorization") != null || request.header("X-Guardian-Account-Session") != null ||
                request.header("Cookie") != null || (if (unkeyed.get()) selected != null else selected != personalKey)) {
                wrongSelector.set(true)
            }
            chain.proceed(request).also { response ->
                responses.add("${request.method} ${request.url.encodedPath} ${response.code}")
                if (selected == personalKey && response.isSuccessful) keyedResponses.incrementAndGet()
                if (selected == null && request.url.encodedPath == "/api/chat/threads" && response.code == 401) {
                    anonymousDenials.incrementAndGet()
                }
            }
        }, System::currentTimeMillis)
        try {
            val (settings, browser) = mountRoot(store, null, transport)
            if (phase == "interrupt") {
                clickPersonalNodeControl("Connection settings")
                compose.onNodeWithText("Local API key").performScrollTo().assertIsDisplayed()
                setPersonalNodeField("Profile name", "Personal node fixture")
                setPersonalNodeField("Guardian base URL", base)
                clickPersonalNodeControl("Save profile")
                awaitText("Profile saved.")
                val saved = checkNotNull(compose.runOnIdle { settings.state.saved })
                assertEquals(ScoutAuthMode.localAPIKey, saved.authenticationMode)
                assertEquals(base, saved.baseURL)
                setPersonalNodeField("Guardian API key", personalKey)
                clickPersonalNodeControl("Store key")
                awaitText("Key stored for this profile.")
                assertTrue(vault.loadLocalKey(saved)?.value == personalKey)
                clickPersonalNodeControl("Back to Scout")
            }
            val profile = (profiles.load() as ScoutProfileLoad.Loaded).profile
            assertEquals("Personal node fixture", profile.name)
            assertTrue(vault.loadLocalKey(profile)?.value == personalKey)

            if (phase == "interrupt") {
                awaitText("What’s on your mind?")
                setPersonalNodeField("Message", WORKER_QUESTION)
                clickPersonalNodeControl("Save message only")
                try {
                    awaitText("Guardian saved the message.")
                } catch (error: ComposeTimeoutException) {
                    val composerPhase = compose.runOnIdle { browser.state.composer.current?.phase }
                    throw AssertionError("Scout did not confirm the save. Composer phase=$composerPhase. HTTP=$responses", error)
                }
                val thread = compose.runOnIdle { checkNotNull(browser.state.thread).id }
                clickPersonalNodeControl("Request a reply")
                awaitText("Guardian is writing a reply…", 25_000)
                val scope = checkNotNull(ScoutReplyJournalScope.from(profile, thread, null))
                val pending = checkNotNull(journal.read(scope))
                assertFalse(wrongSelector.get())
                assertTrue(keyedResponses.get() > 0)
                compose.onNodeWithText("Guardian saved the reply.").assertDoesNotExist()
                status("scout_worker_interrupted", "${Process.myPid()},$thread,${pending.turnID},${checkNotNull(pending.taskID)}")
                CountDownLatch(1).await(55, TimeUnit.SECONDS)
                error("Host did not stop Scout before the model was released")
            }

            val thread = checkNotNull(args.getString("scout_worker_thread")).toLong()
            val turn = UUID.fromString(args.getString("scout_worker_turn"))
            val task = UUID.fromString(args.getString("scout_worker_task"))
            assertTrue(Process.myPid() != checkNotNull(args.getString("scout_worker_previous_pid")).toInt())
            val scope = checkNotNull(ScoutReplyJournalScope.from(profile, thread, null))
            assertEquals(ScoutPendingReply(turn, task), journal.read(scope))
            compose.waitUntil(timeoutMillis = 10_000) {
                compose.runOnIdle { browser.state.threads.rows.any { it.id == thread } }
            }
            compose.openScoutDrawer()
            compose.onNode(hasScrollToIndexAction() and hasAnyDescendant(hasText("Threads"))).performScrollToKey(thread)
            clickPersonalNodeControl(WORKER_QUESTION)
            awaitText("Guardian is writing a reply…", 15_000)
            compose.runOnIdle { assertTrue(browser.state.messages.rows.none { it.role == "assistant" }) }
            status("scout_worker_reconnected", Process.myPid().toString())
            awaitText("Guardian saved the reply.", 30_000)
            val assistant = compose.runOnIdle {
                val rows = browser.state.messages.rows
                assertEquals(listOf("user", "assistant"), rows.map { it.role })
                assertEquals(WORKER_QUESTION, rows.first().content)
                rows.last().also { assertEquals(WORKER_REPLY, workerReplyText(it.content)) }
            }
            compose.onNodeWithTag("guardian-transcript").performScrollToKey(assistant.id)
            awaitText(WORKER_REPLY)
            compose.onNodeWithText(WORKER_REPLY).assertIsDisplayed()
            assertNull(journal.read(scope))
            assertTrue(keyedResponses.get() > 0)
            status("scout_worker_saved", assistant.id.toString())

            clickPersonalNodeControl("More options")
            compose.onNodeWithText("Connection settings").assertIsDisplayed().performClick()
            clickPersonalNodeControl("Remove key")
            awaitText("Key removed for this profile.")
            assertNull(vault.loadLocalKey(profile))
            unkeyed.set(true)
            clickPersonalNodeControl("Close")
            awaitText("Check the authentication mode and credential in Connection settings.")
            compose.waitUntil(timeoutMillis = 10_000) { anonymousDenials.get() > 0 }
            compose.onNodeWithText(WORKER_REPLY).assertDoesNotExist()
            compose.runOnIdle { assertNull(browser.state.thread) }
            assertFalse(wrongSelector.get())
            status("scout_worker_personal_denied", "401")
        } finally {
            compose.runOnIdle { store.clear() }
        }
    }

    private fun setPersonalNodeField(label: String, value: String) {
        val matcher = if (label == "Message") hasContentDescription("Message Guardian") else hasText(label)
        val field = compose.onNode(hasSetTextAction() and matcher)
        if (!field.isDisplayed()) field.performScrollTo()
        field.performSemanticsAction(SemanticsActions.SetText) { assertTrue(it(AnnotatedString(value))) }
    }

    private fun clickPersonalNodeControl(label: String) {
        val control = when (label) {
            "Save message only", "Request a reply" -> compose.messageOption(label)
            "More options" -> compose.onNodeWithContentDescription(label)
            else -> compose.onNode(hasClickAction() and hasText(label))
        }
        if (!control.isDisplayed()) control.performScrollTo()
        control.assertIsDisplayed().assertIsEnabled().performClick()
    }

    @Test
    fun savesAndLaunchesTheSameGuardianWidgetRevisions() {
        val args = InstrumentationRegistry.getArguments()
        assumeTrue("Run through tools/qualify_guardian_worker.py --widgets", args.getString("scout_worker_phase") == "widgets")
        val port = checkNotNull(args.getString("scout_guardian_port")).toInt()
        val sourceThread = checkNotNull(args.getString("scout_worker_thread")).toLong()
        val sourceMessage = checkNotNull(args.getString("scout_worker_assistant")).toLong()
        val owner = ScoutEndpointProfile(
            UUID.fromString(args.getString("scout_worker_profile")), "Worker proof",
            "https://127.0.0.1:$port", ScoutTransport.custom, ScoutAuthMode.remoteSession,
        )
        val other = owner.copy(id = UUID.randomUUID(), name = "Other widget account")
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        val vault = androidScoutCredentialVault(context)
        val (auth, transport) = fixtureTransport(checkNotNull(args.getString("scout_guardian_certificate")))
        val store = ViewModelStore()
        val dialog = hasAnyAncestor(isDialog())

        try {
            checkNotNull(vault.loadSession(owner))
            val otherAccount = fixtureLogin(auth, other, "widget-other")
            vault.saveSession(other, otherAccount)
            val (settings, browser, library) = mountRoot(store, owner, transport)

            compose.openScoutDrawer()
            compose.waitUntil(timeoutMillis = 10_000) {
                compose.runOnIdle { browser.state.threads.rows.any { it.id == sourceThread } }
            }
            compose.openScoutDrawer()
            compose.onNode(hasScrollToIndexAction() and hasAnyDescendant(hasText("Threads")))
                .performScrollToKey(sourceThread)
            compose.onNode(hasClickAction() and hasText(WORKER_QUESTION)).assertIsDisplayed().performClick()
            compose.awaitScoutTranscript()
            compose.waitUntil(timeoutMillis = 10_000) {
                compose.runOnIdle { browser.state.messages.rows.any { it.id == sourceMessage && it.role == "assistant" } }
            }
            val transcript = compose.onNode(hasScrollToIndexAction())
            transcript.performScrollToKey(sourceMessage)
            awaitText("Save $WIDGET_FIRST to Library")
            transcript.performScrollToNode(hasText("Save $WIDGET_FIRST to Library"))
            compose.onNodeWithText("Save $WIDGET_FIRST to Library").assertIsDisplayed().performClick()
            compose.onNode(dialog and hasText("Save as new")).assertIsDisplayed().performClick()
            awaitWidgetSave(1)
            compose.onNode(dialog and hasText("Close")).performClick()

            transcript.performScrollToNode(hasText("Save $WIDGET_SECOND to Library"))
            compose.onNodeWithText("Save $WIDGET_SECOND to Library").assertIsDisplayed().performClick()
            val base = "$WIDGET_FIRST · after version 1"
            awaitText(base)
            compose.onNode(dialog and hasText(base)).assertIsDisplayed().performClick()
            compose.onNode(dialog and hasText("Save new version")).assertIsDisplayed().performClick()
            awaitWidgetSave(2)
            compose.onNode(dialog and hasText("Close")).performClick()

            openSavedWidgets()
            awaitText(WIDGET_FIRST)
            val widgetID = compose.runOnIdle {
                val widget = library.items.single()
                assertEquals(2L, widget.widgetRevision)
                widget.sourceID
            }
            compose.onNode(hasClickAction() and hasText(WIDGET_FIRST)).assertIsDisplayed().performClick()
            awaitText("Launch version 1")
            compose.runOnIdle { assertEquals(listOf(2L, 1L), library.widgetRevisions) }
            launchAndCheckWidget(1, "First revision control")
            launchAndCheckWidget(2, "Second revision control")
            compose.onNodeWithText("Back to Library").performClick()
            compose.onNodeWithText("Back to Scout").performClick()

            compose.runOnIdle { settings.state.loaded(ScoutProfileLoad.Loaded(other)) }
            openSavedWidgets()
            awaitText("No resources returned.")
            compose.onNodeWithText(WIDGET_FIRST).assertDoesNotExist()
            compose.runOnIdle { assertTrue(library.items.isEmpty()) }
            for (revision in 1..2) {
                val denied = transport.get(other, other.id,
                    "${other.baseURL}/api/saved-widgets/$widgetID/revisions/$revision",
                    other.authenticationMode, session = otherAccount) as ScoutReadResult.Response
                assertEquals(404, denied.status)
            }
            status("scout_guardian_widget", widgetID)
        } finally {
            compose.runOnIdle { store.clear() }
            vault.removeSession(other)
            assertNull(vault.loadSession(other))
        }
    }

    @Test
    fun refreshesGuardianStatusAsTheAvailableModelChanges() {
        val args = InstrumentationRegistry.getArguments()
        assumeTrue("Run through tools/qualify_guardian_worker.py --status", args.getString("scout_worker_phase") == "status")
        val port = checkNotNull(args.getString("scout_guardian_port")).toInt()
        val profile = ScoutEndpointProfile(
            UUID.fromString(args.getString("scout_worker_profile")), "Worker proof",
            "https://127.0.0.1:$port", ScoutTransport.custom, ScoutAuthMode.remoteSession,
        )
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        val account = checkNotNull(androidScoutCredentialVault(context).loadSession(profile))
        val (auth, _) = fixtureTransport(checkNotNull(args.getString("scout_guardian_certificate")))
        val paths = ConcurrentLinkedQueue<String>()
        val wrongCredential = AtomicBoolean(false)
        val transport = ScoutHttpsReads(auth.newBuilder().addNetworkInterceptor { chain ->
            val request = chain.request()
            paths.add(request.url.encodedPath)
            if (request.header("Authorization") != "Bearer ${account.token}" || request.header("X-API-Key") != null ||
                request.header("X-Guardian-Account-Session") != null) wrongCredential.set(true)
            chain.proceed(request)
        }, System::currentTimeMillis)
        val store = ViewModelStore()
        try {
            val response = transport.get(profile, profile.id, "${profile.baseURL}/api/llm/catalog",
                profile.authenticationMode, session = account) as ScoutReadResult.Response
            assertEquals(200, response.status)
            val catalog = Json.parseToJsonElement(response.body.decodeToString()).jsonObject
            val local = catalog.getValue("providers").jsonArray.map { it.jsonObject }
                .single { it.getValue("id").jsonPrimitive.content == "local" }
            val entry = local.getValue("models").jsonArray.map { it.jsonObject }
                .single { it.getValue("id").jsonPrimitive.content == "scout-fixture" }
            val catalogLabel = entry.getValue("displayName").jsonPrimitive.content
            val (settings) = mountRoot(store, profile, transport)
            val guardian = "Guardian is reachable. Authentication has not been verified."
            val modelPath = "The server reports a model path is available."
            val noModelPath = "The server reports no model path is available."
            val denied = "Check the authentication mode and credential in Connection settings."

            openGuardianServerStatus()
            awaitText(modelPath)
            compose.onNodeWithText(guardian).performScrollTo().assertIsDisplayed()
            compose.onNodeWithText("Status: ok").performScrollTo().assertIsDisplayed()
            compose.onNodeWithText("Model: scout-fixture").performScrollTo().assertIsDisplayed()
            awaitText(catalogLabel)
            compose.onNodeWithText(catalogLabel).performScrollTo().assertIsDisplayed()
            assertTrue(paths.containsAll(listOf("/health", "/api/health/llm", "/api/llm/catalog")))
            status("scout_diagnostics_catalog", catalogLabel)
            status("scout_diagnostics_healthy", "ok")

            awaitModelHealth(transport, profile, account, expectedStatus = "down", available = false)
            compose.onNodeWithText("Refresh").performScrollTo().assertIsDisplayed().performClick()
            awaitText(noModelPath)
            compose.onNodeWithText(guardian).performScrollTo().assertIsDisplayed()
            compose.onNodeWithText("Status: down").performScrollTo().assertIsDisplayed()
            compose.onNodeWithText(modelPath).assertDoesNotExist()
            status("scout_diagnostics_missing", "down")

            awaitModelHealth(transport, profile, account, expectedStatus = "ok", available = true)
            compose.onNodeWithText("Refresh").performScrollTo().assertIsDisplayed().performClick()
            awaitText(modelPath)
            compose.onNodeWithText(guardian).performScrollTo().assertIsDisplayed()
            compose.onNodeWithText("Status: ok").performScrollTo().assertIsDisplayed()
            awaitText(catalogLabel)
            compose.onNodeWithText(catalogLabel).performScrollTo().assertIsDisplayed()
            compose.onNodeWithText(noModelPath).assertDoesNotExist()
            assertFalse(wrongCredential.get())

            compose.onNodeWithText("Back to Scout").performScrollTo().assertIsDisplayed().performClick()
            val dispatched = paths.size
            compose.runOnIdle { settings.state.loaded(ScoutProfileLoad.Loaded(profile.copy(id = UUID.randomUUID()))) }
            openGuardianServerStatus()
            compose.waitUntil(timeoutMillis = 10_000) {
                compose.onAllNodesWithText(denied).fetchSemanticsNodes().size == 3
            }
            compose.onNodeWithText(guardian).assertDoesNotExist()
            compose.onNodeWithText(catalogLabel).assertDoesNotExist()
            assertEquals(dispatched, paths.size)
            status("scout_diagnostics_restored", "ok,missing_session_no_dispatch")
        } finally {
            compose.runOnIdle { store.clear() }
        }
    }

    private fun awaitModelHealth(transport: ScoutHttpsReads, profile: ScoutEndpointProfile, account: ScoutAccountSession,
        expectedStatus: String, available: Boolean) {
        compose.waitUntil(timeoutMillis = 24_000) {
            val result = transport.get(profile, profile.id, "${profile.baseURL}/api/health/llm",
                profile.authenticationMode, session = account) as? ScoutReadResult.Response
            if (result == null || result.status != 200) return@waitUntil false
            val evidence = Json.parseToJsonElement(result.body.decodeToString()).jsonObject
            evidence.getValue("status").jsonPrimitive.content == expectedStatus &&
                evidence.getValue("details").jsonObject.getValue("models_available").jsonPrimitive.boolean == available
        }
    }

    private fun awaitWidgetSave(revision: Int) {
        val status = "Version $revision saved to Library."
        try {
            awaitText(status)
        } catch (error: ComposeTimeoutException) {
            val dialog = compose.onNode(isDialog(), useUnmergedTree = true)
            throw AssertionError("Expected $status\n${dialog.printToString(maxDepth = 6)}", error)
        }
    }

    private fun openSavedWidgets() {
        compose.pickScoutDestination("Library")
        awaitText("Saved widgets")
        compose.onNode(hasText("Saved widgets") and isSelectable())
            .performScrollTo().assertIsDisplayed().performClick()
    }

    private fun launchAndCheckWidget(revision: Int, text: String) {
        compose.onNodeWithText("Launch version $revision").assertIsDisplayed().performClick()
        val automation = InstrumentationRegistry.getInstrumentation().uiAutomation
        compose.waitUntil(timeoutMillis = 10_000) { hasWebControl(automation.rootInActiveWindow, text) }
        compose.onNode(hasAnyAncestor(isDialog()) and hasText("Close")).performClick()
        compose.waitUntil(timeoutMillis = 5_000) { !hasWebControl(automation.rootInActiveWindow, text) }
    }

    private fun hasWebControl(node: AccessibilityNodeInfo?, text: String): Boolean {
        if (node == null) return false
        if (node.text?.toString() == text || node.contentDescription?.toString() == text) return true
        return (0 until node.childCount).any { hasWebControl(node.getChild(it), text) }
    }

    @Test
    fun confirmsGuardianThreadShortcutsWithTheAndroidDeviceCredential() {
        val args = InstrumentationRegistry.getArguments()
        assumeTrue("Run through tools/qualify_guardian_account.py --shortcuts",
            args.getString("scout_guardian_shortcuts") == "true")
        val pin = checkNotNull(args.getString("scout_shortcut_pin"))
        check(pin.matches(Regex("[0-9]{6}")))
        val instrumentation = InstrumentationRegistry.getInstrumentation()
        val manager = instrumentation.targetContext.getSystemService(KeyguardManager::class.java)
        assertTrue(manager.isDeviceSecure)
        assertFalse(manager.isDeviceLocked)

        val base = "https://127.0.0.1:${checkNotNull(args.getString("scout_guardian_port")).toInt()}"
        val (auth, _) = fixtureTransport(checkNotNull(args.getString("scout_guardian_certificate")))
        val profile = ScoutEndpointProfile(UUID.randomUUID(), "Shortcut fixture", base,
            ScoutTransport.custom, ScoutAuthMode.remoteSession)
        val account = fixtureLogin(auth, profile, "shortcut-owner")
        val other = fixtureLogin(auth, profile.copy(id = UUID.randomUUID()), "shortcut-other")
        val seedTitle = "Owned shortcut seed"
        val otherTitle = "Other account shortcut seed"
        val newTitle = "Confirmed shortcut draft"

        fun seed(session: ScoutAccountSession, title: String) {
            val body = buildJsonObject {
                put("role", "user")
                put("content", "Fixture message")
                put("title", title)
                put("user_id", JsonNull)
            }.toString().toRequestBody("application/json".toMediaType())
            val request = Request.Builder().url("$base/api/chat/messages")
                .header("Authorization", "Bearer ${session.token}").post(body).build()
            auth.newCall(request).execute().use { assertTrue(it.isSuccessful) }
        }
        seed(account, seedTitle)
        seed(other, otherTitle)

        data class ObservedRequest(val method: String, val path: String, val query: String?, val correctlyScoped: Boolean,
            val expectedBody: Boolean)
        val requests = ConcurrentLinkedQueue<ObservedRequest>()
        val responses = ConcurrentLinkedQueue<String>()
        val vault = androidScoutCredentialVault(instrumentation.targetContext)

        // Each real MainActivity builds its own client. A separate pool also keeps fixture seeding
        // connections out of the production shortcut path.
        fun newShortcutClient(): ScoutThreadShortcuts {
            val transport = ScoutHttpsReads(auth.newBuilder().connectionPool(ConnectionPool()).addNetworkInterceptor { chain ->
                val request = chain.request()
                val body = Buffer().also { request.body?.writeTo(it) }.readUtf8()
                val accountBound = request.header("Authorization") == "Bearer ${account.token}" &&
                    request.header("X-API-Key") == null && request.header("X-Guardian-Account-Session") == null
                val expectedBody = when (request.method) {
                    "GET" -> body.isEmpty()
                    "POST" -> body == buildJsonObject { put("title", newTitle) }.toString()
                    else -> false
                }
                requests.add(ObservedRequest(request.method, request.url.encodedPath, request.url.encodedQuery,
                    accountBound, expectedBody))
                try {
                    chain.proceed(request).also { response ->
                        val body = runCatching { Json.parseToJsonElement(response.peekBody(8192).string()).jsonObject }.getOrNull()
                        responses.add("status=${response.code}, ok=${body?.get("ok")}, rows=${(body?.get("threads") as? kotlinx.serialization.json.JsonArray)?.size}")
                    }
                } catch (error: java.io.IOException) {
                    responses.add(error.cause?.javaClass?.simpleName ?: error.javaClass.simpleName)
                    throw error
                }
            }, System::currentTimeMillis)
            return ScoutThreadShortcuts(vault, transport)
        }

        val profiles = androidScoutEndpointProfileStore(instrumentation.targetContext)
        assertEquals(ScoutProfileLoad.Absent, profiles.load())

        fun enterTitle(value: String) {
            compose.onNode(hasSetTextAction() and hasText("Thread title")).performSemanticsAction(SemanticsActions.SetText) {
                assertTrue(it(AnnotatedString(value)))
            }
        }

        fun closeDialog() {
            compose.onNodeWithText("Close").performClick()
            compose.onNodeWithText("Confirm on this device").assertDoesNotExist()
        }

        fun shell(command: String): String =
            ParcelFileDescriptor.AutoCloseInputStream(instrumentation.uiAutomation.executeShellCommand(command))
                .bufferedReader().use { it.readText() }

        fun focusedActivity() = shell("dumpsys window").lineSequence().firstOrNull { "mFocusedApp=" in it }.orEmpty()

        fun awaitFocusedActivity(component: String) {
            var focused = ""
            try {
                compose.waitUntil(timeoutMillis = 10_000) {
                    focused = focusedActivity()
                    component in focused
                }
            } catch (error: ComposeTimeoutException) {
                throw AssertionError("Expected focus on $component. Last focused Activity was $focused", error)
            }
        }

        fun launcherBounds(labels: Set<String>): Rect {
            fun find(node: AccessibilityNodeInfo?): Rect? {
                if (node == null) return null
                if (node.text?.toString() in labels || node.contentDescription?.toString() in labels) {
                    val bounds = Rect()
                    node.getBoundsInScreen(bounds)
                    if (node.isVisibleToUser && !bounds.isEmpty) return bounds
                }
                for (i in 0 until node.childCount) find(node.getChild(i))?.let { return it }
                return null
            }

            var found: Rect? = null
            try {
                compose.waitUntil(timeoutMillis = 10_000) {
                    val root = instrumentation.uiAutomation.rootInActiveWindow
                    found = if (root?.packageName?.toString() == "com.android.launcher3") find(root) else null
                    found != null
                }
            } catch (error: ComposeTimeoutException) {
                throw AssertionError("Launcher3 did not expose $labels", error)
            }
            return checkNotNull(found)
        }

        fun launch(shortLabel: Int, fullLabel: Int) {
            shell("input keyevent KEYCODE_HOME")
            awaitFocusedActivity("com.android.launcher3")
            val automation = instrumentation.uiAutomation
            automation.waitForIdle(350, 5_000)
            val screen = Rect()
            checkNotNull(automation.rootInActiveWindow).getBoundsInScreen(screen)
            val x = screen.centerX()
            shell("input swipe $x ${screen.bottom - screen.height() / 13} $x ${screen.top + screen.height() / 7} 360")
            val icon = launcherBounds(setOf(instrumentation.targetContext.getString(R.string.app_name)))
            automation.waitForIdle(350, 5_000)
            val iconX = icon.centerX()
            val iconY = icon.top + minOf(icon.width(), icon.height()) / 2
            shell("input swipe $iconX $iconY $iconX $iconY 750")
            val menu = launcherBounds(setOf(instrumentation.targetContext.getString(shortLabel),
                instrumentation.targetContext.getString(fullLabel)))
            shell("input tap ${menu.centerX()} ${menu.centerY()}")
            awaitFocusedActivity("${instrumentation.targetContext.packageName}/.MainActivity")
            awaitText(instrumentation.targetContext.getString(fullLabel))
        }

        fun openDevicePrompt(expectedCalls: Int) {
            compose.onNodeWithText("Confirm on this device").assertIsEnabled().performClick()
            awaitFocusedActivity("com.android.settings/.password.ConfirmDeviceCredentialActivity")
            assertEquals(expectedCalls, requests.size)
        }

        fun confirmDevice() {
            compose.waitUntil(timeoutMillis = 10_000) {
                val keyboard = shell("dumpsys input_method")
                "mInputShown=true" in keyboard &&
                    keyboard.lineSequence().any { "mServedView=" in it && "id/lockPassword" in it }
            }
            val automation = instrumentation.uiAutomation
            automation.waitForIdle(250, 5_000)
            shell("input text $pin")
            automation.waitForIdle(350, 5_000)
            if ("com.android.settings/.password.ConfirmDeviceCredentialActivity" in focusedActivity()) {
                shell("input keyevent KEYCODE_ENTER")
            }
        }

        fun awaitResult(label: String) {
            try {
                awaitText(label)
            } catch (error: ComposeTimeoutException) {
                val app = instrumentation.targetContext
                val notices = listOf(R.string.shortcut_cancelled, R.string.shortcut_selection_changed,
                    R.string.shortcut_read_unavailable, R.string.shortcut_write_unconfirmed,
                    R.string.shortcut_credential_required).map(app::getString).filter {
                    compose.onAllNodesWithText(it).fetchSemanticsNodes().isNotEmpty()
                }
                throw AssertionError("Missing shortcut result $label. Requests: ${requests.toList()}, responses: ${responses.toList()}, notices: $notices", error)
            }
        }

        val scoutActivity = "${instrumentation.targetContext.packageName}/.MainActivity"
        val application = instrumentation.targetContext.applicationContext as Application
        val shortcutClient = MainActivity::class.java.getDeclaredField("shortcutClient\$delegate").apply {
            isAccessible = true
        }
        val binding = object : Application.ActivityLifecycleCallbacks {
            override fun onActivityPreCreated(activity: Activity, state: Bundle?) {
                // Launcher3 may replace the task. Bind only the disposable trust and observer
                // in each new MainActivity before it creates the shortcut dialog.
                if (activity is MainActivity) shortcutClient.set(activity, lazy(::newShortcutClient))
            }
            override fun onActivityCreated(activity: Activity, state: Bundle?) = Unit
            override fun onActivityStarted(activity: Activity) = Unit
            override fun onActivityResumed(activity: Activity) = Unit
            override fun onActivityPaused(activity: Activity) = Unit
            override fun onActivityStopped(activity: Activity) = Unit
            override fun onActivitySaveInstanceState(activity: Activity, state: Bundle) = Unit
            override fun onActivityDestroyed(activity: Activity) = Unit
        }

        application.registerActivityLifecycleCallbacks(binding)
        try {
            assertEquals(ScoutProfileSave.Saved, profiles.save(profile))
            vault.saveSession(profile, account)
            compose.activityRule.scenario.onActivity { activity ->
                shortcutClient.set(activity, lazy(::newShortcutClient))
                ViewModelProvider(activity)[ScoutConnectionSettings::class.java].reload()
            }
            awaitText("Endpoint: Shortcut fixture")

            launch(R.string.shortcut_short_create, R.string.shortcut_create)
            enterTitle("Cancelled shortcut draft")
            openDevicePrompt(0)
            shell("input keyevent KEYCODE_BACK")
            awaitFocusedActivity(scoutActivity)
            awaitText("Device authentication was not confirmed.")
            assertTrue(requests.isEmpty())
            closeDialog()

            launch(R.string.shortcut_short_list, R.string.shortcut_list)
            openDevicePrompt(0)
            confirmDevice()
            awaitFocusedActivity(scoutActivity)
            awaitResult(seedTitle)
            compose.onNodeWithText(seedTitle).assertIsDisplayed()
            compose.onNodeWithText(otherTitle).assertDoesNotExist()
            closeDialog()

            launch(R.string.shortcut_short_create, R.string.shortcut_create)
            enterTitle(newTitle)
            openDevicePrompt(1)
            confirmDevice()
            awaitFocusedActivity(scoutActivity)
            awaitResult("Guardian confirmed this thread: $newTitle")
            compose.onNodeWithText("Guardian confirmed this thread: $newTitle").assertIsDisplayed()
            assertEquals(listOf(
                ObservedRequest("GET", "/api/chat/threads", "limit=50&offset=0", true, true),
                ObservedRequest("POST", "/api/chat/threads", null, true, true),
            ), requests.toList())
            status("scout_shortcut_launcher", "create-cancel,list,create")
        } finally {
            application.unregisterActivityLifecycleCallbacks(binding)
            vault.removeSession(profile)
            val saved = profiles.load()
            if (saved is ScoutProfileLoad.Loaded && saved.profile.id == profile.id) {
                AtomicFile(File(instrumentation.targetContext.noBackupFilesDir, "scout-endpoint.json")).delete()
            }
            assertEquals(ScoutProfileLoad.Absent, profiles.load())
            assertNull(vault.loadSession(profile))
        }
    }

    private fun status(key: String, value: String) {
        InstrumentationRegistry.getInstrumentation().sendStatus(2, Bundle().apply { putString(key, value) })
    }

    private fun fixtureTransport(certificateArgument: String): Pair<OkHttpClient, ScoutHttpsReads> {
        val certificate = Base64.decode(certificateArgument, Base64.NO_WRAP)
        val ca = CertificateFactory.getInstance("X.509").generateCertificate(certificate.inputStream()) as X509Certificate
        val trust = HandshakeCertificates.Builder().addTrustedCertificate(ca).build()
        val auth = OkHttpClient.Builder().proxy(Proxy.NO_PROXY)
            .sslSocketFactory(trust.sslSocketFactory(), trust.trustManager)
            .followRedirects(false).followSslRedirects(false)
            .callTimeout(6, TimeUnit.SECONDS)
            .build()
        return auth to ScoutHttpsReads(auth.newBuilder(), System::currentTimeMillis)
    }

    private fun fixtureLogin(auth: OkHttpClient, profile: ScoutEndpointProfile, account: String): ScoutAccountSession {
        val username = "scout-android-$account-${UUID.randomUUID()}"
        val body = buildJsonObject {
            put("username", username)
            put("password", UUID.randomUUID().toString())
        }.toString().toRequestBody("application/json".toMediaType())
        fun request(action: String) = Request.Builder()
            .url("${profile.baseURL}/api/auth/$action")
            .post(body)
            .build()

        auth.newCall(request("register")).execute().use { assertEquals(200, it.code) }
        return auth.newCall(request("login")).execute().use { response ->
            assertEquals(200, response.code)
            val result = Json.parseToJsonElement(checkNotNull(response.body).string()).jsonObject
            val subject = result.getValue("user_id").jsonPrimitive.content
            assertEquals(username, subject)
            ScoutAccountSession(checkNotNull(ScoutEndpointIdentity.from(profile)).scope,
                result.getValue("token").jsonPrimitive.content, subject,
                Math.multiplyExact(result.getValue("expires_at").jsonPrimitive.long, 1_000L))
        }
    }

    private fun mount(store: ViewModelStore, profile: ScoutEndpointProfile, transport: ScoutHttpsReads): ScoutConversationBrowser {
        lateinit var browser: ScoutConversationBrowser
        compose.activityRule.scenario.onActivity { activity ->
            browser = browserFor(store, activity.application, transport)
            browser.setForeground(true)
            browser.connect(profile)
            activity.setContent {
                ScoutTokenTheme {
                    ScoutConversationScreen(browser, profile, 0L, onNavigate = {})
                }
            }
        }
        return browser
    }

    private fun browserFor(store: ViewModelStore, application: Application, transport: ScoutHttpsReads): ScoutConversationBrowser {
        val factory = object : ViewModelProvider.Factory {
            override fun <T : ViewModel> create(modelClass: Class<T>): T =
                checkNotNull(modelClass.cast(ScoutConversationBrowser(application) { transport }))
        }
        return ViewModelProvider(store, factory)[ScoutConversationBrowser::class.java]
    }

    private fun workerReplyText(content: String?): String? =
        if (InstrumentationRegistry.getArguments().getString("scout_worker_widgets") == "true")
            content?.substringBefore("\n\n") else content

    private fun awaitText(text: String, timeout: Long = 10_000) {
        compose.waitUntil(timeoutMillis = timeout) {
            compose.onAllNodes(scoutEndpointLabel(text)).fetchSemanticsNodes().isNotEmpty()
        }
    }

    private fun awaitPersistedMessage(browser: ScoutConversationBrowser): Long {
        compose.waitUntil(timeoutMillis = 10_000) {
            compose.runOnIdle { browser.state.messages.rows.any { it.content == MESSAGE } }
        }
        return compose.runOnIdle {
            val row = browser.state.messages.rows.single()
            assertEquals("user", row.role)
            assertEquals(MESSAGE, row.content)
            row.id
        }
    }

    private companion object {
        const val WIDGET_FIRST = "Scout fixture player"
        const val WIDGET_SECOND = "Scout updated player"
        const val DOCUMENT_PROJECT = "Scout document fixture project"
        const val DOCUMENT_THREAD = "Scout linked document thread"
        const val DOCUMENT_NAME = "Scout fixture guide.txt"
        const val DOCUMENT_OPENING = "Scout document preview begins."
        const val DOCUMENT_END = "Scout document continuation."
        val DOCUMENT_TEXT = (DOCUMENT_OPENING + "\n").padEnd(8191, '-') + "\n" + DOCUMENT_END
        const val WORKER_QUESTION = "Scout worker fixture question"
        const val WORKER_REPLY = "Scout worker fixture reply."
        const val TITLE = "Android fixture draft"
        const val MESSAGE = "$TITLE\nMessage observed by Guardian."
    }
}
