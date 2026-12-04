package ai.resonantconstructs.codexify.scout.ui

import ai.resonantconstructs.codexify.scout.R
import ai.resonantconstructs.codexify.scout.design.scoutRadius
import ai.resonantconstructs.codexify.scout.design.scoutSpacing
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics

@Composable
internal fun ScoutFoundationScreen(profileName: String?, onSettings: () -> Unit, onConversation: () -> Unit, onFeed: () -> Unit, onLibrary: () -> Unit, onServer: () -> Unit, onSpaces: () -> Unit) {
    val colors = MaterialTheme.colorScheme
    Column(
        modifier = Modifier.fillMaxSize()
            .background(colors.background)
            .safeDrawingPadding()
            .verticalScroll(rememberScrollState())
            .padding(scoutSpacing),
    ) {
        Surface(
            modifier = Modifier.fillMaxWidth(),
            shape = RoundedCornerShape(scoutRadius),
            color = colors.surface,
            contentColor = colors.onSurface,
        ) {
            Column(
                modifier = Modifier.padding(scoutSpacing),
                verticalArrangement = Arrangement.spacedBy(scoutSpacing),
            ) {
                Text(
                    text = stringResource(R.string.app_name),
                    style = MaterialTheme.typography.headlineMedium,
                    modifier = Modifier.semantics { heading() },
                )
                Text(
                    text = if (profileName == null) stringResource(R.string.foundation_description)
                    else stringResource(R.string.conversation_profile, profileName),
                    style = MaterialTheme.typography.bodyLarge,
                    color = colors.onSurfaceVariant,
                )
                if (profileName != null) {
                    Button(onClick = onConversation) { Text(stringResource(R.string.conversations)) }
                    Button(onClick = onFeed) { Text(stringResource(R.string.feed_title)) }
                    Button(onClick = onLibrary) { Text(stringResource(R.string.library_title)) }
                    Button(onClick = onServer) { Text(stringResource(R.string.server_status_title)) }
                }
                Button(onClick = onSpaces) { Text(stringResource(R.string.spaces_title)) }
                Button(onClick = onSettings) { Text(stringResource(R.string.connection_settings)) }
            }
        }
    }
}
