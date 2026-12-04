package ai.resonantconstructs.codexify.scout.conversation

import kotlinx.serialization.SerializationException
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import okio.ByteString.Companion.decodeBase64

internal sealed interface ScoutGenerativeArtifact
internal data class ScoutGenerativeTable(val title: String, val columns: List<String>, val rows: List<List<String>>) :
    ScoutGenerativeArtifact

internal data class ScoutGenerativePresentation(val text: String, val artifacts: List<ScoutGenerativeArtifact>)

internal object ScoutGenerativeUi {
    private const val MAX_WIRE_LENGTH = 2_400_000
    private const val MAX_JSON_BYTES = 1_600_000
    private const val MAX_PROPS_LENGTH = 20_000
    private const val MAX_ARTIFACTS = 16
    private val opening = Regex("""<!--[\s\p{Z}\u0085\u001c-\u001f]*cfy-ui:""", RegexOption.IGNORE_CASE)
    private val blankLines = Regex("\n{3,}")
    private val jsonNumber = Regex("""-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?""")

    fun presentation(source: String, assistant: Boolean): ScoutGenerativePresentation {
        var marker = opening.find(source) ?: return ScoutGenerativePresentation(source, emptyList())
        val display = StringBuilder()
        val artifacts = mutableListOf<ScoutGenerativeArtifact>()
        var from = 0
        var terminatorsRemain = true
        var markerIndex = 0
        while (true) {
            display.append(source, from, marker.range.first)
            val payloadStart = marker.range.last + 1
            val terminator = if (terminatorsRemain) source.indexOf("-->", payloadStart) else -1
            if (terminator < 0) {
                terminatorsRemain = false
                from = source.indexOf('\n', payloadStart).takeIf { it >= 0 } ?: source.length
            } else {
                if (assistant && artifacts.size < MAX_ARTIFACTS && terminator - payloadStart <= MAX_WIRE_LENGTH) {
                    decodeArtifact(source.substring(payloadStart, terminator).trim(), markerIndex)?.let(artifacts::add)
                }
                markerIndex++
                from = terminator + 3
            }
            marker = opening.find(source, from) ?: break
        }
        display.append(source, from, source.length)
        return ScoutGenerativePresentation(blankLines.replace(display, "\n\n").trim(), artifacts)
    }

    private fun decodeArtifact(payload: String, markerIndex: Int): ScoutGenerativeArtifact? {
        val bytes = if ('%' in payload) decodePercent(payload) else decodeBase64Url(payload)
        if (bytes == null || bytes.size > MAX_JSON_BYTES) return null
        val text = try {
            bytes.decodeToString(throwOnInvalidSequence = true)
        } catch (_: CharacterCodingException) {
            return null
        }
        if (!withinNestingLimit(text)) return null
        val envelope = try {
            Json.parseToJsonElement(text) as? JsonObject
        } catch (_: SerializationException) {
            null
        } ?: return null
        if (!envelope.hasJsonValues()) return null
        val version = envelope["version"] as? JsonPrimitive ?: return null
        if (version.isString || version.content.toDoubleOrNull() != 1.0) return null
        if ("layout" in envelope && envelope["layout"].asText() !in listOf("compact", "wide")) return null
        when (envelope["kind"].asText()) {
            "sandbox" -> return ScoutSandboxWidget.fromEnvelope(envelope, markerIndex)
            "native" -> Unit
            else -> return null
        }
        val props = envelope["props"] as? JsonObject ?: return null
        if (props.toString().length > MAX_PROPS_LENGTH) return null
        return when (envelope["component"].asText()?.trim()) {
            "table.rows" -> table(props)
            "openui.program" -> openUi(props)
            else -> null
        }
    }

    private fun openUi(props: JsonObject): ScoutOpenUiProgram? {
        if (props.size != 2) return null
        val version = props["libraryVersion"] as? JsonPrimitive ?: return null
        if (version.isString) return null
        val number = when (version.content.toDoubleOrNull()) {
            1.0 -> 1
            2.0 -> 2
            else -> return null
        }
        return ScoutOpenUiProgram.decode(props["program"].asText() ?: return null, number)
    }

    private fun table(props: JsonObject): ScoutGenerativeTable {
        val columns = (props["columns"] as? JsonArray).orEmpty().take(8).mapNotNull { entry ->
            val key = entry.asText() ?: (entry as? JsonObject)?.get("key").asText()
            key?.clip(60)?.takeIf(String::isNotEmpty)
        }
        val rows = (props["rows"] as? JsonArray).orEmpty().take(50).mapNotNull { entry ->
            val row = entry as? JsonObject ?: return@mapNotNull null
            columns.map { column ->
                val cell = row[column] as? JsonPrimitive
                when {
                    cell == null -> ""
                    cell.isString -> cell.content.clip(200)
                    cell.content in listOf("true", "false") || cell.content.toDoubleOrNull()?.isFinite() == true ->
                        cell.content.clip(200)
                    else -> ""
                }
            }
        }
        return ScoutGenerativeTable(props["title"].asText().orEmpty().clip(200), columns, rows)
    }

    private fun decodeBase64Url(payload: String): ByteArray? {
        val body = payload.trimEnd('=')
        if (body.isEmpty() || payload.length - body.length > 2 ||
            body.any { it !in 'a'..'z' && it !in 'A'..'Z' && it !in '0'..'9' && it != '-' && it != '_' }
        ) return null
        if (body.length % 4 == 1 || (payload.length != body.length && payload.length % 4 != 0)) return null
        return payload.decodeBase64()?.toByteArray()
    }

    private fun decodePercent(payload: String): ByteArray? {
        val bytes = payload.encodeToByteArray()
        var read = 0
        var write = 0
        while (read < bytes.size) {
            val byte = bytes[read++]
            bytes[write++] = if (byte == '%'.code.toByte()) {
                if (read + 1 >= bytes.size) return null
                val high = bytes[read++].toInt().toChar().digitToIntOrNull(16) ?: return null
                val low = bytes[read++].toInt().toChar().digitToIntOrNull(16) ?: return null
                (high * 16 + low).toByte()
            } else byte
            if (write > MAX_JSON_BYTES) return null
        }
        return bytes.copyOf(write)
    }

    private fun withinNestingLimit(text: String): Boolean {
        var depth = 0
        var inString = false
        var escaped = false
        for (char in text) {
            when {
                escaped -> escaped = false
                inString && char == '\\' -> escaped = true
                char == '"' -> inString = !inString
                !inString && (char == '{' || char == '[') -> if (++depth > 64) return false
                !inString && (char == '}' || char == ']') -> if (--depth < 0) return false
            }
        }
        return depth == 0 && !inString
    }

    // JsonElement accepts bare literals while retaining whether they were quoted.
    private fun JsonElement.hasJsonValues(): Boolean = when (this) {
        is JsonObject -> values.all { it.hasJsonValues() }
        is JsonArray -> all { it.hasJsonValues() }
        is JsonPrimitive -> isString || content in listOf("null", "true", "false") || jsonNumber.matches(content)
    }

    private fun JsonElement?.asText(): String? = (this as? JsonPrimitive)?.takeIf { it.isString }?.content

    private fun String.clip(limit: Int): String = if (length <= limit) this else {
        take(if (this[limit - 1].isHighSurrogate()) limit - 1 else limit)
    }
}
