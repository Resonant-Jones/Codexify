package ai.resonantconstructs.codexify.scout

import ai.resonantconstructs.codexify.scout.connection.ScoutConnectionSettings
import ai.resonantconstructs.codexify.scout.connection.ScoutHostedAuthProtocol
import ai.resonantconstructs.codexify.scout.connection.ScoutHttpsReads
import ai.resonantconstructs.codexify.scout.connection.ScoutProfileLoad
import ai.resonantconstructs.codexify.scout.connection.androidScoutCredentialVault
import ai.resonantconstructs.codexify.scout.connection.androidScoutEndpointProfileStore
import android.app.Activity
import android.app.Application
import android.app.Instrumentation
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.util.Base64
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.test.ComposeTimeoutException
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.assertIsEnabled
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.compose.ui.test.onAllNodesWithText
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performScrollTo
import androidx.compose.ui.test.performSemanticsAction
import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.test.core.app.ActivityScenario
import androidx.test.platform.app.InstrumentationRegistry
import java.net.InetAddress
import java.net.InetSocketAddress
import java.net.Proxy
import java.security.MessageDigest
import java.util.concurrent.ConcurrentLinkedQueue
import java.util.concurrent.LinkedBlockingQueue
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicReference
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import okhttp3.HttpUrl
import okhttp3.HttpUrl.Companion.toHttpUrl
import okhttp3.OkHttpClient
import okhttp3.mockwebserver.Dispatcher
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import okhttp3.mockwebserver.RecordedRequest
import okhttp3.mockwebserver.SocketPolicy
import okhttp3.tls.HandshakeCertificates
import okhttp3.tls.HeldCertificate
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Assume.assumeTrue
import org.junit.Rule
import org.junit.Test

class ScoutHostedHandoffDeviceTest {
    @get:Rule
    val compose = createEmptyComposeRule()

    @Test
    fun nativeCallbacksCompleteSeparateHostedAccessAndGuardianLifecycles() {
        val instrumentation = InstrumentationRegistry.getInstrumentation()
        assumeTrue("Requires a disposable API 35 emulator with a fresh Scout profile store",
            InstrumentationRegistry.getArguments().getString("scout_hosted_handoff") == "true" && Build.VERSION.SDK_INT >= 29)
        val application = instrumentation.targetContext.applicationContext as Application
        val profiles = androidScoutEndpointProfileStore(application)
        assertEquals(ScoutProfileLoad.Absent, profiles.load())
        val fixture = HostedFixture()
        val certificate = HeldCertificate.Builder().addSubjectAlternativeName(ISSUER).addSubjectAlternativeName(HOSTED).build()
        val serverTrust = HandshakeCertificates.Builder().heldCertificate(certificate).build()
        val clientTrust = HandshakeCertificates.Builder().addTrustedCertificate(certificate.certificate).build()

        MockWebServer().use { tunnel ->
            tunnel.useHttps(serverTrust.sslSocketFactory(), true)
            tunnel.dispatcher = fixture
            val loopback = InetAddress.getByName("127.0.0.1")
            tunnel.start(loopback, 0)
            val transport = ScoutHttpsReads(OkHttpClient.Builder()
                .proxy(Proxy(Proxy.Type.HTTP, InetSocketAddress(loopback, tunnel.port)))
                .sslSocketFactory(clientTrust.sslSocketFactory(), clientTrust.trustManager), System::currentTimeMillis)
            val binding = FixtureSettingsBinding(application, transport)
            val browser = BrowserIntentCapture()
            application.registerActivityLifecycleCallbacks(binding)
            instrumentation.addMonitor(browser)
            try {
                ActivityScenario.launch(MainActivity::class.java).use { scenario ->
                    click("Connection settings")
                    click("Use hosted Codexify")
                    click("Save profile")
                    awaitText("Profile saved.")
                    val profile = (profiles.load() as ScoutProfileLoad.Loaded).profile
                    assertTrue(ScoutHostedAuthProtocol.supports(profile))
                    val vault = androidScoutCredentialVault(application)
                    try {
                        click("Sign in to Guardian")
                        awaitText("Authorize hosted ingress for this profile to continue.")
                        assertTrue(browser.opened.isEmpty())
                        assertTrue(fixture.calls.isEmpty())

                        val rejected = authorize(browser)
                        val rejectedState = checkNotNull(rejected.queryParameter("state"))
                        val wrongState = (if (rejectedState.first() == 'a') "b" else "a") + rejectedState.drop(1)
                        deliverCallback(scenario, wrongState, ACCESS_CODE)
                        awaitText("Hosted ingress authorization did not finish. Start again.")
                        assertNull(vault.loadAccess(profile))
                        assertTrue(fixture.calls.isEmpty())

                        val access = authorize(browser)
                        fixture.accessLaunch.set(access)
                        deliverCallback(scenario, checkNotNull(access.queryParameter("state")), ACCESS_CODE)
                        awaitText("Hosted ingress credential stored. Sign in to Guardian separately.", fixture)
                        assertTrue(vault.loadAccess(profile)?.admission?.token == ACCESS_TOKEN)
                        assertNull(vault.loadSession(profile))
                        assertEquals(listOf("access-token"), fixture.calls.toList())

                        click("Sign in to Guardian")
                        awaitText(application.getString(R.string.hosted_browser_guardian), fixture)
                        val handoff = browser.next()
                        assertEquals(HOSTED, handoff.host)
                        assertEquals("/login", handoff.encodedPath)
                        assertEquals(fixture.attempt.get(), handoff.queryParameter("scout_attempt"))
                        fixture.accountLaunch.set(handoff)
                        deliverCallback(scenario, checkNotNull(handoff.queryParameter("scout_state")), ACCOUNT_CODE)
                        awaitText("Guardian confirmed an account-scoped thread read.", fixture)
                        assertTrue(vault.loadSession(profile)?.token == ACCOUNT_TOKEN)
                        assertEquals("fixture-account", vault.loadSession(profile)?.userID)
                        assertTrue(vault.loadAccess(profile)?.admission?.token == ACCESS_TOKEN)

                        click("Log out of Guardian")
                        awaitText(application.getString(R.string.hosted_account_denial_confirmed), fixture)
                        assertNull(vault.loadSession(profile))
                        assertTrue(vault.loadAccess(profile)?.admission?.token == ACCESS_TOKEN)

                        click("Revoke hosted ingress")
                        awaitText(application.getString(R.string.hosted_ingress_revoked), fixture)
                        assertNull(vault.loadAccess(profile))
                        assertEquals(listOf("access-token", "qualification", "account-exchange", "protected-read",
                            "account-logout", "protected-denial", "access-revoke"), fixture.calls.toList())
                        assertTrue("Unexpected fixture traffic: ${fixture.unexpected}", fixture.unexpected.isEmpty())
                    } finally {
                        vault.removeSession(profile)
                        vault.removeAccess(profile)
                    }
                }
            } finally {
                instrumentation.removeMonitor(browser)
                application.unregisterActivityLifecycleCallbacks(binding)
            }
        }
    }

    private fun click(label: String) {
        val control = compose.onNodeWithText(label)
        control.performScrollTo().assertIsDisplayed().assertIsEnabled()
            .performSemanticsAction(SemanticsActions.OnClick) { assertTrue(it()) }
    }

    private fun awaitText(label: String, fixture: HostedFixture? = null) {
        try {
            compose.waitUntil(timeoutMillis = 10_000) {
                compose.onAllNodesWithText(label).fetchSemanticsNodes().isNotEmpty()
            }
        } catch (error: ComposeTimeoutException) {
            throw AssertionError("Missing Settings result: $label. Fixture calls=${fixture?.calls}, rejected=${fixture?.unexpected}", error)
        }
    }

    private fun authorize(browser: BrowserIntentCapture): HttpUrl {
        click("Authorize hosted ingress")
        awaitText("Complete hosted ingress authorization in your browser.")
        return browser.next().also {
            assertEquals(ISSUER, it.host)
            assertEquals("/cdn-cgi/access/oauth/authorization", it.encodedPath)
            assertEquals("code", it.queryParameter("response_type"))
            assertEquals("S256", it.queryParameter("code_challenge_method"))
            assertEquals("https://$HOSTED", it.queryParameter("resource"))
            assertEquals(CALLBACK, it.queryParameter("redirect_uri"))
        }
    }

    private fun deliverCallback(scenario: ActivityScenario<MainActivity>, state: String, code: String) {
        val callback = Uri.parse(CALLBACK).buildUpon().appendQueryParameter("state", state)
            .appendQueryParameter("code", code).build()
        scenario.onActivity { activity ->
            activity.startActivity(Intent(Intent.ACTION_VIEW, callback)
                .addCategory(Intent.CATEGORY_BROWSABLE).setPackage(activity.packageName))
        }
    }

    private class BrowserIntentCapture : Instrumentation.ActivityMonitor() {
        val opened = LinkedBlockingQueue<Intent>()

        override fun onStartActivity(intent: Intent): Instrumentation.ActivityResult? {
            if (intent.action != Intent.ACTION_VIEW || intent.data?.scheme == ScoutHostedAuthProtocol.CALLBACK_SCHEME) return null
            opened.add(Intent(intent))
            return Instrumentation.ActivityResult(Activity.RESULT_CANCELED, null)
        }

        fun next(): HttpUrl {
            val intent = checkNotNull(opened.poll(6, TimeUnit.SECONDS)) { "Scout did not launch the browser intent" }
            assertTrue(intent.hasCategory(Intent.CATEGORY_BROWSABLE))
            return checkNotNull(intent.dataString).toHttpUrl().also { assertEquals("https", it.scheme) }
        }
    }

    private class FixtureSettingsBinding(private val application: Application,
        private val transport: ScoutHttpsReads) : Application.ActivityLifecycleCallbacks {
        override fun onActivityPreCreated(activity: Activity, savedInstanceState: Bundle?) {
            if (activity !is MainActivity) return
            val factory = object : ViewModelProvider.Factory {
                override fun <T : ViewModel> create(modelClass: Class<T>): T =
                    checkNotNull(modelClass.cast(ScoutConnectionSettings(application) { transport }))
            }
            ViewModelProvider(activity, factory)[ScoutConnectionSettings::class.java]
        }

        override fun onActivityCreated(activity: Activity, state: Bundle?) = Unit
        override fun onActivityStarted(activity: Activity) = Unit
        override fun onActivityResumed(activity: Activity) = Unit
        override fun onActivityPaused(activity: Activity) = Unit
        override fun onActivityStopped(activity: Activity) = Unit
        override fun onActivitySaveInstanceState(activity: Activity, state: Bundle) = Unit
        override fun onActivityDestroyed(activity: Activity) = Unit
    }

    private class HostedFixture : Dispatcher() {
        val accessLaunch = AtomicReference<HttpUrl>()
        val accountLaunch = AtomicReference<HttpUrl>()
        val attempt = AtomicReference<String>()
        val calls = ConcurrentLinkedQueue<String>()
        val unexpected = ConcurrentLinkedQueue<String>()
        private val loggedOut = AtomicBoolean(false)

        override fun peek() = MockResponse().setSocketPolicy(SocketPolicy.UPGRADE_TO_SSL_AT_END)

        override fun dispatch(request: RecordedRequest): MockResponse {
            if (request.method == "CONNECT") {
                return if (request.requestLine in setOf("CONNECT $ISSUER:443 HTTP/1.1", "CONNECT $HOSTED:443 HTTP/1.1")) {
                    MockResponse().setSocketPolicy(SocketPolicy.UPGRADE_TO_SSL_AT_END)
                } else refuse("tunnel authority")
            }
            val path = request.path.orEmpty()
            val host = request.getHeader("Host") ?: request.getHeader(":authority")
            val authorization = request.getHeader("Authorization")
            val account = request.getHeader("X-Guardian-Account-Session")
            if (request.getHeader("X-API-Key") != null || request.getHeader("Cookie") != null) return refuse("mixed selectors")
            val bearer = "Bearer $ACCESS_TOKEN"
            return when {
                host == ISSUER && request.method == "POST" && path == "/cdn-cgi/access/oauth/token" -> {
                    val form = request.form()
                    val launch = accessLaunch.get() ?: return refuse("Access attempt")
                    if (authorization != null || account != null || form.queryParameter("grant_type") != "authorization_code" ||
                        form.queryParameter("code") != ACCESS_CODE || form.queryParameter("resource") != "https://$HOSTED" ||
                        form.queryParameter("redirect_uri") != CALLBACK ||
                        form.queryParameter("client_id") != launch.queryParameter("client_id") ||
                        pkce(form.queryParameter("code_verifier")) != launch.queryParameter("code_challenge")) return refuse("Access exchange")
                    reply("access-token", """{"token_type":"Bearer","access_token":"$ACCESS_TOKEN","refresh_token":"fixture-refresh","expires_in":3600}""")
                }
                host == HOSTED && request.method == "PUT" && path.startsWith("/api/auth/scout/qualification/") -> {
                    if (authorization != bearer || account != null) return refuse("qualification selectors")
                    val id = path.substringAfterLast('/')
                    attempt.set(id)
                    reply("qualification", """{"attempt_id":"$id","stages":{}}""")
                        .setHeader(ScoutHostedAuthProtocol.ADMISSION_HEADER, "edge-consumed")
                }
                host == HOSTED && request.method == "POST" && path == "/api/auth/scout/exchange" -> {
                    val launch = accountLaunch.get() ?: return refuse("Guardian attempt")
                    val payload = Json.parseToJsonElement(request.body.readUtf8()).jsonObject
                    if (authorization != bearer || account != null ||
                        request.getHeader(ScoutHostedAuthProtocol.ATTEMPT_HEADER) != attempt.get() ||
                        payload["code"]?.jsonPrimitive?.content != ACCOUNT_CODE ||
                        pkce(payload["verifier"]?.jsonPrimitive?.content) != launch.queryParameter("scout_challenge")) return refuse("Guardian exchange")
                    val expires = System.currentTimeMillis() / 1_000 + 3_600
                    reply("account-exchange", """{"token":"$ACCOUNT_TOKEN","user_id":"fixture-account","expires_at":$expires}""")
                        .setHeader(ScoutHostedAuthProtocol.SESSION_HEADER, "true")
                }
                host == HOSTED && request.method == "GET" && path == "/api/chat/threads?limit=50&offset=0" -> {
                    if (authorization != bearer || account != ACCOUNT_TOKEN || loggedOut.get()) return refuse("protected read selectors")
                    reply("protected-read", """{"ok":true,"threads":[],"has_more":false}""")
                }
                host == HOSTED && request.method == "POST" && path == "/api/auth/logout" -> {
                    if (authorization != bearer || account != ACCOUNT_TOKEN) return refuse("logout selectors")
                    loggedOut.set(true)
                    reply("account-logout", """{"ok":true}""")
                }
                host == HOSTED && request.method == "GET" && path == "/api/chat/threads" -> {
                    if (authorization != bearer || account != ACCOUNT_TOKEN || !loggedOut.get()) return refuse("denial selectors")
                    reply("protected-denial", "{}").setResponseCode(401)
                        .setHeader(ScoutHostedAuthProtocol.ADMISSION_HEADER, "edge-consumed")
                }
                host == ISSUER && request.method == "POST" && path == "/cdn-cgi/access/oauth/revoke" -> {
                    val form = request.form()
                    if (authorization != null || account != null || !loggedOut.get() ||
                        form.queryParameter("token") != "fixture-refresh" ||
                        form.queryParameter("token_type_hint") != "refresh_token") return refuse("Access revocation")
                    reply("access-revoke", "{}")
                }
                else -> refuse("route: ${request.method} $host ${path.substringBefore('?')}")
            }
        }

        private fun RecordedRequest.form() = "https://fixture.invalid/?${body.readUtf8()}".toHttpUrl()

        private fun pkce(verifier: String?): String? {
            if (verifier == null) return null
            val digest = MessageDigest.getInstance("SHA-256").digest(verifier.encodeToByteArray())
            return Base64.encodeToString(digest, Base64.NO_PADDING or Base64.NO_WRAP or Base64.URL_SAFE)
        }

        private fun reply(label: String, body: String): MockResponse {
            calls.add(label)
            return MockResponse().setHeader("Content-Type", "application/json").setBody(body)
        }

        private fun refuse(label: String): MockResponse {
            unexpected.add(label)
            return MockResponse().setResponseCode(400)
        }
    }

    private companion object {
        const val HOSTED = "preview.codexify.space"
        const val ISSUER = "resonant-constructs.cloudflareaccess.com"
        const val CALLBACK = "${ScoutHostedAuthProtocol.CALLBACK_SCHEME}://${ScoutHostedAuthProtocol.CALLBACK_HOST}"
        const val ACCESS_CODE = "fixture-access-code"
        val ACCOUNT_CODE = "c".repeat(43)
        const val ACCESS_TOKEN = "fixture-access"
        const val ACCOUNT_TOKEN = "fixture-guardian"
    }
}
