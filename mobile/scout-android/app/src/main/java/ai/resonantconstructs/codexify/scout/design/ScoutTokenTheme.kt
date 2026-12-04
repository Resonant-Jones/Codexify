package ai.resonantconstructs.codexify.scout.design

import ai.resonantconstructs.codexify.scout.design.generated.CodexifyDesignTokens as Tokens
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.ColorScheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.remember
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.colorspace.ColorSpaces
import androidx.compose.ui.graphics.lerp
import androidx.compose.ui.graphics.luminance
import androidx.compose.ui.graphics.toArgb
import androidx.compose.ui.unit.dp

internal fun Tokens.SRGBColor.asColor() = Color(
    red = (red / 255).toFloat(),
    green = (green / 255).toFloat(),
    blue = (blue / 255).toFloat(),
    alpha = alpha.toFloat(),
)

internal val scoutSpacing = Tokens.Semantic.shellGap.logicalUnits.dp
internal val scoutRadius = Tokens.Semantic.tileRadius.logicalUnits.dp

internal val scoutColors = darkColorScheme(
    background = Tokens.Semantic.panelBg.asColor(),
    surface = Tokens.Semantic.panelSheet.asColor(),
    surfaceVariant = lerp(Tokens.Semantic.panelBg.asColor(), Color.White, 0.075f),
    onSurface = Tokens.Semantic.text.asColor(),
    onSurfaceVariant = Tokens.Semantic.textSubtle.asColor(),
)

private val scoutLightColors = lightColorScheme(
    background = Color.White,
    surface = lerp(Color.White, scoutColors.background, 0.045f),
    surfaceVariant = lerp(Color.White, scoutColors.background, 0.10f),
    onBackground = scoutColors.background,
    onSurface = scoutColors.background,
    onSurfaceVariant = lerp(scoutColors.background, Color.White, 0.28f),
)

internal val LocalScoutAccent = staticCompositionLocalOf { Tokens.Semantic.accent.asColor() }

internal fun scoutAccentContent(accent: Color): Color {
    val canonical = Tokens.Semantic.textOnAccent.asColor()
    return if (scoutContrast(accent, canonical) >= 4.5f) canonical
        else if (scoutContrast(accent, Color.Black) >= scoutContrast(accent, Color.White)) Color.Black else Color.White
}

private fun scoutAccentColor(rgb: Int): Color {
    val safe = rgb.takeIf { it in 0..0xFFFFFF } ?: scoutDefaultAccent
    return Color(0xFF000000.toInt() or safe)
}

internal fun scoutColorsForAccent(rgb: Int, dark: Boolean = true): ColorScheme {
    val scheme = if (dark) scoutColors else scoutLightColors
    val source = scoutAccentColor(rgb)
    val extreme = if (dark) Color.White else Color.Black
    val backgrounds = listOf(scheme.background, scheme.surface, scheme.surfaceVariant)
    val tint = (0..20).asSequence().map { lerp(source, extreme, it / 20f) }
        .firstOrNull { candidate -> backgrounds.all { scoutContrast(candidate, it) >= 4.5f } } ?: extreme
    return scheme.copy(primary = tint, onPrimary = scoutAccentContent(tint), surfaceTint = tint)
}

internal fun scoutContrast(foreground: Color, background: Color): Float {
    val a = foreground.luminance()
    val b = background.luminance()
    return (maxOf(a, b) + 0.05f) / (minOf(a, b) + 0.05f)
}

internal fun scoutCanvasStops(accent: Color, dark: Boolean): Array<Pair<Float, Color>> {
    val baseColor = if (dark) Tokens.Semantic.panelBg.asColor() else Color.White
    val base = CanvasSrgb(baseColor.toArgb())
    val source = CanvasSrgb(accent.toArgb())
    val lightFloor = CanvasSrgb(0.60, 0.60, 0.60).luminance()
    val initialStep = if (dark) 52 else 68
    val edge = (initialStep downTo 1).asSequence()
        .map { step -> base.mix(source, step / 100.0) }
        .firstOrNull { candidate ->
            val luminance = candidate.luminance()
            if (dark) luminance <= 0.14 else luminance >= lightFloor
        } ?: base
    return arrayOf(
        0f to edge.asColor(),
        0.19f to base.mix(edge, 0.21).asColor(),
        0.35f to baseColor,
        1f to baseColor,
    )
}

// Keep the encoded sRGB channels unquantized until the stop colors are packed for Compose.
private data class CanvasSrgb(val red: Double, val green: Double, val blue: Double) {
    constructor(argb: Int) : this(
        ((argb shr 16) and 255) / 255.0,
        ((argb shr 8) and 255) / 255.0,
        (argb and 255) / 255.0,
    )

    fun mix(target: CanvasSrgb, fraction: Double) = CanvasSrgb(
        red + (target.red - red) * fraction,
        green + (target.green - green) * fraction,
        blue + (target.blue - blue) * fraction,
    )

    fun luminance(): Double {
        val linearize = ColorSpaces.Srgb.eotf
        return 0.2126 * linearize(red) + 0.7152 * linearize(green) + 0.0722 * linearize(blue)
    }

    fun asColor() = Color(red.toFloat(), green.toFloat(), blue.toFloat())
}

@Composable
internal fun ScoutTokenTheme(accent: Int = scoutDefaultAccent, content: @Composable () -> Unit) {
    val dark = isSystemInDarkTheme()
    CompositionLocalProvider(LocalScoutAccent provides remember(accent) { scoutAccentColor(accent) }) {
        MaterialTheme(colorScheme = remember(accent, dark) { scoutColorsForAccent(accent, dark) }, content = content)
    }
}
