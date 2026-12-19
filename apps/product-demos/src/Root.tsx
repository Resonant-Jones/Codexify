import {Composition} from "remotion";
import {CodexifyInterfaceCloseups, SHOT_MAP as closeups} from "./compositions/CodexifyInterfaceCloseups";
import CodexifyPersonalizedPresentation, {SHOT_MAP as personalized} from "./compositions/CodexifyPersonalizedPresentation";

const format = {width: 1920, height: 1080, fps: 30};
const duration = (shots: {start: number; duration: number}[]) =>
  Math.max(...shots.map((shot) => shot.start + shot.duration));

export const ShowcaseStudio = () => (
  <>
    <Composition
      id="CodexifyInterfaceCloseups"
      component={CodexifyInterfaceCloseups}
      durationInFrames={duration(closeups)}
      {...format}
    />
    <Composition
      id="CodexifyPersonalizedPresentation"
      component={CodexifyPersonalizedPresentation}
      durationInFrames={duration(personalized)}
      {...format}
    />
  </>
);
