plugins {
    alias(libs.plugins.android.application)
    alias(libs.plugins.kotlin.compose)
    alias(libs.plugins.kotlin.serialization)
}

fun setting(name: String, default: String = "") = providers.gradleProperty("orvessa.$name").getOrElse(default)

fun quoted(value: String) = "\"" + value.replace("\\", "\\\\").replace("\"", "\\\"") + "\""

android {
    namespace = "com.orvessa.pay"
    buildToolsVersion = "37.0.0"
    compileSdk {
        version = release(37) {
            minorApiLevel = 2
        }
    }

    defaultConfig {
        applicationId = "com.orvessa.pay"
        minSdk = 29
        targetSdk = 37
        versionCode = setting("versionCode", "41").toInt()
        versionName = setting("versionName", "4.1.0")
        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
        buildConfigField("String", "API_URL", quoted(setting("apiUrl", "https://api.orvessapay.example")))
        buildConfigField("String", "LOOKUP_URL", quoted(setting("lookupUrl", "https://lookup.orvessa-mobile.example")))
        buildConfigField("String", "LOOKUP_KEY", quoted(setting("lookupKey")))
        buildConfigField("String", "HOST_ADDRESS", quoted(""))
    }

    signingConfigs {
        create("release") {
            val store = setting("signingStore")
            if (store.isNotEmpty()) {
                storeFile = file(store)
                storePassword = System.getenv("ORVESSA_SIGNING_PASSWORD")
                keyAlias = "orvessapay"
                keyPassword = System.getenv("ORVESSA_SIGNING_PASSWORD")
            }
        }
    }

    buildTypes {
        debug {
            buildConfigField("String", "HOST_ADDRESS", quoted(setting("hostAddress")))
        }
        release {
            isMinifyEnabled = true
            isShrinkResources = true
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
            if (setting("signingStore").isNotEmpty()) {
                signingConfig = signingConfigs.getByName("release")
            }
        }
    }

    buildFeatures {
        compose = true
        buildConfig = true
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    testOptions {
        unitTests.isIncludeAndroidResources = true
    }

    lint {
        warningsAsErrors = true
        abortOnError = true
        checkReleaseBuilds = true
    }
}

dependencies {
    implementation(platform(libs.compose.bom))
    implementation(libs.compose.material3)
    implementation(libs.compose.ui)
    implementation(libs.core.ktx)
    implementation(libs.activity.compose)
    implementation(libs.lifecycle.viewmodel.compose)
    implementation(libs.coroutines.android)
    implementation(libs.okhttp)
    implementation(libs.serialization.json)

    testImplementation(libs.junit)
    testImplementation(libs.robolectric)
    testImplementation(libs.coroutines.test)
    testImplementation(libs.okhttp.mockwebserver)
    testImplementation(libs.androidx.test.junit)

    androidTestImplementation(platform(libs.compose.bom))
    androidTestImplementation(libs.compose.ui.test.junit4)
    androidTestImplementation(libs.androidx.test.junit)
    androidTestImplementation(libs.androidx.test.runner)
    debugImplementation(libs.compose.ui.test.manifest)
}
