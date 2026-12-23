export type CaptureAsset = {
  id: string; kind: 'checkpoint' | 'recording'; src: string; sha256: string;
  width: number; height: number; durationSeconds: number;
  provenance: {receiptSha256: string; sourceRevision: string; sceneId: string; captureKind: 'checkpoint' | 'recording'};
};
export type CaptureShot = {id: string; assetId: string; durationFrames: number; dissolveToNextFrames: number; sourceStartFrame: number};
export type CaptureManifest = {version: 1; id: string; width: number; height: number; fps: number; loop: boolean; assets: CaptureAsset[]; shots: CaptureShot[]};
export function assetPath(value: string): string;
export function validateManifest(value: unknown): CaptureManifest;
export function duration(value: CaptureManifest): number;
export function layersAt(frame: number, manifest: CaptureManifest): {index: number; from: number; opacity: number}[];
