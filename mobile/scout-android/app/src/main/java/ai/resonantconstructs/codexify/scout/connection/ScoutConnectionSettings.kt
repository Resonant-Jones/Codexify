package ai.resonantconstructs.codexify.scout.connection

import android.app.Application
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import ai.resonantconstructs.codexify.scout.conversation.ScoutConversationRead
import ai.resonantconstructs.codexify.scout.conversation.ScoutConversationReads
import java.util.UUID
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

internal enum class ScoutSettingsNotice { Valid, Invalid, Saved, ProfileStorage, KeySaved, KeyRemoved, KeyStorage }

internal enum class ScoutHostedNotice {
    BrowserForAccess, BrowserForAccount, BrowserUnavailable, BrowserAttemptLost, Cancelled, AccessRequired, AccessStored,
    AccessConfirmed, AccessFailed, QualificationFailed, AccountFailed, AccountConfirmed, AccountUnconfirmed,
    StorageFailed, AccountAbsent, AccountRemovedUnconfirmed, AccountRevocationAccepted, AccountDenialConfirmed,
    IngressAbsent, IngressRevoked, IngressRevocationUnconfirmed, CredentialReplaced,
}

internal class ScoutConnectionSettingsState {
    var draft by mutableStateOf(emptyProfile())
        private set
    var saved by mutableStateOf<ScoutEndpointProfile?>(null)
        private set
    var repairNeeded by mutableStateOf(false)
        private set
    var storageUnavailable by mutableStateOf(false)
        private set
    var busy by mutableStateOf(false)
        private set
    var notice by mutableStateOf<ScoutSettingsNotice?>(null)
        private set
    var hostedNotice by mutableStateOf<ScoutHostedNotice?>(null)
        private set
    var health by mutableStateOf<ScoutHealthResult?>(null)
        private set

    var credentialGeneration by mutableStateOf(0L)
        private set

    private var revision = 0L
    val hostedProfile get() = saved?.takeIf { it == canonicalProfile(draft) && ScoutHostedAuthProtocol.supports(it) }
    val keyProfile get() = saved?.takeIf { it == canonicalProfile(draft) && it.authenticationMode == ScoutAuthMode.localAPIKey }

    fun start(): Boolean {
        if (busy) return false
        busy = true
        notice = null
        hostedNotice = null
        health = null
        return true
    }

    fun edit(profile: ScoutEndpointProfile) {
        if (repairNeeded || storageUnavailable || profile == draft) return
        draft = profile
        revision++
        notice = null
        hostedNotice = null
        health = null
    }

    fun loaded(result: ScoutProfileLoad) {
        busy = false
        repairNeeded = result is ScoutProfileLoad.Unreadable
        storageUnavailable = result is ScoutProfileLoad.Unavailable
        saved = (result as? ScoutProfileLoad.Loaded)?.profile
        draft = saved ?: emptyProfile()
        revision++
    }

    fun beginRepair() {
        if (busy || !repairNeeded) return
        repairNeeded = false
        draft = emptyProfile()
        revision++
    }

    fun validate(): ScoutEndpointProfile? {
        val identity = ScoutEndpointIdentity.from(draft)
        val hostedPathUnsupported = draft.authenticationMode == ScoutAuthMode.remoteSession &&
            identity?.isHostedOrigin == true && identity.basePath !in listOf("", "/")
        val profile = if (hostedPathUnsupported) null else canonicalProfile(draft)
        notice = if (profile == null) ScoutSettingsNotice.Invalid else ScoutSettingsNotice.Valid
        return profile
    }

    fun saved(profile: ScoutEndpointProfile, result: ScoutProfileSave) {
        busy = false
        when (result) {
            ScoutProfileSave.Saved -> {
                saved = profile
                if (canonicalProfile(draft) == profile) notice = ScoutSettingsNotice.Saved
            }
            ScoutProfileSave.InvalidProfile -> notice = ScoutSettingsNotice.Invalid
            ScoutProfileSave.Unavailable -> notice = ScoutSettingsNotice.ProfileStorage
        }
    }

    class Probe internal constructor(val profile: ScoutEndpointProfile, internal val revision: Long)

    fun beginProbe(): Probe? {
        if (busy || repairNeeded || storageUnavailable) return null
        val tested = validate() ?: return null
        start()
        return Probe(tested, revision)
    }

    fun finishProbe(probe: Probe, result: ScoutHealthResult) {
        busy = false
        if (probe.revision == revision) health = result
    }

    fun finishKey(message: ScoutSettingsNotice) {
        // The storage result may be uncertain after a failed readback.
        credentialGeneration++
        busy = false
        notice = message
    }

    fun hostedStatus(value: ScoutHostedNotice) { hostedNotice = value }

    fun hostedCallbackWithoutAttempt() {
        if (!busy || saved == null) hostedNotice = ScoutHostedNotice.BrowserAttemptLost
    }

    fun finishHosted(value: ScoutHostedNotice, credentialsMayHaveChanged: Boolean = false) {
        hostedNotice = value
        if (credentialsMayHaveChanged) credentialGeneration++
        busy = false
    }

    private companion object {
        fun emptyProfile() = ScoutEndpointProfile(UUID.randomUUID(), "", "",
            ScoutTransport.custom, ScoutAuthMode.localAPIKey)
    }
}

internal class ScoutConnectionSettings(application: Application,
    createTransport: () -> ScoutHttpsReads) : AndroidViewModel(application) {
    constructor(application: Application) : this(application, { ScoutHttpsReads() })

    private val profiles = androidScoutEndpointProfileStore(application)
    private val vault by lazy { androidScoutCredentialVault(application) }
    private val probe by lazy { ScoutGuardianHealthProbe(vault) }
    private val hosted by lazy { ScoutHostedAuthService(createTransport()::hostedAuth) }
    private val reads by lazy { ScoutConversationReads(vault, createTransport()) }
    private var pending: HostedAttempt? = null
    var hostedBrowserURL by mutableStateOf<String?>(null)
        private set
    var hostedWaiting by mutableStateOf(false)
        private set
    val state = ScoutConnectionSettingsState()

    init { reload() }

    fun reload() {
        if (!state.start()) return
        viewModelScope.launch { state.loaded(withContext(Dispatchers.IO) { profiles.load() }) }
    }

    fun save() {
        if (state.busy || state.repairNeeded || state.storageUnavailable) return
        val profile = state.validate() ?: return
        state.start()
        viewModelScope.launch {
            state.saved(profile, withContext(Dispatchers.IO) { profiles.save(profile) })
        }
    }

    fun check() {
        val attempt = state.beginProbe() ?: return
        viewModelScope.launch {
            val result = withContext(Dispatchers.IO) {
                try { probe.check(attempt.profile) }
                catch (error: ScoutCredentialException) { ScoutHealthResult.CustodyFailure(error.reason) }
            }
            state.finishProbe(attempt, result)
        }
    }

    private sealed interface HostedAttempt {
        val profile: ScoutEndpointProfile
        class Access(override val profile: ScoutEndpointProfile,
            val proof: ScoutHostedAuthProtocol.AccessAttempt) : HostedAttempt
        class Account(override val profile: ScoutEndpointProfile,
            val proof: ScoutHostedAuthProtocol.HandoffAttempt) : HostedAttempt
    }

    fun authorizeHostedAccess() {
        val profile = state.hostedProfile ?: return
        val attempt = ScoutHostedAuthProtocol.beginAccess(profile, System.currentTimeMillis()) ?: return
        if (!state.start()) return
        showBrowser(HostedAttempt.Access(profile, attempt), attempt.authorizationURL.toString(), ScoutHostedNotice.BrowserForAccess)
    }

    fun signInHostedAccount() {
        val profile = state.hostedProfile ?: return
        val attempt = ScoutHostedAuthProtocol.beginHandoff(profile, System.currentTimeMillis()) ?: return
        if (!state.start()) return
        viewModelScope.launch {
            val result = onWorker {
                val access = ingress(profile) ?: return@onWorker ScoutHostedNotice.AccessRequired
                if (hosted.qualify(profile, attempt, access.admission) is ScoutHostedAuthResult.Confirmed)
                    ScoutHostedNotice.BrowserForAccount
                else ScoutHostedNotice.QualificationFailed
            }
            if (state.hostedProfile != profile) {
                state.finishHosted(ScoutHostedNotice.Cancelled, credentialsMayHaveChanged = true)
            } else if (result == ScoutHostedNotice.BrowserForAccount) {
                showBrowser(HostedAttempt.Account(profile, attempt), attempt.browserURL.toString(), result)
            } else state.finishHosted(result, credentialsMayHaveChanged = true)
        }
    }

    private fun showBrowser(attempt: HostedAttempt, url: String, notice: ScoutHostedNotice) {
        pending = attempt
        hostedWaiting = true
        state.hostedStatus(notice)
        hostedBrowserURL = url
    }

    fun takeHostedBrowser(): String? = hostedBrowserURL.also { hostedBrowserURL = null }

    fun cancelHostedBrowser(unavailable: Boolean = false) {
        if (pending == null) return
        pending = null
        hostedBrowserURL = null
        hostedWaiting = false
        state.finishHosted(if (unavailable) ScoutHostedNotice.BrowserUnavailable else ScoutHostedNotice.Cancelled,
            credentialsMayHaveChanged = true)
    }

    fun hostedCallback(value: String) {
        val attempt = pending ?: run {
            // A recreated process has no verifier or state to exchange. Do not
            // persist them or disturb an exchange already in progress.
            state.hostedCallbackWithoutAttempt()
            return
        }
        pending = null
        hostedBrowserURL = null
        hostedWaiting = false
        if (state.hostedProfile != attempt.profile) {
            state.finishHosted(ScoutHostedNotice.Cancelled)
            return
        }
        viewModelScope.launch {
            val result = onWorker {
                when (attempt) {
                    is HostedAttempt.Access -> finishAccess(attempt, value)
                    is HostedAttempt.Account -> finishAccount(attempt, value)
                }
            }
            state.finishHosted(result, credentialsMayHaveChanged = true)
        }
    }

    fun checkHostedAccess() {
        val profile = state.hostedProfile ?: return
        val attempt = ScoutHostedAuthProtocol.beginHandoff(profile, System.currentTimeMillis()) ?: return
        if (!state.start()) return
        viewModelScope.launch {
            val result = onWorker {
                val access = ingress(profile) ?: return@onWorker ScoutHostedNotice.AccessRequired
                if (hosted.qualify(profile, attempt, access.admission) is ScoutHostedAuthResult.Confirmed)
                    ScoutHostedNotice.AccessConfirmed else ScoutHostedNotice.QualificationFailed
            }
            state.finishHosted(result, credentialsMayHaveChanged = true)
        }
    }

    fun checkHostedAccount() {
        val profile = state.hostedProfile ?: return
        if (!state.start()) return
        viewModelScope.launch {
            val result = onWorker { checkAccount(profile) }
            state.finishHosted(result, credentialsMayHaveChanged = true)
        }
    }

    fun logoutHostedAccount() {
        val profile = state.hostedProfile ?: return
        if (!state.start()) return
        viewModelScope.launch {
            val result = onWorker {
                val session = vault.loadSession(profile) ?: return@onWorker ScoutHostedNotice.AccountAbsent
                // A failed Access read must not retain the local account session.
                val access = try { vault.loadAccess(profile)?.admission } catch (_: ScoutCredentialException) { null }
                if (!vault.removeSessionIfMatching(profile, session)) return@onWorker ScoutHostedNotice.CredentialReplaced
                if (access == null) return@onWorker ScoutHostedNotice.AccountRemovedUnconfirmed
                when (hosted.logout(profile, session, access)) {
                    ScoutHostedLogoutReceipt.Accepted -> ScoutHostedNotice.AccountRevocationAccepted
                    ScoutHostedLogoutReceipt.ProtectedDenial -> ScoutHostedNotice.AccountDenialConfirmed
                    ScoutHostedLogoutReceipt.Unconfirmed -> ScoutHostedNotice.AccountRemovedUnconfirmed
                }
            }
            state.finishHosted(result, credentialsMayHaveChanged = true)
        }
    }

    fun revokeHostedAccess() {
        val profile = state.hostedProfile ?: return
        if (!state.start()) return
        viewModelScope.launch {
            val result = onWorker {
                val stored = vault.loadAccess(profile) ?: return@onWorker ScoutHostedNotice.IngressAbsent
                if (hosted.revokeIngress(profile, stored) !is ScoutHostedAuthResult.Confirmed) {
                    return@onWorker ScoutHostedNotice.IngressRevocationUnconfirmed
                }
                currentCoroutineContext().ensureActive()
                if (vault.removeAccessIfMatching(profile, stored)) ScoutHostedNotice.IngressRevoked
                else ScoutHostedNotice.CredentialReplaced
            }
            state.finishHosted(result, credentialsMayHaveChanged = true)
        }
    }

    private suspend fun finishAccess(attempt: HostedAttempt.Access, value: String): ScoutHostedNotice {
        val result = hosted.exchangeAccess(attempt.profile, attempt.proof, value) as? ScoutHostedAuthResult.Confirmed
            ?: return ScoutHostedNotice.AccessFailed
        currentCoroutineContext().ensureActive()
        val credential = result.value
        vault.saveAccess(attempt.profile, credential)
        val saved = vault.loadAccess(attempt.profile)
        return if (saved?.admission?.token == credential.admission.token &&
            saved.admission.expiresAtMillis == credential.admission.expiresAtMillis && saved.refreshToken == credential.refreshToken
        ) ScoutHostedNotice.AccessStored else ScoutHostedNotice.StorageFailed
    }

    private suspend fun finishAccount(attempt: HostedAttempt.Account, value: String): ScoutHostedNotice {
        val profile = attempt.profile
        val access = ingress(profile) ?: return ScoutHostedNotice.AccessRequired
        val result = hosted.exchangeSession(profile, attempt.proof, value, access.admission) as? ScoutHostedAuthResult.Confirmed
            ?: return ScoutHostedNotice.AccountFailed
        currentCoroutineContext().ensureActive()
        val account = result.value
        vault.saveSession(profile, account)
        val saved = vault.loadSession(profile)
        if (saved?.token != account.token || saved.userID != account.userID || saved.expiresAtMillis != account.expiresAtMillis) {
            return ScoutHostedNotice.StorageFailed
        }
        return checkAccount(profile)
    }

    private suspend fun ingress(profile: ScoutEndpointProfile): ScoutStoredAccess? {
        val prior = vault.loadAccess(profile) ?: return null
        if (prior.admission.expiresAtMillis > System.currentTimeMillis() + 30_000) return prior
        val renewed = (hosted.refresh(profile, prior) as? ScoutHostedAuthResult.Confirmed)?.value ?: return null
        currentCoroutineContext().ensureActive()
        return renewed.takeIf { vault.replaceAccessIfMatching(profile, prior, it) }
    }

    private suspend fun checkAccount(profile: ScoutEndpointProfile): ScoutHostedNotice {
        if (ingress(profile) == null) return ScoutHostedNotice.AccessRequired
        return if (reads.threads(profile) is ScoutConversationRead.Page) ScoutHostedNotice.AccountConfirmed
        else ScoutHostedNotice.AccountUnconfirmed
    }

    private suspend fun onWorker(operation: suspend () -> ScoutHostedNotice): ScoutHostedNotice = withContext(Dispatchers.IO) {
        try { operation() } catch (_: ScoutCredentialException) { ScoutHostedNotice.StorageFailed }
    }

    fun storeKey(input: String) {
        val key = input.trim()
        if (key.isEmpty()) return
        changeKey(ScoutSettingsNotice.KeySaved) { profile ->
            val scope = ScoutEndpointIdentity.from(profile)!!.scope
            vault.saveLocalKey(profile, ScoutLocalAPIKey(scope, key))
        }
    }

    fun removeKey() = changeKey(ScoutSettingsNotice.KeyRemoved) { vault.removeLocalKey(it) }

    private fun changeKey(success: ScoutSettingsNotice, operation: (ScoutEndpointProfile) -> Unit) {
        val profile = state.keyProfile ?: return
        if (!state.start()) return
        viewModelScope.launch {
            val result = withContext(Dispatchers.IO) {
                try {
                    operation(profile)
                    success
                } catch (_: ScoutCredentialException) {
                    ScoutSettingsNotice.KeyStorage
                }
            }
            state.finishKey(result)
        }
    }
}
