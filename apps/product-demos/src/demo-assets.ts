import {getStaticFiles} from "remotion";

/** Resolve only files in this package's public directory, without probing the network. */
export const demoAsset = (path: string | undefined): string | undefined => {
  if (!path) return undefined;
  const name = path.replace(/^\/?public\//, "").replace(/^\//, "");
  if (!name.startsWith("demo/codexify/")) return undefined;
  return getStaticFiles().find((file) => file.name === name)?.src;
};
