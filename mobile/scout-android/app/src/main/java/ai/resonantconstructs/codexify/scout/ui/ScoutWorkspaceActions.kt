package ai.resonantconstructs.codexify.scout.ui

import ai.resonantconstructs.codexify.scout.R
import ai.resonantconstructs.codexify.scout.design.scoutSpacing
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.res.stringResource

internal enum class ScoutAuxiliary(val label: Int) {
    Settings(R.string.connection_settings),
    Server(R.string.server_status_title),
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
internal fun ScoutWorkspaceActions(onBack: () -> Unit, onAuxiliary: ((ScoutAuxiliary) -> Unit)?,
    backLabel: Int = R.string.connection_back, enabled: Boolean = true) {
    FlowRow(horizontalArrangement = Arrangement.spacedBy(scoutSpacing)) {
        TextButton(enabled = enabled, onClick = onBack) { Text(stringResource(backLabel)) }
        if (onAuxiliary != null) {
            Box {
                var expanded by remember { mutableStateOf(false) }
                TextButton(enabled = enabled, onClick = { expanded = true }) {
                    Text(stringResource(R.string.workspace_more_options))
                }
                DropdownMenu(expanded = expanded && enabled, onDismissRequest = { expanded = false }) {
                    for (destination in ScoutAuxiliary.entries) {
                        DropdownMenuItem(text = { Text(stringResource(destination.label)) }, onClick = {
                            expanded = false
                            onAuxiliary(destination)
                        })
                    }
                }
            }
        }
    }
}
