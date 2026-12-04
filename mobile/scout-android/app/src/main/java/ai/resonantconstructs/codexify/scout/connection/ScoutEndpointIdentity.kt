package ai.resonantconstructs.codexify.scout.connection

import java.net.URI
import java.net.URISyntaxException
import java.util.Locale
import java.util.UUID

data class ScoutCredentialScope(val profileID: UUID, val origin: String)

internal data class ScoutWorkspaceScope(
    val endpoint: ScoutCredentialScope,
    val basePath: String,
    val mode: ScoutAuthMode,
    val credentialGeneration: Long,
)

internal fun ScoutEndpointProfile?.workspaceScope(credentialGeneration: Long): ScoutWorkspaceScope? {
    val profile = this ?: return null
    val identity = ScoutEndpointIdentity.from(profile) ?: return null
    return ScoutWorkspaceScope(identity.scope, identity.basePath, profile.authenticationMode, credentialGeneration)
}

class ScoutEndpointIdentity private constructor(
    val scope: ScoutCredentialScope,
    val basePath: String,
) {
    internal val isHostedOrigin get() = scope.origin == "https://preview.codexify.space"

    companion object {
        fun from(profile: ScoutEndpointProfile): ScoutEndpointIdentity? {
            val uri = httpsURI(profile.baseURL.trim()) ?: return null
            if (uri.rawQuery != null || uri.rawFragment != null) return null
            return ScoutEndpointIdentity(ScoutCredentialScope(profile.id, origin(uri)), uri.rawPath)
        }

        internal fun httpsURI(text: String): URI? {
            val uri = try {
                URI(text).parseServerAuthority()
            } catch (_: URISyntaxException) {
                return null
            }
            if (!uri.scheme.equals("https", ignoreCase = true) || uri.host.isNullOrEmpty() ||
                uri.rawUserInfo != null || uri.rawAuthority.endsWith(':') ||
                (uri.port != -1 && uri.port !in 1..65535)
            ) return null
            return uri
        }

        internal fun origin(uri: URI): String {
            val host = uri.host.lowercase(Locale.ROOT)
            return if (uri.port == -1 || uri.port == 443) "https://$host" else "https://$host:${uri.port}"
        }
    }
}
