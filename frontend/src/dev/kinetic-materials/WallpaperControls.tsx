import { useLayoutEffect, useRef, useState, type CSSProperties, type DragEvent } from "react";
import { ImageIcon, RotateCcw, Trash2, Upload } from "lucide-react";
import { scenes, type Scene } from "./scenes";
import { centered, decodeWallpaper, formats, importError } from "./wallpaper";

export function useWallpaper() {
  const [calibration, setCalibration] = useState<Scene>("Dusk");
  const [custom, setCustom] = useState<HTMLImageElement>();
  const [selected, setSelected] = useState(false);
  const [placement, setPlacement] = useState(centered);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [dragging, setDragging] = useState(false);
  const pending = useRef<AbortController | null>(null);

  useLayoutEffect(() => () => pending.current?.abort(), []);
  useLayoutEffect(() => {
    if (custom) return () => URL.revokeObjectURL(custom.src);
  }, [custom]);

  function cancel() {
    pending.current?.abort();
    pending.current = null;
    setLoading(false);
    setError("");
  }

  async function load(files: FileList) {
    cancel();
    if (files.length !== 1) {
      setError("Choose one image at a time.");
      return;
    }
    const request = new AbortController();
    pending.current = request;
    setLoading(true);
    try {
      const image = await decodeWallpaper(files[0], request.signal);
      if (request.signal.aborted) {
        URL.revokeObjectURL(image.src);
        return;
      }
      setCustom(image);
      setSelected(true);
      setPlacement(centered);
    } catch (reason) {
      if (!request.signal.aborted) setError(importError(reason));
    } finally {
      if (pending.current === request) {
        pending.current = null;
        setLoading(false);
      }
    }
  }

  function choose(scene?: Scene) {
    cancel();
    setSelected(!scene);
    if (scene) setCalibration(scene);
  }

  function remove() {
    cancel();
    setSelected(false);
    setCustom(undefined);
    setPlacement(centered);
  }

  function reset() {
    remove();
    setCalibration("Dusk");
    setDragging(false);
  }

  const active = selected ? custom : undefined;
  const drop = {
    onDragOver(event: DragEvent) {
      if (!event.dataTransfer.types.includes("Files")) return;
      event.preventDefault();
      event.dataTransfer.dropEffect = "copy";
      setDragging(true);
    },
    onDragLeave(event: DragEvent) {
      if (!(event.relatedTarget instanceof Node) || !event.currentTarget.contains(event.relatedTarget)) {
        setDragging(false);
      }
    },
    onDrop(event: DragEvent) {
      event.preventDefault();
      setDragging(false);
      if (event.dataTransfer.types.includes("Files")) void load(event.dataTransfer.files);
    },
  };

  return {
    source: active ?? scenes[calibration], placement: active ? placement : centered,
    custom, active, calibration, setPlacement, loading, error, dragging, drop, load, choose, remove, reset,
  };
}

export function WallpaperControls({ wallpaper }: { wallpaper: ReturnType<typeof useWallpaper> }) {
  const input = useRef<HTMLInputElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const { active, calibration, custom, loading, error, choose, placement, setPlacement } = wallpaper;
  const hint = custom ? `${custom.naturalWidth} × ${custom.naturalHeight} px · Local only` : "Drop an image here · Local only";
  function position(axis: "x" | "y", label: string) {
    const value = placement[axis];
    return (
      <label className="km-position">
        <span>{label}</span>
        <input type="range" min="0" max="100" value={value}
          aria-label={label + " position"} aria-valuetext={value + "%"} aria-describedby="km-position-hint"
          style={{ "--value": value + "%" } as CSSProperties}
          onChange={event => setPlacement({ ...placement, [axis]: event.currentTarget.valueAsNumber })} />
        <span aria-hidden="true">{value}%</span>
      </label>
    );
  }

  return (
    <section className="km-wallpaper" aria-label="Wallpaper settings">
      <div className="km-wallpaper-top">
        <h2><ImageIcon size={16} aria-hidden="true" />Wallpaper</h2>
        <span aria-live="polite">{loading ? "Decoding image…" : hint}</span>
        <input ref={input} type="file" hidden accept={formats} aria-label="Choose wallpaper file"
          onChange={event => {
            if (event.currentTarget.files?.length) void wallpaper.load(event.currentTarget.files);
            event.currentTarget.value = "";
          }} />
        <button type="button" className="km-import" ref={trigger} onClick={() => input.current?.click()}
          aria-describedby="km-formats" aria-busy={loading}>
          <Upload size={15} aria-hidden="true" />{custom ? "Replace" : "Import image"}
        </button>
        {custom && <button type="button" className="km-remove" aria-label="Remove wallpaper"
          onClick={() => { wallpaper.remove(); trigger.current?.focus(); }}>
          <Trash2 size={15} aria-hidden="true" />Remove
        </button>}
      </div>
      {error && <p role="alert" className="km-error">{error}</p>}
      <div className="km-scenes" role="group" aria-label="Wallpaper">
        {(Object.keys(scenes) as Scene[]).map(name =>
          <button key={name} type="button" aria-pressed={!active && name === calibration} onClick={() => choose(name)}>
            <span style={{ backgroundImage: `url("${scenes[name]}")` }} />{name}
          </button>
        )}
        {custom && <button type="button" aria-pressed={!!active} onClick={() => choose()}>
          <span style={{ backgroundImage: `url("${custom.src}")` }} />Custom
        </button>}
      </div>
      {active && <div className="km-placement" role="group" aria-label="Wallpaper composition">
        <div className="km-choice" role="group" aria-label="Image fit">
          {(["Cover", "Contain"] as const).map(fit =>
            <button type="button" key={fit} aria-pressed={placement.fit === fit}
              onClick={() => setPlacement({ ...placement, fit })}>{fit}</button>
          )}
        </div>
        {position("x", "Horizontal")}
        {position("y", "Vertical")}
        <button type="button" className="km-level" onClick={() => setPlacement({ ...placement, x: 50, y: 50 })}>
          <RotateCcw size={14} aria-hidden="true" />Reset position
        </button>
      </div>}
      <div className="km-hints">
        <span id="km-formats">Still PNG, JPEG or WebP · Up to 20 MiB, 8192 px per side and 16,777,216 pixels total</span>
        {active && <span id="km-position-hint">Only cropped or padded axes move.</span>}
      </div>
    </section>
  );
}
