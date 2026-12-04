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
    var greetingRevision = 0
    @AppStorage("scout.activeEndpointProfile") private var storedProfileData: Data = Data()
    @AppStorage("scout.accountSessionGeneration") private var accountGeneration = 0
    @Environment(\.dynamicTypeSize) private var textSize
    @Environment(\.scoutAccentTheme) private var accentTheme
    @Environment(\.scoutOpenAuxiliary) private var openAuxiliary
    @Environment(\.scenePhase) private var scenePhase
    @FocusState private var searchFocused: Bool
    @State private var selectedThread: ThreadNav?
    @State private var selectedRoute: ScoutAppRoute = .guardian
    @State private var visitedRoutes: Set<ScoutAppRoute> = [.guardian]
    @State private var navigationPath = NavigationPath()
    @State private var isSidebarOpen = false
    @State private var isNavigationExpanded = false
    @AccessibilityFocusState private var historyButtonFocused: Bool
    @AccessibilityFocusState private var sidebarTitleFocused: Bool
    @StateObject private var conversation = ScoutConversationState()
    @StateObject private var composer = ScoutComposerFlow()
    @StateObject private var modelSelection = ScoutModelSelectionState()
    @State private var threads: [ScoutChatThreadSummary]?
    @State private var projects: [ScoutProject]?
    @State private var projectSelection = ScoutProjectSelection()
    @State private var sidebarTab = 0
    @State private var searchText = ""
    @State private var source = "all"
    @State private var projectsError: String?
    @State private var showNewProject = false
    @State private var newProjectName = ""
    @State private var projectIconInput = ""
    @State private var projectEditor: ScoutProjectEditorSession?
    @State private var projectWriteRevision = 0
    @State private var projectCreateError: String?
    @State private var isCreatingProject = false
    @State private var showProjectPicker = false
    @State private var confirmGuardianHome = false
    @State private var message: String?
    @State private var keychainError: String?
    @State private var isLoading = false
    @State private var draftID = UUID()
    @State private var draftFocusRequest: UUID?
    @State private var welcomeName: String?
    @State private var previousVisit: Date?
    @State private var welcomeDate = Date()

    private let keychainStore = ScoutKeychainStore()

    private var airReadOnly: Bool {
        guard let profile = try? JSONDecoder().decode(ScoutEndpointProfile.self, from: storedProfileData) else { return false }
        return ScoutAirAccountConfiguration.isAir(profile) && profile.authenticationMode == .remoteSession
    }

    var body: some View {
        GeometryReader { geometry in
            let usesWidePadLayout = UIDevice.current.userInterfaceIdiom == .pad && geometry.size.width >= 700
            let workspaceInset = usesWidePadLayout ? ScoutVisualStyle.inset * 1.5 : 0
            let showsTranscript = selectedRoute == .guardian && selectedThread != nil
            ZStack(alignment: .leading) {
                NavigationStack(path: $navigationPath) {
                    workspaceContent
                        .padding([.horizontal, .bottom], workspaceInset)
                        .padding(.top, showsTranscript ? 0 : workspaceInset)
                        .safeAreaPadding(.top, showsTranscript ? workspaceInset : 0)
                        .modifier(ScoutCanvas())
                        .navigationBarTitleDisplayMode(.inline)
                        .toolbarBackground(.hidden, for: .navigationBar)
                        .toolbar {
                            ToolbarItem(placement: .topBarLeading) {
                                Button("Show sidebar", systemImage: "sidebar.left") { openSidebar() }
                                    .accessibilityFocused($historyButtonFocused)
                            }
                            if !showsTranscript {
                                ToolbarItem(placement: .topBarTrailing) { ScoutAuxiliaryMenu() }
                            }
                        }
                        .navigationDestination(for: TaskNav.self) { nav in
                            TaskEventsView(taskId: nav.taskId, threadId: nav.threadId, conversation: conversation)
                        }
                        .navigationDestination(for: DocumentDetailNav.self) { nav in
                            DocumentDetailView(documentId: nav.documentId)
                        }
                        .sheet(isPresented: $showNewProject, onDismiss: {
                            projectIconInput = ""
                            projectCreateError = nil
                        }) {
                            NavigationStack {
                                Form {
                                    TextField("Project name", text: $newProjectName)
                                        .disabled(isCreatingProject)
                                    Section {
                                        TextField("Project icon", text: $projectIconInput, prompt: Text("📁"))
                                            .textInputAutocapitalization(.never)
                                            .autocorrectionDisabled()
                                            .disabled(isCreatingProject)
                                    } footer: {
                                        Text("Enter one emoji, or leave this blank to use the default folder.")
                                    }
                                    if let error = projectCreateError { Text(error).foregroundStyle(.red) }
                                    Button("Create") { Task { await createProject() } }
                                        .disabled(isCreatingProject ||
                                            newProjectName.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
                                    Button("Cancel", role: .cancel) {
                                        showNewProject = false; projectCreateError = nil
                                    }
                                    .disabled(isCreatingProject)
                                }.navigationTitle("New Project")
                            }
                            .interactiveDismissDisabled(isCreatingProject)
                        }
                }
                .allowsHitTesting(!isSidebarOpen)
                .accessibilityHidden(isSidebarOpen)

                if isSidebarOpen {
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
        .task(id: GreetingRefresh(phase: scenePhase, revision: greetingRevision)) {
            if scenePhase == .active { await loadWelcome() }
        }
        .onReceive(NotificationCenter.default.publisher(for: ScoutThreadRenamedNotification)) { _ in
            Task { await loadThreads() }
        }
        .onChange(of: sidebarTab) { _, _ in searchText = "" }
        .sheet(isPresented: $showProjectPicker) { draftProjectPicker }
        .sheet(item: $projectEditor) { editor in
            ScoutProjectEditorView(editor: editor) { edit in
                await saveProjectEdit(edit, in: editor)
            }
        }
        .confirmationDialog("Start a new General thread?", isPresented: $confirmGuardianHome,
                            titleVisibility: .visible) {
            Button("Discard Draft and Go Home", role: .destructive) { openGuardianHome() }
            Button("Cancel", role: .cancel) { }
        } message: {
            Text("Your unsent message will be discarded.")
        }
    }

    private var workspaceContent: some View {
        ZStack {
            routeLayer(.guardian) { conversationPane }
            if visitedRoutes.contains(.feed) {
                routeLayer(.feed) { ActivityStreamView() }
            }
            if visitedRoutes.contains(.library) {
                routeLayer(.library) { ArtifactsView(isActive: selectedRoute == .library) }
            }
            if visitedRoutes.contains(.spaces) {
                routeLayer(.spaces) { SpacesView() }
            }
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .navigationTitle(selectedRoute == .guardian ? "" : selectedRoute.title)
    }

    private func routeLayer<Content: View>(_ route: ScoutAppRoute, @ViewBuilder content: () -> Content) -> some View {
        content()
            .opacity(selectedRoute == route ? 1 : 0)
            .allowsHitTesting(selectedRoute == route)
            .accessibilityHidden(selectedRoute != route)
    }

    @ViewBuilder
    private var conversationPane: some View {
        if let thread = selectedThread {
            let project = ScoutProject.forConversation(threadID: thread.id, threads: threads, projects: projects)
            ThreadMessagesView(threadId: thread.id, threadTitle: thread.title, project: project, conversation: conversation,
                composer: composer, isActive: selectedRoute == .guardian,
                modelSelection: modelSelection, airReadOnly: airReadOnly,
                modelScope: airReadOnly ? nil : modelScope(for: thread.id),
                isSelectedThread: { selectedThread?.id == thread.id && selectedRoute == .guardian })
                .id(thread.id)
        } else if airReadOnly {
            ContentUnavailableView("Select an Air thread", systemImage: "bubble.left.and.bubble.right",
                description: Text("Open the sidebar to read your conversations."))
        } else {
            let selectedDraftID = draftID
            DraftThreadView(draftID: selectedDraftID, projectName: draftProjectName,
                captureProject: { projectSelection.captureDraftSubmission(in: projects) },
                greeting: ScoutWelcome.greeting(name: welcomeName, previousVisit: previousVisit, now: welcomeDate),
                focusRequest: draftFocusRequest, composer: composer, modelSelection: modelSelection,
                isActive: selectedRoute == .guardian,
                canSelectProject: projects != nil && !composer.isWorking,
                chooseProject: {
                    guard selectedThread == nil, draftID == selectedDraftID, selectedRoute == .guardian else { return }
                    showProjectPicker = true
                },
                isDraftCurrent: { selectedThread == nil && draftID == selectedDraftID },
                onCreated: { id, title in
                    openCreatedThread(id, title: title, draftID: selectedDraftID)
                })
                .id(selectedDraftID)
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
                        TextField(sidebarTab == 0 ? "Search threads…" : "Search projects…", text: $searchText)
                            .textFieldStyle(.plain)
                            .autocorrectionDisabled()
                            .focused($searchFocused)
                    }
                    .padding(.horizontal, ScoutVisualStyle.inset)
                    .frame(minHeight: ScoutVisualStyle.controlMinimum)
                    .background(Color(uiColor: .secondarySystemBackground), in: searchShape)
                    .overlay(searchShape.strokeBorder(searchFocused ? accentTheme.tint : Color(uiColor: .separator)))
                    if !storedProfileData.isEmpty || sidebarTab == 0 {
                        HStack(spacing: ScoutVisualStyle.inset / 2) {
                            if !storedProfileData.isEmpty && !airReadOnly {
                                Button("New Thread", systemImage: "square.and.pencil") {
                                    startNewThread()
                                }
                                .labelStyle(.iconOnly)
                                .disabled(projects == nil || isLoading)
                            }

                            if sidebarTab == 0 {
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
                    if sidebarTab == 0 {
                        sourceFilter
                    }
                    if isLoading { ProgressView("Loading sidebar…") }
                    if let keychainError { GuardianStatusRow(title: "Unable to load sidebar", detail: keychainError, error: true) }
                    if let projectsError { Text(projectsError).font(.caption).foregroundStyle(.secondary) }
                    if let message { Text(message).font(.caption).foregroundStyle(.secondary) }
                    if storedProfileData.isEmpty {
                        Text("Set up a connection in Settings to load conversations.").font(.subheadline).foregroundStyle(.secondary)
                    } else if sidebarTab == 0, let threads {
                        let visible = projects.map {
                            ScoutSidebarThreadFilter.inProject(threads, projectID: projectSelection.sidebarProjectID,
                                projects: $0, source: source, searchText: searchText)
                        } ?? ScoutSidebarThreadFilter.withoutProjects(threads, source: source, searchText: searchText)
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
                    } else if sidebarTab == 1 {
                        if let projects {
                            let query = searchText.trimmingCharacters(in: .whitespacesAndNewlines)
                            let visible = projects.filter { $0.archived_at == nil && (query.isEmpty || $0.name.localizedCaseInsensitiveContains(query)) }
                            if visible.isEmpty && !isLoading { Text("No matching projects.").foregroundStyle(.secondary) }
                            ForEach(visible) { project in
                                sidebarProjectTile(project)
                            }
                        }
                        if !airReadOnly {
                            Button {
                                closeSidebar()
                                showNewProject = true
                            } label: {
                                Label("New Project", systemImage: "plus.circle")
                                    .font(.body.weight(.semibold))
                                    .padding(.horizontal, ScoutVisualStyle.inset)
                                    .frame(maxWidth: .infinity, minHeight: ScoutVisualStyle.controlMinimum + ScoutVisualStyle.inset,
                                           alignment: .leading)
                                    .contentShape(Rectangle())
                            }.disabled(isLoading || (selectedThread == nil && composer.isWorking))
                                .buttonStyle(.plain)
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
        .onAppear { sidebarTitleFocused = true }
    }

    private var sidebarHeader: some View {
        HStack {
            Button {
                isNavigationExpanded.toggle()
            } label: {
                HStack(spacing: ScoutVisualStyle.inset / 2) {
                    Text("Codexify")
                        .font(.title.weight(.semibold))
                        .lineLimit(1)
                }
                .padding(.horizontal, ScoutVisualStyle.inset / 2)
                .frame(minHeight: ScoutVisualStyle.controlMinimum)
                .contentShape(Rectangle())
            }
            .accessibilityLabel(isNavigationExpanded ? "Codexify, collapse application navigation" : "Codexify, expand application navigation")
            .accessibilityValue(isNavigationExpanded ? "Expanded" : "Collapsed")
            .accessibilityFocused($sidebarTitleFocused)
            .accessibilityAction(named: Text("Close sidebar")) { closeSidebar() }
            Spacer()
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
                    if route == .guardian && !airReadOnly {
                        requestGuardianHome()
                    } else {
                        visitedRoutes.insert(route)
                        if !navigationPath.isEmpty { navigationPath.removeLast(navigationPath.count) }
                        selectedRoute = route
                        closeSidebar()
                    }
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
                        .modifier(ScoutAccentSelection(
                            shape: RoundedRectangle(cornerRadius: ScoutVisualStyle.radius, style: .continuous),
                            selected: selectedRoute == route
                        ))
                        .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .disabled(route == .guardian && composer.isWorking)
                .accessibilityHint(route == .guardian && !airReadOnly ? "Home. Starts a new thread in General." : "")
                .accessibilityAddTraits(selectedRoute == route ? .isSelected : [])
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
            sidebarTabButton("Threads", value: 0)
            sidebarTabButton("Projects", value: 1)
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
            if let generalProject {
                Button(generalProject.name) { projectSelection.selectSidebarProject(generalProject.id) }
            }
            ForEach((projects ?? []).filter { $0.id != generalProject?.id && $0.archived_at == nil }) { project in
                Button(project.name) { projectSelection.selectSidebarProject(project.id) }
            }
        } label: {
            HStack(spacing: ScoutVisualStyle.inset / 2) {
                Text(sidebarProjectName)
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
        .accessibilityValue(Text(sidebarProjectName))
        .disabled(projects == nil)
    }

    @ViewBuilder
    private func sidebarProjectTile(_ project: ScoutProject) -> some View {
        let selected = project.id == projectSelection.sidebarProjectID
        let select = {
            projectSelection.selectSidebarProject(project.id)
            searchText = ""
            sidebarTab = 0
        }
        if airReadOnly {
            projectTile(project, selected: selected)
                .onTapGesture(perform: select)
                .focusable(interactions: .activate)
                .onKeyPress(keys: [.return, .space], phases: .down) { _ in
                    select()
                    return .handled
                }
                .accessibilityElement(children: .ignore)
                .accessibilityLabel(Text(verbatim: project.name))
                .accessibilityAddTraits(selected ? [.isButton, .isSelected] : .isButton)
                .accessibilityAction { select() }
        } else {
            let edit = { openProjectEditor(project) }
            projectTile(project, selected: selected)
                .gesture(LongPressGesture().exclusively(before: TapGesture()).onEnded { gesture in
                    switch gesture {
                    case .first(true): edit()
                    case .second: select()
                    case .first(false): break
                    }
                })
                .focusable(interactions: .activate)
                .onKeyPress(keys: [.return, .space], phases: .down) { press in
                    if press.key == .return, press.modifiers == .shift {
                        edit()
                    } else if press.modifiers.isEmpty {
                        select()
                    } else {
                        return .ignored
                    }
                    return .handled
                }
                .accessibilityElement(children: .ignore)
                .accessibilityLabel(Text(verbatim: project.name))
                .accessibilityAddTraits(selected ? [.isButton, .isSelected] : .isButton)
                .accessibilityAction { select() }
                .accessibilityAction(named: Text("Edit Project")) { edit() }
        }
    }

    private func projectTile(_ project: ScoutProject, selected: Bool) -> some View {
        let shape = RoundedRectangle(cornerRadius: ScoutVisualStyle.radius, style: .continuous)
        return HStack(spacing: ScoutVisualStyle.inset) {
            if let icon = project.icon, !icon.isEmpty {
                Text(verbatim: icon).accessibilityHidden(true)
            } else {
                Image(systemName: "folder").accessibilityHidden(true)
            }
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
        .modifier(ScoutAccentSelection(shape: shape, selected: selected))
        .contentShape(Rectangle())
    }

    private var draftProjectPicker: some View {
        NavigationStack {
            ScrollView {
                LazyVStack(alignment: .leading, spacing: ScoutVisualStyle.inset / 2) {
                    ForEach((projects ?? []).filter { $0.archived_at == nil }) { project in
                        let selected = project.id == projectSelection.draftProject(in: projects)?.id
                        Button {
                            guard selectedThread == nil, selectedRoute == .guardian, !composer.isWorking else { return }
                            projectSelection.selectDraftProject(project.id)
                            showProjectPicker = false
                        } label: {
                            projectTile(project, selected: selected)
                        }
                        .buttonStyle(.plain)
                        .accessibilityAddTraits(selected ? .isSelected : [])
                        .disabled(composer.isWorking)
                    }
                }
                .padding(ScoutVisualStyle.inset)
            }
            .navigationTitle("Choose Project")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button("Done") { showProjectPicker = false }
                }
            }
        }
        .presentationDetents([.medium, .large])
        .presentationDragIndicator(.visible)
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
            .overlay(Capsule().strokeBorder(Color(uiColor: .separator)))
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
            .modifier(ScoutAccentSelection(shape: Capsule(), selected: selected))
            .contentShape(Capsule())
        }
        .buttonStyle(.plain)
        .accessibilityLabel(title)
        .accessibilityAddTraits(selected ? .isSelected : [])
    }

    private func sidebarTabButton(_ title: String, value: Int) -> some View {
        let selected = sidebarTab == value
        return Button(title) { sidebarTab = value }
            .font(.subheadline.weight(.semibold))
            .frame(maxWidth: .infinity, minHeight: ScoutVisualStyle.controlMinimum)
            .modifier(ScoutAccentSelection(shape: Capsule(), selected: selected))
            .contentShape(Capsule())
            .buttonStyle(.plain)
            .accessibilityAddTraits(selected ? .isSelected : [])
    }

    private var sidebarOpenGesture: some Gesture {
        DragGesture(minimumDistance: ScoutVisualStyle.inset)
            .onEnded { gesture in
                let movement = gesture.translation
                if ScoutSidebarGesture.opens(isOpen: isSidebarOpen, startX: gesture.startLocation.x,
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
        isSidebarOpen = true
    }

    private func closeSidebar() {
        isSidebarOpen = false
        searchFocused = false
        historyButtonFocused = true
    }

    private func selectThread(_ id: Int, title: String?) {
        if !navigationPath.isEmpty { navigationPath.removeLast(navigationPath.count) }
        if selectedThread?.id != id {
            composer.select(nil)
            if let profile = try? JSONDecoder().decode(ScoutEndpointProfile.self, from: storedProfileData) {
                conversation.select(.init(endpoint: profile, threadID: id))
            }
            setSelectedThread(ThreadNav(id: id, title: title))
        }
        selectedRoute = .guardian
        if isSidebarOpen { closeSidebar() }
    }

    private func startNewThread() {
        if !navigationPath.isEmpty { navigationPath.removeLast(navigationPath.count) }
        if selectedThread != nil {
            composer.select(nil)
            setSelectedThread(nil)
            beginDraft()
        }
        draftFocusRequest = UUID()
        selectedRoute = .guardian
        if isSidebarOpen { closeSidebar() }
    }

    private func requestGuardianHome() {
        guard !composer.isWorking else { return }
        if !composer.draft.isEmpty {
            confirmGuardianHome = true
        } else {
            openGuardianHome()
        }
    }

    private func openGuardianHome() {
        guard !composer.isWorking else { return }
        if !navigationPath.isEmpty { navigationPath.removeLast(navigationPath.count) }
        composer.select(nil)
        composer.draft = ""
        setSelectedThread(nil)
        projectSelection.selectSidebarProject(generalProject?.id)
        beginDraft()
        draftFocusRequest = nil
        source = "all"
        searchText = ""
        sidebarTab = 0
        selectedRoute = .guardian
        closeSidebar()
    }

    private func beginDraft() {
        draftID = UUID()
        projectSelection.beginDraft(in: projects)
    }

    private func modelScope(for threadID: Int?) -> ScoutModelSelectionScope? {
        guard let threadID,
              let profile = try? JSONDecoder().decode(ScoutEndpointProfile.self, from: storedProfileData) else { return nil }
        return .init(composerScope: .init(connection: .init(endpoint: profile), threadID: threadID,
                                          accountGeneration: accountGeneration))
    }

    private func setSelectedThread(_ thread: ThreadNav?) {
        modelSelection.activate(modelScope(for: thread?.id))
        selectedThread = thread
    }

    private func openCreatedThread(_ id: Int, title: String?, draftID: UUID) {
        guard selectedThread == nil, self.draftID == draftID,
              let profile = try? JSONDecoder().decode(ScoutEndpointProfile.self, from: storedProfileData) else { return }
        conversation.select(.init(endpoint: profile, threadID: id))
        setSelectedThread(ThreadNav(id: id, title: title))
        Task { await loadThreads() }
    }

    private struct GreetingRefresh: Equatable {
        let phase: ScenePhase
        let revision: Int
    }

    private func loadWelcome() async {
        let now = Date()
        welcomeDate = now
        guard let context = try? ScoutThreadActionContext.selected(),
              context.endpoint.authenticationMode == .remoteSession else { return }

        // The existing scope binds the visit dates to this connection and Guardian account.
        let key = "scout.welcome.visits." + context.scope
        let defaults = UserDefaults.standard
        var visits = defaults.data(forKey: key)
            .flatMap { try? JSONDecoder().decode(ScoutWelcome.Visits.self, from: $0) } ?? ScoutWelcome.Visits()
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = .current
        visits.record(now, calendar: calendar)
        if let encoded = try? JSONEncoder().encode(visits) { defaults.set(encoded, forKey: key) }
        previousVisit = visits.previous

        guard let profile = try? await ScoutWelcome.ProfileService().read(for: context), !Task.isCancelled,
              let current = try? ScoutThreadActionContext.selected(), context.isCurrent(current) else { return }
        welcomeName = profile.name
    }

    private var generalProject: ScoutProject? { ScoutProject.sidebarDefault(in: projects) }
    private var sidebarProjectName: String {
        ScoutProject.active(projectSelection.sidebarProjectID, in: projects)?.name ?? "Project unavailable"
    }

    private var draftProjectName: String {
        projectSelection.draftProject(in: projects)?.name
            ?? (projectSelection.draftProjectID == nil ? "Guardian default" : "Project unavailable")
    }

    private func loadThreads() async {
        guard !storedProfileData.isEmpty, !isLoading else { return }
        isLoading = true
        defer { isLoading = false }
        keychainError = nil; message = nil; projectsError = nil
        let profileData = storedProfileData
        let generation = accountGeneration
        let writeRevision = projectWriteRevision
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
        guard !Task.isCancelled, storedProfileData == profileData, accountGeneration == generation else { return }
        if writeRevision == projectWriteRevision {
            if let loaded = projectResult.projects {
                projects = loaded
                projectSelection.reconcileSidebar(in: loaded)
                projectSelection.resolveDraftDefaultIfNeeded(in: loaded)
            } else { projectsError = projectResult.message }
        }
        if let error = threadError { message = error } else { threads = allThreads }
    }

    private func createProject() async {
        let name = newProjectName.trimmingCharacters(in: .whitespacesAndNewlines)
        let input = projectIconInput.trimmingCharacters(in: .whitespacesAndNewlines)
        let icon = input.isEmpty ? nil : input
        let profileData = storedProfileData
        let generation = accountGeneration
        guard !airReadOnly, !isCreatingProject, projectEditor == nil, !name.isEmpty,
              let profile = try? JSONDecoder().decode(ScoutEndpointProfile.self, from: profileData) else { return }
        isCreatingProject = true
        defer { isCreatingProject = false }
        projectCreateError = nil
        let apiKey: String?
        do { apiKey = profile.authenticationMode == .localAPIKey ? try keychainStore.loadAPIKey(for: profile) : nil }
        catch { projectCreateError = "Could not load API key from Keychain."; return }

        let result = await ScoutProjectsService.request(endpoint: profile, apiKey: apiKey, name: name, icon: icon)
        guard !Task.isCancelled, storedProfileData == profileData, accountGeneration == generation else { return }
        guard let project = result.projects?.first else {
            projectCreateError = result.message
            return
        }
        projectWriteRevision += 1
        showNewProject = false
        newProjectName = ""
        projects = (projects ?? []).filter { $0.id != project.id } + [project]
        projectSelection.selectSidebarProject(project.id)
        sidebarTab = 0
        searchText = ""
        await loadThreads()
        if let warning = result.message, storedProfileData == profileData, accountGeneration == generation {
            projectsError = warning
        }
    }

    private func openProjectEditor(_ project: ScoutProject) {
        guard !airReadOnly, isSidebarOpen, sidebarTab == 1, !showNewProject, !isCreatingProject,
              projectEditor == nil, let current = ScoutProject.active(project.id, in: projects) else { return }
        projectEditor = ScoutProjectEditorSession(project: current,
            canEditIcon: current.system_role == nil && current.id != generalProject?.id,
            profileData: storedProfileData, accountGeneration: accountGeneration)
    }

    private func saveProjectEdit(_ edit: ScoutProjectEdit, in editor: ScoutProjectEditorSession) async -> String? {
        guard !airReadOnly else { return "Project changes are unavailable for this Air account." }
        let writeRevision = projectWriteRevision
        let isCurrent: @MainActor () -> Bool = {
            projectEditor?.id == editor.id && projectWriteRevision == writeRevision
                && UserDefaults.standard.data(forKey: "scout.activeEndpointProfile") == editor.profileData
                && UserDefaults.standard.integer(forKey: "scout.accountSessionGeneration") == editor.accountGeneration
        }
        guard isCurrent(), !Task.isCancelled else { return nil }
        guard let profile = try? JSONDecoder().decode(ScoutEndpointProfile.self, from: editor.profileData) else {
            return "Could not load the saved endpoint profile."
        }
        let apiKey: String?
        do { apiKey = profile.authenticationMode == .localAPIKey ? try keychainStore.loadAPIKey(for: profile) : nil }
        catch { return "Could not load API key from Keychain." }

        let result = await ScoutProjectsService.update(edit,
            endpoint: profile, apiKey: apiKey, isCurrent: isCurrent)
        guard isCurrent(), !Task.isCancelled else { return nil }
        guard let saved = result.projects?.first else {
            return result.message ?? "Could not confirm the Project update."
        }
        projectWriteRevision += 1
        if let index = projects?.firstIndex(where: { $0.id == saved.id }) {
            projects?[index] = saved
        } else {
            projects = (projects ?? []) + [saved]
        }
        projectEditor = nil
        return nil
    }
}

private struct ScoutProjectEditorSession: Identifiable {
    let id = UUID()
    let project: ScoutProject
    let canEditIcon: Bool
    let profileData: Data
    let accountGeneration: Int
}

private struct ScoutProjectEditorView: View {
    let editor: ScoutProjectEditorSession
    let save: (ScoutProjectEdit) async -> String?
    @Environment(\.dismiss) private var dismiss
    @State private var name: String
    @State private var icon: String
    @State private var isSaving = false
    @State private var errorMessage: String?

    init(editor: ScoutProjectEditorSession, save: @escaping (ScoutProjectEdit) async -> String?) {
        self.editor = editor
        self.save = save
        _name = State(initialValue: editor.project.name)
        _icon = State(initialValue: editor.project.icon ?? "")
    }

    var body: some View {
        let edit = ScoutProjectEdit(project: editor.project, name: name, iconInput: editor.canEditIcon ? icon : nil)
        NavigationStack {
            Form {
                TextField("Project name", text: $name)
                    .disabled(isSaving)
                if editor.canEditIcon {
                    Section {
                        TextField("Project emoji", text: $icon, prompt: Text("📁"))
                            .textInputAutocapitalization(.never)
                            .autocorrectionDisabled()
                            .disabled(isSaving)
                    } footer: {
                        Text("Enter one emoji, or leave this blank to use the folder icon.")
                    }
                }
                if isSaving { ProgressView("Saving Project…") }
                if let errorMessage { Text(errorMessage).foregroundStyle(.red) }
            }
            .navigationTitle("Edit Project")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button("Cancel", role: .cancel) { dismiss() }
                        .disabled(isSaving)
                }
                ToolbarItem(placement: .confirmationAction) {
                    Button("Save") {
                        guard !isSaving else { return }
                        isSaving = true
                        errorMessage = nil
                        Task {
                            errorMessage = await save(edit)
                            isSaving = false
                        }
                    }
                    .disabled(isSaving || edit.isEmpty)
                }
            }
        }
        .interactiveDismissDisabled(isSaving)
    }
}

private struct ScoutProjectBadge: View {
    let project: ScoutProject?

    private var name: Text {
        if let project { Text(verbatim: project.name) }
        else { Text("Project unavailable") }
    }

    // Read the full name on the stable menu control, even while the badge fades.
    var accessibilityProject: Text {
        if let project { Text("Project: \(project.name)") }
        else { Text("Project unavailable") }
    }

    var body: some View {
        HStack(spacing: ScoutVisualStyle.inset / 2) {
            Group {
                if let icon = project?.icon, !icon.isEmpty {
                    Text(verbatim: icon)
                } else {
                    Image(systemName: "folder")
                }
            }
            .fixedSize()
            name
                .lineLimit(1)
                .truncationMode(.tail)
        }
        .font(.subheadline.weight(.semibold))
        .padding(.horizontal, ScoutVisualStyle.inset)
        .padding(.vertical, ScoutVisualStyle.inset / 2)
        .modifier(ScoutConversationIdentitySurface())
        .allowsHitTesting(false)
        .accessibilityHidden(true)
    }
}

// MARK: - New Thread Draft

private struct DraftThreadView: View {
    let draftID: UUID
    let projectName: String
    let captureProject: () -> ScoutProjectSelection.DraftSubmission?
    let greeting: String
    let focusRequest: UUID?
    @ObservedObject var composer: ScoutComposerFlow
    @ObservedObject var modelSelection: ScoutModelSelectionState
    let isActive: Bool
    let canSelectProject: Bool
    let chooseProject: () -> Void
    let isDraftCurrent: () -> Bool
    let onCreated: (Int, String?) -> Void

    @AppStorage("scout.activeEndpointProfile") private var storedProfileData: Data = Data()
    @AppStorage("scout.accountSessionGeneration") private var accountGeneration = 0
    private let keychainStore = ScoutKeychainStore()

    private var composerScope: ScoutComposerFlow.Scope? {
        guard let profile = try? JSONDecoder().decode(ScoutEndpointProfile.self, from: storedProfileData) else { return nil }
        return .init(connection: .init(endpoint: profile), threadID: nil, accountGeneration: accountGeneration, draftID: draftID)
    }

    private var modelScope: ScoutModelSelectionScope? {
        guard let scope = composerScope else { return nil }
        return .init(composerScope: scope)
    }

    private var modelControl: ((Binding<Bool>) -> ScoutThreadModelControl)? {
        guard let modelScope else { return nil }
        return { inputFocus in
            ScoutThreadModelControl(selection: modelSelection, scope: modelScope, inputFocus: inputFocus,
                isActive: isActive, isCurrent: isDraftCurrent,
                canChange: { composer.scope == composerScope && composer.canWrite })
        }
    }

    var body: some View {
        GeometryReader { geometry in
            ScrollView {
                VStack(spacing: ScoutVisualStyle.inset) {
                    Text(greeting)
                        .font(.largeTitle.bold())
                        .multilineTextAlignment(.center)
                        .accessibilityAddTraits(.isHeader)
                    if composer.isWaitingForReply {
                        GuardianReplyProgress()
                    } else if let status = composer.status {
                        Text(status)
                            .font(.caption)
                            .foregroundStyle(composer.isError ? Color.primary : Color.secondary)
                    } else if composerScope == nil {
                        Text("Connect to Guardian in Settings to start a conversation.")
                            .font(.subheadline)
                            .foregroundStyle(.secondary)
                    }
                }
                .multilineTextAlignment(.center)
                .padding(ScoutVisualStyle.inset)
                .frame(maxWidth: .infinity, minHeight: geometry.size.height)
            }
            .scrollDismissesKeyboard(.interactively)
        }
        .safeAreaInset(edge: .bottom, spacing: 0) {
            ScoutConversationBar(flow: composer, available: composerScope != nil, focusRequest: focusRequest,
                send: { Task { await submitMessage() } },
                sendOnly: { Task { await submitMessage(messageOnly: true) } },
                modelControl: modelControl,
                draftProject: composerScope.map { _ in
                    .init(name: projectName, canSelect: canSelectProject, choose: chooseProject)
                })
        }
        .task(id: composerScope) {
            guard isDraftCurrent(), !Task.isCancelled else { return }
            composer.select(composerScope)
            modelSelection.activate(modelScope)
        }
    }

    private func submitMessage(messageOnly: Bool = false) async {
        guard let scope = composerScope, composer.scope == scope, composer.canSubmit,
              let profile = try? JSONDecoder().decode(ScoutEndpointProfile.self, from: storedProfileData) else { return }
        do {
            let context = try ScoutThreadActionContext.selected()
            guard ScoutConnectionIdentity(endpoint: context.endpoint) == scope.connection else { return }
            let apiKey = profile.authenticationMode == .localAPIKey ? try keychainStore.loadAPIKey(for: profile) : nil
            let current = {
                composerScope == scope && isDraftCurrent() &&
                    UserDefaults.standard.integer(forKey: "scout.accountSessionGeneration") == scope.accountGeneration &&
                    (try? ScoutThreadActionContext.selected()).map { context.isCurrent($0) } == true
            }
            guard current(), !Task.isCancelled else { return }
            guard let assignment = captureProject() else {
                composer.report("Nothing was sent. Choose an available Project from the composer.")
                return
            }
            let effort = messageOnly ? nil : modelSelection.pendingEffort(scope: modelScope)
            if !messageOnly, modelSelection.effort != "default", effort == nil {
                composer.report("Refresh Models before sending with thinking effort.")
                return
            }
            let created = await composer.submitDraft(scope: scope, account: context.scope, modelSelection: modelSelection,
                messageOnly: messageOnly, isCurrent: current,
                create: { text in
                    await ScoutGuardianFirstMessageService.send(
                        endpoint: profile, content: text, projectID: assignment.projectID, apiKey: apiKey
                    )
                },
                complete: { id in
                    let threadScope = ScoutModelSelectionScope(composerScope: .init(
                        connection: scope.connection, threadID: id, accountGeneration: scope.accountGeneration))
                    return await modelSelection.completeWithEffort(effort, scope: threadScope,
                        messageID: composer.acceptedMessageID, endpoint: profile, threadID: id,
                        apiKey: apiKey, isCurrent: current)
                })
            guard let created, let id = created.threadID, current() else { return }
            onCreated(id, created.threadTitle)
        } catch {
            composer.report("Nothing was sent. \(error.localizedDescription)")
        }
    }
}

struct ScoutDraftProjectControl {
    let name: String
    let canSelect: Bool
    let choose: () -> Void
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
    let project: ScoutProject?
    @ObservedObject var conversation: ScoutConversationState
    @ObservedObject var composer: ScoutComposerFlow
    let isActive: Bool
    @ObservedObject var modelSelection: ScoutModelSelectionState
    let airReadOnly: Bool
    let modelScope: ScoutModelSelectionScope?
    let isSelectedThread: () -> Bool
    @Environment(\.scenePhase) private var scenePhase
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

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
    @State private var badgeVisibility: ScoutProjectBadgeVisibility = .hidden
    @AccessibilityFocusState private var moreOptionsFocused: Bool

    private let keychainStore = ScoutKeychainStore()

    private var showsIdentity: Bool {
        guard scenePhase == .active else { return false }
        if #available(iOS 18, *) { return badgeVisibility.showsBadge }
        return true
    }

    var body: some View {
        scrollResponsiveTranscript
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
        .safeAreaInset(edge: .bottom, spacing: 0) {
            if !airReadOnly {
                ScoutConversationBar(flow: composer, available: composerScope != nil,
                    hasMessages: messages?.isEmpty == false || composer.acceptedMessageID != nil,
                    send: { Task { await submitMessage() } },
                    sendOnly: { Task { await submitMessage(messageOnly: true) } },
                    requestResponse: { Task { await submitMessage(responseOnly: true) } },
                    checkResponse: { requestResponseRecovery() },
                    responsesAvailable: modelSelection.allowsResponse(for: modelScope),
                    modelControl: modelControl)
            }
        }
        .navigationBarTitleDisplayMode(.inline)
        .toolbarBackground(.hidden, for: .navigationBar)
        .toolbar {
            if isActive {
                let badge = ScoutProjectBadge(project: project)
                ToolbarItem(placement: .principal) {
                    badge
                        .opacity(showsIdentity ? 1 : 0)
                        .animation(reduceMotion ? nil : .easeInOut(duration: showsIdentity ? 0.18 : 0.3), value: showsIdentity)
                }
                ToolbarItem(placement: .topBarTrailing) {
                    ScoutAuxiliaryMenu {
                        Section {
                            if !airReadOnly {
                                Button("Thread details", systemImage: "info.circle") {
                                    showThreadDetails = true
                                }
                                .accessibilityHint("Opens documents, retrieval evidence, and task receipts for this thread")
                                Button("Rename thread", systemImage: "pencil") {
                                    renameTitle = displayedTitle ?? threadTitle ?? ""
                                    renameError = nil
                                    showRename = true
                                }
                            }
                            Button("Refresh messages", systemImage: "arrow.clockwise") {
                                Task { await refreshMessages() }
                            }
                        }
                    }
                    .accessibilityValue(badge.accessibilityProject)
                    .accessibilityFocused($moreOptionsFocused)
                }
            }
        }
        .sheet(isPresented: $showThreadDetails, onDismiss: { moreOptionsFocused = true }) {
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
        .task(id: isActive ? modelScope : nil) {
            guard let modelScope, isSelectedThread() else { return }
            modelSelection.activate(modelScope)
            if modelSelection.threadRead == .idle, modelSelection.writeStatus(for: modelScope).allowsSelection {
                await modelSelection.refreshThread(scope: modelScope, isCurrent: isSelectedThread)
            }
        }
        .onChange(of: modelSelection.allowsResponse(for: modelScope), initial: true) { _, allowed in
            if allowed, let scope = composerScope, let modelScope,
               modelSelection.scope == modelScope, isSelectedThread() {
                composer.modelConfigurationConfirmed(scope: scope)
            }
        }
        .task(id: refreshNotice) { [refreshNotice] in
            guard let refreshNotice, !Task.isCancelled else { return }
            AccessibilityNotification.Announcement("Messages refreshed").post()
            try? await Task.sleep(for: .seconds(3))
            guard !Task.isCancelled, self.refreshNotice == refreshNotice else { return }
            self.refreshNotice = nil
        }
        .onAppear { orientProjectBadge() }
        .onChange(of: isActive) { _, _ in orientProjectBadge() }
        .onDisappear {
            refreshNotice = nil
            badgeVisibility = .hidden
        }
        .task(id: badgeVisibility) { [scheduled = badgeVisibility] in
            guard let deadline = scheduled.deadline else { return }
            do { try await Task.sleep(until: deadline, clock: .continuous) }
            catch { return }
            guard !Task.isCancelled, scenePhase == .active, isSelectedThread() else { return }
            badgeVisibility.advance(from: scheduled, now: .now)
        }
        .task(id: composer.taskID) { await observeResponse() }
        .task(id: pendingResponseID) {
            if pendingResponseID != nil { await watchResponseConnectivity() }
        }
        .task(id: responseRecoveryKey) {
            if let recovery = responseRecoveryKey { await recoverResponse(recovery) }
        }
        .onChange(of: scenePhase) { _, phase in
            if phase != .active { badgeVisibility = .hidden }
            if phase == .active {
                if pendingResponseID != nil {
                    requestResponseRecovery()
                } else {
                    Task { await loadMessages() }
                }
            }
        }
        .sheet(isPresented: $showRename, onDismiss: { moreOptionsFocused = true }) {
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

    @ViewBuilder
    private var scrollResponsiveTranscript: some View {
        if #available(iOS 26, *) {
            transcriptObservingScrollPhase
                .scrollEdgeEffectHidden(true, for: .top)
        } else if #available(iOS 18, *) {
            transcriptObservingScrollPhase
        } else {
            conversationList
        }
    }

    private func orientProjectBadge() {
        guard #available(iOS 18, *) else { return }
        badgeVisibility = .orientation(threadID: isActive && scenePhase == .active ? threadId : nil, now: .now)
    }

    private struct TranscriptScrollSample: Equatable {
        let offset: CGFloat
        let contentSize: CGSize
        let containerSize: CGSize
        let insets: EdgeInsets
    }

    @available(iOS 18, *)
    private var transcriptObservingScrollPhase: some View {
        conversationList
            .onScrollPhaseChange { _, phase in
                guard isActive, scenePhase == .active else { return }
                switch phase {
                case .interacting, .decelerating: badgeVisibility.scrollBegan()
                case .idle: badgeVisibility.scrollEnded(now: .now)
                default: break
                }
            }
            .onScrollGeometryChange(for: TranscriptScrollSample.self, of: { geometry in
                TranscriptScrollSample(offset: (geometry.contentOffset.y + geometry.contentInsets.top).rounded(),
                                       contentSize: geometry.contentSize, containerSize: geometry.containerSize,
                                       insets: geometry.contentInsets)
            }) { previous, current in
                // Track wheel/trackpad movement without treating a relayout as a scroll.
                guard isActive, scenePhase == .active, previous.offset != current.offset,
                      previous.contentSize == current.contentSize, previous.containerSize == current.containerSize,
                      previous.insets == current.insets else { return }
                badgeVisibility.indirectScrollMoved(now: .now)
            }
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
                            GuardianGenUIMessageRow(message: msg, threadId: threadId, isActive: isActive)
                                .listRowBackground(Color.clear)
                                .listRowSeparator(.hidden)
                        }
                    }
                }
            }

            if let scope = composerScope, composer.scope == scope, isSelectedThread(),
               composer.phase == .pending, !composer.provisionalReply.isEmpty {
                Section {
                    VStack(alignment: .leading, spacing: ScoutVisualStyle.inset) {
                        Text("Guardian").font(.headline)
                        Text("Reply in progress").font(.caption).foregroundStyle(.secondary)
                        Text(verbatim: composer.provisionalReply)
                            .textSelection(.enabled)
                    }
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .padding(.vertical, ScoutVisualStyle.inset)
                    .listRowBackground(Color.clear)
                    .listRowSeparator(.hidden)
                }
            }

            if composer.isWaitingForReply && composer.provisionalReply.isEmpty {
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
        .contentMargins(.horizontal, 0, for: .scrollContent)
        .scrollContentBackground(.hidden)
        .scrollDismissesKeyboard(.interactively)
        .scrollBounceBehavior(.always, axes: .vertical)
        .refreshable { await refreshMessages() }
    }

    private var inspectorList: some View {
        GuardianThreadDetailsContent(
            threadTitle: (displayedTitle ?? threadTitle).flatMap { $0.isEmpty ? nil : $0 } ?? "Thread \(threadId)",
            projectName: project?.name ?? "Project unavailable",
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
        guard let profile = try? JSONDecoder().decode(ScoutEndpointProfile.self, from: storedProfileData) else { return nil }
        return .init(connection: .init(endpoint: profile), threadID: threadId, accountGeneration: accountGeneration)
    }

    private var modelControl: ((Binding<Bool>) -> ScoutThreadModelControl)? {
        guard let modelScope else { return nil }
        return { inputFocus in
            ScoutThreadModelControl(selection: modelSelection, scope: modelScope, inputFocus: inputFocus,
                isActive: isActive, isCurrent: isSelectedThread,
                canChange: {
                    composer.scope == composerScope && (composer.canWrite || composer.canRequestResponse)
                })
        }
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
        guard messageOnly || modelSelection.allowsResponse(for: modelScope),
              let scope = composerScope,
              let profile = try? JSONDecoder().decode(ScoutEndpointProfile.self, from: storedProfileData) else { return }
        do {
            let context = try ScoutThreadActionContext.selected()
            let apiKey = profile.authenticationMode == .localAPIKey ? try keychainStore.loadAPIKey(for: profile) : nil
            let current = {
                composerScope == scope && conversation.selection == .init(endpoint: profile, threadID: threadId) &&
                    (try? ScoutThreadActionContext.selected()).map { context.isCurrent($0) } == true
            }
            let effort = messageOnly ? nil : modelSelection.pendingEffort(scope: modelScope)
            if !messageOnly, modelSelection.effort != "default", effort == nil {
                composer.report("Refresh Models before sending with thinking effort.")
                return
            }
            let complete = {
                await modelSelection.completeWithEffort(effort, scope: modelScope,
                    messageID: composer.acceptedMessageID, endpoint: profile, threadID: threadId,
                    apiKey: apiKey, isCurrent: current)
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
                                                                 messageID: event.parsedData?["message_id"] as? Int,
                                                                 isCurrent: isCurrent) {
                        await readRecoveredMessages(profile: profile, apiKey: apiKey, isCurrent: isCurrent)
                    }
                    if !finished, !Task.isCancelled, isCurrent() { requestResponseRecovery() }
                    return
                }
                composer.observeProgress(event, taskID: taskID, scope: scope)
                composer.observeReplyChunk(event, taskID: taskID, scope: scope)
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
        let outcome = await conversation.refresh(endpoint: profile, threadID: threadId, apiKey: apiKey,
            isCurrent: isCurrent, requiredAssistantID: composer.completedReplyMessageID,
            willPublish: { composer.discardProvisionalReply() })
        if case .refreshed? = outcome, isCurrent(), !Task.isCancelled { statusMessage = nil }
        return outcome
    }

    private func refreshMessages() async {
        if pendingResponseID != nil {
            requestResponseRecovery()
            return
        }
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
    var threadTitle: String? = nil
    var projectName: String? = nil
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
            if let threadTitle {
                Section("Title") {
                    Text(threadTitle)
                        .textSelection(.enabled)
                    if let projectName {
                        LabeledContent("Project") { Text(verbatim: projectName) }
                    }
                }
            }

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
            content: presentation.text, created_at: message.created_at, updated_at: message.updated_at, metadata: message.metadata)
        VStack(alignment: .leading, spacing: ScoutVisualStyle.inset) {
            if !presentation.text.isEmpty || presentation.artifacts.isEmpty {
                GuardianMessageRow(message: visible)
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
    var focusRequest: UUID?
    var send: () -> Void = {}
    var sendOnly: () -> Void = {}
    var requestResponse: () -> Void = {}
    var checkResponse: () -> Void = {}
    var responsesAvailable = true
    var modelControl: ((Binding<Bool>) -> ScoutThreadModelControl)?
    var draftProject: ScoutDraftProjectControl?
    @Environment(\.dynamicTypeSize) private var textSize
    @State private var choosingDraftProject = false
    @State private var inputFocused = false
    @AccessibilityFocusState private var optionsFocused: Bool

    private var canSend: Bool { available && responsesAvailable && flow.canSubmit }

    private func submitDraft() {
        guard canSend else { return }
        send()
    }

    var body: some View {
        messageInput
        .onChange(of: focusRequest, initial: true) { _, request in
            if request != nil, available { inputFocused = true }
        }
        .sheet(isPresented: $flow.optionsPresented, onDismiss: optionsDismissed) {
            NavigationStack {
                List {
                    if let draftProject {
                        Button {
                            choosingDraftProject = true
                            flow.optionsPresented = false
                        } label: {
                            LabeledContent("Choose project", value: draftProject.name)
                        }
                        .disabled(!draftProject.canSelect)
                        .accessibilityHint("Choose where this new thread will be saved. Keeps your message draft.")
                    }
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
                    .disabled(!available || !responsesAvailable || !hasMessages || !flow.canRequestResponse)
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
            .presentationDetents(textSize.isAccessibilitySize ? [.large] :
                [.height(draftProject == nil ? 240 : 300), .medium, .large])
            .presentationDragIndicator(.visible)
        }
    }

    private func optionsDismissed() {
        if choosingDraftProject {
            choosingDraftProject = false
            draftProject?.choose()
        } else {
            optionsFocused = true
        }
    }

    private var messageInput: some View {
        ScoutComposerLayout {
            optionsButton
            draftInput
            HStack(spacing: 0) {
                if let modelControl {
                    modelControl($inputFocused)
                        .disabled(flow.optionsPresented)
                }
                sendButton
            }
        }
        .buttonStyle(.plain)
        .foregroundStyle(Color.primary)
        .padding(.horizontal, ScoutVisualStyle.inset / 3)
        .background {
            ScoutFloatingSurface(RoundedRectangle(cornerRadius: ScoutVisualStyle.radius), focused: inputFocused)
        }
        .padding(ScoutVisualStyle.inset)
    }

    private var optionsButton: some View {
        Button {
            inputFocused = false
            flow.optionsPresented = true
        } label: {
            Image(systemName: "plus").font(.title3)
                .frame(width: ScoutVisualStyle.controlMinimum, height: ScoutVisualStyle.controlMinimum)
                .contentShape(Rectangle())
        }
        .accessibilityLabel("Composer options")
        .accessibilityHint("Opens message and response options without sending")
        .accessibilityFocused($optionsFocused)
    }

    private var draftInput: some View {
        ScoutComposerTextInput(text: $flow.draft, isFocused: $inputFocused, submit: submitDraft)
            .overlay(alignment: .topLeading) {
                if flow.draft.isEmpty {
                    Text("Message Guardian…")
                        .font(.body)
                        .lineLimit(1)
                        .foregroundStyle(.tertiary)
                        .allowsHitTesting(false)
                        .accessibilityHidden(true)
                }
            }
            .disabled(!available || flow.isWorking)
            .padding(.horizontal, ScoutVisualStyle.inset / 2)
            .padding(.vertical, ScoutVisualStyle.inset * 0.75)
    }

    private var sendButton: some View {
        let faceSize = ScoutVisualStyle.controlMinimum - ScoutVisualStyle.inset
        return Button(action: submitDraft) {
            Group {
                if flow.isWorking { ProgressView() }
                else { Image(systemName: "arrow.up").font(.headline) }
            }
            .frame(width: faceSize, height: faceSize)
            .modifier(ScoutAccentSelection(
                shape: RoundedRectangle(cornerRadius: ScoutVisualStyle.inset),
                selected: canSend, inactiveForeground: .secondary
            ))
            .frame(width: ScoutVisualStyle.controlMinimum, height: ScoutVisualStyle.controlMinimum)
            .contentShape(Rectangle())
        }
        .accessibilityLabel(flow.isWorking ? "Sending message" : "Send message and request Guardian response")
        .disabled(!canSend)
    }
}

/// Reposition the controls around the same editor so wrapping never replaces
/// the first responder or changes the text selection.
private struct ScoutComposerLayout: Layout {
    func sizeThatFits(proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) -> CGSize {
        let layout = measure(width: proposal.width, subviews: subviews)
        return CGSize(width: layout.width, height: layout.controlsBelow
            ? layout.input.height + layout.controlsHeight : layout.controlsHeight)
    }

    func placeSubviews(in bounds: CGRect, proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) {
        let layout = measure(width: bounds.width, subviews: subviews)
        let controlsY = bounds.minY + (layout.controlsBelow ? layout.input.height : 0)
        subviews[0].place(at: CGPoint(x: bounds.minX, y: controlsY), anchor: .topLeading, proposal: .unspecified)
        subviews[1].place(
            at: CGPoint(x: bounds.minX + (layout.controlsBelow ? 0 : layout.leadingWidth),
                        y: bounds.minY + (layout.controlsBelow ? 0 : (layout.controlsHeight - layout.input.height) / 2)),
            anchor: .topLeading,
            proposal: ProposedViewSize(layout.input)
        )
        subviews[2].place(at: CGPoint(x: bounds.maxX, y: controlsY), anchor: .topTrailing, proposal: .unspecified)
    }

    private func measure(width proposedWidth: CGFloat?, subviews: Subviews)
        -> (width: CGFloat, leadingWidth: CGFloat, controlsHeight: CGFloat, input: CGSize, controlsBelow: Bool) {
        let leading = subviews[0].sizeThatFits(.unspecified)
        let trailing = subviews[2].sizeThatFits(.unspecified)
        let controlsWidth = leading.width + trailing.width
        let controlsHeight = max(leading.height, trailing.height)
        let width = max(controlsWidth, proposedWidth.flatMap { $0.isFinite ? $0 : nil }
            ?? (controlsWidth + subviews[1].sizeThatFits(.unspecified).width))
        let inlineWidth = width - controlsWidth
        let inlineHeight = subviews[1].sizeThatFits(ProposedViewSize(width: inlineWidth, height: nil)).height
        let controlsBelow = inlineWidth < controlsHeight || inlineHeight > controlsHeight
        let inputWidth = controlsBelow ? width : inlineWidth
        let inputHeight = controlsBelow
            ? subviews[1].sizeThatFits(ProposedViewSize(width: inputWidth, height: nil)).height : inlineHeight
        return (width, leading.width, controlsHeight, CGSize(width: inputWidth, height: inputHeight), controlsBelow)
    }
}

struct ScoutThreadModelControl: View {
    @ObservedObject var selection: ScoutModelSelectionState
    let scope: ScoutModelSelectionScope
    let inputFocus: Binding<Bool>
    let isActive: Bool
    let isCurrent: () -> Bool
    let canChange: () -> Bool

    @Environment(\.dynamicTypeSize) private var textSize
    // Allow room for “Anthropic,” the two header controls, and their spacing.
    @ScaledMetric(relativeTo: .headline) private var providerTitleWidth = 92.0
    @State private var pickerRowsHeight: CGFloat = 0
    @State private var isPresented = false
    @State private var providerID: String?
    @State private var isEffortPresented = false
    @State private var restoreInput = false
    @AccessibilityFocusState private var triggerFocused: Bool

    private var saved: ScoutThreadModelSnapshot? {
        selection.scope == scope ? selection.confirmed : nil
    }

    private var catalog: ScoutModelSelectionState.Catalog {
        selection.scope == scope ? selection.catalog : .idle
    }

    private var staged: ScoutModelChoice? {
        guard selection.draftIntent?.scope == scope else { return nil }
        return selection.draftIntent?.choice
    }

    private var write: ScoutModelSelectionState.Write { selection.writeStatus(for: scope) }

    private var changeUnconfirmed: Bool {
        write.blocksResponse && write != .pending
    }

    private var choices: [ScoutModelChoice] {
        guard case .loaded(let snapshot) = catalog, snapshot.inventoryState == .available else { return [] }
        return snapshot.models
    }

    private var providerGroups: [ScoutModelProviderGroup] {
        guard case .loaded(let snapshot) = catalog, snapshot.inventoryState == .available else { return [] }
        return snapshot.providerGroups
    }

    private var activeProvider: ScoutModelProviderGroup? {
        providerGroups.first { $0.id == providerID }
    }

    private var pickerListHeight: CGFloat {
        let heightLimit: CGFloat = textSize.isAccessibilitySize ? 300 : 220
        return min(max(pickerRowsHeight, ScoutVisualStyle.controlMinimum), heightLimit)
    }

    private var modelLabel: String {
        if scope.isDraft { return staged?.displayName ?? "Default model" }
        guard let saved else {
            if case .failed = selection.threadRead { return "Saved model unavailable" }
            return "Checking saved model…"
        }
        guard let binding = saved.binding else { return "Default model" }
        if case .loaded(let snapshot) = catalog,
           let model = snapshot.models.first(where: { $0.binding == binding }) {
            return model.displayName
        }
        return selection.confirmedDisplayName ?? binding.modelId
    }

    private var modelAccessibilityValue: String {
        if staged != nil { return "\(modelLabel), selected for the first message" }
        if write == .pending { return "\(modelLabel), saving model change" }
        return changeUnconfirmed ? "\(modelLabel), change unconfirmed" : modelLabel
    }

    var body: some View {
        HStack(spacing: 0) {
            modelTrigger
            if let model = selection.effortChoice(for: scope) {
                Button {
                    restoreInput = inputFocus.wrappedValue
                    inputFocus.wrappedValue = false
                    isEffortPresented = true
                } label: {
                    Image(systemName: "slider.horizontal.3")
                        .font(.system(size: 17, weight: .semibold))
                        .frame(width: ScoutVisualStyle.controlMinimum, height: ScoutVisualStyle.controlMinimum)
                        .contentShape(Rectangle())
                }
                .accessibilityLabel("Thinking effort")
                .accessibilityValue(ScoutSolarEffort.label(selection.effort))
                .disabled(!canChange())
                .popover(isPresented: $isEffortPresented, arrowEdge: .bottom) {
                    ScoutSolarEffort(levels: ["default"] + model.effortLevels, level: selection.effort) { level in
                        if isCurrent(), canChange() { selection.setEffort(level, scope: scope) }
                    }
                    .padding(20)
                    .frame(idealWidth: 320, maxWidth: 390)
                    .presentationCompactAdaptation(.sheet)
                    .presentationDetents(textSize.isAccessibilitySize ? [.large] : [.height(200), .large])
                }
                .onChange(of: isEffortPresented) { _, shown in
                    if !shown { restoreFocus() }
                }
            }
        }
            .task(id: scope) {
                // Load capabilities once the parent has activated this scope.
                if scope.isPersonal, isActive {
                    selection.activate(scope)
                    await selection.refreshThread(scope: scope, isCurrent: isCurrent)
                    if isCurrent() { await selection.refreshCatalog(scope: scope, isCurrent: isCurrent) }
                }
            }
            .onChange(of: isActive) { _, active in
                if !active { leavePicker() }
            }
            .onChange(of: selection.scope) { _, active in
                if active != scope { leavePicker() }
            }
    }

    private var modelTrigger: some View {
        trigger
            .popover(isPresented: $isPresented, arrowEdge: .bottom) {
                picker
                    .frame(width: min(providerTitleWidth + 2 * ScoutVisualStyle.controlMinimum
                                      + 2 * ScoutVisualStyle.inset + 16, 300))
                    .presentationCompactAdaptation(.none)
            }
            .onChange(of: isPresented) { _, presented in
                if !presented { restoreFocus() }
            }
    }

    private var trigger: some View {
        Button {
            guard isCurrent(), selection.scope == scope else { return }
            restoreInput = inputFocus.wrappedValue
            inputFocus.wrappedValue = false
            providerID = nil
            pickerRowsHeight = 0
            isPresented = true
        } label: {
            Image(systemName: changeUnconfirmed ? "exclamationmark.circle" : "brain")
                .font(.system(size: 17, weight: .semibold))
                .frame(width: ScoutVisualStyle.controlMinimum, height: ScoutVisualStyle.controlMinimum)
                .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .accessibilityLabel("Model configuration")
        .accessibilityValue(modelAccessibilityValue)
        .accessibilityHint("Opens available models for this conversation")
        .accessibilityFocused($triggerFocused)
    }

    private func restoreFocus() {
        defer { restoreInput = false }
        guard isActive, isCurrent(), selection.scope == scope else { return }
        if restoreInput {
            inputFocus.wrappedValue = true
        } else {
            triggerFocused = true
        }
    }

    private func leavePicker() {
        restoreInput = false
        isPresented = false
        isEffortPresented = false
    }

    private var picker: some View {
        VStack(alignment: .leading, spacing: 0) {
            HStack {
                if activeProvider != nil {
                    Button {
                        providerID = nil
                    } label: {
                        Image(systemName: "chevron.left")
                            .frame(width: ScoutVisualStyle.controlMinimum, height: ScoutVisualStyle.controlMinimum)
                            .contentShape(Rectangle())
                    }
                    .buttonStyle(.plain)
                    .accessibilityLabel("Back to providers")
                }
                Text(activeProvider?.name ?? "Providers")
                    .font(.headline)
                    .fixedSize(horizontal: false, vertical: true)
                    .accessibilityAddTraits(.isHeader)
                Spacer(minLength: 8)
                Button("Done") { isPresented = false }
                    .font(.subheadline.weight(.semibold))
                    .frame(minWidth: ScoutVisualStyle.controlMinimum, minHeight: ScoutVisualStyle.controlMinimum)
                    .keyboardShortcut(.cancelAction)
            }
            .padding(.horizontal, ScoutVisualStyle.inset)
            .padding(.vertical, ScoutVisualStyle.inset / 2)

            ScrollView {
                VStack(alignment: .leading, spacing: 0) {
                    if let provider = activeProvider {
                        ForEach(provider.models, id: \.binding) { choice in
                            modelChoice(choice)
                            if choice.binding != provider.models.last?.binding { Divider() }
                        }
                    } else {
                        ForEach(providerGroups) { provider in
                            providerRow(provider)
                            if provider.id != providerGroups.last?.id { Divider() }
                        }
                        if scope.isDraft, staged != nil {
                            Divider()
                            Button {
                                guard isCurrent(), canChange() else { return }
                                selection.clearDraftChoice(scope: scope)
                                isPresented = false
                            } label: {
                                Text("Default model").frame(maxWidth: .infinity, minHeight: ScoutVisualStyle.controlMinimum,
                                                            alignment: .leading).contentShape(Rectangle())
                            }
                            .buttonStyle(.plain)
                            .disabled(!canChange())
                        }
                    }
                    pickerStatus
                    if case .failed = catalog { refreshButton }
                    else if write.blocksResponse && write != .pending { refreshButton }
                    else if case .failed = selection.threadRead { refreshButton }
                }
                .padding(.horizontal, ScoutVisualStyle.inset)
                .padding(.bottom, ScoutVisualStyle.inset)
                .onGeometryChange(for: CGFloat.self, of: { $0.size.height }) { height in
                    pickerRowsHeight = height
                }
            }
            .frame(idealHeight: pickerListHeight, maxHeight: pickerListHeight)
            .id(activeProvider?.id)
        }
        .task { await selection.refreshCatalog(scope: scope, isCurrent: isCurrent) }
    }

    private func providerRow(_ provider: ScoutModelProviderGroup) -> some View {
        let binding = staged?.binding ?? saved?.binding
        return Button {
            guard isCurrent(), selection.scope == scope else { return }
            providerID = provider.id
        } label: {
            HStack(spacing: 12) {
                VStack(alignment: .leading, spacing: 2) {
                    Text(provider.name).font(.subheadline.weight(.semibold))
                    if let binding, binding.providerId == provider.id {
                        Text(modelLabel).font(.caption).foregroundStyle(.secondary).lineLimit(1)
                    }
                }
                Spacer(minLength: 8)
                Image(systemName: "chevron.right").font(.caption.weight(.semibold)).foregroundStyle(.secondary)
                    .accessibilityHidden(true)
            }
            .frame(maxWidth: .infinity, minHeight: ScoutVisualStyle.controlMinimum, alignment: .leading)
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .accessibilityHint("Shows models from this provider")
    }

    private var refreshButton: some View {
        Button("Refresh", systemImage: "arrow.clockwise") {
            Task {
                await selection.refreshThread(scope: scope, isCurrent: isCurrent)
                await selection.refreshCatalog(scope: scope, isCurrent: isCurrent)
            }
        }
        .frame(minHeight: ScoutVisualStyle.controlMinimum)
        .disabled(write == .pending || selection.threadRead == .loading || isLoadingCatalog)
    }

    private var isLoadingCatalog: Bool {
        if case .loading = catalog { return true }
        return false
    }

    @ViewBuilder
    private var pickerStatus: some View {
        switch write {
        case .pending:
            ProgressView("Saving model…")
        case .rejected:
            notice("Guardian declined the model change.")
        case .uncertain:
            notice("Model change unconfirmed. Refresh to check the saved model before requesting a response.")
        case .initialSelectionRequired:
            notice("Choose an available model or refresh the saved model before requesting a response.")
        case .idle:
            if !canChange() { notice("Model changes are available when the conversation is ready.") }
        }

        switch catalog {
        case .idle, .loading:
            ProgressView("Loading models…")
        case .failed(.authenticationRequired):
            notice("Sign in to Guardian in Settings to see available models.")
        case .failed(.denied):
            notice("This account doesn’t have access to model selection on this connection.")
        case .failed:
            notice("Couldn’t load models. Refresh to try again.")
        case .loaded(let catalog):
            if catalog.inventoryState == .unavailable {
                notice("The local model runtime is unavailable.")
            } else {
                if let binding = saved?.binding, !catalog.models.contains(where: { $0.binding == binding }) {
                    notice("This thread’s saved model is outside the available choices.")
                }
                if let staged, !catalog.models.contains(where: { $0.binding == staged.binding }) {
                    notice("Your selected model is outside the available choices.")
                }
                if catalog.models.isEmpty { notice("There are no models available to select.") }
            }
            if selection.threadRead == .loading {
                ProgressView("Checking the saved model…")
            } else if case .failed = selection.threadRead {
                notice("Couldn’t check the saved model. Refresh to try again.")
            }
        }
    }

    private func notice(_ message: String) -> some View {
        Text(message)
            .font(.subheadline)
            .foregroundStyle(.secondary)
            .fixedSize(horizontal: false, vertical: true)
            .padding(.vertical, 4)
    }

    private func modelChoice(_ choice: ScoutModelChoice) -> some View {
        let selected = (staged?.binding ?? saved?.binding) == choice.binding
        return Button {
            Task {
                if await selection.select(choice, scope: scope, isCurrent: isCurrent, canChange: canChange),
                   isCurrent() {
                    let announcement = scope.isDraft ? "\(choice.displayName) selected for the first message"
                        : "Model set to \(choice.displayName)"
                    isPresented = false
                    AccessibilityNotification.Announcement(announcement).post()
                }
            }
        } label: {
            HStack(spacing: 10) {
                Text(choice.displayName).font(.subheadline).multilineTextAlignment(.leading)
                Spacer(minLength: 8)
                if selected {
                    Image(systemName: "checkmark").font(.caption.weight(.semibold)).accessibilityHidden(true)
                }
            }
            .frame(maxWidth: .infinity, minHeight: ScoutVisualStyle.controlMinimum, alignment: .leading)
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .accessibilityAddTraits(selected ? .isSelected : [])
        .disabled(!canChange() || !selection.canSelect(choice, scope: scope))
    }
}


// Native counterpart to WebUI SolarEffortControl: recessed rail, warm stepped
// illumination, and a brushed-metal thumb. Default is the leftmost detent.
private struct ScoutSolarEffort: View {
    let levels: [String]
    let level: String
    let select: (String) -> Void

    static func label(_ level: String) -> String {
        level == "xhigh" ? "Extra high" : level.capitalized
    }

    private var index: Int { levels.firstIndex(of: level) ?? 0 }

    private var tone: Color {
        switch level {
        case "low": Color(red: 0.89, green: 0.84, blue: 0.49)
        case "medium": Color(red: 0.95, green: 0.75, blue: 0.31)
        case "high": Color(red: 0.96, green: 0.63, blue: 0.27)
        case "xhigh": Color(red: 0.94, green: 0.53, blue: 0.44)
        case "max": Color(red: 0.91, green: 0.49, blue: 0.62)
        default: Color(white: 0.61)
        }
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack {
                Text("Thinking effort").font(.headline)
                Spacer()
                Text(Self.label(level)).font(.subheadline).foregroundStyle(.secondary)
            }
            GeometryReader { geometry in
                let inset = CGFloat(18)
                let width = max(1, geometry.size.width - 2 * inset)
                let intervals = CGFloat(max(1, levels.count - 1))
                let offset = width * CGFloat(index) / intervals
                ZStack(alignment: .leading) {
                    RoundedRectangle(cornerRadius: 10)
                        .fill(Color(white: 0.10).shadow(.inner(color: .black, radius: 4, y: 2)))
                        .overlay { RoundedRectangle(cornerRadius: 10).strokeBorder(.white.opacity(0.18)) }
                    Capsule().fill(.black.opacity(0.6)).frame(width: width, height: 9).offset(x: inset)
                    Capsule().fill(tone.gradient).frame(width: offset, height: 9)
                        .shadow(color: tone.opacity(0.65), radius: 5).offset(x: inset)
                    ForEach(levels.indices, id: \.self) { step in
                        Circle().fill(step <= index ? tone : .white.opacity(0.32))
                            .frame(width: 4, height: 4)
                            .offset(x: inset + width * CGFloat(step) / intervals - 2)
                    }
                    Circle()
                        .fill(AngularGradient(colors: [.gray, .white, .gray, Color(white: 0.88), .gray], center: .center))
                        .overlay { Circle().strokeBorder(.white.opacity(0.6), lineWidth: 1) }
                        .frame(width: 26, height: 26)
                        .shadow(color: .black.opacity(0.65), radius: 2, y: 2)
                        .offset(x: inset + offset - 13)
                }
                .contentShape(Rectangle())
                .gesture(DragGesture(minimumDistance: 0).onChanged { drag in
                    let point = min(1, max(0, (drag.location.x - inset) / width))
                    let step = Int((point * intervals).rounded())
                    if levels.indices.contains(step) { select(levels[step]) }
                })
            }
            .frame(height: 44)
            .accessibilityElement(children: .ignore)
            .accessibilityLabel("Thinking effort")
            .accessibilityValue(Self.label(level))
            .accessibilityAdjustableAction { direction in
                switch direction {
                case .increment: select(levels[min(index + 1, levels.count - 1)])
                case .decrement: select(levels[max(index - 1, 0)])
                @unknown default: break
                }
            }
            HStack {
                Text("Default")
                Spacer()
                Text(Self.label(levels.last ?? "default"))
            }
            .font(.caption).foregroundStyle(.secondary)
            .accessibilityHidden(true)
        }
    }
}

// The display supplies the attached edges; only the exposed edge carries trim.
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
