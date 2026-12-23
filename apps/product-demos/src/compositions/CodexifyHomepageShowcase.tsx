import React from "react";
import {
  AbsoluteFill, Easing, Img, Interactive, interpolate, Sequence,
  useCurrentFrame, useVideoConfig,
} from "remotion";
import {demoAsset} from "../demo-assets";

type Capture = "guardian-desktop" | "scout-mobile" | "feed-desktop" |
  "guardian-project" | "lenses-desktop";
type ShowcaseProps = {
  /** Set only after approving every original capture for public use. */
  approvedForPublication: boolean;
};

const capturePath = (name: Capture) => `demo/codexify/homepage/${name}.png`;
const required: Capture[] = [
  "guardian-desktop", "scout-mobile", "feed-desktop", "guardian-project", "lenses-desktop",
];
const resolve = (name: Capture, approved: boolean) => {
  const src = demoAsset(capturePath(name));
  if (src) return {src, provisional: false};
  if (approved) throw new Error(`Missing approved capture: ${capturePath(name)}`);
  return {
    src: name === "guardian-desktop"
      ? demoAsset("demo/codexify/homepage/guardian-archive.jpg")
      : undefined,
    provisional: true,
  };
};

const motion = {
  extrapolateLeft: "clamp",
  extrapolateRight: "clamp",
  easing: Easing.bezier(0.25, 0.1, 0.25, 1),
} as const;

const Stage = ({children, approved}: React.PropsWithChildren<{approved: boolean}>) => (
  <AbsoluteFill style={{
    backgroundColor: "#100d0b",
    backgroundImage: "radial-gradient(ellipse at 60% 65%, #422717 0%, #221710 37%, #100d0b 76%)",
    color: "#f6efe2",
    fontFamily: "Arial, sans-serif",
    overflow: "hidden",
  }}>
    {children}
    {!approved && <div style={{
      position: "absolute", right: 115, top: 47, padding: "8px 14px",
      color: "#e7c491", border: "1px solid #725439", borderRadius: 4,
      fontSize: 17, letterSpacing: "0.12em", background: "#19120e",
    }}>PRIVATE DRAFT · NOT FOR PUBLICATION</div>}
  </AbsoluteFill>
);

const Headline = ({children, eyebrow}: React.PropsWithChildren<{eyebrow: string}>) => (
  <div style={{position: "absolute", top: 56, left: 115, right: 115}}>
    <div style={{fontSize: 21, letterSpacing: "0.19em", color: "#d5a66b",
      textTransform: "uppercase", marginBottom: 12}}>{eyebrow}</div>
    {children}
  </div>
);

const Device = ({capture, approved, width, height, left, top, mobile = false,
  macro = false}: {
  capture: Capture; approved: boolean; width: number; height: number;
  left: number; top: number; mobile?: boolean; macro?: boolean;
}) => {
  const {src, provisional} = resolve(capture, approved);
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  return (
    <div style={{
      position: "absolute", left, top, width, height, boxSizing: "border-box",
      border: mobile ? "3px solid #af8d61" : "2px solid #98734d",
      padding: mobile ? 7 : 5, borderRadius: mobile ? 42 : 18,
      backgroundColor: "#100e0d",
      boxShadow: "0 24px 55px #0009, 0 0 30px #b9783820",
      translate: interpolate(frame, [0, 5 * fps], ["0px 12px", "0px 0px"], motion),
      scale: interpolate(frame, [0, 7 * fps], [0.985, 1], motion),
    }}>
      <div style={{
        width: "100%", height: "100%", borderRadius: mobile ? 34 : 12,
        overflow: "hidden", position: "relative", background: "#141110",
        display: "flex", alignItems: "center", justifyContent: "center",
      }}>
        {src ? <Img
          src={src}
          alt={capture.replaceAll("-", " ")}
          style={{
            width: "100%", height: "100%", objectFit: "contain",
            transformOrigin: mobile ? "center" : "50% 55%",
            scale: macro ? interpolate(frame, [0, 7 * fps], [1, 1.035], motion) : 1,
          }}
        /> : <div style={{
          textAlign: "center", maxWidth: "82%", padding: 16,
          color: "#af9580", lineHeight: 1.5, fontSize: mobile ? 17 : 25,
        }}>
          <div style={{fontFamily: "Georgia, serif", color: "#f1e2cc",
            fontSize: mobile ? 27 : 43, marginBottom: 12}}>Capture needed</div>
          {capture}.png
        </div>}
        {src && provisional && <div style={{
          position: "absolute", left: 12, bottom: 12, background: "#100d0b",
          border: "1px solid #83613f", borderRadius: 4, padding: "7px 12px",
          fontSize: 18, color: "#e5bb8f",
        }}>ARCHIVAL CAPTURE · REPLACE</div>}
      </div>
    </div>
  );
};

const Title = ({children}: React.PropsWithChildren) => (
  <Interactive.Div name="Scene headline" style={{
    color: "#f6efe2", fontFamily: "Georgia, Times New Roman, serif",
    fontSize: 66, lineHeight: 1.1, letterSpacing: "-0.035em",
  }}>{children}</Interactive.Div>
);

const PairScene = ({approved, closing = false}: {
  approved: boolean; closing?: boolean;
}) => (
  <Stage approved={approved}>
    <Headline eyebrow="Codexify">
      <Title>{closing ? "Build a world that stays yours." : "A workspace that stays yours."}</Title>
    </Headline>
    <Device capture="guardian-desktop" approved={approved}
      left={116} top={207} width={1456} height={820}/>
    <Device capture="scout-mobile" approved={approved}
      left={1470} top={276} width={322} height={704} mobile/>
  </Stage>
);

const FeatureScene = ({approved, capture, eyebrow, children, macro = false}: React.PropsWithChildren<{
  approved: boolean; capture: Capture; eyebrow: string; macro?: boolean;
}>) => (
  <Stage approved={approved}>
    <Headline eyebrow={eyebrow}><Title>{children}</Title></Headline>
    <Device capture={capture} approved={approved}
      left={233} top={205} width={1454} height={818} macro={macro}/>
  </Stage>
);

const MobilityScene = ({approved}: {approved: boolean}) => (
  <Stage approved={approved}>
    <Headline eyebrow="Scout"><Title>A look at the mobile experience.</Title></Headline>
    <Device capture="guardian-desktop" approved={approved}
      left={109} top={319} width={1170} height={659}/>
    <Device capture="scout-mobile" approved={approved}
      left={1350} top={196} width={370} height={810} mobile/>
  </Stage>
);

// A short fade through the onyx background at each edit keeps UI text free
// from overlapping images or cross-dissolved controls.
const Shot = ({children, seconds, first = false, last = false}: React.PropsWithChildren<{
  seconds: number; first?: boolean; last?: boolean;
}>) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const fadeIn = interpolate(frame, [0, 0.45 * fps], [0, 1], motion);
  const fadeOut = last ? 1 : interpolate(frame, [(seconds - 0.32) * fps, seconds * fps - 1], [1, 0], motion);
  return <AbsoluteFill style={{backgroundColor: "#100d0b"}}>
    <AbsoluteFill style={{opacity: (first ? interpolate(frame, [0, 0.8 * fps], [0, 1], motion) : fadeIn) * fadeOut}}>
      {children}
    </AbsoluteFill>
  </AbsoluteFill>;
};

export const CodexifyHomepageShowcase = ({approvedForPublication}: ShowcaseProps) => {
  const {fps} = useVideoConfig();
  if (approvedForPublication) required.forEach((name) => resolve(name, true));
  return (
    <AbsoluteFill style={{backgroundColor: "#100d0b"}}>
      <Sequence name="Opening" from={0} durationInFrames={5 * fps}>
        <Shot seconds={5} first><PairScene approved={approvedForPublication}/></Shot>
      </Sequence>
      <Sequence name="Conversation" from={5 * fps} durationInFrames={7 * fps}>
        <Shot seconds={7}><FeatureScene approved={approvedForPublication} capture="guardian-desktop"
          eyebrow="Guardian" macro>Conversation comes first.</FeatureScene></Shot>
      </Sequence>
      <Sequence name="Continuity" from={12 * fps} durationInFrames={8 * fps}>
        <Shot seconds={8}><FeatureScene approved={approvedForPublication} capture="feed-desktop"
          eyebrow="Feed">Keep your history within reach.</FeatureScene></Shot>
      </Sequence>
      <Sequence name="Working context" from={20 * fps} durationInFrames={7 * fps}>
        <Shot seconds={7}><FeatureScene approved={approvedForPublication} capture="guardian-project"
          eyebrow="Projects">Give your conversations context.</FeatureScene></Shot>
      </Sequence>
      <Sequence name="Personalization" from={27 * fps} durationInFrames={6 * fps}>
        <Shot seconds={6}><FeatureScene approved={approvedForPublication} capture="lenses-desktop"
          eyebrow="Lenses">Make the experience your own.</FeatureScene></Shot>
      </Sequence>
      <Sequence name="Mobility" from={33 * fps} durationInFrames={6 * fps}>
        <Shot seconds={6}><MobilityScene approved={approvedForPublication}/></Shot>
      </Sequence>
      <Sequence name="Closing" from={39 * fps} durationInFrames={6 * fps}>
        <Shot seconds={6} last><PairScene approved={approvedForPublication} closing/></Shot>
      </Sequence>
    </AbsoluteFill>
  );
};

// Independently renderable marketing clips, reusing the exact authored scenes.
export const GuardianFeature = ({approvedForPublication}: ShowcaseProps) =>
  <FeatureScene approved={approvedForPublication} capture="guardian-desktop" eyebrow="Guardian" macro>Conversation comes first.</FeatureScene>;
export const FeedFeature = ({approvedForPublication}: ShowcaseProps) =>
  <FeatureScene approved={approvedForPublication} capture="feed-desktop" eyebrow="Feed">Keep your history within reach.</FeatureScene>;
export const PersonalizationFeature = ({approvedForPublication}: ShowcaseProps) =>
  <FeatureScene approved={approvedForPublication} capture="lenses-desktop" eyebrow="Lenses">Make the experience your own.</FeatureScene>;
export const HeroPoster = ({approvedForPublication}: ShowcaseProps) =>
  <PairScene approved={approvedForPublication} closing/>;
export const DesktopPoster = ({approvedForPublication}: ShowcaseProps) =>
  <FeatureScene approved={approvedForPublication} capture="guardian-desktop" eyebrow="Guardian">Conversation comes first.</FeatureScene>;
export const MobilePoster = ({approvedForPublication}: ShowcaseProps) =>
  <MobilityScene approved={approvedForPublication}/>;
