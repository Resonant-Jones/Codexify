import AVFoundation
import SwiftUI
import UIKit
import WebKit

struct ScoutSandboxWidgetView: View {
    let widget: ScoutSandboxWidget
    let isActive: Bool
    var fillsAvailableHeight = false
    var closesPlaybackOnRemoval = false

    @Environment(\.scenePhase) private var scenePhase
    @Environment(\.scoutSystemAccent) private var systemAccent
    @StateObject private var playback = ScoutWidgetPlayback()
    @State private var focusPresentation = ScoutWidgetFocusPresentation()
    @State private var focusOwnsWebView = false

    private var title: String {
        widget.title.isEmpty ? String(localized: "Interactive widget") : widget.title
    }

    var body: some View {
        VStack(alignment: .leading, spacing: ScoutVisualStyle.gap) {
            ViewThatFits(in: .horizontal) {
                HStack {
                    Text(title).font(.subheadline.weight(.semibold)).lineLimit(2)
                    Spacer(minLength: 0)
                    widgetActions
                }
                VStack(alignment: .leading, spacing: 0) {
                    Text(title).font(.subheadline.weight(.semibold))
                    HStack { widgetActions }
                }
            }
            ScoutWidgetAudioNotice(notice: playback.audioNotice)
            Group {
                if focusOwnsWebView {
                    Color(uiColor: .secondarySystemBackground)
                        .accessibilityHidden(true)
                } else {
                    ScoutWidgetContent(playback: playback, showLoading: isActive)
                }
            }
            .frame(height: fillsAvailableHeight ? nil : CGFloat(widget.inlineHeight))
            .frame(maxHeight: fillsAvailableHeight ? .infinity : nil)
            .clipShape(RoundedRectangle(cornerRadius: ScoutVisualStyle.radius / 2))
        }
        .modifier(ScoutPanel(secondary: true, verticalInset: ScoutVisualStyle.inset / 2))
        .background(ScoutWidgetPresentationAnchor(
            presentation: focusPresentation,
            playbackToCloseOnRemoval: closesPlaybackOnRemoval ? playback : nil
        ))
        .task(id: isActive ? widget : nil) {
            if isActive { await playback.load(widget) }
        }
        .onDisappear {
            if !focusOwnsWebView { playback.close() }
        }
        .onChange(of: isActive) { _, active in
            if !active {
                focusPresentation.dismiss()
                playback.close()
            }
        }
        .onChange(of: widget) { _, _ in focusPresentation.dismiss() }
        .onChange(of: scenePhase) { _, phase in
            if phase != .active { playback.mute() }
        }
        .onReceive(NotificationCenter.default.publisher(for: AVAudioSession.interruptionNotification)) { notification in
            if notification.userInfo?[AVAudioSessionInterruptionTypeKey] as? UInt == AVAudioSession.InterruptionType.began.rawValue {
                playback.mute()
            }
        }
        .onReceive(NotificationCenter.default.publisher(for: AVAudioSession.routeChangeNotification)) { notification in
            if notification.userInfo?[AVAudioSessionRouteChangeReasonKey] as? UInt == AVAudioSession.RouteChangeReason.oldDeviceUnavailable.rawValue {
                playback.mute()
            }
        }
        .onReceive(NotificationCenter.default.publisher(for: AVAudioSession.mediaServicesWereResetNotification)) { _ in
            playback.mute()
        }
    }

    @ViewBuilder
    private var widgetActions: some View {
        ScoutWidgetSoundButton(playback: playback)
            .buttonStyle(.borderless)
            .frame(minHeight: ScoutVisualStyle.controlMinimum)
        Button {
            expandWidget()
        } label: {
            Label("Expand Widget", systemImage: "arrow.up.left.and.arrow.down.right")
                .labelStyle(.iconOnly)
                .frame(width: ScoutVisualStyle.controlMinimum, height: ScoutVisualStyle.controlMinimum)
        }
        .buttonStyle(.borderless)
        .disabled(playback.session == nil || playback.failed)
    }

    private func expandWidget() {
        guard playback.session != nil, !playback.failed else { return }
        let ownership = $focusOwnsWebView
        focusPresentation.present(
            title: title, widget: widget, playback: playback, systemAccent: systemAccent
        ) { focused in
            ownership.wrappedValue = focused
        }
    }
}

struct ScoutWidgetThumbnail: View {
    let widget: ScoutSandboxWidget

    @Environment(\.colorScheme) private var colorScheme
    @State private var session: ScoutSandboxWebSession?
    @State private var image: UIImage?

    private struct RenderIdentity: Equatable {
        let widget: ScoutSandboxWidget
        let colorScheme: ColorScheme
    }

    var body: some View {
        GeometryReader { geometry in
            ZStack {
                if let session {
                    let width: CGFloat = 360
                    let height = max(240, CGFloat(widget.inlineHeight))
                    ScoutSandboxWebView(session: session, zoom: 1, scale: 1,
                                        fixedViewport: nil, framedFill: false,
                                        onViewportReady: { [weak session] in
                                            guard let session else { return }
                                            session.load(widget)
                                        })
                        .frame(width: width, height: height)
                        .scaleEffect(min(geometry.size.width / width, geometry.size.height / height))
                        .frame(width: geometry.size.width, height: geometry.size.height)
                } else if let image {
                    Image(uiImage: image).resizable().scaledToFit()
                } else {
                    Image(systemName: "square.stack.3d.up").foregroundStyle(.secondary)
                }
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity)
        }
        .allowsHitTesting(false)
        .accessibilityHidden(true)
        .task(id: RenderIdentity(widget: widget, colorScheme: colorScheme)) {
            guard !Task.isCancelled else { return }
            // Cached pixels belong to one document and appearance only.
            stopPreview()
            image = nil
            guard let preview = try? await ScoutSandboxWebSession.make(interactive: false) else { return }
            guard !Task.isCancelled else { preview.close(); return }
            preview.webView.overrideUserInterfaceStyle = colorScheme == .dark ? .dark : .light
            // Host-owned preview padding should reveal the surrounding card surface.
            preview.webView.backgroundColor = .clear
            preview.webView.scrollView.backgroundColor = .clear
            preview.webView.underPageBackgroundColor = .clear
            session = preview
            preview.onFailure = { [weak preview] in
                if let preview, session === preview { stopPreview() }
            }
            preview.onDocumentReady = { [weak preview] in
                guard let preview, session === preview else { return }
                Task { @MainActor [weak preview] in
                    // The navigation can finish before WebKit paints the child frame.
                    for _ in 0..<3 {
                        try? await Task.sleep(for: .milliseconds(180))
                        guard let preview, session === preview, preview.webView.window != nil else { return }
                        let config = WKSnapshotConfiguration()
                        config.snapshotWidth = 360
                        if let snapshot = try? await preview.webView.takeSnapshot(configuration: config),
                           Self.hasVisibleDetail(snapshot), session === preview {
                            image = snapshot
                            stopPreview()
                            return
                        }
                    }
                    if let preview, session === preview { stopPreview() }
                }
            }
            try? await Task.sleep(for: .seconds(5))
            if session === preview { stopPreview() }
        }
        .onDisappear { stopPreview() }
    }

    private func stopPreview() {
        let preview = session
        session = nil
        preview?.close()
    }

    private static func hasVisibleDetail(_ snapshot: UIImage) -> Bool {
        guard let image = snapshot.cgImage,
              let context = CGContext(data: nil, width: 16, height: 16, bitsPerComponent: 8,
                                      bytesPerRow: 64, space: CGColorSpaceCreateDeviceRGB(),
                                      bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue),
              let bytes = context.data?.assumingMemoryBound(to: UInt8.self) else { return false }
        context.draw(image, in: CGRect(x: 0, y: 0, width: 16, height: 16))
        return (1..<256).contains { pixel in
            (0..<4).contains { channel in
                abs(Int(bytes[4 * pixel + channel]) - Int(bytes[channel])) > 8
            }
        }
    }
}

// Library owns one presentation and one session from launch through dismissal.
// It does not move a chat row's WebView into a second UIKit controller.
struct ScoutLibraryWidgetSurface<Content: View>: View {
    var fillsScreen = false
    let done: () -> Void
    @ViewBuilder let content: () -> Content

    var body: some View {
        GeometryReader { geometry in
            let width = fillsScreen ? geometry.size.width : min(1080, geometry.size.width - 24)
            let height = fillsScreen ? geometry.size.height : geometry.size.height * 0.84
            ZStack {
                Color.black.opacity(0.35).ignoresSafeArea()
                    .contentShape(Rectangle())
                    .onTapGesture { if !fillsScreen { done() } }
                    .accessibilityHidden(true)
                content()
                    .frame(width: width, height: height)
                    .background(Color(uiColor: .systemBackground))
                    .clipShape(RoundedRectangle(cornerRadius: fillsScreen ? 0 : ScoutVisualStyle.radius))
                    .shadow(color: .black.opacity(fillsScreen ? 0 : 0.25), radius: ScoutVisualStyle.inset)
                    .accessibilityAddTraits(.isModal)
                    .accessibilityAction(.escape, done)
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity)
        }
    }
}

struct ScoutLibraryWidgetPlayer: View {
    let title: String
    let widget: ScoutSandboxWidget
    let isActive: Bool
    let orientationRestoration: ScoutLibraryOrientationRestoration
    let done: () -> Void
    @Environment(\.scenePhase) private var scenePhase
    @Environment(\.scoutSystemAccent) private var systemAccent
    @StateObject private var playback = ScoutWidgetPlayback()
    @State private var fillsScreen = false
    @State private var phoneFocused = false
    @State private var closed = false

    private func close() {
        closed = true
        playback.close()
        done()
    }

    var body: some View {
        ZStack {
            if UIDevice.current.userInterfaceIdiom == .phone {
                if playback.failed {
                    VStack {
                        ContentUnavailableView("Widget unavailable", systemImage: "exclamationmark.triangle")
                        ScoutWidgetCloseButton(action: close)
                    }
                } else if playback.session != nil {
                    ScoutLibraryPhoneFocus(title: title, widget: widget, playback: playback,
                                           systemAccent: systemAccent,
                                           orientationRestoration: orientationRestoration,
                                           onDismissRequested: { closed = true }) { focused in
                        phoneFocused = focused
                        if !focused { close() }
                    }
                } else {
                    ProgressView("Opening widget…")
                }
            } else {
                tabletPlayer
            }
        }
        .background(ScoutLibraryPlaybackLifetime(playback: playback))
        .task(id: isActive ? widget : nil) {
            if isActive, !closed {
                await playback.load(widget, soundOnLaunch: scenePhase == .active)
            }
        }
        // A full-screen phone host temporarily hides this owner without removing it.
        .onDisappear { if !phoneFocused { playback.close() } }
        .onChange(of: isActive) { _, active in if !active { close() } }
        .onChange(of: scenePhase) { _, phase in if phase != .active { playback.mute() } }
        .onReceive(NotificationCenter.default.publisher(for: AVAudioSession.interruptionNotification)) { notification in
            if notification.userInfo?[AVAudioSessionInterruptionTypeKey] as? UInt == AVAudioSession.InterruptionType.began.rawValue {
                playback.mute()
            }
        }
        .onReceive(NotificationCenter.default.publisher(for: AVAudioSession.routeChangeNotification)) { notification in
            if notification.userInfo?[AVAudioSessionRouteChangeReasonKey] as? UInt == AVAudioSession.RouteChangeReason.oldDeviceUnavailable.rawValue {
                playback.mute()
            }
        }
        .onReceive(NotificationCenter.default.publisher(for: AVAudioSession.mediaServicesWereResetNotification)) { _ in
            playback.mute()
        }
    }

    private var tabletPlayer: some View {
        ScoutLibraryWidgetSurface(fillsScreen: fillsScreen, done: close) {
            VStack(spacing: 0) {
                if !fillsScreen { tabletHeader }
                ScoutWidgetAudioNotice(notice: playback.audioNotice)
                GeometryReader { viewport in
                    let scale = max(1, min(2.5, viewport.size.width / 360,
                                           viewport.size.height / CGFloat(widget.inlineHeight)))
                    ScoutWidgetContent(playback: playback, showLoading: true, scale: scale)
                        .frame(maxWidth: .infinity, maxHeight: .infinity)
                }
            }
            .modifier(ScoutImmersiveControls(active: fillsScreen) {
                ScoutWidgetCloseButton(action: close)
                Spacer(minLength: 0)
                actions
            })
        }
    }

    private var tabletHeader: some View {
        ViewThatFits(in: .horizontal) {
            HStack {
                ScoutWidgetCloseButton(action: close)
                Text(title).font(.headline).lineLimit(1).frame(maxWidth: .infinity)
                actions
            }
            VStack {
                Text(title).font(.headline).lineLimit(2)
                HStack {
                    ScoutWidgetCloseButton(action: close)
                    Spacer()
                    actions
                }
            }
        }
        .modifier(ScoutWidgetHeaderStyle())
    }

    private var actions: some View {
        HStack(spacing: ScoutVisualStyle.gap) {
            ScoutWidgetSoundButton(playback: playback)
            Button { fillsScreen.toggle() } label: {
                Label(fillsScreen ? "Fit Widget" : "Fill Screen",
                      systemImage: fillsScreen ? "arrow.down.right.and.arrow.up.left" : "arrow.up.left.and.arrow.down.right")
                    .labelStyle(.iconOnly)
            }
            .accessibilityHint("In full screen, swipe down with two fingers to show controls")
            .help("Full-screen controls: swipe down with two fingers")
        }
    }
}

// The outer Library cover, not its nested landscape host, owns the final
// orientation restore. Requesting rotation while that cover is closing races
// UIKit's dismissal transition and can leave Library in landscape.
@MainActor
final class ScoutLibraryOrientationRestoration {
    private weak var window: UIWindow?
    private var previous: UIInterfaceOrientationMask?

    func capture(window: UIWindow?) {
        guard previous == nil, let window,
              window.traitCollection.userInterfaceIdiom == .phone else { return }
        self.window = window
        previous = window.windowScene?.effectiveGeometry.interfaceOrientation.mask
    }

    func restore() {
        guard let window, let scene = window.windowScene, let previous,
              var presenter = window.rootViewController else { return }
        self.window = nil
        self.previous = nil
        while let presented = presenter.presentedViewController { presenter = presented }
        let request = {
            guard var current = window.rootViewController else { return }
            while let presented = current.presentedViewController { current = presented }
            current.setNeedsUpdateOfSupportedInterfaceOrientations()
            // Let UIKit apply invalidation after the transition callback unwinds.
            DispatchQueue.main.async {
                scene.requestGeometryUpdate(.iOS(interfaceOrientations: previous))
            }
        }
        if let transition = presenter.transitionCoordinator,
           transition.animate(alongsideTransition: nil, completion: { _ in request() }) { return }
        request()
    }
}

// Wait for UIKit appearance before presenting; a SwiftUI task can run while
// the enclosing Library cover is still entering and cannot present a child yet.
private struct ScoutLibraryPhoneFocus: UIViewControllerRepresentable {
    let title: String
    let widget: ScoutSandboxWidget
    let playback: ScoutWidgetPlayback
    let systemAccent: Int
    let orientationRestoration: ScoutLibraryOrientationRestoration
    let onDismissRequested: () -> Void
    let onFocusChange: (Bool) -> Void

    func makeCoordinator() -> ScoutWidgetFocusPresentation { ScoutWidgetFocusPresentation() }

    func makeUIViewController(context: Context) -> ScoutLibraryPhoneFocusAnchor {
        let controller = ScoutLibraryPhoneFocusAnchor()
        controller.presentFocus = { [weak controller, presentation = context.coordinator] in
            guard let controller else { return }
            orientationRestoration.capture(window: controller.view.window)
            presentation.anchor = controller.view
            presentation.present(title: title, widget: widget, playback: playback,
                                 systemAccent: systemAccent, closePlaybackOnDismissal: true,
                                 onDismissRequested: onDismissRequested, onFocusChange: onFocusChange)
        }
        return controller
    }

    func updateUIViewController(_ controller: ScoutLibraryPhoneFocusAnchor, context: Context) {}

    static func dismantleUIViewController(_ controller: ScoutLibraryPhoneFocusAnchor,
                                          coordinator: ScoutWidgetFocusPresentation) {
        controller.presentFocus = nil
        coordinator.anchor = nil
        coordinator.dismiss(animated: false)
    }
}

private final class ScoutLibraryPhoneFocusAnchor: UIViewController {
    var presentFocus: (() -> Void)?

    override func viewDidAppear(_ animated: Bool) {
        super.viewDidAppear(animated)
        if let transition = transitionCoordinator,
           transition.animate(alongsideTransition: nil, completion: { [weak self] context in
               if !context.isCancelled { self?.presentOnce() }
           }) { return }
        presentOnce()
    }

    private func presentOnce() {
        guard viewIfLoaded?.window != nil else { return }
        let present = presentFocus
        presentFocus = nil // Returning from the player must never relaunch it.
        present?()
    }
}

private struct ScoutLibraryPlaybackLifetime: UIViewRepresentable {
    let playback: ScoutWidgetPlayback
    func makeCoordinator() -> ScoutWidgetPlayback { playback }
    func makeUIView(context: Context) -> UIView { UIView() }
    func updateUIView(_ uiView: UIView, context: Context) {}
    static func dismantleUIView(_ uiView: UIView, coordinator: ScoutWidgetPlayback) {
        // Removal is a cleanup boundary, independent of animation completion.
        coordinator.close()
    }
}

private struct ScoutFocusedWidget: View {
    let title: String
    let widget: ScoutSandboxWidget
    @ObservedObject var playback: ScoutWidgetPlayback
    let isFloating: Bool
    let done: () -> Void

    @Environment(\.scoutAccentTheme) private var accentTheme
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @State private var wantsFill = false
    @State private var phoneFitViewport: CGSize?

    var body: some View {
        instrument
            .tint(accentTheme.tint)
            .accessibilityAddTraits(.isModal)
            .accessibilityAction(.escape, done)
    }

    private var instrument: some View {
        GeometryReader { safe in
            let landscape = safe.size.width > safe.size.height
            let filling = landscape && wantsFill
            let framedFill = !isFloating && filling
            let gutter = isFloating && landscape && !filling ? ScoutVisualStyle.inset * 2 : 0

            GeometryReader { window in
                let viewport = filling ? window.size : safe.size
                let panelWidth = max(0, viewport.width - 2 * gutter)
                let panelHeight = max(0, viewport.height - 2 * gutter)
                let fittedCard = isFloating && !filling
                let fitHeight = min(CGFloat(widget.inlineHeight), max(0, panelHeight - 3 * ScoutVisualStyle.controlMinimum))
                let shape = RoundedRectangle(cornerRadius: fittedCard ? ScoutVisualStyle.radius : 0, style: .continuous)

                ZStack {
                    Color.black.opacity(fittedCard ? 0.35 : 0)
                        .accessibilityHidden(true)
                    VStack(spacing: 0) {
                        if !filling {
                            header(canFill: landscape)
                                .layoutPriority(1)
                        }
                        ScoutWidgetAudioNotice(notice: playback.audioNotice)
                        GeometryReader { content in
                            let scale = landscape ? landscapeScale(for: content.size) : 1
                            if !isFloating && !landscape {
                                ContentUnavailableView("Turn iPhone Sideways", systemImage: "iphone.landscape",
                                    description: Text("Rotate to play in landscape, or use Close widget to return."))
                                    .frame(maxWidth: .infinity, maxHeight: .infinity)
                            } else {
                                ScoutWidgetContent(
                                    playback: playback,
                                    scale: scale,
                                    fixedViewport: framedFill ? phoneFitViewport : nil,
                                    framedFill: framedFill
                                )
                            }
                        }
                        .onGeometryChange(for: CGSize.self, of: { $0.size }) { size in
                            guard !isFloating, landscape, !filling, size.width > 0, size.height > 0 else { return }
                            let scale = landscapeScale(for: size)
                            phoneFitViewport = CGSize(width: size.width / scale, height: size.height / scale)
                        }
                        .frame(height: isFloating && !landscape ? fitHeight : nil)
                    }
                    .frame(width: panelWidth)
                    .frame(height: isFloating && !landscape ? nil : panelHeight)
                    .background(Color(uiColor: .systemBackground), in: shape)
                    .clipShape(shape)
                    .overlay { shape.strokeBorder(Color(uiColor: .separator), lineWidth: fittedCard ? 1 : 0).allowsHitTesting(false) }
                    .modifier(ScoutImmersiveControls(active: filling, insets: safe.safeAreaInsets) {
                        doneButton
                        Spacer(minLength: 0)
                        actions(canFill: true, filling: true)
                    })
                    .shadow(color: .black.opacity(fittedCard ? 0.25 : 0), radius: ScoutVisualStyle.inset)
                    .frame(maxWidth: .infinity, maxHeight: .infinity)
                    .padding(filling ? EdgeInsets() : safe.safeAreaInsets)
                }
                .animation(reduceMotion ? nil : .easeInOut(duration: 0.22), value: filling)
            }
            .ignoresSafeArea(.container)
        }
    }

    private func landscapeScale(for size: CGSize) -> CGFloat {
        max(1, min(2.5, size.width / 320, size.height / CGFloat(widget.inlineHeight)))
    }

    private func header(canFill: Bool) -> some View {
        ViewThatFits(in: .horizontal) {
            HStack(spacing: ScoutVisualStyle.gap) {
                doneButton
                headerTitle
                actions(canFill: canFill, filling: false)
            }
            VStack(spacing: ScoutVisualStyle.gap) {
                HStack(spacing: ScoutVisualStyle.gap) {
                    doneButton
                    Spacer(minLength: 0)
                    actions(canFill: canFill, filling: false)
                }
                headerTitle
            }
        }
        .modifier(ScoutWidgetHeaderStyle())
    }

    private var doneButton: some View {
        ScoutWidgetCloseButton(action: done)
    }

    private var headerTitle: some View {
        Text(title)
            .font(.headline)
            .lineLimit(1)
            .frame(maxWidth: .infinity, minHeight: ScoutVisualStyle.controlMinimum)
            .allowsHitTesting(false)
            .accessibilityAddTraits(.isHeader)
    }

    private func actions(canFill: Bool, filling: Bool) -> some View {
        HStack(spacing: ScoutVisualStyle.gap) {
            ScoutWidgetSoundButton(playback: playback)
            if canFill {
                Button {
                    wantsFill.toggle()
                } label: {
                    Label(filling ? "Fit Widget" : "Fill Screen",
                          systemImage: filling ? "arrow.down.right.and.arrow.up.left" : "arrow.up.left.and.arrow.down.right")
                        .labelStyle(.iconOnly)
                }
                .accessibilityHint("In full screen, swipe down with two fingers to show controls")
                .help("Full-screen controls: swipe down with two fingers")
            }
        }
    }
}

private struct ScoutWidgetHeaderStyle: ViewModifier {
    func body(content: Content) -> some View {
        let header = content
            .padding(.horizontal, ScoutVisualStyle.inset)
            .padding(.vertical, ScoutVisualStyle.inset / 2)
            .controlSize(.large)
        if #available(iOS 26.0, *) {
            header.buttonStyle(.glass)
        } else {
            header.buttonStyle(.bordered).buttonBorderShape(.capsule)
        }
    }
}

private struct ScoutWidgetCloseButton: View {
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            Label("Close widget", systemImage: "xmark")
                .labelStyle(.iconOnly)
                .font(.body.weight(.semibold))
                .frame(width: 44, height: 44)
                .background(.ultraThinMaterial, in: Circle())
                .overlay { Circle().strokeBorder(.secondary.opacity(0.25), lineWidth: 0.5) }
                .contentShape(Circle())
        }
        .buttonStyle(.plain)
        .keyboardShortcut(.escape, modifiers: [])
    }
}

private struct ScoutWidgetSoundButton: View {
    @ObservedObject var playback: ScoutWidgetPlayback

    var body: some View {
        if ScoutSandboxWebSession.supportsAudio, playback.session != nil, !playback.failed {
            Button {
                playback.toggleSound()
            } label: {
                Label(playback.soundEnabled ? "Mute sound" : "Unmute sound",
                      systemImage: playback.soundEnabled ? "speaker.wave.2" : "speaker.slash")
                    .labelStyle(.iconOnly)
                    .font(.body)
                    // The complete visible circle belongs to the action, not
                    // an outer layout frame around a smaller glass button.
                    .frame(width: 44, height: 44)
                    .background(.ultraThinMaterial, in: Circle())
                    .overlay { Circle().strokeBorder(.secondary.opacity(0.25), lineWidth: 0.5) }
                    .contentShape(Circle())
            }
            .buttonStyle(.plain)
            .accessibilityValue(playback.soundEnabled ? Text("Sound on") : Text("Sound off"))
        }
    }
}

private struct ScoutWidgetAudioNotice: View {
    let notice: LocalizedStringKey?

    var body: some View {
        if let notice {
            Text(notice)
                .font(.footnote)
                .foregroundStyle(.secondary)
                .frame(maxWidth: .infinity)
                .padding(ScoutVisualStyle.inset / 2)
        }
    }
}

private struct ScoutWidgetContent: View {
    @ObservedObject var playback: ScoutWidgetPlayback
    var showLoading = false
    var zoom: CGFloat = 1
    var scale: CGFloat = 1
    var fixedViewport: CGSize?
    var framedFill = false

    var body: some View {
        if playback.failed {
            ContentUnavailableView("Widget unavailable", systemImage: "exclamationmark.triangle")
                .frame(maxWidth: .infinity, maxHeight: .infinity)
        } else if let session = playback.session {
            ScoutSandboxWebView(session: session, zoom: zoom, scale: scale,
                                fixedViewport: fixedViewport, framedFill: framedFill)
        } else if showLoading {
            ProgressView("Opening widget…")
                .frame(maxWidth: .infinity, maxHeight: .infinity)
        }
    }
}

private struct ScoutWidgetPresentationAnchor: UIViewRepresentable {
    let presentation: ScoutWidgetFocusPresentation
    let playbackToCloseOnRemoval: ScoutWidgetPlayback?

    struct Coordinator {
        let presentation: ScoutWidgetFocusPresentation
        let playbackToCloseOnRemoval: ScoutWidgetPlayback?
    }

    func makeCoordinator() -> Coordinator {
        Coordinator(presentation: presentation, playbackToCloseOnRemoval: playbackToCloseOnRemoval)
    }

    func makeUIView(context: Context) -> UIView {
        let anchor = UIView()
        anchor.isUserInteractionEnabled = false
        presentation.anchor = anchor
        return anchor
    }

    func updateUIView(_ uiView: UIView, context: Context) {}

    static func dismantleUIView(_ uiView: UIView, coordinator: Coordinator) {
        guard coordinator.presentation.anchor === uiView else { return }
        coordinator.presentation.anchor = nil
        // Library may remove the launch sheet before isActive reaches the player.
        // Actual removal must stop execution even while modal presentation is in flight.
        // Chat leaves this nil so rotation can recycle an inline row during focus.
        if let playback = coordinator.playbackToCloseOnRemoval {
            playback.close()
            coordinator.presentation.dismiss(animated: false)
        }
    }
}

@MainActor
private final class ScoutWidgetFocusPresentation {
    weak var anchor: UIView?
    private weak var host: ScoutWidgetFocusHost<AnyView>?
    private var onFocusChange: ((Bool) -> Void)?
    private var onDismissRequested: (() -> Void)?
    private weak var playbackToCloseOnDismissal: ScoutWidgetPlayback?
    private var restoresOrientationOnDismissal = true
    private var isPresenting = false
    private var dismissalRequested = false
    private var isDismissing = false

    func present(
        title: String, widget: ScoutSandboxWidget, playback: ScoutWidgetPlayback,
        systemAccent: Int, closePlaybackOnDismissal: Bool = false,
        onDismissRequested: (() -> Void)? = nil,
        onFocusChange: @escaping (Bool) -> Void
    ) {
        guard host == nil, let anchor, let window = anchor.window, let scene = window.windowScene,
              var presenter = window.rootViewController else { return }
        while let presented = presenter.presentedViewController { presenter = presented }
        guard let view = presenter.viewIfLoaded, view.window === window,
              anchor.isDescendant(of: view), !presenter.isBeingDismissed, !presenter.isBeingPresented else { return }
        let isFloating = window.traitCollection.userInterfaceIdiom != .phone
        let orientation = scene.effectiveGeometry.interfaceOrientation
        let landscape = UIApplication.shared.supportedInterfaceOrientations(for: window).intersection(.landscape)
        // The presented controller keeps this coordinator alive if the list
        // recycles the inline row while the phone rotates.
        let focus = ScoutFocusedWidget(
            title: title, widget: widget, playback: playback, isFloating: isFloating,
            done: { self.dismiss() }
        )
        let controller = ScoutWidgetFocusHost(rootView: AnyView(focus.environment(\.scoutSystemAccent, systemAccent)))
        controller.playback = playback
        controller.landscape = isFloating ? [] : landscape
        controller.previousOrientation = orientation
        controller.modalPresentationStyle = isFloating ? .overFullScreen : .fullScreen
        controller.view.backgroundColor = isFloating ? .clear : .systemBackground
        controller.view.accessibilityViewIsModal = true

        host = controller
        playbackToCloseOnDismissal = closePlaybackOnDismissal ? playback : nil
        restoresOrientationOnDismissal = !closePlaybackOnDismissal
        self.onFocusChange = onFocusChange
        self.onDismissRequested = onDismissRequested
        isPresenting = true
        onFocusChange(true)
        presenter.present(controller, animated: true) { [self] in
            isPresenting = false
            if dismissalRequested {
                dismiss(animated: false)
            } else if !controller.landscape.isEmpty, !scene.effectiveGeometry.interfaceOrientation.isLandscape {
                controller.setNeedsUpdateOfSupportedInterfaceOrientations()
                scene.requestGeometryUpdate(.iOS(interfaceOrientations: controller.landscape))
            }
        }
    }

    func dismiss(animated: Bool = true) {
        // Library dismissal ends execution immediately, including during entry.
        // Chat defaults to retaining playback so Done can return to its inline row.
        // Mark the Library owner terminal before session removal can make its
        // SwiftUI task reappear and load another player during host dismissal.
        let dismissalRequestedCallback = onDismissRequested
        onDismissRequested = nil
        dismissalRequestedCallback?()
        playbackToCloseOnDismissal?.close()
        guard let host, !isDismissing else { return }
        if isPresenting {
            dismissalRequested = true
            return
        }
        isDismissing = true
        if !restoresOrientationOnDismissal {
            // Stop advertising landscape-only support before UIKit evaluates
            // the Library cover's final orientation restoration request.
            host.landscape = []
            host.setNeedsUpdateOfSupportedInterfaceOrientations()
        }
        let presenter = host.presentingViewController
        let scene = host.view.window?.windowScene
        // Library immediately removes the enclosing cover next. Animating this
        // nested host first exposes that intermediate owner before rotation.
        // Chat retains its animated return to the inline player.
        host.dismiss(animated: animated && restoresOrientationOnDismissal) { [self] in
            if restoresOrientationOnDismissal, !host.landscape.isEmpty, let scene, let presenter,
               presenter.viewIfLoaded?.window?.windowScene === scene,
               scene.effectiveGeometry.interfaceOrientation != host.previousOrientation,
               let previous = host.previousOrientation.mask {
                presenter.setNeedsUpdateOfSupportedInterfaceOrientations()
                scene.requestGeometryUpdate(.iOS(interfaceOrientations: previous))
            }
            self.host = nil
            if anchor == nil { host.playback?.close() }
            isDismissing = false
            dismissalRequested = false
            let callback = onFocusChange
            onFocusChange = nil
            callback?(false)
        }
    }
}

private final class ScoutWidgetFocusHost<Content: View>: UIHostingController<Content> {
    weak var playback: ScoutWidgetPlayback?
    var landscape: UIInterfaceOrientationMask = []
    var previousOrientation: UIInterfaceOrientation = .unknown

    override var supportedInterfaceOrientations: UIInterfaceOrientationMask {
        landscape.isEmpty ? super.supportedInterfaceOrientations : landscape
    }

    override var preferredInterfaceOrientationForPresentation: UIInterfaceOrientation {
        guard !landscape.isEmpty else { return super.preferredInterfaceOrientationForPresentation }
        if previousOrientation.isLandscape, let mask = previousOrientation.mask, landscape.contains(mask) {
            return previousOrientation
        }
        return landscape.contains(.landscapeRight) ? .landscapeRight : .landscapeLeft
    }
}

private extension UIInterfaceOrientation {
    var mask: UIInterfaceOrientationMask? {
        switch self {
        case .portrait: .portrait
        case .portraitUpsideDown: .portraitUpsideDown
        case .landscapeLeft: .landscapeLeft
        case .landscapeRight: .landscapeRight
        default: nil
        }
    }
}

@MainActor
private final class ScoutWidgetPlayback: ObservableObject {
    @Published private(set) var session: ScoutSandboxWebSession?
    @Published private(set) var failed = false
    @Published private(set) var soundEnabled = false
    @Published private(set) var audioNotice: LocalizedStringKey?

    private var widget: ScoutSandboxWidget?
    private var loadID: UUID?
    private var pendingLaunchSound = false

    func load(_ widget: ScoutSandboxWidget, soundOnLaunch: Bool = false) async {
        if self.widget == widget, session != nil || failed || loadID != nil { return }
        close()
        self.widget = widget
        pendingLaunchSound = soundOnLaunch
        let id = UUID()
        loadID = id
        defer { if loadID == id { loadID = nil } }

        do {
            let session = try await ScoutSandboxWebSession.make()
            guard !Task.isCancelled, loadID == id else {
                session.close()
                return
            }
            session.onFailure = { [weak self] in self?.failed = true }
            session.onSoundDisabled = { [weak self] in self?.soundEnabled = false }
            session.onAudioFailure = { [weak self] in self?.audioUnavailable() }
            session.onUnsupportedAudio = { [weak self] in
                self?.audioNotice = "This widget uses an audio feature Scout doesn’t support."
            }
            self.session = session
            session.load(widget)
            // Only an explicit Library launch opts in. mute()/close() cancel
            // the request if the app becomes inactive while setup is awaiting.
            let enableAtLaunch = pendingLaunchSound
            pendingLaunchSound = false
            if enableAtLaunch, ScoutSandboxWebSession.supportsAudio { toggleSound() }
        } catch {
            if !Task.isCancelled, loadID == id { failed = true }
        }
    }

    func toggleSound() {
        guard let session else { return }
        if soundEnabled {
            mute()
        } else {
            do {
                try session.enableSound()
                soundEnabled = true
                audioNotice = nil
            } catch {
                audioUnavailable()
            }
        }
    }

    func mute() {
        pendingLaunchSound = false
        session?.disableSound()
        soundEnabled = false
    }

    func close() {
        pendingLaunchSound = false
        loadID = nil
        widget = nil
        session?.close()
        session = nil
        failed = false
        soundEnabled = false
        audioNotice = nil
    }

    private func audioUnavailable() {
        soundEnabled = false
        audioNotice = "Couldn’t start audio. Try Enable Sound again."
    }
}

private struct ScoutSandboxWebView: UIViewRepresentable {
    let session: ScoutSandboxWebSession
    let zoom: CGFloat
    let scale: CGFloat
    let fixedViewport: CGSize?
    let framedFill: Bool
    var onViewportReady: (() -> Void)? = nil

    func makeUIView(context: Context) -> Container {
        Container()
    }

    func updateUIView(_ container: Container, context: Context) {
        let webView = session.webView
        session.setFramedFill(framedFill)
        if webView.superview !== container.content {
            webView.frame = container.content.bounds
            webView.autoresizingMask = [.flexibleWidth, .flexibleHeight]
            container.content.addSubview(webView)
        }
        if webView.pageZoom != zoom { webView.pageZoom = zoom }
        webView.scrollView.contentInsetAdjustmentBehavior = fixedViewport == nil ? .automatic : .never
        container.widgetScale = scale
        container.fixedViewport = fixedViewport
        container.onViewportReady = onViewportReady
        container.setNeedsLayout()
    }

    static func dismantleUIView(_ container: Container, coordinator: ()) {
        // The other presentation may already own the view.
        container.content.subviews.forEach { $0.removeFromSuperview() }
    }

    final class Container: UIView {
        let content = UIView()
        var widgetScale: CGFloat = 1
        var fixedViewport: CGSize?
        var onViewportReady: (() -> Void)?
        private var reportedViewport = false

        init() {
            super.init(frame: .zero)
            clipsToBounds = true
            addSubview(content)
        }

        @available(*, unavailable)
        required init?(coder: NSCoder) { fatalError() }

        override func layoutSubviews() {
            super.layoutSubviews()
            guard bounds.width > 0, bounds.height > 0 else { return }

            let size: CGSize
            let scale: CGFloat
            if let fixedViewport {
                // Keep the Fit viewport so scaling does not reflow the widget.
                scale = min(bounds.width / fixedViewport.width, bounds.height / fixedViewport.height)
                // Give the web page the full available height at this scale.
                // Its content can then center inside a taller viewport.
                size = CGSize(width: fixedViewport.width, height: bounds.height / scale)
            } else {
                size = CGSize(width: bounds.width / widgetScale, height: bounds.height / widgetScale)
                scale = widgetScale
            }
            content.bounds.size = size
            content.center = CGPoint(x: bounds.midX, y: bounds.midY)
            content.transform = CGAffineTransform(scaleX: scale, y: scale)
            if !reportedViewport, window != nil, let ready = onViewportReady {
                reportedViewport = true
                ready()
            }
        }

        override func didMoveToWindow() {
            super.didMoveToWindow()
            if window != nil { setNeedsLayout() }
        }
    }
}

// Presentation-only chrome. Revealing it never reparents or reloads playback.
private struct ScoutImmersiveControls<Controls: View>: ViewModifier {
    let active: Bool
    var insets = EdgeInsets()
    @ViewBuilder let controls: () -> Controls
    @Environment(\.accessibilityVoiceOverEnabled) private var voiceOver
    @State private var revealed = false
    @State private var hintShown = false
    @State private var hintVisible = false
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    func body(content: Content) -> some View {
        content
            .background(ScoutControlsRevealGesture(enabled: active && !revealed && !voiceOver) {
                revealed = true
            })
            .overlay(alignment: .top) {
                if active && (revealed || voiceOver) {
                    HStack(spacing: ScoutVisualStyle.gap) {
                        controls()
                        if !voiceOver {
                            Button { revealed = false } label: {
                                Label("Hide controls", systemImage: "chevron.up").labelStyle(.iconOnly)
                            }
                            .accessibilityHint("Swipe down with two fingers to show controls again")
                        }
                    }
                    .padding(insets)
                    .modifier(ScoutWidgetHeaderStyle())
                }
            }
            .overlay(alignment: .bottom) {
                if active && hintVisible && !revealed && !voiceOver {
                    Text("Swipe down with two fingers for controls")
                        .font(.callout)
                        .multilineTextAlignment(.center)
                        .padding(.horizontal, 16)
                        .padding(.vertical, 10)
                        .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 12))
                        .padding(20)
                        .allowsHitTesting(false)
                        .accessibilityHidden(true)
                        .transition(.opacity)
                }
            }
            .task(id: active) {
                guard active, !hintShown, !voiceOver else { return }
                hintShown = true
                hintVisible = true
                do { try await Task.sleep(for: .seconds(4)) }
                catch { hintVisible = false; return }
                withAnimation(reduceMotion ? nil : .easeOut(duration: 0.3)) {
                    hintVisible = false
                }
            }
            .onChange(of: revealed) { _, shown in
                if shown { hintVisible = false }
            }
            .accessibilityAction(named: Text("Show player controls")) { revealed = true }
            .onChange(of: active) { _, _ in revealed = false }
    }
}

// Observe a deliberate two-finger swipe without stealing ordinary widget input.
// The window sees touches inside WKWebView; the delegate restricts observation
// to this player's bounds and the recognizer is removed with its owner.
private struct ScoutControlsRevealGesture: UIViewRepresentable {
    let enabled: Bool
    let reveal: () -> Void

    func makeCoordinator() -> Coordinator { Coordinator() }

    func makeUIView(context: Context) -> Anchor {
        let view = Anchor()
        view.isUserInteractionEnabled = false
        view.backgroundColor = .clear
        context.coordinator.anchor = view
        view.windowChanged = { [weak coordinator = context.coordinator] in coordinator?.attach() }
        return view
    }

    func updateUIView(_ view: Anchor, context: Context) {
        context.coordinator.reveal = reveal
        context.coordinator.swipe.isEnabled = enabled
        context.coordinator.attach()
    }

    static func dismantleUIView(_ view: Anchor, coordinator: Coordinator) {
        view.windowChanged = nil
        coordinator.swipe.view?.removeGestureRecognizer(coordinator.swipe)
        coordinator.reveal = nil
        coordinator.anchor = nil
    }

    final class Anchor: UIView {
        var windowChanged: (() -> Void)?
        override func didMoveToWindow() {
            super.didMoveToWindow()
            windowChanged?()
        }
    }

    final class Coordinator: NSObject, UIGestureRecognizerDelegate {
        weak var anchor: Anchor?
        var reveal: (() -> Void)?
        lazy var swipe: UISwipeGestureRecognizer = {
            let gesture = UISwipeGestureRecognizer(target: self, action: #selector(revealControls))
            gesture.direction = .down
            gesture.numberOfTouchesRequired = 2
            gesture.cancelsTouchesInView = false
            gesture.delaysTouchesBegan = false
            gesture.delaysTouchesEnded = false
            gesture.delegate = self
            return gesture
        }()

        func attach() {
            guard swipe.view !== anchor?.window else { return }
            swipe.view?.removeGestureRecognizer(swipe)
            anchor?.window?.addGestureRecognizer(swipe)
        }

        @objc private func revealControls() { reveal?() }

        func gestureRecognizer(_ gestureRecognizer: UIGestureRecognizer, shouldReceive touch: UITouch) -> Bool {
            guard let anchor, anchor.window != nil else { return false }
            return anchor.bounds.contains(touch.location(in: anchor))
        }

        func gestureRecognizer(_ gestureRecognizer: UIGestureRecognizer,
                               shouldRecognizeSimultaneouslyWith otherGestureRecognizer: UIGestureRecognizer) -> Bool {
            true
        }
    }
}
