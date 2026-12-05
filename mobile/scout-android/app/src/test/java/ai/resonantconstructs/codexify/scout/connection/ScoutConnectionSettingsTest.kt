package ai.resonantconstructs.codexify.scout.connection

import java.util.UUID
import org.junit.Assert.*
import org.junit.Test

class ScoutConnectionSettingsTest {
    private val profile = ScoutEndpointProfile(UUID(0, 2), "Home", "https://home.example",
        ScoutTransport.localNetwork, ScoutAuthMode.localAPIKey)

    @Test fun lateProbeForAnEditedDraftCannotShowAnOldReachabilityResult() {
        val state = ScoutConnectionSettingsState()
        state.loaded(ScoutProfileLoad.Loaded(profile))
        val old = state.beginProbe()!!
        state.edit(profile.copy(baseURL = "https://other.example"))
        state.edit(profile)
        state.finishProbe(old, ScoutHealthResult.Reachable("fixture-time"))
        assertNull(state.health)
        assertFalse(state.busy)

        val current = state.beginProbe()!!
        val result = ScoutHealthResult.Denied(403)
        state.finishProbe(current, result)
        assertEquals(result, state.health)
        state.edit(profile.copy(authenticationMode = ScoutAuthMode.remoteSession))
        assertNull(state.health)
    }

    @Test fun keyActionsAreBoundToTheMatchingSavedLocalProfile() {
        val state = ScoutConnectionSettingsState()
        state.edit(profile)
        assertNull(state.keyProfile)
        state.saved(profile, ScoutProfileSave.Saved)
        assertEquals(profile, state.keyProfile)
        state.edit(profile.copy(baseURL = "https://other.example"))
        assertNull(state.keyProfile)
        state.edit(profile.copy(authenticationMode = ScoutAuthMode.remoteSession))
        assertNull(state.keyProfile)
        state.edit(profile.copy(baseURL = " HTTPS://HOME.example:443 "))
        assertEquals(profile, state.keyProfile)
    }

    @Test fun unreadableProfileRequiresExplicitRepairAndGetsANewIdentity() {
        val state = ScoutConnectionSettingsState()
        state.loaded(ScoutProfileLoad.Unreadable)
        val initial = state.draft
        assertNull(state.beginProbe())
        state.edit(profile)
        assertEquals(initial, state.draft)
        state.beginRepair()
        assertFalse(state.repairNeeded)
        assertNotEquals(initial.id, state.draft.id)
        assertNull(state.saved)
        state.edit(state.draft.copy(name = profile.name, baseURL = profile.baseURL))
        assertNotNull(state.validate())
    }

    @Test fun lostBrowserAttemptIsVisibleAfterProfileLoadAndDoesNotInterruptWork() {
        val state = ScoutConnectionSettingsState()
        assertTrue(state.start())
        state.hostedCallbackWithoutAttempt()
        state.loaded(ScoutProfileLoad.Loaded(profile))
        assertEquals(ScoutHostedNotice.BrowserAttemptLost, state.hostedNotice)
        assertEquals(0L, state.credentialGeneration)
        assertTrue(state.start())
        state.hostedCallbackWithoutAttempt()
        assertNull(state.hostedNotice)
        assertTrue(state.busy)
    }

    @Test fun localValidationRejectsMalformedAndNonRootHostedRemoteProfiles() {
        val state = ScoutConnectionSettingsState()
        state.edit(profile.copy(baseURL = "https://preview.codexify.space/scout",
            authenticationMode = ScoutAuthMode.remoteSession))
        assertNull(state.beginProbe())
        assertEquals(ScoutSettingsNotice.Invalid, state.notice)
        state.edit(profile.copy(baseURL = "http://home.example"))
        assertNull(state.beginProbe())
        assertFalse(state.busy)
    }
}
