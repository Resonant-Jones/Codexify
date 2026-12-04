package ai.resonantconstructs.codexify.scout.conversation

import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive

internal class ScoutSandboxWidget private constructor(
    val title: String,
    private val html: String,
    private val css: String,
    private val javascript: String,
    val height: Double,
    val markerIndex: Int?,
) : ScoutGenerativeArtifact {
    fun document(label: String, interactive: Boolean = true): String {
        val metadata = securityMetadata(interactive)
        val sandbox = if (interactive) "allow-scripts" else ""
        val generated = artifactDocument(metadata, interactive)
        return """
            <!doctype html><html lang="en"><head><meta charset="utf-8">
            <meta name="viewport" content="width=device-width, initial-scale=1">
            $metadata
            <style>html,body { width:100%; height:100%; margin:0; overflow:hidden; }
            iframe { display:block; width:100%; height:100%; border:0; }</style>
            </head><body>
            <iframe title="${label.escapeAttribute()}" sandbox="$sandbox" referrerpolicy="no-referrer"
              srcdoc="${generated.escapeAttribute()}"></iframe>
            </body></html>
        """.trimIndent()
    }

    fun thumbnailDocument(): String = artifactDocument(securityMetadata(interactive = false), interactive = false)

    private fun artifactDocument(metadata: String, interactive: Boolean): String {
        val script = if (interactive) {
            val escaped = javascript.replace("</script", "<\\/script", ignoreCase = true)
            "<script>$escaped</script>"
        } else ""
        return """
            <!doctype html><html lang="en"><head><meta charset="utf-8">
            <meta name="viewport" content="width=device-width, initial-scale=1">
            $metadata
            <style>
            :root { color-scheme: light dark; }
            * { box-sizing: border-box; }
            body { padding: .75rem; margin: 0; color: CanvasText; background: Canvas;
                   font: 1rem/1.45 system-ui; overflow-wrap: anywhere; }
            button, input, textarea, select { font: inherit; }
            </style>
            <style>${css.replace("</style", "<\\/style", ignoreCase = true)}</style>
            </head><body>
            ${if (interactive) BOOTSTRAP else ""}
            $html
            $script
            </body></html>
        """.trimIndent()
    }

    private fun securityMetadata(interactive: Boolean): String {
        val script = if (interactive) "'unsafe-inline'" else "'none'"
        val media = if (interactive) "data: blob:" else "'none'"
        val policy = "default-src 'none'; script-src $script; style-src 'unsafe-inline'; " +
            "img-src data: blob:; media-src $media; connect-src 'none'; frame-src 'none'; worker-src 'none'; " +
            "form-action 'none'; base-uri 'none'; object-src 'none'"
        return """
            <meta http-equiv="Content-Security-Policy" content="$policy">
            <meta http-equiv="X-DNS-Prefetch-Control" content="off">
            <meta name="referrer" content="no-referrer">
        """.trimIndent()
    }

    private fun String.escapeAttribute(): String =
        replace("&", "&amp;").replace("\"", "&quot;").replace("<", "&lt;").replace(">", "&gt;")

    companion object {
        val pageUrl = "https://scout-widget.invalid/preview.html"
        private val BOOTSTRAP = """
            <script>
            Object.defineProperty(window, 'cfyUI', {
              value: Object.freeze({resize() {}, resizeTo() {}})
            });
            </script>
        """.trimIndent()

        fun permitsDocument(method: String, url: String, mainFrame: Boolean): Boolean =
            mainFrame && method == "GET" && url == pageUrl

        fun fromEnvelope(envelope: JsonObject, markerIndex: Int? = null): ScoutSandboxWidget? {
            val html = envelope.text("html")?.takeUnless(String::isBlank) ?: return null
            val css = envelope.text("css").orEmpty()
            val javascript = envelope.text("js").orEmpty()
            val title = envelope.text("title").orEmpty().trim()
            if (html.length > 120_000 || css.length > 60_000 || javascript.length > 80_000 || title.length > 200) return null
            val size = envelope["initialHeight"] as? JsonPrimitive
            val numeric = size?.content?.trim()?.toDoubleOrNull()?.takeIf { it.isFinite() }
            if (size?.isString == true && numeric == null) return null
            val height = if (size?.isString == false && numeric != null) numeric.coerceIn(144.0, 400.0) else 220.0
            return ScoutSandboxWidget(title, html, css, javascript, height, markerIndex)
        }

        private fun JsonObject.text(key: String): String? =
            (get(key) as? JsonPrimitive)?.takeIf { it.isString }?.content
    }
}
