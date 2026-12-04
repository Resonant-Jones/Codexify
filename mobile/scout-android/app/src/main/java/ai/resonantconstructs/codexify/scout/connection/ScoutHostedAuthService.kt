package ai.resonantconstructs.codexify.scout.connection

import okhttp3.HttpUrl
import okhttp3.Request

internal class ScoutHostedWireReply(val url: HttpUrl, val status: Int, val body: ByteArray,
    val admission: String?, val issued: String?)

internal enum class ScoutHostedLogoutReceipt { Accepted, ProtectedDenial, Unconfirmed }

internal sealed interface ScoutHostedAuthResult<out T> {
    class Confirmed<T>(val value: T) : ScoutHostedAuthResult<T>
    data class Rejected(val reason: ScoutHostedAuthFailure) : ScoutHostedAuthResult<Nothing>
    data class HttpFailure(val status: Int) : ScoutHostedAuthResult<Nothing>
    object InvalidResponse : ScoutHostedAuthResult<Nothing>
    object Unavailable : ScoutHostedAuthResult<Nothing>
}

/** Blocking HTTPS operations. The caller owns selection, cancellation and credential custody. */
internal class ScoutHostedAuthService(
    private val send: (Request) -> ScoutHostedWireReply? = ScoutHttpsReads()::hostedAuth,
    private val now: () -> Long = System::currentTimeMillis,
) {
    fun exchangeAccess(profile: ScoutEndpointProfile, attempt: ScoutHostedAuthProtocol.AccessAttempt,
        callback: String): ScoutHostedAuthResult<ScoutStoredAccess> =
        exchange(attempt.exchange(profile, callback, now())) { reply ->
            ScoutHostedAuthProtocol.decodeAccess(profile, reply.body, now())
        }

    fun qualify(profile: ScoutEndpointProfile, attempt: ScoutHostedAuthProtocol.HandoffAttempt,
        access: ScoutHostedAccess): ScoutHostedAuthResult<ScoutHostedAdmission> {
        val request = attempt.qualification(profile, access, now(), begin = true)
            ?: return ScoutHostedAuthResult.Rejected(ScoutHostedAuthFailure.IngressRequired)
        return perform(request) { reply ->
            attempt.acceptQualification(profile, now(), reply.url, reply.status, reply.admission, reply.body)
        }
    }

    fun exchangeSession(profile: ScoutEndpointProfile, attempt: ScoutHostedAuthProtocol.HandoffAttempt,
        callback: String, access: ScoutHostedAccess): ScoutHostedAuthResult<ScoutAccountSession> =
        exchange(attempt.exchange(profile, callback, access, now())) { reply ->
            ScoutHostedAuthProtocol.decodeSession(profile, reply.status, reply.issued, reply.body, now())
        }

    fun refresh(profile: ScoutEndpointProfile, prior: ScoutStoredAccess): ScoutHostedAuthResult<ScoutStoredAccess> {
        val request = ScoutHostedAuthProtocol.refresh(profile, prior)
            ?: return ScoutHostedAuthResult.Rejected(ScoutHostedAuthFailure.IngressRequired)
        return perform(request) { ScoutHostedAuthProtocol.decodeAccess(profile, it.body, now(), prior.refreshToken) }
    }

    fun revokeIngress(profile: ScoutEndpointProfile, prior: ScoutStoredAccess): ScoutHostedAuthResult<Unit> {
        val request = ScoutHostedAuthProtocol.revokeIngress(profile, prior)
            ?: return ScoutHostedAuthResult.Rejected(ScoutHostedAuthFailure.IngressRequired)
        return perform(request) { Unit }
    }

    fun logout(profile: ScoutEndpointProfile, session: ScoutAccountSession,
        access: ScoutHostedAccess): ScoutHostedLogoutReceipt {
        val requests = ScoutHostedAuthProtocol.logout(profile, session, access, now()) ?: return ScoutHostedLogoutReceipt.Unconfirmed
        val revoked = send(requests.revoke)
        if (revoked?.status != 200 || revoked.url != requests.revoke.url) return ScoutHostedLogoutReceipt.Unconfirmed
        val denied = send(requests.denial)
        return if (denied?.status == 401 && denied.url == requests.denial.url &&
            ScoutHostedAdmission.entries.any { it.wireValue == denied.admission }
        ) ScoutHostedLogoutReceipt.ProtectedDenial else ScoutHostedLogoutReceipt.Accepted
    }

    private fun <T : Any> exchange(exchange: ScoutHostedExchange, decode: (ScoutHostedWireReply) -> T?): ScoutHostedAuthResult<T> =
        when (exchange) {
            is ScoutHostedExchange.Prepared -> perform(exchange.request, decode)
            is ScoutHostedExchange.Rejected -> ScoutHostedAuthResult.Rejected(exchange.reason)
        }

    private fun <T : Any> perform(request: Request, decode: (ScoutHostedWireReply) -> T?): ScoutHostedAuthResult<T> {
        val response = send(request) ?: return ScoutHostedAuthResult.Unavailable
        if (response.url != request.url) return ScoutHostedAuthResult.InvalidResponse
        if (response.status != 200) return ScoutHostedAuthResult.HttpFailure(response.status)
        return decode(response)?.let { ScoutHostedAuthResult.Confirmed(it) } ?: ScoutHostedAuthResult.InvalidResponse
    }
}
