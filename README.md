# YouTube Downloader for Android

An Android video downloader built with **Python and Kivy**, designed to retrieve available YouTube video formats, download the selected quality, and save the result to the device's gallery.

## Features

- **YouTube URL Input:** Enter a YouTube video URL.
- **Quality Selection:** Retrieve and display available video formats and resolutions.
- **Download Progress:** Track download progress with percentage and downloaded data.
- **JavaScript Runtime Support:** Integrates QuickJS-NG and `yt-dlp-ejs` to support YouTube's JavaScript-dependent extraction mechanisms.
- **FFmpeg Integration:** Supports merging separate audio and video streams when required.
- **Fallback Format Selection:** Attempts to use a compatible single-file format when separate streams cannot be used.
- **Gallery Integration:** Save downloaded videos to the Android gallery using Android MediaStore APIs.

## Tech Stack

| Technology | Purpose |
|---|---|
| Python | Core application logic |
| Kivy | Android application UI |
| yt-dlp | Video information extraction and downloading |
| yt-dlp-ejs | YouTube JavaScript extraction support |
| QuickJS-NG | JavaScript runtime |
| FFmpeg | Audio/video processing and merging |
| Buildozer | Android application packaging |
| python-for-android | Python-to-Android build toolchain |
| PyJNIus | Android Java API integration |

## Project Structure

The project includes the application source code, Android build configuration, build scripts, and supporting recipes required by the Android build process.

## Build Instructions

The project is intended to be built on macOS using the provided build script.

Install the required system dependencies and Python build tools according to the project's build configuration.

Then run:

```bash
./build_android.sh
```

The generated Android package should be available in the `bin/` directory after a successful build.

## Compatibility and Limitations

YouTube frequently changes its video delivery and extraction mechanisms. Therefore, not every video or quality is guaranteed to be available.

Some videos may require additional authentication or verification, and certain formats may not be downloadable.

## Project Status

**Under Development**

Build and device testing are still pending. Features and compatibility claims should be updated as they are successfully tested.

## Disclaimer

This project is intended for educational purposes and for downloading content that you own or are authorized to download.

Users are responsible for complying with applicable copyright laws and YouTube's terms of service.