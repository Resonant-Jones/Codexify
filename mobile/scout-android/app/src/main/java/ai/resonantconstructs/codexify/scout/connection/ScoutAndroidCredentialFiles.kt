package ai.resonantconstructs.codexify.scout.connection

import android.app.KeyguardManager
import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.AtomicFile
import java.io.File
import java.io.FileNotFoundException
import java.io.IOException
import java.security.KeyStore
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey

fun androidScoutCredentialVault(context: Context): ScoutCredentialVault =
    ScoutCredentialVault(ScoutAndroidCredentialFiles(context.applicationContext.createCredentialProtectedStorageContextCompat()))

// The API 23 application context already uses credential-protected storage.
private fun Context.createCredentialProtectedStorageContextCompat(): Context {
    if (android.os.Build.VERSION.SDK_INT >= 24 && isDeviceProtectedStorage) {
        // Android provides a device-protected factory only. Reject a context pointed there.
        throw ScoutCredentialException(ScoutCredentialException.Reason.Unavailable)
    }
    return this
}

private class ScoutAndroidCredentialFiles(private val context: Context) : ScoutCredentialFiles {
    private fun file(name: String): AtomicFile {
        requireUnlocked()
        return AtomicFile(File(context.noBackupFilesDir, "scout-credentials/$name"))
    }

    override fun read(name: String): ByteArray? {
        val record = file(name)
        return try {
            record.openRead().use { input ->
                // Three writeUTF fields cannot exceed this bound, including GCM overhead.
                if (input.channel.size() > 200_000L) throw IOException()
                input.readBytes()
            }
        } catch (e: FileNotFoundException) {
            if (exists(record)) throw e else null
        }
    }

    override fun write(name: String, ciphertext: ByteArray) {
        val record = file(name)
        val stream = record.startWrite()
        try {
            stream.write(ciphertext)
            stream.fd.sync()
        } catch (e: IOException) {
            record.failWrite(stream)
            throw e
        }
        record.finishWrite(stream)
        if (read(name)?.contentEquals(ciphertext) != true) throw IOException()
    }

    override fun remove(name: String) {
        val record = file(name)
        record.delete()
        if (exists(record)) throw IOException()
    }

    override fun key(create: Boolean): SecretKey {
        requireUnlocked()
        val store = KeyStore.getInstance(PROVIDER).apply { load(null) }
        val current = store.getKey(ALIAS, null)
        if (current is SecretKey) return current
        if (!create || current != null) throw ScoutCredentialException(ScoutCredentialException.Reason.Unavailable)

        return KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, PROVIDER).run {
            init(KeyGenParameterSpec.Builder(ALIAS, KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setRandomizedEncryptionRequired(true)
                .setKeySize(256)
                .build())
            generateKey()
        }
    }

    private fun requireUnlocked() {
        val keyguard = context.getSystemService(KeyguardManager::class.java)
            ?: throw ScoutCredentialException(ScoutCredentialException.Reason.Unavailable)
        if (keyguard.isDeviceLocked) throw ScoutCredentialException(ScoutCredentialException.Reason.Locked)
    }

    private fun exists(record: AtomicFile): Boolean = listOf("", ".bak", ".new").any {
        File(record.baseFile.path + it).exists()
    }

    private companion object {
        const val PROVIDER = "AndroidKeyStore"
        const val ALIAS = "scout-credential-vault-v1"
    }
}
