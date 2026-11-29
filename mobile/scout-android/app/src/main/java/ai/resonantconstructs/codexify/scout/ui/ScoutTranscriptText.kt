package ai.resonantconstructs.codexify.scout.ui

import ai.resonantconstructs.codexify.scout.R
import ai.resonantconstructs.codexify.scout.conversation.ScoutGenerativePresentation
import ai.resonantconstructs.codexify.scout.conversation.ScoutGenerativeTable
import ai.resonantconstructs.codexify.scout.conversation.ScoutGenerativeUi
import ai.resonantconstructs.codexify.scout.conversation.ScoutMermaidDocument
import ai.resonantconstructs.codexify.scout.conversation.ScoutOpenUiProgram
import ai.resonantconstructs.codexify.scout.conversation.ScoutSandboxWidget
import ai.resonantconstructs.codexify.scout.conversation.ScoutTranscriptBlock
import ai.resonantconstructs.codexify.scout.conversation.ScoutTranscriptFormat
import ai.resonantconstructs.codexify.scout.design.scoutSpacing
import ai.resonantconstructs.codexify.scout.library.scoutTextPageEnd
import androidx.compose.foundation.background
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

@Composable
internal fun ScoutTranscriptText(source: String, markdown: Boolean, saveWidget: ((ScoutSandboxWidget) -> Unit)? = null) {
    key(source, markdown) {
        val formatted by produceState<Pair<ScoutGenerativePresentation, List<ScoutTranscriptBlock>?>?>(null) {
            value = withContext(Dispatchers.Default) {
                val presentation = ScoutGenerativeUi.presentation(source, assistant = markdown)
                presentation to if (markdown) ScoutTranscriptFormat.markdown(presentation.text) else null
            }
        }
        var showSource by remember { mutableStateOf(false) }
        val oversized = remember(source) {
            source.length > ScoutTranscriptFormat.MAX_BYTES || source.encodeToByteArray().size > ScoutTranscriptFormat.MAX_BYTES
        }
        Column(verticalArrangement = Arrangement.spacedBy(scoutSpacing / 2)) {
            SelectionContainer {
                Column(verticalArrangement = Arrangement.spacedBy(scoutSpacing / 2)) {
                    formatted?.let { (presentation, blocks) ->
                        if (blocks != null) {
                            for (block in blocks) TranscriptBlock(block)
                        } else if (presentation.text.isNotEmpty()) {
                            val text = presentation.text
                            Text(if (oversized) text.substring(0, scoutTextPageEnd(text, 0)) else text)
                        }
                        for (artifact in presentation.artifacts) {
                            when (artifact) {
                                is ScoutGenerativeTable -> GenerativeTable(artifact)
                                is ScoutOpenUiProgram -> ScoutOpenUiView(artifact)
                                is ScoutSandboxWidget -> {
                                    ScoutSandboxWidgetView(artifact)
                                    if (saveWidget != null && artifact.markerIndex != null) {
                                        val label = artifact.title.ifBlank { stringResource(R.string.widget_title) }
                                        TextButton(onClick = { saveWidget(artifact) }) {
                                            Text(stringResource(R.string.widget_save_candidate, label))
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
            TextButton(onClick = { showSource = true }) {
                Text(stringResource(if (oversized) R.string.transcript_read_full else R.string.transcript_source))
            }
        }
        if (showSource) TranscriptSourceDialog(source) { showSource = false }
    }
}

@Composable
private fun GenerativeTable(table: ScoutGenerativeTable) {
    if (table.title.isNotEmpty()) {
        Text(table.title, Modifier.semantics { heading() }, style = MaterialTheme.typography.titleSmall)
    }
    if (table.columns.isNotEmpty()) {
        val rows = (listOf(table.columns) + table.rows).map { row -> row.map(::AnnotatedString) }
        TranscriptBlock(ScoutTranscriptBlock.Table(rows))
    }
}

@Composable
private fun TranscriptBlock(block: ScoutTranscriptBlock) {
    val colors = MaterialTheme.colorScheme
    when (block) {
        is ScoutTranscriptBlock.Prose -> {
            Row(Modifier.padding(start = scoutSpacing * (block.depth.coerceAtMost(4) / 2f)),
                horizontalArrangement = Arrangement.spacedBy(scoutSpacing / 2)) {
                block.marker?.let { Text(it, color = colors.onSurfaceVariant) }
                val style = when (block.heading) {
                    1 -> MaterialTheme.typography.titleLarge
                    null -> MaterialTheme.typography.bodyLarge
                    else -> MaterialTheme.typography.titleMedium
                }
                Text(block.text, style = style, color = if (block.quoted) colors.onSurfaceVariant else colors.onSurface,
                    modifier = if (block.heading != null) Modifier.semantics { heading() } else Modifier)
            }
        }
        is ScoutTranscriptBlock.Code -> {
            var showDiagram by remember(block.source) { mutableStateOf(false) }
            val diagramAvailable = remember(block.source, block.language) {
                block.language.equals("mermaid", ignoreCase = true) && ScoutMermaidDocument.canPreview(block.source)
            }
            Column(Modifier.background(colors.surfaceVariant).padding(scoutSpacing / 2)) {
                block.language?.let { Text(it, style = MaterialTheme.typography.labelMedium) }
                if (diagramAvailable) TextButton(onClick = { showDiagram = true }) {
                    Text(stringResource(R.string.diagram_open))
                }
                Text(block.source, fontFamily = FontFamily.Monospace,
                    modifier = Modifier.horizontalScroll(rememberScrollState()))
            }
            if (showDiagram && diagramAvailable) ScoutMermaidDialog(block.source) { showDiagram = false }
        }
        is ScoutTranscriptBlock.Table -> {
            Column(Modifier.horizontalScroll(rememberScrollState()).background(colors.surfaceVariant)) {
                for ((index, row) in block.rows.withIndex()) {
                    Row {
                        for (cell in row) {
                            Text(cell,
                                style = if (index == 0) MaterialTheme.typography.titleSmall else MaterialTheme.typography.bodyMedium,
                                modifier = Modifier.widthIn(min = 135.dp, max = 135.dp).padding(scoutSpacing / 2)
                                    .then(if (index == 0) Modifier.semantics { heading() } else Modifier))
                        }
                    }
                }
            }
        }
        ScoutTranscriptBlock.Divider -> HorizontalDivider()
    }
}

@Composable
private fun TranscriptSourceDialog(source: String, dismiss: () -> Unit) {
    val clipboard = LocalClipboardManager.current
    val repair by produceState<String?>(null) {
        value = withContext(Dispatchers.Default) { ScoutTranscriptFormat.repairPreview(source) }
    }
    var showRepair by remember { mutableStateOf(false) }
    var starts by remember { mutableStateOf(listOf(0)) }
    val text = repair.takeIf { showRepair } ?: source
    val start = starts.last()
    val end = scoutTextPageEnd(text, start)
    val page = text.substring(start, end)
    val copyWhole = remember(source) { source.length <= ScoutTranscriptFormat.MAX_BYTES }
    AlertDialog(onDismissRequest = dismiss,
        title = { Text(stringResource(R.string.transcript_source)) },
        text = {
            Column {
                if (repair != null) TextButton(onClick = {
                    showRepair = !showRepair
                    starts = listOf(0)
                }) { Text(stringResource(if (showRepair) R.string.transcript_original else R.string.transcript_repair)) }
                key(start, showRepair) {
                    SelectionContainer(Modifier.heightIn(max = 410.dp).verticalScroll(rememberScrollState())) {
                        Text(page, fontFamily = FontFamily.Monospace)
                    }
                }
                Row {
                    TextButton(enabled = starts.size > 1, onClick = { starts = starts.dropLast(1) }) {
                        Text(stringResource(R.string.library_previous))
                    }
                    TextButton(enabled = end < text.length, onClick = { starts = starts + end }) {
                        Text(stringResource(R.string.library_next))
                    }
                }
            }
        },
        confirmButton = { TextButton(onClick = dismiss) { Text(stringResource(R.string.inspector_close)) } },
        dismissButton = {
            TextButton(onClick = { clipboard.setText(AnnotatedString(if (copyWhole) source else page)) }) {
                Text(stringResource(if (copyWhole) R.string.transcript_copy else R.string.transcript_copy_page))
            }
        },
    )
}
