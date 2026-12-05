import SwiftUI
import ImageIO

struct ScoutTranscriptView: View {
    let source: String
    var markdown = false
    var archived = false
    @State private var parsedInput: FormatInput?
    @State private var blocks: [ScoutTranscriptFormat.Block]?
    @State private var showSource = false
    @State private var diagram: Diagram?

    private struct Diagram: Identifiable {
        let id = UUID()
        let source: String
    }

    private struct FormatInput: Equatable {
        let source: String
        let markdown: Bool
        let archived: Bool
    }

    private var input: FormatInput { FormatInput(source: source, markdown: markdown, archived: archived) }
    private var imageParts: [ScoutTranscriptFormat.ImagePart] {
        ScoutTranscriptFormat.imageParts(source, archived: archived)
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            if imageParts.contains(where: { $0.imageID != nil || $0.imageURL != nil }) {
                ForEach(imageParts.indices, id: \.self) { index in
                    let part = imageParts[index]
                    if part.imageID != nil || part.imageURL != nil {
                        ScoutMessageImage(part: part)
                    } else if !part.text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
                        ScoutTranscriptView(source: part.text, markdown: markdown, archived: archived)
                    }
                }
            } else if markdown, parsedInput == input, let blocks, !blocks.isEmpty {
                ForEach(blocks.indices, id: \.self) { index in
                    blockView(blocks[index])
                }
            } else if source.utf8.count > ScoutTranscriptFormat.maximumFormattedBytes {
                prose(AttributedString(ScoutDocumentPage(source).text))
                Button("Read full message") { showSource = true }
            } else {
                prose(AttributedString(source))
            }
        }
        .task(id: input) {
            let requested = input
            guard requested.markdown else { return }
            let parsed = await Task.detached(priority: .userInitiated) {
                ScoutTranscriptFormat.markdown(requested.source, archived: requested.archived)
            }.value
            guard !Task.isCancelled else { return }
            blocks = parsed
            parsedInput = requested
        }
        .contextMenu {
            Button("View source", systemImage: "doc.plaintext") { showSource = true }
            Button("Copy source", systemImage: "doc.on.doc") { UIPasteboard.general.string = source }
        }
        .sheet(isPresented: $showSource) { ScoutTranscriptSourceView(source: source) }
        .sheet(item: $diagram) { ScoutMermaidSheet(source: $0.source) }
    }

    @ViewBuilder private func blockView(_ block: ScoutTranscriptFormat.Block) -> some View {
        switch block {
        case let .prose(text, heading, quote, marker, depth):
            HStack(alignment: .top, spacing: 6) {
                if quote {
                    Rectangle().fill(Color.secondary.opacity(0.45)).frame(width: 2)
                        .accessibilityHidden(true)
                }
                if let marker { Text(marker).accessibilityHidden(true) }
                if let heading {
                    prose(text).font(heading == 1 ? .title2.bold() : .headline)
                        .accessibilityAddTraits(.isHeader)
                } else {
                    prose(text)
                }
            }
            .padding(.leading, CGFloat(min(depth, 4)) * 8)
        case let .code(text, language):
            VStack(alignment: .leading, spacing: 8) {
                if language?.lowercased() == "mermaid", ScoutMermaidSheet.canPreview(text) {
                    Button("Open Mermaid diagram", systemImage: "point.3.connected.trianglepath.dotted") {
                        diagram = Diagram(source: text)
                    }
                    .frame(minHeight: ScoutVisualStyle.controlMinimum)
                }
                if let language, !language.isEmpty {
                    Text(language.uppercased()).font(.caption).foregroundStyle(.secondary)
                }
                ScrollView(.horizontal) {
                    Text(verbatim: text).font(.system(.body, design: .monospaced))
                        .textSelection(.enabled)
                }
            }
            .modifier(ScoutPanel(secondary: true))
        case .table(let rows):
            ScrollView(.horizontal) {
                Grid(alignment: .topLeading, horizontalSpacing: 12, verticalSpacing: 8) {
                    ForEach(rows.indices, id: \.self) { row in
                        GridRow {
                            ForEach(rows[row].indices, id: \.self) { column in
                                if row == 0 {
                                    prose(rows[row][column]).font(.headline)
                                        .accessibilityAddTraits(.isHeader)
                                } else {
                                    prose(rows[row][column])
                                }
                            }
                        }
                    }
                }
                .padding(ScoutVisualStyle.inset)
            }
            .modifier(ScoutPanel(secondary: true))
        case .divider:
            Divider()
        }
    }

    private func prose(_ text: AttributedString) -> some View {
        Text(text)
            .foregroundStyle(.primary)
            .fixedSize(horizontal: false, vertical: true)
            .textSelection(.enabled)
    }
}

private struct ScoutTranscriptSourceView: View {
    let source: String
    @Environment(\.dismiss) private var dismiss
    @State private var repaired: String?
    @State private var showRepair = false
    @State private var starts: [String.Index?] = [nil]

    var body: some View {
        let displayed = showRepair ? repaired ?? source : source
        let page = ScoutDocumentPage(displayed, from: starts.last ?? nil)
        NavigationStack {
            ScrollViewReader { scroll in
                ScrollView {
                    Text(verbatim: page.text).font(.body).textSelection(.enabled)
                        .frame(maxWidth: .infinity, alignment: .leading)
                        .padding()
                        .id("source-page")
                }
                .onChange(of: starts.count) { _, _ in scroll.scrollTo("source-page", anchor: .top) }
            }
            .safeAreaInset(edge: .bottom) {
                if page.nextStart != nil || starts.count > 1 {
                    HStack {
                        Button("Previous") { starts.removeLast() }.disabled(starts.count == 1)
                        Spacer()
                        Text("Page \(starts.count)")
                        Spacer()
                        Button("Next") { if let next = page.nextStart { starts.append(next) } }
                            .disabled(page.nextStart == nil)
                    }
                    .padding()
                    .background(.regularMaterial)
                }
            }
            .navigationTitle(showRepair ? "Encoding preview" : "Message source")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button("Done") { dismiss() }
                }
                if repaired != nil {
                    ToolbarItem(placement: .primaryAction) {
                        Button(showRepair ? "Original" : "Preview encoding repair") {
                            starts = [nil]
                            showRepair.toggle()
                        }
                    }
                }
            }
            .task { repaired = ScoutTranscriptFormat.repairedEncodingPreview(source) }
        }
    }
}


private struct ScoutMessageImage: View {
    let part: ScoutTranscriptFormat.ImagePart
    @AppStorage("scout.activeEndpointProfile") private var profileData = Data()
    @AppStorage("scout.accountSessionGeneration") private var accountGeneration = 0
    @State private var image: UIImage?
    @State private var error: String?
    @State private var retry = UUID()
    @State private var showFullScreen = false

    private struct Identity: Equatable {
        let profile: Data
        let generation: Int
        let part: ScoutTranscriptFormat.ImagePart
        let retry: UUID
    }
    private var identity: Identity {
        .init(profile: profileData, generation: accountGeneration, part: part, retry: retry)
    }

    var body: some View {
        Group {
            if let image {
                Button { showFullScreen = true } label: {
                    Image(uiImage: image).resizable().scaledToFit()
                }
                .buttonStyle(.plain)
                .accessibilityLabel(part.text)
                .accessibilityHint("Opens full screen. Pinch or double-tap to zoom.")
            } else if let error {
                VStack(alignment: .leading, spacing: 8) {
                    Label("Image unavailable", systemImage: "photo")
                    Text(error).font(.caption).foregroundStyle(.secondary)
                    Button("Try again") { retry = UUID() }
                }
            } else { ProgressView("Loading image…") }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .task(id: identity) { await load(identity) }
        .fullScreenCover(isPresented: $showFullScreen) {
            if let image { ScoutMessageImageViewer(image: image, label: part.text, onClose: { showFullScreen = false }) }
        }
        .onChange(of: identity) { _, _ in showFullScreen = false }
    }

    @MainActor private func load(_ requested: Identity) async {
        image = nil; error = nil
        do {
            let endpoint = try JSONDecoder().decode(ScoutEndpointProfile.self, from: requested.profile)
            let key = endpoint.authenticationMode == .localAPIKey
                ? try ScoutKeychainStore().loadAPIKey(for: endpoint) : nil
            let service = ScoutLibraryService(endpoint: endpoint, apiKey: key)
            var resource: ScoutLibraryResource?
            if let url = requested.part.imageURL {
                resource = .init(sourceID: "message", family: "uploaded_image", title: part.text,
                    origin: "unknown", sourceURL: url, mimeType: nil, createdAt: nil)
            } else if let id = requested.part.imageID {
                for source in [ScoutLibrarySource.generatedImages, .uploadedImages] {
                    var offset = 0
                    for _ in 0..<10 {
                        try Task.checkCancellation()
                        let page = await service.fetch(source, offset: offset)
                        resource = page.resources.first { $0.sourceID.caseInsensitiveCompare(id) == .orderedSame }
                        if resource != nil { break }
                        guard let next = page.nextOffset, next > offset else { break }
                        offset = next
                    }
                    if resource != nil { break }
                }
            }
            guard let resource else { throw ScoutLibraryError.unavailablePreview }
            let media = try await service.media(resource)
            guard let source = CGImageSourceCreateWithData(media.data as CFData, nil),
                  let decoded = CGImageSourceCreateThumbnailAtIndex(source, 0, [
                    kCGImageSourceCreateThumbnailFromImageAlways: true,
                    kCGImageSourceThumbnailMaxPixelSize: 2048,
                    kCGImageSourceCreateThumbnailWithTransform: true
                  ] as CFDictionary) else { throw ScoutLibraryError.unavailablePreview }
            guard !Task.isCancelled, requested == identity else { return }
            image = UIImage(cgImage: decoded)
        } catch {
            guard !Task.isCancelled, requested == identity else { return }
            self.error = error.localizedDescription
        }
    }
}


private struct ScoutMessageImageViewer: View {
    let image: UIImage
    let label: String
    let onClose: () -> Void

    var body: some View {
        ZStack(alignment: .topTrailing) {
            Color.black.ignoresSafeArea()
            ScoutZoomableMessageImage(image: image, label: label)
                .ignoresSafeArea()
            Button(action: onClose) {
                Image(systemName: "xmark")
                    .font(.title3.weight(.semibold))
                    .foregroundStyle(.white)
                    .frame(width: 44, height: 44)
                    .background(.ultraThinMaterial, in: Circle())
                    .contentShape(Circle())
            }
            .buttonStyle(.plain)
            .accessibilityLabel("Close image")
            .padding()
        }
        .accessibilityAction(.escape, onClose)
        .preferredColorScheme(.dark)
    }
}

struct ScoutZoomableMessageImage: UIViewRepresentable {
    let image: UIImage
    let label: String

    var onPage: ((Int) -> Void)? = nil

    func makeUIView(context: Context) -> ScoutImageZoomScrollView {
        let view = ScoutImageZoomScrollView(image: image, label: label)
        view.onPage = onPage
        return view
    }
    func updateUIView(_ view: ScoutImageZoomScrollView, context: Context) {
        view.imageView.accessibilityLabel = label
        view.onPage = onPage
    }
}

final class ScoutImageZoomScrollView: UIScrollView, UIScrollViewDelegate {
    let imageView: UIImageView
    var onPage: ((Int) -> Void)? {
        didSet { updatePagingGestures() }
    }
    private var fittedBounds: CGSize = .zero

    init(image: UIImage, label: String) {
        imageView = UIImageView(image: image)
        super.init(frame: .zero)
        backgroundColor = .black
        delegate = self
        bouncesZoom = true
        showsHorizontalScrollIndicator = false
        showsVerticalScrollIndicator = false
        contentInsetAdjustmentBehavior = .never
        imageView.frame = CGRect(origin: .zero, size: image.size)
        imageView.isAccessibilityElement = true
        imageView.accessibilityLabel = label
        addSubview(imageView)
        contentSize = image.size
        for direction in [UISwipeGestureRecognizer.Direction.left, .right] {
            let swipe = UISwipeGestureRecognizer(target: self, action: #selector(pageFromSwipe(_:)))
            swipe.direction = direction
            addGestureRecognizer(swipe)
            panGestureRecognizer.require(toFail: swipe)
        }
        updatePagingGestures()
        let doubleTap = UITapGestureRecognizer(target: self, action: #selector(toggleZoom(_:)))
        doubleTap.numberOfTapsRequired = 2
        addGestureRecognizer(doubleTap)
        accessibilityCustomActions = [
            UIAccessibilityCustomAction(name: "Zoom in", target: self, selector: #selector(zoomIn)),
            UIAccessibilityCustomAction(name: "Reset zoom", target: self, selector: #selector(resetZoom))
        ]
        imageView.accessibilityCustomActions = accessibilityCustomActions
    }

    required init?(coder: NSCoder) { fatalError("init(coder:) is unavailable") }

    override func layoutSubviews() {
        super.layoutSubviews()
        guard let image = imageView.image, bounds.width > 0, bounds.height > 0,
              image.size.width > 0, image.size.height > 0 else { return }
        if fittedBounds != bounds.size {
            fittedBounds = bounds.size
            let fit = min(bounds.width / image.size.width, bounds.height / image.size.height)
            minimumZoomScale = fit
            maximumZoomScale = fit * 8
            setZoomScale(fit, animated: false)
        }
        centerImage()
        updatePagingGestures()
    }

    func viewForZooming(in scrollView: UIScrollView) -> UIView? { imageView }
    func scrollViewDidZoom(_ scrollView: UIScrollView) {
        centerImage()
        updatePagingGestures()
    }

    private func updatePagingGestures() {
        let fitted = abs(zoomScale - minimumZoomScale) < minimumZoomScale * 0.01
        for swipe in gestureRecognizers?.compactMap({ $0 as? UISwipeGestureRecognizer }) ?? [] {
            let enabled = onPage != nil && fitted
            if swipe.isEnabled != enabled { swipe.isEnabled = enabled }
        }
    }

    private func centerImage() {
        contentInset = UIEdgeInsets(
            top: max(0, (bounds.height - contentSize.height) / 2), left: max(0, (bounds.width - contentSize.width) / 2),
            bottom: max(0, (bounds.height - contentSize.height) / 2), right: max(0, (bounds.width - contentSize.width) / 2))
    }

    override func gestureRecognizerShouldBegin(_ gestureRecognizer: UIGestureRecognizer) -> Bool {
        if gestureRecognizer is UISwipeGestureRecognizer {
            return onPage != nil && !isZooming
                && abs(zoomScale - minimumZoomScale) < minimumZoomScale * 0.01
        }
        return super.gestureRecognizerShouldBegin(gestureRecognizer)
    }

    @objc private func pageFromSwipe(_ gesture: UISwipeGestureRecognizer) {
        onPage?(gesture.direction == .left ? 1 : -1)
    }

    @objc private func toggleZoom(_ gesture: UITapGestureRecognizer) {
        if zoomScale > minimumZoomScale * 1.01 {
            setZoomScale(minimumZoomScale, animated: true)
        } else {
            let scale = min(maximumZoomScale, minimumZoomScale * 2.5)
            let point = gesture.location(in: imageView)
            let size = CGSize(width: bounds.width / scale, height: bounds.height / scale)
            zoom(to: CGRect(x: point.x - size.width / 2, y: point.y - size.height / 2,
                            width: size.width, height: size.height), animated: true)
        }
    }
    @objc private func zoomIn() -> Bool {
        setZoomScale(min(maximumZoomScale, zoomScale * 2), animated: true)
        return true
    }
    @objc private func resetZoom() -> Bool {
        setZoomScale(minimumZoomScale, animated: true)
        return true
    }
}
