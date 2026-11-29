package ai.resonantconstructs.codexify.scout.connection

import java.security.KeyStoreException
import java.util.UUID
import javax.crypto.spec.SecretKeySpec
import org.junit.Assert.*
import org.junit.Test

class ScoutCredentialVaultTest {
    private class TestFiles : ScoutCredentialFiles {
        val records = linkedMapOf<String, ByteArray>()
        var hasKey = false
        override fun read(name: String) = records[name]
        override fun write(name: String, ciphertext: ByteArray) { records[name] = ciphertext }
        override fun remove(name: String) { records.remove(name) }

        override fun key(create: Boolean): SecretKeySpec {
            if (!hasKey && !create) throw KeyStoreException()
            hasKey = true
            return SecretKeySpec(ByteArray(32) { it.toByte() }, "AES")
        }
    }

    private val files = TestFiles()
    private val vault = ScoutCredentialVault(files)
    private val local = ScoutEndpointProfile(
        UUID.fromString("10000000-0000-4000-8000-000000000001"), "Fixture",
        "https://preview.codexify.space", ScoutTransport.custom, ScoutAuthMode.localAPIKey,
    )
    private val remote = local.copy(authenticationMode = ScoutAuthMode.remoteSession)
    private val scope = ScoutEndpointIdentity.from(local)!!.scope

    private fun session(token: String) = ScoutAccountSession(scope, token, "fixture-subject", 1000)
    private fun access(token: String) = ScoutStoredAccess(ScoutHostedAccess(scope, token, 2000), "fixture-refresh")

    @Test fun credentialClassesRoundTripWithoutPlaintextOrScopeMixing() {
        vault.saveLocalKey(local, ScoutLocalAPIKey(scope, "fixture-key"))
        vault.saveSession(remote, session("fixture-session"))
        vault.saveAccess(remote, access("fixture-access"))
        assertEquals(3, files.records.size)
        assertTrue(files.records.values.none { it.toString(Charsets.ISO_8859_1).contains("fixture-") })

        val reopened = ScoutCredentialVault(files)
        assertEquals("fixture-key", reopened.loadLocalKey(local)?.value)
        val account = reopened.loadSession(remote)!!
        assertEquals("fixture-session", account.token)
        assertEquals("fixture-subject", account.userID)
        assertEquals(1000L, account.expiresAtMillis)
        assertEquals(scope, account.scope)
        val grant = reopened.loadAccess(remote)!!
        assertEquals("fixture-access", grant.admission.token)
        assertEquals("fixture-refresh", grant.refreshToken)
        assertEquals(2000L, grant.admission.expiresAtMillis)
        assertEquals(scope, grant.admission.scope)
        assertNull(reopened.loadSession(remote.copy(id = UUID(0, 0))))
        assertNull(reopened.loadSession(remote.copy(baseURL = "https://another.example")))
        assertEquals("fixture-session", reopened.loadSession(remote.copy(baseURL = "https://PREVIEW.codexify.space:443/"))?.token)
        reopened.removeLocalKey(local)
        assertNull(reopened.loadLocalKey(local))
        assertNotNull(reopened.loadSession(remote))
        assertNotNull(reopened.loadAccess(remote))
    }

    @Test fun invalidScopeAndAccessModeAreRejected() {
        for (profile in listOf(remote.copy(baseURL = "https://other.example"), remote.copy(id = UUID(0, 0)))) {
            assertEquals(ScoutCredentialException.Reason.WrongScope,
                assertThrows(ScoutCredentialException::class.java) { vault.saveSession(profile, session("fixture")) }.reason)
        }
        assertEquals(ScoutCredentialException.Reason.WrongMode,
            assertThrows(ScoutCredentialException::class.java) { vault.loadSession(local) }.reason)
        for (profile in listOf(remote.copy(baseURL = "https://another.example"),
            remote.copy(baseURL = remote.baseURL + "/scout"))) {
            assertEquals(ScoutCredentialException.Reason.InvalidProfile,
                assertThrows(ScoutCredentialException::class.java) { vault.loadAccess(profile) }.reason)
        }
    }

    @Test fun authenticatedEncryptionRejectsSwapsTamperingAndMissingKey() {
        vault.saveLocalKey(local, ScoutLocalAPIKey(scope, "fixture-key"))
        val keyRecord = files.records.values.single()
        vault.saveLocalKey(local, ScoutLocalAPIKey(scope, "fixture-key"))
        assertFalse(keyRecord.contentEquals(files.records.values.single()))
        vault.saveSession(remote, session("fixture-session"))
        val name = files.records.keys.last()
        val original = files.records.getValue(name)

        for (wrong in listOf(keyRecord, original.copyOf().also { it[it.lastIndex] = (it.last().toInt() xor 1).toByte() })) {
            files.records[name] = wrong
            val error = assertThrows(ScoutCredentialException::class.java) { vault.loadSession(remote) }
            assertEquals(ScoutCredentialException.Reason.Unavailable, error.reason)
            assertNull(error.cause)
        }

        files.records[name] = original
        files.hasKey = false
        assertThrows(ScoutCredentialException::class.java) { vault.loadSession(remote) }
        assertFalse(files.hasKey)
    }

    @Test fun lateSessionRejectionCannotDeleteReplacement() {
        val previous = session("fixture-old")
        val replacement = session("fixture-new")
        vault.saveSession(remote, previous)
        val another = ScoutCredentialVault(files)
        another.saveSession(remote, replacement)
        assertFalse(vault.removeSessionIfMatching(remote, previous))
        assertEquals(replacement.token, vault.loadSession(remote)?.token)
        assertTrue(vault.removeSessionIfMatching(remote, replacement))
        assertNull(vault.loadSession(remote))
    }

    @Test fun lateAccessRenewalCannotReviveRemovedOrReplacedGrant() {
        val original = access("fixture-original")
        val replacement = access("fixture-next")
        vault.saveAccess(remote, original)
        val another = ScoutCredentialVault(files)
        assertTrue(another.replaceAccessIfMatching(remote, original, replacement))
        assertFalse(vault.replaceAccessIfMatching(remote, original, access("fixture-late")))
        assertEquals(replacement.admission.token, vault.loadAccess(remote)?.admission?.token)
        another.removeAccess(remote)
        assertFalse(vault.replaceAccessIfMatching(remote, replacement, access("fixture-late")))
        assertNull(vault.loadAccess(remote))
    }
    @Test fun ingressRevocationOnlyRemovesExactRecordAndPreservesOtherCredentialClasses() {
        val first = access("fixture-ingress-first")
        val renewed = access("fixture-ingress-next")
        vault.saveAccess(remote, first)
        vault.saveSession(remote, session("fixture-guardian"))
        vault.saveLocalKey(local, ScoutLocalAPIKey(scope, "fixture-personal"))
        assertTrue(vault.replaceAccessIfMatching(remote, first, renewed))
        assertFalse(vault.removeAccessIfMatching(remote, first))
        assertEquals(renewed.admission.token, vault.loadAccess(remote)?.admission?.token)
        assertTrue(vault.removeAccessIfMatching(remote, renewed))
        assertNull(vault.loadAccess(remote))
        assertEquals("fixture-guardian", vault.loadSession(remote)?.token)
        assertEquals("fixture-personal", vault.loadLocalKey(local)?.value)
    }

}
