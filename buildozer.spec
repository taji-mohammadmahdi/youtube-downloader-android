[app]

# Application identity
title = YouTube Downloader
package.name = youtubedownloader
package.domain = org.example

# Project source
source.dir = .
source.include_exts = py,png,jpg,kv,atlas,ttf,otf
version = 1.2.5

# Dependencies. FFmpeg and av_codecs are python-for-android native recipes (not pip packages).
# av_codecs enables libshine for MP3 encoding. QuickJS-NG is cross-compiled by build_android.sh.
requirements = python3,kivy==2.3.1,yt-dlp==2026.12.06,yt-dlp-ejs==0.9.0,certifi,arabic-reshaper,python-bidi,ffmpeg,av_codecs

orientation = portrait
fullscreen = 0

# Network and legacy Android storage support.
android.permissions = INTERNET, WRITE_EXTERNAL_STORAGE
android.api = 35
android.minapi = 24
android.archs = arm64-v8a
android.accept_sdk_license = True

p4a.bootstrap = sdl2
p4a.branch = develop

[buildozer]
log_level = 2
warn_on_root = 1
