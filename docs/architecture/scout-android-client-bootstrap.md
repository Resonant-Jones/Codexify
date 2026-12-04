# Scout Android client bootstrap

Scout Android is an internal Kotlin and Jetpack Compose presentation client in the monorepo. The local Kotlin adapter commit `22cb31cf779f58e3da47e7b580054dbf0756a1a8` is its baseline. The [Android project README](../../mobile/scout-android/README.md) records the toolchain, build commands, and launch procedure.

## Presentation boundary

The launcher Activity renders a single screen using local string resources and generated semantic tokens. The theme maps canonical sRGB channels and alpha to Compose colors and logical dimensions to dp. Compose handles scaled typography, scrolling and safe drawing insets. Recreating the Activity rebuilds this screen without loading user data.

The checked-in adapter derives from the canonical design registry. The Android project has no independent design value registry. Scout iOS remains a separate SwiftUI client. Its current Guardian, Feed, Library and Spaces routes are outside this bootstrap.

## Authority and future connectivity

The Android process owns ephemeral presentation. Guardian owns account authorization, conversations and durable application state. This screen performs no transport, writes no application records and requires no service configuration. Network partition and retry behavior become relevant only when a later task adds a real request.

The next prerequisite for connectivity is an explicitly scoped endpoint and authentication design under ADR-051 and the [Scout/Vault remote contract](ios-scout-vault-remote-contract.md). It must bind the chosen credential mode to the intended Guardian origin, keep local API keys separate from remote account sessions, and define failure behavior without credential fallback. Transport reachability confers no authority. Conversation submission and continuity are deferred.

## Evidence and support

At bootstrap, the canonical generator check passed. This host lacked a usable JDK and Android SDK. APK assembly and JVM tests stopped before compilation. Device launch and Activity recreation were unverified. The generated adapter belongs to the app source set, with compiler proof pending an Android build.

ADR-069 governs the Beta boundary. Android remains an internal development surface and the release gate remains HOLD. The source candidate introduces no new ADR or backend contract.
