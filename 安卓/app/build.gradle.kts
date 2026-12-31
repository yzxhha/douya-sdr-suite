// 豆芽 SDR 套件（安卓版）——应用模块构建脚本
// 说明：DSP 核心与 Windows 桌面版共用同一份 C 源码（../源代码/c核心），
// 通过 CMake 交叉编译为 libdspcore.so，再由 JNI 桥接层暴露给 Kotlin。
plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

android {
    namespace = "com.douya.sdr"
    compileSdk = 34
    // 与 CI/本机构建脚本安装的 NDK 版本保持一致，避免 AGP 自动挑选未安装版本
    ndkVersion = "26.1.10909125"

    defaultConfig {
        applicationId = "com.douya.sdr"
        minSdk = 24
        targetSdk = 34
        versionCode = 100
        versionName = "1.0.0"

        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
        // 只保留中英两种语言资源
        resourceConfigurations += listOf("zh", "en")

        ndk {
            // 覆盖主流手机与平板架构
            abiFilters += listOf("arm64-v8a", "armeabi-v7a", "x86_64")
        }

        externalNativeBuild {
            cmake {
                cppFlags += listOf("-O2", "-std=c99")
                arguments += listOf("-DANDROID_STL=c++_shared")
            }
        }
    }

    externalNativeBuild {
        cmake {
            path = file("src/main/cpp/CMakeLists.txt")
            version = "3.22.1"
        }
    }

    buildTypes {
        release {
            isMinifyEnabled = false
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"),
                          "proguard-rules.pro")
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    kotlinOptions {
        jvmTarget = "17"
    }

    buildFeatures {
        compose = true
    }

    composeOptions {
        kotlinCompilerExtensionVersion = "1.5.14"
    }

    packaging {
        resources.excludes += "/META-INF/{AL2.0,LGPL2.1}"
    }
}

dependencies {
    implementation("androidx.core:core-ktx:1.13.1")
    implementation("androidx.lifecycle:lifecycle-runtime-ktx:2.8.4")
    implementation("androidx.activity:activity-compose:1.9.1")
    implementation(platform("androidx.compose:compose-bom:2024.06.00"))
    implementation("androidx.compose.ui:ui")
    implementation("androidx.compose.ui:ui-graphics")
    implementation("androidx.compose.material3:material3")
    implementation("androidx.compose.material:material-icons-extended")

    // USB OTG 与 SDR 设备通信：直接用 Android 框架自带的 android.hardware.usb，
    // 不需要额外的 usb-connectivity 依赖（该坐标在 Google Maven 上并不存在）

    // 单元测试与设备测试
    testImplementation("junit:junit:4.13.2")
    androidTestImplementation("androidx.test.ext:junit:1.2.1")
    androidTestImplementation("androidx.test.espresso:espresso-core:3.6.1")
}
