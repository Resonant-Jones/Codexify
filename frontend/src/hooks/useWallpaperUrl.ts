import { useCallback } from "react";

import { useAccountPresentation } from "@/features/settings/accountPresentation";
import { useRenderableMediaSrc } from "@/hooks/useRenderableMediaSrc";
import { setWallpaperPreference } from "@/lib/wallpaperPreference";

export function useWallpaperUrl() {
  const { wallpaperSrc, epoch, deviceLocal } = useAccountPresentation();
  const renderableWallpaper = useRenderableMediaSrc(deviceLocal ? wallpaperSrc : null);

  const setWallpaper = useCallback((src: string | null) => setWallpaperPreference(src, epoch), [epoch]);

  return {
    wallpaperUrl: wallpaperSrc,
    renderableWallpaperUrl: deviceLocal && wallpaperSrc ? renderableWallpaper.src || null : wallpaperSrc,
    setWallpaper,
  } as const;
}

export default useWallpaperUrl;
