import * as React from "react";
import { createPortal } from "react-dom";
import { Input } from "@/components/ui/input";

type Props = {
  open: boolean;
  onClose: () => void;
  onSubmit: (data: { name: string; icon?: string; color?: string }) => Promise<void> | void;
  initialName?: string;
  isSaving?: boolean;
  defaultIcon?: string;
  error?: string | null;
};

function getPortalTarget(): HTMLElement | null {
  if (typeof document === "undefined") return null;
  return (
    document.getElementById("cfy-portal-root") ??
    document.getElementById("app") ??
    document.getElementById("root") ??
    document.body ??
    document.documentElement
  );
}

export default function ProjectFormModal({
  open,
  onClose,
  onSubmit,
  initialName,
  isSaving = false,
  defaultIcon = "📁",
  error = null,
}: Props) {
  const titleId = React.useId();
  const renaming = initialName !== undefined;
  const [name, setName] = React.useState(initialName ?? "");
  const [icon, setIcon] = React.useState(defaultIcon);

  React.useEffect(() => {
    setName(open ? initialName ?? "" : "");
    setIcon(defaultIcon);
  }, [open, initialName, defaultIcon]);

  if (!open) return null;

  const trimmedName = name.trim();
  const canSubmit = !isSaving && trimmedName !== "" && trimmedName !== initialName?.trim();

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!canSubmit) return;
    await onSubmit(renaming ? { name: trimmedName } : { name: trimmedName, icon: icon || defaultIcon });
  };

  // Render to a top-level portal so the modal escapes any ancestor that
  // establishes a containing block via `backdrop-filter`, `transform`,
  // `filter`, `will-change`, etc. — which would otherwise clip `position: fixed`
  // to the sidebar panel and push the action buttons off-screen.
  const portalTarget = getPortalTarget();
  if (!portalTarget) return null;

  return createPortal(
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby={titleId}
      className="fixed inset-0 z-[999] flex items-center justify-center"
      onKeyDown={(event) => {
        if (event.key !== "Escape") return;
        event.stopPropagation();
        event.preventDefault();
        if (!isSaving) onClose();
      }}
    >
      <div
        className="absolute inset-0 bg-black/60 backdrop-blur-sm"
        onClick={onClose}
      />
      <form
        onSubmit={handleSubmit}
        className="relative z-[1000] w-[min(520px,90vw)] rounded-2xl border p-5 shadow-2xl"
        style={{
          background: "var(--panel-sheet, var(--panel-bg, #1f1f1f))",
          borderColor: "var(--panel-border)",
        }}
      >
        <div className="mb-4">
          <h3 id={titleId} className="text-lg font-semibold" style={{ color: "var(--text)" }}>
            {renaming ? "Rename Project" : "Create Project"}
          </h3>
        </div>
        {error && (
          <div
            role="alert"
            className="mb-3 rounded-lg border px-3 py-2 text-sm"
            style={{ borderColor: "rgba(248,113,113,0.6)", color: "#f87171" }}
          >
            {error}
          </div>
        )}
        <div className="space-y-3">
          <div>
            <label className="block text-sm mb-1 opacity-80" htmlFor="projName">
              Name
            </label>
            <Input
              id="projName"
              value={name}
              maxLength={255}
              disabled={isSaving}
              onChange={(e) => setName(e.target.value)}
              placeholder="e.g., Research, Life Admin…"
              className="rounded-xl"
              style={{ background: "transparent", borderColor: "var(--panel-border)", color: "var(--text)" }}
              autoFocus
            />
          </div>
          {!renaming && (
            <div>
              <label className="block text-sm mb-1 opacity-80" htmlFor="projIcon">
                Icon (emoji or short label)
              </label>
              <Input
                id="projIcon"
                value={icon}
                onChange={(e) => setIcon(e.target.value)}
                placeholder={defaultIcon}
                className="rounded-xl"
                style={{ background: "transparent", borderColor: "var(--panel-border)", color: "var(--text)" }}
              />
            </div>
          )}
        </div>
        <div className="mt-5 flex justify-end gap-2">
          <button type="button" className="embedded-btn" onClick={onClose} disabled={isSaving}>
            Cancel
          </button>
          <button type="submit" className="embedded-btn" disabled={!canSubmit}>
            {renaming ? (isSaving ? "Saving…" : "Save") : (isSaving ? "Creating…" : "Create Project")}
          </button>
        </div>
      </form>
    </div>,
    portalTarget
  );
}
