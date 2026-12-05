package ai.resonantconstructs.codexify.scout.ui

import ai.resonantconstructs.codexify.scout.R
import ai.resonantconstructs.codexify.scout.connection.ScoutEndpointProfile
import ai.resonantconstructs.codexify.scout.conversation.ScoutConversationBrowser
import ai.resonantconstructs.codexify.scout.conversation.ScoutConversationRead
import ai.resonantconstructs.codexify.scout.conversation.ScoutMessage
import ai.resonantconstructs.codexify.scout.conversation.ScoutSavedWidgetReceipt
import ai.resonantconstructs.codexify.scout.conversation.ScoutTurnWrite
import ai.resonantconstructs.codexify.scout.conversation.ScoutWidgetDestination
import ai.resonantconstructs.codexify.scout.conversation.ScoutWidgetSource
import ai.resonantconstructs.codexify.scout.design.scoutSpacing
import ai.resonantconstructs.codexify.scout.library.ScoutLibraryResource
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.FilterChip
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.launch

@Composable
internal fun ScoutWidgetSaveDialog(browser: ScoutConversationBrowser, profile: ScoutEndpointProfile,
    generation: Long, message: ScoutMessage, source: ScoutWidgetSource, initialName: String, dismiss: () -> Unit) {
    val defaultName = initialName.ifBlank { stringResource(R.string.widget_title) }
    var name by remember(source) { mutableStateOf(defaultName) }
    var targets by remember(source) { mutableStateOf<List<ScoutLibraryResource>>(emptyList()) }
    var target by remember(source) { mutableStateOf<ScoutLibraryResource?>(null) }
    var offset by remember(source) { mutableStateOf<Long?>(0L) }
    var next by remember(source) { mutableStateOf<Long?>(null) }
    var listingUnavailable by remember(source) { mutableStateOf(false) }
    var submitting by remember(source) { mutableStateOf(false) }
    var result by remember(source) { mutableStateOf<ScoutTurnWrite<ScoutSavedWidgetReceipt>?>(null) }
    val scope = rememberCoroutineScope()

    LaunchedEffect(profile, generation, source, offset) {
        val requested = offset ?: return@LaunchedEffect
        val page = browser.widgetTargets(profile, requested) as? ScoutConversationRead.Page
        if (page == null) {
            listingUnavailable = true
            next = null
        } else {
            targets = (targets + page.value.items).distinctBy { it.id }
            next = page.value.next
        }
        offset = null
    }

    val selected = target
    val editable = !submitting && result == null
    val nameText = name.trim()
    val validName = nameText.isNotBlank() && nameText.codePointCount(0, nameText.length) <= 255
    AlertDialog(
        onDismissRequest = { if (!submitting) dismiss() },
        title = { Text(stringResource(R.string.widget_save_title)) },
        text = {
            LazyColumn(Modifier.heightIn(max = 420.dp), verticalArrangement = Arrangement.spacedBy(scoutSpacing / 2)) {
                item {
                    FilterChip(selected = selected == null, enabled = editable, onClick = { target = null },
                        label = { Text(stringResource(R.string.widget_save_new)) })
                }
                if (selected == null) item {
                    OutlinedTextField(name, { name = it }, singleLine = true, enabled = editable,
                        label = { Text(stringResource(R.string.widget_name)) })
                }
                items(targets, key = { it.id }) { item ->
                    val revision = item.widgetRevision
                    if (revision != null) {
                        FilterChip(selected = selected == item, enabled = editable, onClick = { target = item },
                            label = { Text(stringResource(R.string.widget_save_after_version, item.title.orEmpty(), revision)) })
                    }
                }
                if (offset != null || submitting) item { LinearProgressIndicator() }
                if (listingUnavailable) item { Text(stringResource(R.string.widget_options_unavailable)) }
                next?.let { continuation ->
                    item {
                        TextButton(enabled = editable && offset == null, onClick = { offset = continuation }) {
                            Text(stringResource(R.string.library_more, stringResource(R.string.library_widgets)))
                        }
                    }
                }
                result?.let { receipt ->
                    item {
                        Text(when (receipt) {
                            is ScoutTurnWrite.Confirmed -> stringResource(R.string.widget_save_confirmed, receipt.receipt.revision)
                            is ScoutTurnWrite.Uncertain -> stringResource(when (receipt.status) {
                                409 -> R.string.widget_save_conflict
                                422 -> R.string.widget_save_ineligible
                                else -> R.string.widget_save_uncertain
                            })
                            else -> stringResource(R.string.widget_save_not_sent)
                        })
                    }
                }
            }
        },
        confirmButton = {
            TextButton(enabled = editable && (selected?.widgetRevision != null || selected == null && validName), onClick = {
                if (submitting || result != null) return@TextButton
                val destination = if (selected == null) ScoutWidgetDestination.New(nameText)
                    else ScoutWidgetDestination.Version(selected.sourceID, selected.widgetRevision ?: return@TextButton)
                submitting = true
                scope.launch {
                    result = browser.saveWidget(profile, generation, source, message, destination)
                    submitting = false
                }
            }) {
                Text(stringResource(if (selected == null) R.string.widget_action_save_new else R.string.widget_action_save_version))
            }
        },
        dismissButton = {
            TextButton(enabled = !submitting, onClick = dismiss) { Text(stringResource(R.string.inspector_close)) }
        },
    )
}
