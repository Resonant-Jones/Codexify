package ai.resonantconstructs.codexify.scout

import ai.resonantconstructs.codexify.scout.connection.ScoutAuthMode
import ai.resonantconstructs.codexify.scout.connection.ScoutConnectionSettings
import ai.resonantconstructs.codexify.scout.connection.ScoutEndpointProfile
import ai.resonantconstructs.codexify.scout.connection.ScoutHttpsReads
import ai.resonantconstructs.codexify.scout.connection.ScoutProfileLoad
import ai.resonantconstructs.codexify.scout.connection.ScoutTransport
import ai.resonantconstructs.codexify.scout.conversation.ScoutConversationBrowser
import ai.resonantconstructs.codexify.scout.conversation.ScoutProject
import ai.resonantconstructs.codexify.scout.conversation.ScoutThreadSummary
import ai.resonantconstructs.codexify.scout.design.ScoutTokenTheme
import ai.resonantconstructs.codexify.scout.ui.ScoutConversationScreen
import android.graphics.Bitmap
import android.os.ParcelFileDescriptor
import androidx.activity.compose.setContent
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.ui.test.SemanticsMatcher
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.assertIsNotEnabled
import androidx.compose.ui.test.assertIsSelected
import androidx.compose.ui.test.click
import androidx.compose.ui.test.hasContentDescription
import androidx.compose.ui.test.hasSetTextAction
import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.hasTestTag
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.compose.ui.test.isDisplayed
import androidx.compose.ui.test.isFocused
import androidx.compose.ui.test.onRoot
import androidx.compose.ui.test.onAllNodesWithText
import androidx.compose.ui.test.onNodeWithContentDescription
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performTextInput
import androidx.compose.ui.test.performTextReplacement
import androidx.compose.ui.test.performTouchInput
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import androidx.lifecycle.ViewModelProvider
import androidx.test.platform.app.InstrumentationRegistry
import java.util.UUID
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Protocol
import okhttp3.Response
import okhttp3.ResponseBody.Companion.toResponseBody
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test

class ScoutGuardianWorkspaceVisualTest {
    @get:Rule
    val compose = createAndroidComposeRule<MainActivity>()

    @Test
    fun activityRecreationRetainsTheActualWorkspaceDraftAndProject() {
        val profile = ScoutEndpointProfile(UUID(0, 706), "Scoped workspace", "https://scout-fixture.invalid",
            ScoutTransport.custom, ScoutAuthMode.localAPIKey)
        lateinit var browser: ScoutConversationBrowser
        lateinit var settings: ScoutConnectionSettings
        compose.activityRule.scenario.onActivity { activity ->
            val models = ViewModelProvider(activity)
            browser = models[ScoutConversationBrowser::class.java]
            settings = models[ScoutConnectionSettings::class.java]
        }
        compose.waitUntil(8_000) { compose.runOnIdle { !settings.state.busy } }
        compose.runOnIdle {
            browser.state.connection(profile)
            browser.state.completeProjects(checkNotNull(browser.state.projects.begin(append = false)),
                listOf(ScoutProject(7, "General", "general", null), ScoutProject(8, "Notebook", null, null)))
            browser.state.threads.complete(checkNotNull(browser.state.threads.begin(append = false)), emptyList(), null)
            settings.state.loaded(ScoutProfileLoad.Loaded(profile))
        }
        compose.onNodeWithText("What’s on your mind?").assertIsDisplayed()
        compose.openScoutDrawer()
        compose.onNodeWithText("Projects").performClick()
        compose.onNodeWithText("Notebook").performClick()
        val opener = compose.onNodeWithContentDescription("Open Scout drawer")
        if (!opener.isDisplayed() && InstrumentationRegistry.getInstrumentation()
                .targetContext.resources.configuration.screenWidthDp < 840) {
            compose.onNodeWithContentDescription("Close Scout drawer").performClick()
        }
        compose.onNode(hasSetTextAction() and hasContentDescription("Message Guardian"))
            .performTextInput("Remember this draft")
        compose.activityRule.scenario.recreate()
        compose.onNodeWithText("Remember this draft").assertIsDisplayed()
        fun assertCurrentScope() {
            compose.runOnIdle {
                assertEquals(profile.id, browser.state.profile?.id)
                assertEquals(8L, browser.state.projectID)
                assertEquals("Remember this draft", browser.state.composer.current?.text)
            }
        }
        assertCurrentScope()
        if (InstrumentationRegistry.getArguments().getString("scout_workspace_resize") == "true") {
            val instrumentation = InstrumentationRegistry.getInstrumentation()
            fun shell(command: String) = ParcelFileDescriptor.AutoCloseInputStream(
                instrumentation.uiAutomation.executeShellCommand(command),
            ).bufferedReader().use { it.readText() }.trim()
            check("Override size: 900x1960" in shell("wm size") && "Override density: 400" in shell("wm density"))
            try {
                shell("wm size 1800x1200")
                shell("wm density 320")
                compose.waitUntil(12_000) {
                    compose.onNodeWithText("Threads").isDisplayed() &&
                        compose.onNodeWithText("Remember this draft").isDisplayed()
                }
                assertCurrentScope()
            } finally {
                shell("wm density 400")
                shell("wm size 900x1960")
            }
            compose.waitUntil(12_000) { compose.onNodeWithContentDescription("Open Scout drawer").isDisplayed() }
            compose.onNodeWithText("Remember this draft").assertIsDisplayed()
            assertCurrentScope()
        }
    }

    @Test
    fun guardianWorkspaceRetainsDraftAndOpensScopedTranscript() {
        val instrumentation = InstrumentationRegistry.getInstrumentation()
        val configuration = instrumentation.targetContext.resources.configuration
        val wide = configuration.screenWidthDp >= 840
        val prefix = InstrumentationRegistry.getArguments().getString("scout_visual_case")
        val accent = if (prefix == "light") 0x3459BA else 0xDE351B
        val profile = ScoutEndpointProfile(UUID(0, 705), "Visual fixture", "https://scout-fixture.invalid",
            ScoutTransport.custom, ScoutAuthMode.localAPIKey)
        lateinit var browser: ScoutConversationBrowser
        val thread = ScoutThreadSummary(62, "Planning a reading list", null, 7, "codexify", null,
            "2026-11-19T12:15:00Z", null)
        compose.activityRule.scenario.onActivity { activity ->
            browser = ScoutConversationBrowser(activity.application, ::transcriptFixture)
            browser.state.connection(profile)
            browser.state.completeProjects(checkNotNull(browser.state.projects.begin(append = false)),
                listOf(ScoutProject(7, "General", "general", null), ScoutProject(8, "Notebook", null, null)))
            browser.state.threads.complete(checkNotNull(browser.state.threads.begin(append = false)), listOf(thread), null)
            activity.setContent {
                ScoutTokenTheme(accent) {
                    ScoutConversationScreen(browser, profile, 0, onNavigate = {}, onAuxiliary = {})
                }
            }
        }
        compose.onNodeWithText("What’s on your mind?").assertIsDisplayed()
        compose.onNodeWithContentDescription("Send").assertIsNotEnabled()
        capture(prefix, "guardian-empty")
        val editor = compose.onNode(hasSetTextAction() and hasContentDescription("Message Guardian"))
        editor.performTouchInput { click() }
        editor.performTextInput("Draft a reading plan")
        compose.waitUntil(8_000) {
            val insets = keyboardBottom()
            var height = 0
            compose.activityRule.scenario.onActivity { height = it.window.decorView.height }
            insets > 0 && editor.fetchSemanticsNode().boundsInRoot.bottom <= height - insets + 1
        }
        capture(prefix, "guardian-keyboard")
        if (!wide) {
            compose.onNodeWithContentDescription("Open Scout drawer").performClick()
        } else {
            instrumentation.uiAutomation.executeShellCommand("input keyevent KEYCODE_BACK").close()
        }
        compose.waitUntil(8_000) { keyboardBottom() == 0 }
        compose.onNodeWithText("Threads").assertIsDisplayed().assertIsSelected()
        if (!wide) editor.assertDoesNotExist()
        capture(prefix, "drawer-threads")
        if (configuration.fontScale < 1.5f) {
            compose.onNodeWithText("OpenAI").performClick().assertIsSelected()
            compose.onNodeWithText("No conversations returned.").assertIsDisplayed()
            compose.onNodeWithText("All").performClick().assertIsSelected()
            val search = compose.onNode(hasSetTextAction() and hasText("Search threads"))
            search.performTextReplacement("unmatched")
            compose.runOnIdle { assertTrue(browser.state.visibleThreads("Untitled").isEmpty()) }
            search.performTextReplacement("")
            compose.runOnIdle { assertEquals(listOf(62L), browser.state.visibleThreads("Untitled").map { it.id }) }
        }
        compose.onNodeWithText("Projects").performClick()
        compose.onNodeWithText("Projects").assertIsSelected()
        val selectedProject = compose.onNodeWithText("General")
        compose.waitUntil(8_000) { keyboardBottom() == 0 && selectedProject.isDisplayed() }
        selectedProject.assertIsSelected()
        capture(prefix, "drawer-projects")
        compose.onNodeWithText("Notebook").performClick()
        compose.runOnIdle { assertEquals(8L, browser.state.projectID) }
        compose.onNodeWithText("Projects").performClick()
        compose.onNodeWithText("General").performClick()
        compose.runOnIdle { assertEquals(7L, browser.state.projectID) }
        compose.onNodeWithContentDescription("Show destinations").performClick()
        compose.onNodeWithText("Library").assertIsDisplayed()
        capture(prefix, "drawer-destinations")
        compose.onNodeWithContentDescription("Hide destinations").performClick()
        if (!wide) {
            compose.activityRule.scenario.onActivity { it.onBackPressedDispatcher.onBackPressed() }
            compose.waitUntil(5_000) { editor.isDisplayed() }
            val sendPosition = compose.onNodeWithContentDescription("Send").fetchSemanticsNode().boundsInRoot.center
            compose.openScoutDrawer()
            compose.onRoot().performTouchInput { click(sendPosition) }
            compose.waitUntil(5_000) { editor.isDisplayed() }
            compose.waitUntil(5_000) {
                compose.onAllNodes(hasContentDescription("Open Scout drawer") and isFocused())
                    .fetchSemanticsNodes().isNotEmpty()
            }
            compose.runOnIdle { assertEquals("Draft a reading plan", browser.state.composer.current?.text) }
        }
        compose.onNodeWithText("Draft a reading plan").assertIsDisplayed()
        if (!wide) compose.onNodeWithContentDescription("Open Scout drawer").performClick()
        compose.onNodeWithText("Planning a reading list").performClick()
        compose.waitUntil(8_000) { compose.runOnIdle { browser.state.messages.rows.size == 2 } }
        compose.runOnIdle { assertEquals(62L, browser.state.thread?.id) }
        val threadHeading = compose.onNode(
            hasText("Planning a reading list") and SemanticsMatcher.keyIsDefined(SemanticsProperties.Heading),
        )
        compose.waitUntil(8_000) { threadHeading.isDisplayed() }
        capture(prefix, "guardian-transcript")
    }

    private fun transcriptFixture(): ScoutHttpsReads {
        val json = """
            {"ok":true,"total":2,"has_more":false,"messages":[
              {"id":63,"thread_id":62,"role":"user","content":"Help me sort my reading notes.","created_at":"2026-11-19T12:15:00Z"},
              {"id":64,"thread_id":62,"role":"assistant","content":"Start with three groups: ideas to revisit, books to find, and notes to share.","created_at":"2026-11-19T12:16:00Z"}
            ]}
        """.trimIndent()
        val builder = OkHttpClient.Builder().addInterceptor { chain ->
            val request = chain.request()
            check(request.method == "GET" && request.url.encodedPath == "/api/chat/62/messages")
            Response.Builder().request(request).protocol(Protocol.HTTP_1_1).code(200).message("OK")
                .body(json.toResponseBody("application/json".toMediaType())).build()
        }
        return ScoutHttpsReads(builder, System::currentTimeMillis)
    }

    private fun keyboardBottom(): Int {
        var bottom = 0
        compose.activityRule.scenario.onActivity {
            bottom = ViewCompat.getRootWindowInsets(it.window.decorView)?.getInsets(WindowInsetsCompat.Type.ime())?.bottom ?: 0
        }
        return bottom
    }

    private fun capture(prefix: String?, state: String) {
        if (prefix == null) return
        require(prefix in setOf("compact", "wide", "light", "large"))
        compose.waitForIdle()
        val instrumentation = InstrumentationRegistry.getInstrumentation()
        instrumentation.uiAutomation.waitForIdle(300, 5_000)
        val screenshot = checkNotNull(instrumentation.uiAutomation.takeScreenshot())
        val output = instrumentation.targetContext.cacheDir.resolve("scout-visual-$prefix-$state.png")
        output.outputStream().use { assertTrue(screenshot.compress(Bitmap.CompressFormat.PNG, 100, it)) }
        screenshot.recycle()
    }
}

internal fun androidx.compose.ui.test.junit4.ComposeTestRule.openScoutDrawer() {
    val opener = onNodeWithContentDescription("Open Scout drawer")
    if (opener.isDisplayed()) opener.performClick()
    waitUntil(5_000) { onAllNodesWithText("Threads").fetchSemanticsNodes().isNotEmpty() }
}

internal fun androidx.compose.ui.test.junit4.ComposeTestRule.pickScoutDestination(label: String) {
    openScoutDrawer()
    val expand = onNodeWithContentDescription("Show destinations")
    if (expand.isDisplayed()) expand.performClick()
    onNodeWithText(label).performClick()
}

internal fun androidx.compose.ui.test.junit4.ComposeTestRule.messageOption(label: String):
    androidx.compose.ui.test.SemanticsNodeInteraction {
    onNodeWithContentDescription("Message options").performClick()
    return onNodeWithText(label)
}

internal fun scoutEndpointLabel(text: String): SemanticsMatcher =
    hasText(text) or SemanticsMatcher.expectValue(SemanticsProperties.StateDescription, text)

internal fun androidx.compose.ui.test.junit4.ComposeTestRule.awaitScoutTranscript() {
    waitUntil(8_000) { onAllNodes(hasTestTag("guardian-transcript")).fetchSemanticsNodes().isNotEmpty() }
}
