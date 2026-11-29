package ai.resonantconstructs.codexify.scout.connection

import java.net.URI
import java.util.Collections
import java.util.UUID

// Ordinary classes keep secret values out of generated toString methods.
class ScoutLocalAPIKey(val scope: ScoutCredentialScope, val value: String)
class ScoutAccountSession(
    val scope: ScoutCredentialScope,
    val token: String,
    val userID: String,
    val expiresAtMillis: Long,
)
class ScoutHostedAccess(val scope: ScoutCredentialScope, val token: String, val expiresAtMillis: Long)

enum class ScoutAuthFailure {
    InvalidEndpoint, InvalidTarget, WrongProfile, WrongOrigin, ModeMismatch,
    IncompatibleCredentials, InvalidKey, SessionRequired, InvalidSession, ExpiredSession,
    UnsupportedHostedEndpoint, AccessRequired, InvalidAccess, ExpiredAccess,
}

sealed class ScoutAuthPreparation {
    class Prepared internal constructor(
        val scope: ScoutCredentialScope,
        val target: URI,
        headers: Map<String, String>,
    ) : ScoutAuthPreparation() {
        val headers: Map<String, String> = Collections.unmodifiableMap(headers)
    }

    data class Rejected(val reason: ScoutAuthFailure) : ScoutAuthPreparation()
}

object ScoutRequestAuthPolicy {
    fun prepare(
        profile: ScoutEndpointProfile,
        requestProfileID: UUID,
        targetURL: String,
        selectedMode: ScoutAuthMode,
        nowMillis: Long,
        localKey: ScoutLocalAPIKey? = null,
        session: ScoutAccountSession? = null,
        access: ScoutHostedAccess? = null,
    ): ScoutAuthPreparation {
        val endpoint = ScoutEndpointIdentity.from(profile) ?: return reject(ScoutAuthFailure.InvalidEndpoint)
        val target = ScoutEndpointIdentity.httpsURI(targetURL) ?: return reject(ScoutAuthFailure.InvalidTarget)
        val scope = endpoint.scope
        if (requestProfileID != scope.profileID) return reject(ScoutAuthFailure.WrongProfile)
        if (ScoutEndpointIdentity.origin(target) != scope.origin) return reject(ScoutAuthFailure.WrongOrigin)
        if (selectedMode != profile.authenticationMode) return reject(ScoutAuthFailure.ModeMismatch)

        if (selectedMode == ScoutAuthMode.localAPIKey) {
            if (session != null || access != null) return reject(ScoutAuthFailure.IncompatibleCredentials)
            if (localKey == null) return ScoutAuthPreparation.Prepared(scope, target, emptyMap())
            mismatch(scope, localKey.scope)?.let { return reject(it) }
            val key = localKey.value
            if (key.isBlank()) return ScoutAuthPreparation.Prepared(scope, target, emptyMap())
            if (!key.all { it.code in 32..126 }) return reject(ScoutAuthFailure.InvalidKey)
            return ScoutAuthPreparation.Prepared(scope, target, mapOf("X-API-Key" to key))
        }

        if (localKey != null || (!endpoint.isHostedOrigin && access != null)) {
            return reject(ScoutAuthFailure.IncompatibleCredentials)
        }
        if (session == null) return reject(ScoutAuthFailure.SessionRequired)
        mismatch(scope, session.scope)?.let { return reject(it) }
        if (!safeToken(session.token) || session.userID.isEmpty()) return reject(ScoutAuthFailure.InvalidSession)
        if (session.expiresAtMillis <= nowMillis) return reject(ScoutAuthFailure.ExpiredSession)

        if (!endpoint.isHostedOrigin) {
            return ScoutAuthPreparation.Prepared(scope, target, mapOf("Authorization" to "Bearer ${session.token}"))
        }
        if (endpoint.basePath != "" && endpoint.basePath != "/") return reject(ScoutAuthFailure.UnsupportedHostedEndpoint)
        if (access == null) return reject(ScoutAuthFailure.AccessRequired)
        mismatch(scope, access.scope)?.let { return reject(it) }
        if (!safeToken(access.token)) return reject(ScoutAuthFailure.InvalidAccess)
        if (access.expiresAtMillis <= nowMillis) return reject(ScoutAuthFailure.ExpiredAccess)

        val headers = mutableMapOf("Authorization" to "Bearer ${access.token}")
        // Foundation URL.path compares the decoded path without trailing slashes.
        if (target.path.trimEnd('/') != "/health") headers["X-Guardian-Account-Session"] = session.token
        return ScoutAuthPreparation.Prepared(scope, target, headers)
    }

    private fun mismatch(expected: ScoutCredentialScope, supplied: ScoutCredentialScope): ScoutAuthFailure? = when {
        supplied.profileID != expected.profileID -> ScoutAuthFailure.WrongProfile
        supplied.origin != expected.origin -> ScoutAuthFailure.WrongOrigin
        else -> null
    }

    private fun safeToken(token: String) = token.isNotEmpty() && token.all { it.code in 33..126 }
    private fun reject(reason: ScoutAuthFailure) = ScoutAuthPreparation.Rejected(reason)
}
