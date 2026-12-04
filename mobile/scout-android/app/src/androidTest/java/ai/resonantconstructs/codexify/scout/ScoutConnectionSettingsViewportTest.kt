package ai.resonantconstructs.codexify.scout

import ai.resonantconstructs.codexify.scout.connection.ScoutAuthMode
import ai.resonantconstructs.codexify.scout.connection.ScoutProfileLoad
import ai.resonantconstructs.codexify.scout.connection.androidScoutCredentialVault
import ai.resonantconstructs.codexify.scout.connection.androidScoutEndpointProfileStore
import ai.resonantconstructs.codexify.scout.design.ScoutAppearance
import ai.resonantconstructs.codexify.scout.design.scoutDefaultAccent
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.assertIsEnabled
import androidx.compose.ui.test.hasClickAction
import androidx.compose.ui.test.hasSetTextAction
import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollTo
import androidx.compose.ui.test.performSemanticsAction
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.TextLayoutResult
import androidx.test.platform.app.InstrumentationRegistry
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Assume.assumeTrue
import org.junit.Rule
import org.junit.Test

class ScoutConnectionSettingsViewportTest {
    @get:Rule
    val compose = createAndroidComposeRule<MainActivity>()

    @Test
    fun connectionSettingsKeepsPairedActionsReadableAtMaximumTextSize() {
        val args = InstrumentationRegistry.getArguments()
        val expectedWidth = args.getString("scout_settings_width")?.toInt()
        assumeTrue("Run on a freshly cleared disposable emulator at font scale 2.0", expectedWidth != null)
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        val configuration = context.resources.configuration
        assertEquals(expectedWidth, configuration.screenWidthDp)
        assertEquals(2f, configuration.fontScale, 0.01f)
        val profiles = androidScoutEndpointProfileStore(context)
        val vault = androidScoutCredentialVault(context)
        assertEquals(ScoutProfileLoad.Absent, profiles.load())

        click("Connection settings")
        setText("Profile name", "Large text fixture")
        setText("Guardian base URL", "https://settings-fixture.invalid")
        readableActions("Validate profile", "Test connection")
        click("Validate profile")
        compose.onNodeWithText("Profile format is valid.").performScrollTo().assertIsDisplayed()

        readableActions("Apply accent", "Reset accent")
        setText("Accent color", "#446688")
        click("Apply accent")
        assertEquals(0x446688, ScoutAppearance(context).accent)
        click("Reset accent")
        assertEquals(scoutDefaultAccent, ScoutAppearance(context).accent)

        click("Save profile")
        compose.waitUntil(timeoutMillis = 5_000) { profiles.load() is ScoutProfileLoad.Loaded }
        val local = (profiles.load() as ScoutProfileLoad.Loaded).profile
        assertEquals(ScoutAuthMode.localAPIKey, local.authenticationMode)
        assertEquals("https://settings-fixture.invalid", local.baseURL)
        compose.onNodeWithText("Guardian API key").performScrollTo().assertIsDisplayed()
        readableActions("Store key", "Remove key")
        setText("Guardian API key", "synthetic-settings-key")
        click("Store key")
        compose.waitUntil(timeoutMillis = 5_000) { vault.loadLocalKey(local)?.value == "synthetic-settings-key" }
        click("Remove key")
        compose.waitUntil(timeoutMillis = 5_000) { vault.loadLocalKey(local) == null }

        click("Use hosted Codexify")
        click("Save profile")
        compose.waitUntil(timeoutMillis = 5_000) {
            (profiles.load() as? ScoutProfileLoad.Loaded)?.profile?.authenticationMode == ScoutAuthMode.remoteSession
        }
        for (label in listOf("Authorize hosted ingress", "Sign in to Guardian", "Log out of Guardian", "Revoke hosted ingress")) {
            action(label).performScrollTo().assertIsDisplayed().assertIsEnabled()
        }
        compose.activityRule.scenario.onActivity { it.onBackPressedDispatcher.onBackPressed() }
        action("Connection settings").performScrollTo().assertIsDisplayed()
    }

    private fun action(label: String) = compose.onNode(hasText(label) and hasClickAction())

    private fun click(label: String) = action(label).performScrollTo().assertIsDisplayed().assertIsEnabled().performClick()

    private fun setText(label: String, value: String) {
        compose.onNode(hasText(label) and hasSetTextAction()).performScrollTo()
            .performSemanticsAction(SemanticsActions.SetText) { assertTrue(it(AnnotatedString(value))) }
    }

    private fun readableActions(vararg labels: String) {
        for (label in labels) {
            action(label).performScrollTo().assertIsDisplayed()
            val layouts = mutableListOf<TextLayoutResult>()
            compose.onNodeWithText(label, useUnmergedTree = true)
                .performSemanticsAction(SemanticsActions.GetTextLayoutResult) { assertTrue(it(layouts)) }
            val layout = layouts.single()
            assertEquals("Unnecessarily wrapped Settings action: $label", 1, layout.lineCount)
            assertEquals("Incomplete Settings action: $label", label.length, layout.getLineEnd(0, visibleEnd = true))
            assertTrue("Clipped Settings action: $label",
                layout.getLineLeft(0) >= -1f && layout.getLineRight(0) <= layout.size.width + 1f &&
                    layout.getLineTop(0) >= -1f && layout.getLineBottom(0) <= layout.size.height + 1f)
        }
    }
}
