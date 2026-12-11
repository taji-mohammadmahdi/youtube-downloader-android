import os
import re
import shutil
import subprocess
import threading
from urllib.parse import urlparse

import certifi
from yt_dlp import YoutubeDL

from kivy.app import App
from kivy.clock import Clock
from kivy.metrics import dp
from kivy.properties import ListProperty, NumericProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.spinner import Spinner
from kivy.uix.textinput import TextInput
from kivy.uix.widget import Widget
from kivy.graphics import Color, Ellipse, RoundedRectangle, Triangle
from kivy.core.window import Window


# -----------------------------------------------------------------------------
# Visual theme: YouTube-inspired dark charcoal with a red accent.
# -----------------------------------------------------------------------------
BG = (0.055, 0.055, 0.055, 1)
CARD = (0.105, 0.105, 0.105, 1)
CARD_ALT = (0.145, 0.145, 0.145, 1)
RED = (1.0, 0.035, 0.12, 1)
WHITE = (0.96, 0.96, 0.96, 1)
MUTED = (0.66, 0.66, 0.66, 1)
TRACK = (0.25, 0.25, 0.25, 1)

YOUTUBE_HOSTS = {
    "youtube.com",
    "youtu.be",
    "youtube-nocookie.com",
}


def fa(text):
    """Shape Persian text when the optional bidi packages are available."""
    try:
        import arabic_reshaper
        from bidi.algorithm import get_display
        return get_display(arabic_reshaper.reshape(str(text)))
    except Exception:
        return str(text)


def safe_technical_text(value, limit=220):
    """Return readable ASCII diagnostics for the Roboto technical label."""
    text = str(value or "")
    # Remove ANSI escapes and control characters from third-party error output.
    text = re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]", "", text)
    text = text.replace("\r", " ").replace("\n", " ").replace("\t", " ")
    # Keep basic printable ASCII only; Persian explanations are shown separately.
    text = "".join(ch if 32 <= ord(ch) <= 126 else " " for ch in text)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:limit] or "No readable technical details. Check Android logcat."


def find_persian_font():
    """Find an Android Noto Arabic font without bundling a font file."""
    candidates = (
        "/system/fonts/NotoSansArabicUI-Regular.ttf",
        "/system/fonts/NotoSansArabic-Regular.ttf",
        "/system/fonts/NotoNaskhArabicUI-Regular.ttf",
        "/system/fonts/NotoNaskhArabic-Regular.ttf",
        "/system/fonts/DroidNaskh-Regular.ttf",
        "/system/fonts/NotoSansArabicUI-VF.ttf",
        "/system/fonts/NotoSansArabic-VF.ttf",
        "/system/fonts/NotoNaskhArabic-VF.ttf",
    )
    for candidate in candidates:
        if os.path.isfile(candidate):
            return candidate

    try:
        import glob
        matches = sorted(
            glob.glob("/system/fonts/*Arabic*")
            + glob.glob("/system/fonts/*Naskh*")
        )
        for candidate in matches:
            if candidate.lower().endswith((".ttf", ".otf")) and os.path.isfile(candidate):
                return candidate
    except Exception:
        pass
    return "Roboto"


PERSIAN_FONT = find_persian_font()


def human_size(number):
    if number is None or number < 0:
        return "N/A"
    value = float(number)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024 or unit == "TB":
            return f"{value:.1f} {unit}"
        value /= 1024
    return "N/A"


def validate_youtube_url(url):
    """Accept normal YouTube video, Shorts, live, and short URLs only."""
    parsed = urlparse((url or "").strip())
    host = (parsed.hostname or "").lower().rstrip(".")
    allowed = (
        host in YOUTUBE_HOSTS
        or host.endswith(".youtube.com")
        or host.endswith(".youtube-nocookie.com")
    )
    if parsed.scheme not in ("http", "https") or not allowed:
        raise ValueError("لینک باید یک نشانی معتبر از یوتیوب باشد.")
    if not parsed.path or parsed.path == "/":
        raise ValueError("لینک ویدئو معتبر نیست؛ آدرس یک ویدئو را وارد کن.")
    return parsed.geturl()


def _number(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def available_quality_options(info):
    """Build quality choices that can merge adaptive video/audio streams.

    YouTube commonly serves high resolutions as video-only DASH formats plus a
    separate audio stream. The selector intentionally asks yt-dlp for the best
    video at or below the selected height plus the best audio, with a progressive
    single-file fallback. FFmpeg performs the final container merge.
    """
    all_formats = info.get("formats") or []
    heights = set()
    progressive_heights = set()
    has_audio_only = any(
        item.get("acodec") not in (None, "none")
        and item.get("vcodec") in (None, "none")
        for item in all_formats
    )

    for item in all_formats:
        if not item.get("format_id"):
            continue
        if item.get("vcodec") in (None, "none"):
            continue
        if item.get("protocol") in ("mhtml", "images", "http_dash_segments") and not item.get("height"):
            continue
        try:
            height = int(item.get("height") or 0)
        except (TypeError, ValueError):
            continue
        if height > 0:
            heights.add(height)
            if item.get("acodec") not in (None, "none"):
                progressive_heights.add(height)

    # If the extractor did not expose a separate audio-only stream, only show
    # heights for which a progressive (already muxed) fallback actually exists.
    if not has_audio_only and progressive_heights:
        heights = progressive_heights
    elif not has_audio_only and not progressive_heights:
        heights = set()

    options = []
    for height in sorted(heights, reverse=True):
        options.append({
            "height": height,
            "label": f"{height}p  |  video + audio",
            "format_selector": (
                f"bestvideo[height<={height}]+bestaudio/"
                f"best[height<={height}]"
            ),
        })
    return options


def available_audio_quality_options(info):
    """Return MP3 bitrate presets when the extracted formats contain audio."""
    all_formats = info.get("formats") or []
    has_audio = any(
        item.get("acodec") not in (None, "none")
        for item in all_formats
    )
    if not has_audio:
        return []

    # These are target MP3 bitrates. A higher target cannot improve audio
    # quality beyond the bitrate/quality of YouTube's source stream.
    return [
        {
            "kind": "audio",
            "label": f"MP3  |  {bitrate} kbps",
            "format_selector": "bestaudio/best",
            "bitrate": bitrate,
        }
        for bitrate in (128, 192, 320)
    ]


class RoundedPanel(BoxLayout):
    background_color = ListProperty(CARD)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        with self.canvas.before:
            self._color_instruction = Color(*self.background_color)
            self._background = RoundedRectangle(
                pos=self.pos,
                size=self.size,
                radius=[dp(17), dp(17), dp(17), dp(17)],
            )
        self.bind(pos=self._update_canvas, size=self._update_canvas,
                  background_color=self._update_canvas)

    def _update_canvas(self, *_):
        self._color_instruction.rgba = self.background_color
        self._background.pos = self.pos
        self._background.size = self.size


class ProgressMeter(Widget):
    value = NumericProperty(0)
    maximum = NumericProperty(100)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        with self.canvas:
            self._track_color = Color(*TRACK)
            self._track = RoundedRectangle(pos=self.pos, size=self.size,
                                           radius=[dp(6)] * 4)
            self._fill_color = Color(*RED)
            self._fill = RoundedRectangle(pos=self.pos, size=(0, self.height),
                                          radius=[dp(6)] * 4)
        self.bind(pos=self._redraw, size=self._redraw, value=self._redraw,
                  maximum=self._redraw)

    def _redraw(self, *_):
        self._track.pos = self.pos
        self._track.size = self.size
        ratio = 0 if self.maximum <= 0 else max(0, min(1, self.value / self.maximum))
        self._fill.pos = self.pos
        self._fill.size = (self.width * ratio, self.height)


class YouTubeDownloaderApp(App):
    title = "YouTube Downloader"

    def build(self):
        Window.clearcolor = BG
        self.mode = "inspect"
        self.output_mode = "video"
        self.video_info = None
        self.format_map = {}
        self.download_thread = None
        self.current_download_id = None
        self.active_video_url = None
        self.active_extractor_args = None

        root = BoxLayout(
            orientation="vertical",
            padding=[dp(19), dp(22), dp(19), dp(17)],
            spacing=dp(12),
        )
        with root.canvas.before:
            self._root_bg_color = Color(*BG)
            self._root_bg = RoundedRectangle(pos=root.pos, size=root.size, radius=[0])
        self.root_layout = root
        root.bind(pos=self._update_root_bg, size=self._update_root_bg)

        # Brand header.
        header = BoxLayout(orientation="horizontal", spacing=dp(13),
                           size_hint_y=None, height=dp(65))
        # Draw the play symbol as vector geometry. This avoids missing-glyph
        # boxes on Android devices whose default font lacks the ▶ character.
        mark = Widget(size_hint_x=None, width=dp(56))
        with mark.canvas.before:
            Color(*RED)
            mark_circle = Ellipse(pos=mark.pos, size=mark.size)
        with mark.canvas:
            Color(*WHITE)
            mark_triangle = Triangle(points=[0, 0, 0, 0, 0, 0])

        def update_mark(*_):
            mark_circle.pos = mark.pos
            mark_circle.size = mark.size
            cx, cy = mark.center
            mark_triangle.points = [
                cx - dp(6), cy - dp(11),
                cx - dp(6), cy + dp(11),
                cx + dp(11), cy,
            ]

        mark.bind(pos=update_mark, size=update_mark)
        update_mark()
        header.add_widget(mark)

        brand_text = BoxLayout(orientation="vertical", spacing=dp(2))
        brand_text.add_widget(Label(
            text="YouTube Downloader", color=WHITE, bold=True,
            font_size="21sp", halign="left", valign="middle",
        ))
        brand_text.add_widget(Label(
            text=fa("کیفیت دلخواه، دانلود و ترکیب خودکار صدا و تصویر"),
            color=MUTED, font_name=PERSIAN_FONT, font_size="12sp",
            halign="left", valign="middle",
        ))
        header.add_widget(brand_text)
        root.add_widget(header)

        # URL input card.
        input_panel = RoundedPanel(
            orientation="vertical", padding=[dp(14), dp(10), dp(14), dp(12)],
            spacing=dp(7), size_hint_y=None, height=dp(112),
            background_color=CARD,
        )
        input_panel.add_widget(Label(
            text=fa("لینک ویدئوی یوتیوب"), color=WHITE,
            font_name=PERSIAN_FONT, font_size="13sp",
            halign="right", valign="middle", size_hint_y=None, height=dp(23),
        ))
        self.url_input = TextInput(
            hint_text="https://www.youtube.com/watch?v=...",
            multiline=False, write_tab=False, size_hint_y=None,
            height=dp(49), font_size="13sp", font_name="Roboto",
            foreground_color=WHITE, hint_text_color=MUTED,
            cursor_color=RED, padding=[dp(12), dp(13)],
            background_normal="", background_active="",
            background_color=CARD_ALT,
        )
        input_panel.add_widget(self.url_input)
        root.add_widget(input_panel)

        # Output type and quality selectors.
        quality_panel = RoundedPanel(
            orientation="vertical", padding=[dp(14), dp(8), dp(14), dp(10)],
            spacing=dp(4), size_hint_y=None, height=dp(146),
            background_color=CARD,
        )
        quality_panel.add_widget(Label(
            text=fa("نوع خروجی"), color=MUTED,
            font_name=PERSIAN_FONT, font_size="11sp",
            halign="right", valign="middle", size_hint_y=None, height=dp(18),
        ))
        self.output_spinner = Spinner(
            text="Video",
            values=("Video", "MP3 only"),
            size_hint_y=None, height=dp(36), disabled=False,
            font_name="Roboto", font_size="13sp",
            color=WHITE, background_normal="", background_down="",
            background_color=CARD_ALT,
        )
        self.output_spinner.bind(text=self.on_output_mode_change)
        quality_panel.add_widget(self.output_spinner)

        quality_panel.add_widget(Label(
            text=fa("کیفیت دانلود"), color=MUTED,
            font_name=PERSIAN_FONT, font_size="11sp",
            halign="right", valign="middle", size_hint_y=None, height=dp(18),
        ))
        self.quality_spinner = Spinner(
            text=fa("ابتدا لینک را بررسی کن"), values=(),
            size_hint_y=None, height=dp(40), disabled=True,
            font_name=PERSIAN_FONT, font_size="13sp",
            color=WHITE, background_normal="", background_down="",
            background_color=CARD_ALT,
        )
        quality_panel.add_widget(self.quality_spinner)
        root.add_widget(quality_panel)

        self.action_button = Button(
            text=fa("بررسی کیفیت‌ها"), size_hint_y=None, height=dp(53),
            font_name=PERSIAN_FONT, font_size="15sp", bold=True,
            color=WHITE, background_normal="", background_down="",
            background_color=RED,
        )
        self.action_button.bind(on_release=self.on_action)
        root.add_widget(self.action_button)

        # Download progress card.
        progress_panel = RoundedPanel(
            orientation="vertical", padding=[dp(15), dp(12), dp(15), dp(12)],
            spacing=dp(6), size_hint_y=None, height=dp(208),
            background_color=CARD,
        )
        self.status_label = Label(
            text=fa("آماده"), color=WHITE, font_name=PERSIAN_FONT,
            font_size="13sp", halign="center", valign="middle",
            size_hint_y=None, height=dp(34),
        )
        self.status_label.bind(size=lambda instance, value: setattr(instance, "text_size", value))
        progress_panel.add_widget(self.status_label)

        self.progress = ProgressMeter(size_hint_y=None, height=dp(11), value=0)
        progress_panel.add_widget(self.progress)

        # Percentages, units and separators are Latin technical text: use Roboto.
        self.progress_label = Label(
            text="0%  |  0 B / N/A", color=WHITE, font_name="Roboto",
            font_size="12sp",
            halign="center", valign="middle", size_hint_y=None, height=dp(23),
        )
        progress_panel.add_widget(self.progress_label)

        # Localized stage/explanation stays in the Persian font.
        self.detail_label = Label(
            text="", color=MUTED, font_name=PERSIAN_FONT, font_size="10sp",
            halign="center", valign="middle", size_hint_y=None, height=dp(24),
        )
        self.detail_label.bind(size=lambda instance, value: setattr(instance, "text_size", value))
        progress_panel.add_widget(self.detail_label)

        # Raw yt-dlp / FFmpeg / Java diagnostics are ASCII-sanitized and shown
        # separately in Roboto, never passed through Persian reshaping.
        self.technical_label = Label(
            text="", color=MUTED, font_name="Roboto", font_size="9sp",
            halign="left", valign="middle", size_hint_y=None, height=dp(46),
        )
        self.technical_label.bind(size=lambda instance, value: setattr(instance, "text_size", value))
        progress_panel.add_widget(self.technical_label)
        root.add_widget(progress_panel)

        footer = BoxLayout(
            orientation="vertical", spacing=dp(0),
            size_hint_y=None, height=dp(37),
        )
        self.footer_detail_label = Label(
            text=fa("پس از دانلود و ترکیب، ویدئو در پوشهٔ زیر ذخیره می‌شود"),
            color=MUTED, font_name=PERSIAN_FONT, font_size="10sp",
            halign="center", valign="middle",
        )
        footer.add_widget(self.footer_detail_label)
        # Keep the Latin folder path in a Latin-capable font.
        self.footer_path_label = Label(
            text="Movies/YouTube", color=MUTED, font_name="Roboto",
            font_size="9sp", halign="center", valign="middle",
        )
        footer.add_widget(self.footer_path_label)
        root.add_widget(footer)
        return root

    def _update_root_bg(self, *_):
        self._root_bg.pos = self.root_layout.pos
        self._root_bg.size = self.root_layout.size

    def on_output_mode_change(self, _spinner, selected_text):
        self.output_mode = "mp3" if selected_text == "MP3 only" else "video"
        self.format_map = {}
        self.quality_spinner.values = ()
        self.quality_spinner.text = fa("ابتدا لینک را بررسی کن")
        self.quality_spinner.font_name = PERSIAN_FONT
        self.quality_spinner.disabled = True

        if self.output_mode == "mp3":
            self.action_button.text = fa("بررسی کیفیت صوتی")
            self.footer_detail_label.text = fa("فایل صوتی در پوشهٔ موسیقی ذخیره می‌شود")
            self.footer_path_label.text = "Music/YouTube"
        else:
            self.action_button.text = fa("بررسی کیفیت‌ها")
            self.footer_detail_label.text = fa(
                "پس از دانلود و ترکیب، ویدئو در پوشهٔ زیر ذخیره می‌شود"
            )
            self.footer_path_label.text = "Movies/YouTube"

    def on_start(self):
        # Android 9 and earlier require the legacy storage permission for MediaStore.
        try:
            from jnius import autoclass
            sdk = autoclass("android.os.Build$VERSION").SDK_INT
            if sdk < 29:
                from android.permissions import Permission, request_permissions
                request_permissions([Permission.WRITE_EXTERNAL_STORAGE])
        except Exception:
            # Current Android releases use scoped MediaStore access and need no
            # broad storage permission for the app's own published media.
            pass

    def on_action(self, *_):
        if self.mode == "inspect":
            self.inspect_url()
        elif self.mode == "download":
            self.start_download()
        elif self.mode == "done":
            self.reset_app()

    def _set_status(self, message, detail="", diagnostic=""):
        # Persian copy and technical diagnostics use separate fonts and shaping.
        self.status_label.text = fa(message)
        self.detail_label.text = fa(str(detail or ""))
        self.technical_label.text = safe_technical_text(diagnostic) if diagnostic else ""

    @staticmethod
    def _extract_options():
        qjs_path = shutil.which("qjs") or "qjs"
        return {
            "quiet": True,
            "no_warnings": False,
            "noplaylist": True,
            "skip_download": True,
            "cachedir": False,
            "socket_timeout": 45,
            "retries": 5,
            "extractor_retries": 5,
            "fragment_retries": 10,
            "ca_certs": certifi.where(),
            # Let yt-dlp choose the matching headers for each YouTube client.
            # A global custom User-Agent can conflict with client-specific requests.
            # QuickJS-NG is bundled as an Android-native executable by
            # build_android.sh. yt-dlp uses yt-dlp-ejs for YouTube's current
            # JavaScript challenge scripts.
            "js_runtimes": {"quickjs": {"path": qjs_path}},
        }

    def inspect_url(self):
        raw_url = self.url_input.text.strip()
        try:
            video_url = validate_youtube_url(raw_url)
        except Exception as exc:
            self._set_status(str(exc))
            return

        self.active_video_url = video_url
        self.mode = "busy_inspect"
        self.action_button.disabled = True
        self.output_spinner.disabled = True
        self.quality_spinner.disabled = True
        self.progress.value = 0
        self.progress_label.text = "0%  |  0 B / N/A"
        if self.output_mode == "mp3":
            self._set_status("در حال دریافت اطلاعات و کیفیت‌های صوتی...")
        else:
            self._set_status("در حال دریافت اطلاعات و کیفیت‌های ویدئو...")
        threading.Thread(
            target=self._inspect_worker, args=(video_url,), daemon=True
        ).start()

    def _inspect_worker(self, video_url):
        try:
            if not shutil.which("qjs"):
                raise RuntimeError(
                    "موتور JavaScript داخلی (QuickJS) پیدا نشد. "
                    "نسخه را با build_android.sh بساز تا qjs داخل APK قرار بگیرد."
                )
            if not shutil.which("ffmpeg"):
                raise RuntimeError(
                    "FFmpeg داخل برنامه پیدا نشد. نسخه اندرویدی را با وابستگی ffmpeg بساز."
                )

            # Try yt-dlp's automatic client selection first. If YouTube exposes
            # too few formats (often due to evolving PO-token rules), try a few
            # other public clients that can expose different stream endpoints.
            client_attempts = [
                ("automatic", None),
                ("android_vr", {"youtube": {"player_client": ["android_vr"]}}),
                ("web_safari", {"youtube": {"player_client": ["web_safari"]}}),
                ("tv", {"youtube": {"player_client": ["tv"]}}),
            ]
            best_info = None
            best_formats = []
            best_args = None
            best_score = (-1, -1)
            errors = []

            for client_name, extractor_args in client_attempts:
                attempt_options = self._extract_options()
                if extractor_args:
                    attempt_options["extractor_args"] = extractor_args
                try:
                    with YoutubeDL(attempt_options) as ydl:
                        info = ydl.extract_info(video_url, download=False)
                    if not info:
                        raise RuntimeError("اطلاعات ویدئو دریافت نشد.")
                    if info.get("_type") == "playlist":
                        entries = [entry for entry in (info.get("entries") or []) if entry]
                        if not entries:
                            raise RuntimeError("این لینک شامل ویدئوی قابل دریافت نیست.")
                        info = entries[0]

                    if self.output_mode == "mp3":
                        formats = available_audio_quality_options(info)
                        # Audio options are fixed target MP3 bitrates; any audio
                        # stream is sufficient for the selected conversion path.
                        score = (1 if formats else 0, len(formats))
                        ready_enough = bool(formats)
                    else:
                        formats = available_quality_options(info)
                        max_height = max((item["height"] for item in formats), default=0)
                        score = (max_height, len(formats))
                        ready_enough = max_height >= 1080

                    if score > best_score:
                        best_info = info
                        best_formats = formats
                        best_args = extractor_args
                        best_score = score

                    # Stop when a common full-HD result is available for video,
                    # or audio streams are available for an MP3-only request.
                    if ready_enough:
                        break
                except Exception as client_error:
                    errors.append(f"{client_name}: {client_error}")

            if best_info is None or not best_formats:
                details = " | ".join(errors[-3:])
                if self.output_mode == "mp3":
                    reason = "هیچ جریان صوتی قابل دانلودی پیدا نشد. "
                else:
                    reason = "هیچ جریان ویدئویی قابل دانلودی پیدا نشد. "
                raise RuntimeError(
                    reason + "ممکن است ویدئو خصوصی، نیازمند ورود، محدود به منطقه/سن، "
                    "یا دارای DRM باشد. " + details
                )

            Clock.schedule_once(
                lambda dt, i=best_info, f=best_formats, a=best_args:
                self._inspect_success(i, f, a), 0
            )
        except Exception as exc:
            message = f"{type(exc).__name__}: {exc}"
            Clock.schedule_once(
                lambda dt, msg=message: self._inspect_failed(msg), 0
            )

    def _inspect_success(self, info, formats, extractor_args=None):
        self.video_info = info
        self.active_extractor_args = extractor_args
        self.current_download_id = str(info.get("id") or "youtube_video")
        self.format_map = {}
        labels = []
        for item in formats:
            label = item["label"]
            self.format_map[label] = item
            labels.append(label)

        self.quality_spinner.values = tuple(labels)
        self.quality_spinner.font_name = "Roboto"
        self.quality_spinner.text = labels[0]
        self.quality_spinner.disabled = False
        self.output_spinner.disabled = True
        if self.output_mode == "mp3":
            self.action_button.text = fa("استخراج فایل صوتی")
        else:
            self.action_button.text = fa("دانلود با کیفیت انتخابی")
        self.action_button.disabled = False
        self.mode = "download"
        # Do not place arbitrary Latin video titles or technical acronyms in
        # labels rendered with the Persian-only font.
        if self.output_mode == "mp3":
            self._set_status("صدا برای دریافت آماده است", "نرخ بیت دلخواه را انتخاب کن")
        else:
            self._set_status("ویدئو برای دریافت آماده است", f"تعداد کیفیت‌های قابل انتخاب: {len(formats)}")

    def _inspect_failed(self, message):
        self.mode = "inspect"
        self.output_spinner.disabled = False
        self.action_button.text = (
            fa("بررسی کیفیت صوتی") if self.output_mode == "mp3"
            else fa("بررسی کیفیت‌ها")
        )
        self.action_button.disabled = False
        self.quality_spinner.disabled = True
        self._set_status(
            "دریافت اطلاعات ناموفق بود",
            ("مرحله: دریافت اطلاعات و کیفیت صوتی" if self.output_mode == "mp3"
             else "مرحله: دریافت اطلاعات ویدئو"),
            message,
        )

    def start_download(self):
        selected = self.format_map.get(self.quality_spinner.text)
        if not selected:
            self._set_status("ابتدا یک کیفیت را انتخاب کن.")
            return

        self.mode = "busy_download"
        self.action_button.disabled = True
        self.output_spinner.disabled = True
        self.quality_spinner.disabled = True
        self.progress.value = 0
        self.progress_label.text = "0%  |  0 B / N/A"
        if selected.get("kind") == "audio":
            self._set_status("دریافت صدا و آماده‌سازی فایل صوتی...")
        else:
            self._set_status("دانلود ویدئو در حال آماده‌سازی است...")
        self.download_thread = threading.Thread(
            target=self._download_worker, args=(dict(selected),), daemon=True
        )
        self.download_thread.start()

    def _download_worker(self, selected):
        failure_stage = {"value": "بررسی پیش‌نیازها"}
        try:
            ffmpeg_path = shutil.which("ffmpeg")
            qjs_path = shutil.which("qjs")
            if not ffmpeg_path:
                raise RuntimeError("FFmpeg پیدا نشد؛ امکان پردازش رسانه وجود ندارد.")
            if not qjs_path:
                raise RuntimeError("موتور JavaScript داخلی (qjs) پیدا نشد.")

            is_audio = selected.get("kind") == "audio"
            video_id = self.current_download_id or "youtube_video"
            height = selected.get("height") or "source"
            if is_audio:
                bitrate = int(selected["bitrate"])
                output_prefix = f"YouTube_{video_id}_{bitrate}kbps"
            else:
                bitrate = None
                output_prefix = f"YouTube_{video_id}_{height}p"
            out_dir = self.user_data_dir
            os.makedirs(out_dir, exist_ok=True)
            output_template = os.path.join(out_dir, output_prefix + ".%(ext)s")

            progress_parts = {}

            def update_aggregate_progress():
                downloaded_total = sum(part[0] for part in progress_parts.values())
                known_total = sum(part[1] for part in progress_parts.values() if part[1])
                if known_total > 0:
                    percent = max(0, min(97, int(downloaded_total * 97 / known_total)))
                    Clock.schedule_once(
                        lambda dt, p=percent, d=downloaded_total, t=known_total:
                        self._set_progress(p, d, t), 0
                    )
                elif downloaded_total > 0:
                    Clock.schedule_once(
                        lambda dt, d=downloaded_total: self._set_progress_unknown(d), 0
                    )

            def progress_hook(status):
                filename = status.get("filename") or "current-stream"
                if status.get("status") == "downloading":
                    total = status.get("total_bytes") or status.get("total_bytes_estimate")
                    downloaded = status.get("downloaded_bytes") or 0
                    progress_parts[filename] = (downloaded, total or 0)
                    update_aggregate_progress()
                elif status.get("status") == "finished":
                    info = status.get("info_dict") or {}
                    total = (
                        status.get("total_bytes")
                        or info.get("filesize")
                        or info.get("filesize_approx")
                    )
                    downloaded = status.get("downloaded_bytes") or total or progress_parts.get(filename, (0, 0))[0]
                    progress_parts[filename] = (downloaded, total or downloaded)
                    update_aggregate_progress()

            def postprocessor_hook(status):
                if status.get("status") in ("started", "processing"):
                    if is_audio:
                        failure_stage["value"] = "تبدیل صدای ویدئو به فایل صوتی"
                        status_text = "در حال تبدیل صدا به فایل صوتی..."
                    else:
                        failure_stage["value"] = "پردازش و ادغام صدا و تصویر"
                        status_text = "در حال پردازش نهایی و ترکیب صدا و تصویر..."
                    Clock.schedule_once(
                        lambda dt, msg=status_text: self._set_status(msg), 0
                    )
                    Clock.schedule_once(
                        lambda dt: self._set_processing_progress(), 0
                    )

            options = {
                # Prefer adaptive DASH streams for the selected resolution;
                # fall back to a progressive stream if that's all the video has.
                "format": selected["format_selector"],
                "outtmpl": output_template,
                "noplaylist": True,
                "quiet": True,
                "no_warnings": False,
                "cachedir": False,
                "overwrites": True,
                "continuedl": True,
                "retries": 10,
                "fragment_retries": 10,
                "extractor_retries": 5,
                "file_access_retries": 5,
                "concurrent_fragment_downloads": 4,
                "socket_timeout": 45,
                "ca_certs": certifi.where(),
                "js_runtimes": {"quickjs": {"path": qjs_path}},
                "ffmpeg_location": ffmpeg_path,
                "progress_hooks": [progress_hook],
                "postprocessor_hooks": [postprocessor_hook],
            }
            if self.active_extractor_args:
                options["extractor_args"] = self.active_extractor_args
            target_url = self.video_info.get("webpage_url") or self.active_video_url

            def run_download(format_selector):
                current_options = dict(options)
                current_options["format"] = format_selector
                with YoutubeDL(current_options) as ydl:
                    result = ydl.download([target_url])
                if result:
                    raise RuntimeError(f"yt-dlp با کد {result} تمام شد.")

            failure_stage["value"] = (
                "دریافت و آماده‌سازی فایل صوتی از یوتیوب" if is_audio
                else "دانلود و پردازش ویدئو از یوتیوب"
            )
            try:
                run_download(selected["format_selector"])
            except Exception as adaptive_error:
                if is_audio:
                    raise RuntimeError(
                        f"دریافت یا تبدیل صدای ویدئو به MP3 ناموفق بود: {adaptive_error}"
                    ) from adaptive_error
                # A few YouTube videos expose adaptive URLs that later fail on
                # the media server. Retry once with a single-file progressive
                # format, which can still work without a merge operation.
                for name in os.listdir(out_dir):
                    if name.startswith(output_prefix + "."):
                        path = os.path.join(out_dir, name)
                        if os.path.isfile(path):
                            try:
                                os.remove(path)
                            except OSError:
                                pass
                progress_parts.clear()
                failure_stage["value"] = "تلاش جایگزین دانلود و پردازش"
                Clock.schedule_once(
                    lambda dt: self._set_status(
                        "مسیر تطبیقی ناموفق بود؛ در حال امتحان کیفیت یک‌جریانی..."
                    ), 0
                )
                Clock.schedule_once(
                    lambda dt: self._set_progress(0, 0, 0), 0
                )
                try:
                    run_download(f"best[height<={height}]/best")
                except Exception as fallback_error:
                    raise RuntimeError(
                        "دانلود تطبیقی و مسیر جایگزین هر دو ناموفق بودند. "
                        f"Adaptive: {adaptive_error}; Progressive: {fallback_error}"
                    ) from fallback_error

            failure_stage["value"] = "بررسی فایل خروجی نهایی"
            candidates = [
                os.path.join(out_dir, name)
                for name in os.listdir(out_dir)
                if name.startswith(output_prefix + ".")
                and os.path.isfile(os.path.join(out_dir, name))
                and not name.endswith((".part", ".ytdl"))
            ]
            if not candidates:
                if is_audio:
                    reason = "دانلود صدا تمام شد اما فایل MP3 ساخته نشد؛ تبدیل FFmpeg ناموفق بود."
                else:
                    reason = "دانلود تمام شد اما فایل خروجی پیدا نشد؛ احتمالاً ادغام FFmpeg ناموفق بود."
                raise RuntimeError(reason)

            source_path = max(candidates, key=os.path.getmtime)
            if is_audio:
                mp3_path = os.path.join(out_dir, output_prefix + ".mp3")
                if os.path.abspath(source_path) != os.path.abspath(mp3_path):
                    failure_stage["value"] = "بررسی کُدگذار صوتی"
                    encoder_check = subprocess.run(
                        [ffmpeg_path, "-hide_banner", "-encoders"],
                        stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE,
                        text=True,
                        errors="replace",
                        check=False,
                    )
                    encoder_listing = encoder_check.stdout + "\n" + encoder_check.stderr
                    if encoder_check.returncode != 0 or not re.search(r"\blibshine\b", encoder_listing):
                        raise RuntimeError(
                            "کُدگذار libshine در FFmpeg فعال نیست؛ باید av_codecs در buildozer.spec ساخته شود."
                        )

                    failure_stage["value"] = "تبدیل صدای دریافت‌شده به فایل صوتی"
                    Clock.schedule_once(
                        lambda dt: self._set_status("در حال تبدیل صدا به فایل صوتی..."), 0
                    )
                    Clock.schedule_once(
                        lambda dt: self._set_processing_progress(), 0
                    )
                    if os.path.exists(mp3_path):
                        os.remove(mp3_path)
                    conversion = subprocess.run(
                        [
                            ffmpeg_path,
                            "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
                            "-i", source_path,
                            "-map", "0:a:0", "-vn", "-ac", "2", "-ar", "44100",
                            "-c:a", "libshine", "-b:a", f"{bitrate}k",
                            mp3_path,
                        ],
                        stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE,
                        text=True,
                        errors="replace",
                        check=False,
                    )
                    if conversion.returncode != 0:
                        details = safe_technical_text(conversion.stderr or conversion.stdout, 420)
                        raise RuntimeError(
                            f"FFmpeg MP3 conversion failed ({conversion.returncode}): {details}"
                        )
                    if not os.path.isfile(mp3_path) or os.path.getsize(mp3_path) == 0:
                        raise RuntimeError("FFmpeg finished but did not create a valid MP3 file")
                    os.remove(source_path)
                    source_path = mp3_path

                failure_stage["value"] = "ذخیره و انتشار فایل صوتی در کتابخانهٔ موسیقی"
                final_path = self._publish_to_music(source_path, video_id, bitrate)
            else:
                failure_stage["value"] = "ذخیره و انتشار ویدئو در گالری"
                final_path = self._publish_to_gallery(source_path, video_id, height)
            Clock.schedule_once(
                lambda dt, path=final_path, audio=is_audio:
                self._download_success(path, audio), 0
            )
        except Exception as exc:
            detail = f"{type(exc).__name__}: {exc}"
            stage = failure_stage["value"]
            Clock.schedule_once(
                lambda dt, msg=detail, current_stage=stage:
                self._download_failed(current_stage, msg), 0
            )

    def _publish_to_gallery(self, source_path, video_id, height):
        """Copy the downloaded file to Android MediaStore using Java NIO."""
        from jnius import autoclass

        PythonActivity = autoclass("org.kivy.android.PythonActivity")
        ContentValues = autoclass("android.content.ContentValues")
        JavaBoolean = autoclass("java.lang.Boolean")
        MediaStoreVideoMedia = autoclass("android.provider.MediaStore$Video$Media")
        FileInputStream = autoclass("java.io.FileInputStream")
        Channels = autoclass("java.nio.channels.Channels")
        BuildVersion = autoclass("android.os.Build$VERSION")

        activity = PythonActivity.mActivity
        resolver = activity.getContentResolver()
        extension = os.path.splitext(source_path)[1].lower()
        mime_types = {
            ".mp4": "video/mp4",
            ".m4v": "video/mp4",
            ".webm": "video/webm",
            ".mkv": "video/x-matroska",
            ".3gp": "video/3gpp",
        }
        filename = f"YouTube_{video_id}_{height}p{extension or '.mp4'}"

        values = ContentValues()
        values.put("_display_name", filename)
        values.put("mime_type", mime_types.get(extension, "video/mp4"))
        if BuildVersion.SDK_INT >= 29:
            values.put("relative_path", "Movies/YouTube")
            values.put("is_pending", JavaBoolean(True))
        else:
            # Legacy public-storage path for Android 9 and earlier.
            Environment = autoclass("android.os.Environment")
            JavaFile = autoclass("java.io.File")
            movies_dir = Environment.getExternalStoragePublicDirectory(
                Environment.DIRECTORY_MOVIES
            )
            youtube_dir = JavaFile(movies_dir, "YouTube")
            if not youtube_dir.exists() and not youtube_dir.mkdirs():
                raise RuntimeError("Could not create Movies/YouTube folder")
            values.put(
                "_data",
                os.path.join(str(youtube_dir.getAbsolutePath()), filename),
            )

        uri = resolver.insert(MediaStoreVideoMedia.EXTERNAL_CONTENT_URI, values)
        if uri is None:
            raise RuntimeError("MediaStore insert returned null")

        input_stream = None
        output_stream = None
        output_channel = None
        try:
            input_stream = FileInputStream(source_path)
            output_stream = resolver.openOutputStream(uri)
            if output_stream is None:
                raise RuntimeError("ContentResolver returned no output stream")

            input_channel = input_stream.getChannel()
            output_channel = Channels.newChannel(output_stream)
            file_size = input_channel.size()
            position = 0

            while position < file_size:
                chunk_size = min(8 * 1024 * 1024, file_size - position)
                transferred = input_channel.transferTo(
                    position, chunk_size, output_channel
                )
                if transferred <= 0:
                    raise RuntimeError(
                        f"Gallery copy stopped at {position} of {file_size} bytes"
                    )
                position += transferred

            output_stream.flush()
            output_channel.close()
            output_channel = None

            if BuildVersion.SDK_INT >= 29:
                published = ContentValues()
                published.put("is_pending", JavaBoolean(False))
                updated = resolver.update(uri, published, None, None)
                if updated <= 0:
                    raise RuntimeError("MediaStore could not publish the downloaded video")
        except Exception:
            try:
                resolver.delete(uri, None, None)
            except Exception:
                pass
            raise
        finally:
            if output_channel is not None:
                try:
                    output_channel.close()
                except Exception:
                    pass
            if output_stream is not None:
                try:
                    output_stream.close()
                except Exception:
                    pass
            if input_stream is not None:
                input_stream.close()

        os.remove(source_path)
        return f"Gallery: Movies/YouTube/{filename}"

    def _publish_to_music(self, source_path, video_id, bitrate):
        """Copy an MP3 into Android MediaStore under Music/YouTube."""
        from jnius import autoclass

        PythonActivity = autoclass("org.kivy.android.PythonActivity")
        ContentValues = autoclass("android.content.ContentValues")
        JavaBoolean = autoclass("java.lang.Boolean")
        MediaStoreAudioMedia = autoclass("android.provider.MediaStore$Audio$Media")
        FileInputStream = autoclass("java.io.FileInputStream")
        Channels = autoclass("java.nio.channels.Channels")
        BuildVersion = autoclass("android.os.Build$VERSION")

        activity = PythonActivity.mActivity
        resolver = activity.getContentResolver()
        filename = f"YouTube_{video_id}_{bitrate}kbps.mp3"

        values = ContentValues()
        values.put("_display_name", filename)
        values.put("mime_type", "audio/mpeg")
        if BuildVersion.SDK_INT >= 29:
            values.put("relative_path", "Music/YouTube")
            values.put("is_pending", JavaBoolean(True))
        else:
            Environment = autoclass("android.os.Environment")
            JavaFile = autoclass("java.io.File")
            music_dir = Environment.getExternalStoragePublicDirectory(
                Environment.DIRECTORY_MUSIC
            )
            youtube_dir = JavaFile(music_dir, "YouTube")
            if not youtube_dir.exists() and not youtube_dir.mkdirs():
                raise RuntimeError("Could not create Music/YouTube folder")
            values.put(
                "_data",
                os.path.join(str(youtube_dir.getAbsolutePath()), filename),
            )

        uri = resolver.insert(MediaStoreAudioMedia.EXTERNAL_CONTENT_URI, values)
        if uri is None:
            raise RuntimeError("MediaStore audio insert returned null")

        input_stream = None
        output_stream = None
        output_channel = None
        try:
            input_stream = FileInputStream(source_path)
            output_stream = resolver.openOutputStream(uri)
            if output_stream is None:
                raise RuntimeError("ContentResolver returned no audio output stream")

            input_channel = input_stream.getChannel()
            output_channel = Channels.newChannel(output_stream)
            file_size = input_channel.size()
            position = 0

            while position < file_size:
                chunk_size = min(8 * 1024 * 1024, file_size - position)
                transferred = input_channel.transferTo(
                    position, chunk_size, output_channel
                )
                if transferred <= 0:
                    raise RuntimeError(
                        f"Music copy stopped at {position} of {file_size} bytes"
                    )
                position += transferred

            output_stream.flush()
            output_channel.close()
            output_channel = None

            if BuildVersion.SDK_INT >= 29:
                published = ContentValues()
                published.put("is_pending", JavaBoolean(False))
                updated = resolver.update(uri, published, None, None)
                if updated <= 0:
                    raise RuntimeError("MediaStore could not publish the MP3 file")
        except Exception:
            try:
                resolver.delete(uri, None, None)
            except Exception:
                pass
            raise
        finally:
            if output_channel is not None:
                try:
                    output_channel.close()
                except Exception:
                    pass
            if output_stream is not None:
                try:
                    output_stream.close()
                except Exception:
                    pass
            if input_stream is not None:
                input_stream.close()

        os.remove(source_path)
        return f"Music: Music/YouTube/{filename}"

    def _set_progress(self, percent, downloaded, total):
        self.progress.value = percent
        self.progress_label.text = (
            f"{percent}%  |  {human_size(downloaded)} / {human_size(total)}"
        )

    def _set_progress_unknown(self, downloaded):
        self.progress_label.text = f"Downloading: {human_size(downloaded)}"

    def _set_processing_progress(self):
        """Show final media processing without implying a 0-byte download."""
        self.progress.value = 98
        self.progress_label.text = "98%  |  Finalizing media"

    def _download_success(self, path, is_audio=False):
        self.progress.value = 100
        self.progress_label.text = "100%  |  Completed"
        self.mode = "done"
        self.action_button.text = fa("شروع دانلود جدید")
        self.action_button.disabled = False
        self.output_spinner.disabled = True
        self.quality_spinner.disabled = True
        if is_audio:
            self._set_status(
                "دانلود با موفقیت انجام شد",
                "فایل صوتی با موفقیت در پوشهٔ موسیقی ذخیره شد",
            )
        else:
            self._set_status(
                "دانلود با موفقیت انجام شد",
                "ویدئو با موفقیت در گالری ذخیره شد",
            )

    def _download_failed(self, stage, message):
        self.mode = "download"
        self.action_button.text = fa("تلاش دوباره")
        self.action_button.disabled = False
        self.quality_spinner.disabled = False
        self._set_status(
            "دانلود ناموفق بود",
            f"مرحلهٔ ناموفق: {stage}",
            message,
        )

    def reset_app(self):
        self.mode = "inspect"
        self.output_mode = "video"
        self.video_info = None
        self.format_map = {}
        self.current_download_id = None
        self.active_video_url = None
        self.active_extractor_args = None
        self.url_input.text = ""
        self.output_spinner.disabled = False
        self.output_spinner.text = "Video"
        self.quality_spinner.values = ()
        self.quality_spinner.font_name = PERSIAN_FONT
        self.quality_spinner.text = fa("ابتدا لینک را بررسی کن")
        self.quality_spinner.disabled = True
        self.progress.value = 0
        self.progress_label.text = "0%  |  0 B / N/A"
        self.action_button.text = fa("بررسی کیفیت‌ها")
        self.action_button.disabled = False
        self._set_status("آماده")


if __name__ == "__main__":
    YouTubeDownloaderApp().run()
