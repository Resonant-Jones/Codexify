import SwiftUI
import Network

struct TaskNav: Hashable {
    let taskId: String
    let threadId: Int
}

struct DocumentDetailNav: Hashable {
    let documentId: String
}

private struct ThreadNav {
    let id: Int
    let title: String?
}

private let ScoutThreadRenamedNotification = Notification.Name("ScoutThreadRenamedNotification")

struct GuardianChatView: View {
    @AppStorage("scout.activeEndpointProfile") private var storedProfileData: Data = Data()
    @AppStorage("scout.accountSessionGeneration") private var accountGeneration = 0
    @Environment(\.dynamicTypeSize) private var textSize
    @Environment(\.scoutAccentTheme) private var accentTheme
    @Environment(\.colorSchemeContrast) private var contrast
    @Environment(\.scoutOpenAuxiliary) private var openAuxiliary
    @FocusState private var searchFocused: Bool
    @State private var selectedThread: ThreadNav?
    @State private var navigation = ScoutNavigationState()
    @State private var navigationPath = NavigationPath()
    @State private var dockOrder: [ScoutDockShortcut] = []
    @State private var keyboardVisible = false
    @State private var showDockEditor = false
    @State private var isNavigationExpanded = false
    @AccessibilityFocusState private var historyButtonFocused: Bool
    @AccessibilityFocusState private var sidebarCloseFocused: Bool
    @StateObject private var conversation = ScoutConversationState()
    @StateObject private var composer = ScoutComposerFlow()
    @StateObject private var shortcutRouter = ScoutShortcutRouter.shared
    @State private var shortcutConflict: ScoutShortcutRouter.Request?
    @State private var showShortcutConflict = false
    @State private var shortcutError: String?
    @State private var shortcutProjectName: String?
    @State private var shortcutLibraryItem: ScoutLibraryReference?
    @State private var threads: [ScoutChatThreadSummary]?
    @State private var projects: [ScoutProject]?
    @State private var selectedProjectID: Int?
    @State private var searchText = ""
    @State private var source = "all"
    @State private var projectsError: String?
    @State private var showNewProject = false
    @State private var newProjectName = ""
    @State private var projectCreateError: String?
    @State private var isCreatingProject = false
    @State private var message: String?
    @State private var keychainError: String?
    @State private var isLoading = false
    @State private var isNewThread = false
    @State private var draftID = UUID()
    @State private var draftProjectID: Int?

    private let keychainStore = ScoutKeychainStore()

    var body: some View {
        GeometryReader { geometry in
            ZStack(alignment: .leading) {
                NavigationStack(path: $navigationPath) {
                    workspaceContent
                        .modifier(ScoutAdaptiveContentFrame(availableWidth: geometry.size.width))
                        .modifier(ScoutCanvas())
                        .safeAreaInset(edge: .bottom, spacing: 0) {
                            if navigationPath.isEmpty && !keyboardVisible && !dockOrder.isEmpty {
                                dock
                            }
                        }
                        .navigationBarTitleDisplayMode(.inline)
                        .toolbarBackground(.regularMaterial, for: .navigationBar)
                        .toolbarBackground(.visible, for: .navigationBar)
                        .toolbar {
                            ToolbarItem(placement: .topBarLeading) {
                                Button("Show sidebar", systemImage: "sidebar.left") { openSidebar() }
                                    .accessibilityFocused($historyButtonFocused)
                            }
                            ScoutAuxiliaryMenu()
                        }
                        .navigationDestination(for: TaskNav.self) { nav in
                            TaskEventsView(taskId: nav.taskId, threadId: nav.threadId, conversation: conversation)
                        }
                        .navigationDestination(for: DocumentDetailNav.self) { nav in
                            DocumentDetailView(documentId: nav.documentId)
                        }
                        .sheet(isPresented: $showNewProject) {
                            NavigationStack {
                                Form {
                                    TextField("Project name", text: $newProjectName)
                                    if let error = projectCreateError { Text(error).foregroundStyle(.red) }
                                    Button("Create") { Task { await createProject() } }
                                        .disabled(newProjectName.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty || isCreatingProject)
                                    Button("Cancel", role: .cancel) {
                                        showNewProject = false; projectCreateError = nil
                                    }
                                }.navigationTitle("New Project")
                            }
                        }
                }
                .allowsHitTesting(!navigation.isSidebarOpen)
                .accessibilityHidden(navigation.isSidebarOpen)

                if navigation.isSidebarOpen {
                    Color.black.opacity(0.4)
                        .ignoresSafeArea()
                        .contentShape(Rectangle())
                        .onTapGesture { closeSidebar() }
                        .accessibilityHidden(true)
                    historyPanel(bottomInset: geometry.safeAreaInsets.bottom)
                        .frame(width: min(330, geometry.size.width * 0.82) - ScoutVisualStyle.inset / 2)
                        .frame(height: geometry.size.height + geometry.safeAreaInsets.bottom - ScoutVisualStyle.inset / 2,
                               alignment: .top)
                        .frame(maxHeight: .infinity, alignment: .top)
                        .background {
                            GeometryReader { panel in
                                // Extend only the surface; content retains its safe-area layout.
                                let padding = ScoutVisualStyle.inset / 2
                                ScoutDrawerSurface()
                                    .frame(width: panel.size.width + padding,
                                           height: panel.size.height + geometry.safeAreaInsets.top
                                               + padding)
                                    .offset(x: -padding, y: -geometry.safeAreaInsets.top - padding)
                                    .allowsHitTesting(false)
                            }
                        }
                        .padding(ScoutVisualStyle.inset / 2)
                        .frame(height: geometry.size.height, alignment: .top)
                        .simultaneousGesture(sidebarDismissGesture)
                }
            }
            .simultaneousGesture(sidebarOpenGesture)
        }
        .task { await loadThreads() }
        .sheet(isPresented: $showDockEditor) { ScoutDockEditor() }
        .onAppear { reloadDock() }
        .onChange(of: storedProfileData) { _, _ in reloadDock() }
        .onChange(of: accountGeneration) { _, _ in reloadDock() }
        .onReceive(NotificationCenter.default.publisher(for: UserDefaults.didChangeNotification)) { _ in reloadDock() }
        .onReceive(NotificationCenter.default.publisher(for: UIResponder.keyboardWillShowNotification)) { _ in keyboardVisible = true }
        .onReceive(NotificationCenter.default.publisher(for: UIResponder.keyboardWillHideNotification)) { _ in keyboardVisible = false }
        .task(id: shortcutRouter.pending?.id) { handleShortcut() }
        .sheet(item: $shortcutLibraryItem) { reference in
            if let context = try? ScoutThreadActionContext.selected(), context.scope == reference.scope {
                switch reference.item {
                case .resource(let resource):
                    ScoutLibraryPreview(resource: resource, service: context.library())
                case .widget(let widget):
                    ScoutSavedWidgetLaunch(widget: widget, service: ScoutSavedWidgets(transport: context.library()))
                }
            } else {
                ContentUnavailableView("Library item unavailable", systemImage: "books.vertical")
            }
        }
        .onChange(of: composer.phase) { _, _ in handleShortcut() }
        .alert("Replace your current draft?", isPresented: $showShortcutConflict, presenting: shortcutConflict) { request in
            Button("Keep Current Draft", role: .cancel) { shortcutConflict = nil; handleShortcut() }
            Button("Replace Draft", role: .destructive) {
                shortcutConflict = nil
                applyShortcut(request)
                handleShortcut()
            }
        } message: { _ in
            Text("The shortcut will open a different destination or fill the composer with new text.")
        }
        .onReceive(NotificationCenter.default.publisher(for: ScoutThreadRenamedNotification)) { _ in
            Task { await loadThreads() }
        }
        .onChange(of: navigation.sidebarTab) { _, _ in searchText = "" }
        .alert("Unable to Open Shortcut", isPresented: Binding(
            get: { shortcutError != nil }, set: { if !$0 { shortcutError = nil } }
        )) {
            Button("OK") { shortcutError = nil }
        } message: {
            Text(shortcutError ?? "")
        }
    }

    private var workspaceContent: some View {
        ZStack {
            routeLayer(.guardian) { conversationPane }
            if navigation.visitedRoutes.contains(.feed) {
                routeLayer(.feed) { ActivityStreamView() }
            }
            if navigation.visitedRoutes.contains(.library) {
                routeLayer(.library) { ArtifactsView(isActive: navigation.selectedRoute == .library) }
            }
            if navigation.visitedRoutes.contains(.spaces) {
                routeLayer(.spaces) { SpacesView() }
            }
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .navigationTitle(navigation.selectedRoute == .guardian ? "" : navigation.selectedRoute.title)
    }

    private func routeLayer<Content: View>(_ route: ScoutAppRoute, @ViewBuilder content: () -> Content) -> some View {
        content()
            .opacity(navigation.selectedRoute == route ? 1 : 0)
            .allowsHitTesting(navigation.selectedRoute == route)
            .accessibilityHidden(navigation.selectedRoute != route)
    }

    private var airReadOnly: Bool {
        guard let profile = try? JSONDecoder().decode(ScoutEndpointProfile.self, from: storedProfileData) else { return false }
        return profile.authenticationMode == .remoteSession && ScoutAirAccountConfiguration.isAir(profile)
    }

    @ViewBuilder
    private var conversationPane: some View {
        if isNewThread && !airReadOnly {
            let selectedDraftID = draftID
            DraftThreadView(projectID: draftProjectID,
                projectName: projects?.first(where: { $0.id == draftProjectID })?.name ?? shortcutProjectName ?? "General",
                composer: composer,
                isDraftCurrent: { isNewThread && draftID == selectedDraftID },
                onCreated: { id, title in
                    openCreatedThread(id, title: title, draftID: selectedDraftID)
                })
                .id(selectedDraftID)
        } else if let thread = selectedThread {
            ThreadMessagesView(threadId: thread.id, threadTitle: thread.title, conversation: conversation,
                               composer: composer, isActive: navigation.selectedRoute == .guardian, airReadOnly: airReadOnly)
                .id(thread.id)
        } else {
            ContentUnavailableView {
                Label("Choose a conversation", systemImage: "bubble.left.and.bubble.right")
            } description: {
                Text("Select a thread from your conversation history.")
            } actions: {
                Button("Show conversations") { openSidebar() }
                    .buttonStyle(.bordered)

                if !storedProfileData.isEmpty && !airReadOnly {
                    Button("New Thread") { startNewThread() }
                        .buttonStyle(.bordered)
                        .disabled(projects == nil || isLoading)
                }
            }
        }
    }

    private func historyPanel(bottomInset: CGFloat) -> some View {
        VStack(alignment: .leading, spacing: 0) {
            sidebarHeader
            Divider().padding(.horizontal, ScoutVisualStyle.inset)
            ScrollView {
                LazyVStack(alignment: .leading, spacing: ScoutVisualStyle.inset / 2) {
                    if isNavigationExpanded { sidebarNavigation }
                    sidebarTabs
                        .frame(maxWidth: textSize.isAccessibilitySize ? .infinity : 220)
                        .frame(maxWidth: .infinity)
                        .padding(.top, ScoutVisualStyle.inset / 2)
                    let searchShape = RoundedRectangle(
                        cornerRadius: CGFloat(CodexifyDesignTokens.Semantic.microRadius.logicalUnits),
                        style: .continuous
                    )
                    HStack(spacing: ScoutVisualStyle.inset / 2) {
                        Image(systemName: "magnifyingglass")
                            .foregroundStyle(.secondary)
                            .accessibilityHidden(true)
                        TextField(navigation.sidebarTab == .threads ? "Search threads…" : "Search projects…", text: $searchText)
                            .textFieldStyle(.plain)
                            .autocorrectionDisabled()
                            .focused($searchFocused)
                    }
                    .padding(.horizontal, ScoutVisualStyle.inset)
                    .frame(minHeight: ScoutVisualStyle.controlMinimum)
                    .background(Color(uiColor: .secondarySystemBackground), in: searchShape)
                    .overlay {
                        searchShape.strokeBorder(searchFocused ? accentTheme.tint : sidebarSeparator)
                    }
                    if !storedProfileData.isEmpty || navigation.sidebarTab == .threads {
                        HStack(spacing: ScoutVisualStyle.inset / 2) {
                            if !storedProfileData.isEmpty && !airReadOnly {
                                Button("New Thread", systemImage: "square.and.pencil") {
                                    startNewThread()
                                }
                                .labelStyle(.iconOnly)
                                .disabled(projects == nil || isLoading)
                            }

                            if navigation.sidebarTab == .threads {
                                sidebarProjectMenu
                            } else {
                                Spacer(minLength: 0)
                            }

                            if !storedProfileData.isEmpty {
                                Button("Refresh Threads", systemImage: "arrow.clockwise") {
                                    Task { await loadThreads() }
                                }
                                .labelStyle(.iconOnly)
                                .disabled(isLoading)
                            }
                        }
                        .buttonStyle(.borderless)
                        .frame(minHeight: ScoutVisualStyle.controlMinimum)
                    }
                    if navigation.sidebarTab == .threads {
                        sourceFilter
                    }
                    if isLoading { ProgressView("Loading sidebar…") }
                    if let keychainError { GuardianStatusRow(title: "Unable to load sidebar", detail: keychainError, error: true) }
                    if let projectsError { Text(projectsError).font(.caption).foregroundStyle(.secondary) }
                    if let message { Text(message).font(.caption).foregroundStyle(.secondary) }
                    if storedProfileData.isEmpty {
                        Text("Set up a connection in Settings to load conversations.").font(.subheadline).foregroundStyle(.secondary)
                    } else if navigation.sidebarTab == .threads, let threads {
                        let visible =
                            projects == nil
                            ? ScoutSidebarThreadFilter.withoutProjects(threads, source: source, searchText: searchText)
                            : visibleThreads(threads)
                        if projects == nil {
                            Text("Showing threads without project grouping because projects could not be loaded.")
                                .font(.caption).foregroundStyle(.secondary)
                        }
                        if visible.isEmpty && !isLoading {
                            Text(searchText.isEmpty ? "No threads in this project and source." : "No matching threads.").foregroundStyle(.secondary)
                        }
                        ForEach(visible, id: \.id) { thread in
                            if let id = thread.id {
                                let selected = selectedThread?.id == id
                                Button {
                                    selectThread(id, title: thread.title)
                                } label: {
                                    GuardianThreadRow(thread: thread, compact: true, selected: selected)
                                }.buttonStyle(.plain).accessibilityAddTraits(selected ? .isSelected : [])
                            }
                        }
                    } else if navigation.sidebarTab == .projects {
                        if let projects {
                            let query = searchText.trimmingCharacters(in: .whitespacesAndNewlines)
                            let visible = projects.filter { $0.archived_at == nil && (query.isEmpty || $0.name.localizedCaseInsensitiveContains(query)) }
                            if visible.isEmpty && !isLoading { Text("No matching projects.").foregroundStyle(.secondary) }
                            ForEach(visible) { project in
                                Button {
                                    selectProject(project.id); searchText = ""; navigation.sidebarTab = .threads
                                } label: {
                                    projectTile(project, selected: project.id == selectedProjectID)
                                }
                                .buttonStyle(.plain)
                                .accessibilityAddTraits(project.id == selectedProjectID ? .isSelected : [])
                                .disabled(isNewThread && composer.isWorking)
                            }
                        }
                        if !airReadOnly {
                            Button {
                                closeSidebar()
                                showNewProject = true
                            } label: {
                                Label("New Project", systemImage: "plus.circle")
                            }.disabled(isLoading || (isNewThread && composer.isWorking))
                        }
                    }
                }
                .padding(.vertical, ScoutVisualStyle.inset)
                .padding(.leading, 2)
                .padding(.trailing, 8)
            }
            .contentMargins(.bottom, bottomInset, for: .scrollContent)
        }
        .clipShape(RoundedRectangle(cornerRadius: ScoutVisualStyle.radius, style: .continuous))
        .accessibilityElement(children: .contain)
        .accessibilityLabel("Application navigation and conversations")
        .accessibilityAction(.escape) { closeSidebar() }
        .onAppear { sidebarCloseFocused = true }
    }

    private var sidebarSeparator: Color {
        contrast == .increased ? .primary : Color(uiColor: .separator)
    }

    private var sidebarHeader: some View {
        ZStack(alignment: .trailing) {
            Button {
                isNavigationExpanded.toggle()
            } label: {
                Image("CodexifyMark")
                    .renderingMode(.template)
                    .resizable()
                    .scaledToFit()
                    .frame(width: 42.4, height: 42.4)
                    .frame(width: ScoutVisualStyle.controlMinimum, height: ScoutVisualStyle.controlMinimum)
                    .contentShape(Rectangle())
            }
            .accessibilityLabel(isNavigationExpanded ? "Collapse application navigation" : "Expand application navigation")
            .accessibilityValue(isNavigationExpanded ? "Expanded" : "Collapsed")
            .frame(maxWidth: .infinity)
            Button("Close sidebar", systemImage: "xmark") { closeSidebar() }
                .labelStyle(.iconOnly)
                .frame(width: ScoutVisualStyle.controlMinimum, height: ScoutVisualStyle.controlMinimum)
                .accessibilityFocused($sidebarCloseFocused)
        }
        .buttonStyle(.plain)
        .padding(.horizontal, ScoutVisualStyle.inset)
        .padding(.top, ScoutVisualStyle.inset)
        .padding(.bottom, ScoutVisualStyle.inset / 2)
    }

    private var sidebarNavigation: some View {
        VStack(alignment: .leading, spacing: ScoutVisualStyle.inset / 2) {
            ForEach(ScoutAppRoute.allCases) { route in
                Button {
                    if !navigationPath.isEmpty { navigationPath.removeLast(navigationPath.count) }
                    navigation.activate(.route(route))
                    closeSidebar()
                } label: {
                    HStack(spacing: ScoutVisualStyle.inset / 2) {
                        Image(systemName: route.systemImage)
                            .frame(width: ScoutVisualStyle.inset * 1.5)
                            .accessibilityHidden(true)
                        Text(route.title)
                    }
                        .font(.subheadline.weight(.semibold))
                        .frame(maxWidth: .infinity, minHeight: ScoutVisualStyle.controlMinimum, alignment: .leading)
                        .padding(.horizontal, ScoutVisualStyle.inset)
                        .modifier(ScoutSidebarSelection(
                            shape: RoundedRectangle(cornerRadius: ScoutVisualStyle.radius, style: .continuous),
                            selected: navigation.selectedRoute == route
                        ))
                        .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .accessibilityAddTraits(navigation.selectedRoute == route ? .isSelected : [])
            }
            Divider()
            Button {
                closeSidebar()
                openAuxiliary(.settings)
            } label: {
                HStack(spacing: ScoutVisualStyle.inset / 2) {
                    Image(systemName: "slider.horizontal.3")
                        .frame(width: ScoutVisualStyle.inset * 1.5)
                        .accessibilityHidden(true)
                    Text("Settings")
                }
                .frame(maxWidth: .infinity, minHeight: ScoutVisualStyle.controlMinimum, alignment: .leading)
                .padding(.horizontal, ScoutVisualStyle.inset)
                .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
        }
        .accessibilityElement(children: .contain)
        .accessibilityLabel("Application destinations")
    }

    private var sidebarTabs: some View {
        let layout =
            textSize.isAccessibilitySize
            ? AnyLayout(VStackLayout(spacing: 2))
            : AnyLayout(HStackLayout(spacing: 2))
        return layout {
            sidebarTabButton("Threads", value: .threads)
            sidebarTabButton("Projects", value: .projects)
        }
        .padding(2)
        .background(
            Color.primary.opacity(0.08),
            in: RoundedRectangle(cornerRadius: ScoutVisualStyle.radius, style: .continuous)
        )
        .accessibilityElement(children: .contain)
        .accessibilityLabel("Browse")
    }

    private var sidebarProjectMenu: some View {
        Menu {
            Button("General") { selectProject(generalProject?.id) }
            ForEach((projects ?? []).filter { !$0.isGeneral && $0.archived_at == nil }) { project in
                Button(project.name) { selectProject(project.id) }
            }
        } label: {
            HStack(spacing: ScoutVisualStyle.inset / 2) {
                Text(selectedProjectName)
                    .lineLimit(1)
                    .truncationMode(.tail)
                Image(systemName: "chevron.down")
                    .font(.caption.weight(.semibold))
                    .fixedSize()
            }
            .frame(maxWidth: .infinity, minHeight: ScoutVisualStyle.controlMinimum)
            .contentShape(Rectangle())
        }
        .menuIndicator(.hidden)
        .accessibilityLabel("Project")
        .accessibilityValue(Text(selectedProjectName))
        .disabled(projects == nil || (isNewThread && composer.isWorking))
    }

    private func projectTile(_ project: ScoutProject, selected: Bool) -> some View {
        let shape = RoundedRectangle(cornerRadius: ScoutVisualStyle.radius, style: .continuous)
        return HStack(spacing: ScoutVisualStyle.inset) {
            Image(systemName: "folder").accessibilityHidden(true)
            Text(verbatim: project.name).fixedSize(horizontal: false, vertical: true)
            Spacer(minLength: 0)
            if selected { Image(systemName: "checkmark").accessibilityHidden(true) }
        }
        .font(.body.weight(.semibold))
        .padding(.horizontal, ScoutVisualStyle.inset)
        .padding(.vertical, ScoutVisualStyle.inset / 2)
        .frame(maxWidth: .infinity, minHeight: ScoutVisualStyle.controlMinimum + ScoutVisualStyle.inset,
               alignment: .leading)
        .background(Color.primary.opacity(0.04), in: shape)
        .modifier(ScoutSidebarSelection(shape: shape, selected: selected))
        .contentShape(Rectangle())
    }

    @ViewBuilder
    private var sourceFilter: some View {
        if textSize.isAccessibilitySize {
            Picker("Source", selection: $source) {
                Text("All").tag("all")
                Text("Codexify").tag("codexify")
                Text("ChatGPT").tag("openai")
                Text("Claude").tag("anthropic")
            }
        } else {
            HStack(spacing: 0) {
                Text("SOURCE")
                    .font(.caption2.weight(.semibold))
                    .tracking(1)
                    .foregroundStyle(.secondary)
                    .padding(.leading, ScoutVisualStyle.inset / 2)
                Spacer(minLength: 0)
                sourceButton("All", value: "all", image: nil)
                sourceButton("Codexify", value: "codexify", image: "CodexifyMark")
                sourceButton("ChatGPT", value: "openai", image: "OpenAIMark")
                sourceButton("Claude", value: "anthropic", image: "AnthropicMark")
            }
            .padding(ScoutVisualStyle.inset / 3)
            .background(Color.primary.opacity(0.06), in: Capsule())
            .overlay(Capsule().strokeBorder(sidebarSeparator))
            .accessibilityElement(children: .contain)
            .accessibilityLabel("Conversation source")
        }
    }

    private func sourceButton(_ title: String, value: String, image: String?) -> some View {
        let selected = source == value
        return Button {
            source = value
        } label: {
            Group {
                if let image {
                    Image(image).renderingMode(.template).resizable().scaledToFit()
                        .frame(width: ScoutVisualStyle.inset * 1.5, height: ScoutVisualStyle.inset * 1.5)
                } else {
                    Text(title).font(.caption.weight(.semibold))
                }
            }
            .frame(width: ScoutVisualStyle.controlMinimum, height: ScoutVisualStyle.controlMinimum)
            .modifier(ScoutSidebarSelection(shape: Capsule(), selected: selected))
            .contentShape(Capsule())
        }
        .buttonStyle(.plain)
        .accessibilityLabel(title)
        .accessibilityAddTraits(selected ? .isSelected : [])
    }

    private func sidebarTabButton(_ title: String, value: ScoutNavigationState.SidebarTab) -> some View {
        let selected = navigation.sidebarTab == value
        return Button(title) { navigation.sidebarTab = value }
            .font(.subheadline.weight(.semibold))
            .frame(maxWidth: .infinity, minHeight: ScoutVisualStyle.controlMinimum)
            .modifier(ScoutSidebarSelection(shape: Capsule(), selected: selected))
            .contentShape(Capsule())
            .buttonStyle(.plain)
            .accessibilityAddTraits(selected ? .isSelected : [])
    }

    private var sidebarOpenGesture: some Gesture {
        DragGesture(minimumDistance: ScoutVisualStyle.inset)
            .onEnded { gesture in
                let movement = gesture.translation
                if ScoutSidebarGesture.opens(isOpen: navigation.isSidebarOpen, startX: gesture.startLocation.x,
                                             horizontal: movement.width, vertical: movement.height,
                                             edgeWidth: ScoutVisualStyle.inset * 2,
                                             minimumDistance: ScoutVisualStyle.controlMinimum) {
                    openSidebar()
                }
            }
    }

    private var sidebarDismissGesture: some Gesture {
        DragGesture(minimumDistance: ScoutVisualStyle.inset)
            .onEnded { gesture in
                let movement = gesture.translation
                if ScoutSidebarGesture.dismisses(horizontal: movement.width, vertical: movement.height,
                                                 minimumDistance: ScoutVisualStyle.controlMinimum) {
                    closeSidebar()
                }
            }
    }

    private func openSidebar() {
        navigation.isSidebarOpen = true
    }

    private func reloadDock() {
        dockOrder = ScoutDockPreferences.standard.load().order
    }

    private var dock: some View {
        HStack(spacing: ScoutVisualStyle.gap) {
            ForEach(dockOrder) { shortcut in
                Button { activateDockShortcut(shortcut) } label: {
                    VStack(spacing: 2) {
                        Image(systemName: shortcut.systemImage).font(.title3)
                    }
                    .frame(maxWidth: .infinity, minHeight: ScoutVisualStyle.controlMinimum)
                    .foregroundStyle(shortcut.isSelected(in: navigation) ? accentTheme.tint : Color.primary)
                    .background {
                        if shortcut.isSelected(in: navigation) {
                            Capsule().fill(accentTheme.tint.opacity(0.15))
                        }
                    }
                }
                .buttonStyle(.plain)
                .accessibilityLabel(shortcut.title)
                .accessibilityAddTraits(shortcut.isSelected(in: navigation) ? .isSelected : [])
            }
        }
        .padding(.top, 4)
        .contentShape(Rectangle())
        .onLongPressGesture { showDockEditor = true }
        .accessibilityAction(named: "Customize Dock") { showDockEditor = true }
        .frame(maxWidth: 760)
        .padding(.horizontal, 16)
        .frame(maxWidth: .infinity)
        .background { accentTheme.readingBackground.ignoresSafeArea(.container, edges: .bottom) }
    }

    /// Dock activation shares the live navigation owner. Its route actions do
    /// not clear NavigationStack, transcript, draft, project, or task state.
    private func activateDockShortcut(_ shortcut: ScoutDockShortcut) {
        guard shortcut.isEligible else { return }
        let sidebarWasOpen = navigation.isSidebarOpen
        navigation.activate(shortcut)
        if sidebarWasOpen && !navigation.isSidebarOpen {
            closeSidebar()
        }
    }

    private func closeSidebar() {
        navigation.isSidebarOpen = false
        searchFocused = false
        historyButtonFocused = true
    }

    private func handleShortcut() {
        guard shortcutConflict == nil, !composer.isWorking,
              let id = shortcutRouter.pending?.id, let request = shortcutRouter.take(id) else { return }
        guard request.scope == (try? ScoutThreadActionContext.selected().scope) else {
            shortcutError = "The Scout account or connection changed. Run the shortcut again on the selected connection."
            return
        }

        if !composer.draft.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
            switch request.destination {
            case .thread(let thread) where !isNewThread && selectedThread?.id == thread.threadID:
                break
            case .library:
                break
            case .task(let thread, _) where !isNewThread && selectedThread?.id == thread.threadID:
                break
            default:
                shortcutConflict = request
                showShortcutConflict = true
                return
            }
        }
        applyShortcut(request)
    }

    private func applyShortcut(_ request: ScoutShortcutRouter.Request) {
        guard let context = try? ScoutThreadActionContext.selected(), request.scope == context.scope else {
            shortcutError = "The Scout account or connection changed. Run the shortcut again on the selected connection."
            return
        }

        switch request.destination {
        case .thread(let thread):
            selectThread(thread.threadID, title: thread.title)
        case .task(let thread, let taskID):
            selectThread(thread.threadID, title: thread.title)
            navigationPath.append(TaskNav(taskId: taskID, threadId: thread.threadID))
        case .project(let project):
            composer.select(nil)
            selectedThread = nil
            isNewThread = false
            if !navigationPath.isEmpty { navigationPath.removeLast(navigationPath.count) }
            selectProject(project.project.id)
            shortcutProjectName = project.project.name
            navigation.selectedRoute = .guardian
            navigation.sidebarTab = .threads
            searchText = ""
            openSidebar()
        case .library(let reference):
            if !navigationPath.isEmpty { navigationPath.removeLast(navigationPath.count) }
            let sidebarWasOpen = navigation.isSidebarOpen
            navigation.activate(.route(.library))
            if sidebarWasOpen { closeSidebar() }
            shortcutLibraryItem = reference
        case .draft(let text, let thread, let project):
            guard !airReadOnly else {
                shortcutError = "This Air connection supports reading existing conversations."
                return
            }
            if let thread {
                selectThread(thread.threadID, title: thread.title)
                composer.select(.init(connection: .init(endpoint: context.endpoint), threadID: thread.threadID,
                                      accountGeneration: accountGeneration))
            } else {
                isNewThread = false
                selectProject(project?.project.id ?? generalProject?.id)
                startNewThread()
                shortcutProjectName = project?.project.name
                composer.select(.init(connection: .init(endpoint: context.endpoint), threadID: nil,
                                      accountGeneration: accountGeneration))
            }
            composer.draft = text
        }
    }

    private func selectThread(_ id: Int, title: String?) {
        if !navigationPath.isEmpty { navigationPath.removeLast(navigationPath.count) }
        if isNewThread || selectedThread?.id != id {
            composer.select(nil)
            isNewThread = false
            if let profile = try? JSONDecoder().decode(ScoutEndpointProfile.self, from: storedProfileData) {
                conversation.select(.init(endpoint: profile, threadID: id))
            }
            selectedThread = ThreadNav(id: id, title: title)
        }
        navigation.selectedRoute = .guardian
        if navigation.isSidebarOpen { closeSidebar() }
    }

    private func startNewThread() {
        guard !airReadOnly else { return }
        if !navigationPath.isEmpty { navigationPath.removeLast(navigationPath.count) }
        if !isNewThread {
            composer.select(nil)
            selectedThread = nil
            draftID = UUID()
            draftProjectID = selectedProjectID
            shortcutProjectName = nil
            isNewThread = true
        }
        navigation.selectedRoute = .guardian
        if navigation.isSidebarOpen { closeSidebar() }
    }

    private func selectProject(_ id: Int?) {
        if selectedProjectID != id { shortcutProjectName = nil }
        selectedProjectID = id
        if isNewThread {
            draftProjectID = id
        }
    }

    private func openCreatedThread(_ id: Int, title: String?, draftID: UUID) {
        guard isNewThread, self.draftID == draftID,
              let profile = try? JSONDecoder().decode(ScoutEndpointProfile.self, from: storedProfileData) else { return }
        conversation.select(.init(endpoint: profile, threadID: id))
        selectedThread = ThreadNav(id: id, title: title)
        isNewThread = false
        Task { await loadThreads() }
    }

    private var generalProject: ScoutProject? { projects?.first { $0.isGeneral && $0.archived_at == nil } }
    private var selectedProjectName: String {
        projects?.first { $0.id == selectedProjectID }?.name ?? shortcutProjectName ?? "General"
    }

    private func visibleThreads(_ rows: [ScoutChatThreadSummary]) -> [ScoutChatThreadSummary] {
        let knownIDs = Set((projects ?? []).map(\.id))
        let generalID = generalProject?.id
        let query = searchText.trimmingCharacters(in: .whitespacesAndNewlines)
        return rows.filter { thread in
            let bucket = thread.project_id.flatMap { knownIDs.contains($0) ? $0 : nil } ?? generalID
            return thread.archived_at == nil && bucket == selectedProjectID && (source == "all" || thread.origin_system == source) &&
                (query.isEmpty || (thread.title ?? "Untitled").localizedCaseInsensitiveContains(query))
        }
    }

    private func loadThreads() async {
        guard !storedProfileData.isEmpty, !isLoading else { return }
        isLoading = true
        defer { isLoading = false }
        keychainError = nil; message = nil; projectsError = nil
        let profileData = storedProfileData
        guard let profile = try? JSONDecoder().decode(ScoutEndpointProfile.self, from: profileData) else {
            message = "Could not load saved endpoint profile."; return
        }
        let apiKey: String?
        do { apiKey = profile.authenticationMode == .localAPIKey ? try keychainStore.loadAPIKey(for: profile) : nil }
        catch { keychainError = "Could not load API key from Keychain."; return }
        let projectResult = await ScoutProjectsService.request(endpoint: profile, apiKey: apiKey)
        var allThreads: [ScoutChatThreadSummary] = []
        var offset = 0
        var threadError: String?
        while !Task.isCancelled {
            let result = await ScoutGuardianThreadsProbe.probe(endpoint: profile, apiKey: apiKey, offset: offset)
            guard let page = result.threads else { threadError = result.message; break }
            allThreads.append(contentsOf: page)
            guard result.hasMore == true, !page.isEmpty else { break }
            offset += page.count
        }
        guard !Task.isCancelled, storedProfileData == profileData else { return }
        if let fetched = projectResult.projects {
            var seenGeneral = false
            let loaded = fetched.filter { project in
                guard project.isGeneral else { return true }
                if seenGeneral { return false }
                seenGeneral = true; return true
            }
            projects = loaded
            if selectedProjectID == nil || (shortcutProjectName == nil &&
                !loaded.contains(where: { $0.id == selectedProjectID && $0.archived_at == nil })) {
                selectProject(loaded.first(where: { $0.isGeneral && $0.archived_at == nil })?.id)
            }
        } else { projectsError = projectResult.message }
        if let error = threadError { message = error } else { threads = allThreads }
    }

    private func createProject() async {
        let name = newProjectName.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !airReadOnly, !name.isEmpty, let profile = try? JSONDecoder().decode(ScoutEndpointProfile.self, from: storedProfileData) else { return }
        isCreatingProject = true
        defer { isCreatingProject = false }
        projectCreateError = nil
        let apiKey: String?
        do { apiKey = profile.authenticationMode == .localAPIKey ? try keychainStore.loadAPIKey(for: profile) : nil }
        catch { projectCreateError = "Could not load API key from Keychain."; return }
        let result = await ScoutProjectsService.request(endpoint: profile, apiKey: apiKey, name: name)
        if let project = result.projects?.first {
            showNewProject = false; newProjectName = ""
            projects = (projects ?? []).filter { $0.id != project.id } + [project]
            selectProject(project.id); navigation.sidebarTab = .threads; searchText = ""
            await loadThreads()
        } else { projectCreateError = result.message }
    }

}

/// Shared editor for the Dock gesture and Settings. Preview controls only edit
/// staged state; they never call the application's navigation owner.
struct ScoutDockEditor: View {
    @Environment(\.dismiss) private var dismiss
    @AppStorage("scout.activeEndpointProfile") private var profileData: Data = Data()
    @AppStorage("scout.accountSessionGeneration") private var generation = 0
    @State private var session = ScoutDockEditSession(snapshot: ScoutDockPreferences.standard.load())
    @State private var dragged: ScoutDockShortcut?
    @State private var dragOffset: CGSize = .zero
    @State private var previewFrames: [ScoutDockShortcut: CGRect] = [:]
    @State private var previewFrame: CGRect = .zero
    @State private var saveFailed = false

    var body: some View {
        NavigationStack {
            List {
                Section("Dock preview") {
                    if !session.order.isEmpty {
                        HStack(spacing: ScoutVisualStyle.gap) {
                            ForEach(session.order) { item in
                                VStack(spacing: 2) {
                                    Image(systemName: item.systemImage)
                                }
                                .frame(minWidth: ScoutVisualStyle.controlMinimum, minHeight: ScoutVisualStyle.controlMinimum)
                                .accessibilityLabel(item.title)
                                .contentShape(Rectangle())
                                .offset(dragged == item ? dragOffset : .zero)
                                .onGeometryChange(for: CGRect.self) { $0.frame(in: .global) } action: {
                                    previewFrames[item] = $0
                                }
                                .highPriorityGesture(dragGesture(item))
                            }
                        }
                        .padding(ScoutVisualStyle.inset / 2)
                        .onGeometryChange(for: CGRect.self) { $0.frame(in: .global) } action: { previewFrame = $0 }
                        .frame(maxWidth: .infinity)
                        .accessibilityElement(children: .contain)
                        .accessibilityLabel("Dock preview")
                    }
                    if session.order.isEmpty {
                        Text("Dock is empty — drop a shortcut here")
                            .foregroundStyle(.secondary)
                            .frame(maxWidth: .infinity, minHeight: ScoutVisualStyle.controlMinimum)
                            .contentShape(Rectangle())
                            .onGeometryChange(for: CGRect.self) { $0.frame(in: .global) } action: { previewFrame = $0 }
                    }
                    ForEach(session.order) { item in
                        HStack {
                            Label(item.title, systemImage: item.systemImage)
                            Spacer()
                            Button("Earlier", systemImage: "arrow.up") { session.move(item, by: -1) }
                                .labelStyle(.iconOnly).accessibilityLabel("Move \(item.title) earlier")
                            Button("Later", systemImage: "arrow.down") { session.move(item, by: 1) }
                                .labelStyle(.iconOnly).accessibilityLabel("Move \(item.title) later")
                            Button("Remove", systemImage: "minus.circle") { session.remove(item) }
                                .labelStyle(.iconOnly).accessibilityLabel("Remove \(item.title)")
                        }
                        .buttonStyle(.borderless)
                    }
                }
                Section("Available shortcuts") {
                    ForEach(ScoutDockShortcut.defaultOrder.filter { $0.isEligible && !session.order.contains($0) }) { item in
                        HStack {
                            Label(item.title, systemImage: item.systemImage)
                            Spacer()
                            Button("Add") { session.insert(item, at: session.order.count) }
                                .accessibilityLabel("Add \(item.title)")
                        }
                        .contentShape(Rectangle())
                        .offset(dragged == item ? dragOffset : .zero)
                        .highPriorityGesture(dragGesture(item))
                    }
                }
                Section {
                    Button("Reset to defaults") { session.reset() }
                    if saveFailed { Text("Changes could not be saved. Check your connection and try again.").foregroundStyle(.red) }
                }
            }
            .navigationTitle("Customize Dock")
            .toolbar {
                ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() } }
                ToolbarItem(placement: .confirmationAction) {
                    Button("Done") {
                        if session.commit(using: .standard) { dismiss() } else { saveFailed = true }
                    }
                }
            }
        }
        .modifier(ScoutCanvas())
        .onChange(of: profileData) { _, _ in session.invalidate(); dismiss() }
        .onChange(of: generation) { _, _ in session.invalidate(); dismiss() }
    }

    private func dragGesture(_ item: ScoutDockShortcut) -> some Gesture {
        DragGesture(minimumDistance: 8, coordinateSpace: .global)
            .onChanged { value in dragged = item; dragOffset = value.translation }
            .onEnded { value in
                defer { dragged = nil; dragOffset = .zero }
                guard previewFrame.contains(value.location) else { return }
                let target = session.order.first { previewFrames[$0]?.contains(value.location) == true }
                let index = target.flatMap { session.order.firstIndex(of: $0) } ?? session.order.count
                session.insert(item, at: index)
            }
    }
}

// MARK: - New Thread Draft

private struct DraftThreadView: View {
    let projectID: Int?
    let projectName: String
    @ObservedObject var composer: ScoutComposerFlow
    let isDraftCurrent: () -> Bool
    let onCreated: (Int, String?) -> Void

    @AppStorage("scout.activeEndpointProfile") private var storedProfileData: Data = Data()
    @AppStorage("scout.accountSessionGeneration") private var accountGeneration = 0
    private let keychainStore = ScoutKeychainStore()

    private var composerScope: ScoutComposerFlow.Scope? {
        guard let profile = try? JSONDecoder().decode(ScoutEndpointProfile.self, from: storedProfileData) else { return nil }
        return .init(connection: .init(endpoint: profile), threadID: nil, accountGeneration: accountGeneration)
    }

    var body: some View {
        VStack(spacing: ScoutVisualStyle.inset) {
            Spacer()
            ContentUnavailableView("New Thread", systemImage: "bubble.left.and.bubble.right",
                                   description: Text("Send a message to start the conversation."))
            Text("Project: \(projectName)")
                .font(.caption)
                .foregroundStyle(.secondary)
            if composer.isWaitingForReply {
                GuardianReplyProgress()
            } else if let status = composer.status {
                Text(status)
                    .font(.caption)
                    .foregroundStyle(composer.isError ? Color.primary : Color.secondary)
                    .padding(.horizontal, ScoutVisualStyle.inset)
            }
            Spacer()
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .safeAreaInset(edge: .bottom, spacing: 0) {
            ScoutConversationBar(flow: composer, available: composerScope != nil, focusOnAppear: true,
                send: { Task { await submitMessage() } },
                sendOnly: { Task { await submitMessage(messageOnly: true) } })
        }
        .task { composer.select(composerScope) }
        .onChange(of: composerScope) { _, scope in composer.select(scope) }
    }

    private func submitMessage(messageOnly: Bool = false) async {
        guard let scope = composerScope,
              let profile = try? JSONDecoder().decode(ScoutEndpointProfile.self, from: storedProfileData) else { return }
        do {
            let context = try ScoutThreadActionContext.selected()
            let apiKey = profile.authenticationMode == .localAPIKey ? try keychainStore.loadAPIKey(for: profile) : nil
            let current = {
                composerScope == scope && isDraftCurrent() &&
                    (try? ScoutThreadActionContext.selected()).map { context.isCurrent($0) } == true
            }
            var created: ScoutFirstMessageResult?
            await composer.submit(scope: scope, messageOnly: messageOnly, isCurrent: current,
                save: { text in
                    let result = await ScoutGuardianFirstMessageService.send(
                        endpoint: profile, content: text, projectID: projectID, apiKey: apiKey
                    )
                    if result.threadID != nil, result.messageID != nil { created = result }
                    return .init(httpStatus: result.httpStatus, messageId: result.messageID, message: result.message)
                },
                complete: {
                    guard let id = created?.threadID else {
                        return .init(httpStatus: nil, taskId: nil, turnId: nil, messagesUrl: nil,
                                     traceUrl: nil, acceptanceStatus: nil, message: "New thread was not confirmed.")
                    }
                    let result = await ScoutGuardianCompleteThreadService.complete(endpoint: profile, threadId: id, apiKey: apiKey)
                    if let status = result.httpStatus, (200..<300).contains(status), let taskID = result.taskId, current() {
                        let reference = context.reference(id: id, title: nil).id
                        Task { await ScoutTaskPush.shared.follow(taskID: taskID, threadReference: reference,
                                                               acceptedIn: scope.accountGeneration) }
                    }
                    return result
                })
            guard let created, let id = created.threadID, let messageID = created.messageID,
                  composer.acceptedMessageID == messageID, current() else { return }
            let threadScope = ScoutComposerFlow.Scope(connection: scope.connection, threadID: id,
                                                       accountGeneration: scope.accountGeneration)
            guard composer.promoteDraft(from: scope, to: threadScope) else { return }
            onCreated(id, created.threadTitle)
        } catch {
            composer.report("Nothing was sent. \(error.localizedDescription)")
        }
    }
}

private struct GuardianReplyProgress: View {
    var stage: ScoutComposerFlow.ReplyProgress? = nil

    private var title: String {
        switch stage {
        case .preparing: return "Guardian is preparing a reply…"
        case .writing: return "Guardian is writing…"
        case nil: return "Waiting for Guardian…"
        }
    }

    var body: some View {
        HStack(spacing: ScoutVisualStyle.gap) {
            ProgressView()
                .controlSize(.small)
                .accessibilityHidden(true)
            Text(title)
                .lineLimit(1)
                .font(.subheadline)
                .foregroundStyle(.secondary)
        }
    }
}

// MARK: - Thread Messages Detail View

private struct ThreadMessagesView: View {
    let threadId: Int
    let threadTitle: String?
    @ObservedObject var conversation: ScoutConversationState
    @ObservedObject var composer: ScoutComposerFlow
    let isActive: Bool
    let airReadOnly: Bool
    @Environment(\.scenePhase) private var scenePhase
    @Environment(\.dynamicTypeSize) private var textSize

    @AppStorage("scout.activeEndpointProfile") private var storedProfileData: Data = Data()
    @State private var displayedTitle: String?
    @State private var showRename = false
    @State private var renameTitle = ""
    @State private var renameError: String?
    @State private var isRenaming = false
    private var messages: [ScoutChatMessageSummary]? {
        conversation.selection?.threadID == threadId ? conversation.messages : nil
    }
    @State private var statusMessage: String?
    @State private var refreshNotice: UUID?
    @State private var keychainError: String?
    @State private var isLoading = false
    @State private var isRefreshing = false
    @State private var responseNetworkAvailable: Bool?
    @State private var requestedResponseRecovery: ResponseRecoveryKey?
    @AppStorage("scout.accountSessionGeneration") private var accountGeneration = 0
    @State private var documents: [ScoutThreadDocumentSummary]?
    @State private var docMessage: String?
    @State private var isLoadingDocs = false
    @State private var ragResult: ScoutRAGTraceResult?
    @State private var ragMessage: String?
    @State private var isLoadingRAG = false
    @State private var taskReceipts: [ScoutTaskReceiptSummary]?
    @State private var tasksMessage: String?
    @State private var isLoadingTasks = false
    @State private var showThreadDetails = false
    @AccessibilityFocusState private var detailsActionFocused: Bool

    private let keychainStore = ScoutKeychainStore()

    var body: some View {
        conversationList
        .scrollContentBackground(.hidden)
        .overlay(alignment: .top) {
            if refreshNotice != nil {
                Label("Messages refreshed", systemImage: "checkmark")
                    .font(.subheadline.weight(.medium))
                    .multilineTextAlignment(.center)
                    .fixedSize(horizontal: false, vertical: true)
                    .padding(.horizontal, ScoutVisualStyle.inset)
                    .padding(.vertical, ScoutVisualStyle.inset / 2)
                    .background {
                        ScoutFloatingSurface(RoundedRectangle(cornerRadius: ScoutVisualStyle.radius))
                    }
                    .padding(ScoutVisualStyle.inset)
                    .allowsHitTesting(false)
                    .accessibilityHidden(true)
            }
        }
        .safeAreaInset(edge: .top, spacing: 0) {
            threadTitleHeader
                .frame(maxWidth: .infinity)
                .background { ScoutHeaderBackdrop() }
        }
        .safeAreaInset(edge: .bottom, spacing: 0) {
            if !airReadOnly {
                ScoutConversationBar(flow: composer, available: composerScope != nil,
                    hasMessages: messages?.isEmpty == false || composer.acceptedMessageID != nil,
                    send: { Task { await submitMessage() } },
                    sendOnly: { Task { await submitMessage(messageOnly: true) } },
                    requestResponse: { Task { await submitMessage(responseOnly: true) } },
                    checkResponse: { requestResponseRecovery() })
            }
        }
        .navigationBarTitleDisplayMode(.inline)
        .toolbarBackground(.regularMaterial, for: .navigationBar)
        .toolbarBackground(.visible, for: .navigationBar)
        .toolbar {
            if isActive && !airReadOnly {
                ToolbarItemGroup(placement: .primaryAction) {
                    Button {
                        showThreadDetails = true
                    } label: {
                        Label("Thread details", systemImage: "info.circle")
                    }
                    .accessibilityFocused($detailsActionFocused)
                    .accessibilityHint("Opens documents, retrieval evidence, and task receipts for this thread")
                    Button {
                        renameTitle = displayedTitle ?? ""
                        renameError = nil
                        showRename = true
                    } label: {
                        Label("Rename thread", systemImage: "pencil")
                    }
                }
            }
        }
        .sheet(isPresented: $showThreadDetails, onDismiss: { detailsActionFocused = true }) {
            GuardianThreadDetailsSheet {
                inspectorList
                    .navigationDestination(for: DocumentDetailNav.self) { nav in
                        DocumentDetailView(documentId: nav.documentId)
                    }
                    .navigationDestination(for: TaskNav.self) { nav in
                        TaskEventsView(taskId: nav.taskId, threadId: nav.threadId, conversation: conversation)
                    }
            }
        }
        .task {
            composer.select(composerScope)
            if displayedTitle == nil { displayedTitle = threadTitle }
            await loadMessages()
        }
        .onChange(of: composerScope) { _, scope in composer.select(scope) }
        .task(id: refreshNotice) { [refreshNotice] in
            guard let refreshNotice, !Task.isCancelled else { return }
            AccessibilityNotification.Announcement("Messages refreshed").post()
            try? await Task.sleep(for: .seconds(3))
            guard !Task.isCancelled, self.refreshNotice == refreshNotice else { return }
            self.refreshNotice = nil
        }
        .onDisappear { refreshNotice = nil }
        .task(id: composer.taskID) { await observeResponse() }
        .task(id: pendingResponseID) {
            if pendingResponseID != nil { await watchResponseConnectivity() }
        }
        .task(id: responseRecoveryKey) {
            if let recovery = responseRecoveryKey { await recoverResponse(recovery) }
        }
        .onChange(of: scenePhase) { _, phase in
            if phase == .active {
                if pendingResponseID != nil {
                    requestResponseRecovery()
                } else {
                    Task { await loadMessages() }
                }
            }
        }
        .sheet(isPresented: $showRename) {
            NavigationStack {
                Form {
                    Section {
                        TextField("Thread title", text: $renameTitle)
                    }

                    if let error = renameError {
                        Section {
                            Text(error)
                                .foregroundStyle(.red)
                                .font(.caption)
                        }
                    }

                    Section {
                        Button {
                            Task { await doRename() }
                        } label: {
                            HStack {
                                Spacer()
                                if isRenaming {
                                    ProgressView()
                                        .padding(.trailing, 6)
                                }
                                Text("Save")
                                Spacer()
                            }
                        }
                        .disabled(renameTitle.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty || isRenaming)

                        Button("Cancel", role: .cancel) {
                            showRename = false
                        }
                    }
                }
                .navigationTitle("Rename Thread")
                .navigationBarTitleDisplayMode(.inline)
            }
        }
    }

    private var threadTitleHeader: some View {
        let title = displayedTitle ?? threadTitle
        let label = title.flatMap { $0.isEmpty ? nil : $0 } ?? "Thread \(threadId)"

        return Text(label)
            .font(.headline)
            .multilineTextAlignment(.center)
            .lineLimit(textSize.isAccessibilitySize ? 2 : 1)
            .accessibilityLabel(label)
            .accessibilityAddTraits(.isHeader)
            .accessibilityAction(named: Text("Refresh messages")) {
                Task { await refreshMessages() }
            }
            .padding(.horizontal, ScoutVisualStyle.inset)
            .padding(.vertical, ScoutVisualStyle.inset / 2)
            .background {
                ScoutFloatingSurface(RoundedRectangle(cornerRadius: ScoutVisualStyle.radius))
            }
            .frame(maxWidth: 520)
            .padding(.horizontal, ScoutVisualStyle.inset)
            .padding(.vertical, ScoutVisualStyle.inset / 2)
    }

    private var conversationList: some View {
        List {
            if isLoading && !isRefreshing && messages == nil {
                Section {
                    HStack {
                        ProgressView()
                            .padding(.trailing, 8)
                        Text("Loading messages…")
                            .foregroundStyle(.secondary)
                    }
                }
            }

            if let error = keychainError {
                Section {
                    Label(error, systemImage: "exclamationmark.triangle.fill")
                        .foregroundStyle(.orange)
                        .font(.caption)
                }
            }

            if let msg = statusMessage {
                Section {
                    Text(msg)
                        .foregroundStyle(.secondary)
                }
            }

            if let messages = messages {
                if messages.isEmpty {
                    Section {
                        VStack(alignment: .leading, spacing: 8) {
                            Label("Thread ready", systemImage: "checkmark.circle")
                                .font(.subheadline)
                                .fontWeight(.medium)
                                .foregroundStyle(.green)
                            Text("Send the first message below to start the conversation. No completion has been requested yet.")
                                .font(.caption)
                                .foregroundStyle(.secondary)
                        }
                        .padding(.vertical, 4)
                    }
                } else {
                    Section {
                        ForEach(Array(messages.enumerated()), id: \.offset) { _, msg in
                            GuardianGenUIMessageRow(message: msg, threadId: airReadOnly ? nil : threadId, isActive: isActive)
                                .frame(maxWidth: 760, alignment: .leading)
                                .frame(maxWidth: .infinity)
                                .listRowInsets(EdgeInsets(top: 8, leading: 16, bottom: 8, trailing: 16))
                                .listRowBackground(Color.clear)
                                .listRowSeparator(.hidden)
                        }
                    }
                }
            }

            if composer.isWaitingForReply {
                Section {
                    GuardianReplyProgress(stage: composer.replyProgress)
                        .listRowBackground(Color.clear)
                        .listRowSeparator(.hidden)
                }
            } else if let message = composer.status {
                Section {
                    Text(message).font(.caption)
                        .foregroundStyle(composer.isError ? Color.primary : Color.secondary)
                        .accessibilityLabel(message)
                    if let taskID = composer.taskID {
                        NavigationLink("View response status", value: TaskNav(taskId: taskID, threadId: threadId))
                    }
                }
            }
        }
        .listStyle(.plain)
        .scrollDismissesKeyboard(.interactively)
        .scrollBounceBehavior(.always, axes: .vertical)
        .refreshable { await refreshMessages() }
    }

    private var inspectorList: some View {
        GuardianThreadDetailsContent(
            documents: documents, docMessage: docMessage, isLoadingDocs: isLoadingDocs,
            ragResult: ragResult, ragMessage: ragMessage, isLoadingRAG: isLoadingRAG,
            taskReceipts: taskReceipts, tasksMessage: tasksMessage, isLoadingTasks: isLoadingTasks,
            responseTask: composer.taskID.map { TaskNav(taskId: $0, threadId: threadId) },
            loadDocuments: { await loadDocuments() },
            loadRAGTrace: { await loadRAGTrace() },
            loadTasks: { await loadTasks() }
        )
    }

    private var composerScope: ScoutComposerFlow.Scope? {
        guard !airReadOnly,
              let profile = try? JSONDecoder().decode(ScoutEndpointProfile.self, from: storedProfileData) else { return nil }
        return .init(connection: .init(endpoint: profile), threadID: threadId, accountGeneration: accountGeneration)
    }

    private struct ResponseRecoveryKey: Equatable {
        let scope: ScoutComposerFlow.Scope
        let taskID: String
        let generation: Int
    }

    private var pendingResponseID: String? { composer.phase == .pending ? composer.taskID : nil }

    private var responseRecoveryKey: ResponseRecoveryKey? {
        guard responseNetworkAvailable != false, let key = requestedResponseRecovery,
              pendingResponseID == key.taskID, composerScope == key.scope else { return nil }
        return key
    }

    private func requestResponseRecovery() {
        guard let taskID = pendingResponseID, let scope = composerScope else { return }
        requestedResponseRecovery = .init(scope: scope, taskID: taskID,
                                          generation: (requestedResponseRecovery?.generation ?? 0) + 1)
    }

    private func watchResponseConnectivity() async {
        // AsyncStream preserves the offline-to-online transition even if SwiftUI
        // coalesces the view updates during a short interruption.
        let monitor = NWPathMonitor()
        let (updates, continuation) = AsyncStream<Bool>.makeStream()
        monitor.pathUpdateHandler = { continuation.yield($0.status == .satisfied) }
        continuation.onTermination = { _ in monitor.cancel() }
        monitor.start(queue: DispatchQueue(label: "scout.reply.connectivity"))
        defer { monitor.cancel() }
        var wasAvailable: Bool?
        for await available in updates {
            guard !Task.isCancelled else { return }
            if available && wasAvailable == false { requestResponseRecovery() }
            responseNetworkAvailable = available
            wasAvailable = available
        }
    }

    private func submitMessage(messageOnly: Bool = false, responseOnly: Bool = false) async {
        guard let scope = composerScope,
              let profile = try? JSONDecoder().decode(ScoutEndpointProfile.self, from: storedProfileData) else { return }
        do {
            let context = try ScoutThreadActionContext.selected()
            let apiKey = profile.authenticationMode == .localAPIKey ? try keychainStore.loadAPIKey(for: profile) : nil
            let current = {
                composerScope == scope && conversation.selection == .init(endpoint: profile, threadID: threadId) &&
                    (try? ScoutThreadActionContext.selected()).map { context.isCurrent($0) } == true
            }
            let complete = {
                let result = await ScoutGuardianCompleteThreadService.complete(endpoint: profile, threadId: threadId, apiKey: apiKey)
                if let status = result.httpStatus, (200..<300).contains(status), let taskID = result.taskId, current() {
                    let reference = context.reference(id: threadId, title: nil).id
                    Task { await ScoutTaskPush.shared.follow(taskID: taskID, threadReference: reference,
                                                               acceptedIn: scope.accountGeneration) }
                }
                return result
            }
            if responseOnly {
                await composer.requestResponse(scope: scope, isCurrent: current, complete: complete)
            } else {
                await composer.submit(scope: scope, messageOnly: messageOnly, isCurrent: current,
                    save: { text in
                        let result = await ScoutGuardianSendMessageService.send(endpoint: profile, threadId: threadId, content: text, apiKey: apiKey)
                        if current() { await loadMessages() }
                        return result
                    },
                    complete: complete)
            }
        } catch {
            composer.report("Nothing was sent. \(error.localizedDescription)")
        }
    }

    private func observeResponse() async {
        guard let taskID = composer.taskID, composer.phase == .pending,
              let scope = composerScope,
              let profile = try? JSONDecoder().decode(ScoutEndpointProfile.self, from: storedProfileData) else { return }
        do {
            let context = try ScoutThreadActionContext.selected()
            let apiKey = profile.authenticationMode == .localAPIKey ? try keychainStore.loadAPIKey(for: profile) : nil
            let isCurrent: @MainActor () -> Bool = {
                composerScope == scope && composer.scope == scope && composer.phase == .pending &&
                    composer.taskID == taskID && conversation.selection == .init(endpoint: profile, threadID: threadId) &&
                    (try? ScoutThreadActionContext.selected()).map { context.isCurrent($0) } == true
            }
            let stream = ScoutTaskEventStreamService.streamEvents(endpoint: profile, taskId: taskID, apiKey: apiKey,
                                                                 isCurrent: isCurrent)
            for try await event in stream {
                guard !Task.isCancelled, isCurrent() else { return }
                if event.isTerminal {
                    let finished = await composer.finishResponse(event.eventType ?? "", taskID: taskID, scope: scope,
                                                                 isCurrent: isCurrent) {
                        await readRecoveredMessages(profile: profile, apiKey: apiKey, isCurrent: isCurrent)
                    }
                    if !finished, !Task.isCancelled, isCurrent() { requestResponseRecovery() }
                    return
                }
                composer.observeProgress(event, taskID: taskID, scope: scope)
            }
        } catch { /* Observation failure cannot change execution truth or replay work. */ }
        guard !Task.isCancelled, composerScope == scope, composer.isPending(taskID: taskID, scope: scope) else { return }
        requestResponseRecovery()
    }

    private func recoverResponse(_ key: ResponseRecoveryKey) async {
        let (taskID, scope) = (key.taskID, key.scope)
        guard responseRecoveryKey == key,
              let profile = try? JSONDecoder().decode(ScoutEndpointProfile.self, from: storedProfileData) else { return }
        do {
            let context = try ScoutThreadActionContext.selected()
            let apiKey = profile.authenticationMode == .localAPIKey ? try keychainStore.loadAPIKey(for: profile) : nil
            let isCurrent = {
                responseRecoveryKey == key && conversation.selection == .init(endpoint: profile, threadID: threadId) &&
                    (try? ScoutThreadActionContext.selected()).map { context.isCurrent($0) } == true
            }
            await composer.recoverResponse(taskID: taskID, scope: scope, isCurrent: isCurrent, readReceipts: {
                await ScoutThreadTasksProbe.probe(endpoint: profile, threadId: threadId, apiKey: apiKey)
            }, refreshMessages: {
                await readRecoveredMessages(profile: profile, apiKey: apiKey, isCurrent: isCurrent)
            })
        } catch { /* No authenticated read can run for this selection. */ }
        if !Task.isCancelled, responseRecoveryKey == key {
            composer.observationEnded(taskID: taskID, scope: scope)
        }
    }

    private func readRecoveredMessages(profile: ScoutEndpointProfile, apiKey: String?,
                                       isCurrent: () -> Bool) async -> ScoutConversationState.RefreshOutcome? {
        let outcome = await conversation.refresh(endpoint: profile, threadID: threadId, apiKey: apiKey)
        if case .refreshed? = outcome, isCurrent(), !Task.isCancelled { statusMessage = nil }
        return outcome
    }

    private func refreshMessages() async {
        guard !isLoading, !isRefreshing else { return }
        isRefreshing = true
        defer { isRefreshing = false }
        await loadMessages(showConfirmation: true)
    }

    private func loadMessages(showConfirmation: Bool = false) async {
        guard !storedProfileData.isEmpty else { return }

        isLoading = true
        defer { isLoading = false }
        keychainError = nil
        statusMessage = nil
        refreshNotice = nil

        guard let profile = try? JSONDecoder().decode(ScoutEndpointProfile.self, from: storedProfileData) else {
            statusMessage = "Could not load saved endpoint profile."
            return
        }

        let apiKey: String?
        do {
            apiKey = profile.authenticationMode == .localAPIKey ? try keychainStore.loadAPIKey(for: profile) : nil
        } catch {
            keychainError = "Could not load API key from Keychain."
            apiKey = nil
        }

        let profileData = storedProfileData
        let outcome = await conversation.refresh(endpoint: profile, threadID: threadId, apiKey: apiKey)
        guard storedProfileData == profileData else { return }
        switch outcome {
        case .refreshed:
            if showConfirmation { refreshNotice = UUID() }
        case .failed(let message):
            statusMessage = message
        case nil:
            break
        }
    }

    private func doRename() async {
        let trimmed = renameTitle.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else { return }

        isRenaming = true
        renameError = nil

        guard let profile = try? JSONDecoder().decode(ScoutEndpointProfile.self, from: storedProfileData) else {
            renameError = "Could not load saved endpoint profile."
            isRenaming = false
            return
        }

        let apiKey: String?
        do {
            apiKey = profile.authenticationMode == .localAPIKey ? try keychainStore.loadAPIKey(for: profile) : nil
        } catch {
            apiKey = nil
        }

        let result = await ScoutRenameThreadProbe.rename(
            endpoint: profile, threadId: threadId, title: trimmed, apiKey: apiKey
        )

        if result.httpStatus != nil, (200..<300).contains(result.httpStatus!) {
            displayedTitle = trimmed
            showRename = false
            NotificationCenter.default.post(name: ScoutThreadRenamedNotification, object: nil)
        } else {
            renameError = result.message
        }
        isRenaming = false
    }

    private func loadDocuments() async {
        guard !storedProfileData.isEmpty else { return }

        isLoadingDocs = true
        docMessage = nil

        guard let profile = try? JSONDecoder().decode(ScoutEndpointProfile.self, from: storedProfileData) else {
            docMessage = "Could not load saved endpoint profile."
            isLoadingDocs = false
            return
        }

        let apiKey: String?
        do {
            apiKey = profile.authenticationMode == .localAPIKey ? try keychainStore.loadAPIKey(for: profile) : nil
        } catch {
            apiKey = nil
        }

        let result = await ScoutThreadDocumentsProbe.probe(
            endpoint: profile, threadId: threadId, apiKey: apiKey
        )
        documents = result.documents
        if result.documents == nil {
            docMessage = result.message
        }
        isLoadingDocs = false
    }

    private func loadRAGTrace() async {
        guard !storedProfileData.isEmpty else { return }

        isLoadingRAG = true
        ragMessage = nil

        guard let profile = try? JSONDecoder().decode(ScoutEndpointProfile.self, from: storedProfileData) else {
            ragMessage = "Could not load saved endpoint profile."
            isLoadingRAG = false
            return
        }

        let apiKey: String?
        do {
            apiKey = profile.authenticationMode == .localAPIKey ? try keychainStore.loadAPIKey(for: profile) : nil
        } catch {
            apiKey = nil
        }

        ragResult = await ScoutRAGTraceProbe.probe(
            endpoint: profile, threadId: threadId, apiKey: apiKey
        )
        isLoadingRAG = false
    }

    private func loadTasks() async {
        guard !storedProfileData.isEmpty else { return }

        isLoadingTasks = true
        tasksMessage = nil

        guard let profile = try? JSONDecoder().decode(ScoutEndpointProfile.self, from: storedProfileData) else {
            tasksMessage = "Could not load saved endpoint profile."
            isLoadingTasks = false
            return
        }

        let apiKey: String?
        do {
            apiKey = profile.authenticationMode == .localAPIKey ? try keychainStore.loadAPIKey(for: profile) : nil
        } catch {
            apiKey = nil
        }

        let result = await ScoutThreadTasksProbe.probe(
            endpoint: profile, threadId: threadId, apiKey: apiKey
        )
        taskReceipts = result.tasks
        if result.tasks == nil {
            tasksMessage = result.message
        }
        isLoadingTasks = false
    }

    private func roleLabel(_ role: String?) -> String {
        switch role {
        case "user": return "You"
        case "assistant": return "Guardian"
        case "system": return "System"
        default: return role ?? "Unknown"
        }
    }

    private func roleColor(_ role: String?) -> Color {
        switch role {
        case "user": return ScoutVisualStyle.accent
        case "assistant": return .primary
        case "system": return .orange
        default: return .secondary
        }
    }
}

// MARK: - Task Events Live View

private struct TaskEventsView: View {
    let taskId: String
    let threadId: Int
    @ObservedObject var conversation: ScoutConversationState

    @AppStorage("scout.activeEndpointProfile") private var storedProfileData: Data = Data()
    @AppStorage("scout.accountSessionGeneration") private var accountGeneration = 0
    @State private var events: [ScoutTaskEvent] = []
    @State private var statusMessage: String?
    @State private var isConnected = false
    @State private var streamFinished = false
    @State private var streamError: String?

    private let keychainStore = ScoutKeychainStore()

    var body: some View {
        List {
            Section {
                HStack {
                    Text("Task")
                        .foregroundStyle(.secondary)
                    Spacer()
                    Text(taskId)
                        .font(.caption)
                        .lineLimit(1)
                        .truncationMode(.middle)
                }

                HStack {
                    Text("Status")
                        .foregroundStyle(.secondary)
                    Spacer()
                    if streamError != nil {
                        Label("Error", systemImage: "xmark.circle.fill")
                            .foregroundStyle(.red)
                            .font(.caption)
                    } else if streamFinished {
                        Label("Stream ended", systemImage: "stop.circle")
                            .foregroundStyle(.secondary)
                            .font(.caption)
                    } else if isConnected {
                        Label("Connected", systemImage: "circle.fill")
                            .foregroundStyle(.green)
                            .font(.caption)
                    } else {
                        Label("Connecting…", systemImage: "circle")
                            .foregroundStyle(.secondary)
                            .font(.caption)
                    }
                }
            }

            if let error = streamError {
                Section {
                    Text(error)
                        .font(.caption)
                        .foregroundStyle(.red)
                }
            }

            if let msg = statusMessage {
                Section {
                    Text(msg)
                        .foregroundStyle(.secondary)
                }
            }

            if !events.isEmpty {
                Section("Events") {
                    ForEach(Array(events.enumerated()), id: \.offset) { _, event in
                        VStack(alignment: .leading, spacing: 4) {
                            HStack {
                                Text(event.eventType ?? "task.event")
                                    .font(.caption)
                                    .fontWeight(.semibold)
                                    .foregroundStyle(event.isTerminal ? .green : .blue)
                                Spacer()
                                if let id = event.eventId {
                                    Text(id)
                                        .font(.caption2)
                                        .foregroundStyle(.secondary)
                                        .lineLimit(1)
                                }
                            }

                            if let data = event.parsedData {
                                Text(String(describing: data))
                                    .font(.caption2)
                                    .foregroundStyle(.secondary)
                                    .lineLimit(3)
                            } else if let raw = event.data {
                                Text(raw)
                                    .font(.caption2)
                                    .foregroundStyle(.secondary)
                                    .lineLimit(3)
                            }
                        }
                        .padding(.vertical, 2)
                    }
                }
            }
        }
        .navigationTitle("Task Status")
        .task {
            await connect()
        }
    }

    private func handleTerminalEvent(_ eventType: String) async {
        guard let profile = try? JSONDecoder().decode(ScoutEndpointProfile.self, from: storedProfileData) else {
            return
        }

        let apiKey: String?
        do {
            apiKey = profile.authenticationMode == .localAPIKey ? try keychainStore.loadAPIKey(for: profile) : nil
        } catch {
            apiKey = nil
        }

        let profileData = storedProfileData
        let outcome = await conversation.handleTerminalEvent(
            eventType, endpoint: profile, threadID: threadId, apiKey: apiKey
        )
        guard storedProfileData == profileData else { return }
        statusMessage = outcome
    }

    private func connect() async {
        guard !storedProfileData.isEmpty else {
            streamError = "No endpoint configured."
            return
        }

        guard let profile = try? JSONDecoder().decode(ScoutEndpointProfile.self, from: storedProfileData) else {
            streamError = "Could not load saved endpoint profile."
            return
        }

        let apiKey: String?
        do {
            apiKey = profile.authenticationMode == .localAPIKey ? try keychainStore.loadAPIKey(for: profile) : nil
        } catch {
            apiKey = nil
        }

        isConnected = false
        streamFinished = false
        streamError = nil

        let profileData = storedProfileData
        let generation = accountGeneration
        let isCurrent: @MainActor () -> Bool = {
            storedProfileData == profileData && accountGeneration == generation
        }
        do {
            let stream = ScoutTaskEventStreamService.streamEvents(
                endpoint: profile, taskId: taskId, apiKey: apiKey, isCurrent: isCurrent
            )
            for try await event in stream {
                guard !Task.isCancelled, isCurrent() else { return }
                isConnected = true
                events.append(event)
                if event.isTerminal {
                    await handleTerminalEvent(event.eventType ?? "unknown")
                    break
                }
            }
        } catch {
            guard !Task.isCancelled, isCurrent() else { return }
            streamError = "Stream error: \(error.localizedDescription)"
        }

        guard !Task.isCancelled, isCurrent() else { return }
        isConnected = false
        streamFinished = true
    }
}

// MARK: - Document Detail View

struct DocumentDetailView: View {
    let documentId: String

    @AppStorage("scout.activeEndpointProfile") private var storedProfileData: Data = Data()
    @AppStorage("scout.accountSessionGeneration") private var accountGeneration = 0
    @State private var detail: ScoutDocumentDetail?
    @State private var page: ScoutDocumentPage?
    @State private var pageStarts: [String.Index?] = [nil]
    @State private var refreshCount = 0
    @State private var statusMessage: String?
    @State private var isLoading = true
    @State private var isLoadingRemainder = false

    private let keychainStore = ScoutKeychainStore()

    var body: some View {
        ScrollViewReader { scroll in
            documentList
                .onChange(of: pageStarts.count) { _, _ in
                    scroll.scrollTo("document-content", anchor: .top)
                }
        }
        .safeAreaInset(edge: .bottom, spacing: 0) {
            if pageStarts.count > 1 || page?.nextStart != nil || isLoadingRemainder {
                pageControls
            }
        }
        .navigationTitle("Document")
        .toolbar {
            ToolbarItem(placement: .primaryAction) {
                Button {
                    refreshCount += 1
                } label: {
                    Label("Reload document", systemImage: "arrow.clockwise")
                }
                .disabled(isLoading || isLoadingRemainder || storedProfileData.isEmpty)
            }
        }
        .task(id: refreshCount) { await loadDetail(reload: refreshCount > 0) }
    }

    private var documentList: some View {
        List {
            if isLoading {
                Section {
                    HStack {
                        ProgressView()
                            .padding(.trailing, 8)
                        Text("Loading document…")
                            .foregroundStyle(.secondary)
                    }
                }
            }

            if let msg = statusMessage {
                Section {
                    Text(msg)
                        .foregroundStyle(.secondary)
                }
            }

            if let detail = detail {
                Section("Info") {
                    if let filename = detail.filename {
                        HStack {
                            Text("Filename")
                                .foregroundStyle(.secondary)
                            Spacer()
                            Text(filename)
                                .lineLimit(1)
                        }
                    }
                    if let mime = detail.mime_type {
                        HStack {
                            Text("Type")
                                .foregroundStyle(.secondary)
                            Spacer()
                            Text(mime)
                        }
                    }
                    if let size = detail.filesize {
                        HStack {
                            Text("Size")
                                .foregroundStyle(.secondary)
                            Spacer()
                            Text(formatFileSize(size))
                        }
                    }
                    if let created = detail.created_at {
                        HStack {
                            Text("Created")
                                .foregroundStyle(.secondary)
                            Spacer()
                            Text(created)
                                .font(.caption)
                        }
                    }
                }

                Section("Content") {
                    if let page {
                        Text(page.text)
                            .font(.body)
                            .textSelection(.enabled)
                            .id("document-content")
                    } else {
                        Text("No text preview available.")
                            .foregroundStyle(.secondary)
                    }
                }
            }
        }
    }

    private var pageControls: some View {
        HStack {
            Button {
                pageStarts.removeLast()
                showPage(from: pageStarts.last ?? nil)
            } label: {
                Image(systemName: "chevron.left")
                    .frame(minWidth: ScoutVisualStyle.controlMinimum, minHeight: ScoutVisualStyle.controlMinimum)
            }
            .accessibilityLabel("Previous page")
            .disabled(pageStarts.count == 1)
            Spacer()
            Text("Page \(pageStarts.count)").font(.subheadline)
            Spacer()
            Button {
                guard let nextStart = page?.nextStart else { return }
                pageStarts.append(nextStart)
                showPage(from: nextStart)
            } label: {
                Group {
                    if isLoadingRemainder {
                        ProgressView()
                    } else {
                        Image(systemName: "chevron.right")
                    }
                }
                .frame(minWidth: ScoutVisualStyle.controlMinimum, minHeight: ScoutVisualStyle.controlMinimum)
            }
            .accessibilityLabel(isLoadingRemainder ? "Loading more pages" : "Next page")
            .disabled(page?.nextStart == nil)
        }
        .padding(.horizontal, ScoutVisualStyle.inset)
        .background(Color(uiColor: .systemBackground))
    }

    private func showPage(from start: String.Index? = nil) {
        if let text = detail?.parsed_text, !text.isEmpty {
            page = ScoutDocumentPage(text, from: start)
        } else {
            page = nil
        }
    }

    private func loadDetail(reload: Bool) async {
        isLoading = true
        isLoadingRemainder = false
        detail = nil
        page = nil
        pageStarts = [nil]
        statusMessage = nil
        let selectedProfileData = storedProfileData
        let selectedGeneration = accountGeneration
        let selectedRefresh = refreshCount
        func isCurrentLoad() -> Bool {
            !Task.isCancelled && storedProfileData == selectedProfileData
                && accountGeneration == selectedGeneration && refreshCount == selectedRefresh
        }

        guard let profile = try? JSONDecoder().decode(ScoutEndpointProfile.self, from: storedProfileData) else {
            statusMessage = storedProfileData.isEmpty ? "No endpoint configured." : "Could not load saved endpoint profile."
            isLoading = false
            return
        }

        let apiKey: String?
        do {
            apiKey = profile.authenticationMode == .localAPIKey ? try keychainStore.loadAPIKey(for: profile) : nil
        } catch {
            apiKey = nil
        }

        let result = await ScoutDocumentDetailProbe.probe(
            endpoint: profile, documentId: documentId, apiKey: apiKey,
            cache: ScoutDocumentDetailProbe.recentDocuments,
            accountGeneration: selectedGeneration, reload: reload, preview: true
        )
        guard isCurrentLoad() else { return }
        detail = result.detail
        showPage()
        if result.detail == nil {
            statusMessage = result.message
        }
        isLoading = false

        guard result.detail?.text_preview_truncated == true else { return }
        isLoadingRemainder = true
        let full = await ScoutDocumentDetailProbe.probe(
            endpoint: profile, documentId: documentId, apiKey: apiKey,
            cache: ScoutDocumentDetailProbe.recentDocuments, accountGeneration: selectedGeneration
        )
        guard isCurrentLoad() else { return }
        isLoadingRemainder = false
        if let complete = full.detail, complete.text_preview_truncated != true {
            // Rebuild from the current document snapshot if it changed after the preview.
            detail = complete
            showPage()
        } else {
            if let status = full.httpStatus, [401, 403, 404].contains(status) {
                detail = nil
                page = nil
            }
            statusMessage = "Could not load more pages. Reload to try again."
        }
    }

    private func formatFileSize(_ bytes: Int) -> String {
        if bytes < 1024 { return "\(bytes) B" }
        if bytes < 1024 * 1024 { return String(format: "%.1f KB", Double(bytes) / 1024) }
        return String(format: "%.1f MB", Double(bytes) / (1024 * 1024))
    }
}

#Preview {
    GuardianChatView()
}

// Shared by the real conversation and local previews. Owns presentation only.
struct GuardianThreadDetailsSheet<Content: View>: View {
    @Environment(\.dismiss) private var dismiss
    @ViewBuilder var content: () -> Content
    var body: some View {
        NavigationStack {
            content()
                .modifier(ScoutCanvas())
                .navigationTitle("Thread details")
                .navigationBarTitleDisplayMode(.inline)
                .toolbar {
                    ToolbarItem(placement: .confirmationAction) {
                        Button("Done") { dismiss() }
                            .accessibilityLabel("Close thread details")
                    }
                }
        }
    }
}

struct GuardianThreadDetailsContent: View {
    var documents: [ScoutThreadDocumentSummary]? = nil
    var docMessage: String? = nil
    var isLoadingDocs = false
    var ragResult: ScoutRAGTraceResult? = nil
    var ragMessage: String? = nil
    var isLoadingRAG = false
    var taskReceipts: [ScoutTaskReceiptSummary]? = nil
    var tasksMessage: String? = nil
    var isLoadingTasks = false
    var responseTask: TaskNav? = nil
    var loadDocuments: () async -> Void
    var loadRAGTrace: () async -> Void
    var loadTasks: () async -> Void
    var body: some View {
        List {
            // Thread Documents section
            if isLoadingDocs {
                Section {
                    HStack {
                        ProgressView()
                            .padding(.trailing, 8)
                        Text("Loading documents…")
                            .foregroundStyle(.secondary)
                    }
                }
            }

            if let msg = docMessage {
                Section {
                    Text(msg)
                        .font(.caption)
                        .foregroundStyle(.secondary)
                }
            }

            if let docs = documents, !docs.isEmpty {
                Section("Thread Documents") {
                    ForEach(docs, id: \.id) { doc in
                        NavigationLink(value: DocumentDetailNav(documentId: doc.id ?? "")) {
                            VStack(alignment: .leading, spacing: 2) {
                                Text(doc.title ?? doc.id ?? "Untitled")
                                    .font(.body)
                                    .lineLimit(1)
                                HStack {
                                    if let relation = doc.relation {
                                        Text(relation)
                                            .font(.caption)
                                            .foregroundStyle(.secondary)
                                    }
                                    Spacer()
                                    if let created = doc.created_at {
                                        Text(created)
                                            .font(.caption2)
                                            .foregroundStyle(.secondary)
                                    }
                                }
                            }
                            .padding(.vertical, 2)
                        }
                    }
                }
            }

            Section {
                Button {
                    Task { await loadDocuments() }
                } label: {
                    HStack {
                        Spacer()
                        if isLoadingDocs {
                            ProgressView()
                                .padding(.trailing, 6)
                        }
                        Image(systemName: "doc.on.doc")
                        Text("Refresh Documents")
                        Spacer()
                    }
                }
                .disabled(isLoadingDocs)
            }

            // Retrieval Evidence section
            Section("Retrieval Evidence") {
                if isLoadingRAG {
                    HStack {
                        ProgressView()
                            .padding(.trailing, 8)
                        Text("Loading trace…")
                            .foregroundStyle(.secondary)
                    }
                } else if let result = ragResult {
                    if let snapshot = result.snapshot {
                        if let available = snapshot.traceAvailable {
                            HStack {
                                Text("Trace")
                                    .foregroundStyle(.secondary)
                                Spacer()
                                Text(available ? "Available" : "Unavailable")
                                    .foregroundStyle(available ? .green : .secondary)
                            }
                        }

                        if let reason = snapshot.traceUnavailableReason {
                            HStack {
                                Text("Reason")
                                    .foregroundStyle(.secondary)
                                Spacer()
                                Text(reason)
                                    .font(.caption)
                                    .lineLimit(2)
                            }
                        }

                        if let count = snapshot.documentCount {
                            HStack {
                                Text("Documents retrieved")
                                    .foregroundStyle(.secondary)
                                Spacer()
                                Text("\(count)")
                            }
                        }

                        if let count = snapshot.graphCount {
                            HStack {
                                Text("Graph entries")
                                    .foregroundStyle(.secondary)
                                Spacer()
                                Text("\(count)")
                            }
                        }

                        if let latency = result.latencyMilliseconds {
                            HStack {
                                Text("Latency")
                                    .foregroundStyle(.secondary)
                                Spacer()
                                Text("\(latency) ms")
                            }
                        }

                        if let policy = snapshot.retrievalPolicy {
                            ForEach(policy.keys.sorted(), id: \.self) { key in
                                HStack {
                                    Text(key)
                                        .foregroundStyle(.secondary)
                                        .font(.caption)
                                    Spacer()
                                    Text(stringValue(policy[key]))
                                        .font(.caption)
                                        .lineLimit(1)
                                }
                            }
                        }

                        if let model = snapshot.modelSelection {
                            ForEach(model.keys.sorted(), id: \.self) { key in
                                HStack {
                                    Text(key)
                                        .foregroundStyle(.secondary)
                                        .font(.caption)
                                    Spacer()
                                    Text(stringValue(model[key]))
                                        .font(.caption)
                                        .lineLimit(1)
                                }
                            }
                        }

                        Text(result.message)
                            .font(.caption2)
                            .foregroundStyle(.secondary)
                    } else {
                        Text(result.message)
                            .foregroundStyle(.secondary)
                    }
                } else if let msg = ragMessage {
                    Text(msg)
                        .foregroundStyle(.secondary)
                } else {
                    Text("Tap Refresh Trace to load retrieval evidence.")
                        .font(.caption)
                        .foregroundStyle(.secondary)
                }
            }

            Section {
                Button {
                    Task { await loadRAGTrace() }
                } label: {
                    HStack {
                        Spacer()
                        if isLoadingRAG {
                            ProgressView()
                                .padding(.trailing, 6)
                        }
                        Image(systemName: "magnifyingglass")
                        Text("Refresh Trace")
                        Spacer()
                    }
                }
                .disabled(isLoadingRAG)
            }

            // Task Receipts section
            Section("Task Receipts") {
                if let responseTask {
                    NavigationLink("View response status", value: responseTask)
                }
                if isLoadingTasks {
                    HStack {
                        ProgressView()
                            .padding(.trailing, 8)
                        Text("Loading tasks…")
                            .foregroundStyle(.secondary)
                    }
                } else if let receipts = taskReceipts {
                    if receipts.isEmpty {
                        Text("No task receipts for this thread.")
                            .foregroundStyle(.secondary)
                    } else {
                        ForEach(Array(receipts.enumerated()), id: \.offset) { _, receipt in
                            VStack(alignment: .leading, spacing: 2) {
                                HStack {
                                    Text(receipt.event_type ?? receipt.task_id ?? "Unknown")
                                        .font(.caption)
                                        .fontWeight(.medium)
                                    Spacer()
                                    if let state = receipt.state {
                                        Text(state)
                                            .font(.caption2)
                                            .foregroundStyle(state == "terminal" ? .green : .secondary)
                                    }
                                }
                                if let taskId = receipt.task_id {
                                    Text(taskId)
                                        .font(.caption2)
                                        .foregroundStyle(.secondary)
                                        .lineLimit(1)
                                }
                            }
                            .padding(.vertical, 1)
                        }
                    }
                } else if let msg = tasksMessage {
                    Text(msg)
                        .foregroundStyle(.secondary)
                } else {
                    Text("Tap Refresh Tasks to load receipts.")
                        .font(.caption)
                        .foregroundStyle(.secondary)
                }
            }

            Section {
                Button {
                    Task { await loadTasks() }
                } label: {
                    HStack {
                        Spacer()
                        if isLoadingTasks {
                            ProgressView()
                                .padding(.trailing, 6)
                        }
                        Image(systemName: "list.bullet.clipboard")
                        Text("Refresh Tasks")
                        Spacer()
                    }
                }
                .disabled(isLoadingTasks)
            }
        }
    }

    private func stringValue(_ value: Any?) -> String {
        guard let value = value else { return "—" }
        if let str = value as? String { return str }
        if let num = value as? NSNumber { return num.stringValue }
        if let bool = value as? Bool { return bool ? "true" : "false" }
        return String(describing: value)
    }
}

// Derived on each render from this message; thread/account changes reuse the
// existing conversation identity/reset path and cannot reuse an artifact cache.
struct GuardianGenUIMessageRow: View {
    let message: ScoutChatMessageSummary
    var threadId: Int? = nil
    var renderingEnabled = ScoutGenerativeUI.renderingEnabled
    var isActive = true
    var body: some View {
        let presentation = ScoutGenerativeUI.presentation(for: message, enabled: renderingEnabled)
        let visible = ScoutChatMessageSummary(id: message.id, role: message.role,
            content: presentation.text, created_at: message.created_at, updated_at: message.updated_at)
        VStack(alignment: .leading, spacing: ScoutVisualStyle.inset) {
            if !presentation.text.isEmpty || presentation.artifacts.isEmpty {
                GuardianMessageRow(message: visible)
            }
            if let url = message.photoURL, let image = ScoutChatPhoto.thumbnail(from: url) {
                Image(decorative: image, scale: 1)
                    .resizable()
                    .scaledToFit()
                    .frame(maxWidth: 420, maxHeight: 320)
                    .clipShape(RoundedRectangle(cornerRadius: ScoutVisualStyle.radius))
                    .accessibilityHidden(true)
            }
            if let threadId, renderingEnabled { ScoutWidgetSaveControls(message: message, thread: threadId) }
            ForEach(Array(presentation.artifacts.enumerated()), id: \.offset) { _, artifact in
                switch artifact {
                case let .table(table):
                    ScoutGenUITableView(table: table)
                case let .openUI(program):
                    ScoutOpenUIProgramView(program: program)
                case let .sandbox(widget):
                    ScoutSandboxWidgetView(widget: widget, isActive: isActive)
                        .id(message.id)
                }
            }
        }
    }
}

/// Shared by the live thread and presentation previews. Opening options only
/// changes sheet state; every network operation requires an explicit action.
struct ScoutConversationBar: View {
    @ObservedObject var flow: ScoutComposerFlow
    var available = true
    var hasMessages = false
    var focusOnAppear = false
    var send: () -> Void = {}
    var sendOnly: () -> Void = {}
    var requestResponse: () -> Void = {}
    var checkResponse: () -> Void = {}
    @Environment(\.colorScheme) private var scheme
    @Environment(\.scoutAccentTheme) private var accentTheme
    @Environment(\.dynamicTypeSize) private var textSize
    @FocusState private var inputFocused: Bool
    @AccessibilityFocusState private var optionsFocused: Bool

    private var canSend: Bool { available && flow.canSubmit }

    var body: some View {
        HStack(alignment: .bottom, spacing: 4) {
            Button {
                inputFocused = false
                flow.optionsPresented = true
            } label: {
                Image(systemName: "plus").font(.title3)
                    .frame(width: ScoutVisualStyle.controlMinimum, height: ScoutVisualStyle.controlMinimum)
                    .contentShape(Circle())
            }
            .accessibilityLabel("Composer options")
            .accessibilityHint("Opens message and response options without sending")
            .accessibilityFocused($optionsFocused)

            TextField("Message Guardian…", text: $flow.draft, axis: .vertical)
                .lineLimit(1...5)
                .font(.body)
                .focused($inputFocused)
                .disabled(!available || flow.isWorking)
                .accessibilityLabel("Message Guardian")
                .padding(.vertical, 10)
                .frame(minHeight: ScoutVisualStyle.controlMinimum)

            Button(action: send) {
                Group {
                    if flow.isWorking { ProgressView().accessibilityLabel("Sending") }
                    else { Image(systemName: "arrow.up").font(.headline) }
                }
                .frame(width: ScoutVisualStyle.controlMinimum, height: ScoutVisualStyle.controlMinimum)
                .foregroundStyle(canSend ? (scheme == .dark ? Color.black : Color.white) : Color.secondary)
                .background {
                    if canSend {
                        ScoutFloatingSurface(Circle(), fill: accentTheme.tint)
                    }
                }
                .contentShape(Circle())
            }
            .accessibilityLabel(flow.isWorking ? "Sending message" : "Send message and request Guardian response")
            .disabled(!canSend)
        }
        .buttonStyle(.plain)
        .foregroundStyle(Color.primary)
        .padding(4)
        .background {
            ScoutFloatingSurface(RoundedRectangle(cornerRadius: 28, style: .continuous),
                                 focused: inputFocused, nativeGlass: true)
        }
        .frame(maxWidth: 760)
        .padding(.horizontal, 16)
        .padding(.vertical, 4)
        .background { accentTheme.readingBackground.ignoresSafeArea(.container, edges: .bottom) }
        .onAppear { if focusOnAppear { inputFocused = true } }
        .sheet(isPresented: $flow.optionsPresented, onDismiss: { optionsFocused = true }) {
            NavigationStack {
                List {
                    Button("Send message only") {
                        flow.optionsPresented = false
                        sendOnly()
                    }
                    .disabled(!available || !flow.canSubmit)
                    .accessibilityHint("Saves this draft without requesting a Guardian response")
                    Button("Request response") {
                        flow.optionsPresented = false
                        requestResponse()
                    }
                    .disabled(!available || !hasMessages || !flow.canRequestResponse)
                    .accessibilityHint("Requests a response to saved conversation content; does not send your draft")
                    if flow.phase == .pending {
                        Button("Check response status") {
                            flow.optionsPresented = false
                            checkResponse()
                        }
                        .accessibilityHint("Reads the existing task receipt without requesting new work")
                    }
                }
                .navigationTitle("Message options")
                .navigationBarTitleDisplayMode(.inline)
                .toolbar {
                    ToolbarItem(placement: .confirmationAction) {
                        Button("Done") { flow.optionsPresented = false }
                            .frame(minHeight: ScoutVisualStyle.controlMinimum)
                    }
                }
            }
            .presentationDetents(textSize.isAccessibilitySize ? [.medium, .large] : [.height(240), .medium])
            .presentationDragIndicator(.visible)
        }
    }
}

private struct ScoutDrawerSurface: View {
    @Environment(\.colorScheme) private var scheme
    @Environment(\.colorSchemeContrast) private var contrast
    @Environment(\.accessibilityReduceTransparency) private var reduceTransparency

    var body: some View {
        let face = scheme == .dark
            ? ScoutVisualStyle.color(CodexifyDesignTokens.Semantic.panelBg)
            : Color(uiColor: .systemBackground)
        let frame = CGFloat(CodexifyDesignTokens.Semantic.frame.logicalUnits)
        let rim = scheme == .light
            ? Color(uiColor: contrast == .increased ? .systemGray2 : .systemGray3)
            : ScoutVisualStyle.color(CodexifyDesignTokens.Semantic.panelBezel)
        ZStack(alignment: .trailing) {
            if reduceTransparency || contrast == .increased {
                Rectangle().fill(face)
            } else {
                Rectangle().fill(.regularMaterial)
                    .overlay(Rectangle().fill(face.opacity(0.9)))
            }
            ScoutDrawerRightEdge(inset: frame / 2)
                .stroke(rim, lineWidth: frame)
            ScoutDrawerRightEdge(inset: frame * 2.5)
                .stroke(rim.opacity(0.6), lineWidth: frame)
        }
        .clipShape(ScoutDrawerRightEdge(closed: true))
        .accessibilityHidden(true)
    }
}


// Most of each corner lies beyond the display; only its turn into the rim shows.
private struct ScoutDrawerRightEdge: Shape {
    var inset: CGFloat = 0
    var closed = false

    func path(in rect: CGRect) -> Path {
        let radius: CGFloat = 22
        let overflow: CGFloat = 6
        let right = rect.maxX - inset
        let top = rect.minY - overflow + inset
        let bottom = rect.maxY + overflow - inset
        let bend = max(0, radius - inset)
        var path = Path()
        path.move(to: CGPoint(x: right - bend, y: top))
        path.addQuadCurve(to: CGPoint(x: right, y: top + bend),
                          control: CGPoint(x: right, y: top))
        path.addLine(to: CGPoint(x: right, y: bottom - bend))
        path.addQuadCurve(to: CGPoint(x: right - bend, y: bottom),
                          control: CGPoint(x: right, y: bottom))
        if closed {
            path.addLine(to: CGPoint(x: rect.minX, y: bottom))
            path.addLine(to: CGPoint(x: rect.minX, y: top))
            path.closeSubpath()
        }
        return path
    }
}
