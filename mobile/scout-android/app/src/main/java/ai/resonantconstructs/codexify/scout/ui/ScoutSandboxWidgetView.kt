package ai.resonantconstructs.codexify.scout.ui

import ai.resonantconstructs.codexify.scout.R
import ai.resonantconstructs.codexify.scout.conversation.ScoutSandboxWidget
import ai.resonantconstructs.codexify.scout.design.scoutRadius
import ai.resonantconstructs.codexify.scout.design.scoutSpacing
import android.annotation.SuppressLint
import android.content.Context
import android.os.Build
import android.view.MotionEvent
import android.view.View
import android.view.ViewGroup
import android.webkit.PermissionRequest
import android.webkit.RenderProcessGoneDetail
import android.webkit.WebChromeClient
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.FrameLayout
import androidx.annotation.RequiresApi
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LifecycleEventEffect
import androidx.webkit.WebViewCompat
import androidx.webkit.WebViewFeature

@Composable
internal fun ScoutSandboxWidgetView(widget: ScoutSandboxWidget) {
    val title = widget.title.ifBlank { stringResource(R.string.widget_title) }
    var open by remember(widget) { mutableStateOf(false) }
    if (open) WidgetPlayback(widget, title, inline = true) { open = false }
    else TextButton(onClick = { open = true }) { Text(stringResource(R.string.widget_open, title)) }
}

@Composable
internal fun ScoutSandboxWidgetDialog(widget: ScoutSandboxWidget, title: String, dismiss: () -> Unit) {
    WidgetPlayback(widget, title, inline = false, dismiss = dismiss)
}

@Composable
private fun WidgetPlayback(widget: ScoutSandboxWidget, title: String, inline: Boolean, dismiss: () -> Unit) {
    val interactive = remember { WebViewFeature.isFeatureSupported(WebViewFeature.MUTE_AUDIO) }
    val context = LocalContext.current
    val playback = remember(widget, title, context, interactive) {
        ScoutWidgetPlayback(context, widget.document(title, interactive).encodeToByteArray(), title, interactive)
    }
    var focused by remember(playback) { mutableStateOf(!inline) }
    DisposableEffect(playback) { onDispose { playback.close() } }
    fun close() {
        playback.close()
        dismiss()
    }
    LifecycleEventEffect(Lifecycle.Event.ON_PAUSE) { playback.mute() }
    LifecycleEventEffect(Lifecycle.Event.ON_STOP) { close() }

    if (inline) {
        var inlineHeight by remember(playback) { mutableIntStateOf(0) }
        if (focused) {
            val height = if (inlineHeight > 0) with(LocalDensity.current) { inlineHeight.toDp() } else widget.height.dp
            Spacer(Modifier.height(height))
        } else {
            Surface(Modifier.fillMaxWidth().onSizeChanged { inlineHeight = it.height }, shape = RoundedCornerShape(scoutRadius)) {
                Column(Modifier.padding(scoutSpacing), verticalArrangement = Arrangement.spacedBy(scoutSpacing / 2)) {
                    WidgetControls(title, playback, R.string.inspector_close, ::close,
                        R.string.widget_focus) { focused = true }
                    WidgetViewport(playback, Modifier.height(widget.height.dp))
                }
            }
        }
    }
    if (!focused) return

    var expanded by remember(playback) { mutableStateOf(false) }
    fun dismissFocus() {
        if (inline) focused = false else close()
    }
    Dialog(
        onDismissRequest = ::dismissFocus,
        properties = DialogProperties(usePlatformDefaultWidth = false, decorFitsSystemWindows = false),
    ) {
        Box(Modifier.fillMaxSize().safeDrawingPadding().padding(scoutSpacing), contentAlignment = Alignment.Center) {
            val width = if (expanded) Dp.Unspecified else 600.dp
            val height = if (expanded) Modifier.fillMaxHeight() else Modifier
            Surface(Modifier.widthIn(max = width).fillMaxWidth().then(height), shape = RoundedCornerShape(scoutRadius)) {
                Column(Modifier.padding(scoutSpacing), verticalArrangement = Arrangement.spacedBy(scoutSpacing / 2)) {
                    WidgetControls(title, playback, if (inline) R.string.widget_return else R.string.inspector_close,
                        ::dismissFocus, if (expanded) R.string.widget_fit else R.string.widget_expand) { expanded = !expanded }
                    WidgetViewport(playback, Modifier.weight(1f, fill = expanded).height(widget.height.dp))
                }
            }
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun WidgetControls(title: String, playback: ScoutWidgetPlayback, closeLabel: Int, close: () -> Unit,
    sizeLabel: Int, resize: () -> Unit) {
    Text(title, style = MaterialTheme.typography.titleLarge, maxLines = 2,
        overflow = TextOverflow.Ellipsis, modifier = Modifier.semantics { heading() })
    FlowRow {
        TextButton(onClick = close) { Text(stringResource(closeLabel)) }
        TextButton(enabled = !playback.failed, onClick = resize) { Text(stringResource(sizeLabel)) }
        if (playback.interactive && !playback.failed) {
            TextButton(enabled = playback.view != null, onClick = playback::toggleAudio) {
                Text(stringResource(if (playback.sound) R.string.widget_sound_mute else R.string.widget_sound_enable))
            }
        }
    }
}

@Composable
private fun WidgetViewport(playback: ScoutWidgetPlayback, modifier: Modifier) {
    if (playback.failed) {
        Text(stringResource(R.string.widget_preview_unavailable))
        return
    }
    if (!playback.interactive) Text(stringResource(R.string.widget_update_webview))
    if (playback.audioUnavailable) Text(stringResource(R.string.widget_sound_unavailable))
    key(playback) {
        AndroidView(
            factory = { context -> FrameLayout(context).also(playback::attach) },
            modifier = modifier.fillMaxWidth(),
            onReset = null,
            onRelease = playback::detach,
        )
    }
}

/** The playback owns the WebView. Only one presentation slot can contain it. */
private class ScoutWidgetPlayback(
    private val context: Context,
    private val document: ByteArray,
    private val title: String,
    val interactive: Boolean,
) {
    var view by mutableStateOf<WebView?>(null)
        private set
    var failed by mutableStateOf(false)
        private set
    var audioUnavailable by mutableStateOf(false)
        private set
    private var audioFocus by mutableStateOf<ScoutWidgetAudioFocus?>(null)
    val sound get() = audioFocus != null
    private var closed = false

    fun attach(slot: FrameLayout) {
        if (closed || failed) return
        val renderer = view ?: try {
            widgetWebView(context, document, title, interactive, failed = ::fail).also { view = it }
        } catch (_: RuntimeException) {
            fail()
            return
        }
        if (renderer.parent === slot) return
        (renderer.parent as? ViewGroup)?.removeView(renderer)
        slot.addView(renderer)
    }

    fun detach(slot: FrameLayout) {
        val renderer = view ?: return
        if (renderer.parent === slot) slot.removeView(renderer)
    }

    fun toggleAudio() {
        val renderer = view ?: return
        if (sound) {
            mute()
            return
        }
        audioFocus = ScoutWidgetAudioFocus.acquire(context, ::mute)
        audioUnavailable = audioFocus == null
        if (sound) setMuted(renderer, false)
    }

    fun mute() {
        if (sound) view?.let { setMuted(it, true) }
        releaseAudio()
    }

    fun close() {
        if (closed) return
        mute()
        closed = true
        disposeRenderer()
    }

    private fun setMuted(renderer: WebView, muted: Boolean) {
        try {
            WebViewCompat.setAudioMuted(renderer, muted)
        } catch (_: RuntimeException) {
            fail()
        }
    }

    private fun fail() {
        failed = true
        disposeRenderer()
    }

    private fun disposeRenderer() {
        val renderer = view
        view = null
        renderer?.let {
            (it.parent as? ViewGroup)?.removeView(it)
            it.stopLoading()
            it.destroy()
        }
        releaseAudio()
    }

    private fun releaseAudio() {
        val previous = audioFocus
        audioFocus = null
        previous?.close()
    }
}

@SuppressLint("SetJavaScriptEnabled")
private fun widgetWebView(
    context: Context,
    document: ByteArray,
    title: String,
    interactive: Boolean,
    finished: ((WebView) -> Unit)? = null,
    failed: () -> Unit,
): WebView {
    require(finished == null || !interactive)
    val view = if (finished == null) WebView(context) else object : WebView(context) {
        override fun onTouchEvent(event: MotionEvent): Boolean = false
    }.apply {
        importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS
        isFocusable = false
    }
    return view.apply {
        // Chromium collapses the page viewport height for a wrap-content WebView.
        layoutParams = ViewGroup.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT)
        contentDescription = title
        settings.apply {
            javaScriptEnabled = interactive
            mediaPlaybackRequiresUserGesture = true
            blockNetworkLoads = true
            allowContentAccess = false
            allowFileAccess = false
            domStorageEnabled = false
            cacheMode = WebSettings.LOAD_NO_CACHE
            mixedContentMode = WebSettings.MIXED_CONTENT_NEVER_ALLOW
            javaScriptCanOpenWindowsAutomatically = false
            setSupportMultipleWindows(false)
            setGeolocationEnabled(false)
        }
        webChromeClient = object : WebChromeClient() {
            override fun onPermissionRequest(request: PermissionRequest) = request.deny()
        }
        webViewClient = if (Build.VERSION.SDK_INT >= 26) WidgetRendererClient(document, finished, failed)
            else WidgetClient(document, finished, failed)
        try {
            if (interactive) WebViewCompat.setAudioMuted(this, true)
            loadUrl(ScoutSandboxWidget.pageUrl)
        } catch (error: RuntimeException) {
            destroy()
            throw error
        }
    }
}

internal fun widgetThumbnailWebView(
    context: Context,
    widget: ScoutSandboxWidget,
    ready: (WebView) -> Unit,
    failed: () -> Unit,
): WebView = widgetWebView(context, widget.thumbnailDocument().encodeToByteArray(), widget.title,
    interactive = false, finished = ready, failed = failed)

private open class WidgetClient(
    private val document: ByteArray,
    private val finished: ((WebView) -> Unit)?,
    private val failed: () -> Unit,
) : WebViewClient() {
    override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean = true

    @Suppress("OVERRIDE_DEPRECATION")
    override fun shouldOverrideUrlLoading(view: WebView, url: String): Boolean = true

    override fun shouldInterceptRequest(view: WebView, request: WebResourceRequest): WebResourceResponse {
        if (!ScoutSandboxWidget.permitsDocument(request.method, request.url.toString(), request.isForMainFrame)) {
            return WebResourceResponse("text/plain", "UTF-8", 403, "Forbidden", emptyMap(), byteArrayOf().inputStream())
        }
        val headers = mutableMapOf("Cache-Control" to "no-store", "X-Content-Type-Options" to "nosniff")
        if (finished != null) headers["Content-Security-Policy"] = "sandbox"
        return WebResourceResponse("text/html", "UTF-8", 200, "OK", headers, document.inputStream())
    }

    override fun onReceivedError(view: WebView, request: WebResourceRequest, error: WebResourceError) {
        if (request.isForMainFrame) failed()
    }

    override fun onPageFinished(view: WebView, url: String) {
        if (url == ScoutSandboxWidget.pageUrl) finished?.invoke(view)
    }
}

@RequiresApi(26)
private class WidgetRendererClient(
    document: ByteArray,
    finished: ((WebView) -> Unit)?,
    private val failed: () -> Unit,
) : WidgetClient(document, finished, failed) {
    override fun onRenderProcessGone(view: WebView, detail: RenderProcessGoneDetail): Boolean {
        failed()
        return true
    }
}
