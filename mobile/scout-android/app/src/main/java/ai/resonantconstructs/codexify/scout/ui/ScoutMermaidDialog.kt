package ai.resonantconstructs.codexify.scout.ui

import android.annotation.SuppressLint
import android.content.Context
import android.os.Build
import android.webkit.RenderProcessGoneDetail
import android.webkit.WebChromeClient
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import ai.resonantconstructs.codexify.scout.R
import ai.resonantconstructs.codexify.scout.conversation.ScoutMermaidDocument
import ai.resonantconstructs.codexify.scout.conversation.ScoutMermaidResource
import androidx.annotation.RequiresApi
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import java.io.IOException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.withContext

private enum class ScoutDiagramPhase { Loading, Ready, Failed }

@Composable
internal fun ScoutMermaidDialog(source: String, onDismiss: () -> Unit) {
    val context = LocalContext.current.applicationContext
    var showSource by remember { mutableStateOf(false) }
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(stringResource(R.string.diagram_title)) },
        text = {
            if (showSource) SelectionContainer(Modifier.heightIn(max = 460.dp).verticalScroll(rememberScrollState())) {
                Text(source, fontFamily = FontFamily.Monospace)
            } else {
                val phase = remember { mutableStateOf(ScoutDiagramPhase.Loading) }
                var engine by remember(context) { mutableStateOf<ByteArray?>(null) }
                LaunchedEffect(context) {
                    engine = withContext(Dispatchers.IO) {
                        try {
                            context.assets.open("ScoutMermaid.zlib").use(ScoutMermaidDocument::inflateVerified)
                        } catch (_: IOException) {
                            null
                        }
                    }
                    if (engine == null) phase.value = ScoutDiagramPhase.Failed
                }
                LaunchedEffect(phase.value) {
                    if (phase.value == ScoutDiagramPhase.Loading) {
                        delay(15_000)
                        phase.value = ScoutDiagramPhase.Failed
                    }
                }
                Column {
                    if (phase.value == ScoutDiagramPhase.Loading) LinearProgressIndicator(Modifier.fillMaxWidth())
                    if (phase.value == ScoutDiagramPhase.Failed) {
                        Text(stringResource(R.string.diagram_unavailable))
                    } else engine?.let { bytes ->
                        val label = stringResource(R.string.diagram_title)
                        AndroidView(
                            factory = { createPreview(it, bytes, source, label) { phase.value = it } },
                            modifier = Modifier.fillMaxWidth().height(360.dp),
                            onReset = null,
                            onRelease = { it.stopLoading(); it.destroy() },
                        )
                    }
                }
            }
        },
        confirmButton = { TextButton(onClick = onDismiss) { Text(stringResource(R.string.inspector_close)) } },
        dismissButton = {
            TextButton(onClick = { showSource = !showSource }) {
                Text(stringResource(if (showSource) R.string.diagram_show else R.string.diagram_source))
            }
        },
    )
}

@SuppressLint("SetJavaScriptEnabled")
private fun createPreview(context: Context, engine: ByteArray, source: String, label: String,
    report: (ScoutDiagramPhase) -> Unit): WebView {
    val document = ScoutMermaidDocument.html(source).encodeToByteArray()
    val render = ScoutMermaidDocument.renderer.encodeToByteArray()
    val failed = { report(ScoutDiagramPhase.Failed) }
    return WebView(context).apply {
        contentDescription = label
        settings.apply {
            javaScriptEnabled = true
            javaScriptCanOpenWindowsAutomatically = false
            setSupportMultipleWindows(false)
            allowContentAccess = false
            allowFileAccess = false
            domStorageEnabled = false
            blockNetworkLoads = true
            cacheMode = WebSettings.LOAD_NO_CACHE
            mixedContentMode = WebSettings.MIXED_CONTENT_NEVER_ALLOW
            builtInZoomControls = true
            displayZoomControls = false
        }
        webViewClient = if (Build.VERSION.SDK_INT >= 26) RendererAwareClient(document, engine, render, failed)
            else PreviewClient(document, engine, render, failed)
        webChromeClient = object : WebChromeClient() {
            override fun onReceivedTitle(view: WebView, title: String?) {
                if (view.url != ScoutMermaidDocument.pageURL) return
                when (title) {
                    "scout-ready" -> report(ScoutDiagramPhase.Ready)
                    "scout-failed" -> failed()
                }
            }
        }
        loadUrl(ScoutMermaidDocument.pageURL)
    }
}

private open class PreviewClient(private val document: ByteArray, private val engine: ByteArray,
    private val render: ByteArray, private val failed: () -> Unit) : WebViewClient() {
    override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean = true

    @Suppress("OVERRIDE_DEPRECATION")
    override fun shouldOverrideUrlLoading(view: WebView, url: String): Boolean = true

    override fun shouldInterceptRequest(view: WebView, request: WebResourceRequest): WebResourceResponse {
        val resource = ScoutMermaidDocument.resource(request.method, request.url.toString())
            ?: return WebResourceResponse("text/plain", "UTF-8", 403, "Forbidden", emptyMap(), byteArrayOf().inputStream())
        val body = when (resource) {
            ScoutMermaidResource.Document -> document
            ScoutMermaidResource.Engine -> engine
            ScoutMermaidResource.Renderer -> render
        }
        return WebResourceResponse(resource.mime, "UTF-8", 200, "OK",
            mapOf("Cache-Control" to "no-store", "X-Content-Type-Options" to "nosniff"), body.inputStream())
    }

    override fun onReceivedError(view: WebView, request: WebResourceRequest, error: WebResourceError) {
        if (request.isForMainFrame) failed()
    }
}

@RequiresApi(26)
private class RendererAwareClient(document: ByteArray, engine: ByteArray, render: ByteArray,
    private val failed: () -> Unit) : PreviewClient(document, engine, render, failed) {
    override fun onRenderProcessGone(view: WebView, detail: RenderProcessGoneDetail): Boolean {
        failed()
        return true
    }
}
