package ai.resonantconstructs.codexify.scout.ui

import ai.resonantconstructs.codexify.scout.R
import ai.resonantconstructs.codexify.scout.connection.ScoutAuthMode
import ai.resonantconstructs.codexify.scout.connection.ScoutEndpointProfile
import ai.resonantconstructs.codexify.scout.conversation.ScoutComposer
import ai.resonantconstructs.codexify.scout.conversation.ScoutConversationBrowser
import ai.resonantconstructs.codexify.scout.conversation.ScoutConversationRead
import ai.resonantconstructs.codexify.scout.conversation.ScoutManagementNotice
import ai.resonantconstructs.codexify.scout.conversation.ScoutMessage
import ai.resonantconstructs.codexify.scout.conversation.ScoutReplyProgress
import ai.resonantconstructs.codexify.scout.conversation.ScoutSandboxWidget
import ai.resonantconstructs.codexify.scout.conversation.ScoutThreadSummary
import ai.resonantconstructs.codexify.scout.conversation.ScoutWidgetSource
import ai.resonantconstructs.codexify.scout.design.LocalScoutAccent
import ai.resonantconstructs.codexify.scout.design.asColor
import ai.resonantconstructs.codexify.scout.design.generated.CodexifyDesignTokens as Tokens
import ai.resonantconstructs.codexify.scout.design.scoutAccentContent
import ai.resonantconstructs.codexify.scout.design.scoutCanvasStops
import ai.resonantconstructs.codexify.scout.design.scoutRadius
import ai.resonantconstructs.codexify.scout.design.scoutSpacing
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyListState
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.Edit
import androidx.compose.material.icons.filled.Info
import androidx.compose.material.icons.filled.KeyboardArrowUp
import androidx.compose.material.icons.filled.MoreVert
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.DrawerDefaults
import androidx.compose.material3.DrawerValue
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalDrawerSheet
import androidx.compose.material3.ModalNavigationDrawer
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.rememberDrawerState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawWithCache
import androidx.compose.ui.draw.rotate
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusProperties
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.focus.onFocusChanged
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.geometry.RoundRect
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Outline
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.RectangleShape
import androidx.compose.ui.graphics.Shape
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.layout.Layout
import androidx.compose.ui.layout.layout
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.platform.LocalSoftwareKeyboardController
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Constraints
import androidx.compose.ui.unit.Density
import androidx.compose.ui.unit.LayoutDirection
import androidx.compose.ui.unit.dp
import kotlin.math.pow
import kotlinx.coroutines.launch

@OptIn(ExperimentalMaterial3Api::class)
@Composable
internal fun ScoutConversationScreen(
    browser: ScoutConversationBrowser,
    selectedProfile: ScoutEndpointProfile?,
    credentialGeneration: Long,
    transcriptScroll: LazyListState = key(browser.state.thread?.id) { rememberLazyListState() },
    onNavigate: (ScoutRoute) -> Unit,
    onAuxiliary: ((ScoutAuxiliary) -> Unit)? = null,
) {
    val state = browser.state
    val active = state.active(selectedProfile, credentialGeneration)
    val colors = MaterialTheme.colorScheme
    val dark = isSystemInDarkTheme()
    val accent = LocalScoutAccent.current
    val backdrop = remember(accent, dark) {
        Brush.verticalGradient(*scoutCanvasStops(accent, dark))
    }
    val drawerState = rememberDrawerState(DrawerValue.Closed)
    val drawerFocus = remember { FocusRequester() }
    val openerFocus = remember { FocusRequester() }
    val focus = LocalFocusManager.current
    val keyboard = LocalSoftwareKeyboardController.current
    val scope = rememberCoroutineScope()
    var projectTab by rememberSaveable { mutableStateOf(false) }
    var wideDrawer by rememberSaveable { mutableStateOf(true) }
    var overflow by rememberSaveable { mutableStateOf(false) }
    val opened = state.thread
    var inspect by remember(opened?.id, state.profile, credentialGeneration) { mutableStateOf(false) }
    var rename by remember(opened?.id, state.profile, credentialGeneration) { mutableStateOf(false) }
    val endpointLabel = selectedProfile?.name?.let { stringResource(R.string.conversation_profile, it) }

    LaunchedEffect(active, opened?.id, state.drafting) {
        if (active && opened == null && !state.drafting) browser.newDraft()
    }

    val viewportWidth = LocalConfiguration.current.screenWidthDp.dp
    val wide = viewportWidth >= 840.dp
    val drawerRim = if (dark) Tokens.Semantic.panelBezel.asColor() else colors.outlineVariant
    BoxWithConstraints(Modifier.fillMaxSize().background(backdrop)) {
        val drawerWidth = if (wide) 320.dp else minOf(maxWidth * 0.82f, 330.dp)
        val keepWideDrawer = wide && wideDrawer

        LaunchedEffect(wide) { if (wide) drawerState.close() }
        var modalFocused by remember { mutableStateOf(false) }
        LaunchedEffect(drawerState.currentValue, wide) {
            if (!wide && drawerState.isOpen) {
                drawerFocus.requestFocus()
                modalFocused = true
            } else if (modalFocused) {
                modalFocused = false
                openerFocus.requestFocus()
            }
        }

        fun closeDrawer() {
            if (wide) {
                wideDrawer = false
                openerFocus.requestFocus()
            } else scope.launch { drawerState.close() }
        }

        fun openDrawer() {
            focus.clearFocus()
            keyboard?.hide()
            if (wide) wideDrawer = true else scope.launch { drawerState.open() }
        }

        fun leaveDrawer(action: () -> Unit) {
            scope.launch {
                if (!wide) drawerState.snapTo(DrawerValue.Closed)
                action()
            }
        }

        val drawerBody: @Composable () -> Unit = {
            ScoutGuardianDrawer(
                browser = browser, active = active, projectTab = projectTab,
                onTab = { nextTab ->
                    if (nextTab != projectTab) {
                        focus.clearFocus()
                        keyboard?.hide()
                        projectTab = nextTab
                    }
                },
                onClose = { closeDrawer() },
                onSelection = {
                    focus.clearFocus()
                    keyboard?.hide()
                    if (!wide) closeDrawer()
                },
                onNavigate = { route -> leaveDrawer { onNavigate(route) } },
                onSettings = { leaveDrawer { onAuxiliary?.invoke(ScoutAuxiliary.Settings) } },
                initialFocus = drawerFocus,
            )
        }

        BackHandler(!wide && drawerState.isOpen) { closeDrawer() }
        ModalNavigationDrawer(
            drawerState = drawerState,
            gesturesEnabled = !wide && drawerState.isOpen,
            scrimColor = Color.Black.copy(alpha = 0.40f),
            drawerContent = {
                if (!wide) ModalDrawerSheet(
                    drawerState = drawerState, modifier = Modifier.width(drawerWidth).then(
                        if (drawerState.currentValue == DrawerValue.Closed && drawerState.targetValue == DrawerValue.Closed)
                            Modifier.clearAndSetSemantics {} else Modifier,
                    ),
                    drawerShape = RectangleShape,
                    drawerContainerColor = Color.Transparent,
                    drawerContentColor = colors.onBackground,
                    drawerTonalElevation = 0.dp,
                    windowInsets = WindowInsets(0, 0, 0, 0),
                ) {
                    // Keep the face and rim together inside Material's predictive back transforms.
                    Box(
                        Modifier.fillMaxSize().scoutDrawerRim(drawerRim)
                            .background(colors.background, scoutDrawerShape).clip(scoutDrawerShape)
                            .windowInsetsPadding(DrawerDefaults.windowInsets),
                    ) { drawerBody() }
                }
            },
        ) {
            Box(Modifier.fillMaxSize()) {
                Column(
                    Modifier.fillMaxSize().then(
                        if (!wide && drawerState.isOpen) Modifier.clearAndSetSemantics {} else Modifier,
                    ).padding(start = if (keepWideDrawer) drawerWidth else 0.dp)
                        .safeDrawingPadding().imePadding().padding(horizontal = scoutSpacing),
                    verticalArrangement = Arrangement.spacedBy(scoutSpacing / 2),
                ) {
                    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                        ScoutRoundControl(
                            label = stringResource(if (keepWideDrawer) R.string.guardian_close_drawer else R.string.guardian_open_drawer),
                            modifier = Modifier.focusRequester(openerFocus).focusProperties { canFocus = true }.semantics {
                                if (endpointLabel != null) stateDescription = endpointLabel
                            },
                            onClick = { if (keepWideDrawer) closeDrawer() else openDrawer() },
                        ) { Icon(painterResource(R.drawable.ic_scout_drawer), null, Modifier.size(24.dp)) }
                        Spacer(Modifier.weight(1f))
                        Surface(shape = CircleShape, color = colors.surface, contentColor = colors.onSurface,
                            border = BorderStroke(1.dp, colors.outline)) {
                            Row {
                                Box {
                                    IconButton(onClick = { overflow = true }, enabled = !state.turnsWorking &&
                                        (onAuxiliary != null || active && opened != null)) {
                                        Icon(Icons.Default.MoreVert, stringResource(R.string.workspace_more_options), Modifier.rotate(90f))
                                    }
                                    DropdownMenu(expanded = overflow, onDismissRequest = { overflow = false }) {
                                        if (active && opened != null) {
                                            DropdownMenuItem(text = { Text(stringResource(R.string.conversation_back_threads)) },
                                                onClick = { overflow = false; browser.closeThread(); openDrawer() })
                                            DropdownMenuItem(text = { Text(stringResource(R.string.conversation_refresh)) },
                                                onClick = { overflow = false; browser.loadMessages() })
                                        }
                                        if (onAuxiliary != null) for (destination in ScoutAuxiliary.entries) {
                                            DropdownMenuItem(text = { Text(stringResource(destination.label)) }, onClick = {
                                                overflow = false
                                                onAuxiliary(destination)
                                            })
                                        }
                                    }
                                }
                                if (active && opened != null) {
                                    IconButton(enabled = !state.turnsWorking, onClick = { inspect = true }) {
                                        Icon(Icons.Default.Info, stringResource(R.string.inspector_title))
                                    }
                                    IconButton(enabled = !state.turnsWorking, onClick = { rename = true }) {
                                        Icon(Icons.Default.Edit, stringResource(R.string.thread_rename))
                                    }
                                }
                            }
                        }
                    }
                    state.managementNotice?.let { notice ->
                        val label = when (notice) {
                            ScoutManagementNotice.ProjectCreated -> R.string.project_created
                            ScoutManagementNotice.Renamed -> R.string.thread_renamed
                            ScoutManagementNotice.NotSent -> R.string.management_not_sent
                            ScoutManagementNotice.Uncertain -> R.string.management_uncertain
                        }
                        Text(stringResource(label), color = colors.onSurface,
                            modifier = Modifier.semantics { liveRegion = LiveRegionMode.Polite })
                    }
                    Box(Modifier.fillMaxWidth().weight(1f), contentAlignment = Alignment.Center) {
                        if (active && opened != null) {
                            key(opened.id) {
                                TranscriptPane(browser, opened, transcriptScroll,
                                    Modifier.widthIn(max = 840.dp).fillMaxSize())
                            }
                        } else {
                            ScoutGuardianInvitation(
                                selectedProfile, active, state.threads.failure,
                                onSettings = onAuxiliary?.let { { it(ScoutAuxiliary.Settings) } },
                            )
                        }
                    }
                    Column(
                        Modifier.align(Alignment.CenterHorizontally).widthIn(max = 840.dp).fillMaxWidth()
                            .padding(bottom = scoutSpacing / 2),
                        horizontalAlignment = Alignment.CenterHorizontally,
                    ) {
                        if (active && opened == null) ScoutProjectPicker(browser, !state.turnsWorking)
                        MessageComposer(browser, active, onReviewThreads = ::openDrawer)
                    }
                }
                if (keepWideDrawer) {
                    Surface(
                        Modifier.width(drawerWidth).fillMaxHeight().scoutDrawerRim(drawerRim),
                        shape = scoutDrawerShape,
                        color = colors.background,
                    ) {
                        Box(Modifier.safeDrawingPadding()) { drawerBody() }
                    }
                }
            }
        }
    }
    if (active && opened != null && selectedProfile != null) {
        if (inspect) ScoutThreadInspector(browser, selectedProfile, opened.id) { inspect = false }
        if (rename) ManagementDialog(stringResource(R.string.thread_rename), opened.title.orEmpty(), { rename = false }) {
            rename = false
            browser.renameThread(it)
        }
    }

}

private val scoutDrawerBend = 22.dp

private val scoutDrawerShape = object : Shape {
    override fun createOutline(size: Size, layoutDirection: LayoutDirection, density: Density): Outline {
        val edge = scoutDrawerEdge(size, layoutDirection, with(density) { scoutDrawerBend.toPx() }, inset = 0f)
        val leading = if (layoutDirection == LayoutDirection.Ltr) 0f else size.width
        return Outline.Generic(edge.apply {
            lineTo(leading, size.height)
            lineTo(leading, 0f)
            close()
        })
    }
}

private fun scoutDrawerEdge(size: Size, layoutDirection: LayoutDirection, radius: Float, inset: Float): Path {
    val direction = if (layoutDirection == LayoutDirection.Ltr) 1f else -1f
    val trailing = if (layoutDirection == LayoutDirection.Ltr) size.width else 0f
    val side = trailing - direction * inset
    val bend = (radius - inset).coerceAtLeast(0f)
    val shoulder = side - direction * bend
    // The 6 dp source bleed is already included in Android's full sheet bounds.
    val top = inset
    val bottom = size.height - inset
    return Path().apply {
        moveTo(shoulder, top)
        quadraticTo(side, top, side, top + bend)
        lineTo(side, bottom - bend)
        quadraticTo(side, bottom, shoulder, bottom)
    }
}

private fun Modifier.scoutDrawerRim(ink: Color): Modifier = drawWithCache {
    val stroke = Stroke(Tokens.Semantic.frame.logicalUnits.dp.toPx())
    val outerInset = stroke.width / 2f
    val innerInset = outerInset + (Tokens.Semantic.bezel.logicalUnits / 2).dp.toPx()
    val radius = scoutDrawerBend.toPx()
    val outer = scoutDrawerEdge(size, layoutDirection, radius, outerInset)
    val inner = scoutDrawerEdge(size, layoutDirection, radius, innerInset)
    val innerInk = ink.copy(alpha = ink.alpha * 0.6f)
    onDrawWithContent {
        drawContent()
        drawPath(outer, ink, style = stroke)
        drawPath(inner, innerInk, style = stroke)
    }
}

@Composable
private fun ScoutGuardianInvitation(
    profile: ScoutEndpointProfile?,
    active: Boolean,
    failure: ScoutConversationRead<Nothing>?,
    onSettings: (() -> Unit)?,
) {
    val colors = MaterialTheme.colorScheme
    val headline = MaterialTheme.typography.headlineLarge
    val headingHeight = with(LocalDensity.current) { headline.lineHeight.toDp() }
    BoxWithConstraints(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
        val showInvitation = maxHeight >= headingHeight
        Column(
            Modifier.widthIn(max = 520.dp).verticalScroll(rememberScrollState()),
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            if (showInvitation) {
                Text(stringResource(R.string.guardian_invitation),
                    modifier = Modifier.semantics { heading() }, textAlign = TextAlign.Center,
                    style = headline, fontWeight = FontWeight.Bold, color = colors.onBackground)
            }
            if (profile == null) {
                Text(stringResource(R.string.foundation_description),
                    textAlign = TextAlign.Center, color = colors.onSurfaceVariant)
            } else if (!active) {
                Text(stringResource(R.string.conversation_profile_pending), color = colors.onSurfaceVariant)
            } else if (failure != null) {
                Text(readError(failure), textAlign = TextAlign.Center, color = colors.onSurfaceVariant)
            }
            if (onSettings != null && (profile == null || failure != null)) {
                TextButton(onClick = onSettings) { Text(stringResource(R.string.connection_settings)) }
            }
        }
    }
}

@Composable
private fun ScoutRoundControl(
    label: String,
    modifier: Modifier = Modifier,
    enabled: Boolean = true,
    emphasized: Boolean = false,
    onClick: () -> Unit,
    content: @Composable () -> Unit,
) {
    val colors = MaterialTheme.colorScheme
    val accent = LocalScoutAccent.current
    val ink = if (emphasized) scoutAccentContent(accent) else if (enabled) colors.onSurface else colors.onSurfaceVariant
    var focused by remember { mutableStateOf(false) }
    val edge = when {
        !enabled -> colors.outlineVariant
        focused && emphasized -> ink
        focused -> colors.primary
        else -> colors.outline
    }
    Surface(
        modifier = Modifier.size(48.dp).drawWithCache {
            val radius = size.minDimension / 2
            // Translate the 4 pt blur into a 4 dp falloff centered on the offset silhouette.
            val halfFalloff = 4.dp.toPx() / 2
            val shadowRadius = radius + halfFalloff
            val shadowCenter = Offset(size.width / 2, size.height / 2 + 2.dp.toPx())
            val shadow = Brush.radialGradient(
                (radius - halfFalloff) / shadowRadius to Color.Black.copy(alpha = 0.14f),
                radius / shadowRadius to Color.Black.copy(alpha = 0.07f),
                1f to Color.Black.copy(alpha = 0f),
                center = shadowCenter,
                radius = shadowRadius,
            )
            val stroke = Stroke(1.dp.toPx())
            onDrawWithContent {
                drawCircle(shadow, radius = shadowRadius, center = shadowCenter)
                drawContent()
                drawCircle(edge, radius = radius - stroke.width / 2, style = stroke)
            }
        },
        shape = CircleShape,
        color = if (emphasized) accent else colors.surface,
        contentColor = ink,
    ) {
        IconButton(
            enabled = enabled, onClick = onClick,
            modifier = modifier.onFocusChanged { focused = it.isFocused }.semantics { contentDescription = label },
        ) { content() }
    }
}

@Composable
private fun TranscriptPane(
    browser: ScoutConversationBrowser,
    thread: ScoutThreadSummary,
    scroll: LazyListState,
    modifier: Modifier,
) {
    val title = thread.title?.takeIf(String::isNotBlank) ?: stringResource(R.string.thread_untitled, thread.id)
    val profile = browser.state.profile
    val generation = browser.state.credentialGeneration
    val colors = MaterialTheme.colorScheme
    val pages = browser.state.messages
    // Android font scale has no direct counterpart to SwiftUI accessibility categories.
    val requestWidthFraction = if (LocalDensity.current.fontScale >= 1.5f) 0.85f else 2f / 3f
    var widgetToSave by remember(thread.id, profile, generation) { mutableStateOf<Pair<ScoutMessage, ScoutSandboxWidget>?>(null) }
    LazyColumn(modifier.testTag("guardian-transcript"), state = scroll,
        verticalArrangement = Arrangement.spacedBy(scoutSpacing)) {
        item {
            Box(Modifier.fillMaxWidth().padding(vertical = scoutSpacing), contentAlignment = Alignment.Center) {
                Surface(shape = CircleShape, color = colors.surface, contentColor = colors.onSurface,
                    border = BorderStroke(1.dp, colors.outline)) {
                    Text(title, style = MaterialTheme.typography.titleMedium,
                        modifier = Modifier.padding(horizontal = scoutSpacing, vertical = scoutSpacing / 2)
                            .semantics { heading() }, maxLines = 2, overflow = TextOverflow.Ellipsis)
                }
            }
            if (pages.loading) LinearProgressIndicator(Modifier.fillMaxWidth())
            pages.failure?.let { Text(readError(it), color = colors.onSurface) }
            if (pages.loaded && pages.rows.isEmpty() && pages.failure == null && !pages.loading) {
                Text(stringResource(R.string.transcript_empty), color = colors.onSurface)
            }
        }
        if (pages.nextOffset != null) {
            item {
                TextButton(enabled = !pages.loading && !browser.state.turnsWorking,
                    onClick = { browser.loadMessages(append = true) }) {
                    Text(stringResource(R.string.conversation_more))
                }
            }
        }
        items(pages.rows, key = { it.id }) { message ->
            val user = message.role == "user"
            Box(Modifier.fillMaxWidth(), contentAlignment = if (user) Alignment.CenterEnd else Alignment.CenterStart) {
                val surfaceWidth = if (user) {
                    Modifier.layout { measurable, constraints ->
                        val capped = (constraints.maxWidth * requestWidthFraction).toInt()
                        val child = measurable.measure(constraints.copy(maxWidth = capped))
                        layout(child.width, child.height) { child.placeRelative(0, 0) }
                    }.scoutRequestBezel()
                } else Modifier.fillMaxWidth()
                Surface(
                    shape = RoundedCornerShape(scoutRadius),
                    color = Color.Transparent,
                    contentColor = colors.onSurface,
                    modifier = surfaceWidth.testTag("guardian-message-${message.id}"),
                ) {
                    val padding = if (user) requestBezelInset + Tokens.Components.cardPadding.logicalUnits.dp else scoutSpacing
                    Column(Modifier.padding(padding)) {
                        val role = when (message.role) {
                            "user" -> stringResource(R.string.message_user)
                            "assistant" -> stringResource(R.string.message_guardian)
                            else -> message.role
                        }
                        val date = scoutThreadDate(message.createdAt)
                        if (user && date != null) {
                            ScoutRequestMetadata(role, date)
                        } else {
                            Text(role, style = MaterialTheme.typography.titleSmall)
                            if (date != null) {
                                Text(date, style = MaterialTheme.typography.labelSmall, color = colors.onSurfaceVariant)
                            }
                        }
                        val content = message.content
                        if (content == null) Text(stringResource(R.string.message_unavailable))
                        else ScoutTranscriptText(content, markdown = message.role == "assistant", saveWidget =
                            if (profile?.authenticationMode == ScoutAuthMode.remoteSession && message.role == "assistant" && message.id > 0) {
                                { widget -> widgetToSave = message to widget }
                            } else null)
                    }
                }
            }
        }

    }
    widgetToSave?.let { (message, widget) ->
        if (profile != null && widget.markerIndex != null) {
            ScoutWidgetSaveDialog(browser, profile, generation, message,
                ScoutWidgetSource(thread.id, message.id, widget.markerIndex), widget.title) { widgetToSave = null }
        }
    }

}

private val requestBezelInset = (Tokens.Semantic.bezel.logicalUnits / 2).dp

@Composable
private fun ScoutRequestMetadata(role: String, date: String) {
    Layout(content = {
        Text(role, style = MaterialTheme.typography.titleSmall)
        Text(date, style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
    }) { (roleText, dateText), constraints ->
        val labelConstraints = Constraints(maxWidth = constraints.maxWidth, maxHeight = constraints.maxHeight)
        val roleLabel = roleText.measure(labelConstraints)
        val dateLabel = dateText.measure(labelConstraints)
        val horizontalGap = scoutSpacing.roundToPx()
        val verticalGap = 2.dp.roundToPx()
        val rowWidth = roleLabel.width + horizontalGap + dateLabel.width
        if (rowWidth <= constraints.maxWidth) {
            val height = maxOf(roleLabel.height, dateLabel.height)
            layout(rowWidth, height) {
                roleLabel.placeRelative(0, (height - roleLabel.height) / 2)
                dateLabel.placeRelative(roleLabel.width + horizontalGap, (height - dateLabel.height) / 2)
            }
        } else {
            layout(maxOf(roleLabel.width, dateLabel.width), roleLabel.height + verticalGap + dateLabel.height) {
                roleLabel.placeRelative(0, 0)
                dateLabel.placeRelative(0, roleLabel.height + verticalGap)
            }
        }
    }
}

@Composable
private fun Modifier.scoutRequestBezel(): Modifier {
    val dark = isSystemInDarkTheme()
    val colors = MaterialTheme.colorScheme
    val panel = Tokens.Semantic.panelBg.asColor()
    val base = if (dark) panel else colors.outlineVariant
    val top = if (dark) Tokens.Semantic.chipBg.asColor() else colors.surface
    val paper = if (dark) Tokens.Semantic.panelSheet.asColor() else colors.background
    val highlight = if (dark) Tokens.Semantic.panelBezel.asColor() else colors.background
    val frame = Tokens.Semantic.frame.logicalUnits.dp
    val shadowOpacity = Tokens.Semantic.panelBezel.alpha.toFloat()
    return drawWithCache {
        val radius = scoutRadius.toPx()
        val bezel = requestBezelInset.toPx()
        val shadowOffset = frame.toPx()
        val stroke = Stroke(shadowOffset / 2)
        val rim = bezel - stroke.width
        val halfStroke = stroke.width / 2
        val rtl = layoutDirection == LayoutDirection.Rtl

        fun outline(inset: Float, offsetY: Float = 0f) = Path().apply {
            addRoundRect(RoundRect(
                Rect(inset, inset + offsetY, size.width - inset, size.height - inset + offsetY),
                CornerRadius(radius - inset),
            ))
        }

        fun diagonal(colors: List<Color>, inset: Float = 0f): Brush {
            val left = inset
            val right = size.width - inset
            return Brush.linearGradient(
                colors,
                start = Offset(if (rtl) right else left, inset),
                end = Offset(if (rtl) left else right, size.height - inset),
            )
        }

        val outer = outline(0f)
        val outerEdge = outline(halfStroke)
        val middle = outline(rim)
        val face = outline(bezel)
        val faceEdge = outline(bezel + halfStroke)
        val outerFill = diagonal(listOf(top, base))
        val rimFill = Brush.verticalGradient(listOf(base, top), startY = rim, endY = size.height - rim)
        val faceLight = diagonal(listOf(highlight, highlight.copy(alpha = 0f)), inset = bezel)
        val edgeLight = diagonal(listOf(highlight, Color.Transparent, base))

        // Feather the offset rounded silhouette across the 1.5 dp reference radius.
        val shadowBands = 4
        val shadow = List(shadowBands) { band ->
            val spread = shadowOffset * (band + 0.5f) / shadowBands
            outline(-spread, offsetY = shadowOffset)
        }
        val shadowInk = panel.copy(alpha = 1f - (1f - shadowOpacity).pow(1f / shadowBands))

        onDrawBehind {
            for (band in shadow) drawPath(band, shadowInk)
            drawPath(outer, outerFill)
            drawPath(middle, rimFill)
            drawPath(outerEdge, edgeLight, style = stroke)
            drawPath(face, paper)
            drawPath(face, faceLight)
            drawPath(faceEdge, base, style = stroke)
        }
    }
}

@Composable
internal fun ManagementDialog(title: String, initial: String, dismiss: () -> Unit, commit: (String) -> Unit) {
    var value by remember(initial) { mutableStateOf(initial) }
    AlertDialog(
        onDismissRequest = dismiss,
        title = { Text(title) },
        text = {
            OutlinedTextField(value, { value = it }, Modifier.fillMaxWidth(), singleLine = true,
                label = { Text(stringResource(R.string.management_name)) })
        },
        confirmButton = {
            TextButton(enabled = value.isNotBlank(), onClick = { commit(value) }) {
                Text(stringResource(R.string.management_save))
            }
        },
        dismissButton = { TextButton(onClick = dismiss) { Text(stringResource(R.string.management_cancel)) } },
    )

}

@Composable
private fun MessageComposer(browser: ScoutConversationBrowser, active: Boolean, onReviewThreads: () -> Unit) {
    val state = browser.state
    val turn = state.composer.current.takeIf { active }
    val colors = MaterialTheme.colorScheme
    val fieldLabel = stringResource(R.string.guardian_message_label)
    val editable = turn?.editable == true && !state.turnsWorking
    val canSend = editable && turn?.text?.isNotBlank() == true
    val canRequest = turn?.canRequest == true && state.thread != null && turn.text.isBlank() && !state.turnsWorking
    val watch = active && state.composer.watched() != null
    var options by rememberSaveable { mutableStateOf(false) }
    val keyboard = LocalSoftwareKeyboardController.current
    val focus = LocalFocusManager.current

    Column(Modifier.fillMaxWidth()) {
        if (turn != null) {
            val status = when (turn.phase) {
                ScoutComposer.Phase.Idle -> null
                ScoutComposer.Phase.Recovering -> R.string.composer_recovering
                ScoutComposer.Phase.RecoveryUnavailable -> R.string.composer_recovery_unavailable
                ScoutComposer.Phase.Saving -> R.string.composer_saving
                ScoutComposer.Phase.Saved -> R.string.composer_saved
                ScoutComposer.Phase.Requesting -> R.string.composer_requesting
                ScoutComposer.Phase.Accepted, ScoutComposer.Phase.UncertainResponse -> when (turn.progress) {
                    ScoutReplyProgress.Preparing -> R.string.composer_preparing
                    ScoutReplyProgress.Writing -> R.string.composer_writing
                    null -> if (turn.phase == ScoutComposer.Phase.Accepted) R.string.composer_accepted
                        else R.string.composer_uncertain_response
                }
                ScoutComposer.Phase.NotSent -> R.string.composer_not_sent
                ScoutComposer.Phase.ResponseNotSent -> R.string.composer_response_not_sent
                ScoutComposer.Phase.UncertainMessage -> R.string.composer_uncertain_message
                ScoutComposer.Phase.ReplySaved -> R.string.composer_reply_saved
                ScoutComposer.Phase.ReplyFailed -> R.string.composer_reply_failed
                ScoutComposer.Phase.ReplyCancelled -> R.string.composer_reply_cancelled
            }
            status?.let {
                Text(stringResource(it), color = colors.onSurface, modifier = Modifier.semantics { liveRegion = LiveRegionMode.Polite })
            }
            if (turn.phase == ScoutComposer.Phase.UncertainMessage) {
                UnconfirmedMessageActions(browser, turn, onReviewThreads)
            }
            if (turn.phase == ScoutComposer.Phase.RecoveryUnavailable) {
                TextButton(onClick = browser::recoverReply) { Text(stringResource(R.string.composer_check)) }
            }
            if (state.composer.watched() != null) {
                TextButton(enabled = !turn.observing, onClick = browser::checkReply) {
                    Text(stringResource(if (turn.observing) R.string.composer_checking else R.string.composer_check))
                }
            }
        }
        Row(
            Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(scoutSpacing / 2),
            verticalAlignment = Alignment.Bottom,
        ) {
            Box {
                ScoutRoundControl(
                    label = stringResource(R.string.guardian_composer_options),
                    enabled = active && !state.turnsWorking, onClick = {
                        focus.clearFocus()
                        keyboard?.hide()
                        options = true
                    },
                ) { Icon(Icons.Default.Add, null) }
                DropdownMenu(expanded = options && active, onDismissRequest = { options = false }) {
                    DropdownMenuItem(
                        text = { Text(stringResource(R.string.composer_save_only)) },
                        enabled = canSend,
                        onClick = { options = false; browser.send(requestReply = false) },
                    )
                    DropdownMenuItem(
                        text = { Text(stringResource(R.string.composer_reply_only)) },
                        enabled = canRequest,
                        onClick = { options = false; browser.requestReply() },
                    )
                    if (watch) DropdownMenuItem(
                        text = { Text(stringResource(R.string.composer_check)) },
                        enabled = turn?.observing == false,
                        onClick = { options = false; browser.checkReply() },
                    )
                }
            }
            OutlinedTextField(
                value = if (editable) turn?.text.orEmpty() else "", onValueChange = { turn?.text = it },
                modifier = Modifier.weight(1f).semantics { contentDescription = fieldLabel },
                enabled = editable, placeholder = { Text(stringResource(R.string.guardian_message_hint), maxLines = 2) },
                maxLines = 3, shape = RoundedCornerShape(scoutRadius * 2),
            )
            ScoutRoundControl(
                label = stringResource(R.string.composer_send), enabled = canSend, emphasized = canSend,
                onClick = { keyboard?.hide(); browser.send(requestReply = true) },
            ) { Icon(Icons.Default.KeyboardArrowUp, null) }
        }
    }
}

@Composable
private fun UnconfirmedMessageActions(browser: ScoutConversationBrowser, turn: ScoutComposer.Turn, onReviewThreads: () -> Unit) {
    var confirmDiscard by remember(turn) { mutableStateOf(false) }
    val isDraft = browser.state.thread == null
    val checking = if (isDraft) browser.state.threads.loading else browser.state.messages.loading
    TextButton(enabled = !checking, onClick = {
        if (isDraft) {
            browser.loadThreads()
            onReviewThreads()
        } else browser.loadMessages()
    }) {
        Text(stringResource(if (isDraft) R.string.composer_review_conversations else R.string.composer_refresh_transcript))
    }
    TextButton(onClick = { confirmDiscard = true }) {
        Text(stringResource(R.string.composer_discard_unconfirmed))
    }
    if (confirmDiscard) {
        AlertDialog(
            onDismissRequest = { confirmDiscard = false },
            title = { Text(stringResource(R.string.composer_discard_unconfirmed_title)) },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(scoutSpacing)) {
                    Text(stringResource(R.string.composer_discard_unconfirmed_description))
                    Text(turn.text, maxLines = 4, overflow = TextOverflow.Ellipsis)
                }
            },
            confirmButton = {
                TextButton(onClick = {
                    confirmDiscard = false
                    browser.state.composer.discardUnconfirmedMessage(turn)
                }) { Text(stringResource(R.string.composer_discard_local)) }
            },
            dismissButton = {
                TextButton(onClick = { confirmDiscard = false }) { Text(stringResource(R.string.management_cancel)) }
            },
        )
    }
}

@Composable
internal fun readError(error: ScoutConversationRead<Nothing>): String = when (error) {
    is ScoutConversationRead.HttpFailure -> if (error.status == 401 || error.status == 403) {
        stringResource(R.string.conversation_denied)
    } else stringResource(R.string.health_unexpected, error.status)
    is ScoutConversationRead.Rejected -> stringResource(R.string.conversation_denied)
    is ScoutConversationRead.CustodyFailure -> stringResource(R.string.profile_key_storage)
    ScoutConversationRead.CredentialsChanged -> stringResource(R.string.conversation_credential_changed)
    ScoutConversationRead.InvalidResponse, ScoutConversationRead.InvalidRequest -> stringResource(R.string.conversation_invalid_data)
    ScoutConversationRead.Unavailable -> stringResource(R.string.health_unavailable)
    is ScoutConversationRead.Page -> error("Expected read failure")
}

internal fun scoutThreadDate(timestamp: String?): String? =
    timestamp?.take(10)?.let { date ->
        runCatching {
            val parser = java.text.SimpleDateFormat("yyyy-MM-dd", java.util.Locale.ROOT).apply { isLenient = false }
            parser.parse(date)?.let(java.text.DateFormat.getDateInstance(java.text.DateFormat.MEDIUM)::format)
        }.getOrNull()
    }
