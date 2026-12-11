#!/usr/bin/env bash
set -euo pipefail

# Build the Android APK with yt-dlp, yt-dlp-ejs, FFmpeg and QuickJS-NG.
# The first Buildozer pass installs the Android SDK/NDK and compiles p4a's
# FFmpeg recipe. QuickJS is then cross-compiled for arm64 and added to p4a's
# native-library collection; the second pass packages it in the final APK.

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"
ARCH="arm64-v8a"
ANDROID_API="${ANDROID_API:-24}"
QJS_TAG="v0.17.0"
STORAGE="$ROOT/.buildozer/android/platform/build-$ARCH"
NATIVE_WORK="$ROOT/.buildozer/native-tools"
VENDOR="$ROOT/vendor/android"

say() { printf '\n\033[1;31m==> %s\033[0m\n' "$*"; }
fail() { echo "ERROR: $*" >&2; exit 1; }

command -v buildozer >/dev/null 2>&1 || fail "Buildozer پیدا نشد. محیط مجازی را فعال و Buildozer 1.6.0 را نصب کن."
command -v git >/dev/null 2>&1 || fail "Git نصب نیست. روی مک اجرا کن: brew install git"
command -v cmake >/dev/null 2>&1 || fail "CMake نصب نیست. روی مک اجرا کن: brew install cmake"

REQUIREMENTS_LINE="$(grep -E '^[[:space:]]*requirements[[:space:]]*=' "$ROOT/buildozer.spec" | tail -n 1 || true)"
[[ "$REQUIREMENTS_LINE" == *"ffmpeg"* ]] || fail "Recipe مربوط به ffmpeg در buildozer.spec فعال نیست."
[[ "$REQUIREMENTS_LINE" == *"av_codecs"* ]] || fail "برای خروجی MP3 باید av_codecs به requirements در buildozer.spec اضافه شود."

if [[ "$(uname -s)" != "Darwin" ]]; then
  fail "این اسکریپت برای macOS نوشته شده است."
fi

# Match the working project setup: use Java 17 only in this shell.
if /usr/libexec/java_home -v 17 >/dev/null 2>&1; then
  export JAVA_HOME="$(/usr/libexec/java_home -v 17)"
  export PATH="$JAVA_HOME/bin:$PATH"
else
  fail "Java 17 پیدا نشد. نصب OpenJDK 17 لازم است."
fi

# python-for-android's FFmpeg recipe may reuse an old libavcodec.so without
# checking whether optional encoders changed. The 1.2.5 build could therefore
# keep an FFmpeg binary that was compiled before av_codecs/libshine was enabled.
FFMPEG_RECIPE_CACHE="$STORAGE/build/other_builds/ffmpeg-sdl2"

has_libshine_encoder_config() {
  [[ -d "$FFMPEG_RECIPE_CACHE" ]] || return 1
  grep -RqsE '^#define[[:space:]]+CONFIG_LIBSHINE_ENCODER[[:space:]]+1([[:space:]]|$)' \
    "$FFMPEG_RECIPE_CACHE" --include='config.h' --include='config_components.h' 2>/dev/null
}

if ! has_libshine_encoder_config; then
  if [[ -d "$FFMPEG_RECIPE_CACHE" || -d "$STORAGE/dists" ]]; then
    say "کش FFmpeg فاقد کُدگذار MP3 است؛ پاک‌سازی Recipeهای مرتبط برای ساخت مجدد"
    rm -rf \
      "$FFMPEG_RECIPE_CACHE" \
      "$STORAGE/build/other_builds/libshine" \
      "$STORAGE/build/other_builds/libx264" \
      "$STORAGE/build/other_builds/libvpx" \
      "$STORAGE/dists" \
      "$STORAGE/build/libs_collections"
  else
    say "ساخت تازه است؛ FFmpeg و وابستگی‌های کُدک از ابتدا ساخته می‌شوند"
  fi
else
  say "کش FFmpeg شامل کُدگذار libshine است؛ از آن استفاده می‌شود"
  # Recreate the app distribution so the current requirements are packaged.
  rm -rf "$STORAGE/dists" "$STORAGE/build/libs_collections"
fi

say "مرحله ۱ از ۴: ساخت اولیه با Buildozer و آماده‌سازی SDK/NDK و FFmpeg"
buildozer -v android debug

has_libshine_encoder_config \
  || fail "FFmpeg بدون کُدگذار libshine ساخته شده است؛ پیکربندی av_codecs تأیید نشد."
say "تأیید شد: پیکربندی FFmpeg شامل کُدگذار libshine است"

say "پیدا کردن Android NDK"
NDK="${ANDROID_NDK_HOME:-${ANDROIDNDK:-}}"
if [[ -z "$NDK" || ! -f "$NDK/build/cmake/android.toolchain.cmake" ]]; then
  TOOLCHAIN_FILE="$(find "$ROOT/.buildozer/android/platform" "$HOME/.buildozer/android/platform" \
    -path '*/build/cmake/android.toolchain.cmake' -type f -print -quit 2>/dev/null || true)"
  [[ -n "$TOOLCHAIN_FILE" ]] || fail "Android NDK پیدا نشد. اجرای مرحله اول Buildozer موفق نبود یا SDK/NDK نصب نشده است."
  NDK="${TOOLCHAIN_FILE%/build/cmake/android.toolchain.cmake}"
fi
TOOLCHAIN_FILE="$NDK/build/cmake/android.toolchain.cmake"
[[ -f "$TOOLCHAIN_FILE" ]] || fail "فایل CMake toolchain در NDK پیدا نشد: $TOOLCHAIN_FILE"

PREBUILT="$(find "$NDK/toolchains/llvm/prebuilt" -mindepth 1 -maxdepth 1 -type d -print -quit 2>/dev/null || true)"
[[ -n "$PREBUILT" ]] || fail "Android NDK host toolchain پیدا نشد."
LLVM_STRIP="$PREBUILT/bin/llvm-strip"
LLVM_READELF="$PREBUILT/bin/llvm-readelf"
[[ -x "$LLVM_STRIP" ]] || fail "llvm-strip در NDK پیدا نشد."
[[ -x "$LLVM_READELF" ]] || fail "llvm-readelf در NDK پیدا نشد."

say "مرحله ۲ از ۴: دریافت و کامپایل QuickJS-NG $QJS_TAG برای Android arm64"
mkdir -p "$NATIVE_WORK" "$VENDOR"
QJS_SRC="$NATIVE_WORK/quickjs-ng"
if [[ ! -d "$QJS_SRC/.git" ]]; then
  rm -rf "$QJS_SRC"
  git clone --depth 1 --branch "$QJS_TAG" https://github.com/quickjs-ng/quickjs.git "$QJS_SRC"
else
  git -C "$QJS_SRC" fetch --depth 1 origin "refs/tags/$QJS_TAG:refs/tags/$QJS_TAG"
  git -C "$QJS_SRC" checkout --detach "$QJS_TAG"
fi

QJS_BUILD="$QJS_SRC/build-android-arm64"
rm -rf "$QJS_BUILD"
cmake -S "$QJS_SRC" -B "$QJS_BUILD" \
  -DCMAKE_TOOLCHAIN_FILE="$TOOLCHAIN_FILE" \
  -DANDROID_ABI="$ARCH" \
  -DANDROID_PLATFORM="android-$ANDROID_API" \
  -DCMAKE_BUILD_TYPE=Release \
  -DBUILD_SHARED_LIBS=OFF
cmake --build "$QJS_BUILD" --target qjs_exe --parallel "$(sysctl -n hw.ncpu)"

QJS_BIN="$(find "$QJS_BUILD" -type f -name qjs -perm -111 -print -quit)"
[[ -n "$QJS_BIN" && -f "$QJS_BIN" ]] || fail "ساخت qjs تمام شد اما فایل اجرایی آن پیدا نشد."
cp "$QJS_BIN" "$VENDOR/qjs"
"$LLVM_STRIP" "$VENDOR/qjs" || true
chmod 755 "$VENDOR/qjs"
QJS_FILE_INFO="$(file "$VENDOR/qjs")"
[[ "$QJS_FILE_INFO" == *"aarch64"* && "$QJS_FILE_INFO" == *"/system/bin/linker64"* ]] \
  || fail "فایل qjs برای Android arm64 معتبر نیست: $QJS_FILE_INFO"

say "مرحله ۳ از ۴: اضافه‌کردن qjs به کتابخانه‌های native که Android اجازه اجرای آن‌ها را می‌دهد"
# python-for-android exposes executable native libraries named
# lib<command>bin.so as commands on PATH. Thus libqjsbin.so becomes `qjs`.
COLLECTION_ROOT="$STORAGE/build/libs_collections"
DIST_ROOT="$STORAGE/dists"
mkdir -p "$COLLECTION_ROOT/youtubedownloader/$ARCH" "$DIST_ROOT/youtubedownloader/libs/$ARCH"

copied=0
for destination in \
  "$COLLECTION_ROOT"/*/"$ARCH" \
  "$DIST_ROOT"/*/libs/"$ARCH"; do
  [[ -d "$destination" ]] || continue
  cp "$VENDOR/qjs" "$destination/libqjsbin.so"
  chmod 755 "$destination/libqjsbin.so"
  copied=$((copied + 1))
done
[[ "$copied" -gt 0 ]] || fail "مسیر native libraryهای python-for-android پیدا نشد."

# Export ffprobe as an optional native command when the build artifact exists.
# The MP3 conversion path uses FFmpeg's libshine encoder directly and does not
# depend on ffprobe; keep this optional export for other diagnostic workflows.
FFPROBE_BIN="$(find "$STORAGE/build/other_builds" -type f -name ffprobe -perm -111 -print -quit 2>/dev/null || true)"
if [[ -n "$FFPROBE_BIN" ]]; then
  for destination in \
    "$COLLECTION_ROOT"/*/"$ARCH" \
    "$DIST_ROOT"/*/libs/"$ARCH"; do
    [[ -d "$destination" ]] || continue
    cp "$FFPROBE_BIN" "$destination/libffprobebin.so"
    chmod 755 "$destination/libffprobebin.so"
  done
fi

say "مرحله ۴ از ۴: ساخت APK نهایی همراه QuickJS و FFmpeg"
buildozer -v android debug

APK="$(ls -t "$ROOT"/bin/*.apk 2>/dev/null | head -n 1 || true)"
[[ -n "$APK" && -f "$APK" ]] || fail "APK نهایی در پوشه bin پیدا نشد."
command -v unzip >/dev/null 2>&1 || fail "unzip نصب نیست؛ برای بررسی APK به آن نیاز داریم."

APK_CONTENTS="$(unzip -Z1 "$APK")"
echo "$APK_CONTENTS" | grep -q "lib/$ARCH/libqjsbin.so" \
  || fail "libqjsbin.so داخل APK نیست؛ بسته‌بندی QuickJS تأیید نشد."
echo "$APK_CONTENTS" | grep -q "lib/$ARCH/libffmpegbin.so" \
  || fail "libffmpegbin.so داخل APK نیست؛ بسته‌بندی FFmpeg تأیید نشد."

say "ساخت و بررسی بسته‌بندی با موفقیت انجام شد"
ls -lh "$APK"
echo "داخل APK هر دو موتور qjs و ffmpeg قرار گرفته‌اند."
echo "نکته: این بررسی بسته‌بندی است؛ تست دانلود واقعی باید روی گوشی انجام شود."
