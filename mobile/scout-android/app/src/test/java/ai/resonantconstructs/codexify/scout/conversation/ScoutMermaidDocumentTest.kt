package ai.resonantconstructs.codexify.scout.conversation

import java.nio.file.Paths
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.*
import org.junit.Test

class ScoutMermaidDocumentTest {
    @Test fun sourceStaysInsideTheDataBlock() {
        val source = "flowchart LR\nA[\"</script><img src=x>\"]"
        val html = ScoutMermaidDocument.html(source)
        val payload = html.substringAfter("type=\"application/json\">").substringBefore("</script>")
        assertFalse(payload.contains('<'))
        assertEquals(source, Json.parseToJsonElement(payload).jsonPrimitive.content)
        assertTrue(html.contains("default-src 'none'"))
        assertTrue(html.contains("script-src 'self'"))
        assertTrue(ScoutMermaidDocument.renderer.contains("securityLevel: 'strict'"))
    }

    @Test fun exactMethodsHostPathsAndInputLimitsAreRequired() {
        val url = ScoutMermaidDocument.pageURL
        assertSame(ScoutMermaidResource.Document, ScoutMermaidDocument.resource("GET", url))
        assertNull(ScoutMermaidDocument.resource("POST", url))
        assertNull(ScoutMermaidDocument.resource("GET", "$url?x=1"))
        assertNull(ScoutMermaidDocument.resource("GET", url.replace("https:", "http:")))
        assertNull(ScoutMermaidDocument.resource("GET", "https://example.com/engine.js"))
        assertFalse(ScoutMermaidDocument.canPreview("€".repeat(6000)))
        assertFalse(ScoutMermaidDocument.canPreview("  "))
    }

    @Test fun packagedSourceEngineMatchesTheFrozenDigest() {
        val input = Paths.get("../../scout-ios/Scout/Resources/ScoutMermaid.zlib").toFile()
        assertTrue(input.isFile)
        assertEquals(5_537_838, input.inputStream().use(ScoutMermaidDocument::inflateVerified)?.size)
        assertNull(ScoutMermaidDocument.inflateVerified("invalid".byteInputStream()))
    }
}
