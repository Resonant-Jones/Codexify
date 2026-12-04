package ai.resonantconstructs.codexify.scout.conversation

import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.LinkAnnotation
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.TextLinkStyles
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextDecoration
import androidx.compose.ui.text.withLink
import androidx.compose.ui.text.withStyle
import java.net.URI
import java.net.URISyntaxException
import org.commonmark.ext.gfm.tables.TableBlock
import org.commonmark.ext.gfm.tables.TableCell
import org.commonmark.ext.gfm.tables.TablesExtension
import org.commonmark.node.*
import org.commonmark.parser.Parser

internal sealed interface ScoutTranscriptBlock {
    data class Prose(val text: AnnotatedString, val heading: Int?, val quoted: Boolean, val marker: String?, val depth: Int) :
        ScoutTranscriptBlock
    data class Code(val source: String, val language: String?) : ScoutTranscriptBlock
    data class Table(val rows: List<List<AnnotatedString>>) : ScoutTranscriptBlock
    object Divider : ScoutTranscriptBlock
}

internal object ScoutTranscriptFormat {
    const val MAX_BYTES = 64 * 1024
    private val parser = Parser.builder().extensions(listOf(TablesExtension.create())).build()
    private val arrows = mapOf("leftrightarrow" to "↔", "rightarrow" to "→", "leftarrow" to "←", "to" to "→")
    private val mathArrow = Regex("""\$\s*\\(leftrightarrow|rightarrow|leftarrow|to)\s*\$""")
    private val inlineArrow = Regex("""\\(leftrightarrow|rightarrow|leftarrow|to)\b""")
    private val legacyBytes = (128..159).associateBy { byteArrayOf(it.toByte()).toString(charset("windows-1252")).single() }

    fun markdown(source: String): List<ScoutTranscriptBlock>? {
        if (source.length > MAX_BYTES || source.encodeToByteArray().size > MAX_BYTES) return null
        return try {
            val blocks = mutableListOf<ScoutTranscriptBlock>()
            parser.parse(source).children().forEach { block(it, blocks, depth = 0, quoted = false, marker = null) }
            blocks.takeIf { it.isNotEmpty() }
        } catch (_: IllegalArgumentException) {
            null
        }
    }

    private fun block(node: Node, output: MutableList<ScoutTranscriptBlock>, depth: Int, quoted: Boolean, marker: String?) {
        require(depth <= 24 && output.size < 1000)
        when (node) {
            is Heading -> output += ScoutTranscriptBlock.Prose(inlines(node), node.level, quoted, marker, depth)
            is Paragraph -> output += ScoutTranscriptBlock.Prose(inlines(node), null, quoted, marker, depth)
            is HtmlBlock -> output += ScoutTranscriptBlock.Prose(AnnotatedString(node.literal), null, quoted, marker, depth)
            is FencedCodeBlock -> output += ScoutTranscriptBlock.Code(node.literal, node.info?.substringBefore(' ')?.takeIf { it.isNotBlank() })
            is IndentedCodeBlock -> output += ScoutTranscriptBlock.Code(node.literal, null)
            is ThematicBreak -> output += ScoutTranscriptBlock.Divider
            is BlockQuote -> node.children().forEach { block(it, output, depth + 1, quoted = true, marker) }
            is TableBlock -> {
                val rows = node.children().flatMap { it.children() }.map { row ->
                    row.children().filterIsInstance<TableCell>().map(::inlines).toList()
                }.toList()
                require(rows.size <= 200 && rows.all { it.size <= 16 } && rows.sumOf { it.size } <= 200)
                output += ScoutTranscriptBlock.Table(rows)
            }
            is ListBlock -> {
                val start = (node as? OrderedList)?.startNumber
                node.children().forEachIndexed { index, item ->
                    val label = if (start == null) "•" else "${start.toLong() + index}."
                    item.children().forEachIndexed { childIndex, child ->
                        block(child, output, depth + 1, quoted, label.takeIf { childIndex == 0 })
                    }
                }
            }
            else -> node.children().forEach { block(it, output, depth + 1, quoted, marker) }
        }
    }

    private fun inlines(node: Node) = buildAnnotatedString { node.children().forEach { inline(it, 0) } }

    private fun AnnotatedString.Builder.inline(node: Node, depth: Int) {
        require(depth <= 32)
        fun children() { node.children().forEach { inline(it, depth + 1) } }
        when (node) {
            is Text -> append(arrows(node.literal))
            is SoftLineBreak -> append(' ')
            is HardLineBreak -> append('\n')
            is Code -> withStyle(SpanStyle(fontFamily = FontFamily.Monospace)) { append(node.literal) }
            is StrongEmphasis -> withStyle(SpanStyle(fontWeight = FontWeight.Bold)) { children() }
            is Emphasis -> withStyle(SpanStyle(fontStyle = FontStyle.Italic)) { children() }
            is HtmlInline -> append(node.literal)
            is Link -> {
                val url = safeLink(node.destination)
                if (url == null) children() else withLink(LinkAnnotation.Url(url,
                    TextLinkStyles(style = SpanStyle(textDecoration = TextDecoration.Underline)))) { children() }
            }
            // Image alt text is a local projection. Its destination never becomes a request.
            else -> children()
        }
    }

    private fun arrows(text: String) = inlineArrow.replace(mathArrow.replace(text) { arrows.getValue(it.groupValues[1]) }) {
        arrows.getValue(it.groupValues[1])
    }

    private fun safeLink(value: String): String? {
        val uri = try { URI(value) } catch (_: URISyntaxException) { return null }
        val valid = when (uri.scheme?.lowercase()) {
            "https", "http" -> uri.host != null && uri.rawUserInfo == null
            "mailto" -> uri.isOpaque && uri.rawSchemeSpecificPart.isNotBlank()
            else -> false
        }
        return if (valid) uri.toASCIIString() else null
    }

    fun repairPreview(source: String): String? {
        if (source.length > MAX_BYTES || source.encodeToByteArray().size > MAX_BYTES) return null
        val output = StringBuilder()
        var index = 0
        while (index < source.length) {
            val width = when (source[index].code) {
                in 0xC2..0xDF -> 2
                in 0xE0..0xEF -> 3
                in 0xF0..0xF4 -> 4
                else -> 0
            }
            val candidate = if (width > 0 && index + width <= source.length) decodeLegacy(source, index, width) else null
            if (candidate != null) {
                output.append(candidate)
                index += width
            } else output.append(source[index++])
        }
        return output.toString().takeUnless { it == source }
    }

    private fun decodeLegacy(source: String, index: Int, width: Int): String? {
        val bytes = ByteArray(width)
        for (i in bytes.indices) {
            val char = source[index + i]
            val byte = if (char.code <= 255) char.code else legacyBytes[char] ?: return null
            bytes[i] = byte.toByte()
        }
        return try {
            bytes.decodeToString(throwOnInvalidSequence = true).takeUnless { it.any(Char::isISOControl) }
        } catch (_: java.nio.charset.CharacterCodingException) { null }
    }

    private fun Node.children() = generateSequence(firstChild) { it.next }
}
