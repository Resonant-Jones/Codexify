package ai.resonantconstructs.codexify.scout

import ai.resonantconstructs.codexify.scout.connection.ScoutAuthMode
import ai.resonantconstructs.codexify.scout.connection.ScoutConnectionSettings
import ai.resonantconstructs.codexify.scout.connection.ScoutEndpointProfile
import ai.resonantconstructs.codexify.scout.connection.ScoutProfileLoad
import ai.resonantconstructs.codexify.scout.connection.ScoutTransport
import ai.resonantconstructs.codexify.scout.conversation.ScoutConversationBrowser
import ai.resonantconstructs.codexify.scout.conversation.ScoutMessage
import ai.resonantconstructs.codexify.scout.conversation.ScoutProject
import ai.resonantconstructs.codexify.scout.conversation.ScoutThreadSource
import ai.resonantconstructs.codexify.scout.conversation.ScoutThreadSummary
import ai.resonantconstructs.codexify.scout.design.ScoutAppearance
import ai.resonantconstructs.codexify.scout.design.ScoutTokenTheme
import ai.resonantconstructs.codexify.scout.design.scoutAccentText
import ai.resonantconstructs.codexify.scout.design.scoutCanvasStops
import ai.resonantconstructs.codexify.scout.ui.ScoutConversationScreen
import ai.resonantconstructs.codexify.scout.ui.scoutThreadDate
import android.content.res.Configuration
import android.graphics.Bitmap
import android.view.KeyEvent
import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.width
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.LocalSaveableStateRegistry
import androidx.compose.runtime.saveable.SaveableStateRegistry
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.semantics.SemanticsNode
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.ui.semantics.getOrNull
import androidx.compose.ui.text.TextLayoutResult
import androidx.compose.ui.test.ComposeTimeoutException
import androidx.compose.ui.test.SemanticsMatcher
import androidx.compose.ui.test.assert
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.assertIsEnabled
import androidx.compose.ui.test.assertIsFocused
import androidx.compose.ui.test.assertIsNotDisplayed
import androidx.compose.ui.test.assertIsNotEnabled
import androidx.compose.ui.test.assertIsSelected
import androidx.compose.ui.test.click
import androidx.compose.ui.test.hasContentDescription
import androidx.compose.ui.test.hasSetTextAction
import androidx.compose.ui.test.hasTestTag
import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.isDisplayed
import androidx.compose.ui.test.isRoot
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.compose.ui.test.onAllNodesWithContentDescription
import androidx.compose.ui.test.onAllNodesWithText
import androidx.compose.ui.test.onNodeWithContentDescription
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.onRoot
import androidx.compose.ui.test.performScrollToIndex
import androidx.compose.ui.test.performScrollToKey
import androidx.compose.ui.test.performSemanticsAction
import androidx.compose.ui.test.performTextInput
import androidx.compose.ui.test.performTouchInput
import androidx.compose.ui.test.printToString
import androidx.compose.ui.test.swipe
import androidx.compose.ui.unit.Density
import androidx.compose.ui.unit.dp
import androidx.core.graphics.Insets
import androidx.core.view.ViewCompat
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.lifecycle.ViewModelProvider
import androidx.test.platform.app.InstrumentationRegistry
import java.io.File
import java.util.UUID
import kotlin.math.abs
import kotlin.math.roundToInt
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test

class ScoutConversationViewportTest {
    @get:Rule
    val compose = createAndroidComposeRule<MainActivity>()

    private fun modalDrawerPane() =
        compose.onNode(SemanticsMatcher.keyIsDefined(SemanticsProperties.PaneTitle)).assertIsDisplayed()

    @Test
    fun compactDrawerUsesItsConstrainedParentWidth() {
        compose.activityRule.scenario.onActivity { activity ->
            val browser = ScoutConversationBrowser(activity.application)
            activity.setContent {
                val configuration = Configuration(LocalConfiguration.current).apply { screenWidthDp = 600 }
                CompositionLocalProvider(LocalConfiguration provides configuration) {
                    ScoutTokenTheme {
                        Box(Modifier.width(320.dp).fillMaxHeight().testTag("constrained-drawer-viewport")) {
                            ScoutConversationScreen(browser, null, 0L, onNavigate = {})
                        }
                    }
                }
            }
        }

        compose.onNodeWithContentDescription("Open Scout drawer").performTouchInput { click() }
        val parent = compose.onNodeWithTag("constrained-drawer-viewport").fetchSemanticsNode().boundsInRoot
        val drawer = modalDrawerPane().fetchSemanticsNode().boundsInRoot
        assertEquals("Drawer starts at the constrained viewport's leading edge", parent.left, drawer.left, 1f)
        assertEquals("Drawer uses 82% of the actual parent", parent.width * 0.82f, drawer.width, 1f)
        assertTrue("The drawer leaves a scrim area inside the constrained viewport", drawer.right < parent.right)
    }

    @Test
    fun drawerHeaderStaysFixedWhileThreadsAndProjectsScroll() {
        val instrumentation = InstrumentationRegistry.getInstrumentation()
        val args = InstrumentationRegistry.getArguments()
        val context = instrumentation.targetContext
        val configuration = context.resources.configuration
        val wide = configuration.screenWidthDp >= 840
        val baseline = args.getString("scout_drawer_header_baseline") == "true"
        val capture = args.getString("scout_capture_drawer_header") == "true"
        val scenario = compose.activityRule.scenario
        val profile = ScoutEndpointProfile(
            UUID(0, 222), "Drawer scroll fixture", "https://scout-fixture.invalid",
            ScoutTransport.custom, ScoutAuthMode.localAPIKey,
        )
        val openThread = ScoutThreadSummary(600L, "Reading log", null, 2L, "codexify", null, null, null)
        val projects = (1L..40L).map { id ->
            ScoutProject(id, "Project ${id.toString().padStart(2, '0')}", if (id == 1L) "general" else null, null)
        }
        val threads = (1L..40L).map { id ->
            ScoutThreadSummary(600L + id, "Thread ${id.toString().padStart(2, '0')}", "Saved conversation",
                1L, "codexify", null, null, null)
        }
        lateinit var browser: ScoutConversationBrowser
        lateinit var settings: ScoutConnectionSettings
        scenario.onActivity { activity ->
            val models = ViewModelProvider(activity)
            browser = models[ScoutConversationBrowser::class.java]
            settings = models[ScoutConnectionSettings::class.java]
        }
        compose.waitUntil(8_000) { compose.runOnIdle { !settings.state.busy } }
        compose.runOnIdle {
            browser.state.connection(profile)
            browser.state.completeProjects(checkNotNull(browser.state.projects.begin(append = false)), projects)
            browser.state.threads.complete(checkNotNull(browser.state.threads.begin(append = false)), threads + openThread, null)
            browser.state.openThread(openThread)
            browser.state.messages.complete(checkNotNull(browser.state.messages.begin(append = false)),
                listOf(ScoutMessage(700L, "assistant", "Notes stay in the archive.", null, null, null)), null)
            settings.state.loaded(ScoutProfileLoad.Loaded(profile))
        }

        val heading = compose.onNode(hasText(context.getString(R.string.guardian_drawer_title)) and
            SemanticsMatcher.keyIsDefined(SemanticsProperties.Heading))
        val closeLabel = context.getString(R.string.guardian_close_drawer)
        val rootLeft = compose.onRoot().fetchSemanticsNode().positionOnScreen.x
        val dockedRight = rootLeft + 320 * context.resources.displayMetrics.density
        val drawerClose = hasContentDescription(closeLabel) and SemanticsMatcher("Close button inside the drawer") {
            !wide || it.positionOnScreen.x < dockedRight
        }
        val close = compose.onNode(drawerClose)
        val opener = compose.onNodeWithContentDescription(context.getString(R.string.guardian_open_drawer))
        val show = compose.onNodeWithContentDescription(context.getString(R.string.guardian_show_destinations))
        val hide = compose.onNodeWithContentDescription(context.getString(R.string.guardian_hide_destinations))
        val threadTab = compose.onNodeWithText(context.getString(R.string.guardian_threads))
        val projectTab = compose.onNodeWithText(context.getString(R.string.guardian_projects))
        val editor = compose.onNodeWithContentDescription("Message Guardian")
        val transcript = compose.onNodeWithTag("guardian-transcript")
        val list = compose.onNode(SemanticsMatcher.keyIsDefined(SemanticsActions.ScrollToIndex) and
            !hasTestTag("guardian-transcript"))
        fun screenBounds(node: SemanticsNode) = Rect(node.positionOnScreen,
            Size(node.size.width.toFloat(), node.size.height.toFloat()))
        fun checkModalFocus() {
            if (!wide) {
                close.assertIsFocused()
                transcript.assertDoesNotExist()
                editor.assertDoesNotExist()
            }
        }
        fun reopen() {
            opener.performTouchInput { click() }
            heading.assertIsDisplayed()
            checkModalFocus()
        }

        if (!wide) reopen()
        val anchor = screenBounds(heading.assertIsDisplayed().fetchSemanticsNode())
        val closeAnchor = screenBounds(close.assertIsDisplayed().fetchSemanticsNode())
        fun assertAnchored() {
            assertEquals("Header bounds", anchor, screenBounds(heading.assertIsDisplayed().fetchSemanticsNode()))
            if (!close.isDisplayed()) compose.waitUntil(5_000) { close.isDisplayed() }
            assertEquals("Close bounds", closeAnchor, screenBounds(close.fetchSemanticsNode()))
        }
        fun visibleRows(kind: String) = compose.onAllNodesWithText("$kind ", substring = true)
            .fetchSemanticsNodes()
            .filter { !it.boundsInRoot.isEmpty }
            .sortedBy { it.boundsInRoot.top }
        fun record(name: String, kind: String, swipes: Int, atStart: Boolean = false) {
            when {
                !baseline -> assertAnchored()
                atStart -> heading.assertIsDisplayed()
                else -> heading.assertIsNotDisplayed()
            }
            val rows = visibleRows(kind)
            val listNode = list.fetchSemanticsNode()
            val view = screenBounds(listNode)
            if (!baseline) {
                assertTrue("The list starts below the header", view.top >= anchor.bottom)
                assertTrue("Visible items stay inside the scroll viewport", rows.all { row ->
                    row.boundsInRoot.top >= listNode.boundsInRoot.top - 1f &&
                        row.boundsInRoot.bottom <= listNode.boundsInRoot.bottom + 1f
                })
            }
            if (!capture) return
            val directory = checkNotNull(context.getExternalFilesDir(null))
            val headerIsVisible = heading.isDisplayed()
            val visibleClose = if (headerIsVisible && close.isDisplayed()) screenBounds(close.fetchSemanticsNode()) else null
            val origin = compose.onRoot().fetchSemanticsNode().positionOnScreen
            val automation = instrumentation.uiAutomation
            automation.waitForIdle(300, 5_000)
            val bitmap = checkNotNull(automation.takeScreenshot())
            try {
                File(directory, "header-$name.png").outputStream().use {
                    check(bitmap.compress(Bitmap.CompressFormat.PNG, 100, it))
                }
            } finally {
                bitmap.recycle()
            }
            File(directory, "header-$name.bounds.txt").writeText(buildString {
                appendLine("header ${if (headerIsVisible) screenBounds(heading.fetchSemanticsNode()) else "offscreen"}")
                appendLine("close ${visibleClose ?: "offscreen"}")
                appendLine("viewport $view")
                appendLine("swipes $swipes")
                for (row in rows) {
                    val text = row.config.getOrNull(SemanticsProperties.Text)?.firstOrNull()?.text
                    appendLine("row $text ${row.boundsInRoot.translate(origin)}")
                }
            })
        }
        fun scrollList(name: String, kind: String, finalLabel: String) {
            list.performScrollToIndex(0)
            val initial = visibleRows(kind).map { it.id }
            if (name.endsWith("collapsed")) compose.onNodeWithText("$kind 01").assertIsDisplayed()
            record("$name-start", kind, 0, atStart = true)
            var swipes = 0
            val final = compose.onNodeWithText(finalLabel)
            while (!final.isDisplayed() && swipes < 24) {
                list.performTouchInput { swipe(Offset(width / 2f, height * 0.83f),
                    Offset(width / 2f, height * 0.23f), durationMillis = 470) }
                swipes++
                if (!baseline) assertAnchored()
                if (swipes == 2) {
                    val middle = visibleRows(kind).map { it.id }
                    assertTrue("Scrolling reveals different rows", middle.isNotEmpty() && initial.intersect(middle.toSet()).isEmpty())
                    record("$name-middle", kind, swipes)
                }
            }
            record("$name-end", kind, swipes)
            assertTrue("Scrolled several screens in $name", swipes >= 3)
            final.assertIsDisplayed()
            compose.onNodeWithText("$kind 40").assertIsDisplayed().assertIsEnabled()
        }

        scrollList("threads-collapsed", "Thread", "Thread 40")
        if (baseline) list.performScrollToIndex(0)
        close.performTouchInput { click() }
        heading.assertIsNotDisplayed()
        opener.assertIsFocused()
        transcript.assertIsDisplayed()
        editor.assertIsDisplayed()
        reopen()
        list.performScrollToIndex(0)
        projectTab.performTouchInput { click() }
        projectTab.assertIsSelected()
        val createProject = context.getString(R.string.project_create)
        scrollList("projects-collapsed", "Project", createProject)
        list.performScrollToIndex(0)
        show.performTouchInput { click() }
        if (baseline) list.performScrollToIndex(0) else assertAnchored()
        val feed = compose.onNodeWithText(context.getString(R.string.feed_title))
        feed.assertIsDisplayed().assertIsEnabled()
        scrollList("projects-expanded", "Project", createProject)
        list.performScrollToIndex(0)
        threadTab.performTouchInput { click() }
        threadTab.assertIsSelected()
        scrollList("threads-expanded", "Thread", "Thread 40")
        if (baseline) return

        hide.performTouchInput { click() }
        assertAnchored()
        list.performScrollToIndex(0)
        feed.assertIsNotDisplayed()
        threadTab.assertIsSelected()
        projectTab.performTouchInput { click() }
        compose.onNodeWithText("Project 02").performTouchInput { click() }
        threadTab.assertIsSelected()
        compose.runOnIdle {
            assertEquals(2L, browser.state.projectID)
            assertEquals(openThread.id, browser.state.thread?.id)
        }
        show.performTouchInput { click() }
        assertAnchored()
        compose.onNodeWithText(context.getString(R.string.spaces_title)).performTouchInput { click() }
        compose.onNodeWithText(context.getString(R.string.spaces_unavailable)).assertIsDisplayed()
    }

    @Test
    fun drawerHeaderRestoresFocusFromSavedOpenState() {
        val instrumentation = InstrumentationRegistry.getInstrumentation()
        val context = instrumentation.targetContext
        val wide = context.resources.configuration.screenWidthDp >= 840
        val scenario = compose.activityRule.scenario
        lateinit var browser: ScoutConversationBrowser
        scenario.onActivity { browser = ScoutConversationBrowser(it.application) }
        fun install(registry: SaveableStateRegistry) {
            scenario.onActivity { activity ->
                activity.setContent {
                    CompositionLocalProvider(LocalSaveableStateRegistry provides registry) {
                        ScoutTokenTheme { ScoutConversationScreen(browser, null, 0L, onNavigate = {}) }
                    }
                }
            }
        }

        // Keep the screen's saved values available when the test replaces MainActivity's content.
        val registry = SaveableStateRegistry(restoredValues = null, canBeSaved = { true })
        install(registry)
        val opener = compose.onNodeWithContentDescription(context.getString(R.string.guardian_open_drawer))
        val close = compose.onNodeWithContentDescription(context.getString(R.string.guardian_close_drawer))
        val show = compose.onNodeWithContentDescription(context.getString(R.string.guardian_show_destinations))
        val hide = compose.onNodeWithContentDescription(context.getString(R.string.guardian_hide_destinations))
        if (!wide) {
            opener.performTouchInput { click() }
            close.assertIsFocused()
        }
        show.performTouchInput { click() }
        hide.assertIsDisplayed()
        val saved = compose.runOnIdle { registry.performSave() }

        val originalActivity = compose.activity
        scenario.recreate()
        assertTrue(compose.activity !== originalActivity)
        install(SaveableStateRegistry(saved, canBeSaved = { true }))
        hide.assertIsDisplayed()
        if (!wide) {
            close.assertIsFocused().performTouchInput { click() }
            opener.assertIsFocused()
        }
    }

    @Test
    fun drawerEdgePreservesGeometryAndNavigation() {
        val instrumentation = InstrumentationRegistry.getInstrumentation()
        val args = InstrumentationRegistry.getArguments()
        val context = instrumentation.targetContext
        val scenario = compose.activityRule.scenario
        val appearance = ScoutAppearance(context)
        val originalAccent = appearance.accent
        val accent = args.getString("scout_canvas_accent")?.toInt(16) ?: originalAccent
        try {
            if (accent != originalAccent) {
                appearance.changeAccent(accent)
                scenario.recreate()
            }
            var width = 0
            var density = 0f
            var scale = 0f
            var dark = false
            var bars = Insets.NONE
            lateinit var browser: ScoutConversationBrowser
            lateinit var settings: ScoutConnectionSettings
            scenario.onActivity { activity ->
                val configuration = activity.resources.configuration
                width = configuration.screenWidthDp
                density = activity.resources.displayMetrics.density
                scale = configuration.fontScale
                dark = configuration.uiMode and Configuration.UI_MODE_NIGHT_MASK == Configuration.UI_MODE_NIGHT_YES
                bars = checkNotNull(ViewCompat.getRootWindowInsets(activity.window.decorView))
                    .getInsets(WindowInsetsCompat.Type.systemBars() or WindowInsetsCompat.Type.displayCutout())
                val models = ViewModelProvider(activity)
                browser = models[ScoutConversationBrowser::class.java]
                settings = models[ScoutConnectionSettings::class.java]
            }
            val mode = if (dark) "dark" else "light"
            val wide = width >= 840
            args.getString("scout_canvas_width")?.let { assertEquals(it.toInt(), width) }
            args.getString("scout_canvas_appearance")?.let { assertEquals(it, mode) }
            args.getString("scout_font_scale")?.let { assertEquals(it.toFloat(), scale, 0.01f) }

            val profile = ScoutEndpointProfile(
                UUID(0, 919), "Drawer fixture", "https://scout-fixture.invalid",
                ScoutTransport.custom, ScoutAuthMode.localAPIKey,
            )
            val thread = ScoutThreadSummary(91L, "Reading log", null, 93L, "codexify", null, null, null)
            val request = "Keep these notes."
            val reply = "They stay in the archive."
            compose.waitUntil(8_000) { compose.runOnIdle { !settings.state.busy } }
            compose.runOnIdle {
                browser.state.connection(profile)
                browser.state.completeProjects(
                    checkNotNull(browser.state.projects.begin(append = false)),
                    listOf(ScoutProject(93L, "General", "general", null), ScoutProject(94L, "Notebook", null, null)),
                )
                browser.state.threads.complete(checkNotNull(browser.state.threads.begin(append = false)), listOf(thread), null)
                browser.state.openThread(thread)
                browser.state.messages.complete(
                    checkNotNull(browser.state.messages.begin(append = false)),
                    listOf(
                        ScoutMessage(95L, "user", request, "2026-11-19T12:00:00Z", null, null),
                        ScoutMessage(96L, "assistant", reply, "2026-11-19T12:01:00Z", null, null),
                    ),
                    null,
                )
                settings.state.loaded(ScoutProfileLoad.Loaded(profile))
            }

            val threads = compose.onNodeWithText("Threads")
            val projects = compose.onNodeWithText("Projects")
            val opener = compose.onNodeWithContentDescription("Open Scout drawer")
            val closeButtons = compose.onAllNodesWithContentDescription("Close Scout drawer")
            val editor = compose.onNodeWithContentDescription("Message Guardian")
            fun drawerCloseButton() = closeButtons[closeButtons.fetchSemanticsNodes().let { buttons ->
                buttons.indices.minBy { buttons[it].positionOnScreen.x }
            }]
            fun bounds(node: SemanticsNode) =
                Rect(node.positionOnScreen, Size(node.size.width.toFloat(), node.size.height.toFloat()))
            fun captureScrim(state: String, drawer: Rect? = null, content: Rect? = null) {
                if (args.getString("scout_capture_drawer_scrim") != "true") return
                val messages = if (state == "open") emptyList() else listOf(request, reply).map { message ->
                    val node = compose.onNodeWithText(message)
                    compose.waitUntil(8_000) { node.isDisplayed() }
                    bounds(node.fetchSemanticsNode())
                }
                compose.waitForIdle()
                val automation = instrumentation.uiAutomation
                automation.waitForIdle(350, 5_000)
                val frameBounds = bounds(compose.onRoot().fetchSemanticsNode())
                val directory = checkNotNull(context.getExternalFilesDir(null))
                val name = "scrim-$width-$mode-${(scale * 100).roundToInt()}-${scoutAccentText(accent).drop(1)}-$state"
                var screenshot: Bitmap? = null
                try {
                    compose.waitUntil(8_000) {
                        screenshot?.recycle()
                        val frame = checkNotNull(automation.takeScreenshot())
                        screenshot = frame
                        transcriptTextIsDrawn(frame, messages, density, dark)
                    }
                    File(directory, "$name.png").outputStream().use {
                        check(checkNotNull(screenshot).compress(Bitmap.CompressFormat.PNG, 100, it))
                    }
                    File(directory, "$name.bounds.txt").writeText(buildString {
                        appendLine("width_dp=$width appearance=$mode font_scale=$scale density=$density accent=${scoutAccentText(accent)} state=$state")
                        appendLine("root $frameBounds")
                        appendLine("bars ${bars.left} ${bars.top} ${bars.right} ${bars.bottom}")
                        drawer?.let {
                            appendLine("drawer_edge ${it.right}")
                            appendLine("sheet $it")
                        }
                        content?.let { appendLine("content $it") }
                    })
                } finally {
                    screenshot?.recycle()
                }
            }
            fun checkWorkspace() {
                compose.onNodeWithTag("guardian-transcript").assertIsDisplayed()
                compose.waitUntil(8_000) { compose.onNodeWithText(request).isDisplayed() }
                editor.assertIsDisplayed()
            }
            fun openModal() {
                opener.performTouchInput { click() }
                threads.assertIsDisplayed()
                drawerCloseButton().assertIsFocused()
            }
            fun checkClosed() {
                threads.assertIsNotDisplayed()
                opener.assertIsFocused()
                checkWorkspace()
                compose.runOnIdle {
                    assertEquals(93L, browser.state.projectID)
                    assertEquals(thread.id, browser.state.thread?.id)
                }
            }

            checkWorkspace()
            val renameLabel = context.getString(R.string.thread_rename)
            val coveredRename = if (wide) null else {
                val rename = compose.onNodeWithContentDescription(renameLabel).assertIsDisplayed().assertIsEnabled()
                bounds(rename.fetchSemanticsNode()).center
            }
            if (!wide) {
                threads.assertIsNotDisplayed()
                captureScrim("closed")
                openModal()
            }
            threads.assertIsDisplayed().assertIsSelected()
            compose.waitForIdle()
            val root = bounds(compose.onRoot().fetchSemanticsNode())
            val close = bounds(drawerCloseButton().assertIsDisplayed().fetchSemanticsNode())
            val searchLabel = context.getString(R.string.threads_search)
            val content = compose.onNode(hasText(searchLabel) and hasSetTextAction()).assertIsDisplayed().fetchSemanticsNode()
            val contentBounds = bounds(content)
            val sheet = if (wide) {
                // The search field spans the docked content between its horizontal insets.
                val right = contentBounds.right + (16 * density).roundToInt() + bars.right
                Rect(root.left, root.top, right, root.bottom)
            } else bounds(modalDrawerPane().fetchSemanticsNode())
            val expectedWidthPx = when {
                wide -> 320 * density
                args.getString("scout_drawer_width_baseline") == "true" -> minOf(width * 0.83f, 360f) * density
                else -> minOf(root.width * 0.82f, 330 * density)
            }
            assertEquals("Drawer width", expectedWidthPx, sheet.width, 1f)
            assertEquals("Drawer leading edge", root.left, sheet.left, 1f)
            assertTrue("Drawer fits in the viewport", sheet.right <= root.right)
            assertTrue("Full-width search field is horizontally visible", content.boundsInRoot.width >= content.size.width - 1)
            assertTrue("Content fits between the sheet edges", contentBounds.left > sheet.left && contentBounds.right < sheet.right)
            val right = sheet.right
            captureScrim(if (wide) "docked" else "open", sheet, contentBounds)

            if (args.getString("scout_capture_drawer_rim") == "true") {
                val automation = instrumentation.uiAutomation
                val directory = checkNotNull(context.getExternalFilesDir(null))
                val presentation = if (wide) "docked" else "modal"
                val prefix = "drawer-rim-$width-$mode-${(scale * 100).roundToInt()}-${scoutAccentText(accent).drop(1)}-$presentation"
                fun capture(suffix: String, insets: Insets) {
                    compose.waitForIdle()
                    automation.waitForIdle(if (suffix.isEmpty()) 350 else 650, 5_000)
                    val frame = bounds(compose.onRoot().fetchSemanticsNode())
                    val closeFrame = bounds(drawerCloseButton().fetchSemanticsNode())
                    val sheetFrame = Rect(frame.left, frame.top, right, frame.bottom)
                    File(directory, "$prefix$suffix.bounds.txt").writeText(buildString {
                        appendLine("width_dp=$width appearance=$mode font_scale=$scale density=$density accent=${scoutAccentText(accent)} presentation=$presentation")
                        appendLine("root $frame")
                        appendLine("sheet $sheetFrame")
                        appendLine("close $closeFrame")
                        appendLine("bars ${insets.left} ${insets.top} ${insets.right} ${insets.bottom}")
                    })
                    fun systemBarPixelsHaveCleared(frame: Bitmap): Boolean {
                        val pixels = frame.copy(Bitmap.Config.ARGB_8888, false)
                        try {
                            val face = pixels.getPixel((5 * density).roundToInt(), pixels.height / 2)
                            fun isSolid(xs: IntRange, ys: IntRange) =
                                xs.step(2).all { x ->
                                    ys.step(2).all { y ->
                                        val sample = pixels.getPixel(x, y)
                                        listOf(16, 8, 0).all { shift ->
                                            abs(((sample shr shift) and 255) - ((face shr shift) and 255)) <= 1
                                        }
                                    }
                                }
                            // These fixture regions are blank drawer face once system chrome has faded.
                            return isSolid((4 * density).roundToInt()..(26 * density).roundToInt(),
                                (1 * density).roundToInt()..(22 * density).roundToInt()) &&
                                isSolid((24 * density).roundToInt()..(right - 32 * density).roundToInt(),
                                    (pixels.height - (40 * density).roundToInt())..(pixels.height - (8 * density).roundToInt()))
                        } finally {
                            pixels.recycle()
                        }
                    }
                    var bitmap: Bitmap? = null
                    try {
                        compose.waitUntil(8_000) {
                            bitmap?.recycle()
                            val candidate = checkNotNull(automation.takeScreenshot())
                            bitmap = candidate
                            suffix.isEmpty() || systemBarPixelsHaveCleared(candidate)
                        }
                        File(directory, "$prefix$suffix.png").outputStream().use {
                            check(checkNotNull(bitmap).compress(Bitmap.CompressFormat.PNG, 100, it))
                        }
                    } finally {
                        bitmap?.recycle()
                    }
                }
                capture("", bars)
                if (args.getString("scout_capture_drawer_unobscured") == "true") {
                    // The status icon and tablet taskbar can cover the rim in the ordinary frames.
                    val systemBars = WindowInsetsCompat.Type.systemBars()
                    fun setSystemBarsVisible(visible: Boolean) {
                        scenario.onActivity { activity ->
                            val controller = WindowCompat.getInsetsController(activity.window, activity.window.decorView)
                            if (visible) controller.show(systemBars) else controller.hide(systemBars)
                        }
                        compose.waitUntil(8_000) {
                            var current = Insets.NONE
                            scenario.onActivity { activity ->
                                current = checkNotNull(ViewCompat.getRootWindowInsets(activity.window.decorView))
                                    .getInsets(systemBars)
                            }
                            // Insets can change before the drawer has laid out against them.
                            val closeTop = bounds(drawerCloseButton().fetchSemanticsNode()).top
                            if (visible) {
                                current.top > 0 && current.bottom > 0 && closeTop >= close.top - 1f
                            } else {
                                current == Insets.NONE && closeTop <= close.top - bars.top / 2f
                            }
                        }
                    }
                    try {
                        setSystemBarsVisible(false)
                        capture("-bars-hidden", Insets.NONE)
                    } finally {
                        setSystemBarsVisible(true)
                    }
                }
            }

            val midDrawer = root.height * 0.65f
            val localEdge = sheet.right - root.left
            compose.onRoot().performTouchInput { click(Offset(localEdge - 2f * density, midDrawer)) }
            threads.assertIsDisplayed()
            if (wide) {
                drawerCloseButton().performTouchInput { click() }
                checkClosed()
                captureScrim("undocked")
                opener.performTouchInput { click() }
                threads.assertIsDisplayed()
                checkWorkspace()
            } else {
                val target = checkNotNull(coveredRename)
                assertTrue("Rename is in the scrim region", target.x > sheet.right)
                compose.onRoot().performTouchInput { click(target - root.topLeft) }
                checkClosed()
                compose.onNodeWithText(renameLabel).assertDoesNotExist()
                openModal()
                instrumentation.sendKeyDownUpSync(KeyEvent.KEYCODE_BACK)
                checkClosed()
                openModal()
                compose.onRoot().performTouchInput {
                    swipe(Offset(localEdge - 8f * density, midDrawer), Offset(8f * density, midDrawer))
                }
                checkClosed()
                openModal()
                drawerCloseButton().performTouchInput { click() }
                checkClosed()
                openModal()
            }
            projects.performTouchInput { click() }
            projects.assertIsSelected()
            compose.onNodeWithText("Notebook").assertIsDisplayed().performTouchInput { click() }
            threads.assertIsSelected()
            compose.runOnIdle { assertEquals(94L, browser.state.projectID) }
        } finally {
            appearance.changeAccent(originalAccent)
        }
    }

    private fun transcriptTextIsDrawn(frame: Bitmap, textBounds: List<Rect>, density: Float, dark: Boolean): Boolean {
        if (textBounds.isEmpty()) return true
        val pixels = frame.copy(Bitmap.Config.ARGB_8888, false)
        try {
            return textBounds.all { text ->
                val left = text.left.roundToInt()
                val top = text.top.roundToInt()
                // Sample the start of the first line, before the source action's text inset.
                val right = minOf(text.right.roundToInt(), left + (10 * density).roundToInt())
                val bottom = minOf(text.bottom.roundToInt(), top + (25 * density).roundToInt())
                (top until bottom).any { y ->
                    (left until right).any { x ->
                        val red = (pixels.getPixel(x, y) shr 16) and 255
                        if (dark) red >= 180 else red <= 94
                    }
                }
            }
        } finally {
            pixels.recycle()
        }
    }

    @Test
    fun transcriptMessagesAdaptToWidthAndTextScale() {
        val instrumentation = InstrumentationRegistry.getInstrumentation()
        val args = InstrumentationRegistry.getArguments()
        val context = instrumentation.targetContext
        val scenario = compose.activityRule.scenario
        val appearance = ScoutAppearance(context)
        val originalAccent = appearance.accent
        val accent = args.getString("scout_canvas_accent")?.toInt(16) ?: originalAccent
        val baseline = args.getString("scout_layout_baseline") == "true"
        val fixture = args.getString("scout_layout_fixture")
        val word = "Thanks"
        val short = "Summarize this."
        val reply = "Start with three groups: ideas, references, and follow-up tasks."
        val multiline = "Group the reading notes by theme.\n" +
            "Summarize the strongest idea.\n" +
            "List unfamiliar terms.\n" +
            "Record a next step and date."
        val url = "https://example.invalid/abcdefghijklmnopqrstuvwxyz0123456789-longtokenforwrapping"
        val tokenReply = "I found the reference in your notes."
        val fixtures = listOf(
            word, reply, short, "I can summarize it.", multiline, "That outline is ready to use.",
            url, tokenReply,
            "Keep a copy of that reference.", "I can add the reference to the outline.",
            "Preserve the original notes, too.", "The original notes stay in your archive.",
        )
        fun dateAt(index: Int) = "2026-09-${30 - index}T12:00:00Z"
        try {
            if (accent != originalAccent) {
                appearance.changeAccent(accent)
                scenario.recreate()
            }
            lateinit var browser: ScoutConversationBrowser
            lateinit var settings: ScoutConnectionSettings
            var width = 0
            var density = 0f
            var scale = 0f
            var mode = ""
            scenario.onActivity { activity ->
                val models = ViewModelProvider(activity)
                browser = models[ScoutConversationBrowser::class.java]
                settings = models[ScoutConnectionSettings::class.java]
                val configuration = activity.resources.configuration
                width = configuration.screenWidthDp
                density = activity.resources.displayMetrics.density
                scale = configuration.fontScale
                mode = if (configuration.uiMode and Configuration.UI_MODE_NIGHT_MASK ==
                    Configuration.UI_MODE_NIGHT_YES) "dark" else "light"
            }
            args.getString("scout_canvas_width")?.let { assertEquals(it.toInt(), width) }
            args.getString("scout_canvas_appearance")?.let { assertEquals(it, mode) }
            args.getString("scout_font_scale")?.let { assertEquals(it.toFloat(), scale, 0.01f) }
            compose.waitUntil(8_000) { compose.runOnIdle { !settings.state.busy } }
            compose.runOnIdle {
                val profile = ScoutEndpointProfile(
                    UUID(0, 918), "Transcript fixture", "https://scout-fixture.invalid",
                    ScoutTransport.custom, ScoutAuthMode.localAPIKey,
                )
                browser.state.connection(profile)
                val thread = ScoutThreadSummary(90, "Reading notes", null, null, null, null, null, null)
                browser.state.threads.complete(checkNotNull(browser.state.threads.begin(append = false)),
                    listOf(thread), null)
                browser.state.openThread(thread)
                val rows = fixtures.mapIndexed { index, text ->
                    ScoutMessage(
                        101L + index, if (index % 2 == 0) "user" else "assistant", text,
                        dateAt(index), null, null,
                    )
                }
                browser.state.messages.complete(checkNotNull(browser.state.messages.begin(append = false)), rows, null)
                settings.state.loaded(ScoutProfileLoad.Loaded(profile))
            }
            if (width >= 840) {
                compose.onAllNodesWithContentDescription("Close Scout drawer")[0].performTouchInput { click() }
            }
            compose.onNodeWithText("Threads").assertIsNotDisplayed()
            val transcript = compose.onNodeWithTag("guardian-transcript")
            val editor = compose.onNodeWithContentDescription("Message Guardian")
            editor.assertIsDisplayed()

            fun box(node: SemanticsNode): Rect {
                return Rect(node.positionOnScreen, Size(node.size.width.toFloat(), node.size.height.toFloat()))
            }
            fun textBox(text: String) = box(compose.onNodeWithText(text).fetchSemanticsNode())
            fun verifyText(text: String, expectMultiline: Boolean = false): Int {
                val node = compose.onNodeWithText(text)
                compose.waitUntil(8_000) { node.isDisplayed() }
                val layouts = mutableListOf<TextLayoutResult>()
                node.performSemanticsAction(SemanticsActions.GetTextLayoutResult) { assertTrue(it(layouts)) }
                val layout = layouts.single()
                assertTrue("Text is truncated in $text", !layout.multiParagraph.didExceedMaxLines &&
                    layout.getLineEnd(layout.lineCount - 1) == text.length)
                for (line in 0 until layout.lineCount) {
                    assertTrue("Line $line exceeds ${layout.size} in $text",
                        layout.getLineLeft(line) >= -1f && layout.getLineRight(line) <= layout.size.width + 1f)
                }
                if (expectMultiline) assertTrue(layout.lineCount >= 4)
                val content = node.fetchSemanticsNode()
                val viewport = transcript.fetchSemanticsNode().boundsInRoot
                assertTrue(content.boundsInRoot.left >= viewport.left - 1)
                assertTrue(content.boundsInRoot.right <= viewport.right + 1)
                assertTrue("Visible body is cut off by the viewport for $text",
                    content.boundsInRoot.height >= content.size.height - 1)
                return layout.lineCount
            }
            fun inspectRequest(index: Int, state: String, assistant: String? = null) {
                val id = 101L + index
                transcript.performScrollToKey(id)
                val user = fixtures[index]
                val lines = verifyText(user, expectMultiline = state == "multiline")
                if (state == "exchange" || state == "short") assertEquals(1, lines)
                if (!baseline && state == "token") assertTrue("The long URL must wrap", lines > 1)
                assistant?.let { verifyText(it) }
                val date = checkNotNull(scoutThreadDate(dateAt(index)))
                verifyText(date)
                val viewport = box(transcript.fetchSemanticsNode())
                val body = textBox(user)
                val timestamp = textBox(date)
                val replyBounds = assistant?.let(::textBox)
                val role = compose.onAllNodesWithText("You").fetchSemanticsNodes().map(::box)
                    .filter { it.left == body.left && it.bottom <= body.top }.maxBy { it.top }
                val sourceAction = compose.onAllNodesWithText("View source").fetchSemanticsNodes().map(::box)
                    .filter { it.top >= body.bottom && it.left >= body.left }.minBy { it.top }
                val padding = (15 * density).roundToInt()
                val surface = if (baseline) {
                    // The pinned APK predates the message-surface semantics tag.
                    val buttonUnderhang = maxOf(0f, (48 * density - sourceAction.height) / 2)
                    Rect(role.left - padding, role.top - padding, viewport.right,
                        sourceAction.bottom + buttonUnderhang.roundToInt() + padding)
                } else {
                    box(compose.onNodeWithTag("guardian-message-$id").fetchSemanticsNode())
                }
                val cap = when {
                    baseline -> (viewport.width * 0.84f).roundToInt()
                    args.getString("scout_layout_limit") == "accessibility" -> (viewport.width * 0.85f).toInt()
                    args.getString("scout_layout_limit") == "regular" -> (viewport.width * (2f / 3f)).toInt()
                    scale >= 1.5f -> (viewport.width * 0.85f).toInt()
                    else -> (viewport.width * (2f / 3f)).toInt()
                }
                val inline = role.top < timestamp.bottom && timestamp.top < role.bottom
                assertEquals("Trailing surface edge", viewport.right, surface.right, 1f)
                assertTrue("Request exceeds allowed width $cap", surface.width <= cap + 1f)
                assertEquals("Bezel and content inset", padding.toFloat(), body.left - surface.left, 1f)
                assertTrue("Surface must fit the transcript viewport", surface.left >= viewport.left &&
                    surface.top >= viewport.top - 1f && surface.bottom <= viewport.bottom + 1f)
                for (text in listOf(role, timestamp, body, sourceAction)) {
                    assertTrue("Text must fit inside the padded surface: $text in $surface",
                        text.left >= surface.left + padding - 1f && text.right <= surface.right - padding + 1f &&
                            text.top >= surface.top + padding - 1f && text.bottom <= surface.bottom - padding + 1f)
                }
                if (baseline) {
                    assertEquals(cap.toFloat(), surface.width, 1f)
                    assertTrue(!inline)
                } else {
                    if (state == "token") assertEquals("URL reaches the cap", cap.toFloat(), surface.width, 1f)
                    if (state == "exchange" || state == "short") {
                        assertTrue("Short request should hug its content: ${surface.width} versus $cap",
                            surface.width < cap - 2f)
                    }
                    assertEquals("Stack only when the labels cannot share a row",
                        role.width + (16 * density).roundToInt() + timestamp.width <= cap - 2 * padding, inline)
                    if (inline) {
                        assertEquals((16 * density).roundToInt().toFloat(), timestamp.left - role.right, 1f)
                    } else {
                        assertEquals(role.left, timestamp.left, 1f)
                        assertEquals((2 * density).roundToInt().toFloat(), timestamp.top - role.bottom, 1f)
                    }
                    if (fixture == "metadata") assertTrue("The narrow fixture must stack", !inline)
                    if (assistant != null) {
                        val assistantSurface = box(compose.onNodeWithTag("guardian-message-${id + 1}").fetchSemanticsNode())
                        val assistantInset = (16 * density).roundToInt().toFloat()
                        assertEquals(viewport.left, assistantSurface.left, 1f)
                        assertEquals(viewport.width, assistantSurface.width, 1f)
                        assertEquals(viewport.left + assistantInset, checkNotNull(replyBounds).left, 1f)
                    }
                }
                if (args.getString("scout_capture_layout") != "true") return
                compose.waitForIdle()
                instrumentation.uiAutomation.waitForIdle(350, 5_000)
                val directory = checkNotNull(context.getExternalFilesDir(null))
                val prefix = "layout-$width-$mode-${(scale * 100).roundToInt()}-${scoutAccentText(accent).drop(1)}-$state"
                File(directory, "$prefix.bounds.txt").writeText(buildString {
                    appendLine("width_dp=$width appearance=$mode font_scale=$scale density=$density accent=${scoutAccentText(accent)}")
                    appendLine("transcript $viewport")
                    appendLine("surface $surface")
                    appendLine("width_limit_px $cap")
                    appendLine("metadata ${if (inline) "row" else "stack"}")
                    appendLine("role $role")
                    appendLine("user $body")
                    appendLine("date $timestamp")
                    appendLine("source $sourceAction")
                    replyBounds?.let { appendLine("assistant $it") }
                    appendLine("user_lines $lines")
                })
                var screenshot: Bitmap? = null
                try {
                    // A lazy row's text semantics can become ready before the new frame is presented.
                    compose.waitUntil(5_000) {
                        screenshot?.recycle()
                        val frame = checkNotNull(instrumentation.uiAutomation.takeScreenshot())
                        screenshot = frame
                        transcriptTextIsDrawn(frame, listOfNotNull(body, replyBounds), density, mode == "dark")
                    }
                    File(directory, "$prefix.png").outputStream().use {
                        check(checkNotNull(screenshot).compress(Bitmap.CompressFormat.PNG, 100, it))
                    }
                } finally {
                    screenshot?.recycle()
                }
            }
            when (fixture) {
                "boundary" -> {
                    // Compose earlier rows before jumping to the URL.
                    transcript.performScrollToKey(105L)
                    verifyText(multiline)
                    inspectRequest(6, "token")
                }
                "metadata" -> inspectRequest(0, "metadata")
                else -> {
                    inspectRequest(0, "exchange", reply)
                    inspectRequest(2, "short")
                    inspectRequest(4, "multiline")
                    inspectRequest(6, "token")
                    transcript.performScrollToKey(108L)
                    verifyText(tokenReply)
                }
            }
            compose.runOnIdle {
                assertEquals((101L..112L).toList(), browser.state.messages.rows.map { it.id })
                assertEquals(List(fixtures.size) { if (it % 2 == 0) "user" else "assistant" },
                    browser.state.messages.rows.map { it.role })
            }
        } finally {
            appearance.changeAccent(originalAccent)
        }
    }

    @Test
    fun floatingControlsKeepBoundsStatesAndDrawerFocus() {
        val instrumentation = InstrumentationRegistry.getInstrumentation()
        val args = InstrumentationRegistry.getArguments()
        val context = instrumentation.targetContext
        val scenario = compose.activityRule.scenario
        val appearance = ScoutAppearance(context)
        val originalAccent = appearance.accent
        val accent = args.getString("scout_canvas_accent")?.toInt(16) ?: originalAccent
        try {
            if (accent != originalAccent) {
                appearance.changeAccent(accent)
                scenario.recreate()
            }
            lateinit var browser: ScoutConversationBrowser
            lateinit var settings: ScoutConnectionSettings
            var width = 0
            var density = 0f
            var dark = false
            scenario.onActivity { activity ->
                val models = ViewModelProvider(activity)
                browser = models[ScoutConversationBrowser::class.java]
                settings = models[ScoutConnectionSettings::class.java]
                val configuration = activity.resources.configuration
                width = configuration.screenWidthDp
                density = activity.resources.displayMetrics.density
                dark = configuration.uiMode and Configuration.UI_MODE_NIGHT_MASK == Configuration.UI_MODE_NIGHT_YES
            }
            val mode = if (dark) "dark" else "light"
            args.getString("scout_canvas_width")?.let { assertEquals(it.toInt(), width) }
            args.getString("scout_canvas_appearance")?.let { assertEquals(it, mode) }
            compose.waitUntil(8_000) { compose.runOnIdle { !settings.state.busy } }
            compose.runOnIdle {
                val profile = ScoutEndpointProfile(
                    UUID(0, 917), "Floating surface fixture", "https://scout-fixture.invalid",
                    ScoutTransport.custom, ScoutAuthMode.localAPIKey,
                )
                browser.state.connection(profile)
                settings.state.loaded(ScoutProfileLoad.Loaded(profile))
            }
            val drawer = compose.onNodeWithContentDescription("Open Scout drawer")
            val closeDrawer = compose.onAllNodesWithContentDescription("Close Scout drawer")[0]
            if (width >= 840) closeDrawer.performTouchInput { click() }
            drawer.assertIsEnabled().performTouchInput { click() }
            compose.onNodeWithText("Threads").assertIsDisplayed()
            closeDrawer.performTouchInput { click() }
            compose.onNodeWithText("Threads").assertIsNotDisplayed()
            drawer.assertIsFocused()

            val send = compose.onNodeWithContentDescription("Send")
            val options = compose.onNodeWithContentDescription("Message options")
            options.assertIsEnabled()
            send.assertIsNotEnabled()
            val controls = listOf("drawer" to drawer, "options" to options, "send" to send)
            fun bounds() = controls.associate { (name, control) ->
                val node = control.assertIsDisplayed().fetchSemanticsNode()
                val expectedSize = 48 * density
                assertEquals("$name width", expectedSize, node.size.width.toFloat(), 1f)
                assertEquals("$name height", expectedSize, node.size.height.toFloat(), 1f)
                name to Rect(node.positionOnScreen, Size(node.size.width.toFloat(), node.size.height.toFloat()))
            }
            val idle = bounds()
            val name = "floating-$width-$mode-${scoutAccentText(accent).drop(1)}"
            fun capture(state: String) {
                if (args.getString("scout_capture_floating") != "true") return
                val automation = instrumentation.uiAutomation
                compose.waitForIdle()
                automation.waitForIdle(350, 5_000)
                val renderedBounds = bounds()
                val directory = checkNotNull(context.getExternalFilesDir(null))
                val prefix = "$name-$state"
                var screenshot: Bitmap? = null
                try {
                    // Semantics can reach the ready state before the compositor publishes its frame.
                    compose.waitUntil(5_000) {
                        screenshot?.recycle()
                        val frame = checkNotNull(automation.takeScreenshot())
                        screenshot = frame
                        if (state != "ready") return@waitUntil true
                        val face = renderedBounds.getValue("send").center
                        val pixels = frame.copy(Bitmap.Config.ARGB_8888, false)
                        val rgb = try {
                            pixels.getPixel((face.x + 16 * density).roundToInt(), face.y.roundToInt())
                        } finally {
                            pixels.recycle()
                        }
                        listOf(16, 8, 0).all { shift ->
                            abs(((rgb shr shift) and 255) - ((accent shr shift) and 255)) <= 2
                        }
                    }
                    File(directory, "$prefix.bounds.txt").writeText(buildString {
                        appendLine("width_dp=$width appearance=$mode accent=${scoutAccentText(accent)} density=$density")
                        renderedBounds.forEach { (control, rect) -> appendLine("$control $rect") }
                        appendLine("canvas_origin ${compose.onRoot().fetchSemanticsNode().positionOnScreen}")
                    })
                    File(directory, "$prefix.png").outputStream().use {
                        check(checkNotNull(screenshot).compress(Bitmap.CompressFormat.PNG, 100, it))
                    }
                } finally {
                    screenshot?.recycle()
                }
            }
            capture("idle")
            compose.runOnIdle { checkNotNull(browser.state.composer.current).text = "Unsent fixture draft" }
            compose.onNodeWithText("Unsent fixture draft").assertIsDisplayed()
            send.assertIsEnabled()
            assertEquals(idle, bounds())
            capture("ready")
        } finally {
            appearance.changeAccent(originalAccent)
        }
    }

    @Test
    fun guardianCanvasRendersFullHeightAfterAccentRestoration() {
        val instrumentation = InstrumentationRegistry.getInstrumentation()
        val args = InstrumentationRegistry.getArguments()
        val context = instrumentation.targetContext
        val scenario = compose.activityRule.scenario
        val appearance = ScoutAppearance(context)
        val originalAccent = appearance.accent
        val accent = args.getString("scout_canvas_accent")?.toInt(16) ?: 0x350A45
        try {
            appearance.changeAccent(accent)
            scenario.recreate()
            assertEquals(accent, ScoutAppearance(context).accent)
            var width = 0
            var density = 0f
            var dark = false
            var bars = Insets.NONE
            scenario.onActivity { activity ->
                val configuration = activity.resources.configuration
                width = configuration.screenWidthDp
                density = activity.resources.displayMetrics.density
                dark = configuration.uiMode and Configuration.UI_MODE_NIGHT_MASK == Configuration.UI_MODE_NIGHT_YES
                bars = checkNotNull(ViewCompat.getRootWindowInsets(activity.window.decorView))
                    .getInsets(WindowInsetsCompat.Type.systemBars())
            }
            val mode = if (dark) "dark" else "light"
            args.getString("scout_canvas_appearance")?.let { assertEquals(it, mode) }
            args.getString("scout_canvas_width")?.let { assertEquals(it.toInt(), width) }
            if (width >= 840) {
                compose.onAllNodesWithContentDescription("Close Scout drawer")[0].performTouchInput { click() }
            }
            compose.onNodeWithContentDescription("Open Scout drawer").assertIsDisplayed()
            compose.onNodeWithText("Threads").assertIsNotDisplayed()
            compose.onNodeWithText("What’s on your mind?").assertIsDisplayed()
            compose.onNodeWithContentDescription("Message Guardian").assertIsDisplayed()
            compose.waitForIdle()

            // The backdrop fills the layout, including the portions clipped from accessibility bounds.
            val root = compose.onRoot().fetchSemanticsNode()
            val canvas = Rect(root.positionOnScreen, Size(root.size.width.toFloat(), root.size.height.toFloat()))
            val visibleBottom = canvas.top + root.boundsInWindow.bottom - root.positionInWindow.y
            // The wide app window's rounded bottom corner is composited with the taskbar.
            val sampleInset = if (width >= 840) 80 else 8
            val x = canvas.left.roundToInt() + bars.left + (sampleInset * density).roundToInt()
            val rows = listOf(
                "near_origin" to (canvas.top + 4 * density).roundToInt(),
                "stop_019" to (canvas.top + 0.19f * canvas.height).roundToInt(),
                "stop_035" to (canvas.top + 0.35f * canvas.height).roundToInt(),
                "lower_canvas" to (canvas.top + 0.65f * canvas.height).roundToInt(),
                "bottom_viewport" to visibleBottom.roundToInt() - 2,
            )
            val stops = scoutCanvasStops(Color(0xFF000000.toInt() or accent), dark)
            var screenshot: Bitmap? = null
            var evidence = ""
            try {
                // Android can still be compositing an Activity transition after Compose becomes idle.
                compose.waitUntil(timeoutMillis = 5_000) {
                    screenshot?.recycle()
                    val frame = checkNotNull(instrumentation.uiAutomation.takeScreenshot())
                    screenshot = frame
                    assertTrue("Canvas $canvas is outside the ${frame.width}x${frame.height} screen",
                        canvas.left >= 0 && canvas.top >= 0 &&
                            canvas.right <= frame.width && canvas.bottom <= frame.height)
                    val pixels = frame.copy(Bitmap.Config.ARGB_8888, false)
                    val readings = try {
                        rows.map { (label, y) ->
                            val position = (y + 0.5f - canvas.top) / canvas.height
                            val stop = (0 until stops.lastIndex).first { position <= stops[it + 1].first }
                            val (start, from) = stops[stop]
                            val (end, to) = stops[stop + 1]
                            val fraction = (position - start) / (end - start)
                            val expected = listOf(
                                from.red + (to.red - from.red) * fraction,
                                from.green + (to.green - from.green) * fraction,
                                from.blue + (to.blue - from.blue) * fraction,
                            ).map { (it * 255).roundToInt() }
                            val pixel = pixels.getPixel(x, y)
                            val observed = listOf((pixel shr 16) and 255, (pixel shr 8) and 255, pixel and 255)
                            "$label $x $y $position ${expected.joinToString(",")} ${observed.joinToString(",")}" to
                                expected.zip(observed).all { (expectedChannel, actualChannel) ->
                                    abs(expectedChannel - actualChannel) <= 2
                                }
                        }
                    } finally {
                        pixels.recycle()
                    }
                    evidence = buildString {
                        appendLine("width_dp=$width appearance=$mode accent=${scoutAccentText(accent)} density=$density")
                        appendLine("canvas_px=$canvas system_bars_px=$bars visible_semantics_px=${root.boundsInWindow}")
                        appendLine("sample x_px y_px canvas_fraction predicted_rgb observed_rgb")
                        readings.forEach { appendLine(it.first) }
                    }
                    readings.all { it.second }
                }
                if (args.getString("scout_capture_canvas") == "true") {
                    val directory = checkNotNull(context.getExternalFilesDir(null))
                    val name = "canvas-$width-$mode-${scoutAccentText(accent).drop(1)}"
                    File(directory, "$name.samples.txt").writeText(evidence)
                    File(directory, "$name.png").outputStream().use {
                        check(checkNotNull(screenshot).compress(Bitmap.CompressFormat.PNG, 100, it))
                    }
                }
            } catch (error: ComposeTimeoutException) {
                throw AssertionError(evidence, error)
            } finally {
                screenshot?.recycle()
            }
        } finally {
            appearance.changeAccent(originalAccent)
        }
    }

    @Test
    fun threadSourcesAreReachableAndKeepTheirSelection() {
        val instrumentation = InstrumentationRegistry.getInstrumentation()
        val configuration = instrumentation.targetContext.resources.configuration
        val launchScale = configuration.fontScale
        val launchWidth = configuration.screenWidthDp
        val requestedScale = mutableStateOf<Float?>(null)
        val choices = listOf(
            "All" to ScoutThreadSource.All,
            "Codexify" to ScoutThreadSource.Codexify,
            "ChatGPT" to ScoutThreadSource.OpenAI,
            "Claude" to ScoutThreadSource.Anthropic,
        )
        val fixtureThreads = listOf(
            ScoutThreadSummary(71L, "Native fixture", null, 70L, "codexify", null, null, null),
            ScoutThreadSummary(72L, "ChatGPT fixture", null, 70L, "openai", null, null, null),
            ScoutThreadSummary(73L, "Claude fixture", null, 70L, "anthropic", null, null, null),
            ScoutThreadSummary(74L, "Other project fixture", null, 75L, "anthropic", null, null, null),
        )
        lateinit var browser: ScoutConversationBrowser
        compose.activityRule.scenario.onActivity { activity ->
            val profile = ScoutEndpointProfile(
                UUID(0, 1), "Viewport fixture", "https://scout-fixture.invalid",
                ScoutTransport.custom, ScoutAuthMode.localAPIKey,
            )
            browser = ScoutConversationBrowser(activity.application)
            browser.state.connection(profile)
            val projects = checkNotNull(browser.state.projects.begin(append = false))
            browser.state.completeProjects(projects, listOf(
                ScoutProject(70L, "Source fixture", null, null),
                ScoutProject(75L, "Other project", null, null),
            ))
            browser.state.selectProject(70L)
            val threads = checkNotNull(browser.state.threads.begin(append = false))
            browser.state.threads.complete(threads, fixtureThreads, null)
            activity.setContent {
                val actualDensity = LocalDensity.current
                val testDensity = requestedScale.value?.let { Density(actualDensity.density, it) } ?: actualDensity
                CompositionLocalProvider(LocalDensity provides testDensity) {
                    ScoutTokenTheme {
                        ScoutConversationScreen(browser, profile, 0L, onNavigate = {})
                    }
                }
            }
        }

        val selector = compose.onNodeWithContentDescription("Conversation source")
        val radio = SemanticsMatcher.expectValue(SemanticsProperties.Role, Role.RadioButton)
        val scaleName = if (launchScale >= 2f) "200" else "100"
        val evidenceName = "selector-$launchWidth-dp-$scaleName"
        fun option(label: String) = compose.onNode(hasText(label) and radio)
        fun assertOriginMarks() {
            ScoutThreadSource.entries.filter { it.origin != null }.forEach { source ->
                compose.onNodeWithTag("scout-source-mark-${source.origin}", useUnmergedTree = true)
                    .assertExists()
            }
        }
        fun assertOptionsFit() {
            val bounds = choices.map { (label, _) ->
                val node = option(label).assertIsDisplayed().fetchSemanticsNode()
                val visible = node.boundsInRoot
                val targetPx = 48 * instrumentation.targetContext.resources.displayMetrics.density
                assertTrue("$label is clipped",
                    visible.width >= node.size.width - 1 && visible.height >= node.size.height - 1)
                assertTrue("$label touch target is too small",
                    visible.width >= targetPx - 1 && visible.height >= targetPx - 1)
                visible
            }
            bounds.zipWithNext().forEach { (first, second) ->
                assertTrue("Source options overlap", first.intersect(second).isEmpty)
            }
        }
        fun assertSelected(label: String, picker: Boolean) {
            if (picker) selector.assert(SemanticsMatcher.expectValue(SemanticsProperties.StateDescription, label))
            else option(label).assertIsSelected()
        }
        fun selectorUsesPicker(scale: Float): Boolean {
            val isPicker = selector.fetchSemanticsNode().config.contains(SemanticsProperties.StateDescription)
            if (scale >= 2f) assertTrue("Enlarged text uses the source menu", isPicker)
            if (scale == 1f && launchWidth >= 360) assertTrue("Regular text keeps the four-option strip", !isPicker)
            return isPicker
        }

        if (launchWidth < 840) {
            compose.onNodeWithContentDescription("Open Scout drawer").performTouchInput { click() }
            compose.onNodeWithContentDescription("Close Scout drawer").assertIsFocused()
        }
        selector.assertIsDisplayed()
        val picker = selectorUsesPicker(launchScale)
        assertSelected("All", picker)
        if (picker) {
            selector.performTouchInput { click() }
            assertOptionsFit()
            assertOriginMarks()
            option("All").assertIsSelected()
            captureSourceSelector("$evidenceName-menu")
            option("All").performTouchInput { click() }
        } else {
            assertOptionsFit()
            assertOriginMarks()
        }
        for ((label, source) in choices.drop(1) + choices.first()) {
            if (picker) selector.performTouchInput { click() }
            option(label).performTouchInput { click() }
            assertSelected(label, picker)
            compose.runOnIdle {
                assertEquals(source, browser.state.source)
                assertEquals(70L, browser.state.projectID)
                val expectedIds = when (source) {
                    ScoutThreadSource.All -> listOf(71L, 72L, 73L)
                    ScoutThreadSource.Codexify -> listOf(71L)
                    ScoutThreadSource.OpenAI -> listOf(72L)
                    ScoutThreadSource.Anthropic -> listOf(73L)
                }
                assertEquals(expectedIds, browser.state.visibleThreads("Untitled").map { it.id })
            }
            if (source.origin != null) {
                compose.onNodeWithTag("scout-thread-origin-${source.origin}", useUnmergedTree = true)
                    .assertExists()
            }
        }

        if (picker) selector.performTouchInput { click() }
        option("Claude").performTouchInput { click() }
        captureSourceSelector("$evidenceName-claude")
        val alternateScale = if (launchScale >= 2f) 1f else 2f
        compose.runOnIdle { requestedScale.value = alternateScale }
        assertSelected("Claude", selectorUsesPicker(alternateScale))
        compose.runOnIdle { requestedScale.value = null }
        assertSelected("Claude", picker)

        compose.onAllNodesWithContentDescription("Close Scout drawer")[0].performTouchInput { click() }
        selector.assertIsNotDisplayed()
        compose.onNodeWithContentDescription("Open Scout drawer").performTouchInput { click() }
        assertSelected("Claude", picker)
        compose.onNodeWithText("Projects").performTouchInput { click() }
        selector.assertIsNotDisplayed()
        compose.onNodeWithText("Threads").performTouchInput { click() }
        assertSelected("Claude", picker)
    }

    private fun captureSourceSelector(name: String) {
        if (InstrumentationRegistry.getArguments().getString("scout_capture_sources") != "true") return
        val instrumentation = InstrumentationRegistry.getInstrumentation()
        val directory = checkNotNull(instrumentation.targetContext.getExternalFilesDir(null))
        compose.mainClock.advanceTimeBy(600)
        compose.waitForIdle()
        File(directory, "$name.semantics.txt").writeText(compose.onAllNodes(isRoot()).printToString(maxDepth = 10))
        val screenshot = checkNotNull(instrumentation.uiAutomation.takeScreenshot())
        File(directory, "$name.png").outputStream().use {
            check(screenshot.compress(Bitmap.CompressFormat.PNG, 100, it))
        }
    }

    @Test
    fun sourceSelectionSurvivesActivityRecreation() {
        val scenario = compose.activityRule.scenario
        lateinit var settings: ScoutConnectionSettings
        lateinit var browser: ScoutConversationBrowser
        scenario.onActivity { activity ->
            val models = ViewModelProvider(activity)
            settings = models[ScoutConnectionSettings::class.java]
            browser = models[ScoutConversationBrowser::class.java]
        }
        compose.waitUntil(8_000) { compose.runOnIdle { !settings.state.busy } }
        compose.runOnIdle {
            val profile = ScoutEndpointProfile(
                UUID(0, 1), "Lifecycle fixture", "https://scout-fixture.invalid",
                ScoutTransport.custom, ScoutAuthMode.localAPIKey,
            )
            browser.state.connection(profile)
            settings.state.loaded(ScoutProfileLoad.Loaded(profile))
        }
        val width = InstrumentationRegistry.getInstrumentation().targetContext.resources.configuration.screenWidthDp
        if (width < 840) compose.onNodeWithContentDescription("Open Scout drawer").performTouchInput { click() }
        val selector = compose.onNodeWithContentDescription("Conversation source")
        val isPicker = selector.fetchSemanticsNode().config.contains(SemanticsProperties.StateDescription)
        val claude = compose.onNodeWithText("Claude")
        if (isPicker) selector.performTouchInput { click() }
        claude.performTouchInput { click() }

        scenario.recreate()

        if (!selector.isDisplayed()) {
            compose.onNodeWithContentDescription("Open Scout drawer").performTouchInput { click() }
        }
        selector.assertIsDisplayed()
        if (isPicker) selector.assert(SemanticsMatcher.expectValue(SemanticsProperties.StateDescription, "Claude"))
        else claude.assertIsSelected()
        scenario.onActivity { activity ->
            val retained = ViewModelProvider(activity)[ScoutConversationBrowser::class.java]
            assertTrue(retained === browser)
            assertEquals(ScoutThreadSource.Anthropic, retained.state.source)
        }
    }

    @Test
    fun activeTranscriptAndComposerAdaptToTheCurrentViewport() {
        val args = InstrumentationRegistry.getArguments()
        val launch = InstrumentationRegistry.getInstrumentation().targetContext.resources.configuration
        val expectWide = when (args.getString("scout_layout")) {
            "wide" -> true
            "compact" -> false
            else -> launch.screenWidthDp >= 880
        }
        args.getString("scout_font_scale")?.toFloatOrNull()?.let {
            assertEquals(it, launch.fontScale, 0.01f)
        }
        compose.activityRule.scenario.onActivity { activity ->
            val profile = ScoutEndpointProfile(
                UUID(0, 1), "Viewport fixture", "https://scout-fixture.invalid",
                ScoutTransport.custom, ScoutAuthMode.localAPIKey,
            )
            val browser = ScoutConversationBrowser(activity.application)
            val thread = ScoutThreadSummary(62L, "Fixture thread", null, null, null, null, null, null)
            browser.state.connection(profile)
            val threadPage = checkNotNull(browser.state.threads.begin(append = false))
            browser.state.threads.complete(threadPage, listOf(thread), null)
            browser.state.openThread(thread)
            assertEquals(62L, browser.state.thread?.id)
            val transcript = checkNotNull(browser.state.messages.begin(append = false))
            val message = ScoutMessage(63L, "assistant", "Fixture response is visible.", null, null, null)
            browser.state.messages.complete(transcript, listOf(message), null)
            activity.setContent {
                ScoutTokenTheme {
                    ScoutConversationScreen(browser, profile, 0L, onNavigate = {})
                }
            }
        }
        if (expectWide) compose.onNodeWithText("Threads").assertIsDisplayed()
        else compose.onNodeWithText("Threads").assertIsNotDisplayed()
        compose.onNodeWithTag("guardian-transcript")
            .performScrollToKey(63L)
        val response = compose.onNodeWithText("Fixture response is visible.")
        try {
            // The transcript formats assistant Markdown on Dispatchers.Default after lazy composition.
            compose.waitUntil(timeoutMillis = 5_000) { response.isDisplayed() }
        } catch (error: ComposeTimeoutException) {
            throw AssertionError(compose.onRoot(useUnmergedTree = true).printToString(maxDepth = 9), error)
        }
        val editor = compose.onNode(hasSetTextAction() and hasContentDescription("Message Guardian"))
        editor.assertIsDisplayed()
        editor.performTextInput("Unsubmitted fixture draft")
        compose.onNodeWithText("Unsubmitted fixture draft").assertIsDisplayed()
    }
}
