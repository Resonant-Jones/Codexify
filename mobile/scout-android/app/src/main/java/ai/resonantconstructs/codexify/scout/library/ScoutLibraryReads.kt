package ai.resonantconstructs.codexify.scout.library

import ai.resonantconstructs.codexify.scout.connection.*
import ai.resonantconstructs.codexify.scout.conversation.ScoutConversationRead
import ai.resonantconstructs.codexify.scout.conversation.ScoutSandboxWidget
import java.net.URI
import java.net.URISyntaxException
import kotlinx.serialization.json.*

internal enum class ScoutLibrarySource(val key: String, val path: String) {
    UploadedImages("images", "/api/media/images"),
    GeneratedImages("images", "/api/media/images"),
    Documents("documents", "/api/media/document-artifacts"),
    Widgets("widgets", "/api/saved-widgets"),
}

internal class ScoutLibraryResource(
    val source: ScoutLibrarySource, val sourceID: String, val family: String, val title: String?,
    val origin: String?, val srcURL: String?, val createdAt: String?,
    val widgetRevision: Long? = null,
) {
    val id get() = "$family:$sourceID"
    val image get() = source == ScoutLibrarySource.UploadedImages || source == ScoutLibrarySource.GeneratedImages
}
internal class ScoutLibraryPage(val items: List<ScoutLibraryResource>, val next: Long?, val incomplete: Boolean)

internal sealed interface ScoutLibraryPreview {
    class Text(val value: String) : ScoutLibraryPreview
    class Image(val bytes: ByteArray) : ScoutLibraryPreview
    class WidgetRevisions(val revisions: List<Long>) : ScoutLibraryPreview
    object Unavailable : ScoutLibraryPreview
}

internal class ScoutLibraryReads(vault: ScoutCredentialVault, transport: ScoutHttpsReads = ScoutHttpsReads()) {
    private val reads = ScoutGuardianScopedReads(vault, transport)

    fun page(profile: ScoutEndpointProfile, source: ScoutLibrarySource, offset: Long = 0): ScoutConversationRead<ScoutLibraryPage> {
        if (source == ScoutLibrarySource.Widgets && profile.authenticationMode != ScoutAuthMode.remoteSession) {
            return ScoutConversationRead.InvalidRequest
        }
        if (offset !in 0..(Long.MAX_VALUE - 100)) return ScoutConversationRead.InvalidRequest
        val generated = if (source == ScoutLibrarySource.GeneratedImages) "&tag=generated" else ""
        val target = target(profile, "${source.path}?limit=100&offset=$offset$generated")
            ?: return ScoutConversationRead.Rejected(ScoutAuthFailure.InvalidEndpoint)
        return decode(reads.asset(profile, target, 4L * MIB)) { bytes -> projectLibraryPage(bytes, source, offset) }
    }

    fun preview(profile: ScoutEndpointProfile, resource: ScoutLibraryResource): ScoutConversationRead<ScoutLibraryPreview> {
        if (resource.image) {
            val url = scoutMediaURL(profile, resource.srcURL ?: return ScoutConversationRead.InvalidRequest)
                ?: return ScoutConversationRead.Rejected(ScoutAuthFailure.WrongOrigin)
            return decode(reads.asset(profile, url, 24L * MIB)) { ScoutLibraryPreview.Image(it) }
        }
        if (resource.source == ScoutLibrarySource.Widgets) {
            val path = widgetPath(resource) ?: return ScoutConversationRead.InvalidRequest
            return readWidget(profile, "$path/revisions", 4L * MIB) { body ->
                require(body.text("widget_id") == resource.sourceID)
                val entries = body["revisions"] as? JsonArray ?: throw IllegalArgumentException()
                val versions = entries.map { (it as? JsonObject)?.integer("revision")?.takeIf { version -> version > 0 }
                    ?: throw IllegalArgumentException() }
                require(versions.isNotEmpty() && versions.toSet().size == versions.size)
                ScoutLibraryPreview.WidgetRevisions(versions.sortedDescending())
            }
        }
        val path = scoutDocumentPath(resource) ?: return ScoutConversationRead.InvalidRequest
        val url = target(profile, path) ?: return ScoutConversationRead.Rejected(ScoutAuthFailure.InvalidEndpoint)
        return decode(reads.asset(profile, url, 16L * MIB)) { bytes ->
            val body = libraryObject(bytes)
            require(body.resourceID() == resource.sourceID)
            require(body.text("artifact_type") == resource.family.removeSuffix("_document"))
            val text = body.text("content") ?: body.text("parsed_text")
            if (text == null) ScoutLibraryPreview.Unavailable else ScoutLibraryPreview.Text(text)
        }
    }

    fun widget(profile: ScoutEndpointProfile, resource: ScoutLibraryResource, revision: Long): ScoutConversationRead<ScoutSandboxWidget> {
        val path = widgetPath(resource) ?: return ScoutConversationRead.InvalidRequest
        if (revision <= 0) return ScoutConversationRead.InvalidRequest
        return readWidget(profile, "$path/revisions/$revision", 2L * MIB) { body ->
            require(body.text("widget_id") == resource.sourceID && body.integer("revision") == revision)
            val artifact = body["artifact_snapshot"] as? JsonObject ?: throw IllegalArgumentException()
            require(artifact.text("kind") == "sandbox" && artifact.integer("version") == 1L)
            require("layout" !in artifact || artifact.text("layout") in listOf("compact", "wide"))
            ScoutSandboxWidget.fromEnvelope(artifact) ?: throw IllegalArgumentException()
        }
    }

    private fun widgetPath(resource: ScoutLibraryResource): String? =
        resource.sourceID.takeIf { resource.source == ScoutLibrarySource.Widgets && it.isSavedWidgetID() }
            ?.let { "${ScoutLibrarySource.Widgets.path}/$it" }

    private fun <T> readWidget(profile: ScoutEndpointProfile, path: String, maxBytes: Long,
        project: (JsonObject) -> T): ScoutConversationRead<T> {
        if (profile.authenticationMode != ScoutAuthMode.remoteSession) return ScoutConversationRead.InvalidRequest
        val url = target(profile, path) ?: return ScoutConversationRead.Rejected(ScoutAuthFailure.InvalidEndpoint)
        return decode(reads.asset(profile, url, maxBytes)) { project(libraryObject(it)) }
    }

    private fun target(profile: ScoutEndpointProfile, path: String): String? {
        val endpoint = ScoutEndpointIdentity.from(profile) ?: return null
        return endpoint.scope.origin + endpoint.basePath.removeSuffix("/") + path
    }

    private fun <T> decode(read: ScoutScopedRead, project: (ByteArray) -> T): ScoutConversationRead<T> = when (read) {
        is ScoutScopedRead.CustodyFailure -> ScoutConversationRead.CustodyFailure(read.reason)
        ScoutScopedRead.CredentialsChanged -> ScoutConversationRead.CredentialsChanged
        is ScoutScopedRead.Completed -> when (val result = read.result) {
            is ScoutReadResult.Rejected -> ScoutConversationRead.Rejected(result.reason)
            is ScoutReadResult.Response -> if (result.status !in 200..299) ScoutConversationRead.HttpFailure(result.status)
                else try {
                    ScoutConversationRead.Page(project(result.body))
                } catch (_: IllegalArgumentException) {
                    ScoutConversationRead.InvalidResponse
                } catch (_: java.nio.charset.CharacterCodingException) {
                    ScoutConversationRead.InvalidResponse
                }
            ScoutReadResult.BodyTooLarge -> ScoutConversationRead.InvalidResponse
            ScoutReadResult.Unavailable -> ScoutConversationRead.Unavailable
        }
    }
}

private const val MIB = 1024 * 1024

internal fun projectLibraryPage(bytes: ByteArray, source: ScoutLibrarySource, offset: Long): ScoutLibraryPage {
    require(offset in 0..(Long.MAX_VALUE - 100))
    val body = libraryObject(bytes)
    val rows = body[source.key] as? JsonArray ?: throw IllegalArgumentException()
    require(rows.size <= 100 && body.integer("count") == rows.size.toLong())
    val rawNext = body["next_offset"]
    val next = if (rawNext == null || rawNext == JsonNull) null else body.integer("next_offset").also {
        require(rows.isNotEmpty() && it == offset + rows.size)
    }
    val resources = rows.mapNotNull { row ->
        val item = row as? JsonObject ?: return@mapNotNull null
        if (source == ScoutLibrarySource.Widgets) {
            val widgetID = item.text("widget_id")?.takeIf(String::isSavedWidgetID) ?: return@mapNotNull null
            val name = item.text("name") ?: return@mapNotNull null
            val revision = item.integer("current_revision")?.takeIf { it > 0 } ?: return@mapNotNull null
            return@mapNotNull ScoutLibraryResource(source, widgetID, "saved_widget", name, null, null,
                item.text("updated_at"), widgetRevision = revision)
        }
        val id = item.resourceID() ?: return@mapNotNull null
        if (item["mock"] == JsonPrimitive(true)) return@mapNotNull null
        val family = when (source) {
            ScoutLibrarySource.UploadedImages -> "uploaded_image"
            ScoutLibrarySource.GeneratedImages -> "generated_image"
            ScoutLibrarySource.Widgets -> error("Widget rows are projected above")
            ScoutLibrarySource.Documents -> when (item.text("artifact_type")?.lowercase()) {
                "uploaded" -> "uploaded_document"
                "generated" -> "generated_document"
                else -> return@mapNotNull null
            }
        }
        val origin = item.text("source_tag")?.lowercase()?.takeIf { it in setOf("uploaded", "generated", "imported") }
        ScoutLibraryResource(source, id, family, item.text("title") ?: item.text("filename") ?: item.text("prompt"),
            origin, item.text("src_url"), item.text("created_at"))
    }.distinctBy { it.id }
    return ScoutLibraryPage(resources, next, resources.size < rows.size || (rawNext == null && rows.size == 100))
}

internal fun scoutMediaURL(profile: ScoutEndpointProfile, source: String): String? {
    val origin = ScoutEndpointIdentity.from(profile)?.scope?.origin ?: return null
    val target = try { URI("$origin/").resolve(URI(source)) } catch (_: IllegalArgumentException) { return null }
        catch (_: URISyntaxException) { return null }
    val safe = ScoutEndpointIdentity.httpsURI(target.toASCIIString()) ?: return null
    if (safe.rawFragment != null || ScoutEndpointIdentity.origin(safe) != origin) return null
    return safe.toASCIIString()
}

internal fun scoutDocumentPath(resource: ScoutLibraryResource): String? {
    if (resource.source != ScoutLibrarySource.Documents || resource.sourceID in setOf(".", "..")) return null
    val kind = resource.family.removeSuffix("_document")
    if (kind !in setOf("uploaded", "generated")) return null
    val path = buildString {
        resource.sourceID.encodeToByteArray().forEach { byte ->
            val c = (byte.toInt() and 255).toChar()
            if (c in 'a'..'z' || c in 'A'..'Z' || c in '0'..'9' || c in "-._~") append(c)
            else append("%%%02X".format(c.code))
        }
    }
    if (path.isEmpty()) return null
    return "/api/media/document-artifacts/$path?artifact_type=$kind"
}

private fun libraryObject(bytes: ByteArray): JsonObject =
    Json.parseToJsonElement(bytes.decodeToString(throwOnInvalidSequence = true)) as? JsonObject
        ?: throw IllegalArgumentException()

private fun JsonObject.text(key: String) = (this[key] as? JsonPrimitive)
    ?.takeIf { it.isString && it.content.isNotBlank() }?.content
private fun JsonObject.integer(key: String) = (this[key] as? JsonPrimitive)?.takeUnless { it.isString }?.longOrNull
private fun JsonObject.resourceID(): String? = text("id") ?: integer("id")?.toString()
    ?: text("document_id") ?: integer("document_id")?.toString()

private val widgetIDPattern = Regex("sw_[A-Za-z0-9_-]{1,128}")
internal fun String.isSavedWidgetID(): Boolean = widgetIDPattern.matches(this)
