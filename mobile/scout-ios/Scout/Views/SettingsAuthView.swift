import SwiftUI

struct SettingsAuthView: View {
    @Binding var systemAccent: Int
    var onGreetingSaved: () -> Void = {}
    @Environment(\.dismiss) private var dismiss
    @Environment(\.colorScheme) private var scheme
    @Environment(\.colorSchemeContrast) private var contrast
    @State private var draftProfile = ScoutEndpointProfile.emptyDraft
    @State private var validationErrors: [ScoutEndpointDraftValidationError] = []
    @State private var showValidationResults = false
    @State private var isProbing = false
    @State private var probeGeneration = 0
    @State private var connectionMessage: String?
    @AppStorage("scout.activeEndpointProfile") private var storedProfileData: Data = Data()
    @AppStorage("scout.savedServerPresets") private var savedPresetData: Data = Data()
    @AppStorage("scout.accountSessionGeneration") private var sessionGeneration = 0
    @State private var saveMessage: String?
    @State private var loadError: String?
    @State private var apiKeyInput: String = ""
    @State private var isKeyStored: Bool = false
    @State private var keychainMessage: String?
    @State private var isSigningIn = false
    @State private var isSigningOut = false
    @State private var signInResult: String?

    @ObservedObject private var diagnostic = AirDiagnostic.shared
    @StateObject private var accessSignIn = ScoutAccessSignIn()
    @StateObject private var accountSignIn = ScoutAccountSignIn()

    private let keychainStore = ScoutKeychainStore()

    private struct GreetingIdentity: Hashable {
        let scope: String
        let generation: Int
    }

    private var accentSelection: Binding<Color> {
        Binding {
            ScoutAccentTheme(rgb: systemAccent, scheme: scheme, contrast: contrast).sourceColor
        } set: { color in
            if let rgb = ScoutAccentTheme.packed(color) { systemAccent = rgb }
        }
    }

    private var hasUsableAccount: Bool {
        guard draftProfile.authenticationMode == .remoteSession,
              let session = try? ScoutAccountSessionStore().load(for: draftProfile) else { return false }
        return (try? session.validate(for: draftProfile)) != nil
    }

    private var savedProfile: ScoutEndpointProfile? {
        try? JSONDecoder().decode(ScoutEndpointProfile.self, from: storedProfileData)
    }

    private var activePreset: ScoutServerPreset? {
        guard let savedProfile else { return nil }
        return ScoutServerPreset.allCases.first { $0.matches(savedProfile) }
    }

    private var isSavedAirProfile: Bool {
        guard let savedProfile, ScoutAirAccountConfiguration.isAir(draftProfile),
              draftProfile.authenticationMode == .localAPIKey,
              ScoutAccessOAuth.isRootEndpoint(draftProfile) else { return false }
        return ScoutConnectionIdentity(endpoint: savedProfile) == ScoutConnectionIdentity(endpoint: draftProfile)
    }

    var body: some View {
        NavigationStack {
            Form {
                Section("Server Profile") {
                    Picker("Server", selection: Binding(get: { activePreset }, set: { preset in
                        if let preset { activatePreset(preset) }
                    })) {
                        if activePreset == nil { Text("Custom connection").tag(Optional<ScoutServerPreset>.none) }
                        ForEach(ScoutServerPreset.allCases) { preset in
                            Text(preset.title).tag(Optional(preset))
                        }
                    }
                    .disabled(loadError != nil || isSigningIn || isSigningOut || accessSignIn.isWorking || accountSignIn.isWorking)
                    if let activePreset {
                        Text(activePreset.url.host ?? "")
                            .font(.footnote).foregroundStyle(.secondary)
                    }
                }

                if isSavedAirProfile {
                    Section("MacBook Air Access") {
                        if accessSignIn.isWorking {
                            ProgressView("Checking Air access…")
                        } else {
                            Button("Sign in to the Air") {
                                let profile = draftProfile
                                Task {
                                    await accessSignIn.signIn(profile: profile)
                                    if accessSignIn.airReadVerified { sessionGeneration += 1 }
                                }
                            }
                            if (try? ScoutAccessCredentialStore().load(for: draftProfile)) != nil {
                                Button("Check Air connection") {
                                    let profile = draftProfile
                                    Task {
                                        await accessSignIn.checkStoredIngress(profile: profile)
                                        if accessSignIn.airReadVerified { sessionGeneration += 1 }
                                    }
                                }
                                Button("Sign out from the Air", role: .destructive) {
                                    let profile = draftProfile
                                    Task {
                                        await accessSignIn.revoke(profile: profile)
                                        sessionGeneration += 1
                                    }
                                }
                            }
                        }
                        if let message = accessSignIn.message { Text(message).font(.footnote) }
                    }
                }

                if draftProfile.authenticationMode == .remoteSession {
                    if ScoutAirAccountConfiguration.applies(to: draftProfile) {
                        Section("AIR diagnostic · build 109") {
                            if diagnostic.stages.isEmpty {
                                Text("Ready for one fresh-browser sign-in")
                            } else {
                                ForEach(diagnostic.stages, id: \.rawValue) { stage in Text(stage.rawValue) }
                            }
                        }
                    }
                    Section("Account") {
                        Text(hasUsableAccount ? "Signed in on this device" : "Not signed in")
                            .foregroundStyle(.secondary)
                        if isSigningIn || isSigningOut || accountSignIn.isWorking || accessSignIn.isWorking {
                            ProgressView(isSigningOut ? "Signing out…" : "Signing in…")
                        } else if hasUsableAccount {
                            Button("Sign out") {
                                let profile = draftProfile
                                isSigningOut = true
                                signInResult = nil
                                Task {
                                    await accountSignIn.logout(profile: profile)
                                    isSigningOut = false
                                    if let message = accountSignIn.message,
                                       message.contains("unconfirmed") || message.contains("not confirmed") || message.contains("did not finish") {
                                        signInResult = hasUsableAccount
                                            ? "Sign-out could not finish. Open Advanced for details."
                                            : "Signed out on this device. Server sign-out could not be confirmed."
                                    }
                                }
                            }
                        } else {
                            Button("Sign in") {
                                let profile = draftProfile
                                isSigningIn = true
                                signInResult = nil
                                Task {
                                    defer { isSigningIn = false }
                                    guard await accessSignIn.ensureAuthorized(profile: profile) else {
                                        signInResult = "Sign-in could not finish. Try again or open Advanced for details."
                                        return
                                    }
                                    guard isSavedHostedProfile,
                                          ScoutConnectionIdentity(endpoint: profile) == ScoutConnectionIdentity(endpoint: draftProfile) else {
                                        signInResult = "The connection changed. Try signing in again."
                                        return
                                    }
                                    if let account = try? ScoutAccountSessionStore().load(for: profile),
                                       (try? account.validate(for: profile)) != nil {
                                        await accountSignIn.check(profile: profile)
                                    } else {
                                        await accountSignIn.signIn(profile: profile)
                                    }
                                    if !hasUsableAccount {
                                        signInResult = "Sign-in could not finish. Try again or open Advanced for details."
                                    }
                                }
                            }.disabled(!isSavedHostedProfile)
                        }
                        if isSavedHostedProfile, ScoutAirAccountConfiguration.applies(to: draftProfile) {
                            let profile = draftProfile
                            let ids = (try? ScoutAccountSessionStore().airAccountIDs(for: profile)) ?? []
                            let selected = (try? ScoutAccountSessionStore().load(for: profile))?.userID
                            if !ids.isEmpty {
                                Picker("Saved Air account", selection: Binding(get: { selected ?? "" }, set: { id in
                                    guard !id.isEmpty else { return }
                                    do {
                                        accountSignIn.cancel()
                                        try ScoutAccountSessionStore().selectAirAccount(id, for: profile)
                                        Task { await accountSignIn.check(profile: profile) }
                                    } catch {
                                        signInResult = "This Air account session could not be selected."
                                    }
                                })) {
                                    if selected == nil { Text("Choose an account").tag("") }
                                    ForEach(ids, id: \.self) { Text($0).tag($0) }
                                }
                                .disabled(isSigningIn || isSigningOut || accountSignIn.isWorking)
                            }
                            if hasUsableAccount {
                                Button("Sign in to another Air account") {
                                    Task {
                                        guard await accessSignIn.ensureAuthorized(profile: profile),
                                              isSavedHostedProfile,
                                              ScoutConnectionIdentity(endpoint: profile) == ScoutConnectionIdentity(endpoint: draftProfile)
                                        else { return }
                                        await accountSignIn.signIn(profile: profile)
                                    }
                                }
                                .disabled(isSigningIn || isSigningOut || accountSignIn.isWorking || accessSignIn.isWorking)
                            }
                        }
                        if !isSavedHostedProfile {
                            Text("Choose and save a hosted connection to sign in.")
                                .font(.footnote).foregroundStyle(.secondary)
                        }
                        if let signInResult { Text(signInResult).font(.footnote) }
                    }
                }

                if isSavedHostedProfile, !ScoutAirAccountConfiguration.applies(to: draftProfile), let context = try? ScoutThreadActionContext.selected() {
                    ScoutGreetingNameSection(context: context, onSaved: onGreetingSaved)
                        .id(GreetingIdentity(scope: context.scope, generation: sessionGeneration))
                        .disabled(isSigningIn || isSigningOut)
                }

                Section {
                    ColorPicker("System Accent", selection: accentSelection, supportsOpacity: false)
                    if systemAccent != ScoutAccentTheme.defaultRGB {
                        Button("Reset System Accent") { systemAccent = ScoutAccentTheme.defaultRGB }
                    }
                } header: {
                    Text("Appearance")
                } footer: {
                    Text("Changes Scout’s controls and background on this device.")
                }

                Section("Connection") {
                    HStack {
                        Text("Server")
                        Spacer()
                        Text(draftProfile.isValidDraft ? draftProfile.name : "Not configured")
                            .foregroundStyle(.secondary)
                    }
                    HStack {
                        Text("Status")
                        Spacer()
                        Text(accountSignIn.qualification?.result(for: .protectedRead).status == .passed
                            ? "Last check succeeded" : "Not checked")
                            .foregroundStyle(.secondary)
                    }
                    DisclosureGroup("Change connection") {
                Section("Endpoint Profile") {
                    TextField("Name", text: nameBinding)

                    TextField("Vault Base URL", text: baseURLBinding)
                        .keyboardType(.URL)
                        .autocapitalization(.none)
                        .disableAutocorrection(true)

                    Picker("Transport", selection: transportBinding) {
                        ForEach(ScoutEndpointTransportType.allCases) { transport in
                            Text(transport.title).tag(transport)
                        }
                    }
                }

                Section("Authentication Mode") {
                    Picker("Mode", selection: authenticationModeBinding) {
                        ForEach(ScoutEndpointAuthenticationMode.allCases) { mode in
                            Text(mode.title).tag(mode)
                                .disabled(mode == .remoteSession && !ScoutAccessOAuth.supportsAccountSignIn(draftProfile))
                        }
                    }
                    if draftProfile.authenticationMode == .remoteSession {
                        Text(ScoutAccessOAuth.supportsAccountSignIn(draftProfile)
                            ? "Authorize hosted ingress, then sign in to Guardian to obtain this connection's account session."
                            : "Scout cannot provision an account session for this personal endpoint yet. Select the explicitly supported local API key mode to connect; no authentication fallback occurs.")
                            .font(.footnote)
                            .foregroundStyle(.secondary)
                    }
                }

                if draftProfile.authenticationMode == .localAPIKey {
                Section("Status") {
                    HStack {
                        Text("Authentication")
                        Spacer()
                        Text(draftProfile.authenticationState.title)
                            .foregroundStyle(.secondary)
                    }

                    HStack {
                        Text("Validation")
                        Spacer()
                        Text(draftProfile.validationState.title)
                            .foregroundStyle(.secondary)
                    }

                    HStack {
                        Text("Last Connected")
                        Spacer()
                        if draftProfile.authenticationMode == .localAPIKey,
                           let lastConnected = draftProfile.lastConnectedAt {
                            Text(lastConnected, style: .date)
                                .foregroundStyle(.secondary)
                        } else {
                            Text("Never")
                                .foregroundStyle(.secondary)
                        }
                    }
                }
                }

                if let error = loadError {
                    Section {
                        Label(error, systemImage: "exclamationmark.triangle.fill")
                            .foregroundStyle(.orange)
                        Button("Replace unreadable profile with a new draft", role: .destructive) {
                            storedProfileData = Data()
                            draftProfile = .emptyDraft
                            loadError = nil
                            resetCurrentConnectionEvidence()
                        }
                    }
                }

                Section {
                    Button("Validate Draft") {
                        let errors = draftProfile.draftValidationErrors
                        validationErrors = errors
                        showValidationResults = true
                        draftProfile.validateDraft()
                    }
                }

                Section {
                    Button("Test Connection") {
                        let errors = draftProfile.draftValidationErrors
                        if !errors.isEmpty {
                            validationErrors = errors
                            showValidationResults = true
                            return
                        }

                        let testedEndpoint = draftProfile
                        isKeyStored = draftProfile.authenticationMode == .localAPIKey && keychainStore.hasAPIKey(for: draftProfile)
        apiKeyInput = ""
        probeGeneration += 1
                        let testedGeneration = probeGeneration
                        isProbing = true
                        connectionMessage = nil
                        saveMessage = nil
                        draftProfile.validationState = .validating

                        Task {
                            var apiKey: String?
                            if testedEndpoint.authenticationMode == .localAPIKey {
                                do {
                                    apiKey = try keychainStore.loadAPIKey(for: testedEndpoint)
                                } catch {
                                    keychainMessage = "Could not load API key from Keychain. Testing without credentials."
                                }
                            }

                            let result = await ScoutEndpointConnectivityProbe.probe(endpoint: testedEndpoint, apiKey: apiKey)
                            guard probeGeneration == testedGeneration,
                                  draftProfile.id == testedEndpoint.id,
                                  draftProfile.name == testedEndpoint.name,
                                  draftProfile.baseURL == testedEndpoint.baseURL,
                                  draftProfile.transportType == testedEndpoint.transportType,
                                  draftProfile.authenticationMode == testedEndpoint.authenticationMode else {
                                return
                            }
                            draftProfile.validationState = result.validationState
                            draftProfile.authenticationState = result.authenticationState
                            if let connectedAt = result.connectedAt {
                                draftProfile.lastConnectedAt = connectedAt
                            }
                            connectionMessage = result.message
                            isProbing = false

                            if result.validationState == .reachable {
                                autoSave()
                            }
                        }
                    }
                    .disabled(!draftProfile.isValidDraft || isProbing || loadError != nil)
                }

                Section {
                    Button("Save Profile") {
                        let errors = draftProfile.draftValidationErrors
                        if !errors.isEmpty {
                            validationErrors = errors
                            showValidationResults = true
                            saveMessage = nil
                            return
                        }
                        persistDraft()
                    }
                    .disabled(loadError != nil)
                }

                if draftProfile.authenticationMode == .localAPIKey && !ScoutServerPreset.air.matches(draftProfile) {
                    Section("API Key") {
                        SecureField("Vault API Key", text: $apiKeyInput)
                            .disabled(isKeyStored && apiKeyInput.isEmpty)

                        if isKeyStored {
                            HStack {
                                Label("Stored in Keychain", systemImage: "lock.fill")
                                    .foregroundStyle(.green)
                                Spacer()
                                Button("Delete", role: .destructive) {
                                    try? keychainStore.deleteAPIKey(for: draftProfile)
                                    isKeyStored = false
                                    apiKeyInput = ""
                                    keychainMessage = "API key removed from Keychain."
                                }
                            }

                            if !apiKeyInput.isEmpty {
                                Button("Update") {
                                    let trimmed = apiKeyInput.trimmingCharacters(in: .whitespacesAndNewlines)
                                    guard !trimmed.isEmpty else { return }
                                    do {
                                        try keychainStore.saveAPIKey(trimmed, for: draftProfile)
                                        apiKeyInput = ""
                                        keychainMessage = "API key updated in Keychain."
                                    } catch {
                                        keychainMessage = "Failed to update API key."
                                    }
                                }
                            }
                        } else {
                            Button("Save to Keychain") {
                                let trimmed = apiKeyInput.trimmingCharacters(in: .whitespacesAndNewlines)
                                guard !trimmed.isEmpty else { return }
                                do {
                                    try keychainStore.saveAPIKey(trimmed, for: draftProfile)
                                    isKeyStored = true
                                    apiKeyInput = ""
                                    keychainMessage = "API key saved to Keychain."
                                } catch {
                                    keychainMessage = "Failed to save API key."
                                }
                            }
                            .disabled(apiKeyInput.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
                        }

                        if let msg = keychainMessage {
                            Label(msg, systemImage: msg.contains("Failed") ? "xmark.circle.fill" : "checkmark.circle.fill")
                                .foregroundStyle(msg.contains("Failed") ? .red : .green)
                                .font(.caption)
                        }

                        Text("The API key is stored in the iOS Keychain and never written to UserDefaults or included in unencrypted backups.")
                            .font(.footnote)
                            .foregroundStyle(.secondary)
                    }
                }

                if isProbing {
                    Section {
                        HStack {
                            ProgressView()
                                .padding(.trailing, 8)
                            Text("Testing connection…")
                                .foregroundStyle(.secondary)
                        }
                    }
                }

                if let message = connectionMessage {
                    Section("Connection Result") {
                        Label(message, systemImage: draftProfile.validationState == .reachable ? "checkmark.circle.fill" : "xmark.circle.fill")
                            .foregroundStyle(draftProfile.validationState == .reachable ? .green : .red)
                    }
                }

                if let message = saveMessage {
                    Section {
                        Label(message, systemImage: "square.and.arrow.down.fill")
                            .foregroundStyle(.green)
                    }
                }

                if showValidationResults {
                    Section("Validation Results") {
                        if validationErrors.isEmpty {
                            Label("Draft looks valid — ready for connection testing.", systemImage: "checkmark.circle.fill")
                                .foregroundStyle(.green)
                        } else {
                            ForEach(validationErrors) { error in
                                Label(error.title, systemImage: "xmark.circle.fill")
                                    .foregroundStyle(.red)
                            }
                        }
                    }
                }

                Section {
                    Text("Endpoint configuration is stored in UserDefaults. The API key is stored in the iOS Keychain.")
                        .font(.footnote)
                        .foregroundStyle(.secondary)
                }
                    }
                }

                if draftProfile.authenticationMode == .remoteSession {
                    DisclosureGroup("Advanced authentication") {
                    Section("Authentication Qualification") {
                        if let receipt = accountSignIn.qualification {
                            Text("Attempt " + receipt.publicID).font(.caption).textSelection(.enabled)
                            Text(receipt.correlationAvailable ? "Runtime correlation available" : "Runtime correlation unavailable")
                                .font(.footnote)
                            if let admission = receipt.hostedAdmission {
                                Text(admission.summary).font(.footnote)
                            }
                            ForEach(ScoutAuthenticationQualification.Stage.allCases) { stage in
                                VStack(alignment: .leading) {
                                    Text(stage.title)
                                    Text(receipt.result(for: stage).summary).font(.caption).foregroundStyle(.secondary)
                                }.accessibilityElement(children: .combine)
                            }
                            if let failed = receipt.firstFailedStage {
                                Text("First failed stage: " + failed.title).font(.footnote)
                            }
                            if let first = receipt.firstUnqualifiedStage {
                                Text("First unqualified stage: " + first.title).font(.footnote)
                            } else { Text("All nine stages qualified.").font(.footnote) }
                        } else {
                            Text("No sign-in attempt recorded for this connection.").font(.footnote)
                            ForEach(ScoutAuthenticationQualification.Stage.allCases) { stage in
                                VStack(alignment: .leading) {
                                    Text(stage.title)
                                    Text("Waiting · pending").font(.caption).foregroundStyle(.secondary)
                                }.accessibilityElement(children: .combine)
                            }
                        }
                    }
                    Section("Authentication details") {
                        if let message = accountSignIn.message { Text(message).font(.footnote) }
                    }
                    Section("Hosted Ingress") {
                        Button("Check account session") {
                            let profile = draftProfile
                            Task { await accountSignIn.check(profile: profile) }
                        }.disabled(accountSignIn.isWorking || accessSignIn.isWorking)
                        Button("Authorize hosted ingress") {
                            let profile = draftProfile
                            Task { await accessSignIn.signIn(profile: profile) }
                        }
                        .disabled(accessSignIn.isWorking || accountSignIn.isWorking || !isSavedHostedProfile)
                        Button("Check stored ingress") {
                            let profile = draftProfile
                            Task { await accessSignIn.checkStoredIngress(profile: profile) }
                        }
                        .disabled(accessSignIn.isWorking || accountSignIn.isWorking || !isSavedHostedProfile)
                        Button("Revoke hosted ingress") {
                            let profile = draftProfile
                            Task { await accessSignIn.revoke(profile: profile) }
                        }
                        .disabled(accessSignIn.isWorking || accountSignIn.isWorking || !isSavedHostedProfile)
                        if accessSignIn.isWorking { ProgressView("Waiting for sign-in…") }
                        if let message = accessSignIn.message {
                            Text(message).font(.footnote)
                        }
                        Text("Ingress admission and Guardian account authentication are separate. Personal nodes keep their own explicitly supported authentication mode.")
                            .font(.footnote).foregroundStyle(.secondary)
                    }
                    }
                }

            }
            .navigationTitle("Settings")
            .toolbar {
                ToolbarItem(placement: .confirmationAction) {
                    Button("Done") { dismiss() }
                }
            }
            .onChange(of: sessionGeneration) { _, _ in
                if draftProfile.authenticationMode == .remoteSession {
                    accountSignIn.authorityDidChange(profile: draftProfile)
                }
            }
            .onAppear {
                loadProfile()
                isKeyStored = draftProfile.authenticationMode == .localAPIKey && keychainStore.hasAPIKey(for: draftProfile)
                if isSavedHostedProfile || isSavedAirProfile { accessSignIn.restoreStatus(profile: draftProfile) }
                if draftProfile.authenticationMode == .remoteSession { accountSignIn.restoreStatus(profile: draftProfile) }
            }
        }
    }

    private var isSavedHostedProfile: Bool {
        guard (try? ScoutAccessOAuth.requireHosted(draftProfile)) != nil,
              let saved = try? JSONDecoder().decode(ScoutEndpointProfile.self, from: storedProfileData) else { return false }
        return ScoutConnectionIdentity(endpoint: saved) == ScoutConnectionIdentity(endpoint: draftProfile)
    }

    private var nameBinding: Binding<String> {
        Binding(get: { draftProfile.name }, set: { value in
            guard value != draftProfile.name else { return }
            draftProfile.name = value
            resetCurrentConnectionEvidence()
        })
    }

    private var baseURLBinding: Binding<String> {
        Binding(get: { draftProfile.baseURL }, set: { value in
            guard value != draftProfile.baseURL else { return }
            draftProfile.baseURL = value
            resetCurrentConnectionEvidence()
        })
    }

    private var transportBinding: Binding<ScoutEndpointTransportType> {
        Binding(get: { draftProfile.transportType }, set: { value in
            guard value != draftProfile.transportType else { return }
            draftProfile.transportType = value
            resetCurrentConnectionEvidence()
        })
    }

    private var authenticationModeBinding: Binding<ScoutEndpointAuthenticationMode> {
        Binding(get: { draftProfile.authenticationMode }, set: { value in
            guard value != draftProfile.authenticationMode else { return }
            draftProfile.authenticationMode = value
            apiKeyInput = ""
            resetCurrentConnectionEvidence()
        })
    }

    private func resetCurrentConnectionEvidence() {
        accessSignIn.cancel()
        accountSignIn.cancel()
        isKeyStored = draftProfile.authenticationMode == .localAPIKey && keychainStore.hasAPIKey(for: draftProfile)
        apiKeyInput = ""
        probeGeneration += 1
        isProbing = false
        draftProfile.authenticationState = .unconfigured
        draftProfile.validationState = .unconfigured
        draftProfile.lastConnectedAt = nil
        connectionMessage = nil
        saveMessage = nil
        validationErrors = []
        showValidationResults = false
    }

    private func activatePreset(_ preset: ScoutServerPreset) {
        var saved = (try? JSONDecoder().decode([ScoutServerPreset: ScoutEndpointProfile].self,
                                               from: savedPresetData)) ?? [:]
        let next = preset.activate(current: savedProfile, saved: &saved)
        guard let savedData = try? JSONEncoder().encode(saved),
              let activeData = try? JSONEncoder().encode(next) else { return }
        resetCurrentConnectionEvidence()
        signInResult = nil
        keychainMessage = nil
        draftProfile = next
        savedPresetData = savedData
        storedProfileData = activeData
        sessionGeneration += 1
        if isSavedHostedProfile || isSavedAirProfile { accessSignIn.restoreStatus(profile: next) }
        if next.authenticationMode == .remoteSession { accountSignIn.restoreStatus(profile: next) }
    }

    private func loadProfile() {
        guard !storedProfileData.isEmpty else { return }
        do {
            draftProfile = try JSONDecoder().decode(ScoutEndpointProfile.self, from: storedProfileData)
            loadError = nil
        } catch {
            loadError = "Could not load saved profile. Stored data was preserved; replace it explicitly to start a new draft."
        }
    }

    private func persistDraft() {
        do {
            storedProfileData = try JSONEncoder().encode(draftProfile)
            saveMessage = "Profile saved."
            loadError = nil
        } catch {
            saveMessage = "Failed to save profile."
        }
    }

    private func autoSave() {
        if let data = try? JSONEncoder().encode(draftProfile) {
            storedProfileData = data
        }
    }
}

private struct ScoutGreetingNameSection: View {
    let context: ScoutThreadActionContext
    let onSaved: () -> Void

    private enum Operation { case loading, saving }
    @State private var operation: Operation?
    @State private var profile: ScoutWelcome.Profile?
    @State private var draft = ""
    @State private var didSave = false
    @State private var error: String?

    private let service = ScoutWelcome.ProfileService()

    private var draftName: String? { ScoutWelcome.normalizedGreetingName(draft) }
    private var canEdit: Bool { profile != nil && operation == nil }
    private var isDirty: Bool { draftName != profile?.name }
    private var inputMessage: String? { ScoutWelcome.validateGreetingName(draftName)?.inputMessage }

    var body: some View {
        Section {
            TextField("Greeting name", text: $draft)
                .textContentType(.nickname)
                .textInputAutocapitalization(.words)
                .autocorrectionDisabled()
                .disabled(!canEdit)
            Button("Save greeting") { save(draftName) }
                .disabled(!canEdit || !isDirty || inputMessage != nil)
            Button("Use neutral greeting") {
                if profile?.name == nil {
                    draft = ""
                } else {
                    save(nil)
                }
            }
            .disabled(!canEdit || (profile?.name == nil && draft.isEmpty))

            if let operation {
                ProgressView(operation == .loading ? "Loading greeting…" : "Saving greeting…")
            }
            if let inputMessage {
                Text(inputMessage).foregroundStyle(.secondary)
            }
            if let error {
                Text(error).foregroundStyle(.secondary)
                Button("Refresh saved greeting") { Task { await refresh() } }
                    .disabled(operation != nil)
            } else if didSave && !isDirty {
                Label("Saved to your account", systemImage: "checkmark.circle")
                    .foregroundStyle(.secondary)
            }
        } header: {
            Text("Your profile")
        } footer: {
            Text("Your greeting name follows your account across Web and Scout. Leave it empty for a neutral welcome.")
        }
        .task { await refresh() }
    }

    private func refresh() async {
        guard operation == nil else { return }
        let preserveDraft = profile != nil && isDirty
        operation = .loading
        defer { operation = nil }
        error = nil
        do {
            let latest = try await service.read(for: context)
            guard latest.includesGreetingName else { throw ScoutWelcome.ProfileError.unavailable }
            profile = latest
            if !preserveDraft { draft = latest.name ?? "" }
        } catch is CancellationError {
            return
        } catch {
            self.error = "Couldn’t load the saved greeting. Check your connection and try again."
        }
    }

    private func save(_ name: String?) {
        guard canEdit else { return }
        operation = .saving
        error = nil
        didSave = false
        Task {
            defer { operation = nil }
            do {
                let confirmed = try await service.saveGreetingName(name, for: context)
                profile = confirmed
                draft = confirmed.name ?? ""
                didSave = true
                onSaved()
            } catch ScoutWelcome.ProfileError.updateRejected {
                error = "Guardian couldn’t accept this greeting change. Your draft is still here."
            } catch {
                self.error = "Couldn’t confirm the change. Refresh the saved greeting to check it."
            }
        }
    }
}

#Preview {
    SettingsAuthView(systemAccent: .constant(ScoutAccentTheme.defaultRGB))
}
