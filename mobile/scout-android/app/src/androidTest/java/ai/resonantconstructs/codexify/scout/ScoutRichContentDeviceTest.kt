package ai.resonantconstructs.codexify.scout

import ai.resonantconstructs.codexify.scout.design.ScoutTokenTheme
import ai.resonantconstructs.codexify.scout.conversation.ScoutSandboxWidget
import ai.resonantconstructs.codexify.scout.ui.ScoutSandboxWidgetDialog
import ai.resonantconstructs.codexify.scout.ui.ScoutTranscriptText
import ai.resonantconstructs.codexify.scout.ui.ScoutWidgetThumbnail
import android.media.AudioAttributes
import android.media.AudioFocusRequest
import android.media.AudioManager
import android.os.Build
import android.util.Base64
import android.util.Log
import android.view.View
import android.view.ViewGroup
import android.view.accessibility.AccessibilityNodeInfo
import android.view.inspector.WindowInspector
import android.webkit.WebView
import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.runtime.mutableStateOf
import androidx.compose.ui.graphics.toPixelMap
import androidx.compose.ui.Modifier
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.captureToImage
import androidx.compose.ui.test.hasAnyAncestor
import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.isDialog
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.compose.ui.test.onAllNodesWithTag
import androidx.compose.ui.test.onAllNodesWithText
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.test.platform.app.InstrumentationRegistry
import androidx.lifecycle.Lifecycle
import androidx.webkit.WebViewCompat
import androidx.webkit.WebViewFeature
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicReference
import kotlinx.coroutines.sync.Semaphore
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.JsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertSame
import org.junit.Assert.assertTrue
import org.junit.Assume.assumeTrue
import org.junit.Rule
import org.junit.Test

class ScoutRichContentDeviceTest {
    @get:Rule
    val compose = createAndroidComposeRule<MainActivity>()

    @Test
    fun nativeTableAndOpenUiAndCanonicalSourceAreAvailable() {
        val table = marker("""{"version":1,"kind":"native","component":"table.rows","props":{"title":"Scoreboard","columns":["Owner"],"rows":[{"Owner":"Scout"}]}}""")
        val program = JsonPrimitive("""root = CodexifyMetric("Queue depth", "12")""")
        val metric = marker("""{"version":1,"kind":"native","component":"openui.program","props":{"libraryVersion":1,"program":$program}}""")
        val source = "Fixture transcript\n\n$table\n\n$metric"
        mount(source)
        waitForText("Queue depth")
        compose.onNodeWithText("Fixture transcript").assertIsDisplayed()
        compose.onNodeWithText("Scoreboard").assertIsDisplayed()
        compose.onNodeWithText("Owner").assertIsDisplayed()
        compose.onNodeWithText("Scout").assertIsDisplayed()
        compose.onNodeWithText("12", useUnmergedTree = true).assertIsDisplayed()
        compose.onNodeWithText("cfy-ui:", substring = true).assertDoesNotExist()
        compose.onNodeWithText("View source").performClick()
        waitForText("cfy-ui:", substring = true)
        compose.onNodeWithText("cfy-ui:", substring = true).assertIsDisplayed()
    }

    @Test
    fun opensTheLocalMermaidWebViewAndRendersAnSvg() {
        assumeTrue(Build.VERSION.SDK_INT >= 29)
        val diagram = "flowchart TD\n  A[Start] --> B[Finish]"
        mount("```mermaid\n$diagram\n```")
        waitForText("Open Mermaid diagram")
        compose.onNodeWithText("Open Mermaid diagram").performClick()
        compose.waitUntil(timeoutMillis = 12_000) {
            compose.runOnIdle { currentWebView()?.title == "scout-ready" }
        }
        val svgPresent = AtomicReference<String>()
        val received = CountDownLatch(1)
        compose.runOnIdle {
            val webView = checkNotNull(currentWebView())
            assertTrue(webView.settings.blockNetworkLoads)
            assertTrue(!webView.settings.allowFileAccess && !webView.settings.allowContentAccess)
            webView.evaluateJavascript(
                "Boolean(document.querySelector('svg') && document.querySelector('svg g'))",
            ) { result ->
                svgPresent.set(result)
                received.countDown()
            }
        }
        assertTrue(received.await(5, TimeUnit.SECONDS))
        assertEquals("true", svgPresent.get())
        compose.onNodeWithText("Diagram source").performClick()
        compose.onNode(hasText("flowchart TD", substring = true) and hasAnyAncestor(isDialog())).assertIsDisplayed()
    }

    @Test
    fun invalidMermaidFallsBackToReadableSource() {
        mount("```mermaid\ninvalid diagram kind\n```")
        waitForText("Open Mermaid diagram")
        compose.onNodeWithText("Open Mermaid diagram").performClick()
        compose.waitUntil(timeoutMillis = 20_000) {
            compose.onAllNodesWithText("Diagram preview unavailable", substring = true).fetchSemanticsNodes().isNotEmpty()
        }
        compose.onNodeWithText("Diagram source").performClick()
        compose.onNode(hasText("invalid diagram kind", substring = true) and hasAnyAncestor(isDialog())).assertIsDisplayed()
    }

    @Test
    fun sandboxWidgetOpensOnDemandAndItsLocalControlsRunInAnOpaqueFrame() {
        assumeTrue(Build.VERSION.SDK_INT >= 29)
        val html = JsonPrimitive("""<button id="run" disabled>Loading control</button>""")
        val code = JsonPrimitive("""
            const button = document.getElementById('run');
            button.onclick = function () {
              let opaque = false;
              try { void window.parent.document; } catch (_) { opaque = true; }
              window.parent.postMessage(opaque ? 'fixture-opaque-ok' : 'fixture-opaque-failed', '*');
            };
            window.addEventListener('message', event => {
                if (event.source === window.parent && event.data === 'fixture-click') button.click();
            });
            button.textContent = 'Run local control';
            button.disabled = false;
        """.trimIndent())
        val widget = marker("""{"version":1,"kind":"sandbox","title":"Fixture widget","html":$html,"js":$code}""")
        mount(widget)
        waitForText("Open Fixture widget")
        compose.runOnIdle { assertNull(currentWebView()) }
        compose.onNodeWithText("Open Fixture widget").performClick()
        if (!WebViewFeature.isFeatureSupported(WebViewFeature.MUTE_AUDIO)) {
            waitForText("This preview is static.", substring = true)
            compose.runOnIdle { assertTrue(!checkNotNull(currentWebView()).settings.javaScriptEnabled) }
            return
        }
        compose.waitUntil(timeoutMillis = 10_000) { accessibilityNode("Run local control") != null }
        sendWidgetFixtureMessage("fixture-click", "fixture-opaque-ok")
        compose.waitUntil(timeoutMillis = 5_000) {
            compose.runOnIdle { currentWebView()?.title == "fixture-opaque-ok" }
        }
        compose.runOnIdle {
            val settings = checkNotNull(currentWebView()).settings
            assertTrue(settings.blockNetworkLoads && !settings.allowFileAccess && !settings.allowContentAccess)
            assertTrue(!settings.domStorageEnabled && !settings.javaScriptCanOpenWindowsAutomatically)
        }
        compose.onNodeWithText("Close").performClick()
        compose.runOnIdle { assertNull(currentWebView()) }
    }

    @Test
    fun savedWidgetThumbnailRendersAnInertBitmapAndReleasesItsWebView() {
        assumeTrue(Build.VERSION.SDK_INT >= 29)
        val html = JsonPrimitive("""
            <div id="patch" style="background:#00d000;height:82px;width:100%"></div>
            <script>document.getElementById('patch').style.background = '#f00000';</script>
        """.trimIndent())
        val script = JsonPrimitive("document.getElementById('patch').style.background = '#f00000';")
        val widget = checkNotNull(ScoutSandboxWidget.fromEnvelope(
            Json.parseToJsonElement("""{"title":"Static fixture","html":$html,"js":$script}""").jsonObject,
        ))
        val visible = mutableStateOf(false)
        val slots = Semaphore(2)
        var loads = 0
        compose.activityRule.scenario.onActivity { activity ->
            activity.setContent {
                ScoutTokenTheme {
                    ScoutWidgetThumbnail(visible.value, slots) {
                        loads++
                        widget
                    }
                }
            }
        }
        compose.runOnIdle {
            assertEquals(0, loads)
            assertNull(currentWebView())
            visible.value = true
        }
        val preview = compose.onNodeWithTag("widget-thumbnail")
        compose.waitUntil(timeoutMillis = 10_000) {
            compose.onAllNodesWithTag("widget-thumbnail").fetchSemanticsNodes().isNotEmpty()
        }
        preview.assertIsDisplayed()
        compose.runOnIdle {
            assertEquals(1, loads)
            assertEquals(2, slots.availablePermits)
            assertNull(currentWebView())
        }
        val pixels = preview.captureToImage().toPixelMap()
        var green = 0
        var red = 0
        for (row in 0 until pixels.height step 4) {
            for (column in 0 until pixels.width step 4) {
                val pixel = pixels[column, row]
                if (pixel.green > 0.65f && pixel.red < 0.2f && pixel.blue < 0.2f) green++
                if (pixel.red > 0.65f && pixel.green < 0.2f && pixel.blue < 0.2f) red++
            }
        }
        assertTrue(green > 0)
        assertEquals(0, red)
    }

    @Test
    fun inlineWidgetPreservesPlaybackThroughFocusAndReturn() {
        assumeTrue(Build.VERSION.SDK_INT >= 29)
        assumeTrue(WebViewFeature.isFeatureSupported(WebViewFeature.MUTE_AUDIO))
        val html = JsonPrimitive("<p>Focus fixture</p>")
        val code = JsonPrimitive("""
            let interactionCount = 0;
            window.addEventListener('message', event => {
                if (event.source !== window.parent || event.data !== 'fixture-focus') return;
                interactionCount += 1;
                window.parent.postMessage('fixture-focus-' + interactionCount, '*');
            });
        """.trimIndent())
        mount(marker("""{"version":1,"kind":"sandbox","title":"Stateful fixture","html":$html,"js":$code}"""))
        waitForText("Open Stateful fixture")
        compose.runOnIdle { assertNull(currentWebView()) }
        compose.onNodeWithText("Open Stateful fixture").performClick()
        compose.waitUntil(timeoutMillis = 10_000) { accessibilityNode("Focus fixture") != null }
        compose.onNode(isDialog()).assertDoesNotExist()
        val (view, inlineSize) = compose.runOnIdle {
            val playback = checkNotNull(currentWebView())
            playback to Pair(playback.width, playback.height)
        }
        assertTrue(inlineSize.first > 0 && inlineSize.second > 0)
        sendWidgetFixtureMessage("fixture-focus", "fixture-focus-1")
        compose.waitUntil(timeoutMillis = 5_000) { compose.runOnIdle { view.title == "fixture-focus-1" } }

        compose.onNodeWithText("Focus widget").assertIsDisplayed().performClick()
        compose.onNode(hasText("Return to conversation") and hasAnyAncestor(isDialog())).assertIsDisplayed()
        val fitted = compose.runOnIdle {
            assertSame(view, currentWebView())
            Pair(view.width, view.height)
        }
        sendWidgetFixtureMessage("fixture-focus", "fixture-focus-2")
        compose.waitUntil(timeoutMillis = 5_000) { compose.runOnIdle { view.title == "fixture-focus-2" } }

        compose.onNodeWithText("Expand widget").assertIsDisplayed().performClick()
        compose.waitUntil(timeoutMillis = 5_000) {
            compose.runOnIdle {
                currentWebView() === view && (view.width > fitted.first || view.height > fitted.second)
            }
        }
        sendWidgetFixtureMessage("fixture-focus", "fixture-focus-3")
        compose.waitUntil(timeoutMillis = 5_000) { compose.runOnIdle { view.title == "fixture-focus-3" } }

        compose.onNodeWithText("Fit widget").assertIsDisplayed().performClick()
        compose.waitUntil(timeoutMillis = 5_000) {
            compose.runOnIdle { view.width == fitted.first && view.height == fitted.second }
        }
        compose.runOnIdle {
            assertSame(view, currentWebView())
            assertTrue(WebViewCompat.isAudioMuted(view))
        }
        compose.onNodeWithText("Return to conversation").performClick()
        compose.onNode(isDialog()).assertDoesNotExist()
        compose.waitUntil(timeoutMillis = 5_000) {
            compose.runOnIdle {
                currentWebView() === view && view.width == inlineSize.first && view.height == inlineSize.second
            }
        }
        sendWidgetFixtureMessage("fixture-focus", "fixture-focus-4")
        compose.waitUntil(timeoutMillis = 5_000) { compose.runOnIdle { view.title == "fixture-focus-4" } }
        compose.onNodeWithText("Close").assertIsDisplayed().performClick()
        compose.runOnIdle { assertNull(currentWebView()) }
    }

    @Test
    fun savedWidgetDialogReleasesPlaybackWhenTheActivityStops() {
        assumeTrue(Build.VERSION.SDK_INT >= 29)
        val savedWidget = checkNotNull(ScoutSandboxWidget.fromEnvelope(
            Json.parseToJsonElement("""{"title":"Saved fixture","html":"<p>Saved playback</p>"}""").jsonObject,
        ))
        val shown = mutableStateOf(true)
        compose.activityRule.scenario.onActivity { activity ->
            activity.setContent {
                ScoutTokenTheme {
                    if (shown.value) ScoutSandboxWidgetDialog(savedWidget, "Saved fixture") { shown.value = false }
                }
            }
        }
        compose.onNode(hasText("Close") and hasAnyAncestor(isDialog())).assertIsDisplayed()
        compose.onNodeWithText("Return to conversation").assertDoesNotExist()
        compose.runOnIdle { checkNotNull(currentWebView()) }
        compose.activityRule.scenario.moveToState(Lifecycle.State.CREATED)
        compose.activityRule.scenario.moveToState(Lifecycle.State.RESUMED)
        compose.onNode(isDialog()).assertDoesNotExist()
        compose.runOnIdle {
            assertTrue(!shown.value)
            assertNull(currentWebView())
        }
    }

    @Test
    fun widgetPaintsItsControlAndStartsAudioFromATrustedAndroidTap() {
        assumeTrue(Build.VERSION.SDK_INT >= 29)
        assumeTrue(WebViewFeature.isFeatureSupported(WebViewFeature.MUTE_AUDIO))
        val html = JsonPrimitive("""
            <button id="visible" style="background:#00d000;width:100%;height:100px" disabled>Preparing fixture</button>
        """.trimIndent())
        val script = JsonPrimitive("""
            const button = document.getElementById('visible');
            button.onclick = async event => {
                if (!event.isTrusted) return;
                const audio = new AudioContext();
                await audio.resume();
                const tone = audio.createOscillator();
                const level = audio.createGain();
                level.gain.value = 0.05;
                tone.connect(level);
                level.connect(audio.destination);
                tone.start();
                tone.stop(audio.currentTime + 0.5);
                tone.onended = () => audio.close();
                if (audio.state === 'running') window.parent.postMessage('fixture-tone-running', '*');
            };
            button.disabled = false;
            button.textContent = 'Tap painted widget control';
        """.trimIndent())
        mount(marker("""{"version":1,"kind":"sandbox","title":"Paint fixture","html":$html,"js":$script}"""))
        waitForText("Open Paint fixture")
        compose.onNodeWithText("Open Paint fixture").performClick()
        compose.waitUntil(timeoutMillis = 10_000) { accessibilityNode("Tap painted widget control") != null }
        compose.onNodeWithText("Enable sound").performClick()
        compose.runOnIdle { assertTrue(!WebViewCompat.isAudioMuted(checkNotNull(currentWebView()))) }
        sendWidgetFixtureMessage("fixture-arm", "fixture-tone-running")

        val automation = InstrumentationRegistry.getInstrumentation().uiAutomation
        val bounds = android.graphics.Rect()
        checkNotNull(accessibilityNode("Tap painted widget control")).getBoundsInScreen(bounds)
        val geometry = CountDownLatch(1)
        val iframeHeight = AtomicReference<Double>()
        compose.runOnIdle {
            val view = checkNotNull(currentWebView())
            view.evaluateJavascript("document.querySelector('iframe').getBoundingClientRect().height") {
                iframeHeight.set(it.toDoubleOrNull())
                geometry.countDown()
            }
        }
        assertTrue(geometry.await(3, TimeUnit.SECONDS))
        assertTrue((iframeHeight.get() ?: 0.0) > 0)
        compose.waitUntil(timeoutMillis = 5_000) {
            val screen = automation.takeScreenshot() ?: return@waitUntil false
            try {
                (bounds.top until bounds.bottom step 8).any { y ->
                    (bounds.left until bounds.right step 8).any { x ->
                        if (x !in 0 until screen.width || y !in 0 until screen.height) false
                        else screen.getPixel(x, y).let { pixel ->
                            android.graphics.Color.green(pixel) > 165 &&
                                android.graphics.Color.red(pixel) < 51 && android.graphics.Color.blue(pixel) < 51
                        }
                    }
                }
            } finally {
                screen.recycle()
            }
        }
        val command = "input tap ${bounds.centerX()} ${bounds.centerY()}"
        android.os.ParcelFileDescriptor.AutoCloseInputStream(automation.executeShellCommand(command)).use { it.readBytes() }
        compose.waitUntil(timeoutMillis = 5_000) {
            compose.runOnIdle { currentWebView()?.title == "fixture-tone-running" }
        }
        compose.runOnIdle { assertTrue(!WebViewCompat.isAudioMuted(checkNotNull(currentWebView()))) }
        compose.onNodeWithText("Close").performClick()
    }

    @Test
    fun androidAudioFocusLossRemutesWidgetUntilTheNextExplicitOptIn() {
        assumeTrue(Build.VERSION.SDK_INT >= 29)
        assumeTrue(WebViewFeature.isFeatureSupported(WebViewFeature.MUTE_AUDIO))
        mount(marker("""{"version":1,"kind":"sandbox","title":"Focus audio","html":"<p>Audio focus fixture</p>"}"""))
        waitForText("Open Focus audio")
        compose.onNodeWithText("Open Focus audio").performClick()
        compose.waitUntil(timeoutMillis = 10_000) { accessibilityNode("Audio focus fixture") != null }
        compose.onNodeWithText("Enable sound").performClick()
        compose.runOnIdle { assertTrue(!WebViewCompat.isAudioMuted(checkNotNull(currentWebView()))) }

        val manager = checkNotNull(compose.activity.getSystemService(AudioManager::class.java))
        val contender = AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN_TRANSIENT_MAY_DUCK)
            .setAudioAttributes(AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_MEDIA).build())
            .setOnAudioFocusChangeListener { }
            .build()
        try {
            val result = compose.runOnIdle { manager.requestAudioFocus(contender) }
            assertEquals(AudioManager.AUDIOFOCUS_REQUEST_GRANTED, result)
            waitForText("Enable sound")
            compose.runOnIdle { assertTrue(WebViewCompat.isAudioMuted(checkNotNull(currentWebView()))) }
        } finally {
            compose.runOnIdle { manager.abandonAudioFocusRequest(contender) }
        }
        compose.onNodeWithText("Enable sound").assertIsDisplayed()
        compose.runOnIdle { assertTrue(WebViewCompat.isAudioMuted(checkNotNull(currentWebView()))) }
        compose.onNodeWithText("Enable sound").performClick()
        compose.runOnIdle { assertTrue(!WebViewCompat.isAudioMuted(checkNotNull(currentWebView()))) }
        compose.onNodeWithText("Close").performClick()
        compose.runOnIdle { assertNull(currentWebView()) }
    }

    @Test
    fun widgetSoundStartsMutedAndRequiresExplicitOptInOnSupportedProviders() {
        assumeTrue(Build.VERSION.SDK_INT >= 29)
        val html = JsonPrimitive("<p>Audio fixture</p>")
        val code = JsonPrimitive("""
            window.addEventListener('message', event => {
              if (event.source !== window.parent || event.data !== 'fixture-audio-state') return;
              const context = new AudioContext();
              if (context.state === 'suspended') window.parent.postMessage('fixture-audio-suspended', '*');
              context.close();
            });
        """.trimIndent())
        val widget = marker("""{"version":1,"kind":"sandbox","title":"Audio widget","html":$html,"js":$code}""")
        mount(widget)
        waitForText("Open Audio widget")
        compose.onNodeWithText("Open Audio widget").performClick()
        compose.waitUntil(timeoutMillis = 10_000) { accessibilityNode("Audio fixture") != null }
        val supported = WebViewFeature.isFeatureSupported(WebViewFeature.MUTE_AUDIO)
        Log.i("ScoutDeviceProof", "WebView mute support: $supported")
        if (!supported) {
            waitForText("This preview is static.", substring = true)
            compose.onNodeWithText("Enable sound").assertDoesNotExist()
            compose.runOnIdle { assertTrue(!checkNotNull(currentWebView()).settings.javaScriptEnabled) }
            return
        }
        compose.runOnIdle {
            val view = checkNotNull(currentWebView())
            assertTrue(view.settings.mediaPlaybackRequiresUserGesture)
            assertTrue(WebViewCompat.isAudioMuted(view))
        }
        sendWidgetFixtureMessage("fixture-audio-state", "fixture-audio-suspended")
        compose.waitUntil(timeoutMillis = 5_000) {
            compose.runOnIdle { currentWebView()?.title == "fixture-audio-suspended" }
        }
        compose.onNodeWithText("Enable sound").performClick()
        compose.runOnIdle { assertTrue(!WebViewCompat.isAudioMuted(checkNotNull(currentWebView()))) }
        compose.activityRule.scenario.moveToState(Lifecycle.State.STARTED)
        compose.activityRule.scenario.moveToState(Lifecycle.State.RESUMED)
        compose.runOnIdle { assertTrue(WebViewCompat.isAudioMuted(checkNotNull(currentWebView()))) }
        compose.onNodeWithText("Close").performClick()
        compose.runOnIdle { assertNull(currentWebView()) }
    }

    private fun sendWidgetFixtureMessage(command: String, expected: String) {
        val installed = CountDownLatch(1)
        compose.runOnIdle {
            checkNotNull(currentWebView()).evaluateJavascript(
                """
                (() => {
                  const frame = document.querySelector('iframe');
                  window.addEventListener('message', event => {
                    if (event.source === frame.contentWindow && event.origin === 'null'
                        && event.data === ${JsonPrimitive(expected)}) document.title = ${JsonPrimitive(expected)};
                  });
                  frame.contentWindow.postMessage(${JsonPrimitive(command)}, '*');
                })();
                """.trimIndent(),
            ) { installed.countDown() }
        }
        assertTrue(installed.await(5, TimeUnit.SECONDS))
    }

    private fun accessibilityNode(text: String): AccessibilityNodeInfo? =
        InstrumentationRegistry.getInstrumentation().uiAutomation.rootInActiveWindow?.let { findNode(it, text) }

    private fun findNode(node: AccessibilityNodeInfo, text: String): AccessibilityNodeInfo? {
        if (node.text?.toString() == text || node.contentDescription?.toString() == text) return node
        return (0 until node.childCount).firstNotNullOfOrNull { index ->
            node.getChild(index)?.let { findNode(it, text) }
        }
    }

    private fun mount(source: String) {
        compose.activityRule.scenario.onActivity { activity ->
            activity.setContent {
                ScoutTokenTheme {
                    Column(Modifier.verticalScroll(rememberScrollState())) {
                        ScoutTranscriptText(source, markdown = true)
                    }
                }
            }
        }
    }

    private fun waitForText(text: String, substring: Boolean = false) {
        compose.waitUntil(timeoutMillis = 5_000) {
            compose.onAllNodesWithText(text, substring = substring).fetchSemanticsNodes().isNotEmpty()
        }
    }

    private fun currentWebView(): WebView? =
        WindowInspector.getGlobalWindowViews().firstNotNullOfOrNull(::findWebView)

    private fun findWebView(view: View): WebView? {
        if (view is WebView) return view
        if (view is ViewGroup) return (0 until view.childCount).firstNotNullOfOrNull { findWebView(view.getChildAt(it)) }
        return null
    }

    private fun marker(json: String): String {
        val wire = Base64.encodeToString(json.encodeToByteArray(), Base64.URL_SAFE or Base64.NO_PADDING or Base64.NO_WRAP)
        return "<!-- cfy-ui:$wire -->"
    }
}
