import { createContext, useContext, useRef, type ReactNode, type RefObject } from "react";
import { toRgba, useBackdropLuminance, type Rgb, type WashSpec } from "@/theme/backdropLuminance";

type GreetingBackdrop = {
  src: string;
  elementRef: RefObject<HTMLElement | null>;
  wash: WashSpec;
  underlay: { top: Rgb; bottom: Rgb };
  mode: "light" | "dark";
};

export const GreetingBackdropContext = createContext<GreetingBackdrop | null>(null);

const neutral = { r: 0, g: 0, b: 0 };

export function LandingGreeting({ children }: { children: ReactNode }) {
  const backdrop = useContext(GreetingBackdropContext);
  const regionRef = useRef<HTMLHeadingElement>(null);
  const emptyRef = useRef<HTMLElement>(null);
  const contrast = useBackdropLuminance({
    src: backdrop?.src ?? null,
    elementRef: backdrop?.elementRef ?? emptyRef,
    regionRef,
    wash: backdrop?.wash ?? { color: neutral, startAlpha: 0, endAlpha: 0 },
    underlay: backdrop?.underlay ?? { top: neutral, bottom: neutral },
    mode: backdrop?.mode ?? "light",
    enabled: Boolean(backdrop),
    observeAncestors: true,
  });
  const backing = backdrop && contrast.needsBacking
    ? toRgba(contrast.backing, Math.ceil(contrast.backingAlpha * 1000) / 1000)
    : null;

  return (
    <h1
      ref={regionRef}
      className="relative isolate max-w-full text-center font-semibold text-[length:clamp(28px,4.5vw,44px)]"
      style={{
        lineHeight: 1.16,
        maxWidth: "min(100%, 26ch)",
        textWrap: "balance",
        marginBottom: 20,
        overflowWrap: "anywhere",
        color: backdrop ? toRgba(contrast.foreground, 1) : "var(--text)",
      }}
    >
      {backing && (
        <span
          aria-hidden="true"
          data-testid="guardian-greeting-scrim"
          className="pointer-events-none absolute -z-10"
          style={{
            // Fade only outside the measured heading so the solved opacity is
            // maintained everywhere behind the text itself.
            inset: "-20px -24px",
            background: backing,
            maskImage: "linear-gradient(to right, transparent, black 24px, black calc(100% - 24px), transparent), linear-gradient(to bottom, transparent, black 20px, black calc(100% - 20px), transparent)",
            maskComposite: "intersect",
          }}
        />
      )}
      {children}
    </h1>
  );
}
