package ai.resonantconstructs.codexify.scout.conversation

import androidx.compose.ui.text.LinkAnnotation
import org.junit.Assert.*
import org.junit.Test

class ScoutTranscriptFormatTest {
    @Test fun canonicalMarkdownBlocksKeepCodeLiteralAndArrowProjection() {
        val ticks = "`".repeat(3)
        val source = "# Heading\n\n> a \\to b\n\n4. **First**\n5. Second\n\n" +
            ticks + "kotlin\n\\to\n" + ticks + "\n\n---\n\n| A | B |\n| --- | --- |\n| 1 | 2 |"
        val blocks = ScoutTranscriptFormat.markdown(source)!!
        val prose = blocks.filterIsInstance<ScoutTranscriptBlock.Prose>()
        assertEquals(1, prose.first().heading)
        assertTrue(prose[1].quoted)
        assertEquals("a → b", prose[1].text.text)
        assertEquals(listOf("4.", "5."), prose.mapNotNull { it.marker })
        assertEquals("\\to\n", blocks.filterIsInstance<ScoutTranscriptBlock.Code>().single().source)
        assertTrue(blocks.contains(ScoutTranscriptBlock.Divider))
        assertEquals(listOf(listOf("A", "B"), listOf("1", "2")),
            blocks.filterIsInstance<ScoutTranscriptBlock.Table>().single().rows.map { row -> row.map { it.text } })
    }

    @Test fun renderingKeepsHtmlInertAndNeverTurnsImagesOrUnsafeLinksIntoRequests() {
        val source = "[safe](https://example.com) [bad](javascript:alert) [embedded](https://x@example.com) " +
            "![image description](https://example.com/resource) <b>HTML</b>"
        val text = (ScoutTranscriptFormat.markdown(source)!!.single() as ScoutTranscriptBlock.Prose).text
        assertTrue(text.text.contains("image description"))
        assertTrue(text.text.contains("<b>HTML</b>"))
        val links = text.getLinkAnnotations(0, text.length).map { (it.item as LinkAnnotation.Url).url }
        assertEquals(listOf("https://example.com"), links)
    }

    @Test fun oversizedInputAndOversizedTablesFallBackToSource() {
        assertNull(ScoutTranscriptFormat.markdown("€".repeat(25_000)))
        val table = "| A | B |\n| --- | --- |\n" + "| 1 | 2 |\n".repeat(100)
        assertNull(ScoutTranscriptFormat.markdown(table))
    }

    @Test fun encodingRepairProducesAnOptionalProjectionWithoutChangingSource() {
        val source = "cafÃ© and â€™"
        assertEquals("café and ’", ScoutTranscriptFormat.repairPreview(source))
        assertEquals("cafÃ© and â€™", source)
        assertNull(ScoutTranscriptFormat.repairPreview("Already UTF-8"))
    }
}
