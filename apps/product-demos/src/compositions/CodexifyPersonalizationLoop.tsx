import {AbsoluteFill, Img, OffthreadVideo, Sequence, cancelRender, staticFile, useCurrentFrame, type CalculateMetadataFunction} from 'remotion';
import {assetPath, duration, layersAt, validateManifest, type CaptureManifest} from '../production/capture-contract.mjs';

type Props = {manifestPath: string; manifest?: CaptureManifest};

const sha256 = async (bytes: ArrayBuffer) => Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', bytes))).map(v => v.toString(16).padStart(2, '0')).join('');

async function verifyAsset(src: string, width: number, height: number, recording: boolean) {
  await new Promise<void>((resolve, reject) => {
    if (recording) {
      const video = document.createElement('video');
      video.onloadedmetadata = () => {
        const valid = video.videoWidth === width && video.videoHeight === height;
        video.removeAttribute('src'); video.load();
        valid ? resolve() : reject(new Error('Recording geometry mismatch'));
      };
      video.onerror = () => reject(new Error('Recording is not decodable'));
      video.src = src;
    } else {
      const img = new Image();
      img.onload = () => img.naturalWidth === width && img.naturalHeight === height ? resolve() : reject(new Error('Checkpoint geometry mismatch'));
      img.onerror = () => reject(new Error('Checkpoint is not decodable'));
      img.src = src;
    }
  });
}

export const captureMetadata: CalculateMetadataFunction<Props> = async ({props}) => {
  // Permit composition inventory with no session. Selecting/rendering the empty
  // composition still fails explicitly below; no illustration is substituted.
  if (!props.manifestPath) return {};
  const response = await fetch(staticFile(assetPath(props.manifestPath)));
  if (!response.ok) throw new Error('Capture manifest is not retrievable');
  const manifest = validateManifest(await response.json());
  for (const a of manifest.assets) {
    const url = staticFile(a.src);
    const res = await fetch(url);
    if (!res.ok) throw new Error('Required capture missing: ' + a.id);
    const bytes = await res.arrayBuffer();
    if (await sha256(bytes) !== a.sha256) throw new Error('Capture checksum mismatch: ' + a.id);
    await verifyAsset(url, a.width, a.height, a.kind === 'recording');
  }
  return {durationInFrames: duration(manifest), width: manifest.width, height: manifest.height, fps: manifest.fps, props: {...props, manifest}};
};

export const CodexifyPersonalizationLoop = ({manifest}: Props) => {
  const frame = useCurrentFrame();
  if (!manifest) throw new Error('A verified genuine-capture manifest is required. Prepare production assets and pass manifestPath.');
  validateManifest(manifest);
  return <AbsoluteFill style={{backgroundColor: '#000'}}>
    {layersAt(frame, manifest).map(layer => {
      const shot = manifest.shots[layer.index];
      const asset = manifest.assets.find(a => a.id === shot.assetId)!;
      return <Sequence key={shot.id} name={shot.id} from={layer.from} layout="none">
        <AbsoluteFill style={{opacity: layer.opacity}}>
          {asset.kind === 'checkpoint'
            ? <Img src={staticFile(asset.src)} style={{width: '100%', height: '100%', objectFit: 'contain'}} onError={() => cancelRender(new Error('Required checkpoint failed to load'))}/>
            : <OffthreadVideo src={staticFile(asset.src)} trimBefore={shot.sourceStartFrame} muted style={{width: '100%', height: '100%', objectFit: 'contain'}} onError={error => cancelRender(new Error(String(error)))}/>}
        </AbsoluteFill>
      </Sequence>;
    })}
  </AbsoluteFill>;
};
