import SwiftUI

enum ScoutAuxiliaryDestination: String, Identifiable {
    case settings
    case server
    var id: String { rawValue }
}

private struct ScoutOpenAuxiliaryKey: EnvironmentKey {
    static let defaultValue: (ScoutAuxiliaryDestination) -> Void = { _ in }
}

extension EnvironmentValues {
    var scoutOpenAuxiliary: (ScoutAuxiliaryDestination) -> Void {
        get { self[ScoutOpenAuxiliaryKey.self] }
        set { self[ScoutOpenAuxiliaryKey.self] = newValue }
    }
}

struct ScoutAuxiliaryMenu<AdditionalActions: View>: View {
    @Environment(\.scoutOpenAuxiliary) private var openAuxiliary
    @ViewBuilder var additionalActions: () -> AdditionalActions

    var body: some View {
        Menu {
            additionalActions()
            Section {
                Button("Settings", systemImage: "gearshape") {
                    openAuxiliary(.settings)
                }
                Button("Server Status", systemImage: "server.rack") {
                    openAuxiliary(.server)
                }
            }
        } label: {
            Image(systemName: "ellipsis.circle")
                .accessibilityLabel("More options")
        }
    }
}

extension ScoutAuxiliaryMenu where AdditionalActions == EmptyView {
    init() {
        self.init { EmptyView() }
    }
}
