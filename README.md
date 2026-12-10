# YouTube Downloader for Android

A standalone Kivy/Buildozer Android downloader with a dark YouTube-inspired interface. This release adds adaptive YouTube downloads: it fetches separate video/audio streams when required and merges them locally with FFmpeg.

## Features

- YouTube watch, Shorts, live, and `youtu.be` video URLs
- Quality discovery and selection with yt-dlp
- Bundled EJS challenge scripts (`yt-dlp-ejs`)
- QuickJS-NG JavaScript runtime compiled for Android arm64
- FFmpeg Android executable packaged inside the APK for adaptive-stream merging
- Live download percentage and transferred-size reporting
- Retry handling for transient network and fragment failures
- Non-blocking downloads on a worker thread
- Android MediaStore publishing to `Movies/YouTube`
- Java NIO file transfer, carried over from the stable Aparat Downloader implementation

## Why QuickJS and FFmpeg?

YouTube commonly serves high-resolution video and audio as separate streams. FFmpeg merges them without re-encoding. Recent yt-dlp releases also require EJS challenge scripts and a supported JavaScript runtime for full YouTube extraction. The APK therefore includes `yt-dlp-ejs==0.9.0`, QuickJS-NG, and the python-for-android FFmpeg recipe.

`build_android.sh` first runs Buildozer to install the Android toolchain and build FFmpeg, cross-compiles QuickJS-NG `v0.17.0` for `arm64-v8a`, places its executable in python-for-android's native executable collection, and runs Buildozer again. It verifies that both `libqjsbin.so` and `libffmpegbin.so` are present in the final APK.

## Limitations

The app tries yt-dlp automatic client selection first, then may retry public `android_vr`, `web_safari`, and `tv` clients when the available formats are limited. This can expose alternate endpoints, including HLS, but cannot guarantee every URL. YouTube is gradually requiring PO Tokens for some clients and streams. This project does not bundle a PO Token provider service, browser-cookie import, or account login, so some formats and sign-in-gated videos may remain unavailable. Private, deleted, members-only, geo-restricted, certain live streams, and DRM-protected content may not be downloadable. The app does not bypass DRM or access controls.

Streams are merged without re-encoding to preserve their original quality. Depending on codec compatibility, the merged output may be MKV rather than MP4. Use a compatible Android video player if the device gallery cannot play MKV.

Use the app only for videos you own or are authorized to download, and in accordance with the relevant service's terms.

## Build on macOS (Apple Silicon)

### Prerequisites

- macOS and Xcode Command Line Tools
- Python 3.14 (for the current python-for-Android `develop` branch)
- Java 17
- Buildozer 1.6.0
- Git and CMake
- Several GB of free disk space for Android SDK/NDK and native builds

Install system tools:

```bash
xcode-select --install
brew install git cmake autoconf automake libtool pkg-config
brew install openjdk@17
```

Create the build environment:

```bash
cd YouTube_Downloader_Project
python3.14 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip setuptools wheel
python -m pip install buildozer==1.6.0 legacy-cgi setuptools Cython==0.29.34
```

Build the complete APK:

```bash
./build_android.sh
```

The script performs the initial Buildozer build, cross-compiles QuickJS-NG for Android arm64 using the NDK installed by Buildozer, packages the native runtime, and rebuilds/verifies the final APK. Java 17 is enabled only in that terminal session; it does not edit shell startup files.

The APK is written to `bin/`. Only `arm64-v8a` is targeted; the minimum Android API is 24.

## Project layout

```text
YouTube_Downloader_Project/
├── main.py
├── buildozer.spec
├── requirements.txt
├── build_android.sh
├── README_FA.md
├── README.md
└── .gitignore
```

Buildozer's `.buildozer/` folder and native binaries are generated during the build and are intentionally excluded from the source ZIP.

## Version 1.2.3 changes

The MediaStore `IS_PENDING` values are now passed as explicit `java.lang.Boolean` objects to avoid Pyjnius overload resolution errors.
