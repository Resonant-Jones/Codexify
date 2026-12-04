package ai.resonantconstructs.codexify.scout.ui

import ai.resonantconstructs.codexify.scout.R
import ai.resonantconstructs.codexify.scout.conversation.ScoutConversationBrowser
import ai.resonantconstructs.codexify.scout.conversation.ScoutThreadSource
import ai.resonantconstructs.codexify.scout.design.LocalScoutAccent
import ai.resonantconstructs.codexify.scout.design.scoutAccentContent
import ai.resonantconstructs.codexify.scout.design.scoutRadius
import ai.resonantconstructs.codexify.scout.design.scoutSpacing
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.selection.selectableGroup
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.Edit
import androidx.compose.material.icons.filled.KeyboardArrowDown
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.filled.Search
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusProperties
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.isTraversalGroup
import androidx.compose.ui.semantics.role
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.text.rememberTextMeasurer
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp

@Composable
internal fun ScoutGuardianDrawer(
    browser: ScoutConversationBrowser,
    active: Boolean,
    projectTab: Boolean,
    onTab: (Boolean) -> Unit,
    onClose: () -> Unit,
    onSelection: () -> Unit,
    onNavigate: (ScoutRoute) -> Unit,
    onSettings: () -> Unit,
    initialFocus: FocusRequester,
) {
    val state = browser.state
    val colors = MaterialTheme.colorScheme
    var routes by rememberSaveable { mutableStateOf(false) }
    var projectSearch by rememberSaveable { mutableStateOf("") }
    var createProject by rememberSaveable { mutableStateOf(false) }
    val available = active && !state.turnsWorking
    val threads = state.visibleThreads(stringResource(R.string.thread_untitled_search))
    Column(Modifier.fillMaxWidth().padding(horizontal = scoutSpacing)) {
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            TextButton(
                onClick = { routes = !routes },
                modifier = Modifier.weight(1f),
            ) {
                Text(stringResource(R.string.guardian_drawer_title), Modifier.weight(1f).semantics { heading() },
                    style = MaterialTheme.typography.headlineLarge, fontWeight = FontWeight.SemiBold, color = colors.onBackground)
                Icon(Icons.Default.KeyboardArrowDown, stringResource(
                    if (routes) R.string.guardian_hide_destinations else R.string.guardian_show_destinations))
            }
            IconButton(onClick = onClose,
                modifier = Modifier.focusRequester(initialFocus).focusProperties { canFocus = true }) {
                Icon(Icons.Default.Close, stringResource(R.string.guardian_close_drawer))
            }
        }
        HorizontalDivider(color = colors.outlineVariant)

        LazyColumn(
            modifier = Modifier.weight(1f),
            contentPadding = PaddingValues(top = scoutSpacing / 2),
            verticalArrangement = Arrangement.spacedBy(scoutSpacing / 2),
        ) {
            if (routes) {
                item {
                    DrawerChoice(stringResource(R.string.guardian_route), selected = true, modifier = Modifier.fillMaxWidth()) {
                        onNavigate(ScoutRoute.Guardian)
                    }
                    DrawerChoice(stringResource(R.string.feed_title), enabled = available, modifier = Modifier.fillMaxWidth()) {
                        onNavigate(ScoutRoute.Feed)
                    }
                    DrawerChoice(stringResource(R.string.library_title), enabled = available, modifier = Modifier.fillMaxWidth()) {
                        onNavigate(ScoutRoute.Library)
                    }
                    DrawerChoice(stringResource(R.string.spaces_title), enabled = !state.turnsWorking, modifier = Modifier.fillMaxWidth()) {
                        onNavigate(ScoutRoute.Spaces)
                    }
                    HorizontalDivider(color = colors.outlineVariant)
                    DrawerChoice(stringResource(R.string.connection_settings), enabled = !state.turnsWorking, onClick = onSettings)
                }
            }
            item {
                Surface(shape = CircleShape, color = colors.surfaceVariant) {
                    Row(Modifier.fillMaxWidth().padding(2.dp).selectableGroup()) {
                        DrawerChoice(stringResource(R.string.guardian_threads), !projectTab, modifier = Modifier.weight(1f), centered = true) {
                            state.query = ""
                            onTab(false)
                        }
                        DrawerChoice(stringResource(R.string.guardian_projects), projectTab, modifier = Modifier.weight(1f), centered = true) {
                            projectSearch = ""
                            onTab(true)
                        }
                    }
                }
            }
            item {
                OutlinedTextField(
                    value = if (projectTab) projectSearch else state.query,
                    onValueChange = { if (projectTab) projectSearch = it else state.query = it },
                    modifier = Modifier.fillMaxWidth(), enabled = active, singleLine = true,
                    label = { Text(stringResource(if (projectTab) R.string.projects_search else R.string.threads_search)) },
                    leadingIcon = { Icon(Icons.Default.Search, null) },
                    shape = RoundedCornerShape(scoutRadius),
                )
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                    IconButton(
                        onClick = { browser.newDraft(); onSelection() }, enabled = available,
                    ) { Icon(Icons.Default.Edit, stringResource(R.string.composer_new)) }
                    Box(Modifier.weight(1f), contentAlignment = Alignment.Center) {
                        if (!projectTab) ScoutProjectPicker(browser, available)
                    }
                    IconButton(onClick = { browser.loadProjects(); browser.loadThreads(keepSelection = true) }, enabled = available) {
                        Icon(Icons.Default.Refresh, stringResource(R.string.conversation_refresh))
                    }
                }
            }
            if (projectTab) {
                val matches = state.activeProjects.filter { it.name.contains(projectSearch.trim(), ignoreCase = true) }
                if (active && state.projects.loading) item { LinearProgressIndicator(Modifier.fillMaxWidth()) }
                if (active && state.projects.failure != null) item { Text(stringResource(R.string.projects_unavailable)) }
                if (active && state.projects.loaded && matches.isEmpty()) item { Text(stringResource(R.string.guardian_no_projects)) }
                items(matches, key = { it.id }) { project ->
                    DrawerChoice(project.name, selected = project.id == state.projectID, enabled = available, check = true) {
                        state.selectProject(project.id)
                        state.query = ""
                        onTab(false)
                    }
                }
                item {
                    TextButton(enabled = available, onClick = { createProject = true }) {
                        Icon(Icons.Default.Add, null)
                        Text(stringResource(R.string.project_create))
                    }
                }
            } else {
                item {
                    ScoutThreadSourceSelector(state.source, active) { state.source = it }
                }
                if (active && state.threads.loading) item { LinearProgressIndicator(Modifier.fillMaxWidth()) }
                state.threads.failure?.let { failure -> item { Text(readError(failure)) } }
                if (active && state.threads.loaded && threads.isEmpty() && state.threads.failure == null) {
                    item { Text(stringResource(R.string.threads_empty)) }
                }
                items(threads, key = { it.id }) { thread ->
                    Surface(
                        onClick = { browser.open(thread); onSelection() }, enabled = available,
                        modifier = Modifier.fillMaxWidth().semantics { selected = thread.id == state.thread?.id },
                        shape = RoundedCornerShape(scoutRadius),
                        color = if (thread.id == state.thread?.id) colors.surfaceVariant else colors.surface,
                        border = BorderStroke(1.dp, if (thread.id == state.thread?.id) colors.primary else colors.outlineVariant),
                    ) {
                        Column(Modifier.padding(scoutSpacing)) {
                            Row(verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.spacedBy(scoutSpacing / 2)) {
                                scoutSourceForOrigin(thread.originSystem)?.let { source ->
                                    ScoutOriginLogo(
                                        source,
                                        modifier = Modifier.testTag("scout-thread-origin-${source.origin}"),
                                        contentDescription = stringResource(R.string.guardian_source_row, threadSourceName(source)),
                                    )
                                }
                                Text(thread.title?.takeIf(String::isNotBlank) ?: stringResource(R.string.thread_untitled, thread.id),
                                    modifier = Modifier.weight(1f), style = MaterialTheme.typography.titleMedium,
                                    maxLines = 2, overflow = TextOverflow.Ellipsis)
                            }
                            (thread.summary?.takeIf(String::isNotBlank) ?: scoutThreadDate(thread.updatedAt ?: thread.createdAt))?.let {
                                Text(it, style = MaterialTheme.typography.bodySmall, color = colors.onSurfaceVariant, maxLines = 2,
                                    overflow = TextOverflow.Ellipsis)
                            }
                        }
                    }
                }
                if (state.threads.nextOffset != null) {
                    item {
                        TextButton(enabled = available && !state.threads.loading, onClick = { browser.loadThreads(append = true) }) {
                            Text(stringResource(R.string.conversation_more))
                        }
                    }
                }
            }
        }
    }
    if (createProject) ManagementDialog(stringResource(R.string.project_create), "", { createProject = false }) {
        createProject = false
        browser.createProject(it)
    }
}

@Composable
private fun ScoutThreadSourceSelector(
    selectedSource: ScoutThreadSource,
    enabled: Boolean,
    onSelect: (ScoutThreadSource) -> Unit,
) {
    val groupLabel = stringResource(R.string.guardian_source)
    val sources = ScoutThreadSource.entries
    val labels = sources.map { threadSourceName(it) }
    val style = MaterialTheme.typography.labelMedium
    val colors = MaterialTheme.colorScheme
    val density = LocalDensity.current
    val horizontalPadding = scoutSpacing / 2
    val textMeasurer = rememberTextMeasurer()
    val optionsWidthPx = with(density) {
        val minimumTargetPx = 48.dp.roundToPx()
        val paddingPx = 2 * horizontalPadding.roundToPx()
        labels.sumOf { label ->
            val textWidth = textMeasurer.measure(label, style, softWrap = false, maxLines = 1).size.width
            maxOf(minimumTargetPx, textWidth + paddingPx)
        }
    }
    BoxWithConstraints(Modifier.fillMaxWidth()) {
        val trackPaddingPx = with(density) { 2 * horizontalPadding.roundToPx() }
        if (density.fontScale >= 2f || optionsWidthPx + trackPaddingPx > constraints.maxWidth) {
            var expanded by rememberSaveable { mutableStateOf(false) }
            val selectedLabel = labels[selectedSource.ordinal]
            OutlinedButton(
                onClick = { expanded = true },
                enabled = enabled,
                modifier = Modifier.fillMaxWidth().heightIn(min = 48.dp).semantics {
                    contentDescription = groupLabel
                    stateDescription = selectedLabel
                },
            ) {
                if (selectedSource != ScoutThreadSource.All) {
                    ScoutOriginLogo(selectedSource, modifier = Modifier.padding(end = scoutSpacing / 2))
                }
                Column(Modifier.weight(1f).clearAndSetSemantics {}) {
                    Text(groupLabel, style = style)
                    Text(selectedLabel)
                }
                Icon(Icons.Default.KeyboardArrowDown, null)
            }
            DropdownMenu(
                expanded = expanded && enabled,
                onDismissRequest = { expanded = false },
                modifier = Modifier.width(maxWidth).selectableGroup(),
            ) {
                sources.forEachIndexed { index, source ->
                    val isSelected = source == selectedSource
                    DropdownMenuItem(
                        text = {
                            Row(verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.spacedBy(scoutSpacing / 2)) {
                                if (source == ScoutThreadSource.All) {
                                    Box(Modifier.width(18.dp))
                                } else {
                                    ScoutOriginLogo(source, modifier = Modifier.testTag("scout-source-mark-${source.origin}"))
                                }
                                Text(labels[index])
                            }
                        },
                        onClick = { onSelect(source); expanded = false },
                        modifier = Modifier.heightIn(min = 48.dp).semantics {
                            role = Role.RadioButton
                            selected = isSelected
                        },
                        trailingIcon = if (isSelected) ({ Icon(Icons.Default.Check, null) }) else null,
                    )
                }
            }
        } else {
            Column(Modifier.semantics {
                contentDescription = groupLabel
                isTraversalGroup = true
            }) {
                Text(groupLabel, Modifier.padding(start = horizontalPadding).clearAndSetSemantics {}, style = style)
                Surface(shape = CircleShape, color = colors.surfaceVariant) {
                    Row(
                        Modifier.fillMaxWidth().padding(horizontal = horizontalPadding).selectableGroup(),
                        horizontalArrangement = Arrangement.SpaceEvenly,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        sources.forEachIndexed { index, source ->
                            DrawerChoice(
                                labels[index], selected = source == selectedSource, enabled = enabled,
                                modifier = Modifier.widthIn(min = 48.dp).semantics { role = Role.RadioButton },
                                centered = true, compact = true, sourceLogo = source.takeUnless { it == ScoutThreadSource.All },
                            ) { onSelect(source) }
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun DrawerChoice(
    title: String, selected: Boolean = false, enabled: Boolean = true, modifier: Modifier = Modifier,
    centered: Boolean = false, check: Boolean = false, compact: Boolean = false,
    sourceLogo: ScoutThreadSource? = null, onClick: () -> Unit,
) {
    val colors = MaterialTheme.colorScheme
    val accent = LocalScoutAccent.current
    val onAccent = scoutAccentContent(accent)
    Surface(
        onClick = onClick, enabled = enabled, modifier = modifier.semantics { this.selected = selected },
        shape = CircleShape, color = if (selected) accent else colors.surface.copy(alpha = 0f),
        contentColor = if (selected) onAccent else colors.onSurface,
        border = if (selected) BorderStroke(1.dp, onAccent.copy(alpha = 0.65f)) else null,
    ) {
        Row(
            Modifier.heightIn(min = 48.dp).padding(horizontal = if (compact) scoutSpacing / 2 else scoutSpacing),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = if (centered) Arrangement.Center else Arrangement.Start,
        ) {
            if (sourceLogo != null) {
                Column(horizontalAlignment = Alignment.CenterHorizontally) {
                    ScoutOriginLogo(sourceLogo, modifier = Modifier.testTag("scout-source-mark-${sourceLogo.origin}"), size = 16.dp)
                    Text(title, style = MaterialTheme.typography.labelMedium, maxLines = 1)
                }
            } else {
                Text(title, if (check) Modifier.weight(1f) else Modifier,
                    style = if (compact) MaterialTheme.typography.labelMedium else MaterialTheme.typography.labelLarge)
            }
            if (check && selected) Icon(Icons.Default.Check, null)
        }
    }
}

@Composable
internal fun ScoutProjectPicker(browser: ScoutConversationBrowser, enabled: Boolean) {
    val state = browser.state
    var expanded by rememberSaveable { mutableStateOf(false) }
    val projects = state.activeProjects
    val name = projects.firstOrNull { it.id == state.projectID }?.name ?: stringResource(R.string.threads_all_projects)
    Box {
        TextButton(onClick = { expanded = true }, enabled = enabled && projects.isNotEmpty()) {
            Text(stringResource(R.string.threads_project, name), maxLines = 2, overflow = TextOverflow.Ellipsis)
            Icon(Icons.Default.KeyboardArrowDown, null)
        }
        DropdownMenu(expanded = expanded && enabled, onDismissRequest = { expanded = false }) {
            DropdownMenuItem(text = { Text(stringResource(R.string.threads_all_projects)) }, onClick = {
                state.selectProject(null)
                expanded = false
            })
            for (project in projects) {
                DropdownMenuItem(text = { Text(project.name) }, trailingIcon = {
                    if (state.projectID == project.id) Icon(Icons.Default.Check, null)
                }, onClick = { state.selectProject(project.id); expanded = false })
            }
        }
    }
}

@Composable
private fun threadSourceName(source: ScoutThreadSource): String = when (source) {
    ScoutThreadSource.All -> stringResource(R.string.guardian_source_all)
    ScoutThreadSource.Codexify -> stringResource(R.string.guardian_source_codexify)
    ScoutThreadSource.OpenAI -> stringResource(R.string.guardian_source_chatgpt)
    ScoutThreadSource.Anthropic -> stringResource(R.string.guardian_source_claude)
}
