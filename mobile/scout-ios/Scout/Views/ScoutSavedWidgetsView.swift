import SwiftUI

private func widgetService(_ data: Data) throws -> ScoutSavedWidgets {
    let profile = try JSONDecoder().decode(ScoutEndpointProfile.self, from: data)
    let key = profile.authenticationMode == .localAPIKey ? try ScoutKeychainStore().loadAPIKey(for: profile) : nil
    return ScoutSavedWidgets(transport: ScoutLibraryService(endpoint: profile, apiKey: key))
}

struct ScoutSavedWidgetsView: View {
    var isActive: Bool
    @AppStorage("scout.activeEndpointProfile") private var profile = Data()
    @Environment(\.dynamicTypeSize) private var textSize
    @State private var widgets: [ScoutSavedWidget] = []
    @State private var next: Int?
    @State private var busy = false
    @State private var error: String?
    @State private var selected: ScoutSavedWidget?
    @State private var orientationRestoration = ScoutLibraryOrientationRestoration()
    @State private var thumbnailRefreshID = UUID()

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            Label("Saved widgets", systemImage: "square.stack.3d.up").font(.headline)
            if let error { Text(error).foregroundStyle(.secondary) }
            if busy { ProgressView("Loading widgets…") }
            if widgets.isEmpty && !busy && error == nil { Text("Save a widget from a Guardian response to see it here.") }
            if let service = try? widgetService(profile) {
                LazyVGrid(columns: [GridItem(.adaptive(minimum: textSize.isAccessibilitySize ? 240 : 145),
                                             spacing: ScoutVisualStyle.inset)], spacing: ScoutVisualStyle.inset) {
                    ForEach(widgets) { widget in
                        Button { selected = widget } label: {
                            VStack(alignment: .leading, spacing: ScoutVisualStyle.gap) {
                                ScoutSavedWidgetThumbnail(widget: widget, service: service,
                                                          refreshID: thumbnailRefreshID)
                                    .frame(height: 126)
                                    .frame(maxWidth: .infinity)
                                Text(widget.name).font(.subheadline.weight(.semibold)).lineLimit(2)
                                Text("Version \(widget.current_revision)").font(.caption).foregroundStyle(.secondary)
                            }
                            .frame(maxWidth: .infinity, alignment: .leading)
                            .modifier(ScoutPanel(secondary: true, verticalInset: ScoutVisualStyle.inset / 2))
                        }
                        .buttonStyle(.plain)
                        .accessibilityHint("Opens the widget, or shows previews when several versions are available")
                    }
                }
            }
            if let next { Button("Load more widgets") { Task { await load(next) } }.disabled(busy) }
            Button("Refresh widgets") {
                thumbnailRefreshID = UUID()
                Task { await load() }
            }.disabled(busy)
        }
        .task(id: isActive) { if isActive { await load() } else { selected = nil } }
        .fullScreenCover(item: $selected, onDismiss: { orientationRestoration.restore() }) { widget in
            if let service = try? widgetService(profile) {
                ScoutSavedWidgetLaunch(widget: widget, service: service, isActive: isActive,
                                       orientationRestoration: orientationRestoration)
                    .presentationBackground(.clear)
            }
        }
    }

    @MainActor private func load(_ offset: Int = 0) async {
        guard isActive else { return }
        busy = true; error = nil
        defer { busy = false }
        do {
            let page = try await widgetService(profile).list(offset: offset)
            guard !Task.isCancelled else { return }
            var seen = Set<String>()
            widgets = ((offset == 0 ? [] : widgets) + page.widgets).filter { seen.insert($0.id).inserted }
            next = page.next_offset
        } catch { if !Task.isCancelled { self.error = error.localizedDescription } }
    }
}

private struct ScoutSavedWidgetThumbnail: View {
    let widget: ScoutSavedWidget
    let service: ScoutSavedWidgets
    let refreshID: UUID
    var revision: Int? = nil
    @State private var loadedPreview: (widget: ScoutSavedWidget, revision: Int, source: ScoutSandboxWidget)?

    private struct FetchIdentity: Equatable {
        let widget: ScoutSavedWidget
        let refreshID: UUID
        let revision: Int
    }

    var body: some View {
        Group {
            if let loadedPreview {
                ScoutWidgetThumbnail(widget: loadedPreview.source)
            } else {
                Image(systemName: "square.stack.3d.up").foregroundStyle(.secondary)
                    .frame(maxWidth: .infinity, maxHeight: .infinity)
            }
        }
        .accessibilityHidden(true)
        .task(id: FetchIdentity(widget: widget, refreshID: refreshID, revision: revision ?? widget.current_revision)) {
            guard !Task.isCancelled else { return }
            // Explicit refresh retries missing sources without discarding successful previews.
            let requested = revision ?? widget.current_revision
            guard loadedPreview?.widget != widget || loadedPreview?.revision != requested else { return }
            loadedPreview = nil
            let preview = try? await service.artifact(widget, revision: requested)
            if !Task.isCancelled, let preview {
                loadedPreview = (widget, requested, preview)
            }
        }
    }
}

private struct ScoutSavedWidgetLaunch: View {
    let widget: ScoutSavedWidget
    let service: ScoutSavedWidgets
    let isActive: Bool
    let orientationRestoration: ScoutLibraryOrientationRestoration
    @Environment(\.dismiss) private var dismiss
    @Environment(\.dynamicTypeSize) private var textSize
    @State private var revisions: [Int] = []
    @State private var requestedRevision: Int?
    @State private var running: ScoutSandboxWidget?
    @State private var retryID = UUID()
    @State private var error: String?
    @State private var closed = false

    private struct Request: Equatable {
        let revision: Int?
        let retryID: UUID
    }

    var body: some View {
        ZStack {
            if let running {
                ScoutLibraryWidgetPlayer(title: widget.name, widget: running,
                                         isActive: isActive, orientationRestoration: orientationRestoration, done: close)
            } else {
                ScoutLibraryWidgetSurface(done: close) {
                    VStack(spacing: ScoutVisualStyle.gap) {
                        HStack {
                            Text(widget.name).font(.headline).lineLimit(2)
                            Spacer()
                            Button("Done", action: close).keyboardShortcut(.escape, modifiers: [])
                        }
                        .padding(ScoutVisualStyle.inset)
                        if let error {
                            Spacer()
                            Text(error).foregroundStyle(.secondary).padding()
                            Button("Retry") { retryID = UUID() }
                            if revisions.count > 1, requestedRevision != nil {
                                Button("Choose another version") { requestedRevision = nil }
                            }
                            Spacer()
                        } else if requestedRevision == nil, revisions.count > 1 {
                            ScrollView {
                                LazyVGrid(columns: [GridItem(.adaptive(minimum: textSize.isAccessibilitySize ? 240 : 180))],
                                          spacing: ScoutVisualStyle.inset) {
                                    ForEach(revisions, id: \.self) { revision in
                                        Button { requestedRevision = revision } label: {
                                            VStack(alignment: .leading, spacing: ScoutVisualStyle.gap) {
                                                ScoutSavedWidgetThumbnail(widget: widget, service: service,
                                                    refreshID: retryID, revision: revision)
                                                    .frame(height: 180)
                                                Text("Version \(revision)").font(.subheadline.weight(.semibold))
                                            }
                                            .frame(maxWidth: .infinity, alignment: .leading)
                                            .modifier(ScoutPanel(secondary: true))
                                        }
                                        .buttonStyle(.plain)
                                        .accessibilityLabel("Launch \(widget.name), version \(revision)")
                                    }
                                }.padding(ScoutVisualStyle.inset)
                            }
                        } else {
                            Spacer()
                            ProgressView("Opening widget…")
                            Spacer()
                        }
                    }
                }
            }
        }
        .task(id: Request(revision: requestedRevision, retryID: retryID)) {
            guard isActive, !closed else { return }
            error = nil
            do {
                if let revision = requestedRevision {
                    let source = try await service.artifact(widget, revision: revision)
                    guard !Task.isCancelled, !closed, isActive, requestedRevision == revision else { return }
                    running = source
                } else {
                    let available = try await service.revisions(widget)
                    guard !Task.isCancelled, !closed, isActive else { return }
                    revisions = available
                    // The card tap is explicit launch intent. A chooser adds value only
                    // when the authoritative response actually offers a choice.
                    if available.count == 1 { requestedRevision = available[0] }
                }
            } catch {
                if !Task.isCancelled, !closed { self.error = error.localizedDescription }
            }
        }
        .onDisappear { closed = true }
        .onChange(of: isActive) { _, active in
            if !active { close() }
        }
    }

    private func close() {
        closed = true
        // Keep the selected surface until removal; clearing running here exposes
        // the chooser during dismissal. Playback is closed by its owner.
        if UIDevice.current.userInterfaceIdiom == .phone {
            var transaction = Transaction()
            transaction.disablesAnimations = true
            withTransaction(transaction) { dismiss() }
        } else {
            dismiss()
        }
    }
}

struct ScoutWidgetSaveControls: View {
    let message: ScoutChatMessageSummary
    let thread: Int
    @AppStorage("scout.activeEndpointProfile") private var profile = Data()
    @State private var candidate: ScoutSavedWidgets.Candidate?
    var body: some View {
        ForEach(ScoutSavedWidgets.candidates(message)) { item in
            Button("Save \(item.title) to Library") { candidate = item }.buttonStyle(.bordered)
        }
        .sheet(item: $candidate) { item in
            if let id = message.id, let service = try? widgetService(profile) {
                ScoutWidgetSaveForm(service: service, thread: thread, message: id, candidate: item)
            }
        }
    }
}

private struct ScoutWidgetSaveForm: View {
    let service: ScoutSavedWidgets
    let thread: Int
    let message: Int
    let candidate: ScoutSavedWidgets.Candidate
    @Environment(\.dismiss) private var dismiss
    @State private var name = ""
    @State private var widgets: [ScoutSavedWidget] = []
    @State private var target = ""
    @State private var next: Int?
    @State private var busy = false
    @State private var notice: String?
    @State private var saved = false
    var body: some View {
        NavigationStack {
            Form {
                Picker("Save as", selection: $target) {
                    Text("New widget / separate copy").tag("")
                    ForEach(widgets) { Text("\($0.name) · after version \($0.current_revision)").tag($0.id) }
                }.disabled(busy || saved)
                if target.isEmpty { TextField("Widget name", text: $name).disabled(busy || saved) }
                if let next { Button("Load more widgets") { Task { await load(next) } }.disabled(busy || saved) }
                Text("Earlier versions remain available. A separate copy preserves the original widget.").font(.caption)
                if let notice { Text(notice) }
                Button(busy ? "Saving…" : target.isEmpty ? "Save as new" : "Save new version") {
                    Task { await save() }
                }.disabled(busy || saved || (target.isEmpty && name.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty))
            }
            .navigationTitle("Save widget")
            .toolbar { ToolbarItem(placement: .confirmationAction) { Button("Done") { dismiss() }.disabled(busy) } }
        }
        .task { name = candidate.title; await load() }
    }
    @MainActor private func load(_ offset: Int = 0) async {
        do { let page = try await service.list(offset: offset); widgets += page.widgets; next = page.next_offset }
        catch { notice = "Existing widgets could not be loaded. You can still save as new." }
    }
    @MainActor private func save() async {
        busy = true; notice = nil
        defer { busy = false }
        do {
            let version = try await service.save(thread: thread, message: message, index: candidate.id,
                                                 name: name, target: widgets.first { $0.id == target })
            saved = true; notice = "Saved version \(version) to Library."
        } catch { notice = ScoutSavedWidgets.saveFailureMessage(error) }
    }
}
