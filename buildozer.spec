[app]

# Application identity
title = YouTube Downloader
package.name = youtubedownloader
package.domain = org.example

# Project source
source.dir = .
source.include_exts = py,png,jpg,kv,atlas,ttf,otf
version = 1.2.0

# Dependencies. FFmpeg is the python-for-android native recipe (not a pip package).
# QuickJS-NG is cross-compiled by build_android.sh and packaged as libqjsbin.so.
requirements = python3,kivy==2.3.1,yt-dlp==2026.12.06,yt-dlp-ejs==0.9.0,certifi,arabic-reshaper,python-bidi,ffmpeg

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
