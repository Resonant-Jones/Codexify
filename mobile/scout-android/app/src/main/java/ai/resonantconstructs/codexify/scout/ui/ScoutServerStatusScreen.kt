package ai.resonantconstructs.codexify.scout.ui

import ai.resonantconstructs.codexify.scout.R
import ai.resonantconstructs.codexify.scout.connection.*
import ai.resonantconstructs.codexify.scout.conversation.ScoutConversationRead
import ai.resonantconstructs.codexify.scout.design.scoutSpacing
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

@Composable
internal fun ScoutServerStatusScreen(profile: ScoutEndpointProfile?, createTransport: () -> ScoutHttpsReads,
    backLabel: Int, onBack: () -> Unit) {
    val context = LocalContext.current.applicationContext
    val reads = remember(context, createTransport) { ScoutServerStatusReads(androidScoutCredentialVault(context), createTransport()) }
    var revision by remember { mutableStateOf(0) }
    val colors = MaterialTheme.colorScheme
    Column(Modifier.fillMaxSize().background(colors.background).safeDrawingPadding()
        .verticalScroll(rememberScrollState()).padding(scoutSpacing),
        verticalArrangement = Arrangement.spacedBy(scoutSpacing)) {
        Row {
            TextButton(onClick = onBack) { Text(stringResource(backLabel)) }
            TextButton(enabled = profile != null, onClick = { revision++ }) {
                Text(stringResource(R.string.conversation_refresh))
            }
        }
        EvidenceHeading(stringResource(R.string.server_status_title))
        if (profile == null) {
            Text(stringResource(R.string.conversation_profile_pending), color = colors.onSurfaceVariant)
            return@Column
        }
        Text(stringResource(R.string.conversation_profile, profile.name), color = colors.onSurfaceVariant)
        key(revision) {
            val guardian by produceState<ScoutStatusReading<ScoutHealthResult>?>(null) {
                value = withContext(Dispatchers.IO) { reads.guardian(profile) }
            }
            val model by produceState<ScoutStatusReading<ScoutConversationRead<ScoutModelHealth>>?>(null) {
                value = withContext(Dispatchers.IO) { reads.model(profile) }
            }
            val catalog by produceState<ScoutStatusReading<ScoutConversationRead<List<ScoutCatalogProvider>>>?>(null) {
                value = withContext(Dispatchers.IO) { reads.catalog(profile) }
            }
            EvidenceHeading(stringResource(R.string.server_guardian))
            GuardianStatus(guardian)
            EvidenceHeading(stringResource(R.string.server_llm))
            model?.let { StatusTiming(it) }
            EvidenceSection(model?.value) { result ->
                Text(stringResource(R.string.server_health_status, result.status), color = colors.onSurface)
                result.provider?.let { Text(stringResource(R.string.server_provider, it), color = colors.onSurface) }
                result.model?.let { Text(stringResource(R.string.server_model, it), color = colors.onSurface) }
                result.timestamp?.let { Text(it, color = colors.onSurfaceVariant) }
                result.modelsAvailable?.let {
                    Text(stringResource(if (it) R.string.server_reported_models else R.string.server_no_models),
                        color = colors.onSurfaceVariant)
                }
                if (result.releaseHold == true) Text(stringResource(R.string.server_release_hold), color = colors.onSurfaceVariant)
            }
            EvidenceHeading(stringResource(R.string.server_catalog))
            catalog?.let { StatusTiming(it) }
            EvidenceSection(catalog?.value) { providers ->
                if (providers.isEmpty()) Text(stringResource(R.string.server_catalog_empty), color = colors.onSurfaceVariant)
                for (provider in providers) {
                    Text(provider.name, style = MaterialTheme.typography.titleSmall, color = colors.onSurface)
                    val status = when {
                        provider.enabled == false -> R.string.server_disabled
                        provider.available == false -> R.string.server_unavailable
                        provider.available == true -> R.string.server_catalog_available
                        else -> null
                    }
                    status?.let { Text(stringResource(it), color = colors.onSurfaceVariant) }
                    provider.models.forEach { Text(it.name, color = colors.onSurface) }
                }
            }
        }
    }
}

@Composable
private fun GuardianStatus(read: ScoutStatusReading<ScoutHealthResult>?) {
    val colors = MaterialTheme.colorScheme
    val value = read?.value
    val text = when (value) {
        null -> stringResource(R.string.connection_working)
        is ScoutHealthResult.Reachable -> stringResource(R.string.health_reachable)
        is ScoutHealthResult.InvalidConnection -> stringResource(R.string.conversation_denied)
        is ScoutHealthResult.CustodyFailure -> stringResource(R.string.profile_key_storage)
        is ScoutHealthResult.Denied -> stringResource(R.string.health_denied, value.status)
        is ScoutHealthResult.UnexpectedStatus -> stringResource(R.string.health_unexpected, value.status)
        ScoutHealthResult.InvalidResponse -> stringResource(R.string.health_invalid)
        ScoutHealthResult.Unavailable -> stringResource(R.string.health_unavailable)
    }
    Text(text, color = colors.onSurface, modifier = Modifier.semantics { liveRegion = LiveRegionMode.Polite })
    if (value is ScoutHealthResult.Reachable) Text(value.timestamp, color = colors.onSurfaceVariant)
    read?.let { StatusTiming(it) }
}

@Composable
private fun StatusTiming(read: ScoutStatusReading<*>) {
    val color = MaterialTheme.colorScheme.onSurfaceVariant
    read.httpStatus?.let { Text(stringResource(R.string.server_http, it), color = color) }
    Text(stringResource(R.string.server_latency, read.latencyMillis), color = color)
}
