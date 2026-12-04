package ai.resonantconstructs.codexify.scout.ui

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.media.AudioAttributes
import android.media.AudioFocusRequest
import android.media.AudioManager
import android.os.Build
import android.os.Handler
import android.os.Looper
import androidx.annotation.RequiresApi
import androidx.core.content.ContextCompat

/** One foreground widget's opt-in. Focus gain never enables sound. */
internal class ScoutWidgetAudioFocus private constructor(
    private val context: Context,
    private val interrupted: () -> Unit,
) {
    private var releaseFocus: (() -> Unit)? = null
    private var registered = false
    private val listener = AudioManager.OnAudioFocusChangeListener { change ->
        if (change < 0 && releaseFocus != null) interrupted()
    }
    private val routeReceiver = object : BroadcastReceiver() {
        override fun onReceive(context: Context, intent: Intent) {
            if (intent.action == AudioManager.ACTION_AUDIO_BECOMING_NOISY && releaseFocus != null) interrupted()
        }
    }

    private fun request(): Boolean {
        val manager = context.getSystemService(AudioManager::class.java) ?: return false
        return try {
            releaseFocus = if (Build.VERSION.SDK_INT >= 26) Api26.request(manager, listener)
                else requestLegacy(manager, listener)
            if (releaseFocus == null) return false
            ContextCompat.registerReceiver(context, routeReceiver, IntentFilter(AudioManager.ACTION_AUDIO_BECOMING_NOISY),
                ContextCompat.RECEIVER_NOT_EXPORTED)
            registered = true
            true
        } catch (_: RuntimeException) {
            close()
            false
        }
    }

    fun close() {
        val release = releaseFocus ?: return
        releaseFocus = null
        try {
            if (registered) context.unregisterReceiver(routeReceiver)
        } finally {
            registered = false
            release()
        }
    }

    companion object {
        @Suppress("DEPRECATION")
        private fun requestLegacy(manager: AudioManager, listener: AudioManager.OnAudioFocusChangeListener): (() -> Unit)? {
            val result = manager.requestAudioFocus(listener, AudioManager.STREAM_MUSIC, AudioManager.AUDIOFOCUS_GAIN)
            return if (result == AudioManager.AUDIOFOCUS_REQUEST_GRANTED) {
                { manager.abandonAudioFocus(listener) }
            } else null
        }

        fun acquire(context: Context, interrupted: () -> Unit): ScoutWidgetAudioFocus? =
            ScoutWidgetAudioFocus(context.applicationContext, interrupted).takeIf { it.request() }
    }

    @RequiresApi(26)
    private object Api26 {
        fun request(manager: AudioManager, listener: AudioManager.OnAudioFocusChangeListener): (() -> Unit)? {
            val attributes = AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_MEDIA)
                .setContentType(AudioAttributes.CONTENT_TYPE_MUSIC).build()
            val request = AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN)
                .setAudioAttributes(attributes)
                .setWillPauseWhenDucked(true)
                .setOnAudioFocusChangeListener(listener, Handler(Looper.getMainLooper()))
                .build()
            return if (manager.requestAudioFocus(request) == AudioManager.AUDIOFOCUS_REQUEST_GRANTED) {
                { manager.abandonAudioFocusRequest(request) }
            } else null
        }
    }
}
