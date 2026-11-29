package ai.resonantconstructs.codexify.scout.ui

import ai.resonantconstructs.codexify.scout.R
import ai.resonantconstructs.codexify.scout.connection.ScoutEndpointProfile
import ai.resonantconstructs.codexify.scout.conversation.*
import ai.resonantconstructs.codexify.scout.design.scoutSpacing
import ai.resonantconstructs.codexify.scout.library.scoutTextPageEnd
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp

@Composable
internal fun ScoutThreadInspector(browser: ScoutConversationBrowser, profile: ScoutEndpointProfile, threadID: Long,
    dismiss: () -> Unit) {
    var revision by remember { mutableStateOf(0) }
    var selectedDoc by remember { mutableStateOf<ScoutThreadDocument?>(null) }
    val document = selectedDoc
    if (document != null) {
        key(document.id) { InspectorDocument(browser, profile, document) { selectedDoc = null } }
        return
    }
    AlertDialog(
        onDismissRequest = dismiss,
        title = { Text(stringResource(R.string.inspector_title)) },
        text = {
            key(revision) {
                Column(Modifier.heightIn(max = 540.dp).verticalScroll(rememberScrollState()),
                    verticalArrangement = Arrangement.spacedBy(scoutSpacing)) {
                    val documents by produceState<ScoutConversationRead<List<ScoutThreadDocument>>?>(null) {
                        value = browser.inspectorDocuments(profile, threadID)
                    }
                    val trace by produceState<ScoutConversationRead<ScoutTraceEvidence>?>(null) {
                        value = browser.inspectorTrace(profile, threadID)
                    }
                    EvidenceHeading(stringResource(R.string.inspector_documents))
                    EvidenceSection(documents) { rows ->
                        if (rows.isEmpty()) Text(stringResource(R.string.inspector_empty))
                        rows.forEach { row ->
                            TextButton(onClick = { selectedDoc = row }) { Text(row.title ?: row.id) }
                            listOfNotNull(row.relation, row.createdAt).takeIf { it.isNotEmpty() }?.let { Text(it.joinToString(" · ")) }
                        }
                    }
                    EvidenceHeading(stringResource(R.string.inspector_retrieval))
                    EvidenceSection(trace) { evidence ->
                        Text(stringResource(if (evidence.available) R.string.inspector_trace_available else R.string.inspector_trace_missing))
                        evidence.reason?.let { Text(it) }
                        evidence.documentCount?.let { Text(stringResource(R.string.inspector_document_count, it)) }
                        evidence.graphCount?.let { Text(stringResource(R.string.inspector_graph_count, it)) }
                        for ((section, values) in evidence.fields) {
                            Text(section, style = MaterialTheme.typography.titleSmall)
                            // Guardian provides these structured diagnostic fields after its own authorization and redaction.
                            values.entries.take(40).forEach { (name, value) -> Text("$name · ${value.toString().take(240)}") }
                        }
                    }
                    EvidenceHeading(stringResource(R.string.inspector_receipts))
                    ReceiptEvidence(browser, profile, threadID)
                }
            }
        },
        confirmButton = { TextButton(onClick = dismiss) { Text(stringResource(R.string.inspector_close)) } },
        dismissButton = { TextButton(onClick = { revision++ }) { Text(stringResource(R.string.conversation_refresh)) } },
    )
}

@Composable
private fun ReceiptEvidence(browser: ScoutConversationBrowser, profile: ScoutEndpointProfile, threadID: Long) {
    var offset by remember { mutableStateOf(0L) }
    key(offset) {
        val receipts by produceState<ScoutConversationRead<ScoutReplyReceiptPage>?>(null) {
            value = browser.inspectorTasks(profile, threadID, offset)
        }
        EvidenceSection(receipts) { page ->
            if (page.receipts.isEmpty()) Text(stringResource(R.string.inspector_empty))
            for (row in page.receipts) {
                Text(row.event ?: row.state ?: stringResource(R.string.feed_receipt), style = MaterialTheme.typography.titleSmall)
                Text(row.taskID.toString())
                row.reason?.let { Text(it) }
            }
            Row {
                if (offset != 0L) TextButton(onClick = { offset = 0L }) { Text(stringResource(R.string.inspector_latest)) }
                page.nextOffset?.let { next ->
                    TextButton(onClick = { offset = next }) { Text(stringResource(R.string.conversation_more)) }
                }
            }
        }
    }
}

@Composable
private fun InspectorDocument(browser: ScoutConversationBrowser, profile: ScoutEndpointProfile,
    document: ScoutThreadDocument, dismiss: () -> Unit) {
    var preview by remember { mutableStateOf(true) }
    AlertDialog(
        onDismissRequest = dismiss,
        title = { Text(document.title ?: document.id) },
        text = {
            key(preview) {
                val read by produceState<ScoutConversationRead<ScoutDocumentEvidence>?>(null) {
                    value = browser.inspectorDocument(profile, document.id, preview)
                }
                EvidenceSection(read) { evidence ->
                    val text = evidence.text
                    var start by remember { mutableStateOf(0) }
                    Column(Modifier.heightIn(max = 500.dp).verticalScroll(rememberScrollState())) {
                        if (text == null) Text(stringResource(R.string.library_preview_unavailable))
                        else {
                            val end = scoutTextPageEnd(text, start)
                            SelectionContainer { Text(text.substring(start, end)) }
                            Row {
                                if (start != 0) TextButton(onClick = { start = 0 }) { Text(stringResource(R.string.inspector_latest)) }
                                if (end < text.length) TextButton(onClick = { start = end }) { Text(stringResource(R.string.library_next)) }
                            }
                        }
                        if (evidence.truncated) TextButton(onClick = { preview = false }) {
                            Text(stringResource(R.string.inspector_full_document))
                        }
                    }
                }
            }
        },
        confirmButton = { TextButton(onClick = dismiss) { Text(stringResource(R.string.inspector_back)) } },
    )
}

@Composable
internal fun EvidenceHeading(text: String) {
    Text(text, style = MaterialTheme.typography.titleMedium, modifier = Modifier.semantics { heading() })
}

@Composable
internal fun <T> EvidenceSection(result: ScoutConversationRead<T>?, draw: @Composable (T) -> Unit) {
    when (result) {
        is ScoutConversationRead.Page -> draw(result.value)
        null -> Text(stringResource(R.string.connection_working))
        else -> {
            val message = when {
                result.needsFreshConnection() -> R.string.conversation_denied
                result is ScoutConversationRead.HttpFailure && result.status == 404 -> R.string.inspector_empty
                else -> R.string.inspector_unavailable
            }
            Text(stringResource(message))
        }
    }
}
