import ActivityKit
import SwiftUI
import WidgetKit

@main
struct ScoutTaskWidget: Widget {
    var body: some WidgetConfiguration {
        ActivityConfiguration(for: ScoutTaskActivity.self) { context in
            HStack(spacing: 14) {
                Image(systemName: context.state.phase.symbol)
                    .font(.title2.weight(.medium))
                    .foregroundStyle(.mint)
                    .accessibilityHidden(true)
                VStack(alignment: .leading, spacing: 4) {
                    Text("Codexify Scout").font(.caption)
                    Text(context.isStale ? "Open Scout for status" : context.state.phase.title)
                        .font(.headline)
                }
                Spacer(minLength: 0)
            }
            .padding()
            .activityBackgroundTint(Color.black.opacity(0.88))
            .activitySystemActionForegroundColor(.white)
            .foregroundStyle(.white)
            .widgetURL(context.attributes.url)
        } dynamicIsland: { context in
            let phase = context.state.phase
            return DynamicIsland {
                DynamicIslandExpandedRegion(.leading) {
                    Image(systemName: phase.symbol).foregroundStyle(.mint)
                }
                DynamicIslandExpandedRegion(.bottom) {
                    Text(context.isStale ? "Open Scout for status" : phase.title).font(.subheadline)
                }
            } compactLeading: {
                Image(systemName: phase.symbol)
                    .foregroundStyle(.mint)
                    .accessibilityLabel(phase.title)
            } compactTrailing: {
                Image(systemName: phase == .waiting || phase == .working ? "ellipsis" : phase.symbol)
                    .accessibilityHidden(true)
            } minimal: {
                Image(systemName: phase.symbol).foregroundStyle(.mint)
            }
            .widgetURL(context.attributes.url)
        }
    }
}
