package ai.resonantconstructs.codexify.scout.connection

import java.util.UUID

enum class ScoutTransport { tailscale, localNetwork, custom }

enum class ScoutAuthMode { localAPIKey, remoteSession }

data class ScoutEndpointProfile(
    val id: UUID,
    val name: String,
    val baseURL: String,
    val transport: ScoutTransport,
    val authenticationMode: ScoutAuthMode,
)
