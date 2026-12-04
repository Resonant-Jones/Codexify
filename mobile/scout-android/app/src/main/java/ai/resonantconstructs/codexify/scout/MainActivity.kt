package ai.resonantconstructs.codexify.scout

import android.content.Intent
import android.graphics.Color
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.viewModels
import ai.resonantconstructs.codexify.scout.connection.ScoutConnectionSettings
import ai.resonantconstructs.codexify.scout.connection.ScoutHostedAuthProtocol
import ai.resonantconstructs.codexify.scout.connection.androidScoutCredentialVault
import ai.resonantconstructs.codexify.scout.conversation.ScoutConversationBrowser
import ai.resonantconstructs.codexify.scout.conversation.ScoutThreadShortcut
import ai.resonantconstructs.codexify.scout.conversation.ScoutThreadShortcuts
import androidx.activity.SystemBarStyle
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import ai.resonantconstructs.codexify.scout.design.ScoutAppearance
import ai.resonantconstructs.codexify.scout.design.ScoutTokenTheme
import ai.resonantconstructs.codexify.scout.ui.ScoutConnectionRoot
import ai.resonantconstructs.codexify.scout.ui.ScoutThreadShortcutDialog
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import ai.resonantconstructs.codexify.scout.library.ScoutLibraryModel

class MainActivity : ComponentActivity() {
    private val settings: ScoutConnectionSettings by viewModels()

    private val conversations: ScoutConversationBrowser by viewModels()

    private val library: ScoutLibraryModel by viewModels()

    private val appearance by lazy { ScoutAppearance(applicationContext) }
    private val shortcutClient by lazy { ScoutThreadShortcuts(androidScoutCredentialVault(applicationContext)) }
    private var shortcut by mutableStateOf<ScoutThreadShortcut?>(null)

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val systemBars = SystemBarStyle.auto(Color.TRANSPARENT, Color.TRANSPARENT)
        enableEdgeToEdge(statusBarStyle = systemBars, navigationBarStyle = systemBars)
        setContent {
            ScoutTokenTheme(appearance.accent) {
                ScoutConnectionRoot(settings, conversations, library, appearance)
                shortcut?.let { action ->
                    key(action) {
                        ScoutThreadShortcutDialog(action, shortcutClient, settings.state.saved, settings.state.credentialGeneration,
                            settings.state.busy || conversations.state.turnsWorking) { shortcut = null }
                    }
                }
            }
        }
        acceptIntent(intent)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        acceptIntent(intent)
    }

    private fun acceptIntent(incoming: Intent?) {
        if (incoming == null) return
        if (incoming.action != Intent.ACTION_VIEW) {
            val action = ScoutThreadShortcut.parse(incoming.action) ?: return
            if (incoming.data == null && shortcut == null) shortcut = action
            incoming.action = null
            return
        }
        val callback = incoming.data ?: return
        incoming.data = null
        if (callback.scheme == ScoutHostedAuthProtocol.CALLBACK_SCHEME &&
            callback.host == ScoutHostedAuthProtocol.CALLBACK_HOST) {
            settings.hostedCallback(callback.toString())
        }
    }
    override fun onStart() {
        super.onStart()
        conversations.setForeground(true)
    }

    override fun onStop() {
        conversations.setForeground(false)
        super.onStop()
    }

}
