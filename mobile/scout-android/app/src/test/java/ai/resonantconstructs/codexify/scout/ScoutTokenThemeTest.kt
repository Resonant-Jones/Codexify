package ai.resonantconstructs.codexify.scout

import ai.resonantconstructs.codexify.scout.design.asColor
import ai.resonantconstructs.codexify.scout.design.scoutAccentFromText
import ai.resonantconstructs.codexify.scout.design.scoutAccentText
import ai.resonantconstructs.codexify.scout.design.scoutCanvasStops
import ai.resonantconstructs.codexify.scout.design.scoutColorsForAccent
import ai.resonantconstructs.codexify.scout.design.scoutContrast
import ai.resonantconstructs.codexify.scout.design.scoutDefaultAccent
import ai.resonantconstructs.codexify.scout.design.generated.CodexifyDesignTokens as Tokens
import ai.resonantconstructs.codexify.scout.design.scoutColors
import ai.resonantconstructs.codexify.scout.design.scoutRadius
import ai.resonantconstructs.codexify.scout.design.scoutSpacing
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.luminance
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class ScoutTokenThemeTest {
    @Test fun canvasUsesSemanticGeometryAndColors() {
        assertEquals(Tokens.Semantic.tileRadius.logicalUnits.toFloat(), scoutRadius.value, 0f)
        assertEquals(Tokens.Semantic.shellGap.logicalUnits.toFloat(), scoutSpacing.value, 0f)
        assertEquals(Tokens.Semantic.panelBg.asColor(), scoutColors.background)
        assertEquals(Tokens.Semantic.panelSheet.asColor(), scoutColors.surface)
        assertEquals(Tokens.Semantic.text.asColor(), scoutColors.onSurface)
        assertEquals(Tokens.Semantic.textSubtle.asColor(), scoutColors.onSurfaceVariant)
    }

    @Test fun colorBridgePreservesSrgbChannelsAndAlpha() {
        val token = Tokens.Semantic.infoSurface
        val color = token.asColor()
        val channelPrecision = 0.5f / 255f
        assertEquals(token.red.toFloat() / 255f, color.red, channelPrecision)
        assertEquals(token.green.toFloat() / 255f, color.green, channelPrecision)
        assertEquals(token.blue.toFloat() / 255f, color.blue, channelPrecision)
        assertEquals(token.alpha.toFloat(), color.alpha, channelPrecision)
    }
    @Test fun customAccentAcceptsOnlySixSrgbHexDigits() {
        assertEquals(0x12ABEF, scoutAccentFromText(" #12aBeF "))
        assertEquals(0xFFFFFF, scoutAccentFromText("FFFFFF"))
        assertEquals("#00000A", scoutAccentText(10))
        assertEquals(scoutDefaultAccent, scoutAccentFromText(scoutAccentText(scoutDefaultAccent)))
        for (invalid in listOf("", "#fff", "#77665544", "12345G", "+123AB", "12 345", "１２３４５６")) {
            assertNull(invalid, scoutAccentFromText(invalid))
        }
    }

    @Test fun accentMaintainsContrastAcrossCanonicalSurfaces() {
        val default = with(Tokens.Semantic.accent) { (red.toInt() shl 16) or (green.toInt() shl 8) or blue.toInt() }
        assertEquals(default, scoutDefaultAccent)
        for (value in listOf(0, 0xFFFFFF, 0x001000, 0xFF10BB, default)) {
            val scheme = scoutColorsForAccent(value)
            assertEquals(scoutColors.background, scheme.background)
            assertEquals(scoutColors.surface, scheme.surface)
            assertEquals(scoutColors.onSurface, scheme.onSurface)
            for (surface in listOf(scheme.background, scheme.surface, scheme.surfaceVariant, scheme.onPrimary)) {
                assertTrue(scoutContrast(scheme.primary, surface) >= 4.5f)
            }
        }
        assertEquals(scoutColorsForAccent(default).primary, scoutColorsForAccent(-1).primary)
    }

    @Test fun guardianCanvasHasFourStopsAndUsesTheAppearanceBase() {
        val plum = Color(0xFF350A45)
        val light = scoutCanvasStops(plum, dark = false).toList()
        val dark = scoutCanvasStops(plum, dark = true).toList()
        for (stops in listOf(dark, light)) {
            assertEquals(listOf(0f, 0.19f, 0.35f, 1f), stops.map { it.first })
        }
        assertEquals(Color.White, light[2].second)
        assertEquals(Color.White, light[3].second)
        assertEquals(Tokens.Semantic.panelBg.asColor(), dark[2].second)
        assertEquals(Tokens.Semantic.panelBg.asColor(), dark[3].second)

        // Expected encoded sRGB channels before rounding to the nearest display byte.
        assertSrgb(light[0].second, 166.12f, 147.20f, 173.16f)
        assertSrgb(light[1].second, 236.335f, 232.362f, 237.814f)
        assertSrgb(dark[0].second, 40.52f, 18.16f, 49.80f)
        assertSrgb(dark[1].second, 29.839f, 25.144f, 33.368f)
        assertEquals(light, scoutCanvasStops(plum, dark = false).toList())
        assertEquals(dark, scoutCanvasStops(plum, dark = true).toList())
    }

    @Test fun darkCanvasStopsAtTheFirstValidHundredthBelowTheLuminanceCeiling() {
        val edge = scoutCanvasStops(Color.White, dark = true).first().second
        assertSrgb(edge, 102.24f, 102.24f, 103.58f) // White at 33% passes.
        assertTrue(edge.luminance() <= 0.14f)
        assertTrue(Color(0xFF69696A).luminance() > 0.14f) // White at 34% fails.
    }

    @Test fun lightCanvasUsesTheLinearizedNeutralFloorIncludingEquality() {
        val edge = scoutCanvasStops(Color.Black, dark = false).first().second
        val neutral = Color(0xFF999999)
        assertEquals(neutral, edge) // Black at 40% yields exactly 60% sRGB.
        assertEquals(0.318547f, edge.luminance(), 0.000001f)
        assertTrue(Color(0xFF969696).luminance() < neutral.luminance()) // Black at 41%.
        assertSrgb(scoutCanvasStops(Color(0xFFFFE600), dark = false)[0].second, 255f, 238f, 81.6f)
    }

    @Test fun interactionTintKeepsItsIndependentContrastEndpoints() {
        assertEquals(Color.White, scoutColorsForAccent(0xFFFFFF, dark = true).primary)
        assertEquals(Color.Black, scoutColorsForAccent(0, dark = false).primary)
        assertTrue(scoutCanvasStops(Color.White, dark = true)[0].second != Color.White)
        assertTrue(scoutCanvasStops(Color.Black, dark = false)[0].second != Color.Black)
    }

    private fun assertSrgb(color: Color, red: Float, green: Float, blue: Float) {
        val channelTolerance = 0.51f / 255f
        assertEquals(red / 255f, color.red, channelTolerance)
        assertEquals(green / 255f, color.green, channelTolerance)
        assertEquals(blue / 255f, color.blue, channelTolerance)
        assertEquals(1f, color.alpha, 0f)
    }
}
