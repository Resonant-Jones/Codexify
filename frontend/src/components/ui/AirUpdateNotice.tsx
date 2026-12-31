import { useEffect, useState } from "react";

declare const __AIR_BUILD_ID__: string;

export function AirUpdateNotice() {
  const [available, setAvailable] = useState(false);

  useEffect(() => {
    if (!__AIR_BUILD_ID__) return;
    const lifecycle = new AbortController();
    let checking = false;
    async function check() {
      if (document.visibilityState !== "visible" || checking) return;
      checking = true;
      try {
        const response = await fetch("/air-build.json", {
          cache: "no-store",
          redirect: "error",
          signal: lifecycle.signal,
        });
        if (!response.ok || !response.headers.get("content-type")?.includes("application/json")) return;
        const { id } = await response.json();
        if (!lifecycle.signal.aborted && typeof id === "string" &&
            /^[0-9a-f-]{36}$/.test(id) && id !== __AIR_BUILD_ID__) setAvailable(true);
      } catch {
        // Offline, or Access needs a new session. Keep the running tab usable.
      } finally {
        checking = false;
      }
    }
    void check();
    const timer = window.setInterval(check, 30_000);
    document.addEventListener("visibilitychange", check);
    window.addEventListener("focus", check);
    return () => {
      lifecycle.abort();
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", check);
      window.removeEventListener("focus", check);
    };
  }, []);

  if (!available) return null;
  return (
    <aside className="fixed bottom-4 right-4 z-[3000] flex max-w-[calc(100%-2rem)] items-center gap-3 rounded-xl border border-[var(--panel-border)] bg-[var(--panel-bg)] p-3 text-sm text-[var(--text)] shadow-xl">
      <span role="status">New version available</span>
      <button type="button" className="rounded-md border px-3 py-1" onClick={() => {
        // Session persistence is not a guarantee that every unsent change is durable.
        if (window.confirm("Reload to update Codexify? Unsent drafts or other unsaved changes may be lost. Cancel to keep working, or OK to reload.")) {
          window.location.reload();
        }
      }}>
        Reload
      </button>
    </aside>
  );
}
