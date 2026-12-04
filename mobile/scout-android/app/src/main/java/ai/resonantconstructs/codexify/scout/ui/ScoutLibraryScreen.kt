package ai.resonantconstructs.codexify.scout.ui

import ai.resonantconstructs.codexify.scout.R
import ai.resonantconstructs.codexify.scout.connection.ScoutAuthMode
import ai.resonantconstructs.codexify.scout.connection.ScoutEndpointProfile
import ai.resonantconstructs.codexify.scout.connection.workspaceScope
import ai.resonantconstructs.codexify.scout.design.scoutRadius
import ai.resonantconstructs.codexify.scout.design.scoutSpacing
import ai.resonantconstructs.codexify.scout.library.ScoutLibraryFilter
import ai.resonantconstructs.codexify.scout.library.ScoutLibraryModel
import ai.resonantconstructs.codexify.scout.library.ScoutLibraryResource
import ai.resonantconstructs.codexify.scout.library.ScoutLibrarySource
import ai.resonantconstructs.codexify.scout.library.scoutTextPageEnd
import android.graphics.Bitmap
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.lazy.grid.rememberLazyGridState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.material3.FilterChip
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.derivedStateOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.Alignment
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LifecycleEventEffect
import kotlinx.coroutines.sync.Semaphore

@Composable
internal fun ScoutLibraryScreen(model: ScoutLibraryModel, profile: ScoutEndpointProfile?, generation: Long,
    onBack: () -> Unit, onAuxiliary: (ScoutAuxiliary) -> Unit) {
    LifecycleEventEffect(Lifecycle.Event.ON_STOP) { model.dismissWidget() }
    val colors = MaterialTheme.colorScheme
    val scope = profile.workspaceScope(generation)
    val thumbnailSlots = remember { Semaphore(2) }
    Column(Modifier.fillMaxSize().background(colors.background).safeDrawingPadding().padding(scoutSpacing),
        verticalArrangement = Arrangement.spacedBy(scoutSpacing)) {
        val ready = model.active(profile, generation)
        val preview = model.previewResource.takeIf { ready }
        ScoutWorkspaceActions(onBack = if (preview != null) model::closePreview else onBack,
            onAuxiliary = onAuxiliary, backLabel = if (preview == null) R.string.connection_back else R.string.library_back)
        Text(preview?.title ?: stringResource(R.string.library_title), color = colors.onSurface,
            style = MaterialTheme.typography.headlineMedium, modifier = Modifier.semantics { heading() })
        if (!ready) {
            Text(stringResource(R.string.conversation_profile_pending), color = colors.onSurfaceVariant)
            return@Column
        }
        if (preview != null) {
            LibraryPreview(model, preview)
            return@Column
        }
        Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(scoutSpacing)) {
            for (filter in ScoutLibraryFilter.values()) {
                FilterChip(selected = filter == model.filter, onClick = { model.select(filter) },
                    label = { Text(stringResource(filter.label)) })
            }
            TextButton(enabled = !model.loading, onClick = model::refresh) { Text(stringResource(R.string.conversation_refresh)) }
        }
        if (model.filter == ScoutLibraryFilter.Widgets && profile?.authenticationMode != ScoutAuthMode.remoteSession) {
            Text(stringResource(R.string.tip_widgets_account_only), color = colors.onSurfaceVariant)
            return@Column
        }
        if (model.loading) LinearProgressIndicator(Modifier.fillMaxWidth())
        val items = model.items
        when {
            model.authError -> Text(stringResource(R.string.conversation_denied), color = colors.onSurfaceVariant)
            model.incomplete -> Text(stringResource(R.string.library_partial), color = colors.onSurfaceVariant)
            !model.loading && items.isEmpty() -> Text(stringResource(R.string.library_empty), color = colors.onSurfaceVariant)
        }
        val cells = if (LocalDensity.current.fontScale > 1.3f) GridCells.Fixed(1) else GridCells.Adaptive(180.dp)
        val grid = rememberLazyGridState()
        val visibleKeys by remember(grid) { derivedStateOf { grid.layoutInfo.visibleItemsInfo.map { it.key }.toSet() } }
        LazyVerticalGrid(cells, Modifier.weight(1f), state = grid, verticalArrangement = Arrangement.spacedBy(scoutSpacing),
            horizontalArrangement = Arrangement.spacedBy(scoutSpacing)) {
            items(items, key = { it.id }) { item ->
                Surface(shape = RoundedCornerShape(scoutRadius), modifier = Modifier.fillMaxWidth()
                    .clickable(role = Role.Button) { model.open(item) }) {
                    Column(Modifier.padding(scoutSpacing)) {
                        if (item.image) key(scope, item) {
                            ScoutLibraryImageThumbnail(visible = item.id in visibleKeys) { model.imageThumbnail(item) }
                        }
                        if (item.widgetRevision != null) key(profile, generation, item) {
                            ScoutWidgetThumbnail(visible = item.id in visibleKeys, slots = thumbnailSlots) {
                                model.widgetThumbnail(item)
                            }
                        }
                        Text(item.title ?: stringResource(R.string.thread_untitled_search),
                            style = MaterialTheme.typography.titleMedium)
                        Text(stringResource(item.source.label), style = MaterialTheme.typography.labelMedium)
                        item.widgetRevision?.let { revision ->
                            Text(stringResource(R.string.widget_version, revision), style = MaterialTheme.typography.bodySmall)
                        }
                        item.createdAt?.let { Text(it, style = MaterialTheme.typography.bodySmall) }
                    }
                }
            }
            items(model.nextSources) { source ->
                TextButton(enabled = !model.loading, onClick = { model.more(source) }) {
                    Text(stringResource(R.string.library_more, stringResource(source.label)))
                }
            }
        }
    }
}

@Composable
private fun ScoutLibraryImageThumbnail(visible: Boolean, load: suspend () -> Bitmap?) {
    Surface(
        modifier = Modifier.fillMaxWidth().aspectRatio(16f / 9f),
        color = MaterialTheme.colorScheme.surfaceVariant,
        shape = RoundedCornerShape(scoutRadius / 2),
    ) {
        if (visible) {
            var image by remember { mutableStateOf<Bitmap?>(null) }
            var loaded by remember { mutableStateOf(false) }
            LaunchedEffect(Unit) {
                image = load()
                loaded = true
            }
            Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                val bitmap = image
                when {
                    bitmap != null -> Image(bitmap.asImageBitmap(), contentDescription = null,
                        modifier = Modifier.fillMaxSize().testTag("library-image-thumbnail"))
                    loaded -> Text(stringResource(R.string.library_preview_unavailable))
                    else -> LinearProgressIndicator()
                }
            }
        }
    }
}

@Composable
private fun LibraryPreview(model: ScoutLibraryModel, item: ScoutLibraryResource) {
    val colors = MaterialTheme.colorScheme
    val image = model.previewImage
    val text = model.previewText
    when {
        model.previewLoading -> LinearProgressIndicator(Modifier.fillMaxWidth())
        item.source == ScoutLibrarySource.Widgets -> SavedWidgetVersions(model, item)
        image != null -> Image(image.asImageBitmap(), contentDescription = item.title ?: stringResource(item.source.label),
            modifier = Modifier.fillMaxSize())
        text != null -> {
            var starts by remember(item.id, text) { mutableStateOf(listOf(0)) }
            val start = starts.last()
            val end = scoutTextPageEnd(text, start)
            Row(horizontalArrangement = Arrangement.spacedBy(scoutSpacing)) {
                TextButton(enabled = starts.size > 1, onClick = { starts = starts.dropLast(1) }) {
                    Text(stringResource(R.string.library_previous))
                }
                TextButton(enabled = end < text.length, onClick = { starts = starts + end }) {
                    Text(stringResource(R.string.library_next))
                }
            }
            androidx.compose.runtime.key(start) {
                SelectionContainer(Modifier.verticalScroll(rememberScrollState())) {
                    Text(text.substring(start, end), color = colors.onSurface)
                }
            }
        }
        else -> {
            Text(stringResource(R.string.library_preview_unavailable), color = colors.onSurfaceVariant)
            TextButton(onClick = { model.open(item) }) { Text(stringResource(R.string.library_retry_preview)) }
        }
    }
}

@Composable
private fun SavedWidgetVersions(model: ScoutLibraryModel, item: ScoutLibraryResource) {
    val revisions = model.widgetRevisions
    if (revisions == null) {
        Text(stringResource(R.string.library_preview_unavailable), color = MaterialTheme.colorScheme.onSurfaceVariant)
        return
    }
    if (model.widgetLaunchFailed) Text(stringResource(R.string.widget_preview_unavailable))
    LazyColumn(verticalArrangement = Arrangement.spacedBy(scoutSpacing / 2)) {
        items(revisions, key = { it }) { revision ->
            TextButton(onClick = { model.launchWidget(revision) }) {
                Text(stringResource(R.string.widget_launch_version, revision))
            }
        }
    }
    model.launchedWidget?.let { widget ->
        ScoutSandboxWidgetDialog(widget, item.title ?: stringResource(R.string.widget_title), model::dismissWidget)
    }
}

private val ScoutLibraryFilter.label get() = when (this) {
    ScoutLibraryFilter.All -> R.string.library_all
    ScoutLibraryFilter.Gallery -> R.string.library_gallery
    ScoutLibraryFilter.Documents -> R.string.library_documents
    ScoutLibraryFilter.Widgets -> R.string.library_widgets
}
private val ScoutLibrarySource.label get() = when (this) {
    ScoutLibrarySource.UploadedImages -> R.string.library_uploaded
    ScoutLibrarySource.GeneratedImages -> R.string.library_generated
    ScoutLibrarySource.Documents -> R.string.library_documents
    ScoutLibrarySource.Widgets -> R.string.library_widgets
}
