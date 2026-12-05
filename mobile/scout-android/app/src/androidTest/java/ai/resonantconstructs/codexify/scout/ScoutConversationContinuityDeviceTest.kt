package ai.resonantconstructs.codexify.scout

import ai.resonantconstructs.codexify.scout.connection.ScoutAccountSession
import ai.resonantconstructs.codexify.scout.connection.ScoutAuthMode
import ai.resonantconstructs.codexify.scout.connection.ScoutConnectionSettings
import ai.resonantconstructs.codexify.scout.connection.ScoutEndpointIdentity
import ai.resonantconstructs.codexify.scout.connection.ScoutEndpointProfile
import ai.resonantconstructs.codexify.scout.connection.ScoutHealthResult
import ai.resonantconstructs.codexify.scout.connection.ScoutHostedNotice
import ai.resonantconstructs.codexify.scout.connection.ScoutHttpsReads
import ai.resonantconstructs.codexify.scout.connection.ScoutProfileLoad
import ai.resonantconstructs.codexify.scout.connection.ScoutProfileSave
import ai.resonantconstructs.codexify.scout.connection.ScoutTransport
import ai.resonantconstructs.codexify.scout.connection.androidScoutCredentialVault
import ai.resonantconstructs.codexify.scout.conversation.ScoutConversationBrowser
import ai.resonantconstructs.codexify.scout.conversation.ScoutPendingReply
import ai.resonantconstructs.codexify.scout.conversation.ScoutReplyJournalScope
import ai.resonantconstructs.codexify.scout.conversation.androidScoutReplyJournal
import ai.resonantconstructs.codexify.scout.design.ScoutAppearance
import ai.resonantconstructs.codexify.scout.design.ScoutTokenTheme
import ai.resonantconstructs.codexify.scout.library.ScoutLibraryModel
import ai.resonantconstructs.codexify.scout.ui.ScoutConnectionRoot
import ai.resonantconstructs.codexify.scout.ui.ScoutConversationScreen
import android.app.Application
import android.os.Bundle
import android.os.Process
import android.util.Base64
import androidx.activity.compose.setContent
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.assertIsNotEnabled
import androidx.compose.ui.test.assertIsSelected
import androidx.compose.ui.test.hasAnyAncestor
import androidx.compose.ui.test.hasAnyDescendant
import androidx.compose.ui.test.hasScrollToIndexAction
import androidx.compose.ui.test.hasContentDescription
import androidx.compose.ui.test.hasSetTextAction
import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.isDialog
import androidx.compose.ui.test.isSelectable
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.compose.ui.test.onNodeWithContentDescription
import androidx.compose.ui.test.isDisplayed
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollTo
import androidx.compose.ui.test.performScrollToKey
import androidx.compose.ui.test.performSemanticsAction
import androidx.compose.ui.test.performTextInput
import androidx.compose.ui.text.AnnotatedString
import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.ViewModelStore
import androidx.test.platform.app.InstrumentationRegistry
import java.net.InetAddress
import java.net.Proxy
import java.security.cert.CertificateFactory
import java.security.cert.X509Certificate
import java.util.UUID
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicInteger
import java.util.concurrent.atomic.AtomicReference
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import okhttp3.OkHttpClient
import okhttp3.mockwebserver.Dispatcher
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import okhttp3.mockwebserver.RecordedRequest
import okhttp3.mockwebserver.SocketPolicy
import okhttp3.tls.HandshakeCertificates
import okhttp3.tls.HeldCertificate
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Assume.assumeTrue
import org.junit.Rule
import org.junit.Test

class ScoutConversationContinuityDeviceTest {
    @get:Rule
    val compose = createAndroidComposeRule<MainActivity>()

    @Test
    fun auxiliaryScreensReturnToTheWorkspaceAndRetainOnlyTheCurrentConversationScope() {
        val fixture = ContinuityFixture(workspaceMessages = true)
        withLoopbackFixture(fixture) { profile, transport ->
            val store = ViewModelStore()
            try {
                lateinit var settings: ScoutConnectionSettings
                lateinit var browser: ScoutConversationBrowser
                compose.activityRule.scenario.onActivity { activity ->
                    val models = ViewModelProvider(store, activity.defaultViewModelProviderFactory,
                        activity.defaultViewModelCreationExtras)
                    settings = models[ScoutConnectionSettings::class.java]
                    browser = fixtureBrowser(store, activity.application, transport)
                    val library = ScoutLibraryModel(activity.application) { transport }
                    val appearance = ScoutAppearance(activity.applicationContext)
                    activity.setContent {
                        ScoutTokenTheme(appearance.accent) {
                            ScoutConnectionRoot(settings, browser, library, appearance) { transport }
                        }
                    }
                }
                compose.waitUntil(timeoutMillis = 8_000) { compose.runOnIdle { !settings.state.busy } }
                compose.runOnIdle { settings.state.loaded(ScoutProfileLoad.Loaded(profile)) }
                openFixtureThread(browser)
                val editor = hasSetTextAction() and hasContentDescription("Message Guardian")
                val draft = "Keep this unsent draft"
                compose.onNode(editor).performSemanticsAction(SemanticsActions.SetText) {
                    assertTrue(it(AnnotatedString(draft)))
                }
                compose.waitUntil(timeoutMillis = 8_000) { compose.runOnIdle { browser.state.messages.loaded } }
                compose.onNodeWithTag("guardian-transcript")
                    .performScrollToKey(120L)
                compose.waitUntil(8_000) { compose.onNodeWithText("Workspace fixture message 20").isDisplayed() }
                val before = fixture.threadReads.get()

                openAuxiliary("Server status")
                awaitText("Guardian is reachable. Authentication has not been verified.")
                awaitText("Diagnostic fixture")
                compose.onNodeWithText(draft).assertDoesNotExist()
                compose.onNodeWithText("Close").performScrollTo().performClick()
                compose.onNodeWithText(draft).assertIsDisplayed()
                compose.waitUntil(8_000) { compose.onNodeWithText("Workspace fixture message 20").isDisplayed() }
                compose.runOnIdle { assertEquals(42L, browser.state.thread?.id) }
                assertEquals(before, fixture.threadReads.get())

                openAuxiliary("Connection settings")
                val check = compose.runOnIdle { checkNotNull(settings.state.beginProbe()) }
                compose.waitForIdle()
                compose.runOnIdle {
                    assertTrue(settings.state.busy)
                    assertEquals(42L, browser.state.thread?.id)
                    settings.state.finishProbe(check, ScoutHealthResult.Unavailable)
                }
                compose.activityRule.scenario.onActivity { it.onBackPressedDispatcher.onBackPressed() }
                compose.onNodeWithText(draft).assertIsDisplayed()
                compose.waitUntil(8_000) { compose.onNodeWithText("Workspace fixture message 20").isDisplayed() }
                compose.runOnIdle { assertEquals(42L, browser.state.thread?.id) }

                openAuxiliary("Connection settings")
                val renamed = profile.copy(name = "Renamed loopback", transport = ScoutTransport.tailscale)
                compose.runOnIdle {
                    settings.state.edit(renamed)
                    settings.state.saved(renamed, ScoutProfileSave.Saved)
                }
                compose.onNodeWithText("Close").performScrollTo().performClick()
                compose.onNode(scoutEndpointLabel("Endpoint: Renamed loopback")).assertIsDisplayed()
                compose.onNodeWithText(draft).assertIsDisplayed()
                compose.waitUntil(8_000) { compose.onNodeWithText("Workspace fixture message 20").isDisplayed() }
                assertEquals(before, fixture.threadReads.get())

                openAuxiliary("Connection settings")
                compose.runOnIdle { settings.state.finishHosted(ScoutHostedNotice.CredentialReplaced, credentialsMayHaveChanged = true) }
                compose.waitUntil(timeoutMillis = 8_000) { compose.runOnIdle { browser.state.thread == null } }
                compose.onNodeWithText("Close").performScrollTo().performClick()
                awaitText("What’s on your mind?")
                compose.onNodeWithText(draft).assertDoesNotExist()
                compose.runOnIdle { assertEquals(1L, browser.state.credentialGeneration) }

                for (workspace in listOf("Guardian Feed", "Library", "Spaces")) {
                    compose.pickScoutDestination(workspace)
                    val documents = compose.onNode(hasText("Documents") and isSelectable())
                    if (workspace == "Library") documents.performClick()
                    openAuxiliary("Connection settings")
                    if (workspace == "Library") {
                        val relabeled = renamed.copy(name = "Library loopback", transport = ScoutTransport.localNetwork)
                        compose.runOnIdle {
                            settings.state.edit(relabeled)
                            settings.state.saved(relabeled, ScoutProfileSave.Saved)
                        }
                    }
                    compose.onNodeWithText("Close").performScrollTo().performClick()
                    compose.onNodeWithText(workspace).assertIsDisplayed()
                    if (workspace == "Library") documents.assertIsSelected()
                    compose.onNodeWithText("Back to Scout").performClick()
                }

                openFixtureThread(browser)
                compose.onNode(editor).performSemanticsAction(SemanticsActions.SetText) {
                    assertTrue(it(AnnotatedString(draft)))
                }
                openAuxiliary("Connection settings")
                val replacement = profile.copy(id = UUID.randomUUID(), name = "Replacement profile")
                compose.runOnIdle { settings.state.loaded(ScoutProfileLoad.Loaded(replacement)) }
                compose.waitUntil(timeoutMillis = 8_000) { compose.runOnIdle { browser.state.thread == null } }
                compose.onNodeWithText("Close").performScrollTo().performClick()
                awaitText("Endpoint: Replacement profile")
                compose.waitUntil(timeoutMillis = 8_000) {
                    compose.runOnIdle { browser.state.threads.failure != null && !browser.state.projects.loading }
                }
                compose.onNodeWithText(draft).assertDoesNotExist()
                compose.onNodeWithText("Fixture thread").assertDoesNotExist()
                assertEquals(0, fixture.messageWrites.get())
                assertEquals(0, fixture.completionWrites.get())
                assertEquals(0, fixture.unexpectedRequests.get())
            } finally {
                compose.runOnIdle { store.clear() }
            }
        }
    }

    private fun openAuxiliary(label: String) {
        val floating = compose.onNodeWithContentDescription("More options")
        if (floating.isDisplayed()) floating.performClick()
        else compose.onNodeWithText("More options").assertIsDisplayed().performClick()
        compose.onNodeWithText(label).assertIsDisplayed().performClick()
    }

    @Test
    fun lostCompletionResponseRecoversThroughAndroidStorageAndScopedTlsWithoutResubmission() {
        val fixture = ContinuityFixture()
        withLoopbackFixture(fixture) { profile, transport ->
            val context = InstrumentationRegistry.getInstrumentation().targetContext
            val journalScope = checkNotNull(ScoutReplyJournalScope.from(profile, 42, "fixture-account"))
            val journal = androidScoutReplyJournal(context)
            val initial = ViewModelStore()
            val reopened = ViewModelStore()
            try {
                openFixtureThread(mount(initial, profile, transport))
                val editor = hasSetTextAction() and hasContentDescription("Message Guardian")
                compose.waitUntil(timeoutMillis = 8_000) { compose.onAllNodes(editor).fetchSemanticsNodes().isNotEmpty() }
                compose.onNode(editor).performTextInput("Fixture question")
                compose.messageOption("Save message only").performClick()
                awaitText("Guardian saved the message.")
                assertEquals(1, fixture.messageWrites.get())
                assertEquals(0, fixture.completionWrites.get())

                compose.messageOption("Request a reply").performClick()
                awaitText("Guardian may have accepted the task. Refresh the transcript to check for a saved reply.")
                val originalTurn = checkNotNull(fixture.turn.get())
                assertEquals(ScoutPendingReply(originalTurn), journal.read(journalScope))

                compose.runOnIdle { initial.clear() }
                compose.activityRule.scenario.recreate()
                fixture.revealTask.set(true)
                openFixtureThread(mount(reopened, profile, transport))
                awaitText("Guardian is writing a reply…")
                compose.waitUntil(timeoutMillis = 12_000) { fixture.readbackWhileReplyMissing.get() > 0 }
                assertEquals(ScoutPendingReply(originalTurn, fixture.task), journal.read(journalScope))
                compose.onNodeWithText("Guardian saved the reply.").assertDoesNotExist()
                compose.onNodeWithText("Persisted fixture assistant.").assertDoesNotExist()
                compose.onNodeWithText("Transient stream text.").assertDoesNotExist()

                fixture.revealAssistant.set(true)
                awaitText("Guardian saved the reply.")
                compose.onNodeWithTag("guardian-transcript")
                    .performScrollToKey(72L)
                awaitText("Persisted fixture assistant.")
                compose.onNodeWithText("Persisted fixture assistant.").assertIsDisplayed()
                assertEquals(originalTurn, fixture.turn.get())
                assertEquals(1, fixture.messageWrites.get())
                assertEquals(1, fixture.completionWrites.get())
                assertEquals(1, fixture.streamReads.get())
                assertEquals(0, fixture.unexpectedRequests.get())
                assertNull(journal.read(journalScope))
            } finally {
                compose.runOnIdle {
                    initial.clear()
                    reopened.clear()
                }
                fixture.turn.get()?.let { assertTrue(journal.clear(journalScope, it)) }
            }
        }
    }

    @Test
    fun lostMessageResponseAllowsReadOnlyReviewAndConfirmedLocalDiscardWithoutReplay() {
        val fixture = ContinuityFixture(loseMessageResponse = true)
        withLoopbackFixture(fixture) { profile, transport ->
            val store = ViewModelStore()
            try {
                val browser = mount(store, profile, transport)
                openFixtureThread(browser)
                val editor = hasSetTextAction() and hasContentDescription("Message Guardian")
                compose.waitUntil(timeoutMillis = 8_000) { compose.onAllNodes(editor).fetchSemanticsNodes().isNotEmpty() }
                compose.onNode(editor).performTextInput("Fixture question")
                compose.onNodeWithContentDescription("Send").performClick()
                awaitText("Guardian may have saved this message. Review the conversation before starting a new draft.")
                compose.onNodeWithContentDescription("Message Guardian").assertIsNotEnabled()
                compose.onNodeWithText("Request a reply").assertDoesNotExist()

                val priorReadCount = fixture.messageReads.get()
                compose.onNodeWithText("Refresh transcript").performClick()
                compose.waitUntil(timeoutMillis = 8_000) {
                    fixture.messageReads.get() > priorReadCount && compose.runOnIdle {
                        browser.state.messages.rows.any { it.id == 71L }
                    }
                }
                compose.onNodeWithTag("guardian-transcript")
                    .performScrollToKey(71L)
                compose.onNodeWithText("Fixture question").assertIsDisplayed()
                compose.onNodeWithText("Guardian saved the message.").assertDoesNotExist()

                compose.onNodeWithText("Discard held draft").performClick()
                compose.onNode(hasText("Fixture question") and hasAnyAncestor(isDialog())).assertIsDisplayed()
                compose.onNodeWithText("Cancel").performClick()
                compose.onNodeWithContentDescription("Message Guardian").assertIsNotEnabled()
                compose.onNodeWithText("Discard held draft").performClick()
                compose.onNodeWithText("Discard draft").performClick()
                compose.onNodeWithText("Discard held draft").assertDoesNotExist()
                compose.messageOption("Save message only").assertIsNotEnabled()
                compose.onNodeWithText("Fixture question").assertIsDisplayed()
                compose.runOnIdle { assertEquals("", browser.state.composer.current?.text) }
                assertEquals(1, fixture.messageWrites.get())
                assertEquals(0, fixture.completionWrites.get())
                assertEquals(0, fixture.unexpectedRequests.get())
            } finally {
                compose.runOnIdle { store.clear() }
            }
        }
    }

    @Test
    fun reviewingAThreadlessUnconfirmedDraftReturnsToTheListWithoutLosingTheHold() {
        val fixture = ContinuityFixture(loseMessageResponse = true)
        withLoopbackFixture(fixture) { profile, transport ->
            val store = ViewModelStore()
            try {
                mount(store, profile, transport)
                awaitText("What’s on your mind?")
                compose.onNode(hasSetTextAction() and hasContentDescription("Message Guardian")).performTextInput("Fixture question")
                compose.onNodeWithContentDescription("Send").assertIsDisplayed().performClick()
                awaitText("Review conversations")
                val priorReadCount = fixture.threadReads.get()

                compose.onNodeWithText("Review conversations").assertIsDisplayed().performClick()
                awaitText("Threads")
                compose.waitUntil(timeoutMillis = 8_000) { fixture.threadReads.get() > priorReadCount }
                compose.onNodeWithContentDescription("New conversation").performClick()
                compose.onNodeWithText("Discard held draft").assertIsDisplayed().performClick()
                compose.onNode(hasText("Fixture question") and hasAnyAncestor(isDialog())).assertIsDisplayed()
                compose.onNodeWithText("Discard draft").performClick()
                compose.messageOption("Save message only").assertIsNotEnabled()
                assertEquals(1, fixture.messageWrites.get())
                assertEquals(0, fixture.completionWrites.get())
                assertEquals(0, fixture.unexpectedRequests.get())
            } finally {
                compose.runOnIdle { store.clear() }
            }
        }
    }

    // The host fixture and dedicated emulator outlive each instrumentation invocation.
    @Test
    fun recoverReplyAcrossProcessDeathWithHostFixture() {
        val args = InstrumentationRegistry.getArguments()
        val phase = args.getString("scout_cold_phase")
        assumeTrue("Run through tools/qualify_cold_process.py", phase != null)

        val port = checkNotNull(args.getString("scout_cold_port")).toInt()
        val profile = ScoutEndpointProfile(
            UUID.fromString(args.getString("scout_cold_profile")), "Cold process fixture",
            "https://127.0.0.1:$port", ScoutTransport.custom, ScoutAuthMode.remoteSession,
        )
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        val vault = androidScoutCredentialVault(context)
        val subject = "fixture-account"
        val journalScope = checkNotNull(ScoutReplyJournalScope.from(profile, 42, subject))
        val journal = androidScoutReplyJournal(context)

        if (phase == "cleanup") {
            journal.read(journalScope)?.let { assertTrue(journal.clear(journalScope, it.turnID)) }
            vault.removeSession(profile)
            assertNull(journal.read(journalScope))
            assertNull(vault.loadSession(profile))
            return
        }

        val certificate = Base64.decode(checkNotNull(args.getString("scout_cold_certificate")), Base64.NO_WRAP)
        val fixtureCA = CertificateFactory.getInstance("X.509")
            .generateCertificate(certificate.inputStream()) as X509Certificate
        val trust = HandshakeCertificates.Builder().addTrustedCertificate(fixtureCA).build()
        val transport = ScoutHttpsReads(OkHttpClient.Builder()
            .proxy(Proxy.NO_PROXY)
            .sslSocketFactory(trust.sslSocketFactory(), trust.trustManager)) { 1_000L }
        val scope = checkNotNull(ScoutEndpointIdentity.from(profile)).scope
        val fixtureToken = "fixture-process-continuity"

        if (phase == "interrupt") {
            assertNull(journal.read(journalScope))
            assertNull(vault.loadSession(profile))
            vault.saveSession(profile, ScoutAccountSession(scope, fixtureToken, subject, 10_000))
        } else {
            check(phase == "recover")
            check(Process.myPid() != checkNotNull(args.getString("scout_cold_previous_pid")).toInt())
            val originalTurn = UUID.fromString(args.getString("scout_cold_turn"))
            assertEquals(ScoutPendingReply(originalTurn), journal.read(journalScope))
            val session = checkNotNull(vault.loadSession(profile))
            assertTrue(session.token == fixtureToken)
            assertEquals(subject, session.userID)
            assertEquals(scope, session.scope)
        }

        val store = ViewModelStore()
        try {
            openFixtureThread(mount(store, profile, transport))
            if (phase == "interrupt") {
                val editor = hasSetTextAction() and hasContentDescription("Message Guardian")
                compose.waitUntil(timeoutMillis = 8_000) { compose.onAllNodes(editor).fetchSemanticsNodes().isNotEmpty() }
                compose.onNode(editor).performTextInput("Fixture question")
                compose.messageOption("Save message only").performClick()
                awaitText("Guardian saved the message.")
                compose.messageOption("Request a reply").performClick()
                awaitText("Guardian may have accepted the task. Refresh the transcript to check for a saved reply.")
                val pending = checkNotNull(journal.read(journalScope))
                assertNull(pending.taskID)
                InstrumentationRegistry.getInstrumentation().sendStatus(2, Bundle().apply {
                    putString("scout_cold_ready", "${Process.myPid()},${pending.turnID}")
                })
                CountDownLatch(1).await(50, TimeUnit.SECONDS)
                error("Host did not stop the interrupted app process")
            }
            awaitText("Guardian saved the reply.")
            compose.onNodeWithTag("guardian-transcript")
                .performScrollToKey(72L)
            awaitText("Persisted fixture assistant.")
            compose.onNodeWithText("Persisted fixture assistant.").assertIsDisplayed()
            assertNull(journal.read(journalScope))
            InstrumentationRegistry.getInstrumentation().sendStatus(2, Bundle().apply {
                putInt("scout_cold_recovered", Process.myPid())
            })
        } finally {
            compose.runOnIdle { store.clear() }
        }
    }

    private fun withLoopbackFixture(fixture: ContinuityFixture, run: (ScoutEndpointProfile, ScoutHttpsReads) -> Unit) {
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        val certificate = HeldCertificate.Builder().addSubjectAlternativeName("127.0.0.1").build()
        val trust = HandshakeCertificates.Builder().addTrustedCertificate(certificate.certificate).build()
        val transport = ScoutHttpsReads(OkHttpClient.Builder()
            .proxy(Proxy.NO_PROXY)
            .sslSocketFactory(trust.sslSocketFactory(), trust.trustManager)) { 1_000L }

        MockWebServer().use { server ->
            val tls = HandshakeCertificates.Builder().heldCertificate(certificate).build()
            server.useHttps(tls.sslSocketFactory(), false)
            server.dispatcher = fixture
            server.start(InetAddress.getByName("127.0.0.1"), 0)
            val profile = ScoutEndpointProfile(UUID.randomUUID(), "Loopback continuity",
                "https://127.0.0.1:${server.port}", ScoutTransport.custom, ScoutAuthMode.remoteSession)
            val scope = checkNotNull(ScoutEndpointIdentity.from(profile)).scope
            val vault = androidScoutCredentialVault(context)
            vault.saveSession(profile, ScoutAccountSession(scope, fixture.token, "fixture-account", 10_000))
            try {
                run(profile, transport)
            } finally {
                vault.removeSession(profile)
            }
        }
    }

    private fun mount(store: ViewModelStore, profile: ScoutEndpointProfile, transport: ScoutHttpsReads): ScoutConversationBrowser {
        lateinit var browser: ScoutConversationBrowser
        compose.activityRule.scenario.onActivity { activity ->
            browser = fixtureBrowser(store, activity.application, transport)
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

    private fun fixtureBrowser(store: ViewModelStore, application: Application, transport: ScoutHttpsReads): ScoutConversationBrowser {
        val factory = object : ViewModelProvider.Factory {
            override fun <T : ViewModel> create(modelClass: Class<T>): T =
                checkNotNull(modelClass.cast(ScoutConversationBrowser(application) { transport }))
        }
        return ViewModelProvider(store, factory)[ScoutConversationBrowser::class.java]
    }

    private fun openFixtureThread(browser: ScoutConversationBrowser) {
        compose.openScoutDrawer()
        compose.waitUntil(timeoutMillis = 8_000) {
            compose.runOnIdle { browser.state.threads.rows.any { it.id == 42L } }
        }
        compose.onNode(hasScrollToIndexAction() and hasAnyDescendant(hasText("Threads"))).performScrollToKey(42L)
        compose.onNodeWithText("Fixture thread").performClick()
        compose.waitUntil(8_000) { compose.runOnIdle { browser.state.thread?.id == 42L } }
        compose.awaitScoutTranscript()
    }

    private fun awaitText(text: String) {
        compose.waitUntil(timeoutMillis = 12_000) {
            compose.onAllNodes(scoutEndpointLabel(text)).fetchSemanticsNodes().isNotEmpty()
        }
    }

    private class ContinuityFixture(private val loseMessageResponse: Boolean = false,
        private val workspaceMessages: Boolean = false) : Dispatcher() {
        val token = "fixture-continuity-session"
        val task = UUID(0, 81)
        val turn = AtomicReference<UUID>()
        val revealTask = AtomicBoolean(false)
        val revealAssistant = AtomicBoolean(false)
        val messageWrites = AtomicInteger()
        val messageReads = AtomicInteger()
        val threadReads = AtomicInteger()
        val completionWrites = AtomicInteger()
        val streamReads = AtomicInteger()
        val readbackWhileReplyMissing = AtomicInteger()
        val unexpectedRequests = AtomicInteger()
        private val terminalReceiptSent = AtomicBoolean(false)

        override fun dispatch(request: RecordedRequest): MockResponse {
            if (request.getHeader("Authorization") != "Bearer $token" ||
                request.getHeader("X-API-Key") != null || request.getHeader("X-Guardian-Account-Session") != null
            ) return unexpected(401)
            return when ("${request.method} ${request.path}") {
                "GET /health" -> json("""{"status":"ok","service":"core","timestamp":"2026-11-18T00:00:00Z","details":{}}""")
                "GET /api/health/llm" -> json("""{"status":"ok","service":"llm"}""")
                "GET /api/llm/catalog" -> json("""{"providers":[{"id":"fixture","displayName":"Diagnostic fixture"}]}""")
                "GET /api/media/images?limit=100&offset=0", "GET /api/media/images?limit=100&offset=0&tag=generated" ->
                    json("""{"images":[],"count":0}""")
                "GET /api/media/document-artifacts?limit=100&offset=0" -> json("""{"documents":[],"count":0}""")
                "GET /api/saved-widgets?limit=100&offset=0" -> json("""{"widgets":[],"count":0}""")
                "GET /api/projects" -> json("""{"projects":[]}""")
                "GET /api/chat/threads?limit=50&offset=0" -> {
                    threadReads.incrementAndGet()
                    json("""{"ok":true,"threads":[{"id":42,"title":"Fixture thread"}],"has_more":false}""")
                }
                "POST /api/chat/42/messages" -> persistUser(request, threadless = false)
                "POST /api/chat/messages" -> persistUser(request, threadless = true)
                "POST /api/chat/42/complete" -> acceptWithoutResponse(request)
                "GET /api/chat/42/messages?limit=50&offset=0" -> messages()
                "GET /api/chat/threads/42/tasks?limit=50&offset=0" -> receipts()
                "GET /api/tasks/$task/events?last_id=0-0" -> events()
                else -> unexpected(404)
            }
        }

        private fun persistUser(request: RecordedRequest, threadless: Boolean): MockResponse {
            val body = Json.parseToJsonElement(request.body.readUtf8()).jsonObject
            val expected = buildMap {
                put("role", JsonPrimitive("user"))
                put("content", JsonPrimitive("Fixture question"))
                if (threadless) {
                    put("title", JsonPrimitive("Fixture question"))
                    put("user_id", JsonNull)
                }
            }
            if (body.toMap() != expected || messageWrites.incrementAndGet() != 1) return unexpected(400)
            if (loseMessageResponse) return MockResponse().setSocketPolicy(SocketPolicy.DISCONNECT_AFTER_REQUEST)
            if (threadless) return unexpected(400)
            return json("""{"ok":true,"message":{"id":71,"thread_id":42}}""")
        }

        private fun acceptWithoutResponse(request: RecordedRequest): MockResponse {
            val body = Json.parseToJsonElement(request.body.readUtf8()).jsonObject
            if (body.keys != setOf("turn_id") || messageWrites.get() != 1 || completionWrites.incrementAndGet() != 1) {
                return unexpected(400)
            }
            turn.set(UUID.fromString(body.getValue("turn_id").jsonPrimitive.content))
            return MockResponse().setSocketPolicy(SocketPolicy.DISCONNECT_AFTER_REQUEST)
        }

        private fun receipts(): MockResponse {
            val rows = when {
                !revealTask.get() -> ""
                streamReads.get() == 0 -> """{"task_id":"$task","turn_id":"${turn.get()}","state":"running"}"""
                else -> {
                    terminalReceiptSent.set(true)
                    """{"task_id":"$task","turn_id":"${turn.get()}","event_type":"task.completed","completed_message_id":72}"""
                }
            }
            return json("""{"ok":true,"thread_id":42,"tasks":[$rows],"has_more":false}""")
        }

        private fun events(): MockResponse {
            if (!revealTask.get() || streamReads.incrementAndGet() != 1) return unexpected(404)
            val events = """
                id: 11-0
                event: task.state
                data: {"task_id":"$task","thread_id":42,"turn_id":"${turn.get()}","state":"STREAMING","content":"Transient stream text."}

                id: 12-0
                event: task.completed
                data: {"task_id":"$task","thread_id":42,"turn_id":"${turn.get()}"}
            """.trimIndent() + "\n\n"
            return MockResponse().setHeader("Content-Type", "text/event-stream").setBody(events)
        }

        private fun messages(): MockResponse {
            messageReads.incrementAndGet()
            val rows = mutableListOf<String>()
            if (workspaceMessages) {
                rows += (1..36).map {
                    """{"id":${100 + it},"thread_id":42,"role":"user","content":"Workspace fixture message $it"}"""
                }
            }
            if (messageWrites.get() > 0) {
                rows += """{"id":71,"thread_id":42,"role":"user","content":"Fixture question"}"""
            }
            if (revealAssistant.get()) {
                rows += """{"id":72,"thread_id":42,"role":"assistant","content":"Persisted fixture assistant.","turn_id":"${turn.get()}"}"""
            } else if (terminalReceiptSent.get()) {
                readbackWhileReplyMissing.incrementAndGet()
            }
            return json("""{"ok":true,"messages":[${rows.joinToString(",")}],"total":${rows.size},"has_more":false}""")
        }

        private fun json(body: String) = MockResponse().setHeader("Content-Type", "application/json").setBody(body)

        private fun unexpected(status: Int): MockResponse {
            unexpectedRequests.incrementAndGet()
            return MockResponse().setResponseCode(status)
        }
    }
}
