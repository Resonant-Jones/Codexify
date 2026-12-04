package ai.resonantconstructs.codexify.scout.connection

import java.io.ByteArrayInputStream
import java.io.ByteArrayOutputStream
import java.io.DataInputStream
import java.io.DataOutputStream
import java.io.IOException
import java.security.GeneralSecurityException
import java.security.MessageDigest
import java.security.ProviderException
import javax.crypto.Cipher
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

class ScoutCredentialException(val reason: Reason) : IllegalStateException(reason.name) {
    enum class Reason { InvalidProfile, WrongMode, WrongScope, InvalidRecord, Locked, Unavailable }
}

// Renewal material stays separate from the header preparation input.
class ScoutStoredAccess(val admission: ScoutHostedAccess, val refreshToken: String?)

internal interface ScoutCredentialFiles {
    fun read(name: String): ByteArray?
    fun write(name: String, ciphertext: ByteArray)
    fun remove(name: String)
    fun key(create: Boolean): SecretKey
}

class ScoutCredentialVault internal constructor(private val files: ScoutCredentialFiles) {
    private enum class Kind(val id: String) {
        LocalKey("local-key"), AccountSession("account-session"), Access("access"),
    }

    private class Slot(val scope: ScoutCredentialScope, kind: Kind) {
        val aad = "scout-credential-v1|${kind.id}|${scope.profileID}|${scope.origin}".toByteArray(Charsets.UTF_8)
        val name = MessageDigest.getInstance("SHA-256").digest(aad).joinToString("") { "%02x".format(it) }
    }

    fun saveLocalKey(profile: ScoutEndpointProfile, key: ScoutLocalAPIKey) = operation {
        val slot = slot(profile, Kind.LocalKey)
        requireScope(slot, key.scope)
        if (key.value.isBlank() || key.value.any { it.code !in 32..126 }) fail(ScoutCredentialException.Reason.InvalidRecord)
        write(slot) { writeUTF(key.value) }
    }

    fun loadLocalKey(profile: ScoutEndpointProfile): ScoutLocalAPIKey? = operation {
        val slot = slot(profile, Kind.LocalKey)
        read(slot) { ScoutLocalAPIKey(slot.scope, readUTF()) }
    }

    fun removeLocalKey(profile: ScoutEndpointProfile) = operation {
        files.remove(slot(profile, Kind.LocalKey).name)
    }

    fun saveSession(profile: ScoutEndpointProfile, session: ScoutAccountSession) = operation {
        val slot = slot(profile, Kind.AccountSession)
        requireScope(slot, session.scope)
        requireToken(session.token)
        if (session.userID.isEmpty()) fail(ScoutCredentialException.Reason.InvalidRecord)
        write(slot) {
            writeUTF(session.token)
            writeUTF(session.userID)
            writeLong(session.expiresAtMillis)
        }
    }

    fun loadSession(profile: ScoutEndpointProfile): ScoutAccountSession? = operation {
        readSession(slot(profile, Kind.AccountSession))
    }

    fun removeSession(profile: ScoutEndpointProfile) = operation {
        files.remove(slot(profile, Kind.AccountSession).name)
    }

    fun removeSessionIfMatching(profile: ScoutEndpointProfile, rejected: ScoutAccountSession): Boolean = operation {
        val slot = slot(profile, Kind.AccountSession)
        requireScope(slot, rejected.scope)
        if (readSession(slot)?.token != rejected.token) return@operation false
        files.remove(slot.name)
        true
    }

    fun saveAccess(profile: ScoutEndpointProfile, access: ScoutStoredAccess) = operation {
        writeAccess(slot(profile, Kind.Access), access)
    }

    fun loadAccess(profile: ScoutEndpointProfile): ScoutStoredAccess? = operation {
        readAccess(slot(profile, Kind.Access))
    }

    fun removeAccess(profile: ScoutEndpointProfile) = operation {
        files.remove(slot(profile, Kind.Access).name)
    }

    fun removeAccessIfMatching(profile: ScoutEndpointProfile, revoked: ScoutStoredAccess): Boolean = operation {
        val slot = slot(profile, Kind.Access)
        requireScope(slot, revoked.admission.scope)
        if (!matchesAccess(slot, revoked)) return@operation false
        files.remove(slot.name)
        true
    }

    fun replaceAccessIfMatching(
        profile: ScoutEndpointProfile,
        previous: ScoutStoredAccess,
        renewed: ScoutStoredAccess,
    ): Boolean = operation {
        val slot = slot(profile, Kind.Access)
        requireScope(slot, previous.admission.scope)
        requireScope(slot, renewed.admission.scope)
        if (!matchesAccess(slot, previous)) return@operation false
        writeAccess(slot, renewed)
        true
    }

    private fun matchesAccess(slot: Slot, expected: ScoutStoredAccess): Boolean {
        val current = readAccess(slot) ?: return false
        return current.admission.token == expected.admission.token &&
            current.admission.expiresAtMillis == expected.admission.expiresAtMillis &&
            current.refreshToken == expected.refreshToken
    }

    private fun readSession(slot: Slot) = read(slot) {
        ScoutAccountSession(slot.scope, readUTF(), readUTF(), readLong())
    }

    private fun readAccess(slot: Slot) = read(slot) {
        val admission = ScoutHostedAccess(slot.scope, readUTF(), readLong())
        ScoutStoredAccess(admission, if (readBoolean()) readUTF() else null)
    }

    private fun writeAccess(slot: Slot, stored: ScoutStoredAccess) {
        requireScope(slot, stored.admission.scope)
        requireToken(stored.admission.token)
        stored.refreshToken?.let(::requireToken)
        write(slot) {
            writeUTF(stored.admission.token)
            writeLong(stored.admission.expiresAtMillis)
            writeBoolean(stored.refreshToken != null)
            stored.refreshToken?.let { writeUTF(it) }
        }
    }

    private fun slot(profile: ScoutEndpointProfile, kind: Kind): Slot {
        val identity = ScoutEndpointIdentity.from(profile) ?: fail(ScoutCredentialException.Reason.InvalidProfile)
        val expected = if (kind == Kind.LocalKey) ScoutAuthMode.localAPIKey else ScoutAuthMode.remoteSession
        if (expected != profile.authenticationMode) fail(ScoutCredentialException.Reason.WrongMode)
        if (kind == Kind.Access && (!identity.isHostedOrigin || identity.basePath !in listOf("", "/"))) {
            fail(ScoutCredentialException.Reason.InvalidProfile)
        }
        return Slot(identity.scope, kind)
    }

    private fun requireScope(slot: Slot, scope: ScoutCredentialScope) {
        if (scope != slot.scope) fail(ScoutCredentialException.Reason.WrongScope)
    }

    private fun requireToken(value: String) {
        if (value.isEmpty() || value.any { it.code !in 33..126 }) fail(ScoutCredentialException.Reason.InvalidRecord)
    }

    private fun write(slot: Slot, encode: DataOutputStream.() -> Unit) {
        val buffer = ByteArrayOutputStream()
        DataOutputStream(buffer).use(encode)
        val cipher = Cipher.getInstance(TRANSFORMATION)
        cipher.init(Cipher.ENCRYPT_MODE, files.key(create = true))
        cipher.updateAAD(slot.aad)
        val plaintext = buffer.toByteArray()
        try {
            if (cipher.iv.size != IV_BYTES) fail(ScoutCredentialException.Reason.Unavailable)
            files.write(slot.name, cipher.iv + cipher.doFinal(plaintext))
        } finally {
            plaintext.fill(0)
        }
    }

    private fun <T> read(slot: Slot, decode: DataInputStream.() -> T): T? {
        val bytes = files.read(slot.name) ?: return null
        if (bytes.size <= IV_BYTES + 16) fail(ScoutCredentialException.Reason.InvalidRecord)
        val cipher = Cipher.getInstance(TRANSFORMATION)
        cipher.init(Cipher.DECRYPT_MODE, files.key(create = false), GCMParameterSpec(128, bytes, 0, IV_BYTES))
        cipher.updateAAD(slot.aad)
        val plaintext = cipher.doFinal(bytes, IV_BYTES, bytes.size - IV_BYTES)
        try {
            return DataInputStream(ByteArrayInputStream(plaintext)).use {
                val result = it.decode()
                if (it.read() != -1) fail(ScoutCredentialException.Reason.InvalidRecord)
                result
            }
        } finally {
            plaintext.fill(0)
        }
    }

    private fun <T> operation(action: () -> T): T = synchronized(lock) {
        try {
            action()
        } catch (_: IOException) {
            fail(ScoutCredentialException.Reason.Unavailable)
        } catch (_: GeneralSecurityException) {
            fail(ScoutCredentialException.Reason.Unavailable)
        } catch (_: ProviderException) {
            fail(ScoutCredentialException.Reason.Unavailable)
        } catch (_: SecurityException) {
            fail(ScoutCredentialException.Reason.Unavailable)
        }
    }

    private fun fail(reason: ScoutCredentialException.Reason): Nothing = throw ScoutCredentialException(reason)

    private companion object {
        const val TRANSFORMATION = "AES/GCM/NoPadding"
        const val IV_BYTES = 12
        val lock = Any()
    }
}
