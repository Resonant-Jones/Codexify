import {Composition, Folder, Still} from "remotion";
import {CodexifyPersonalizationLoop, captureMetadata} from "./compositions/CodexifyPersonalizationLoop";
import {CodexifyInterfaceCloseups, SHOT_MAP as closeups} from "./compositions/CodexifyInterfaceCloseups";
import CodexifyPersonalizedPresentation, {SHOT_MAP as personalized} from "./compositions/CodexifyPersonalizedPresentation";

import {
  CodexifyHomepageShowcase, GuardianFeature, FeedFeature,
  PersonalizationFeature, HeroPoster, DesktopPoster, MobilePoster,
} from "./compositions/CodexifyHomepageShowcase";

const format = {width: 1920, height: 1080, fps: 30};
const duration = (shots: {start: number; duration: number}[]) =>
  Math.max(...shots.map((shot) => shot.start + shot.duration));

export const ShowcaseStudio = () => (
  <>
    <Composition
      id="CodexifyPersonalizationLoop"
      component={CodexifyPersonalizationLoop}
      durationInFrames={720}
      width={1920}
      height={1080}
      fps={30}
      defaultProps={{manifestPath: ''}}
      calculateMetadata={captureMetadata}
    />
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
    <Composition
      id="CodexifyHomepageShowcase"
      component={CodexifyHomepageShowcase}
      durationInFrames={1350}
      width={1920}
      height={1080}
      fps={30}
      defaultProps={{approvedForPublication: false}}
    />
    <Folder name="Homepage-Assets">
      <Composition id="CodexifyGuardianFeature" component={GuardianFeature}
        durationInFrames={210} width={1920} height={1080} fps={30}
        defaultProps={{approvedForPublication: false}}/>
      <Composition id="CodexifyFeedFeature" component={FeedFeature}
        durationInFrames={240} width={1920} height={1080} fps={30}
        defaultProps={{approvedForPublication: false}}/>
      <Composition id="CodexifyPersonalizationFeature" component={PersonalizationFeature}
        durationInFrames={180} width={1920} height={1080} fps={30}
        defaultProps={{approvedForPublication: false}}/>
      <Still id="CodexifyHeroPoster" component={HeroPoster} width={1920} height={1080}
        defaultProps={{approvedForPublication: false}}/>
      <Still id="CodexifyDesktopPoster" component={DesktopPoster} width={1920} height={1080}
        defaultProps={{approvedForPublication: false}}/>
      <Still id="CodexifyMobilePoster" component={MobilePoster} width={1920} height={1080}
        defaultProps={{approvedForPublication: false}}/>
    </Folder>
  </>
);
