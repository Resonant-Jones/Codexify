package ai.resonantconstructs.codexify.scout.ui

import ai.resonantconstructs.codexify.scout.R
import ai.resonantconstructs.codexify.scout.connection.ScoutEndpointProfile
import ai.resonantconstructs.codexify.scout.conversation.ScoutConversationBrowser
import ai.resonantconstructs.codexify.scout.conversation.ScoutConversationRead
import ai.resonantconstructs.codexify.scout.conversation.ScoutThreadSummary
import ai.resonantconstructs.codexify.scout.conversation.needsFreshConnection
import ai.resonantconstructs.codexify.scout.design.scoutRadius
import ai.resonantconstructs.codexify.scout.design.scoutSpacing
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics

@Composable
internal fun ScoutGuardianFeedScreen(browser: ScoutConversationBrowser, profile: ScoutEndpointProfile?, generation: Long,
    onHome: () -> Unit, onAuxiliary: (ScoutAuxiliary) -> Unit, onThread: (ScoutThreadSummary) -> Unit) {
    val colors = MaterialTheme.colorScheme
    val state = browser.state
    Column(Modifier.fillMaxSize().background(colors.background).safeDrawingPadding().padding(scoutSpacing),
        verticalArrangement = Arrangement.spacedBy(scoutSpacing)) {
        ScoutWorkspaceActions(onBack = onHome, onAuxiliary = onAuxiliary)
        Text(stringResource(R.string.feed_title), style = MaterialTheme.typography.headlineMedium, color = colors.onSurface,
            modifier = Modifier.semantics { heading() })
        if (!state.active(profile, generation)) {
            Text(stringResource(R.string.conversation_profile_pending), color = colors.onSurfaceVariant)
            return@Column
        }
        TextButton(enabled = !state.feedLoading, onClick = browser::loadFeed) {
            Text(stringResource(R.string.conversation_refresh))
        }
        if (state.feedLoading) LinearProgressIndicator(Modifier.fillMaxWidth())
        when (val result = state.feed) {
            is ScoutConversationRead.Page -> {
                if (result.value.partial) {
                    Text(stringResource(R.string.feed_partial), color = colors.onSurfaceVariant)
                } else if (result.value.rows.isEmpty()) {
                    Text(stringResource(R.string.feed_empty), color = colors.onSurfaceVariant)
                }
                LazyColumn(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(scoutSpacing)) {
                    items(result.value.rows, key = { "${it.thread.id}:${it.receipt.taskID}" }) { row ->
                        Surface(shape = RoundedCornerShape(scoutRadius), modifier = Modifier.fillMaxWidth()
                            .clickable(role = Role.Button) { onThread(row.thread) }) {
                            Column(Modifier.padding(scoutSpacing)) {
                                Text(row.thread.title?.takeIf(String::isNotBlank)
                                    ?: stringResource(R.string.thread_untitled, row.thread.id),
                                    style = MaterialTheme.typography.titleMedium)
                                Text(row.receipt.event ?: row.receipt.state ?: stringResource(R.string.feed_receipt))
                                Text(row.receipt.taskID.toString(), style = MaterialTheme.typography.labelMedium)
                            }
                        }
                    }
                }
            }
            null -> Unit
            else -> {
                val label = if (result.needsFreshConnection()) R.string.conversation_denied else R.string.feed_failed
                Text(stringResource(label), color = colors.onSurfaceVariant,
                    modifier = Modifier.semantics { liveRegion = LiveRegionMode.Polite })
            }
        }
    }
}

@Composable
internal fun ScoutSpacesScreen(onHome: () -> Unit, onAuxiliary: (ScoutAuxiliary) -> Unit) {
    val colors = MaterialTheme.colorScheme
    Column(Modifier.fillMaxSize().background(colors.background).safeDrawingPadding().padding(scoutSpacing),
        verticalArrangement = Arrangement.spacedBy(scoutSpacing)) {
        ScoutWorkspaceActions(onBack = onHome, onAuxiliary = onAuxiliary)
        Text(stringResource(R.string.spaces_title), style = MaterialTheme.typography.headlineMedium, color = colors.onSurface,
            modifier = Modifier.semantics { heading() })
        Text(stringResource(R.string.spaces_unavailable), color = colors.onSurfaceVariant)
    }
}
