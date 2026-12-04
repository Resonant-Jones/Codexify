package ai.resonantconstructs.codexify.scout.library

import android.app.Application
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Matrix
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.exifinterface.media.ExifInterface
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import ai.resonantconstructs.codexify.scout.connection.ScoutEndpointProfile
import ai.resonantconstructs.codexify.scout.connection.ScoutHttpsReads
import ai.resonantconstructs.codexify.scout.connection.androidScoutCredentialVault
import ai.resonantconstructs.codexify.scout.connection.workspaceScope
import ai.resonantconstructs.codexify.scout.conversation.ScoutConversationRead
import ai.resonantconstructs.codexify.scout.conversation.ScoutSandboxWidget
import ai.resonantconstructs.codexify.scout.conversation.needsFreshConnection
import java.io.IOException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Semaphore
import kotlinx.coroutines.sync.withPermit
import kotlinx.coroutines.withContext
import okhttp3.HttpUrl.Companion.toHttpUrlOrNull

internal enum class ScoutLibraryFilter(val sources: List<ScoutLibrarySource>) {
    All(ScoutLibrarySource.values().toList()),
    Gallery(listOf(ScoutLibrarySource.UploadedImages, ScoutLibrarySource.GeneratedImages)),
    Documents(listOf(ScoutLibrarySource.Documents)),
    Widgets(listOf(ScoutLibrarySource.Widgets)),
}

internal class ScoutLibraryModel(application: Application, createTransport: () -> ScoutHttpsReads) : AndroidViewModel(application) {
    constructor(application: Application) : this(application, { ScoutHttpsReads() })

    private val reads by lazy { ScoutLibraryReads(androidScoutCredentialVault(application), createTransport()) }
    private val imageThumbnailSlots = Semaphore(2)
    private val pages = mutableStateMapOf<ScoutLibrarySource, ScoutLibraryPage>()
    private val requests = mutableStateMapOf<ScoutLibrarySource, Any>()
    private val failures = mutableStateMapOf<ScoutLibrarySource, Boolean>()
    private var profile by mutableStateOf<ScoutEndpointProfile?>(null)
    private var generation by mutableLongStateOf(0L)
    var filter by mutableStateOf(ScoutLibraryFilter.All)
        private set
    var authError by mutableStateOf(false)
        private set

    var previewResource by mutableStateOf<ScoutLibraryResource?>(null)
        private set
    var previewText by mutableStateOf<String?>(null)
        private set
    var previewImage by mutableStateOf<Bitmap?>(null)
        private set
    var previewLoading by mutableStateOf(false)
        private set
    var widgetRevisions by mutableStateOf<List<Long>?>(null)
        private set
    var launchedWidget by mutableStateOf<ScoutSandboxWidget?>(null)
        private set
    var widgetLaunchFailed by mutableStateOf(false)
        private set
    private var previewTicket: Any? = null

    val items get() = filter.sources.flatMap { pages[it]?.items.orEmpty() }.distinctBy { it.id }
        .sortedWith(compareByDescending<ScoutLibraryResource> { it.createdAt.orEmpty() }.thenBy { it.id })
    val loading get() = filter.sources.any { it in requests }
    val incomplete get() = filter.sources.any { failures[it] == true || pages[it]?.incomplete == true }
    val nextSources get() = filter.sources.filter { pages[it]?.next != null }

    fun active(selected: ScoutEndpointProfile?, credentialGeneration: Long): Boolean {
        val scope = selected.workspaceScope(credentialGeneration) ?: return false
        return scope == profile.workspaceScope(generation)
    }

    fun activate(endpoint: ScoutEndpointProfile?, credentialGeneration: Long) {
        if (active(endpoint, credentialGeneration)) return
        leave()
        profile = endpoint
        generation = credentialGeneration
        if (endpoint != null) refresh()
    }

    fun leave() {
        profile = null
        filter = ScoutLibraryFilter.All
        clearContent()
    }

    fun select(newFilter: ScoutLibraryFilter) {
        if (newFilter == filter) return
        filter = newFilter
        newFilter.sources.filter { it !in pages }.forEach { load(it, append = false) }
    }

    fun refresh() {
        clearContent()
        filter.sources.forEach { load(it, append = false) }
    }

    fun more(source: ScoutLibrarySource) { load(source, append = true) }

    private fun clearContent() {
        requests.clear()
        pages.clear()
        failures.clear()
        authError = false
        closePreview()
    }

    private fun load(source: ScoutLibrarySource, append: Boolean) {
        val endpoint = profile ?: return
        if (source in requests || authError) return
        val old = pages[source]
        val offset = if (append) old?.next ?: return else 0L
        val request = Any()
        requests[source] = request
        viewModelScope.launch {
            val result = withContext(Dispatchers.IO) { reads.page(endpoint, source, offset) }
            if (requests[source] !== request) return@launch
            requests.remove(source)
            failures.remove(source)
            when {
                result is ScoutConversationRead.Page -> {
                    val page = result.value
                    val items = if (append) (old!!.items + page.items).distinctBy { it.id } else page.items
                    pages[source] = ScoutLibraryPage(items, page.next,
                        page.incomplete || (append && old?.incomplete == true))
                }
                result.needsFreshConnection() -> {
                    clearContent()
                    authError = true
                }
                else -> failures[source] = true
            }
        }
    }

    fun open(resource: ScoutLibraryResource) {
        val endpoint = profile ?: return
        if (items.none { it === resource }) return
        closePreview()
        val ticket = Any()
        previewTicket = ticket
        previewResource = resource
        previewLoading = true
        viewModelScope.launch {
            val result = withContext(Dispatchers.IO) {
                val read = reads.preview(endpoint, resource)
                val bitmap = ((read as? ScoutConversationRead.Page)?.value as? ScoutLibraryPreview.Image)
                    ?.let { decodeScoutLibraryImage(it.bytes) }
                read to bitmap
            }
            if (previewTicket !== ticket) return@launch
            previewLoading = false
            if (result.first.needsFreshConnection()) {
                clearContent()
                authError = true
                return@launch
            }
            previewImage = result.second
            val preview = (result.first as? ScoutConversationRead.Page)?.value
            previewText = (preview as? ScoutLibraryPreview.Text)?.value
            widgetRevisions = (preview as? ScoutLibraryPreview.WidgetRevisions)?.revisions
        }
    }

    suspend fun imageThumbnail(resource: ScoutLibraryResource): Bitmap? {
        val endpoint = profile ?: return null
        val selectedGeneration = generation
        if (!resource.image) return null
        val source = resource.srcURL ?: return null
        val segments = scoutMediaURL(endpoint, source)?.toHttpUrlOrNull()?.pathSegments ?: return null
        if (segments.size < 3 || segments[0] != "media" || segments[1] !in setOf("images", "generated_images") ||
            segments.drop(2).any { it.isEmpty() || it == "." || it == ".." || '/' in it || '\\' in it }) return null

        fun ownsResource() = active(endpoint, selectedGeneration) && !authError && previewResource == null &&
            resource.source in filter.sources && pages[resource.source]?.items?.any { it === resource } == true

        return imageThumbnailSlots.withPermit {
            if (!ownsResource()) return@withPermit null
            val bitmap = withContext(Dispatchers.IO) {
                val image = (reads.preview(endpoint, resource) as? ScoutConversationRead.Page)?.value as? ScoutLibraryPreview.Image
                image?.let { decodeScoutLibraryImage(it.bytes, maxEdge = 600) }
            }
            bitmap.takeIf { ownsResource() }
        }
    }

    fun launchWidget(revision: Long) {
        val endpoint = profile ?: return
        val selected = previewResource ?: return
        if (previewLoading || launchedWidget != null || revision !in widgetRevisions.orEmpty()) return
        val ticket = Any()
        previewTicket = ticket
        previewLoading = true
        widgetLaunchFailed = false
        viewModelScope.launch {
            val result = withContext(Dispatchers.IO) { reads.widget(endpoint, selected, revision) }
            if (previewTicket !== ticket) return@launch
            previewLoading = false
            if (result.needsFreshConnection()) {
                clearContent()
                authError = true
                return@launch
            }
            launchedWidget = (result as? ScoutConversationRead.Page)?.value
            widgetLaunchFailed = launchedWidget == null
        }
    }

    suspend fun widgetThumbnail(resource: ScoutLibraryResource): ScoutSandboxWidget? {
        val endpoint = profile ?: return null
        val credentialGeneration = generation
        val revision = resource.widgetRevision ?: return null
        fun ownsResource() = active(endpoint, credentialGeneration) && !authError &&
            previewResource == null && pages[ScoutLibrarySource.Widgets]?.items?.any { it === resource } == true
        if (!ownsResource()) return null
        val result = withContext(Dispatchers.IO) { reads.widget(endpoint, resource, revision) }
        if (!ownsResource()) return null
        if (result.needsFreshConnection()) {
            clearContent()
            authError = true
        }
        return (result as? ScoutConversationRead.Page)?.value
    }

    fun dismissWidget() {
        launchedWidget = null
        if (widgetRevisions != null && previewLoading) {
            previewTicket = null
            previewLoading = false
        }
    }

    fun closePreview() {
        previewTicket = null
        previewResource = null
        previewText = null
        previewImage = null
        previewLoading = false
        widgetRevisions = null
        launchedWidget = null
        widgetLaunchFailed = false
    }
}

internal fun decodeScoutLibraryImage(bytes: ByteArray, maxEdge: Int = 2_048): Bitmap? {
    val options = BitmapFactory.Options().apply { inJustDecodeBounds = true }
    BitmapFactory.decodeByteArray(bytes, 0, bytes.size, options)
    if (options.outWidth <= 0 || options.outHeight <= 0) return null
    val mime = options.outMimeType
    val longest = maxOf(options.outWidth, options.outHeight).toLong()
    var scale = 1
    while ((longest + scale - 1) / scale > maxEdge) scale *= 2
    options.inJustDecodeBounds = false
    options.inSampleSize = scale
    val bitmap = BitmapFactory.decodeByteArray(bytes, 0, bytes.size, options) ?: return null
    if (mime == null || !ExifInterface.isSupportedMimeType(mime)) return bitmap
    val exif = try {
        ExifInterface(bytes.inputStream())
    } catch (_: IOException) {
        return bitmap
    }
    val rotation = exif.rotationDegrees
    val flipped = exif.isFlipped
    if (rotation == 0 && !flipped) return bitmap

    val transform = Matrix().apply {
        if (flipped) setScale(-1f, 1f)
        postRotate(rotation.toFloat())
    }
    val oriented = Bitmap.createBitmap(bitmap, 0, 0, bitmap.width, bitmap.height, transform, false)
    if (oriented !== bitmap) bitmap.recycle()
    return oriented
}

internal fun scoutTextPageEnd(text: String, start: Int): Int {
    val end = start + minOf(8_192, text.length - start)
    return if (end < text.length && text[end].isLowSurrogate()) end - 1 else end
}
