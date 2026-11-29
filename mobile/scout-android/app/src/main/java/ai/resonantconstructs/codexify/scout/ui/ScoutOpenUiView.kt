package ai.resonantconstructs.codexify.scout.ui

import ai.resonantconstructs.codexify.scout.conversation.ScoutOpenUiProgram
import ai.resonantconstructs.codexify.scout.design.scoutRadius
import ai.resonantconstructs.codexify.scout.design.scoutSpacing
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp

@OptIn(ExperimentalLayoutApi::class)
@Composable
internal fun ScoutOpenUiView(program: ScoutOpenUiProgram) {
    val spacing = Arrangement.spacedBy(scoutSpacing / 2)
    if (program.horizontal && LocalDensity.current.fontScale < 1.3f) {
        FlowRow(Modifier.fillMaxWidth(), horizontalArrangement = spacing, verticalArrangement = spacing) {
            for (item in program.items) OpenUiItem(item)
        }
    } else {
        Column(Modifier.fillMaxWidth(), verticalArrangement = spacing) {
            for (item in program.items) OpenUiItem(item)
        }
    }
}

@Composable
private fun OpenUiItem(item: ScoutOpenUiProgram.Item) {
    when (item) {
        is ScoutOpenUiProgram.Card -> OpenUiPanel {
            item.heading?.takeIf(String::isNotEmpty)?.let {
                Text(it, Modifier.semantics { heading() }, style = MaterialTheme.typography.titleSmall)
            }
            for (child in item.children) OpenUiLeaf(child)
        }
        is ScoutOpenUiProgram.Leaf -> OpenUiLeaf(item)
    }
}

@Composable
private fun OpenUiPanel(modifier: Modifier = Modifier, content: @Composable () -> Unit) {
    Surface(modifier, shape = RoundedCornerShape(scoutRadius), color = MaterialTheme.colorScheme.surfaceVariant) {
        Column(Modifier.padding(scoutSpacing / 2), verticalArrangement = Arrangement.spacedBy(scoutSpacing / 2)) {
            content()
        }
    }
}

@Composable
private fun OpenUiLeaf(leaf: ScoutOpenUiProgram.Leaf) {
    val colors = MaterialTheme.colorScheme
    val type = MaterialTheme.typography
    when (leaf) {
        is ScoutOpenUiProgram.Text -> {
            val style = when (leaf.size) {
                ScoutOpenUiProgram.Size.SM -> type.bodySmall
                ScoutOpenUiProgram.Size.MD -> type.bodyMedium
                ScoutOpenUiProgram.Size.LG -> type.titleMedium
            }
            Text(leaf.text, style = style, fontWeight = if (leaf.emphasis == ScoutOpenUiProgram.Emphasis.STRONG) FontWeight.SemiBold else null,
                color = if (leaf.emphasis == ScoutOpenUiProgram.Emphasis.MUTED) colors.onSurfaceVariant else colors.onSurface)
        }
        is ScoutOpenUiProgram.Heading -> {
            val style = when (leaf.level) {
                2 -> type.titleLarge
                3 -> type.titleMedium
                else -> type.titleSmall
            }
            Text(leaf.text, Modifier.semantics { heading() }, style = style)
        }
        is ScoutOpenUiProgram.Badge -> {
            val color = when (leaf.tone) {
                ScoutOpenUiProgram.Tone.NEUTRAL -> colors.surfaceVariant
                ScoutOpenUiProgram.Tone.INFO -> colors.primaryContainer
                ScoutOpenUiProgram.Tone.SUCCESS -> colors.secondaryContainer
                ScoutOpenUiProgram.Tone.WARNING -> colors.tertiaryContainer
                ScoutOpenUiProgram.Tone.DANGER -> colors.errorContainer
            }
            Surface(color = color, shape = CircleShape) {
                Text(leaf.text, Modifier.padding(horizontal = scoutSpacing / 2, vertical = scoutSpacing / 3),
                    style = type.labelMedium)
            }
        }
        is ScoutOpenUiProgram.Metric -> OpenUiPanel(Modifier.semantics(mergeDescendants = true) {}) {
            Text(leaf.label, style = type.labelMedium)
            Text(leaf.value, style = type.titleLarge)
            leaf.detail?.takeIf(String::isNotEmpty)?.let { Text(it, style = type.bodySmall) }
        }
        is ScoutOpenUiProgram.Progress -> Column(verticalArrangement = Arrangement.spacedBy(scoutSpacing / 2)) {
            Text(leaf.label, style = type.labelMedium)
            LinearProgressIndicator(
                progress = { (leaf.value / leaf.maximum).toFloat() },
                modifier = Modifier.widthIn(max = 240.dp).fillMaxWidth(),
            )
            leaf.status?.takeIf(String::isNotEmpty)?.let { Text(it, style = type.bodySmall) }
        }
        is ScoutOpenUiProgram.Entries -> Column(verticalArrangement = Arrangement.spacedBy(scoutSpacing / 2)) {
            for ((index, entry) in leaf.entries.withIndex()) {
                Row(Modifier.semantics(mergeDescendants = true) {}, horizontalArrangement = Arrangement.spacedBy(scoutSpacing / 2)) {
                    if (leaf.ordered) Text("${index + 1}.") else Text("•", Modifier.clearAndSetSemantics {})
                    Text(entry)
                }
            }
        }
    }
}
