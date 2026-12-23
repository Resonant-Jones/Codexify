import {Config} from "@remotion/cli/config";

Config.setEntryPoint("src/index.ts");
Config.setVideoImageFormat("jpeg");

// Eagerly compile Studio modules so Webpack does not open a second HTTP port.
Config.overrideWebpackConfig((config) => ({
  ...config,
  experiments: {...config.experiments, lazyCompilation: false},
}));
Config.setPublicLicenseKey('free-license');
