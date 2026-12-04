package ai.resonantconstructs.codexify.scout.connection

import kotlinx.serialization.SerializationException
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive

sealed class ScoutHealthResult {
    data class Reachable(val timestamp: String) : ScoutHealthResult()
    data class Denied(val status: Int) : ScoutHealthResult()
    data class UnexpectedStatus(val status: Int) : ScoutHealthResult()
    data class InvalidConnection(val reason: ScoutAuthFailure) : ScoutHealthResult()
    data class CustodyFailure(val reason: ScoutCredentialException.Reason) : ScoutHealthResult()
    object InvalidResponse : ScoutHealthResult()
    object Unavailable : ScoutHealthResult()
}

/** Invoke on a worker thread. A successful health response only establishes reachability. */
class ScoutGuardianHealthProbe(
    vault: ScoutCredentialVault,
    transport: ScoutHttpsReads = ScoutHttpsReads(),
) {
    private val reads = ScoutGuardianScopedReads(vault, transport)

    fun check(profile: ScoutEndpointProfile): ScoutHealthResult = when (val read = reads.get(profile, "/health")) {
        is ScoutScopedRead.Completed -> classify(read.result)
        is ScoutScopedRead.CustodyFailure -> ScoutHealthResult.CustodyFailure(read.reason)
        ScoutScopedRead.CredentialsChanged -> ScoutHealthResult.Unavailable
    }

    private fun classify(result: ScoutReadResult): ScoutHealthResult = when (result) {
        is ScoutReadResult.Response -> when (result.status) {
            in 200..299 -> parseGuardianHealth(result.body)
            401, 403 -> ScoutHealthResult.Denied(result.status)
            else -> ScoutHealthResult.UnexpectedStatus(result.status)
        }
        is ScoutReadResult.Rejected -> ScoutHealthResult.InvalidConnection(result.reason)
        ScoutReadResult.Unavailable -> ScoutHealthResult.Unavailable
        ScoutReadResult.BodyTooLarge -> ScoutHealthResult.InvalidResponse
    }

    private fun parseGuardianHealth(body: ByteArray): ScoutHealthResult {
        val objectValue = try {
            Json.parseToJsonElement(body.decodeToString(throwOnInvalidSequence = true)) as? JsonObject
        } catch (_: SerializationException) {
            null
        } catch (_: java.nio.charset.CharacterCodingException) {
            null
        } ?: return ScoutHealthResult.InvalidResponse
        val timestamp = objectValue.string("timestamp")
        return if (objectValue.string("status") == "ok" && objectValue.string("service") == "core" &&
            !timestamp.isNullOrEmpty() && objectValue["details"] is JsonObject
        ) ScoutHealthResult.Reachable(timestamp) else ScoutHealthResult.InvalidResponse
    }

    private fun JsonObject.string(name: String): String? =
        (this[name] as? JsonPrimitive)?.takeIf { it.isString }?.content
}
