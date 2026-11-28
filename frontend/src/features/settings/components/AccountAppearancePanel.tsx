import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

import { accountPresentation, useAccountPresentation } from "../accountPresentation";

export default function AccountAppearancePanel() {
  const profile = useAccountPresentation();
  const [draft, setDraft] = useState<{ epoch: number; value: string } | null>(null);
  const currentDraft = draft?.epoch === profile.epoch ? draft : null;
  const value = currentDraft?.value ?? profile.greetingName ?? "";
  useEffect(() => {
    setDraft((previous) => previous?.epoch === profile.epoch ? previous : null);
  }, [profile.epoch]);
  async function save(name: string | null) {
    if (!profile.greetingReady || profile.saving) return;
    const epoch = profile.epoch;
    if (await accountPresentation.saveGreeting(name?.trim() || null, epoch)) {
      setDraft((previous) => previous?.epoch === epoch ? null : previous);
    }
  }
  if (profile.deviceLocal) {
    return <p role="status" className="text-xs" style={{ color: "var(--muted)" }}>
      Appearance changes stay on this device. Account greeting and sync are unavailable in local mode.
    </p>;
  }
  return <section className="space-y-3 rounded-[var(--tile-radius,19px)] border border-[var(--panel-border)] p-[var(--card-pad)]" aria-label="Account profile and appearance">
    <h3 className="text-sm font-medium">Your profile</h3>
    <p className="text-xs" style={{ color: "var(--muted)" }}>When account sync is available, your greeting and appearance follow your account. Leave the greeting name empty for a neutral welcome.</p>
    <label className="block text-sm" htmlFor="account-greeting-name">Greeting name</label>
    <Input id="account-greeting-name" value={value} maxLength={255} disabled={!profile.greetingReady || profile.saving}
      autoComplete="off" onChange={(e) => setDraft({ epoch: profile.epoch, value: e.target.value })} />
    <div className="flex gap-2">
      <Button type="button" disabled={!profile.greetingReady || profile.saving || !currentDraft} onClick={() => void save(value)}>Save greeting</Button>
      <Button type="button" variant="ghost" disabled={!profile.greetingReady || profile.saving || (!profile.greetingName && !value)} onClick={() => {
        setDraft({ epoch: profile.epoch, value: "" });
        void save(null);
      }}>Use neutral greeting</Button>
    </div>
    {profile.greetingError && <div role="alert" className="text-sm">{profile.greetingError} <Button type="button" variant="ghost" onClick={() => {
      if (currentDraft && profile.greetingReady) void save(value);
      else accountPresentation.retryGreeting(profile.epoch);
    }}>Retry greeting</Button></div>}
    <label className="flex items-center gap-2 text-sm">
      <input type="checkbox" checked={profile.workspaceUnique} disabled={!profile.ready || profile.saving}
        onChange={(e) => void accountPresentation.setWorkspaceUnique(e.target.checked, profile.epoch)} />
      Keep this workspace’s appearance unique
    </label>
    <p className="text-xs" style={{ color: "var(--muted)" }}>{profile.workspaceUnique ? "Appearance changes stay with this workspace. Your greeting still follows your account." : "Wallpaper, theme, and materials can sync to your account."}</p>
    {profile.error ? <div role="alert" className="text-sm">{profile.error} <Button type="button" variant="ghost" onClick={() => accountPresentation.retry(profile.epoch)}>Retry appearance</Button></div>
      : <p role="status" className="text-xs" style={{ color: "var(--muted)" }}>{profile.saving ? "Saving…" : profile.ready ? "Account appearance is available." : "Account appearance has not loaded."}</p>}
  </section>;
}
