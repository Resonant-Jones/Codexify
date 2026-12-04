package ai.resonantconstructs.codexify.scout.conversation

import java.util.Base64
import kotlinx.serialization.json.JsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class ScoutOpenUiTest {
    @Test
    fun canonicalV1AndV2ArtifactsPreserveTheirOrderWithTables() {
        val metric = openUiMarker("1", """root = CodexifyMetric("Tasks", "12", "Saved")""")
        val table = marker("""{"version":1,"kind":"native","component":"table.rows","props":{"columns":["Name"],"rows":[{"Name":"Scout"}]}}""")
        val program = """
            status = CodexifyBadge("Ready", "success")
            root = CodexifyStack("horizontal", [
                status,
                CodexifyCard([CodexifyHeading("Queue", "3"), CodexifyText("Working", "md", "muted"),
                    CodexifyProgress("Indexing", 3, 4, "Almost done"), CodexifyList(["First", "Second"], true)], "Local")
            ], true)
        """.trimIndent()
        val presentation = ScoutGenerativeUi.presentation(listOf("Summary", metric, table, openUiMarker("2", program)).joinToString("\n"), true)
        assertEquals("Summary", presentation.text)
        assertEquals(listOf(
            ScoutOpenUiProgram(false, listOf(ScoutOpenUiProgram.Metric("Tasks", "12", "Saved"))),
            ScoutGenerativeTable("", listOf("Name"), listOf(listOf("Scout"))),
            ScoutOpenUiProgram(true, listOf(
                ScoutOpenUiProgram.Badge("Ready", ScoutOpenUiProgram.Tone.SUCCESS),
                ScoutOpenUiProgram.Card("Local", listOf(
                    ScoutOpenUiProgram.Heading("Queue", 3),
                    ScoutOpenUiProgram.Text("Working", ScoutOpenUiProgram.Size.MD, ScoutOpenUiProgram.Emphasis.MUTED),
                    ScoutOpenUiProgram.Progress("Indexing", 3.0, 4.0, "Almost done"),
                    ScoutOpenUiProgram.Entries(listOf("First", "Second"), true),
                )),
            )),
        ), presentation.artifacts)
        assertTrue(ScoutGenerativeUi.presentation(metric, assistant = false).artifacts.isEmpty())
    }

    @Test
    fun unknownLibraryVersionsAndExtraPropertiesAreRejectedWithoutLeakingMarkers() {
        val root = """root = CodexifyStack("vertical", [])"""
        for (fixture in listOf(openUiMarker("true", root), openUiMarker("\"2\"", root),
            openUiMarker("3", root), openUiMarker("1", root), openUiMarker("2", root, extra = ""","action":"send" """)
        )) {
            assertEquals(ScoutGenerativePresentation("Before\n\nAfter", emptyList()),
                ScoutGenerativeUi.presentation("Before\n$fixture\nAfter", assistant = true))
        }
    }

    @Test
    fun programAdmissionRejectsUnknownSyntaxComponentsAndInvalidArguments() {
        val root = """root = CodexifyStack("vertical", [])"""
        for (program in listOf(
            root + "\n" + root,
            root + "\n" + """unused = CodexifyText("unused")""",
            root + """ unused = CodexifyText("missing newline")""",
            """root = CodexifyStack("diagonal", [])""",
            """root = CodexifyStack("vertical", [], "not boolean")""",
            """root = CodexifyStack("vertical", [missing])""",
            """root = CodexifyStack("vertical", [root])""",
            """card = CodexifyCard([card])""" + "\n" + """root = CodexifyStack("vertical", [card])""",
            stack("CodexifyCard([CodexifyCard([])])"),
            stack("""CodexifyWidget("https://invalid.example")"""),
            stack("""CodexifyText("x", "md", @Run("send"))"""),
            stack("""CodexifyText("bad\x")"""),
            stack("""CodexifyProgress("x", -1, 4)"""),
            stack("""CodexifyProgress("x", 5, 4)"""),
            stack("""CodexifyProgress("x", 0, 0)"""),
            stack("""CodexifyProgress("x", 1, 1e999)"""),
            stack("""CodexifyBadge("x", "unknown")"""),
            stack("""CodexifyList(["x", 2])"""),
            stack("""CodexifyMetric("x", "3", "d", "extra")"""),
            " ".repeat(4096) + root,
        )) {
            assertNull(program.take(100), ScoutOpenUiProgram.decode(program, version = 2))
        }
    }

    @Test
    fun enforcesResolvedNodesAndCardLimitsAndKeepsMarkupInert() {
        val badge = """CodexifyBadge("Ready")"""
        assertEquals(11, ScoutOpenUiProgram.decode(stack(List(11) { badge }.joinToString(",")), 2)?.items?.size)
        assertNull(ScoutOpenUiProgram.decode(stack(List(12) { badge }.joinToString(",")), 2))
        assertNull(ScoutOpenUiProgram.decode(stack("CodexifyCard([${List(9) { badge }.joinToString(",")}])"), 2))
        val markup = """<img src=x onerror="run()">"""
        val rendered = ScoutOpenUiProgram.decode(stack("CodexifyText(${JsonPrimitive(markup)})"), 2)
        assertEquals(listOf(ScoutOpenUiProgram.Text(markup, ScoutOpenUiProgram.Size.MD, ScoutOpenUiProgram.Emphasis.NORMAL)),
            rendered?.items)
    }

    private fun stack(children: String) = """root = CodexifyStack("vertical", [$children])"""

    private fun openUiMarker(version: String, program: String, extra: String = "") =
        marker("""{"version":1,"kind":"native","component":"openui.program","props":{"libraryVersion":$version,"program":${JsonPrimitive(program)}$extra}}""")

    private fun marker(payload: String) =
        "<!-- cfy-ui:${Base64.getUrlEncoder().withoutPadding().encodeToString(payload.encodeToByteArray())} -->"
}
