import SwiftUI
import UIKit

struct ScoutComposerTextInput: UIViewRepresentable {
    @Binding var text: String
    @Binding var isFocused: Bool
    let submit: () -> Void

    @Environment(\.isEnabled) private var isEnabled
    @Environment(\.scoutAccentTheme) private var accentTheme

    func makeCoordinator() -> Coordinator { Coordinator(self) }

    func makeUIView(context: Context) -> TextView {
        let view = TextView()
        view.delegate = context.coordinator
        view.backgroundColor = .clear
        view.font = .preferredFont(forTextStyle: .body)
        view.adjustsFontForContentSizeCategory = true
        view.textColor = .label
        view.textContainerInset = .zero
        view.textContainer.lineFragmentPadding = 0
        view.returnKeyType = .default
        view.accessibilityLabel = "Message Guardian"
        return view
    }

    func updateUIView(_ view: TextView, context: Context) {
        let coordinator = context.coordinator
        coordinator.input = self
        view.submit = submit
        view.tintColor = UIColor(accentTheme.tint)
        if view.text != text { view.text = text }
        if view.isEditable != isEnabled { view.isEditable = isEnabled }
        guard view.isFirstResponder != (isFocused && isEnabled) else { return }

        DispatchQueue.main.async { [weak view, weak coordinator] in
            guard let view, let coordinator, view.window != nil else { return }
            let input = coordinator.input
            if input.isFocused && input.isEnabled {
                if !view.isFirstResponder { view.becomeFirstResponder() }
            } else if view.isFirstResponder {
                view.resignFirstResponder()
            }
        }
    }

    func sizeThatFits(_ proposal: ProposedViewSize, uiView: TextView, context: Context) -> CGSize? {
        guard let width = proposal.width, width.isFinite, width > 0, let font = uiView.font else { return nil }
        let fitting = uiView.sizeThatFits(CGSize(width: width, height: .greatestFiniteMagnitude))
        let height = min(max(fitting.height, font.lineHeight), font.lineHeight * 5)
        return CGSize(width: width, height: ceil(height))
    }

    final class Coordinator: NSObject, UITextViewDelegate {
        var input: ScoutComposerTextInput

        init(_ input: ScoutComposerTextInput) { self.input = input }

        func textViewDidChange(_ textView: UITextView) {
            input.text = textView.text
        }

        func textViewDidBeginEditing(_ textView: UITextView) {
            syncFocus(true, from: textView)
        }

        func textViewDidEndEditing(_ textView: UITextView) {
            syncFocus(false, from: textView)
        }

        private func syncFocus(_ focused: Bool, from view: UITextView) {
            DispatchQueue.main.async { [weak self, weak view] in
                guard let self, view?.isFirstResponder == focused, input.isFocused != focused else { return }
                input.isFocused = focused
            }
        }
    }

    final class TextView: UITextView {
        var submit: (() -> Void)?

        // UIKit delivers these commands only for hardware keyboards. The software
        // keyboard goes through UITextView's normal multiline text input.
        private lazy var returnCommands: [UIKeyCommand] = ["\r", "\u{3}"].flatMap { input in
            let send = UIKeyCommand(input: input, modifierFlags: [], action: #selector(sendMessage))
            send.discoverabilityTitle = "Send message"
            let newline = UIKeyCommand(input: input, modifierFlags: .shift, action: #selector(insertLineBreak))
            newline.discoverabilityTitle = "Insert line break"
            send.wantsPriorityOverSystemBehavior = true
            newline.wantsPriorityOverSystemBehavior = true
            return [send, newline]
        }

        override var keyCommands: [UIKeyCommand]? {
            returnCommands + (super.keyCommands ?? [])
        }

        override func canPerformAction(_ action: Selector, withSender sender: Any?) -> Bool {
            if action == #selector(sendMessage) || action == #selector(insertLineBreak) {
                return isFirstResponder && isEditable && markedTextRange == nil
            }
            return super.canPerformAction(action, withSender: sender)
        }

        @objc private func sendMessage() {
            guard isEditable, markedTextRange == nil else { return }
            submit?()
        }

        @objc private func insertLineBreak() {
            guard isEditable, markedTextRange == nil else { return }
            insertText("\n")
        }
    }
}
