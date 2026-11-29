package ai.resonantconstructs.codexify.scout.connection

import okio.BufferedSource
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

internal sealed interface ScoutScopedRead {
    class Completed(val result: ScoutReadResult) : ScoutScopedRead
    data class CustodyFailure(val reason: ScoutCredentialException.Reason) : ScoutScopedRead
    object CredentialsChanged : ScoutScopedRead
}

internal class ScoutGuardianScopedReads(
    private val vault: ScoutCredentialVault,
    private val transport: ScoutHttpsReads,
) {
    private class Selection(
        val endpoint: ScoutEndpointIdentity,
        val local: Boolean,
        val key: ScoutLocalAPIKey?,
        val session: ScoutAccountSession?,
        val access: ScoutHostedAccess?,
    ) {
        fun target(path: String) = endpoint.scope.origin + endpoint.basePath.removeSuffix("/") + path
    }

    fun get(profile: ScoutEndpointProfile, path: String, expectedAccountSubject: String? = null): ScoutScopedRead =
        request(profile, path, expectedAccountSubject = expectedAccountSubject)

    fun post(profile: ScoutEndpointProfile, path: String, body: ByteArray,
        expectedAccountSubject: String? = null): ScoutScopedRead =
        request(profile, path, body, expectedAccountSubject = expectedAccountSubject)

    fun patch(profile: ScoutEndpointProfile, path: String, body: ByteArray): ScoutScopedRead =
        request(profile, path, body, patch = true)

    fun asset(profile: ScoutEndpointProfile, targetURL: String, maxBytes: Long): ScoutScopedRead = try {
        val endpoint = ScoutEndpointIdentity.from(profile)
        if (endpoint == null) invalidEndpoint() else {
            val selected = select(profile, endpoint)
            val result = transport.readAsset(profile, targetURL, maxBytes, selected.key, selected.session, selected.access)
            val path = ScoutEndpointIdentity.httpsURI(targetURL)?.path.orEmpty().trimEnd('/')
            verify(profile, path, selected, result)
        }
    } catch (error: ScoutCredentialException) {
        ScoutScopedRead.CustodyFailure(error.reason)
    }

    private fun request(profile: ScoutEndpointProfile, path: String, body: ByteArray? = null,
        patch: Boolean = false, expectedAccountSubject: String? = null): ScoutScopedRead = try {
        val endpoint = ScoutEndpointIdentity.from(profile)
        if (endpoint == null) invalidEndpoint() else {
            val selected = select(profile, endpoint)
            if (expectedAccountSubject != null && selected.session?.userID != expectedAccountSubject) {
                ScoutScopedRead.Completed(ScoutReadResult.Rejected(ScoutAuthFailure.InvalidSession))
            } else {
                val target = selected.target(path)
                val result = if (body == null) transport.get(profile, profile.id, target, profile.authenticationMode,
                    localKey = selected.key, session = selected.session, access = selected.access)
                else if (patch) transport.patch(profile, target, body, selected.key, selected.session, selected.access)
                else transport.post(profile, target, body, selected.key, selected.session, selected.access)
                verify(profile, path, selected, result)
            }
        }
    } catch (error: ScoutCredentialException) {
        ScoutScopedRead.CustodyFailure(error.reason)
    }

    suspend fun stream(profile: ScoutEndpointProfile, path: String, expectedAccountSubject: String? = null,
        consume: (BufferedSource) -> Unit): ScoutScopedRead =
        withContext(Dispatchers.IO) {
            val endpoint = ScoutEndpointIdentity.from(profile) ?: return@withContext invalidEndpoint()
            try {
                val selected = select(profile, endpoint)
                if (expectedAccountSubject != null && selected.session?.userID != expectedAccountSubject) {
                    return@withContext ScoutScopedRead.Completed(ScoutReadResult.Rejected(ScoutAuthFailure.InvalidSession))
                }
                val result = transport.stream(profile, selected.target(path), selected.key, selected.session, selected.access, consume)
                verify(profile, path, selected, result)
            } catch (error: ScoutCredentialException) {
                ScoutScopedRead.CustodyFailure(error.reason)
            }
        }

    private fun select(profile: ScoutEndpointProfile, endpoint: ScoutEndpointIdentity): Selection {
        val local = profile.authenticationMode == ScoutAuthMode.localAPIKey
        val key = if (local) vault.loadLocalKey(profile) else null
        val session = if (local) null else vault.loadSession(profile)
        val access = if (session != null && endpoint.isHostedOrigin) vault.loadAccess(profile)?.admission else null
        return Selection(endpoint, local, key, session, access)
    }

    private fun verify(profile: ScoutEndpointProfile, path: String, selected: Selection, result: ScoutReadResult): ScoutScopedRead {
        if (result !is ScoutReadResult.Response) return ScoutScopedRead.Completed(result)
        val session = selected.session
        val access = selected.access
        if (result.guardianSessionInvalid && session != null && (!selected.endpoint.isHostedOrigin || path != "/health")) {
            if (!vault.removeSessionIfMatching(profile, session)) return ScoutScopedRead.CredentialsChanged
        } else {
            if (selected.local && vault.loadLocalKey(profile)?.value != selected.key?.value) return ScoutScopedRead.CredentialsChanged
            if (session != null) {
                val current = vault.loadSession(profile)
                if (current?.token != session.token || current.userID != session.userID ||
                    current.expiresAtMillis != session.expiresAtMillis
                ) return ScoutScopedRead.CredentialsChanged
            }
            if (access != null) {
                val current = vault.loadAccess(profile)?.admission
                if (current?.token != access.token || current.expiresAtMillis != access.expiresAtMillis)
                    return ScoutScopedRead.CredentialsChanged
            }
        }
        return ScoutScopedRead.Completed(result)
    }

    private fun invalidEndpoint() = ScoutScopedRead.Completed(ScoutReadResult.Rejected(ScoutAuthFailure.InvalidEndpoint))
}
