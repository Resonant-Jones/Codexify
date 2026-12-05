package ai.resonantconstructs.codexify.scout.conversation

import kotlinx.serialization.SerializationException
import kotlinx.serialization.json.Json

internal data class ScoutOpenUiProgram(val horizontal: Boolean, val items: List<Item>) : ScoutGenerativeArtifact {
    enum class Size { SM, MD, LG }
    enum class Emphasis { NORMAL, STRONG, MUTED }
    enum class Tone { NEUTRAL, INFO, SUCCESS, WARNING, DANGER }

    sealed interface Item
    data class Card(val heading: String?, val children: List<Leaf>) : Item
    sealed interface Leaf : Item
    data class Text(val text: String, val size: Size, val emphasis: Emphasis) : Leaf
    data class Heading(val text: String, val level: Int) : Leaf
    data class Badge(val text: String, val tone: Tone) : Leaf
    data class Metric(val label: String, val value: String, val detail: String?) : Leaf
    data class Progress(val label: String, val value: Double, val maximum: Double, val status: String?) : Leaf
    data class Entries(val entries: List<String>, val ordered: Boolean) : Leaf

    companion object {
        fun decode(source: String, version: Int): ScoutOpenUiProgram? {
            val limit = when (version) {
                1 -> 2_048
                2 -> 4_096
                else -> return null
            }
            if (source.length > limit) return null
            return try {
                OpenUiAdmission(OpenUiParser(source).parse()).build(version)
            } catch (_: InvalidOpenUi) {
                null
            } catch (_: SerializationException) {
                null
            }
        }
    }
}

private class InvalidOpenUi : RuntimeException()
private fun invalid(): Nothing = throw InvalidOpenUi()

private sealed interface Value {
    data class Call(val name: String, val arguments: List<Value>) : Value
    data class Reference(val name: String) : Value
    data class Literal(val text: String) : Value
    data class Decimal(val number: Double) : Value
    data class Flag(val enabled: Boolean) : Value
    data class Array(val values: List<Value>) : Value
}

private class OpenUiParser(source: String) {
    private class Token(val text: String, val afterNewline: Boolean)
    private val tokens = tokenize(source)
    private var index = 0

    fun parse(): Map<String, Value.Call> {
        val statements = mutableMapOf<String, Value.Call>()
        while (index < tokens.size) {
            if (statements.size == 16 || (index != 0 && !tokens[index].afterNewline)) invalid()
            val name = take()
            if (!identifier.matches(name) || name in statements || name == "true" || name == "false" || !consume("=")) invalid()
            statements[name] = expression(0) as? Value.Call ?: invalid()
        }
        return statements
    }

    private fun expression(depth: Int): Value {
        if (depth > 8) invalid()
        val token = take()
        return when {
            token == "[" -> Value.Array(values("]", depth + 1))
            token == "true" -> Value.Flag(true)
            token == "false" -> Value.Flag(false)
            token.startsWith('"') -> Value.Literal(Json.decodeFromString<String>(token))
            identifier.matches(token) -> if (consume("(")) Value.Call(token, values(")", depth + 1)) else Value.Reference(token)
            else -> Value.Decimal(token.toDoubleOrNull()?.takeIf { it.isFinite() } ?: invalid())
        }
    }

    private fun values(close: String, depth: Int): List<Value> {
        if (consume(close)) return emptyList()
        val result = mutableListOf<Value>()
        do {
            if (result.size == 12) invalid()
            result += expression(depth)
            if (consume(close)) return result
        } while (consume(","))
        invalid()
    }

    private fun take(): String = tokens.getOrNull(index++)?.text ?: invalid()

    private fun consume(text: String): Boolean {
        if (tokens.getOrNull(index)?.text != text) return false
        index++
        return true
    }

    private companion object {
        val identifier = Regex("[A-Za-z_][A-Za-z0-9_]*")
        val decimal = Regex("""-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?""")
        val lineBreaks = "\n\r\u000B\u000C\u0085\u2028\u2029"

        fun tokenize(source: String): List<Token> {
            val tokens = mutableListOf<Token>()
            var index = 0
            var newline = false
            while (index < source.length) {
                val char = source[index]
                if (char.isWhitespace() || char == '\u0085') {
                    newline = newline || char in lineBreaks
                    index++
                    continue
                }
                val end = when {
                    char == '"' -> stringEnd(source, index + 1)
                    char in "=(),[]" -> index + 1
                    else -> (identifier.matchAt(source, index) ?: decimal.matchAt(source, index))?.range?.last?.plus(1)
                        ?: invalid()
                }
                tokens += Token(source.substring(index, end), newline)
                newline = false
                index = end
            }
            return tokens
        }

        private fun stringEnd(source: String, start: Int): Int {
            var index = start
            while (index < source.length) {
                when (source[index++]) {
                    '"' -> return index
                    '\\' -> index++
                    in '\u0000'..'\u001F' -> invalid()
                }
            }
            invalid()
        }
    }
}

private class OpenUiAdmission(private val statements: Map<String, Value.Call>) {
    private val used = mutableSetOf("root")
    private var nodes = 0

    fun build(version: Int): ScoutOpenUiProgram {
        val root = component(statements["root"] ?: invalid(), setOf("root"))
        if (version == 1) {
            if (root.name != "CodexifyMetric" || statements.size != 1) invalid()
            return ScoutOpenUiProgram(horizontal = false, items = listOf(leaf(root)))
        }
        if (root.name != "CodexifyStack") invalid()
        val horizontal = when (root.args.text(10)) {
            "horizontal" -> true
            "vertical" -> false
            else -> invalid()
        }
        val children = root.args.array()
        if (root.args.hasNext) root.args.flag()
        root.args.end()
        val items = children.map { child ->
            val call = component(child, root.path)
            if (call.name == "CodexifyCard") {
                val leaves = call.args.array()
                if (leaves.size > 8) invalid()
                val heading = call.args.optionalText(120)
                call.args.end()
                ScoutOpenUiProgram.Card(heading, leaves.map { leaf(component(it, call.path)) })
            } else {
                leaf(call)
            }
        }
        if (used.size != statements.size) invalid()
        return ScoutOpenUiProgram(horizontal, items)
    }

    private fun component(value: Value, path: Set<String>): Component {
        if (++nodes > 12) invalid()
        val resolved = when (value) {
            is Value.Reference -> {
                val name = value.name
                if (name in path) invalid()
                used += name
                Component(statements[name] ?: invalid(), path + name)
            }
            is Value.Call -> Component(value, path)
            else -> invalid()
        }
        return resolved
    }

    private fun leaf(call: Component): ScoutOpenUiProgram.Leaf {
        val args = call.args
        val result = when (call.name) {
            "CodexifyText" -> ScoutOpenUiProgram.Text(args.text(400), args.enum(ScoutOpenUiProgram.Size.MD),
                args.enum(ScoutOpenUiProgram.Emphasis.NORMAL))
            "CodexifyHeading" -> {
                val text = args.text(120)
                val level = (args.optionalText(1) ?: "2").toIntOrNull()?.takeIf { it in 2..4 } ?: invalid()
                ScoutOpenUiProgram.Heading(text, level)
            }
            "CodexifyBadge" -> ScoutOpenUiProgram.Badge(args.text(40), args.enum(ScoutOpenUiProgram.Tone.NEUTRAL))
            "CodexifyMetric" -> ScoutOpenUiProgram.Metric(args.text(100), args.text(40), args.optionalText(180))
            "CodexifyProgress" -> {
                val label = args.text(100)
                val value = args.number()
                val max = args.number()
                if (max <= 0 || value < 0 || value > max) invalid()
                ScoutOpenUiProgram.Progress(label, value, max, args.optionalText(80))
            }
            "CodexifyList" -> {
                val entries = args.array().map { (it as? Value.Literal)?.text?.takeIf { text -> text.length <= 160 } ?: invalid() }
                ScoutOpenUiProgram.Entries(entries, args.hasNext && args.flag())
            }
            else -> invalid()
        }
        args.end()
        return result
    }

    private class Component(call: Value.Call, val path: Set<String>) {
        val name = call.name
        val args = Arguments(call.arguments)
    }
}

private class Arguments(private val values: List<Value>) {
    private var index = 0
    val hasNext: Boolean get() = index < values.size

    fun text(limit: Int): String = (next() as? Value.Literal)?.text?.takeIf { it.length <= limit } ?: invalid()
    fun optionalText(limit: Int): String? = if (hasNext) text(limit) else null
    inline fun <reified T : Enum<T>> enum(fallback: T): T {
        if (!hasNext) return fallback
        val token = text(12)
        return enumValues<T>().firstOrNull { it.name.lowercase() == token } ?: invalid()
    }
    fun flag(): Boolean = (next() as? Value.Flag)?.enabled ?: invalid()
    fun number(): Double = (next() as? Value.Decimal)?.number ?: invalid()
    fun array(): List<Value> = (next() as? Value.Array)?.values ?: invalid()
    fun end() { if (hasNext) invalid() }
    private fun next(): Value = values.getOrNull(index++) ?: invalid()
}
