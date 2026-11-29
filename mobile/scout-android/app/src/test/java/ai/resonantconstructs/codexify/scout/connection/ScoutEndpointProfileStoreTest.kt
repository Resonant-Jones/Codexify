package ai.resonantconstructs.codexify.scout.connection

import java.io.IOException
import java.util.UUID
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import org.junit.Assert.*
import org.junit.Test

class ScoutEndpointProfileStoreTest {
    private class Fixture : ScoutProfileFile {
        var record: ByteArray? = null
        var fail = false
        override fun read() = record
        override fun write(bytes: ByteArray) {
            if (fail) throw IOException()
            record = bytes
        }
    }

    private val file = Fixture()
    private val store = ScoutEndpointProfileStore(file)
    private val profile = ScoutEndpointProfile(UUID(0, 9), "  Vault  ", "https://Home.Example:443/scout/",
        ScoutTransport.tailscale, ScoutAuthMode.remoteSession)

    @Test fun emptyStoreAndCanonicalRoundTrip() {
        assertSame(ScoutProfileLoad.Absent, store.load())
        assertEquals(ScoutProfileSave.Saved, store.save(profile))
        assertEquals(ScoutProfileLoad.Loaded(profile.copy(name = "Vault", baseURL = "https://home.example/scout/")),
            ScoutEndpointProfileStore(file).load())
        val json = Json.parseToJsonElement(file.record!!.decodeToString()) as JsonObject
        assertEquals(setOf("version", "id", "name", "baseURL", "transport", "authenticationMode"), json.keys)
    }

    @Test fun malformedVersionOrModeNeverBecomesLocalMode() {
        store.save(profile)
        val valid = file.record!!.decodeToString()
        for (record in listOf(valid.replace("remoteSession", "fallback"), valid.replace("\"remoteSession\"", "null"),
            valid.replace(",\"authenticationMode\":\"remoteSession\"", ""), valid.replace("\"version\":1", "\"version\":2"),
            valid.replace("https://", "http://"), "{}", valid + "[]", "x".repeat(16_385))) {
            file.record = record.encodeToByteArray()
            assertSame(ScoutProfileLoad.Unreadable, store.load())
            assertArrayEquals(record.encodeToByteArray(), file.record)
        }
    }

    @Test fun failedOrInvalidWritePreservesPreviousRecord() {
        store.save(profile)
        val original = file.record!!.copyOf()
        assertEquals(ScoutProfileSave.InvalidProfile, store.save(profile.copy(baseURL = "https://user@home.example")))
        assertEquals(ScoutProfileSave.InvalidProfile, store.save(profile.copy(name = " ")))
        file.fail = true
        assertEquals(ScoutProfileSave.Unavailable, store.save(profile.copy(name = "Replacement")))
        assertArrayEquals(original, file.record)
    }
}
