package ai.resonantconstructs.codexify.scout.conversation

import java.util.Base64
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.jsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class ScoutSandboxWidgetTest {
    @Test
    fun sandboxMarkersBelongOnlyToAssistantMessages() {
        val wire = Base64.getUrlEncoder().withoutPadding().encodeToString(
            """{"version":1,"kind":"sandbox","title":"Counter","html":"<button>Increment</button>"}""".encodeToByteArray(),
        )
        val source = "Before\n<!--\u00a0CFY-UI:invalid -->\n<!-- cfy-ui:$wire -->\nAfter"
        val presentation = ScoutGenerativeUi.presentation(source, assistant = true)
        assertEquals("Before\n\nAfter", presentation.text)
        val widget = presentation.artifacts.single() as ScoutSandboxWidget
        assertEquals("Counter", widget.title)
        assertEquals(1, widget.markerIndex)
        assertNull(widget("""{"html":"Saved artifact"}""")?.markerIndex)
        assertTrue(ScoutGenerativeUi.presentation(source, assistant = false).artifacts.isEmpty())
    }

    @Test
    fun widgetBoundsAndViewportMatchFrozenMobileBehavior() {
        assertEquals(144.0, widget("""{"html":"x","initialHeight":10}""")?.height)
        assertEquals(400.0, widget("""{"html":"x","initialHeight":900}""")?.height)
        assertEquals(220.0, widget("""{"html":"x","initialHeight":"100"}""")?.height)
        assertEquals(220.0, widget("""{"html":"x","initialHeight":true}""")?.height)
        assertEquals(220.0, widget("""{"html":"x","initialHeight":null}""")?.height)
        assertNull(widget("""{"html":"x","initialHeight":"wide"}"""))
        assertNull(widget("""{"html":"  "}"""))
        assertNull(widget("""{"html":true}"""))
        assertNull(widget("""{"html":"${"x".repeat(120_001)}"}"""))
        assertNull(widget("""{"html":"x","js":"${"x".repeat(80_001)}"}"""))
        assertNull(widget("""{"html":"x","css":"${"x".repeat(60_001)}"}"""))
        assertNull(widget("""{"html":"x","title":"${"🐦".repeat(101)}"}"""))
        assertNotNull(widget("""{"html":"x","title":"${"🐦".repeat(100)}"}"""))
    }

    @Test
    fun generatedMarkupStaysInAnOpaqueFrameAndBothDocumentsDenyNetwork() {
        val generated = """<button title="a&b">Count</button>"""
        val css = ".x:before { content: '</style>'; }"
        val js = """const value = "</SCRIPT>";"""
        val widget = checkNotNull(widget("""{"html":${JsonPrimitive(generated)},"css":${JsonPrimitive(css)},"js":${JsonPrimitive(js)}}"""))
        val document = widget.document("""Title" & <markup>""")
        assertEquals(1, Regex("<iframe\\b").findAll(document).count())
        assertTrue(document.contains("""title="Title&quot; &amp; &lt;markup&gt;" sandbox="allow-scripts""""))
        assertTrue(document.contains("&lt;button title=&quot;a&amp;b&quot;&gt;Count&lt;/button&gt;"))
        assertTrue(document.contains("&lt;\\/style&gt;"))
        assertTrue(document.contains("&lt;\\/script&gt;"))
        assertFalse(document.contains("<button"))
        assertFalse(document.contains("allow-same-origin"))
        assertFalse(document.contains("allow-popups"))
        assertEquals(2, Regex("connect-src 'none'").findAll(document).count())
        assertEquals(2, Regex("frame-src 'none'").findAll(document).count())
        assertEquals(2, Regex("media-src data: blob:").findAll(document).count())
    }

    @Test
    fun staticFallbackDeniesScriptsAndMediaInBothDocuments() {
        val widget = checkNotNull(widget("""{"html":"<p>Fixture</p>","js":"fixturePlayback()"}"""))
        val document = widget.document("Fixture", interactive = false)
        assertTrue(document.contains("sandbox=\"\""))
        assertTrue(document.contains("&lt;p&gt;Fixture&lt;/p&gt;"))
        assertFalse(document.contains("allow-scripts"))
        assertFalse(document.contains("fixturePlayback"))
        assertEquals(2, Regex("script-src 'none'").findAll(document).count())
        assertEquals(2, Regex("media-src 'none'").findAll(document).count())
        assertEquals(2, Regex("connect-src 'none'").findAll(document).count())
    }

    @Test
    fun thumbnailKeepsStaticMarkupAndStylesAndOmitsExecutableFields() {
        val widget = checkNotNull(widget(
            """{"html":"<p>Fixture</p>","css":"p { font-weight: bold; }","js":"fixturePlayback()"}""",
        ))
        val document = widget.thumbnailDocument()
        assertTrue(document.contains("<p>Fixture</p>"))
        assertTrue(document.contains("p { font-weight: bold; }"))
        assertTrue(document.contains("script-src 'none'"))
        assertTrue(document.contains("media-src 'none'"))
        assertTrue(document.contains("connect-src 'none'"))
        assertTrue(document.contains("frame-src 'none'"))
        assertFalse(document.contains("fixturePlayback"))
    }

    @Test
    fun onlyTheExactMainDocumentHasAnInterceptedResponse() {
        val url = ScoutSandboxWidget.pageUrl
        assertTrue(ScoutSandboxWidget.permitsDocument("GET", url, mainFrame = true))
        assertFalse(ScoutSandboxWidget.permitsDocument("GET", url, mainFrame = false))
        assertFalse(ScoutSandboxWidget.permitsDocument("POST", url, mainFrame = true))
        assertFalse(ScoutSandboxWidget.permitsDocument("GET", "$url?variant=1", mainFrame = true))
        assertFalse(ScoutSandboxWidget.permitsDocument("GET", "https://example.invalid/preview.html", mainFrame = true))
    }

    private fun widget(json: String): ScoutSandboxWidget? =
        ScoutSandboxWidget.fromEnvelope(Json.parseToJsonElement(json).jsonObject)
}
