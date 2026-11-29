package ai.resonantconstructs.codexify.scout.connection

import android.content.Context
import android.util.AtomicFile
import java.io.File
import java.io.FileNotFoundException
import java.io.IOException

internal fun androidScoutEndpointProfileStore(context: Context): ScoutEndpointProfileStore =
    ScoutEndpointProfileStore(ScoutAndroidProfileFile(
        File(context.applicationContext.noBackupFilesDir, "scout-endpoint.json"),
    ))

private class ScoutAndroidProfileFile(private val path: File) : ScoutProfileFile {
    private val file = AtomicFile(path)

    override fun read(): ByteArray? = try {
        // One byte over the codec limit identifies oversized records without an unbounded read.
        file.openRead().use { input ->
            val buffer = ByteArray(16_385)
            var offset = 0
            while (offset < buffer.size) {
                val count = input.read(buffer, offset, buffer.size - offset)
                if (count < 0) break
                offset += count
            }
            buffer.copyOf(offset)
        }
    } catch (error: FileNotFoundException) {
        if (listOf("", ".bak", ".new").any { File(path.path + it).exists() }) throw error
        null
    }

    override fun write(bytes: ByteArray) {
        val stream = file.startWrite()
        try {
            stream.write(bytes)
            stream.fd.sync()
        } catch (error: IOException) {
            file.failWrite(stream)
            throw error
        }
        file.finishWrite(stream)
    }
}
