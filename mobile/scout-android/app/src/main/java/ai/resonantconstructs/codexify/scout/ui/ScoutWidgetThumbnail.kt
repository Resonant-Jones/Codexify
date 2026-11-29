package ai.resonantconstructs.codexify.scout.ui

import ai.resonantconstructs.codexify.scout.conversation.ScoutSandboxWidget
import ai.resonantconstructs.codexify.scout.design.scoutRadius
import android.graphics.Bitmap
import android.graphics.Canvas
import android.view.View
import android.webkit.WebView
import androidx.compose.foundation.Image
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.sync.Semaphore
import kotlinx.coroutines.sync.withPermit
import kotlinx.coroutines.withTimeoutOrNull
import kotlin.math.roundToInt

private class ThumbnailRender(val widget: ScoutSandboxWidget) {
    val result = CompletableDeferred<Bitmap?>()

    fun ready(view: WebView) {
        view.postVisualStateCallback(0, object : WebView.VisualStateCallback() {
            override fun onComplete(requestId: Long) {
                view.postOnAnimation { capture(view) }
            }
        })
    }

    private fun capture(view: WebView, remaining: Int = 3) {
        if (result.isCompleted || !view.isAttachedToWindow) return
        val bitmap = snapshot(view)
        if (bitmap != null && hasDetail(bitmap)) {
            result.complete(bitmap)
        } else {
            bitmap?.recycle()
            if (remaining > 1) view.postDelayed({ capture(view, remaining - 1) }, 150)
            else result.complete(null)
        }
    }

    private fun snapshot(view: WebView): Bitmap? {
        if (view.width <= 0 || view.height <= 0) return null
        val scale = minOf(1f, 512f / view.width, 384f / view.height)
        val width = (view.width * scale).roundToInt().coerceAtLeast(1)
        val height = (view.height * scale).roundToInt().coerceAtLeast(1)
        val bitmap = Bitmap.createBitmap(width, height, Bitmap.Config.ARGB_8888)
        val canvas = Canvas(bitmap)
        canvas.scale(scale, scale)
        return try {
            view.draw(canvas)
            bitmap
        } catch (_: RuntimeException) {
            bitmap.recycle()
            null
        }
    }

    private fun hasDetail(bitmap: Bitmap): Boolean {
        val first = bitmap.getPixel(0, 0)
        for (row in 0..11) {
            for (column in 0..11) {
                if (bitmap.getPixel(column * (bitmap.width - 1) / 11, row * (bitmap.height - 1) / 11) != first) {
                    return true
                }
            }
        }
        return false
    }
}

@Composable
internal fun ScoutWidgetThumbnail(visible: Boolean, slots: Semaphore, load: suspend () -> ScoutSandboxWidget?) {
    var image by remember { mutableStateOf<Bitmap?>(null) }
    var render by remember { mutableStateOf<ThumbnailRender?>(null) }
    LaunchedEffect(visible) {
        if (!visible || image != null) return@LaunchedEffect
        slots.withPermit {
            val task = ThumbnailRender(load() ?: return@withPermit)
            render = task
            try {
                image = withTimeoutOrNull(4_000) { task.result.await() }
            } finally {
                task.result.cancel()
                if (render === task) render = null
            }
        }
    }
    Surface(
        modifier = Modifier.fillMaxWidth().height(126.dp),
        color = MaterialTheme.colorScheme.surfaceVariant,
        shape = RoundedCornerShape(scoutRadius / 2),
    ) {
        val thumbnail = image
        val task = render
        if (thumbnail != null) {
            Image(thumbnail.asImageBitmap(), contentDescription = null,
                modifier = Modifier.fillMaxSize().testTag("widget-thumbnail"))
        } else if (task != null) {
            AndroidView(
                factory = { context ->
                    try {
                        widgetThumbnailWebView(context, task.widget, ready = task::ready) {
                            task.result.complete(null)
                        }
                    } catch (_: RuntimeException) {
                        task.result.complete(null)
                        View(context)
                    }
                },
                modifier = Modifier.fillMaxSize(),
                onReset = null,
                onRelease = { view ->
                    if (view is WebView) {
                        view.stopLoading()
                        view.destroy()
                    }
                },
            )
        }
    }
}
