package ai.resonantconstructs.codexify.scout.ui

import ai.resonantconstructs.codexify.scout.conversation.ScoutThreadSource
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class ScoutOriginLogoTest {
    @Test
    fun canonicalOriginValuesSelectTheCorrectMark() {
        assertEquals(ScoutThreadSource.Codexify, scoutSourceForOrigin("codexify"))
        assertEquals(ScoutThreadSource.OpenAI, scoutSourceForOrigin("openai"))
        assertEquals(ScoutThreadSource.Anthropic, scoutSourceForOrigin("anthropic"))
    }

    @Test
    fun unknownOrAbsentOriginsNeverBecomeCodexifyOrAnotherProvider() {
        assertNull(scoutSourceForOrigin(null))
        assertNull(scoutSourceForOrigin(""))
        assertNull(scoutSourceForOrigin("gemini"))
        assertNull(scoutSourceForOrigin("OpenAI"))
    }
}
