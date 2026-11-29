package ai.resonantconstructs.codexify.scout.conversation

import java.net.URLEncoder
import java.nio.file.Paths
import java.util.Base64
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class ScoutGenerativeTablesTest {
    @Test
    fun bothWireEncodingsProduceTheSameNativeTable() {
        val expected = ScoutGenerativeTable("Café + 🐦", listOf("Name", "Ready"), listOf(listOf("Scout", "true")))
        for (percent in listOf(true, false)) {
            val marker = marker(envelope(title = "Café + 🐦"), percent)
            val rendered = ScoutGenerativeUi.presentation("Before\n$marker\nAfter", assistant = true)
            assertEquals("Before\n\nAfter", rendered.text)
            assertEquals(listOf(expected), rendered.artifacts)
        }
    }

    @Test
    fun malformedUnsupportedAndIncompleteMarkersAreRemovedFromVisibleProse() {
        val corpusPath = Paths.get("../../../docs/architecture/generative-ui-marker-corpus.json").toFile()
        val corpus = Json.parseToJsonElement(corpusPath.readText()).jsonObject.getValue("cases").jsonArray
        assertTrue(corpus.size > 10)
        for (case in corpus) {
            val fixture = case.jsonObject.getValue("marker").jsonPrimitive.content
            val rendered = ScoutGenerativeUi.presentation("Before\n$fixture\nAfter", assistant = true)
            assertEquals(case.jsonObject.getValue("label").jsonPrimitive.content, "Before\n\nAfter", rendered.text)
            assertTrue(rendered.artifacts.none { it is ScoutGenerativeTable })
            if (case.jsonObject.getValue("parses").jsonPrimitive.content == "false") {
                assertTrue(rendered.artifacts.isEmpty())
            }
        }
        for (fixture in listOf("<!-- cfy-ui:%FF -->", "<!-- cfy-ui:%zz -->", "<!-- cfy-ui:SGVsbG8===")) {
            val rendered = ScoutGenerativeUi.presentation("Before\n$fixture\nAfter", assistant = true)
            assertEquals("Before\n\nAfter", rendered.text)
            assertTrue(rendered.artifacts.isEmpty())
        }
    }

    @Test
    fun onlySupportedAssistantEnvelopesProduceTablesAndPlainProseIsPreserved() {
        val fixture = marker(envelope())
        assertEquals(ScoutGenerativePresentation("Before", emptyList()),
            ScoutGenerativeUi.presentation("Before\n$fixture", assistant = false))
        val plain = "  leading\n\n\ntrailing   "
        assertEquals(ScoutGenerativePresentation(plain, emptyList()), ScoutGenerativeUi.presentation(plain, assistant = false))
        for (invalid in listOf(
            envelope().replace("\"version\":1", "\"version\":\"1\""),
            envelope().replace("\"version\":1", "\"version\":true"),
            envelope().replace("\"version\":1", "\"version\":2"),
            envelope().replace("\"wide\"", "null"),
            envelope().replace("\"wide\"", "\"fullscreen\""),
            envelope().replace("\"native\"", "\"sandbox\""),
            envelope().replace("\"table.rows\"", "\"openui.program\""),
            envelope().replace("true", "unquoted"),
            envelope().replace("true", "001"),
        )) {
            assertEquals(ScoutGenerativePresentation("Before", emptyList()),
                ScoutGenerativeUi.presentation("Before\n${marker(invalid)}", assistant = true))
        }
    }

    @Test
    fun artifactsTableShapeAndUnicodeClippingAreBounded() {
        val title = "x".repeat(199) + "🐦"
        val columns = listOf("Name", "Ready") + (2..8).map { "column$it" }
        val encodedColumns = columns.joinToString(",") { "\"$it\"" }
        val row = """{"Name":"${"y".repeat(201)}","Ready":42}"""
        val props = """{"title":"$title","columns":[$encodedColumns],"rows":[${List(51) { row }.joinToString(",")}]}"""
        val fixture = marker("""{"version":1,"kind":"native","component":"table.rows","props":$props}""")
        val rendered = ScoutGenerativeUi.presentation(List(17) { fixture }.joinToString("\n"), assistant = true)
        assertEquals("", rendered.text)
        assertEquals(16, rendered.artifacts.size)
        val table = rendered.artifacts.first() as ScoutGenerativeTable
        assertEquals("x".repeat(199), table.title)
        assertEquals(columns.take(8), table.columns)
        assertEquals(50, table.rows.size)
        assertEquals(listOf("y".repeat(200), "42") + List(6) { "" }, table.rows.first())
    }

    @Test
    fun oversizedAndDeepPayloadsAreDiscarded() {
        val tooLarge = marker(envelope(title = "x".repeat(20_001)))
        val deep = marker(envelope().replace("true", "[".repeat(65) + "0" + "]".repeat(65)))
        val tooLong = "<!-- cfy-ui:" + "X".repeat(2_400_001) + " -->"
        for (fixture in listOf(tooLarge, deep, tooLong)) {
            assertEquals(ScoutGenerativePresentation("Before\n\nAfter", emptyList()),
                ScoutGenerativeUi.presentation("Before\n$fixture\nAfter", assistant = true))
        }
    }

    private fun envelope(title: String = "Title") =
        """{"version":1,"kind":"native","component":"table.rows","layout":"wide","props":{"title":"$title","columns":[{"key":"Name"},"Ready"],"rows":[{"Name":"Scout","Ready":true}]}}"""

    private fun marker(json: String, percent: Boolean = false): String {
        val wire = if (percent) {
            URLEncoder.encode(json, Charsets.UTF_8.name()).replace("+", "%20")
        } else {
            Base64.getUrlEncoder().withoutPadding().encodeToString(json.encodeToByteArray())
        }
        return "<!-- cfy-ui:$wire -->"
    }
}
