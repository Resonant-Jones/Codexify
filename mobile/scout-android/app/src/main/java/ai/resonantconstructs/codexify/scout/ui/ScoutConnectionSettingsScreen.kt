package ai.resonantconstructs.codexify.scout.ui

import android.content.ActivityNotFoundException
import android.content.Intent
import android.net.Uri
import ai.resonantconstructs.codexify.scout.R
import ai.resonantconstructs.codexify.scout.connection.ScoutHostedAuthProtocol
import ai.resonantconstructs.codexify.scout.connection.ScoutHostedNotice
import ai.resonantconstructs.codexify.scout.connection.ScoutHttpsReads
import ai.resonantconstructs.codexify.scout.connection.ScoutAuthFailure
import ai.resonantconstructs.codexify.scout.connection.ScoutAuthMode
import ai.resonantconstructs.codexify.scout.connection.ScoutConnectionSettings
import ai.resonantconstructs.codexify.scout.connection.ScoutHealthResult
import ai.resonantconstructs.codexify.scout.connection.ScoutSettingsNotice
import ai.resonantconstructs.codexify.scout.connection.ScoutTransport
import ai.resonantconstructs.codexify.scout.connection.workspaceScope
import ai.resonantconstructs.codexify.scout.design.ScoutAppearance
import ai.resonantconstructs.codexify.scout.design.scoutAccentFromText
import ai.resonantconstructs.codexify.scout.design.scoutAccentText
import ai.resonantconstructs.codexify.scout.design.scoutDefaultAccent
import ai.resonantconstructs.codexify.scout.design.scoutSpacing
import ai.resonantconstructs.codexify.scout.conversation.ScoutConversationBrowser
import androidx.activity.compose.BackHandler
import ai.resonantconstructs.codexify.scout.library.ScoutLibraryModel
import androidx.compose.foundation.background
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.key
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.saveable.rememberSaveableStateHolder
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.Alignment
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp

internal enum class ScoutRoute { Guardian, Feed, Library, Spaces }

@Composable
internal fun ScoutConnectionRoot(model: ScoutConnectionSettings, conversations: ScoutConversationBrowser,
    library: ScoutLibraryModel, appearance: ScoutAppearance, createStatusTransport: () -> ScoutHttpsReads = { ScoutHttpsReads() }) {
    var route by rememberSaveable { mutableStateOf(ScoutRoute.Guardian) }
    var auxiliary by rememberSaveable { mutableStateOf<ScoutAuxiliary?>(null) }
    var auxiliaryBack by rememberSaveable { mutableStateOf(R.string.connection_back) }
    val saved = model.state.saved
    val profile = saved.takeUnless { model.state.busy }
    val generation = model.state.credentialGeneration
    val scope = saved.workspaceScope(generation)
    val workspace = key(scope) { rememberSaveableStateHolder() }
    val transcriptScroll = key(scope, conversations.state.thread?.id) { rememberLazyListState() }

    fun openAuxiliary(destination: ScoutAuxiliary) {
        auxiliaryBack = if (route == ScoutRoute.Guardian && conversations.state.thread == null &&
            conversations.state.composer.current?.text.isNullOrEmpty()) R.string.connection_back else R.string.inspector_close
        auxiliary = destination
    }

    fun leaveWorkspace() {
        workspace.removeState(route.name)
        library.leave()
        route = ScoutRoute.Guardian
    }

    fun closeAuxiliary() {
        if (auxiliary == ScoutAuxiliary.Settings) {
            if (model.hostedWaiting) model.cancelHostedBrowser()
            if (model.state.busy) return
        }
        auxiliary = null
    }

    BackHandler(auxiliary != null || route != ScoutRoute.Guardian || conversations.state.thread != null) {
        if (auxiliary != null) {
            closeAuxiliary()
            return@BackHandler
        }
        if (route == ScoutRoute.Guardian && conversations.state.turnsWorking) return@BackHandler
        if (route == ScoutRoute.Library && library.previewResource != null) library.closePreview()
        else if (route == ScoutRoute.Guardian && conversations.state.thread != null) {
            conversations.closeThread()
        } else leaveWorkspace()
    }

    LaunchedEffect(route, scope, auxiliary) {
        val connectsHere = auxiliary == null && (route == ScoutRoute.Guardian || route == ScoutRoute.Feed)
        if (!connectsHere && conversations.state.profile != null && !conversations.state.active(saved, generation)) {
            conversations.exit()
        }
        if (auxiliary != null) {
            if (!library.active(saved, generation)) library.leave()
        } else when (route) {
            ScoutRoute.Guardian -> if (saved == null) conversations.exit() else conversations.connect(saved, generation)
            ScoutRoute.Feed -> {
                if (saved == null) conversations.exit() else {
                    conversations.connect(saved, generation, loadConversation = false)
                    if (conversations.state.feed == null && !conversations.state.feedLoading) conversations.loadFeed()
                }
            }
            ScoutRoute.Library -> library.activate(saved, generation)
            ScoutRoute.Spaces -> Unit
        }
    }

    LaunchedEffect(model.state.hostedNotice) {
        if (model.state.hostedNotice == ScoutHostedNotice.BrowserAttemptLost) openAuxiliary(ScoutAuxiliary.Settings)
    }

    when (auxiliary) {
        ScoutAuxiliary.Settings -> ScoutConnectionSettingsScreen(model, appearance, auxiliaryBack, ::closeAuxiliary)
        ScoutAuxiliary.Server -> key(profile.workspaceScope(generation)) {
            ScoutServerStatusScreen(profile, createStatusTransport, auxiliaryBack, ::closeAuxiliary)
        }
        null -> workspace.SaveableStateProvider(route.name) {
            val openAuxiliary: (ScoutAuxiliary) -> Unit = ::openAuxiliary
            when (route) {
                ScoutRoute.Spaces -> ScoutSpacesScreen(onHome = ::leaveWorkspace, onAuxiliary = openAuxiliary)
                ScoutRoute.Feed -> ScoutGuardianFeedScreen(conversations, profile, generation,
                    onHome = ::leaveWorkspace, onAuxiliary = openAuxiliary,
                    onThread = {
                        conversations.openFeedThread(it)
                        if (conversations.state.thread?.id == it.id) {
                            workspace.removeState(route.name)
                            route = ScoutRoute.Guardian
                        }
                    })
                ScoutRoute.Library -> ScoutLibraryScreen(library, profile, generation,
                    onBack = ::leaveWorkspace, onAuxiliary = openAuxiliary)
                ScoutRoute.Guardian -> ScoutConversationScreen(conversations, profile, generation, transcriptScroll,
                    onNavigate = { destination -> route = destination }, onAuxiliary = openAuxiliary)
            }
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun ScoutConnectionSettingsScreen(model: ScoutConnectionSettings, appearance: ScoutAppearance,
    backLabel: Int, onBack: () -> Unit) {
    val context = LocalContext.current
    LaunchedEffect(model.hostedBrowserURL) {
        val url = model.takeHostedBrowser() ?: return@LaunchedEffect
        try {
            context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)).addCategory(Intent.CATEGORY_BROWSABLE))
        } catch (_: ActivityNotFoundException) {
            model.cancelHostedBrowser(unavailable = true)
        } catch (_: SecurityException) {
            model.cancelHostedBrowser(unavailable = true)
        }
    }
    val state = model.state
    val draft = state.draft
    val enabled = !state.busy
    val colors = MaterialTheme.colorScheme
    Box(
        Modifier.fillMaxSize().background(colors.background).safeDrawingPadding(),
        contentAlignment = Alignment.TopCenter,
    ) {
        Column(
            modifier = Modifier.widthIn(max = 600.dp).fillMaxWidth().verticalScroll(rememberScrollState()).padding(scoutSpacing),
            verticalArrangement = Arrangement.spacedBy(scoutSpacing),
        ) {
            TextButton(onClick = onBack) { Text(stringResource(backLabel)) }
            Text(stringResource(R.string.connection_settings), color = colors.onSurface,
                style = MaterialTheme.typography.headlineMedium, modifier = Modifier.semantics { heading() })
            AccentSettings(appearance)
            when {
                state.repairNeeded -> {
                    Status(stringResource(R.string.profile_unreadable))
                    Button(enabled = enabled, onClick = state::beginRepair) { Text(stringResource(R.string.profile_replace)) }
                }
                state.storageUnavailable -> {
                    Status(stringResource(R.string.profile_unavailable))
                    Button(enabled = enabled, onClick = model::reload) { Text(stringResource(R.string.connection_retry)) }
                }
                else -> {
                    OutlinedTextField(draft.name, { state.edit(draft.copy(name = it)) }, Modifier.fillMaxWidth(),
                        enabled = enabled, label = { Text(stringResource(R.string.profile_name)) }, singleLine = true)
                    OutlinedTextField(draft.baseURL, { state.edit(draft.copy(baseURL = it)) }, Modifier.fillMaxWidth(),
                        enabled = enabled, label = { Text(stringResource(R.string.profile_url)) }, singleLine = true,
                        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri, autoCorrectEnabled = false))
                    Choice(stringResource(R.string.profile_transport), draft.transport, ScoutTransport.values(),
                        enabled, { stringResource(it.label) }) { state.edit(draft.copy(transport = it)) }
                    Choice(stringResource(R.string.profile_mode), draft.authenticationMode, ScoutAuthMode.values(),
                        enabled, { stringResource(it.label) }) { state.edit(draft.copy(authenticationMode = it)) }
                    if (draft.authenticationMode == ScoutAuthMode.remoteSession && !ScoutHostedAuthProtocol.supports(draft))
                        Status(stringResource(R.string.profile_remote_pending))
                    OutlinedButton(enabled = enabled, onClick = {
                        state.edit(draft.copy(name = "Hosted Codexify", baseURL = "https://preview.codexify.space",
                            transport = ScoutTransport.custom, authenticationMode = ScoutAuthMode.remoteSession))
                    }) { Text(stringResource(R.string.profile_hosted)) }
                    Button(enabled = enabled, onClick = model::save) { Text(stringResource(R.string.profile_save)) }
                    FlowRow(horizontalArrangement = Arrangement.spacedBy(scoutSpacing)) {
                        TextButton(enabled = enabled, onClick = { state.validate() }) { Text(stringResource(R.string.profile_validate)) }
                        TextButton(enabled = enabled, onClick = model::check) { Text(stringResource(R.string.profile_test)) }
                    }
                    val keyProfile = state.keyProfile
                    if (keyProfile != null) {
                        var key by remember(keyProfile) { mutableStateOf("") }
                        OutlinedTextField(key, { key = it }, Modifier.fillMaxWidth(),
                            enabled = enabled, label = { Text(stringResource(R.string.profile_key)) },
                            singleLine = true, visualTransformation = PasswordVisualTransformation(),
                            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password))
                        FlowRow(horizontalArrangement = Arrangement.spacedBy(scoutSpacing)) {
                            OutlinedButton(enabled = enabled && key.isNotBlank(), onClick = {
                                model.storeKey(key)
                                key = ""
                            }) { Text(stringResource(R.string.profile_key_save)) }
                            TextButton(enabled = enabled, onClick = {
                                model.removeKey()
                                key = ""
                            }) { Text(stringResource(R.string.profile_key_remove)) }
                        }
                    }
                    if (state.hostedProfile != null) HostedAuthenticationControls(model, enabled)
                    else if (ScoutHostedAuthProtocol.supports(draft)) Status(stringResource(R.string.hosted_save_profile))
                    if (state.busy && !model.hostedWaiting) Status(stringResource(R.string.connection_working))
                    state.hostedNotice?.let { Status(stringResource(it.label)) }
                    state.notice?.let { Status(stringResource(it.label)) }
                    state.health?.let { Status(healthMessage(it)) }
                }
            }
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun AccentSettings(appearance: ScoutAppearance) {
    val value = appearance.accent
    var input by remember(value) { mutableStateOf(scoutAccentText(value)) }
    val parsed = scoutAccentFromText(input)
    Text(stringResource(R.string.appearance_title), style = MaterialTheme.typography.titleMedium,
        modifier = Modifier.semantics { heading() })
    OutlinedTextField(input, { input = it.take(12) }, Modifier.fillMaxWidth(), singleLine = true,
        label = { Text(stringResource(R.string.appearance_accent)) },
        keyboardOptions = KeyboardOptions(autoCorrectEnabled = false),
        isError = parsed == null,
        supportingText = if (parsed == null) ({ Text(stringResource(R.string.appearance_invalid_accent)) }) else null)
    FlowRow(horizontalArrangement = Arrangement.spacedBy(scoutSpacing)) {
        TextButton(enabled = parsed != null && parsed != value, onClick = {
            parsed?.let(appearance::changeAccent)
        }) { Text(stringResource(R.string.appearance_apply)) }
        TextButton(enabled = value != scoutDefaultAccent || input != scoutAccentText(scoutDefaultAccent), onClick = {
            appearance.changeAccent(scoutDefaultAccent)
            input = scoutAccentText(scoutDefaultAccent)
        }) { Text(stringResource(R.string.appearance_reset)) }
    }
}

@Composable
private fun HostedAuthenticationControls(model: ScoutConnectionSettings, enabled: Boolean) {
    Text(stringResource(R.string.hosted_auth_title), style = MaterialTheme.typography.titleMedium,
        modifier = Modifier.semantics { heading() })
    OutlinedButton(enabled = enabled, onClick = model::authorizeHostedAccess) {
        Text(stringResource(R.string.hosted_authorize_ingress))
    }
    TextButton(enabled = enabled, onClick = model::checkHostedAccess) { Text(stringResource(R.string.hosted_check_ingress)) }
    OutlinedButton(enabled = enabled, onClick = model::signInHostedAccount) {
        Text(stringResource(R.string.hosted_sign_in_guardian))
    }
    TextButton(enabled = enabled, onClick = model::checkHostedAccount) { Text(stringResource(R.string.hosted_check_account)) }
    TextButton(enabled = enabled, onClick = model::logoutHostedAccount) { Text(stringResource(R.string.hosted_logout_account)) }
    TextButton(enabled = enabled, onClick = model::revokeHostedAccess) { Text(stringResource(R.string.hosted_revoke_ingress)) }
    if (model.hostedWaiting) {
        TextButton(onClick = { model.cancelHostedBrowser() }) { Text(stringResource(R.string.hosted_cancel)) }
    }
}

@Composable
private fun <T> Choice(
    title: String, selected: T, choices: Array<T>, enabled: Boolean,
    label: @Composable (T) -> String, select: (T) -> Unit,
) {
    var expanded by remember { mutableStateOf(false) }
    Column {
        Text(title, color = MaterialTheme.colorScheme.onSurfaceVariant)
        Box {
            OutlinedButton(onClick = { expanded = true }, enabled = enabled) { Text(label(selected)) }
            DropdownMenu(expanded = expanded, onDismissRequest = { expanded = false }) {
                choices.forEach { value ->
                    DropdownMenuItem(text = { Text(label(value)) }, enabled = enabled, onClick = {
                        select(value)
                        expanded = false
                    })
                }
            }
        }
    }
}

@Composable
private fun Status(text: String) {
    Text(text, color = MaterialTheme.colorScheme.onSurfaceVariant,
        modifier = Modifier.semantics { liveRegion = LiveRegionMode.Polite })
}

@Composable
private fun healthMessage(result: ScoutHealthResult): String = when (result) {
    is ScoutHealthResult.Reachable -> stringResource(R.string.health_reachable)
    is ScoutHealthResult.Denied -> stringResource(R.string.health_denied, result.status)
    is ScoutHealthResult.UnexpectedStatus -> stringResource(R.string.health_unexpected, result.status)
    is ScoutHealthResult.InvalidConnection -> when (result.reason) {
        ScoutAuthFailure.SessionRequired, ScoutAuthFailure.ExpiredSession -> stringResource(R.string.health_session_required)
        ScoutAuthFailure.AccessRequired, ScoutAuthFailure.ExpiredAccess -> stringResource(R.string.health_access_required)
        else -> stringResource(R.string.profile_invalid)
    }
    is ScoutHealthResult.CustodyFailure -> stringResource(R.string.profile_key_storage)
    ScoutHealthResult.InvalidResponse -> stringResource(R.string.health_invalid)
    ScoutHealthResult.Unavailable -> stringResource(R.string.health_unavailable)
}

private val ScoutTransport.label get() = when (this) {
    ScoutTransport.tailscale -> R.string.profile_tailscale
    ScoutTransport.localNetwork -> R.string.profile_local_network
    ScoutTransport.custom -> R.string.profile_custom
}
private val ScoutAuthMode.label get() = when (this) {
    ScoutAuthMode.localAPIKey -> R.string.profile_local_key
    ScoutAuthMode.remoteSession -> R.string.profile_remote_session
}
private val ScoutSettingsNotice.label get() = when (this) {
    ScoutSettingsNotice.Valid -> R.string.profile_valid
    ScoutSettingsNotice.Invalid -> R.string.profile_invalid
    ScoutSettingsNotice.Saved -> R.string.profile_saved
    ScoutSettingsNotice.ProfileStorage -> R.string.profile_unavailable
    ScoutSettingsNotice.KeySaved -> R.string.profile_key_saved
    ScoutSettingsNotice.KeyRemoved -> R.string.profile_key_removed
    ScoutSettingsNotice.KeyStorage -> R.string.profile_key_storage
}

private val ScoutHostedNotice.label get() = when (this) {
    ScoutHostedNotice.BrowserForAccess -> R.string.hosted_browser_access
    ScoutHostedNotice.BrowserForAccount -> R.string.hosted_browser_guardian
    ScoutHostedNotice.BrowserUnavailable -> R.string.hosted_browser_unavailable
    ScoutHostedNotice.BrowserAttemptLost -> R.string.hosted_browser_attempt_lost
    ScoutHostedNotice.Cancelled -> R.string.hosted_cancelled
    ScoutHostedNotice.AccessRequired -> R.string.hosted_access_required
    ScoutHostedNotice.AccessStored -> R.string.hosted_access_stored
    ScoutHostedNotice.AccessConfirmed -> R.string.hosted_access_confirmed
    ScoutHostedNotice.AccessFailed -> R.string.hosted_access_failed
    ScoutHostedNotice.QualificationFailed -> R.string.hosted_qualification_failed
    ScoutHostedNotice.AccountFailed -> R.string.hosted_account_failed
    ScoutHostedNotice.AccountConfirmed -> R.string.hosted_account_confirmed
    ScoutHostedNotice.AccountUnconfirmed -> R.string.hosted_account_unconfirmed
    ScoutHostedNotice.StorageFailed -> R.string.hosted_storage_failed
    ScoutHostedNotice.AccountAbsent -> R.string.hosted_account_absent
    ScoutHostedNotice.AccountRemovedUnconfirmed -> R.string.hosted_account_removed_unconfirmed
    ScoutHostedNotice.AccountRevocationAccepted -> R.string.hosted_account_revocation_accepted
    ScoutHostedNotice.AccountDenialConfirmed -> R.string.hosted_account_denial_confirmed
    ScoutHostedNotice.IngressAbsent -> R.string.hosted_ingress_absent
    ScoutHostedNotice.IngressRevoked -> R.string.hosted_ingress_revoked
    ScoutHostedNotice.IngressRevocationUnconfirmed -> R.string.hosted_ingress_revocation_unconfirmed
    ScoutHostedNotice.CredentialReplaced -> R.string.hosted_credential_replaced
}
