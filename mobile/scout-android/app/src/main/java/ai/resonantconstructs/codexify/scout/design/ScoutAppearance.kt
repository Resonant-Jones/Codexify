package ai.resonantconstructs.codexify.scout.design

import ai.resonantconstructs.codexify.scout.design.generated.CodexifyDesignTokens as Tokens
import android.content.Context
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.setValue
import java.util.Locale

internal val scoutDefaultAccent: Int = with(Tokens.Semantic.accent) {
    (red.toInt() shl 16) or (green.toInt() shl 8) or blue.toInt()
}

internal class ScoutAppearance(context: Context) {
    private val preferences = context.applicationContext.getSharedPreferences("scout-appearance", Context.MODE_PRIVATE)
    var accent by mutableIntStateOf(readAccent())
        private set

    fun changeAccent(rgb: Int) {
        if (rgb !in 0..0xFFFFFF || rgb == accent) return
        preferences.edit().putInt(KEY, rgb).apply()
        accent = rgb
    }

    private fun readAccent(): Int = try {
        preferences.getInt(KEY, scoutDefaultAccent).takeIf { it in 0..0xFFFFFF } ?: scoutDefaultAccent
    } catch (_: ClassCastException) {
        scoutDefaultAccent
    }

    private companion object { const val KEY = "accent-rgb" }
}

internal fun scoutAccentFromText(input: String): Int? {
    val digits = input.trim().removePrefix("#")
    if (digits.length != 6 || digits.any { it !in '0'..'9' && it !in 'A'..'F' && it !in 'a'..'f' }) return null
    return digits.toInt(16)
}

internal fun scoutAccentText(rgb: Int): String = String.format(Locale.ROOT, "#%06X", rgb)
