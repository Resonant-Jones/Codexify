import SwiftUI
import ImageIO

struct ArtifactsView: View {
    var isActive = true
    @AppStorage("scout.activeEndpointProfile") private var storedProfileData: Data = Data()
    @AppStorage("scout.accountSessionGeneration") private var sessionGeneration = 0
    @Environment(\.scenePhase) private var scenePhase
    @Environment(\.dynamicTypeSize) private var textSize
    @Environment(\.scoutOpenAuxiliary) private var openAuxiliary
    @State private var filter: ScoutLibraryFilter = .all
    @State private var snapshot: ScoutLibrarySnapshot?
    @State private var service: ScoutLibraryService?
    @State private var error: String?
    @State private var isLoading = false
    @State private var refreshID = UUID()
    private struct GallerySelection: Identifiable {
        let id = UUID()
        let images: [ScoutLibraryResource]
        let index: Int
        let service: ScoutLibraryService
    }
    @State private var gallerySelection: GallerySelection?
    @State private var preview: ScoutLibraryResource?
    @State private var loadingPage: ScoutLibrarySource?
    @State private var pageRequestID = UUID()

    private struct ReadIdentity: Hashable {
        let profile: Data
        let account: Int
        let filter: ScoutLibraryFilter
        let active: Bool
        let refresh: UUID
    }
    private var readIdentity: ReadIdentity {
        .init(profile: storedProfileData, account: sessionGeneration, filter: filter, active: isActive, refresh: refreshID)
    }

    var body: some View {
        VStack(spacing: ScoutVisualStyle.inset) {
            HStack {
                VStack(alignment: .leading, spacing: 3) {
                    Text("Your Library").font(.title2.bold())
                    Text("All resources available to your account")
                        .font(.caption).foregroundStyle(.secondary)
                }
                Spacer()
                Button { refreshID = UUID() } label: {
                    Image(systemName: "arrow.clockwise").frame(minWidth: 44, minHeight: 44)
                }
                .accessibilityLabel("Refresh Library")
                .disabled(isLoading || loadingPage != nil)
            }
            ScrollView(.horizontal, showsIndicators: false) {
                HStack(spacing: 8) {
                    ForEach(ScoutLibraryFilter.allCases) { item in
                        let selected = filter == item
                        Button { filter = item } label: {
                            Text(item.title).font(.subheadline.weight(.semibold))
                                .padding(.horizontal, 16).frame(minHeight: 44)
                                .modifier(ScoutAccentSelection(shape: Capsule(), selected: selected))
                                .background {
                                    if !selected {
                                        Capsule().fill(Color.primary.opacity(0.05))
                                            .overlay(Capsule().strokeBorder(Color.primary.opacity(0.15)))
                                    }
                                }
                        }
                        .buttonStyle(.plain)
                        .accessibilityAddTraits(selected ? .isSelected : [])
                    }
                }
                .padding(.vertical, ScoutVisualStyle.inset / 2)
            }
            ScrollView {
                LazyVStack(alignment: .leading, spacing: ScoutVisualStyle.inset) {
                    if isLoading { ProgressView("Loading Library…").frame(maxWidth: .infinity).padding() }
                    if let error {
                        GuardianStatusRow(title: "Library unavailable", detail: error, error: true)
                    }
                    if let snapshot {
                        if let failure = snapshot.commonFailure {
                            GuardianStatusRow(title: "Connect to your Library", detail: failure, error: true)
                            Button("Connection settings") { openAuxiliary(.settings) }
                                .buttonStyle(.bordered)
                        } else {
                            ForEach(snapshot.issues, id: \.self) { issue in
                                GuardianStatusRow(title: "Some results are unavailable", detail: issue, error: true)
                            }
                            if filter == .all || filter == .images { gallery(snapshot) }
                            if filter == .all || filter == .documents { documents(snapshot) }
                        }
                    }
                    if filter == .widgets || filter == .all {
                        ScoutSavedWidgetsView(isActive: isActive).id(readIdentity)
                    }
                }
                .frame(maxWidth: .infinity, alignment: .leading)
                .padding(.bottom, ScoutVisualStyle.inset)
            }
            .refreshable { refreshID = UUID() }
        }
        .padding(.horizontal, ScoutVisualStyle.inset)
        .task(id: readIdentity) { await load(identity: readIdentity) }
        .onChange(of: isActive) { _, active in if !active { preview = nil } }
        .onChange(of: scenePhase) { _, phase in
            if phase == .active && isActive { refreshID = UUID() }
        }
        .onChange(of: storedProfileData) { gallerySelection = nil }
        .onChange(of: sessionGeneration) { gallerySelection = nil }
        .onChange(of: isActive) { if !isActive { gallerySelection = nil } }
        .fullScreenCover(item: $gallerySelection) { selection in
            ScoutGalleryViewer(images: selection.images, index: selection.index,
                               service: selection.service, close: { gallerySelection = nil })
        }
        .sheet(item: $preview) { resource in
            if let service { ScoutLibraryPreview(resource: resource, service: service) }
        }
    }

    private func gallery(_ snapshot: ScoutLibrarySnapshot) -> some View {
        let images = snapshot.resources.filter(\.isImage)
        return VStack(alignment: .leading, spacing: ScoutVisualStyle.inset) {
            sectionHeading("Gallery", symbol: "photo.on.rectangle", count: images.count)
            if images.isEmpty {
                emptyState("No images to display", complete: snapshot.sources.filter { $0.source != .documents }.allSatisfy { $0.issue == nil })
            } else if let service {
                LazyVGrid(columns: [GridItem(.adaptive(minimum: textSize.isAccessibilitySize ? 240 : 145), spacing: 12)], spacing: 12) {
                    ForEach(Array(images.enumerated()), id: \.element.id) { index, resource in
                        Button {
                            gallerySelection = .init(images: images, index: index, service: service)
                        } label: {
                            VStack(alignment: .leading, spacing: 8) {
                                ScoutLibraryThumbnail(resource: resource, service: service)
                                    .frame(height: 140).frame(maxWidth: .infinity)
                                    .background(Color.primary.opacity(0.05), in: RoundedRectangle(cornerRadius: 12))
                                    .clipShape(RoundedRectangle(cornerRadius: 12))
                                Text(resource.title).font(.subheadline.weight(.medium)).lineLimit(2)
                                provenance(resource)
                            }
                            .padding(10)
                            .background(.regularMaterial, in: RoundedRectangle(cornerRadius: ScoutVisualStyle.radius))
                        }
                        .buttonStyle(.plain)
                        .accessibilityLabel("Open image: " + resource.title)
                    }
                }
            }
            pageButtons(snapshot.sources.filter { $0.source != .documents })
        }
    }

    private func documents(_ snapshot: ScoutLibrarySnapshot) -> some View {
        let documents = snapshot.resources.filter { !$0.isImage }
        return VStack(alignment: .leading, spacing: ScoutVisualStyle.inset) {
            sectionHeading("Documents", symbol: "doc.text", count: documents.count)
            if documents.isEmpty {
                emptyState("No documents to display", complete: snapshot.sources.filter { $0.source == .documents }.allSatisfy { $0.issue == nil })
            } else {
                ForEach(documents) { resource in
                    Button { preview = resource } label: {
                        HStack(spacing: 12) {
                            Image(systemName: "doc.text").font(.title2).foregroundStyle(.tint)
                            VStack(alignment: .leading, spacing: 5) {
                                Text(resource.title).font(.headline).multilineTextAlignment(.leading)
                                provenance(resource)
                            }
                            Spacer(minLength: 0)
                            Image(systemName: "chevron.right").font(.caption).foregroundStyle(.secondary)
                        }.modifier(ScoutPanel())
                    }.buttonStyle(.plain)
                    .accessibilityLabel("Open document: " + resource.title)
                }
            }
            pageButtons(snapshot.sources.filter { $0.source == .documents })
        }
    }

    private func pageButtons(_ sources: [ScoutLibrarySourceResult]) -> some View {
        ForEach(sources.filter { $0.nextOffset != nil }, id: \.source) { source in
            Button {
                let identity = readIdentity
                Task { await loadNextPage(source, identity: identity) }
            } label: {
                HStack {
                    if loadingPage == source.source { ProgressView() }
                    Text("Load more " + source.source.title.lowercased())
                }.frame(maxWidth: .infinity, minHeight: 44)
            }
            .buttonStyle(.bordered)
            .disabled(isLoading || loadingPage != nil)
        }
    }

    @MainActor
    private func loadNextPage(_ source: ScoutLibrarySourceResult, identity: ReadIdentity) async {
        guard identity == readIdentity, loadingPage == nil,
              let offset = source.nextOffset, let service else { return }
        let requestID = UUID()
        pageRequestID = requestID
        loadingPage = source.source
        let page = await service.fetch(source.source, offset: offset)
        guard identity == readIdentity, requestID == pageRequestID else { return }
        loadingPage = nil
        guard let current = snapshot else { return }
        snapshot = ScoutLibrarySnapshot(sources: current.sources.map {
            $0.source == source.source ? $0.appending(page) : $0
        })
    }

    private func sectionHeading(_ title: String, symbol: String, count: Int) -> some View {
        HStack {
            Label(title, systemImage: symbol).font(.headline)
            Spacer()
            Text("\(count)").font(.caption.monospacedDigit()).foregroundStyle(.secondary)
        }.accessibilityElement(children: .combine)
    }
    private func provenance(_ resource: ScoutLibraryResource) -> some View {
        Text(resource.origin == "unknown" ? "Origin unknown" : resource.origin.capitalized)
            .font(.caption).foregroundStyle(.secondary)
    }
    private func emptyState(_ title: String, complete: Bool) -> some View {
        Text(complete ? title : "Resources could not all be loaded. Use Refresh to try again.")
            .font(.subheadline).foregroundStyle(.secondary).padding(.vertical)
    }

    @MainActor
    private func load(identity: ReadIdentity) async {
        pageRequestID = UUID()
        loadingPage = nil
        guard identity.active else { isLoading = false; return }
        snapshot = nil; error = nil; service = nil
        guard identity.filter != .widgets else { isLoading = false; return }
        guard let profile = try? JSONDecoder().decode(ScoutEndpointProfile.self, from: identity.profile) else {
            error = "Choose your hosted Codexify connection in Settings."; isLoading = false; return
        }
        isLoading = true
        do {
            let key = profile.authenticationMode == .localAPIKey ? try ScoutKeychainStore().loadAPIKey(for: profile) : nil
            let nextService = ScoutLibraryService(endpoint: profile, apiKey: key)
            let result = await nextService.load(identity.filter)
            guard !Task.isCancelled, identity == readIdentity else { return }
            service = nextService; snapshot = result; isLoading = false
        } catch {
            guard !Task.isCancelled, identity == readIdentity else { return }
            self.error = error.localizedDescription; isLoading = false
        }
    }
}

/// Downsample before handing images to SwiftUI; no disk cache or unauthenticated
/// AsyncImage path, and no executable SVG/HTML rendering.
private enum ScoutLibraryImage {
    static func decode(_ data: Data, maxPixel: Int) -> UIImage? {
        guard let source = CGImageSourceCreateWithData(data as CFData, nil),
              let image = CGImageSourceCreateThumbnailAtIndex(source, 0, [
                kCGImageSourceCreateThumbnailFromImageAlways: true,
                kCGImageSourceThumbnailMaxPixelSize: maxPixel,
                kCGImageSourceCreateThumbnailWithTransform: true,
                kCGImageSourceShouldCacheImmediately: true
              ] as CFDictionary) else { return nil }
        return UIImage(cgImage: image)
    }
}

private struct ScoutLibraryThumbnail: View {
    let resource: ScoutLibraryResource
    let service: ScoutLibraryService
    @State private var image: UIImage?
    @State private var failed = false
    var body: some View {
        Group {
            if let image { Image(uiImage: image).resizable().scaledToFit() }
            else if failed { Label("Preview unavailable", systemImage: "photo").font(.caption).foregroundStyle(.secondary) }
            else { ProgressView() }
        }
        .accessibilityHidden(true)
        .task(id: resource) {
            do {
                let media = try await service.media(resource)
                let decoded = ScoutLibraryImage.decode(media.data, maxPixel: 600)
                guard !Task.isCancelled else { return }
                image = decoded; failed = decoded == nil
            } catch { if !Task.isCancelled { failed = true } }
        }
    }
}

private struct ScoutLibraryPreview: View {
    let resource: ScoutLibraryResource
    let service: ScoutLibraryService
    @Environment(\.dismiss) private var dismiss
    @State private var text: String?
    @State private var starts: [String.Index] = []
    @State private var error: String?
    @State private var loading = true
    @State private var reload = UUID()

    var body: some View {
        NavigationStack {
            Group {
                if loading { ProgressView("Opening preview…") }
                else if let text {
                    reader(text)
                } else {
                    ContentUnavailableView {
                        Label("Preview unavailable", systemImage: "doc.questionmark")
                    } description: { Text(error ?? "No readable content was returned.") }
                    actions: { Button("Try again") { reload = UUID() } }
                }
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity)
            .modifier(ScoutCanvas())
            .navigationTitle(resource.title)
            .navigationBarTitleDisplayMode(.inline)
            .toolbar { ToolbarItem(placement: .confirmationAction) { Button("Done") { dismiss() } } }
            .task(id: reload) { await load() }
        }
    }

    private func reader(_ text: String) -> some View {
        let page = ScoutDocumentPage(text, from: starts.last)
        return VStack {
            ScrollView {
                Text(verbatim: page.text).font(.body).textSelection(.enabled)
                    .frame(maxWidth: .infinity, alignment: .leading).padding()
            }.id(starts.count)
            if page.nextStart != nil || !starts.isEmpty {
                HStack {
                    Button("Previous") { _ = starts.popLast() }.disabled(starts.isEmpty)
                    Spacer()
                    Text("Page \(starts.count + 1)").font(.caption)
                    Spacer()
                    Button("Next") { if let next = page.nextStart { starts.append(next) } }.disabled(page.nextStart == nil)
                }.padding()
            }
        }
    }

    @MainActor
    private func load() async {
        loading = true; text = nil; error = nil; starts = []
        do {
            let value = try await service.documentText(resource)
            try Task.checkCancellation()
            guard let value else { throw ScoutLibraryError.unavailablePreview }
            text = value
            loading = false
        } catch {
            guard !Task.isCancelled else { return }
            self.error = error.localizedDescription; loading = false
        }
    }
}


private struct ScoutGalleryViewer: View {
    let images: [ScoutLibraryResource]
    @State var index: Int
    let service: ScoutLibraryService
    let close: () -> Void

    @State private var loadedImage: UIImage?
    @State private var loadedIndex: Int?
    @State private var failedIndex: Int?
    @State private var retry = UUID()
    @State private var scrubStart: Int?

    var body: some View {
        ZStack(alignment: .topTrailing) {
            Color.black.ignoresSafeArea()
            VStack(spacing: 12) {
                Group {
                    if loadedIndex == index, let loadedImage {
                        ScoutZoomableMessageImage(image: loadedImage, label: images[index].title,
                                                  onPage: images.count > 1 ? move : nil)
                            .id(index)
                    } else if failedIndex == index {
                        ContentUnavailableView {
                            Label("Image unavailable", systemImage: "photo")
                        } actions: {
                            Button("Try again") { retry = UUID() }
                        }
                    } else {
                        ProgressView("Loading image…")
                    }
                }
                .frame(maxWidth: .infinity, maxHeight: .infinity)
                if images.count > 1 { filmstrip }
            }
            Button(action: close) {
                Image(systemName: "xmark")
                    .font(.title3.weight(.semibold))
                    .frame(width: 44, height: 44)
                    .background(.ultraThinMaterial, in: Circle())
                    .contentShape(Circle())
            }
            .buttonStyle(.plain)
            .accessibilityLabel("Close image")
            .padding()
        }
        .preferredColorScheme(.dark)
        .accessibilityAction(.escape, close)
        .task(id: index) { await load(index: index) }
        .task(id: retry) {
            if failedIndex == index { await load(index: index) }
        }
    }

    private var filmstrip: some View {
        HStack(spacing: 8) {
            pageButton(-1, symbol: "chevron.left", label: "Previous image")
            GeometryReader { geometry in
                let count = min(images.count, max(1, Int(geometry.size.width / 54)))
                let start = min(max(0, scrubStart ?? (index - count / 2)), images.count - count)
                let width = geometry.size.width / CGFloat(count)
                HStack(spacing: 0) {
                    ForEach(start..<(start + count), id: \.self) { position in
                        Button { index = position } label: {
                            ScoutLibraryThumbnail(resource: images[position], service: service)
                                .frame(width: max(1, width - 6), height: 48)
                                .background(.white.opacity(0.12), in: RoundedRectangle(cornerRadius: 6))
                                .clipShape(RoundedRectangle(cornerRadius: 6))
                                .overlay {
                                    RoundedRectangle(cornerRadius: 6)
                                        .strokeBorder(position == index ? .white : .clear, lineWidth: 2)
                                }
                                .frame(width: width, height: 54)
                                .contentShape(Rectangle())
                        }
                        .buttonStyle(.plain)
                        .accessibilityLabel(images[position].title)
                        .accessibilityAddTraits(position == index ? .isSelected : [])
                    }
                }
                .simultaneousGesture(DragGesture(minimumDistance: 4, coordinateSpace: .named("galleryFilmstrip"))
                    .onChanged { value in
                        if scrubStart == nil { scrubStart = start }
                        guard width > 0 else { return }
                        let position = min(count - 1, max(0, Int(value.location.x / width)))
                        index = start + position
                    }
                    .onEnded { _ in scrubStart = nil })
                .coordinateSpace(name: "galleryFilmstrip")
            }
            .frame(height: 54)
            pageButton(1, symbol: "chevron.right", label: "Next image")
        }
        .padding(.horizontal, 12)
        .padding(.bottom, 8)
    }

    private func pageButton(_ direction: Int, symbol: String, label: String) -> some View {
        Button { move(direction) } label: {
            Image(systemName: symbol)
                .frame(width: 44, height: 44)
                .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .accessibilityLabel(label)
        .disabled(!images.indices.contains(index + direction))
    }

    private func move(_ offset: Int) {
        let next = index + offset
        if images.indices.contains(next) { index = next }
    }

    @MainActor private func load(index requested: Int) async {
        failedIndex = nil
        loadedImage = nil
        loadedIndex = nil
        do {
            let media = try await service.media(images[requested])
            guard let image = ScoutLibraryImage.decode(media.data, maxPixel: 2400) else {
                throw ScoutLibraryError.unavailablePreview
            }
            guard !Task.isCancelled, requested == index else { return }
            loadedImage = image
            loadedIndex = requested
        } catch {
            guard !Task.isCancelled, requested == index else { return }
            failedIndex = requested
        }
    }
}
