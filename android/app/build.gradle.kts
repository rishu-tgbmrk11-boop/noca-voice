plugins { id("com.android.application") }

android {
    namespace = "noca"
    compileSdk = 36
    defaultConfig {
        applicationId = "io.github.rishu_tgbmrk11_boop.nocavoice"
        minSdk = 28
        targetSdk = 36
        versionCode = (findProperty("code") as String?)?.toInt() ?: 10        // -Pcode=99: for testing updates
        versionName = if (hasProperty("code")) "99" else "0.9.1"
    }
    buildTypes {
        release {
            isMinifyEnabled = true
            isShrinkResources = true
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "rules.pro")
        }
        debug { applicationIdSuffix = ".test" }
    }
    lint { abortOnError = true; disable += setOf("SetTextI18n", "HardcodedText") }
}
