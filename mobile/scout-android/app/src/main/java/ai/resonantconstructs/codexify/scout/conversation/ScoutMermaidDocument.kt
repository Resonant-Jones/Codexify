package ai.resonantconstructs.codexify.scout.conversation

import java.io.ByteArrayOutputStream
import java.io.IOException
import java.io.InputStream
import java.security.MessageDigest
import java.util.zip.Inflater
import java.util.zip.InflaterInputStream
import kotlinx.serialization.json.JsonPrimitive

internal enum class ScoutMermaidResource(val path: String, val mime: String) {
    Document("/index.html", "text/html"),
    Engine("/engine.js", "text/javascript"),
    Renderer("/render.js", "text/javascript"),
}

internal object ScoutMermaidDocument {
    private const val ORIGIN = "https://scout-diagram.invalid"
    private const val MAX_SOURCE_BYTES = 16 * 1024
    private const val MAX_ENGINE_BYTES = 6 * 1024 * 1024
    private const val ENGINE_HASH = "336df803d87a38b70a01e736e666c8f7601d2ce42f5e47c8fafe5d721074b9a3"
    val pageURL = ORIGIN + ScoutMermaidResource.Document.path

    fun canPreview(source: String): Boolean =
        source.isNotBlank() && source.length <= MAX_SOURCE_BYTES && source.encodeToByteArray().size <= MAX_SOURCE_BYTES

    fun resource(method: String, url: String): ScoutMermaidResource? =
        ScoutMermaidResource.values().firstOrNull { method == "GET" && url == ORIGIN + it.path }

    fun html(source: String): String {
        require(canPreview(source))
        val payload = JsonPrimitive(source).toString().replace("<", "\\u003c")
        return """
            <!doctype html><html lang="en"><head><meta charset="utf-8">
            <meta name="viewport" content="width=device-width,initial-scale=1">
            <meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; form-action 'none'; base-uri 'none'; frame-src 'none'; worker-src 'none'">
            <style>
              :root { color-scheme: dark; } body { margin: 16px; font-family: sans-serif; }
              svg { display: block; max-width: 100%; height: auto; }
            </style></head>
            <body><main id="diagram"></main>
            <script id="source" type="application/json">$payload</script>
            <script src="/engine.js"></script><script src="/render.js"></script>
            </body></html>
        """.trimIndent()
    }

    val renderer = """
        (async () => {
          try {
            mermaid.initialize({
              startOnLoad: false, securityLevel: 'strict', htmlLabels: false,
              maxTextSize: 16384, maxEdges: 150, suppressErrorRendering: true, theme: 'dark',
              secure: ['secure', 'securityLevel', 'startOnLoad', 'maxTextSize', 'maxEdges',
                       'suppressErrorRendering', 'htmlLabels', 'theme', 'themeCSS']
            });
            const source = JSON.parse(document.getElementById('source').textContent);
            const diagram = await mermaid.render('scout-diagram', source);
            const template = document.createElement('template');
            template.innerHTML = diagram.svg;
            const svg = template.content.querySelector('svg');
            if (!svg) throw new Error();
            for (const anchor of svg.querySelectorAll('a')) {
              anchor.replaceWith(...anchor.childNodes);
            }
            svg.querySelectorAll('script, foreignObject').forEach(node => node.remove());
            document.getElementById('diagram').replaceChildren(svg);
            document.title = 'scout-ready';
          } catch (_) {
            document.title = 'scout-failed';
          }
        })();
    """.trimIndent()

    fun inflateVerified(stream: InputStream): ByteArray? {
        val inflater = Inflater(true)
        return try {
            InflaterInputStream(stream, inflater).use { input ->
                val output = ByteArrayOutputStream()
                val buffer = ByteArray(8192)
                while (true) {
                    val count = input.read(buffer)
                    if (count < 0) break
                    if (output.size() + count > MAX_ENGINE_BYTES) return null
                    output.write(buffer, 0, count)
                }
                val bytes = output.toByteArray()
                val hash = MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) }
                bytes.takeIf { hash == ENGINE_HASH }
            }
        } catch (_: IOException) {
            null
        } finally {
            inflater.end()
        }
    }
}
