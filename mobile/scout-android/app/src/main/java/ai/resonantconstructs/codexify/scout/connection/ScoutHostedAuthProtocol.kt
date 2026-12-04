package ai.resonantconstructs.codexify.scout.connection

import java.net.URI
import java.net.URISyntaxException
import java.net.URLDecoder
import java.security.MessageDigest
import java.security.SecureRandom
import java.util.UUID
import kotlinx.serialization.SerializationException
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import okhttp3.FormBody
import okhttp3.HttpUrl
import okhttp3.HttpUrl.Companion.toHttpUrl
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import okio.ByteString.Companion.toByteString

internal enum class ScoutHostedAuthFailure { InvalidCallback, AuthorizationRejected, StaleAttempt, IngressRequired, QualificationRequired }

internal sealed interface ScoutHostedExchange {
    class Prepared(val request: Request) : ScoutHostedExchange
    data class Rejected(val reason: ScoutHostedAuthFailure) : ScoutHostedExchange
}

internal class ScoutHostedLogoutRequests(val revoke: Request, val denial: Request)

internal enum class ScoutHostedAdmission(val wireValue: String) {
    EdgeConsumed("edge-consumed"),
    OpaqueForwarded("opaque-forwarded"),
}

internal object ScoutHostedAuthProtocol {
    const val CALLBACK_SCHEME = "ai.resonantconstructs.codexify.scout"
    const val CALLBACK_HOST = "access-callback"
    const val ADMISSION_HEADER = "X-Scout-Access-Admission"
    const val SESSION_HEADER = "X-Scout-Native-Session-Issued"
    const val ATTEMPT_HEADER = "X-Scout-Auth-Attempt"
    private const val CALLBACK = "$CALLBACK_SCHEME://$CALLBACK_HOST"
    private const val HOSTED = "https://preview.codexify.space"
    private const val ISSUER = "https://resonant-constructs.cloudflareaccess.com"
    private const val CLIENT_ID = "53bc5fc5-aba1-4b4e-8541-30772ce12c20"
    private const val MAX_ATTEMPT_MILLIS = 600_000L
    private const val MAX_REPLY_BYTES = 65_536
    private val nonce = Regex("[A-Za-z0-9_-]{43}")

    fun supports(profile: ScoutEndpointProfile): Boolean = scope(profile) != null

    fun beginAccess(profile: ScoutEndpointProfile, now: Long, entropy: (Int) -> ByteArray = ::randomBytes): AccessAttempt? =
        scope(profile)?.let { AccessAttempt(Pkce(it, now, entropy)) }

    fun beginHandoff(profile: ScoutEndpointProfile, now: Long, id: UUID = UUID.randomUUID(),
        entropy: (Int) -> ByteArray = ::randomBytes): HandoffAttempt? =
        scope(profile)?.let { HandoffAttempt(Pkce(it, now, entropy), id) }

    internal class Pkce(private val scope: ScoutCredentialScope, private val started: Long, entropy: (Int) -> ByteArray) {
        val state = seed(entropy)
        val verifier = seed(entropy)
        val challenge = MessageDigest.getInstance("SHA-256").digest(verifier.encodeToByteArray()).toByteString().base64Url().trimEnd('=')
        private var consumed = false

        fun allows(profile: ScoutEndpointProfile, now: Long): Boolean =
            started >= 0 && now >= started && now - started < MAX_ATTEMPT_MILLIS && scope(profile) == scope

        @Synchronized
        fun consume(profile: ScoutEndpointProfile, now: Long): Boolean {
            if (consumed) return false
            consumed = true
            return allows(profile, now)
        }

        fun accepts(received: String?): Boolean = received != null && nonce.matches(received) &&
            MessageDigest.isEqual(state.encodeToByteArray(), received.encodeToByteArray())
    }

    class AccessAttempt internal constructor(private val pkce: Pkce) {
        val authorizationURL: HttpUrl
            get() = endpoint(ISSUER, "cdn-cgi/access/oauth/authorization").newBuilder()
                .addQueryParameter("response_type", "code")
                .addQueryParameter("client_id", CLIENT_ID)
                .addQueryParameter("redirect_uri", CALLBACK)
                .addQueryParameter("resource", HOSTED)
                .addQueryParameter("state", pkce.state)
                .addQueryParameter("code_challenge_method", "S256")
                .addQueryParameter("code_challenge", pkce.challenge)
                .build()

        fun exchange(profile: ScoutEndpointProfile, callback: String, now: Long): ScoutHostedExchange {
            if (!pkce.consume(profile, now)) return rejected(ScoutHostedAuthFailure.StaleAttempt)
            val query = callbackQuery(callback) ?: return rejected(ScoutHostedAuthFailure.InvalidCallback)
            if (!pkce.accepts(query["state"])) return rejected(ScoutHostedAuthFailure.InvalidCallback)
            val code = query["code"]?.takeIf { it.length in 1..4_096 && validToken(it) }
            if ("error" in query || code == null) return rejected(ScoutHostedAuthFailure.AuthorizationRejected)
            val body = FormBody.Builder()
                .add("grant_type", "authorization_code")
                .add("client_id", CLIENT_ID)
                .add("redirect_uri", CALLBACK)
                .add("code", code)
                .add("code_verifier", pkce.verifier)
                .add("resource", HOSTED)
                .build()
            return ScoutHostedExchange.Prepared(request(endpoint(ISSUER, "cdn-cgi/access/oauth/token")).post(body).build())
        }
    }

    class HandoffAttempt internal constructor(private val pkce: Pkce, val id: UUID) {
        @Volatile private var admission: ScoutHostedAdmission? = null
        val browserURL: HttpUrl
            get() = endpoint(HOSTED, "login").newBuilder()
                .addQueryParameter("scout_state", pkce.state)
                .addQueryParameter("scout_challenge", pkce.challenge)
                .addQueryParameter("scout_attempt", id.toString())
                .build()

        fun qualification(profile: ScoutEndpointProfile, ingress: ScoutHostedAccess, now: Long, begin: Boolean): Request? {
            if (!pkce.allows(profile, now) || !validIngress(profile, ingress, now)) return null
            val base = request(endpoint(HOSTED, "api/auth/scout/qualification/$id"))
                .header("Authorization", "Bearer ${ingress.token}")
            return (if (begin) base.put(byteArrayOf().toRequestBody()) else base.get()).build()
        }

        fun acceptQualification(profile: ScoutEndpointProfile, now: Long, url: HttpUrl, status: Int,
            admissionValue: String?, payload: ByteArray): ScoutHostedAdmission? {
            if (!pkce.allows(profile, now)) return null
            return decodeQualification(id, url, status, admissionValue, payload)?.also { admission = it }
        }

        fun exchange(profile: ScoutEndpointProfile, callback: String, ingress: ScoutHostedAccess, now: Long): ScoutHostedExchange {
            if (!pkce.consume(profile, now)) return rejected(ScoutHostedAuthFailure.StaleAttempt)
            if (!validIngress(profile, ingress, now)) return rejected(ScoutHostedAuthFailure.IngressRequired)
            if (admission == null) return rejected(ScoutHostedAuthFailure.QualificationRequired)
            val query = callbackQuery(callback) ?: return rejected(ScoutHostedAuthFailure.InvalidCallback)
            val code = query["code"]
            if (query.size != 2 || code == null || !nonce.matches(code) || !pkce.accepts(query["state"])) {
                return rejected(ScoutHostedAuthFailure.InvalidCallback)
            }
            val body = JsonObject(mapOf("code" to JsonPrimitive(code), "verifier" to JsonPrimitive(pkce.verifier)))
            return ScoutHostedExchange.Prepared(request(endpoint(HOSTED, "api/auth/scout/exchange"))
                .header("Authorization", "Bearer ${ingress.token}")
                .header(ATTEMPT_HEADER, id.toString())
                .post(body.toString().toRequestBody("application/json".toMediaType()))
                .build())
        }
    }

    fun refresh(profile: ScoutEndpointProfile, previous: ScoutStoredAccess): Request? {
        if (scope(profile) != previous.admission.scope) return null
        val token = previous.refreshToken?.takeIf(::validToken) ?: return null
        val body = FormBody.Builder().add("grant_type", "refresh_token").add("client_id", CLIENT_ID)
            .add("refresh_token", token).add("resource", HOSTED).build()
        return request(endpoint(ISSUER, "cdn-cgi/access/oauth/token")).post(body).build()
    }

    fun revokeIngress(profile: ScoutEndpointProfile, previous: ScoutStoredAccess): Request? {
        if (scope(profile) != previous.admission.scope) return null
        val renewal = previous.refreshToken
        val token = (renewal ?: previous.admission.token).takeIf(::validToken) ?: return null
        val body = FormBody.Builder().add("client_id", CLIENT_ID).add("token", token)
            .add("token_type_hint", if (renewal == null) "access_token" else "refresh_token").build()
        return request(endpoint(ISSUER, "cdn-cgi/access/oauth/revoke")).post(body).build()
    }

    fun logout(profile: ScoutEndpointProfile, session: ScoutAccountSession, ingress: ScoutHostedAccess,
        now: Long): ScoutHostedLogoutRequests? {
        if (!supports(profile)) return null
        val logoutURL = endpoint(HOSTED, "api/auth/logout")
        val prepared = ScoutRequestAuthPolicy.prepare(profile, profile.id, logoutURL.toString(),
            ScoutAuthMode.remoteSession, now, session = session, access = ingress) as? ScoutAuthPreparation.Prepared
            ?: return null
        val revoke = request(logoutURL).apply {
            prepared.headers.forEach { (name, value) -> header(name, value) }
        }.post(byteArrayOf().toRequestBody()).build()
        val denial = revoke.newBuilder().url(endpoint(HOSTED, "api/chat/threads")).get().build()
        return ScoutHostedLogoutRequests(revoke, denial)
    }

    fun permits(request: Request): Boolean {
        val url = request.url
        if (!url.isHttps || url.port != 443 || url.encodedUsername.isNotEmpty() || url.encodedPassword.isNotEmpty() ||
            url.encodedQuery != null || url.fragment != null) return false
        val path = url.encodedPath
        if (request.headers.names().any {
            it.lowercase() !in setOf("accept", "authorization", "x-guardian-account-session", ATTEMPT_HEADER.lowercase())
        }) {
            return false
        }
        val authorization = request.headers.values("Authorization")
        val attempt = request.headers.values(ATTEMPT_HEADER)
        val account = request.headers.values("X-Guardian-Account-Session")
        if (url.host == endpoint(ISSUER, "").host) {
            return request.method == "POST" && path in setOf("/cdn-cgi/access/oauth/token", "/cdn-cgi/access/oauth/revoke") &&
                authorization.isEmpty() && attempt.isEmpty() && account.isEmpty() && request.body is FormBody
        }
        if (url.host != endpoint(HOSTED, "").host) return false
        val bearer = authorization.singleOrNull() ?: return false
        if (!bearer.startsWith("Bearer ") || !validToken(bearer.removePrefix("Bearer "))) return false
        if ((request.method == "POST" && path == "/api/auth/logout") ||
            (request.method == "GET" && path == "/api/chat/threads")
        ) return account.singleOrNull()?.let(::validToken) == true && attempt.isEmpty() &&
            (request.body?.contentLength() ?: 0) == 0L
        if (account.isNotEmpty()) return false
        if (request.method == "POST" && path == "/api/auth/scout/exchange") {
            return attempt.singleOrNull()?.let(::canonicalID) == true && request.body?.contentType()?.subtype == "json"
        }
        val prefix = "/api/auth/scout/qualification/"
        return request.method in setOf("GET", "PUT") && path.startsWith(prefix) && canonicalID(path.removePrefix(prefix)) &&
            attempt.isEmpty() && (request.body?.contentLength() ?: 0) == 0L
    }

    fun decodeAccess(profile: ScoutEndpointProfile, payload: ByteArray, now: Long, previousRefresh: String? = null): ScoutStoredAccess? {
        val scoped = scope(profile) ?: return null
        val reply = jsonObject(payload) ?: return null
        val token = reply.text("access_token")?.takeIf(::validToken) ?: return null
        if (!reply.text("token_type").equals("bearer", ignoreCase = true)) return null
        val lifetime = reply.number("expires_in") ?: return null
        if (lifetime <= 0) return null
        val expiry = expiryMillis(now.toDouble() + lifetime * 1_000, now) ?: return null
        val refresh = reply["refresh_token"]
        val refreshToken = if (refresh == null || refresh == JsonNull) previousRefresh
            else reply.text("refresh_token")?.takeIf(::validToken) ?: return null
        if (refreshToken != null && !validToken(refreshToken)) return null
        return ScoutStoredAccess(ScoutHostedAccess(scoped, token, expiry), refreshToken)
    }

    private fun decodeQualification(id: UUID, url: HttpUrl, status: Int, admissionValue: String?, payload: ByteArray): ScoutHostedAdmission? {
        if (status != 200 || url != endpoint(HOSTED, "api/auth/scout/qualification/$id")) return null
        val reply = jsonObject(payload) ?: return null
        if (reply.text("attempt_id") != id.toString() || reply["stages"] !is JsonObject) return null
        return ScoutHostedAdmission.entries.singleOrNull { it.wireValue == admissionValue }
    }

    fun decodeSession(profile: ScoutEndpointProfile, status: Int, issuance: String?, payload: ByteArray, now: Long): ScoutAccountSession? {
        val scoped = scope(profile) ?: return null
        if (status != 200 || issuance != "true") return null
        val reply = jsonObject(payload) ?: return null
        val token = reply.text("token")?.takeIf(::validToken) ?: return null
        val account = reply.text("user_id")?.takeIf { it.isNotBlank() && it.length <= 4_096 } ?: return null
        val seconds = reply.number("expires_at") ?: return null
        val expiry = expiryMillis(seconds * 1_000, now) ?: return null
        return ScoutAccountSession(scoped, token, account, expiry)
    }

    private fun expiryMillis(value: Double, now: Long): Long? =
        value.takeIf { now >= 0 && it.isFinite() && it > now && it < Long.MAX_VALUE.toDouble() }
            ?.toLong()?.takeIf { it > now }

    private fun scope(profile: ScoutEndpointProfile): ScoutCredentialScope? {
        val identity = ScoutEndpointIdentity.from(profile) ?: return null
        return identity.scope.takeIf { profile.authenticationMode == ScoutAuthMode.remoteSession && identity.isHostedOrigin &&
            (identity.basePath.isEmpty() || identity.basePath == "/") }
    }

    private fun validIngress(profile: ScoutEndpointProfile, ingress: ScoutHostedAccess, now: Long): Boolean =
        scope(profile) == ingress.scope && ingress.expiresAtMillis > now && validToken(ingress.token)

    private fun canonicalID(value: String): Boolean = try {
        UUID.fromString(value).toString() == value
    } catch (_: IllegalArgumentException) {
        false
    }

    private fun validToken(token: String): Boolean = token.length in 1..65_535 && token.all { it.code in 33..126 }
    private fun rejected(reason: ScoutHostedAuthFailure) = ScoutHostedExchange.Rejected(reason)
    private fun randomBytes(count: Int) = ByteArray(count).also(SecureRandom()::nextBytes)
    private fun seed(entropy: (Int) -> ByteArray): String =
        entropy(32).also { require(it.size == 32) }.toByteString().base64Url().trimEnd('=')

    private fun request(url: HttpUrl) = Request.Builder().url(url).header("Accept", "application/json")
    private fun endpoint(origin: String, route: String) = "$origin/$route".toHttpUrl()

    private fun callbackQuery(callback: String): Map<String, String>? {
        if (callback.length > 8_192) return null
        val parsed = try { URI(callback) } catch (_: URISyntaxException) { return null }
        if (parsed.scheme != CALLBACK_SCHEME || parsed.rawAuthority != CALLBACK_HOST || parsed.rawPath != "" ||
            parsed.rawFragment != null) return null
        val query = parsed.rawQuery ?: return null
        val pairs = mutableMapOf<String, String>()
        for (part in query.split('&', limit = 17)) {
            if (pairs.size == 16) return null
            val index = part.indexOf('=')
            if (index <= 0) return null
            val key = decodeQuery(part.substring(0, index)) ?: return null
            val value = decodeQuery(part.substring(index + 1)) ?: return null
            if (pairs.put(key, value) != null) return null
        }
        return pairs
    }

    private fun decodeQuery(value: String): String? = try {
        URLDecoder.decode(value.replace("+", "%2B"), "UTF-8")
    } catch (_: IllegalArgumentException) {
        null
    }

    private fun jsonObject(bytes: ByteArray): JsonObject? {
        if (bytes.size > MAX_REPLY_BYTES) return null
        return try {
            Json.parseToJsonElement(bytes.decodeToString(throwOnInvalidSequence = true)) as? JsonObject
        } catch (_: SerializationException) {
            null
        } catch (_: CharacterCodingException) {
            null
        }
    }

    private fun JsonObject.text(key: String): String? = (this[key] as? JsonPrimitive)?.takeIf { it.isString }?.content
    private fun JsonObject.number(key: String): Double? = (this[key] as? JsonPrimitive)?.takeUnless { it.isString }
        ?.content?.toDoubleOrNull()?.takeIf { it.isFinite() }
}
