package ai.resonantconstructs.codexify.scout

import ai.resonantconstructs.codexify.scout.connection.ScoutAccountSession
import ai.resonantconstructs.codexify.scout.connection.ScoutAuthFailure
import ai.resonantconstructs.codexify.scout.connection.ScoutAuthMode
import ai.resonantconstructs.codexify.scout.connection.ScoutAuthPreparation
import ai.resonantconstructs.codexify.scout.connection.ScoutCredentialException
import ai.resonantconstructs.codexify.scout.connection.ScoutCredentialScope
import ai.resonantconstructs.codexify.scout.connection.ScoutEndpointIdentity
import ai.resonantconstructs.codexify.scout.connection.ScoutEndpointProfile
import ai.resonantconstructs.codexify.scout.connection.ScoutHostedAccess
import ai.resonantconstructs.codexify.scout.connection.ScoutLocalAPIKey
import ai.resonantconstructs.codexify.scout.connection.ScoutRequestAuthPolicy
import ai.resonantconstructs.codexify.scout.connection.ScoutStoredAccess
import ai.resonantconstructs.codexify.scout.connection.ScoutTransport
import ai.resonantconstructs.codexify.scout.connection.androidScoutCredentialVault
import android.accessibilityservice.AccessibilityServiceInfo
import android.app.KeyguardManager
import android.os.ParcelFileDescriptor
import android.os.PowerManager
import android.os.SystemClock
import androidx.test.platform.app.InstrumentationRegistry
import java.io.File
import java.security.KeyStore
import java.security.MessageDigest
import java.util.UUID
import javax.crypto.SecretKey
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Assume.assumeTrue
import org.junit.Test

class ScoutHostedCustodyDeviceTest {
    @Test
    fun keystoreSeparatesHostedAdmissionAndGuardianAccountAcrossScopes() {
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        val profile = ScoutEndpointProfile(UUID.randomUUID(), "Custody fixture", "https://preview.codexify.space",
            ScoutTransport.custom, ScoutAuthMode.remoteSession)
        val target = "${profile.baseURL}/api/chat/threads"
        val otherProfile = profile.copy(id = UUID.randomUUID())
        val wrongOrigin = profile.copy(baseURL = "https://scout-fixture.invalid")
        val scope = checkNotNull(ScoutEndpointIdentity.from(profile)).scope
        val otherScope = checkNotNull(ScoutEndpointIdentity.from(otherProfile)).scope
        val account = ScoutAccountSession(scope, "fixture-guardian-value", "fixture-subject", 10_000)
        val access = ScoutStoredAccess(ScoutHostedAccess(scope, "fixture-access-value", 10_000), "fixture-refresh-value")
        val renewed = ScoutStoredAccess(ScoutHostedAccess(scope, "fixture-renewed-value", 12_000), access.refreshToken)
        val vault = androidScoutCredentialVault(context)
        val directory = File(context.noBackupFilesDir, "scout-credentials")
        val accountFile = File(directory, slotName(scope, "account-session"))
        val accessFile = File(directory, slotName(scope, "access"))
        val foreignFile = File(directory, slotName(otherScope, "account-session"))
        assertFalse(accountFile.exists() || accessFile.exists() || foreignFile.exists())

        try {
            vault.saveSession(profile, account)
            vault.saveAccess(profile, access)
            val reopened = androidScoutCredentialVault(context)
            val storedAccount = checkNotNull(reopened.loadSession(profile))
            val storedAccess = checkNotNull(reopened.loadAccess(profile))
            assertTrue(storedAccount.token == account.token && storedAccount.userID == account.userID)
            assertTrue(storedAccess.admission.token == access.admission.token && storedAccess.refreshToken == access.refreshToken)
            assertNull(reopened.loadSession(otherProfile))
            assertNull(reopened.loadAccess(otherProfile))
            assertNull(reopened.loadSession(wrongOrigin))
            assertEquals(ScoutCredentialException.Reason.InvalidProfile,
                assertThrows(ScoutCredentialException::class.java) { reopened.loadAccess(wrongOrigin) }.reason)

            val prepared = ScoutRequestAuthPolicy.prepare(profile, profile.id, target, ScoutAuthMode.remoteSession,
                nowMillis = 1_000, session = storedAccount, access = storedAccess.admission) as ScoutAuthPreparation.Prepared
            assertEquals(setOf("Authorization", "X-Guardian-Account-Session"), prepared.headers.keys)
            assertTrue(prepared.headers["Authorization"] == "Bearer ${access.admission.token}")
            assertTrue(prepared.headers["X-Guardian-Account-Session"] == account.token)

            val accountBytes = accountFile.readBytes()
            val accessBytes = accessFile.readBytes()
            assertFalse(accountBytes.contentEquals(accessBytes))
            val fixtureValues = listOf(account.token, account.userID, access.admission.token, checkNotNull(access.refreshToken))
            for (ciphertext in listOf(accountBytes, accessBytes)) {
                val contents = ciphertext.toString(Charsets.ISO_8859_1)
                assertFalse(fixtureValues.any(contents::contains))
            }
            val keyStore = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
            val key = keyStore.getKey("scout-credential-vault-v1", null)
            assertTrue(key is SecretKey)
            assertNull(key.encoded)

            foreignFile.writeBytes(accountBytes)
            assertThrows(ScoutCredentialException::class.java) { reopened.loadSession(otherProfile) }
            accountFile.writeBytes(accessBytes)
            assertThrows(ScoutCredentialException::class.java) { reopened.loadSession(profile) }
            accountFile.writeBytes(accountBytes)
            assertTrue(reopened.loadSession(profile)?.token == account.token)

            assertTrue(reopened.replaceAccessIfMatching(profile, access, renewed))
            assertFalse(reopened.removeAccessIfMatching(profile, access))
            assertTrue(reopened.removeSessionIfMatching(profile, account))
            val remainingAccess = checkNotNull(reopened.loadAccess(profile)).admission
            assertTrue(remainingAccess.token == renewed.admission.token)
            assertNull(reopened.loadSession(profile))
            assertEquals(ScoutAuthPreparation.Rejected(ScoutAuthFailure.SessionRequired),
                ScoutRequestAuthPolicy.prepare(profile, profile.id, target, ScoutAuthMode.remoteSession,
                    nowMillis = 1_000, access = remainingAccess))
            assertTrue(reopened.removeAccessIfMatching(profile, renewed))
            assertNull(reopened.loadAccess(profile))
        } finally {
            vault.removeSession(otherProfile)
            vault.removeSession(profile)
            vault.removeAccess(profile)
        }
        assertFalse(accountFile.exists() || accessFile.exists() || foreignFile.exists())
    }

    @Test
    fun deviceLockRefusesCredentialOperationsAndUnlockRetainsOriginalRecords() {
        val arguments = InstrumentationRegistry.getArguments()
        assumeTrue("Requires the disposable API 35 AVD with a temporary PIN",
            arguments.getString("scout_locked_custody") == "true")
        val pin = checkNotNull(arguments.getString("scout_fixture_pin"))
        check(pin.matches(Regex("[0-9]{6}")))
        val instrumentation = InstrumentationRegistry.getInstrumentation()
        val context = instrumentation.targetContext
        val keyguard = context.getSystemService(KeyguardManager::class.java)
        val power = context.getSystemService(PowerManager::class.java)
        assertTrue(keyguard.isDeviceSecure)
        assertTrue(power.isInteractive)
        assertFalse(keyguard.isDeviceLocked)

        val local = ScoutEndpointProfile(UUID.randomUUID(), "Local fixture", "https://scout-fixture.invalid",
            ScoutTransport.custom, ScoutAuthMode.localAPIKey)
        val hosted = ScoutEndpointProfile(UUID.randomUUID(), "Hosted fixture", "https://preview.codexify.space",
            ScoutTransport.custom, ScoutAuthMode.remoteSession)
        val localScope = checkNotNull(ScoutEndpointIdentity.from(local)).scope
        val hostedScope = checkNotNull(ScoutEndpointIdentity.from(hosted)).scope
        val key = ScoutLocalAPIKey(localScope, "fixture-original-local")
        val session = ScoutAccountSession(hostedScope, "fixture-original-session", "fixture-subject", 10_000)
        val access = ScoutStoredAccess(ScoutHostedAccess(hostedScope, "fixture-original-access", 10_000),
            "fixture-original-refresh")
        val vault = androidScoutCredentialVault(context)

        val automation = instrumentation.uiAutomation
        val originalFlags = automation.serviceInfo.flags
        automation.serviceInfo = automation.serviceInfo.apply { flags = flags or AccessibilityServiceInfo.FLAG_REPORT_VIEW_IDS }

        fun input(command: String) {
            ParcelFileDescriptor.AutoCloseInputStream(automation.executeShellCommand("input $command"))
                .use { it.readBytes() }
        }

        fun unlock() {
            input("keyevent KEYCODE_WAKEUP")
            awaitDeviceState("interactive") { power.isInteractive }
            input("keyevent KEYCODE_MENU")
            awaitDeviceState("PIN entry visible") {
                automation.rootInActiveWindow
                    ?.findAccessibilityNodeInfosByViewId("com.android.systemui:id/keyguard_pin_view")
                    ?.any { it.isVisibleToUser } == true
            }
            val keys = pin.map { "KEYCODE_$it" }.joinToString(" ")
            input("keyevent $keys KEYCODE_ENTER")
            awaitDeviceState("device unlocked") { !keyguard.isDeviceLocked }
        }

        fun locked(operation: () -> Unit) {
            assertEquals(ScoutCredentialException.Reason.Locked,
                assertThrows(ScoutCredentialException::class.java, operation).reason)
        }

        try {
            vault.saveLocalKey(local, key)
            vault.saveSession(hosted, session)
            vault.saveAccess(hosted, access)
            input("keyevent KEYCODE_SLEEP")
            awaitDeviceState("device locked") { keyguard.isDeviceLocked }

            // Use a newly acquired vault, as a new foreground caller would.
            val lockedVault = androidScoutCredentialVault(context)
            locked { lockedVault.loadLocalKey(local) }
            locked { lockedVault.saveLocalKey(local, ScoutLocalAPIKey(localScope, "fixture-replacement-local")) }
            locked { lockedVault.removeLocalKey(local) }
            locked { lockedVault.loadSession(hosted) }
            locked {
                lockedVault.saveSession(hosted,
                    ScoutAccountSession(hostedScope, "fixture-replacement-session", session.userID, 12_000))
            }
            locked { lockedVault.removeSession(hosted) }
            locked { lockedVault.loadAccess(hosted) }
            locked {
                lockedVault.saveAccess(hosted,
                    ScoutStoredAccess(ScoutHostedAccess(hostedScope, "fixture-replacement-access", 12_000), null))
            }
            locked { lockedVault.removeAccess(hosted) }
            assertTrue(keyguard.isDeviceLocked)

            unlock()
            val reopened = androidScoutCredentialVault(context)
            assertTrue(reopened.loadLocalKey(local)?.value == key.value)
            val restoredSession = checkNotNull(reopened.loadSession(hosted))
            assertTrue(restoredSession.token == session.token && restoredSession.userID == session.userID &&
                restoredSession.expiresAtMillis == session.expiresAtMillis)
            val restoredAccess = checkNotNull(reopened.loadAccess(hosted))
            assertTrue(restoredAccess.admission.token == access.admission.token &&
                restoredAccess.admission.expiresAtMillis == access.admission.expiresAtMillis &&
                restoredAccess.refreshToken == access.refreshToken)
            val anotherLocal = local.copy(id = UUID.randomUUID())
            val anotherHosted = hosted.copy(id = UUID.randomUUID())
            assertNull(reopened.loadLocalKey(anotherLocal))
            assertNull(reopened.loadSession(anotherHosted))
            assertNull(reopened.loadAccess(anotherHosted))
        } finally {
            try {
                if (keyguard.isDeviceLocked) unlock()
                vault.removeLocalKey(local)
                vault.removeSession(hosted)
                vault.removeAccess(hosted)
            } finally {
                automation.serviceInfo = automation.serviceInfo.apply { flags = originalFlags }
            }
        }
    }

    private fun awaitDeviceState(description: String, reached: () -> Boolean) {
        val deadline = SystemClock.elapsedRealtime() + 10_000
        while (!reached()) {
            assertTrue("Timed out waiting for $description", SystemClock.elapsedRealtime() < deadline)
            SystemClock.sleep(50)
        }
    }

    private fun slotName(scope: ScoutCredentialScope, kind: String): String {
        val selector = "scout-credential-v1|$kind|${scope.profileID}|${scope.origin}"
        return MessageDigest.getInstance("SHA-256").digest(selector.encodeToByteArray())
            .joinToString("") { "%02x".format(it) }
    }
}
