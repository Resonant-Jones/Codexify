plugins {
    alias(libs.plugins.android.application)
    alias(libs.plugins.kotlin.android)
    alias(libs.plugins.kotlin.compose)
}

val scoutMermaidAssets by tasks.registering(Sync::class) {
    from(rootProject.file("../scout-ios/Scout/Resources")) {
        include("ScoutMermaid.zlib", "ScoutMermaid-LICENSE.txt", "ScoutMermaid-Source.txt")
    }
    into(layout.buildDirectory.dir("generated/scout-mermaid"))
}

tasks.named("preBuild").configure { dependsOn(scoutMermaidAssets) }

android {
    namespace = "ai.resonantconstructs.codexify.scout"
    compileSdk = 35

    defaultConfig {
        applicationId = "ai.resonantconstructs.codexify.scout"
        minSdk = 23
        targetSdk = 35
        versionCode = 1
        versionName = "0.1"
        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
    }

    sourceSets.getByName("main").assets.srcDir(layout.buildDirectory.dir("generated/scout-mermaid"))
    buildFeatures { compose = true }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}

kotlin { jvmToolchain(17) }

dependencies {
    implementation(platform(libs.compose.bom))
    implementation(libs.activity.compose)
    implementation(libs.androidx.webkit)
    implementation(libs.androidx.exifinterface)
    implementation(libs.compose.material3)
    implementation(libs.okhttp.client)
    implementation(libs.kotlinx.json)
    implementation(libs.commonmark.core)
    implementation(libs.commonmark.tables)
    testImplementation(libs.junit)
    testImplementation(libs.mockwebserver)
    testImplementation(libs.okhttp.tls)
    androidTestImplementation(platform(libs.compose.bom))
    androidTestImplementation(libs.compose.ui.test.junit4)
    androidTestImplementation(libs.androidx.test.runner)
    androidTestImplementation(libs.mockwebserver)
    androidTestImplementation(libs.okhttp.tls)
}
