package ai.resonantconstructs.codexify.scout.connection

import java.io.IOException
import java.net.URI
import java.util.UUID
import java.util.concurrent.TimeUnit
import okhttp3.Authenticator
import okhttp3.Call
import okhttp3.Callback
import okhttp3.CookieJar
import okhttp3.HttpUrl.Companion.toHttpUrlOrNull
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody
import okhttp3.Response
import okhttp3.ResponseBody
import okio.Buffer
import okio.BufferedSink
import okio.BufferedSource
import kotlin.coroutines.resume
import kotlinx.coroutines.suspendCancellableCoroutine

sealed class ScoutReadResult {
    class Response(
        val status: Int,
        val body: ByteArray,
        internal val guardianSessionInvalid: Boolean,
    ) : ScoutReadResult()
    data class Rejected(val reason: ScoutAuthFailure) : ScoutReadResult()
    object Unavailable : ScoutReadResult()
    object BodyTooLarge : ScoutReadResult()
}

/** Blocking transport for a worker thread. A response reports HTTP evidence only. */
class ScoutHttpsReads internal constructor(
    builder: OkHttpClient.Builder,
    private val nowMillis: () -> Long,
) {
    constructor() : this(OkHttpClient.Builder(), System::currentTimeMillis)

    private val client = builder
        .followRedirects(false)
        .followSslRedirects(false)
        .retryOnConnectionFailure(false)
        .cookieJar(CookieJar.NO_COOKIES)
        .authenticator(Authenticator.NONE)
        .proxyAuthenticator(Authenticator.NONE)
        .cache(null)
        .callTimeout(5, TimeUnit.SECONDS)
        .build()

    fun get(
        profile: ScoutEndpointProfile,
        requestProfileID: UUID,
        targetURL: String,
        selectedMode: ScoutAuthMode,
        localKey: ScoutLocalAPIKey? = null,
        session: ScoutAccountSession? = null,
        access: ScoutHostedAccess? = null,
    ): ScoutReadResult = send(profile, requestProfileID, targetURL, selectedMode, localKey, session, access)

    internal fun post(
        profile: ScoutEndpointProfile, targetURL: String, json: ByteArray,
        localKey: ScoutLocalAPIKey?, session: ScoutAccountSession?, access: ScoutHostedAccess?,
    ): ScoutReadResult = send(profile, profile.id, targetURL, profile.authenticationMode,
        localKey, session, access, OneShotJson(json))

    internal fun patch(
        profile: ScoutEndpointProfile, targetURL: String, json: ByteArray,
        localKey: ScoutLocalAPIKey?, session: ScoutAccountSession?, access: ScoutHostedAccess?,
    ): ScoutReadResult = send(profile, profile.id, targetURL, profile.authenticationMode,
        localKey, session, access, OneShotJson(json), patch = true)

    private val streamClient by lazy { client.newBuilder().callTimeout(35, TimeUnit.SECONDS)
        .readTimeout(20, TimeUnit.SECONDS).build() }

    internal suspend fun stream(
        profile: ScoutEndpointProfile, targetURL: String,
        localKey: ScoutLocalAPIKey?, session: ScoutAccountSession?, access: ScoutHostedAccess?,
        consume: (BufferedSource) -> Unit,
    ): ScoutReadResult {
        val request = try {
            prepare(profile, profile.id, targetURL, profile.authenticationMode, localKey, session, access)
                .newBuilder().header("Accept", "text/event-stream").build()
        } catch (error: RejectedRequest) {
            return ScoutReadResult.Rejected(error.reason)
        }
        return suspendCancellableCoroutine { continuation ->
            val call = streamClient.newCall(request)
            continuation.invokeOnCancellation { call.cancel() }
            call.enqueue(object : Callback {
                override fun onFailure(call: Call, e: IOException) {
                    continuation.resume(ScoutReadResult.Unavailable)
                }

                override fun onResponse(call: Call, response: Response) {
                    val result = try {
                        response.use {
                            val body = it.body
                            if (it.isSuccessful && body != null) {
                                val type = body.contentType()
                                if (type?.type != "text" || type.subtype != "event-stream") {
                                    return@use ScoutReadResult.Unavailable
                                }
                                consume(body.source())
                            }
                            ScoutReadResult.Response(it.code, byteArrayOf(), it.accountSessionInvalid())
                        }
                    } catch (_: IOException) {
                        ScoutReadResult.Unavailable
                    }
                    continuation.resume(result)
                }
            })
        }
    }

    internal fun readAsset(
        profile: ScoutEndpointProfile, targetURL: String, maxBytes: Long,
        localKey: ScoutLocalAPIKey?, session: ScoutAccountSession?, access: ScoutHostedAccess?,
    ): ScoutReadResult {
        require(maxBytes in 1..24L * 1024 * 1024)
        return send(profile, profile.id, targetURL, profile.authenticationMode,
            localKey, session, access, responseLimit = maxBytes, asset = true)
    }

    private val hostedAuthClient by lazy { client.newBuilder().callTimeout(15, TimeUnit.SECONDS).build() }

    internal fun hostedAuth(request: Request): ScoutHostedWireReply? {
        if (!ScoutHostedAuthProtocol.permits(request)) return null
        val body = request.body
        val sent = if (body == null) request else request.newBuilder().method(request.method, OneShotBody(body)).build()
        return try {
            hostedAuthClient.newCall(sent).execute().use { response ->
                if (response.request.url != request.url) return null
                val bytes = boundedBody(response.body, 65_536L) ?: return null
                ScoutHostedWireReply(response.request.url, response.code, bytes,
                    response.headers.values(ScoutHostedAuthProtocol.ADMISSION_HEADER).singleOrNull(),
                    response.headers.values(ScoutHostedAuthProtocol.SESSION_HEADER).singleOrNull())
            }
        } catch (_: IOException) {
            null
        }
    }

    private class OneShotBody(private val body: RequestBody) : RequestBody() {
        override fun contentType() = body.contentType()
        override fun contentLength() = body.contentLength()
        override fun isOneShot() = true
        override fun writeTo(sink: BufferedSink) = body.writeTo(sink)
    }

    private val assetClient by lazy { client.newBuilder().callTimeout(20, TimeUnit.SECONDS).build() }

    private class OneShotJson(private val bytes: ByteArray) : RequestBody() {
        override fun contentType() = "application/json; charset=utf-8".toMediaType()
        override fun contentLength() = bytes.size.toLong()
        override fun isOneShot() = true
        override fun writeTo(sink: BufferedSink) { sink.write(bytes) }
    }

    private fun send(
        profile: ScoutEndpointProfile, requestProfileID: UUID, targetURL: String, selectedMode: ScoutAuthMode,
        localKey: ScoutLocalAPIKey?, session: ScoutAccountSession?, access: ScoutHostedAccess?,
        body: RequestBody? = null, patch: Boolean = false, responseLimit: Long = MAX_BODY_BYTES, asset: Boolean = false,
    ): ScoutReadResult {
        val request = try {
            prepare(profile, requestProfileID, targetURL, selectedMode, localKey, session, access, body, patch)
        } catch (error: RejectedRequest) {
            return ScoutReadResult.Rejected(error.reason)
        }

        return try {
            (if (asset) assetClient else client).newCall(request).execute().use { response ->
                val accountInvalid = response.accountSessionInvalid()
                val bytes = boundedBody(response.body, responseLimit) ?: return ScoutReadResult.BodyTooLarge
                ScoutReadResult.Response(response.code, bytes, accountInvalid)
            }
        } catch (_: IOException) {
            ScoutReadResult.Unavailable
        }
    }

    private fun boundedBody(body: ResponseBody?, responseLimit: Long): ByteArray? {
        if (body == null) return byteArrayOf()
        if (body.contentLength() > responseLimit) return null
        val buffer = Buffer()
        val source = body.source()
        while (buffer.size <= responseLimit) {
            val remaining = responseLimit + 1 - buffer.size
            if (source.read(buffer, remaining) == -1L) return buffer.readByteArray()
        }
        return null
    }

    private class RejectedRequest(val reason: ScoutAuthFailure) : RuntimeException()

    private fun prepare(
        profile: ScoutEndpointProfile, requestProfileID: UUID, targetURL: String, selectedMode: ScoutAuthMode,
        localKey: ScoutLocalAPIKey?, session: ScoutAccountSession?, access: ScoutHostedAccess?,
        body: RequestBody? = null, patch: Boolean = false,
    ): Request {
        val preparation = ScoutRequestAuthPolicy.prepare(profile, requestProfileID, targetURL, selectedMode,
            nowMillis(), localKey, session, access)
        if (preparation is ScoutAuthPreparation.Rejected) throw RejectedRequest(preparation.reason)
        val prepared = preparation as ScoutAuthPreparation.Prepared

        // Refuse URL transformations that change what the auth policy actually examined.
        val ascii = URI(prepared.target.toASCIIString())
        val url = ascii.toString().toHttpUrlOrNull()
        if (url == null || url.fragment != null ||
            ScoutEndpointIdentity.httpsURI(url.toString())?.let { ScoutEndpointIdentity.origin(it) } != prepared.scope.origin ||
            url.encodedPath != ascii.rawPath.ifEmpty { "/" } || url.encodedQuery != ascii.rawQuery
        ) throw RejectedRequest(ScoutAuthFailure.InvalidTarget)

        return Request.Builder().url(url).apply {
            if (body == null) get() else if (patch) patch(body) else post(body)
            prepared.headers.forEach { (name, value) -> header(name, value) }
        }.build()
    }

    private fun Response.accountSessionInvalid() = code == 401 &&
        headers.values("X-Guardian-Auth-Failure") == listOf("ACCOUNT_SESSION_INVALID")

    private companion object {
        const val MAX_BODY_BYTES = 2_097_152L
    }
}
