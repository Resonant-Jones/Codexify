package ai.resonantconstructs.codexify.scout.ui

import ai.resonantconstructs.codexify.scout.R
import ai.resonantconstructs.codexify.scout.connection.ScoutEndpointProfile
import ai.resonantconstructs.codexify.scout.conversation.ScoutShortcutResult
import ai.resonantconstructs.codexify.scout.conversation.ScoutShortcutThread
import ai.resonantconstructs.codexify.scout.conversation.ScoutShortcutThreadPage
import ai.resonantconstructs.codexify.scout.conversation.ScoutThreadShortcut
import ai.resonantconstructs.codexify.scout.conversation.ScoutThreadShortcuts
import ai.resonantconstructs.codexify.scout.design.scoutSpacing
import android.app.Activity
import android.app.KeyguardManager
import android.content.ActivityNotFoundException
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

private class ShortcutConfirmation(val scope: ScoutThreadShortcuts.Scope, val generation: Long, val title: String)
private enum class ShortcutNotice { AuthenticationRequired, CredentialRequired, Cancelled, Changed, Unavailable, Unconfirmed }

@Suppress("DEPRECATION") // Platform credential confirmation supports the app's API 23 minimum.
@Composable
internal fun ScoutThreadShortcutDialog(action: ScoutThreadShortcut, client: ScoutThreadShortcuts,
    profile: ScoutEndpointProfile?, generation: Long, busy: Boolean, dismiss: () -> Unit) {
    val manager = LocalContext.current.getSystemService(KeyguardManager::class.java)
    val create = action == ScoutThreadShortcut.Create
    val selectedProfile by rememberUpdatedState(profile)
    val selectedGeneration by rememberUpdatedState(generation)
    val connectionBusy by rememberUpdatedState(busy)
    val scope = rememberCoroutineScope()
    val devicePrompt = stringResource(R.string.shortcut_device_prompt)
    var title by remember { mutableStateOf("") }
    var working by remember { mutableStateOf(false) }
    var confirmation by remember { mutableStateOf<ShortcutConfirmation?>(null) }
    var notice by remember { mutableStateOf<ShortcutNotice?>(null) }
    var page by remember { mutableStateOf<ScoutShortcutThreadPage?>(null) }
    var receiptScope by remember { mutableStateOf<Pair<ScoutEndpointProfile, Long>?>(null) }
    var thread by remember { mutableStateOf<ScoutShortcutThread?>(null) }

    fun current(ticket: ShortcutConfirmation): Boolean =
        !connectionBusy && selectedProfile == ticket.scope.profile && selectedGeneration == ticket.generation

    val confirmDevice = rememberLauncherForActivityResult(ActivityResultContracts.StartActivityForResult()) { result ->
        val ticket = confirmation ?: return@rememberLauncherForActivityResult
        confirmation = null
        if (result.resultCode != Activity.RESULT_OK || manager?.isDeviceLocked != false) {
            notice = ShortcutNotice.Cancelled
            working = false
        } else if (!current(ticket)) {
            notice = ShortcutNotice.Changed
            working = false
        } else {
            scope.launch {
                val received = withContext(Dispatchers.IO) {
                    if (create) client.create(ticket.scope, ticket.title) else client.list(ticket.scope)
                }
                working = false
                if (!current(ticket)) {
                    notice = ShortcutNotice.Changed
                    return@launch
                }
                when (received) {
                    is ScoutShortcutResult.Confirmed -> {
                        receiptScope = ticket.scope.profile to ticket.generation
                        when (val value = received.value) {
                            is ScoutShortcutThreadPage -> page = value
                            is ScoutShortcutThread -> thread = value
                        }
                    }
                    ScoutShortcutResult.SelectionChanged -> notice = ShortcutNotice.Changed
                    ScoutShortcutResult.Unavailable -> notice = ShortcutNotice.Unavailable
                    ScoutShortcutResult.WriteUnconfirmed -> notice = ShortcutNotice.Unconfirmed
                }
            }
        }
    }

    val receiptCurrent = receiptScope?.let { it.first == profile && it.second == generation && !busy } == true
    val finished = page != null || thread != null || notice == ShortcutNotice.Unconfirmed
    AlertDialog(
        onDismissRequest = { if (!working) dismiss() },
        title = { Text(stringResource(if (create) R.string.shortcut_create else R.string.shortcut_list)) },
        text = {
            LazyColumn(Modifier.heightIn(max = 420.dp), verticalArrangement = Arrangement.spacedBy(scoutSpacing / 2)) {
                if (profile == null) item { Text(stringResource(R.string.shortcut_no_profile)) }
                else item { Text(stringResource(R.string.shortcut_target, profile.name, profile.baseURL)) }
                if (create && !finished) item {
                    OutlinedTextField(title, { title = it.take(1_024) }, singleLine = true, enabled = !working && !busy,
                        label = { Text(stringResource(R.string.shortcut_thread_title)) })
                }
                if (working) item { LinearProgressIndicator() }
                (if (receiptScope != null && !receiptCurrent) ShortcutNotice.Changed else notice)?.let {
                    item { Text(stringResource(it.label)) }
                }
                page.takeIf { receiptCurrent }?.let { confirmed ->
                    if (confirmed.rows.isEmpty()) item { Text(stringResource(R.string.shortcut_no_threads)) }
                    items(confirmed.rows, key = { it.id }) { row ->
                        Text(row.title ?: stringResource(R.string.thread_untitled, row.id))
                    }
                    if (confirmed.mayHaveMore) item { Text(stringResource(R.string.shortcut_more_threads)) }
                }
                thread.takeIf { receiptCurrent }?.let { confirmed ->
                    item { Text(stringResource(R.string.shortcut_thread_available, confirmed.title
                        ?: stringResource(R.string.thread_untitled, confirmed.id))) }
                }
            }
        },
        confirmButton = {
            TextButton(enabled = !busy && !working && !finished && profile != null && (!create || title.isNotBlank()),
                onClick = {
                    val endpoint = selectedProfile ?: return@TextButton
                    if (working || connectionBusy) return@TextButton
                    val intent = if (manager?.isDeviceSecure == true)
                        manager.createConfirmDeviceCredentialIntent(devicePrompt, null) else null
                    if (intent == null) {
                        notice = ShortcutNotice.AuthenticationRequired
                        return@TextButton
                    }
                    val capturedGeneration = selectedGeneration
                    val capturedTitle = title.trim()
                    working = true
                    notice = null
                    scope.launch {
                        val credential = withContext(Dispatchers.IO) { client.capture(endpoint) }
                        if (credential == null) {
                            notice = ShortcutNotice.CredentialRequired
                            working = false
                            return@launch
                        }
                        val ticket = ShortcutConfirmation(credential, capturedGeneration, capturedTitle)
                        if (!current(ticket)) {
                            notice = ShortcutNotice.Changed
                            working = false
                            return@launch
                        }
                        confirmation = ticket
                        try {
                            confirmDevice.launch(intent)
                        } catch (_: ActivityNotFoundException) {
                            confirmation = null
                            notice = ShortcutNotice.AuthenticationRequired
                            working = false
                        } catch (_: SecurityException) {
                            confirmation = null
                            notice = ShortcutNotice.AuthenticationRequired
                            working = false
                        }
                    }
                }) { Text(stringResource(R.string.shortcut_confirm)) }
        },
        dismissButton = { TextButton(enabled = !working, onClick = dismiss) { Text(stringResource(R.string.inspector_close)) } },
    )
}

private val ShortcutNotice.label get() = when (this) {
    ShortcutNotice.AuthenticationRequired -> R.string.shortcut_device_required
    ShortcutNotice.CredentialRequired -> R.string.shortcut_credential_required
    ShortcutNotice.Cancelled -> R.string.shortcut_cancelled
    ShortcutNotice.Changed -> R.string.shortcut_selection_changed
    ShortcutNotice.Unavailable -> R.string.shortcut_read_unavailable
    ShortcutNotice.Unconfirmed -> R.string.shortcut_write_unconfirmed
}
