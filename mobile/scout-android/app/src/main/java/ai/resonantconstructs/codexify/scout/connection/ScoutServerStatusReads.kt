package ai.resonantconstructs.codexify.scout.connection

import ai.resonantconstructs.codexify.scout.conversation.ScoutConversationRead
import ai.resonantconstructs.codexify.scout.conversation.evidenceText
import ai.resonantconstructs.codexify.scout.conversation.readGuardianObject
import kotlinx.serialization.json.*

internal class ScoutStatusReading<T>(val value: T, val latencyMillis: Long, val httpStatus: Int? = null)
internal class ScoutModelHealth(
    val status: String, val provider: String?, val model: String?, val timestamp: String?,
    val modelsAvailable: Boolean?, val releaseHold: Boolean?,
)
internal class ScoutCatalogModel(val id: String, val name: String, val chat: Boolean?, val vision: Boolean?)
internal class ScoutCatalogProvider(
    val id: String, val name: String, val enabled: Boolean?, val available: Boolean?, val models: List<ScoutCatalogModel>,
)

internal class ScoutServerStatusReads(
    vault: ScoutCredentialVault,
    transport: ScoutHttpsReads = ScoutHttpsReads(),
    private val nowNanos: () -> Long = System::nanoTime,
) {
    private val probe = ScoutGuardianHealthProbe(vault, transport)
    private val reads = ScoutGuardianScopedReads(vault, transport)

    fun guardian(profile: ScoutEndpointProfile): ScoutStatusReading<ScoutHealthResult> {
        val start = nowNanos()
        val value = probe.check(profile)
        val http = when (value) {
            is ScoutHealthResult.Denied -> value.status
            is ScoutHealthResult.UnexpectedStatus -> value.status
            else -> null
        }
        return ScoutStatusReading(value, elapsed(start), http)
    }

    fun model(profile: ScoutEndpointProfile): ScoutStatusReading<ScoutConversationRead<ScoutModelHealth>> =
        diagnose(profile, "/api/health/llm", acceptedError = 503) { json, status ->
            require(json.evidenceText("service") == "llm")
            val health = json.evidenceText("status") ?: throw IllegalArgumentException()
            if (status == 503) require(health != "ok" && health != "online")
            val details = json["details"] as? JsonObject ?: json
            ScoutModelHealth(health, details.evidenceText("provider"), details.evidenceText("model"),
                json.evidenceText("timestamp"), details.boolean("models_available"),
                json.boolean("release_hold") ?: details.boolean("release_hold"))
        }

    fun catalog(profile: ScoutEndpointProfile): ScoutStatusReading<ScoutConversationRead<List<ScoutCatalogProvider>>> =
        diagnose(profile, "/api/llm/catalog") { json, _ ->
            val providers = json["providers"] as? JsonArray ?: throw IllegalArgumentException()
            providers.map { raw ->
                val row = raw as? JsonObject ?: throw IllegalArgumentException()
                val id = row.evidenceText("id") ?: throw IllegalArgumentException()
                val models = (row["models"] as? JsonArray)?.map {
                    val model = it as? JsonObject ?: throw IllegalArgumentException()
                    val modelID = model.evidenceText("id") ?: throw IllegalArgumentException()
                    ScoutCatalogModel(modelID, model.evidenceText("displayName") ?: modelID,
                        model.boolean("supports_chat"), model.boolean("supports_vision"))
                }.orEmpty()
                ScoutCatalogProvider(id, row.evidenceText("displayName") ?: id, row.boolean("enabled"), row.boolean("available"), models)
            }
        }

    private fun <T> diagnose(profile: ScoutEndpointProfile, path: String, acceptedError: Int? = null,
        decode: (JsonObject, Int?) -> T): ScoutStatusReading<ScoutConversationRead<T>> {
        val start = nowNanos()
        val result = reads.get(profile, path)
        val status = ((result as? ScoutScopedRead.Completed)?.result as? ScoutReadResult.Response)?.status
        return ScoutStatusReading(readGuardianObject(result, acceptedError) { decode(it, status) }, elapsed(start), status)
    }

    private fun elapsed(start: Long) = ((nowNanos() - start) / 1_000_000).coerceAtLeast(0)

    private fun JsonObject.boolean(key: String) =
        (get(key) as? JsonPrimitive)?.takeUnless { it.isString }?.booleanOrNull
}
