import contextlib
import io
import os
import random
import re
import shutil
import stat
import subprocess
import sys
import threading
import time
from pathlib import Path
from tkinter import BOTH, LEFT, RIGHT, WORD, StringVar, Text, Tk, Toplevel, filedialog, messagebox, ttk


APP_TITLE = "随机宅舞音频生成器"
SONG_DIR = Path.cwd() / "songs"
COUNTDOWN_FILE = Path.cwd() / "倒计时.mp3"
ERROR_LOG = Path.cwd() / "error_log.txt"


def app_data_dir() -> Path:
    """Return a per-user directory that remains writable for packaged apps."""
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "RPD Audio Generator"
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
        return base / "RPD Audio Generator"
    return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / "rpd-audio-generator"


COOKIES_FILE = app_data_dir() / "cookies.txt"
BROWSER_COOKIE_SOURCES = ("edge", "chrome", "firefox")


def install_cookies_file(source: Path, destination: Path) -> None:
    """Copy exported cookies into app-owned, user-writable storage."""
    if source.stat().st_size == 0:
        raise ValueError("选择的 cookies.txt 是空文件，请从浏览器插件重新导出。")

    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary_file = destination.with_suffix(".tmp")
    try:
        shutil.copyfile(source, temporary_file)
        temporary_file.chmod(stat.S_IRUSR | stat.S_IWUSR)
        temporary_file.replace(destination)
    except Exception:
        with contextlib.suppress(OSError):
            temporary_file.unlink(missing_ok=True)
        raise


def parse_mmss_range(value: str) -> tuple[str, str]:
    text = value.strip().replace(" ", "")
    if "-" not in text:
        raise ValueError("时间戳格式应为 mmss-mmss，例如 0130-0205；长音频也可以写 12345-12530")

    start, end = text.split("-", 1)
    if parse_mmss_seconds(end) <= parse_mmss_seconds(start):
        raise ValueError("结束时间必须晚于开始时间")
    return parse_mmss(start), parse_mmss(end)


def parse_mmss_seconds(value: str) -> int:
    if ":" in value:
        minutes_text, seconds_text = value.split(":", 1)
    else:
        if not value.isdigit() or len(value) < 3:
            raise ValueError("时间戳应为 mmss，例如 0130；长音频可写 12345，或写成 123:45")
        minutes_text = value[:-2]
        seconds_text = value[-2:]

    if not minutes_text.isdigit() or not seconds_text.isdigit():
        raise ValueError("时间戳只能包含数字，或使用 123:45 这种格式")

    minutes = int(minutes_text)
    seconds = int(seconds_text)
    if seconds >= 60:
        raise ValueError("秒数部分必须小于 60。比如 90 秒请写 0130 或 1:30，不要写 0090")

    return minutes * 60 + seconds


def parse_mmss(value: str) -> str:
    total_seconds = parse_mmss_seconds(value)
    minutes, seconds = divmod(total_seconds, 60)
    return f"00:{minutes:02d}:{seconds:02d}"


def safe_song_name(name: str) -> str:
    cleaned = "".join(ch for ch in name.strip() if ch not in r'\/:*?"<>|')
    cleaned = cleaned.strip(". ")
    if not cleaned:
        raise ValueError("请输入歌曲名字")
    return cleaned


def extract_video_url(value: str) -> str:
    text = value.strip()
    if not text:
        raise ValueError("请输入视频链接")

    match = re.search(
        r"(https?://[^\s'\"<>]+|(?:www\.)?(?:bilibili\.com|b23\.tv|youtube\.com|youtu\.be)/[^\s'\"<>]+)",
        text,
        re.IGNORECASE,
    )
    url = match.group(0) if match else text
    url = url.rstrip("，。！？；、,.;!?)]】》")

    if url.startswith("www."):
        url = f"https://{url}"

    return url


def write_error_log(context: str, detail: str) -> Path:
    with ERROR_LOG.open("a", encoding="utf-8") as handle:
        handle.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {context}\n")
        handle.write(detail)
        handle.write("\n\n")
    return ERROR_LOG


def is_bilibili_url(url: str) -> bool:
    lower_url = url.lower()
    return "bilibili.com" in lower_url or "b23.tv" in lower_url


def find_ffmpeg() -> str:
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        bundled_root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
        suffix = ".exe" if os.name == "nt" else ""
        candidates = [
            bundled_root / f"ffmpeg{suffix}",
            bundled_root / "bin" / f"ffmpeg{suffix}",
            Path.cwd() / "bin" / f"ffmpeg{suffix}",
        ]
        for candidate in candidates:
            if candidate.exists():
                return str(candidate)

        found = shutil.which("ffmpeg")
        if found:
            return found

    raise RuntimeError("没有找到 ffmpeg。打包版本应该会自动内置 ffmpeg，请重新打包。")


def run_ytdlp(args: list[str]) -> None:
    try:
        import yt_dlp
    except Exception as exc:
        raise RuntimeError("没有找到 yt-dlp。打包版本应该会自动内置 yt-dlp，请重新打包。") from exc

    stdout = io.StringIO()
    stderr = io.StringIO()
    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        try:
            yt_dlp.main(args)
        except SystemExit as exc:
            code = exc.code if isinstance(exc.code, int) else 1
            if code not in (0, None):
                detail = stderr.getvalue().strip() or stdout.getvalue().strip() or str(exc)
                raise RuntimeError(detail)


def explain_download_error(detail: str) -> str:
    if "HTTP Error 412" in detail and ("BiliBili" in detail or "bilibili" in detail.lower()):
        return (
            f"{detail}\n\n"
            "说明：Bilibili 拒绝了这次请求，通常是 B站风控/反爬或需要登录导致的，不是时间戳格式问题。\n"
            "程序已经自动尝试浏览器登录 cookies，但你的浏览器 cookies 可能被锁定或加密了。\n"
            "解决办法：用浏览器插件导出 B站 cookies.txt，然后回到软件首页点击“选择 B站 cookies.txt”，选中该文件后重试。"
        )
    return detail


def build_ytdlp_args(
    url: str,
    start: str,
    end: str,
    temp_template: str,
    ffmpeg: Path,
    cookie_source: tuple[str, str] | None = None,
) -> list[str]:
    args = [
        "--force-overwrites",
        "--extract-audio",
        "--audio-format",
        "mp3",
        "--ffmpeg-location",
        str(ffmpeg),
        "--download-sections",
        f"*{start}-{end}",
        "--force-keyframes-at-cuts",
        "--no-playlist",
        "--output",
        temp_template,
    ]

    if cookie_source:
        source_type, source_value = cookie_source
        if source_type == "file":
            args.extend(["--cookies", source_value])
        elif source_type == "browser":
            args.extend(["--cookies-from-browser", source_value])

    args.append(url)
    return args


def download_segment(url: str, start: str, end: str, song_name: str) -> Path:
    ffmpeg = Path(find_ffmpeg())

    SONG_DIR.mkdir(exist_ok=True)
    output = SONG_DIR / f"{safe_song_name(song_name)}.mp3"
    temp_template = str(SONG_DIR / f"{safe_song_name(song_name)}.%(ext)s")

    # Public videos normally work without login. Let yt-dlp select the correct
    # current headers for each site, and only fall back to cookies if needed.
    attempts: list[tuple[str, tuple[str, str] | None]] = [("direct request", None)]
    if COOKIES_FILE.exists():
        attempts.append((f"cookies file: {COOKIES_FILE}", ("file", str(COOKIES_FILE))))

    if is_bilibili_url(url):
        for browser in BROWSER_COOKIE_SOURCES:
            attempts.append((f"{browser} browser cookies", ("browser", browser)))

    errors = []
    for label, cookie_source in attempts:
        try:
            run_ytdlp(build_ytdlp_args(url, start, end, temp_template, ffmpeg, cookie_source))
            break
        except Exception as exc:
            errors.append(f"--- {label} ---\n{exc}")
    else:
        raise RuntimeError("\n\n".join(errors))

    if not output.exists():
        candidates = sorted(SONG_DIR.glob(f"{safe_song_name(song_name)}*.mp3"))
        if candidates:
            candidates[0].replace(output)

    if not output.exists():
        raise RuntimeError("下载完成后没有找到生成的 mp3 文件。")

    return output


def prepare_random_playlist() -> list[Path]:
    if not COUNTDOWN_FILE.exists():
        raise FileNotFoundError("当前目录下没有找到 倒计时.mp3")

    songs = sorted(path for path in SONG_DIR.glob("*.mp3") if path.name != COUNTDOWN_FILE.name)
    if not songs:
        raise FileNotFoundError("songs 文件夹里还没有下载好的歌曲片段。")

    random.shuffle(songs)
    return songs


def format_seconds(total_seconds: float) -> str:
    seconds = int(round(total_seconds))
    hours, remainder = divmod(seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    if hours:
        return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
    return f"{minutes:02d}:{seconds:02d}"


def format_playlist_preview(songs: list[Path]) -> str:
    lines = [f"{index}. {song.stem}" for index, song in enumerate(songs, 1)]
    return "\n".join(lines)


class PlaylistPreviewDialog(Toplevel):
    """Scrollable playlist confirmation with buttons that stay on screen."""

    def __init__(self, parent: Tk, songs: list[Path]):
        super().__init__(parent)
        self.result = False
        self.title("确认随机歌单")
        self.geometry("560x520")
        self.minsize(420, 300)
        self.transient(parent)

        container = ttk.Frame(self, padding=12)
        container.pack(fill=BOTH, expand=True)
        container.rowconfigure(1, weight=1)
        container.columnconfigure(0, weight=1)
        ttk.Label(container, text="本次随机歌单如下：").grid(row=0, column=0, sticky="w", pady=(0, 8))

        text_frame = ttk.Frame(container)
        text_frame.grid(row=1, column=0, sticky="nsew")
        text_frame.rowconfigure(0, weight=1)
        text_frame.columnconfigure(0, weight=1)
        preview = Text(text_frame, wrap=WORD, height=20)
        scrollbar = ttk.Scrollbar(text_frame, orient="vertical", command=preview.yview)
        preview.configure(yscrollcommand=scrollbar.set)
        preview.grid(row=0, column=0, sticky="nsew")
        scrollbar.grid(row=0, column=1, sticky="ns")
        preview.insert("1.0", format_playlist_preview(songs))
        preview.configure(state="disabled")

        buttons = ttk.Frame(container)
        buttons.grid(row=2, column=0, sticky="ew", pady=(12, 0))
        ttk.Button(buttons, text="取消", command=self._cancel).pack(side=RIGHT)
        ttk.Button(buttons, text="开始生成", command=self._confirm).pack(side=RIGHT, padx=(0, 8))

        self.protocol("WM_DELETE_WINDOW", self._cancel)
        self.bind("<Escape>", lambda _event: self._cancel())
        self.bind("<Return>", lambda _event: self._confirm())
        self.grab_set()
        self.wait_window()

    def _confirm(self) -> None:
        self.result = True
        self.destroy()

    def _cancel(self) -> None:
        self.destroy()


def quote_concat_path(path: Path) -> str:
    return path.resolve().as_posix().replace("'", r"'\''")


def probe_audio_duration(ffmpeg: str, path: Path) -> float:
    command = [ffmpeg, "-hide_banner", "-i", str(path)]
    result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace")
    detail = f"{result.stderr}\n{result.stdout}"
    match = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", detail)
    if not match:
        raise RuntimeError(f"无法读取音频时长：{path}")

    hours = int(match.group(1))
    minutes = int(match.group(2))
    seconds = float(match.group(3))
    return hours * 3600 + minutes * 60 + seconds


def process_song_for_mix(ffmpeg: str, song: Path, output: Path, duration: float) -> None:
    fade_duration = min(3.0, max(duration, 0.0))
    fade_start = max(duration - fade_duration, 0.0)
    audio_filter = (
        "loudnorm=I=-16:TP=-1.5:LRA=7,"
        f"afade=t=out:st={fade_start:.3f}:d={fade_duration:.3f}"
    )
    command = [
        ffmpeg,
        "-y",
        "-i",
        str(song),
        "-vn",
        "-af",
        audio_filter,
        "-c:a",
        "libmp3lame",
        "-q:a",
        "2",
        str(output),
    ]
    subprocess.run(command, check=True, capture_output=True, text=True, encoding="utf-8", errors="replace")


def write_final_playlist(playlist_path: Path, entries: list[tuple[Path, float]]) -> None:
    with playlist_path.open("w", encoding="utf-8") as handle:
        handle.write("最终歌单\n")
        handle.write(f"生成时间：{time.strftime('%Y-%m-%d %H:%M:%S')}\n\n")
        for index, (song, start_time) in enumerate(entries, 1):
            handle.write(f"{index}. {format_seconds(start_time)}  {song.stem}\n")


def generate_random_rpd(songs: list[Path]) -> tuple[Path, Path]:
    ffmpeg = find_ffmpeg()
    stamp = time.strftime("%Y%m%d_%H%M%S")
    output = Path.cwd() / f"随机宅舞_{stamp}.mp3"
    playlist_path = Path.cwd() / f"随机宅舞_{stamp}_歌单.txt"
    list_file = Path.cwd() / f".concat_{stamp}.txt"
    temp_dir = Path.cwd() / f".rpd_audio_work_{stamp}"

    sequence = []
    playlist_entries: list[tuple[Path, float]] = []

    try:
        temp_dir.mkdir(exist_ok=False)
        countdown_duration = probe_audio_duration(ffmpeg, COUNTDOWN_FILE)
        current_time = 0.0

        for index, song in enumerate(songs, 1):
            duration = probe_audio_duration(ffmpeg, song)
            processed_song = temp_dir / f"{index:03d}_{song.stem}.mp3"
            process_song_for_mix(ffmpeg, song, processed_song, duration)

            sequence.append(COUNTDOWN_FILE)
            sequence.append(processed_song)
            song_start = current_time + countdown_duration
            playlist_entries.append((song, song_start))
            current_time = song_start + duration

        with list_file.open("w", encoding="utf-8") as handle:
            for path in sequence:
                escaped = quote_concat_path(path)
                handle.write(f"file '{escaped}'\n")

        command = [
            ffmpeg,
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(list_file),
            "-c:a",
            "libmp3lame",
            "-q:a",
            "2",
            str(output),
        ]
        subprocess.run(command, check=True, capture_output=True, text=True, encoding="utf-8", errors="replace")
        write_final_playlist(playlist_path, playlist_entries)
    finally:
        with contextlib.suppress(OSError):
            list_file.unlink(missing_ok=True)
        if temp_dir.exists():
            shutil.rmtree(temp_dir, ignore_errors=True)

    return output, playlist_path


class DownloaderWindow(Toplevel):
    def __init__(self, root: Tk, last_platform: StringVar):
        super().__init__(root)
        self.title("录入新片段")
        self.resizable(False, False)
        self.last_platform = last_platform
        self.platform = StringVar(value=last_platform.get() or "youtube")
        self.url = StringVar()
        self.timerange = StringVar()
        self.song_name = StringVar()
        self.status = StringVar(value="填写信息后点击下载。")

        self.columnconfigure(1, weight=1)
        ttk.Label(self, text="平台").grid(row=0, column=0, padx=12, pady=8, sticky="w")
        platform_frame = ttk.Frame(self)
        platform_frame.grid(row=0, column=1, padx=12, pady=8, sticky="ew")
        ttk.Radiobutton(platform_frame, text="YouTube", variable=self.platform, value="youtube").pack(side=LEFT)
        ttk.Radiobutton(platform_frame, text="Bilibili", variable=self.platform, value="bilibili").pack(side=LEFT, padx=(12, 0))

        ttk.Label(self, text="视频链接").grid(row=1, column=0, padx=12, pady=8, sticky="w")
        ttk.Entry(self, width=44, textvariable=self.url).grid(row=1, column=1, padx=12, pady=8, sticky="ew")

        ttk.Label(self, text="时间戳").grid(row=2, column=0, padx=12, pady=8, sticky="w")
        ttk.Entry(self, textvariable=self.timerange).grid(row=2, column=1, padx=12, pady=8, sticky="ew")

        ttk.Label(self, text="歌曲名字").grid(row=3, column=0, padx=12, pady=8, sticky="w")
        ttk.Entry(self, textvariable=self.song_name).grid(row=3, column=1, padx=12, pady=8, sticky="ew")

        ttk.Label(self, textvariable=self.status).grid(row=4, column=0, columnspan=2, padx=12, pady=(8, 0), sticky="w")

        button_frame = ttk.Frame(self)
        button_frame.grid(row=5, column=0, columnspan=2, padx=12, pady=12, sticky="ew")
        self.download_button = ttk.Button(button_frame, text="下载片段", command=self.start_download)
        self.download_button.pack(side=RIGHT)
        ttk.Button(button_frame, text="返回初始页面", command=self.destroy).pack(side=RIGHT, padx=(0, 8))

        self.bind("<Return>", lambda _event: self.start_download())
        self.grab_set()

    def start_download(self) -> None:
        try:
            url = extract_video_url(self.url.get())
            start, end = parse_mmss_range(self.timerange.get())
            song_name = safe_song_name(self.song_name.get())
        except Exception as exc:
            messagebox.showerror("输入有误", str(exc), parent=self)
            return

        self.last_platform.set(self.platform.get())
        self.download_button.configure(state="disabled")
        self.status.set("正在下载，请稍等...")

        thread = threading.Thread(target=self._download_worker, args=(url, start, end, song_name), daemon=True)
        thread.start()

    def _download_worker(self, url: str, start: str, end: str, song_name: str) -> None:
        try:
            output = download_segment(url, start, end, song_name)
        except subprocess.CalledProcessError as exc:
            detail = exc.stderr.strip() or exc.stdout.strip() or str(exc)
            self.after(0, self._download_failed, detail)
        except Exception as exc:
            self.after(0, self._download_failed, str(exc))
        else:
            self.after(0, self._download_done, output)

    def _download_done(self, output: Path) -> None:
        messagebox.showinfo("已下载完毕", f"已保存：{output}", parent=self)
        self.url.set("")
        self.timerange.set("")
        self.song_name.set("")
        self.status.set("可以继续录入下一个片段。")
        self.download_button.configure(state="normal")

    def _download_failed(self, detail: str) -> None:
        detail = explain_download_error(detail)
        log_path = write_error_log("下载失败", detail)
        messagebox.showerror("下载失败", f"{detail}\n\n完整错误已保存到：{log_path}", parent=self)
        self.status.set("下载失败，请检查链接、时间戳或依赖。")
        self.download_button.configure(state="normal")


class App(Tk):
    def __init__(self):
        super().__init__()
        self.title(APP_TITLE)
        self.geometry("420x230")
        self.resizable(False, False)
        self.last_platform = StringVar(value="youtube")
        self.status = StringVar(value=f"歌曲片段会保存在：{SONG_DIR}")

        frame = ttk.Frame(self, padding=20)
        frame.pack(fill=BOTH, expand=True)
        frame.columnconfigure(0, weight=1)

        ttk.Label(frame, text=APP_TITLE, font=("", 16, "bold")).grid(row=0, column=0, pady=(0, 18))
        ttk.Button(frame, text="录入新片段", command=self.open_downloader).grid(row=1, column=0, sticky="ew", pady=6)
        self.generate_button = ttk.Button(frame, text="生成 RPD 音频", command=self.start_generate)
        self.generate_button.grid(row=2, column=0, sticky="ew", pady=6)
        ttk.Button(frame, text="选择 B站 cookies.txt", command=self.choose_cookies).grid(row=3, column=0, sticky="ew", pady=6)
        ttk.Button(frame, text="选择工作目录", command=self.choose_workdir).grid(row=4, column=0, sticky="ew", pady=6)
        ttk.Label(frame, textvariable=self.status, wraplength=360).grid(row=5, column=0, pady=(16, 0), sticky="w")

    def open_downloader(self) -> None:
        DownloaderWindow(self, self.last_platform)

    def choose_workdir(self) -> None:
        directory = filedialog.askdirectory(parent=self)
        if directory:
            import os

            os.chdir(directory)
            global SONG_DIR, COUNTDOWN_FILE, ERROR_LOG
            SONG_DIR = Path.cwd() / "songs"
            COUNTDOWN_FILE = Path.cwd() / "倒计时.mp3"
            ERROR_LOG = Path.cwd() / "error_log.txt"
            self.status.set(f"当前工作目录：{Path.cwd()}")

    def choose_cookies(self) -> None:
        source = filedialog.askopenfilename(
            parent=self,
            title="选择 B站 cookies.txt",
            filetypes=[("Cookies text file", "*.txt"), ("All files", "*.*")],
        )
        if not source:
            return

        source_path = Path(source)
        try:
            install_cookies_file(source_path, COOKIES_FILE)
        except Exception as exc:
            messagebox.showerror(
                "保存 cookies 失败",
                f"无法把 cookies 保存到应用的用户目录：\n{COOKIES_FILE}\n\n{exc}",
                parent=self,
            )
            return

        self.status.set(f"已保存 cookies：{COOKIES_FILE}")

    def start_generate(self) -> None:
        try:
            songs = prepare_random_playlist()
        except Exception as exc:
            self._generate_failed(str(exc))
            return

        dialog = PlaylistPreviewDialog(self, songs)
        if not dialog.result:
            self.status.set("已取消生成，可以重新点击生成随机新的歌单。")
            return

        self.status.set("正在生成，请稍等...")
        self.generate_button.configure(state="disabled")
        thread = threading.Thread(target=self._generate_worker, args=(songs,), daemon=True)
        thread.start()

    def _generate_worker(self, songs: list[Path]) -> None:
        try:
            output, playlist_path = generate_random_rpd(songs)
        except subprocess.CalledProcessError as exc:
            detail = exc.stderr.strip() or exc.stdout.strip() or str(exc)
            self.after(0, self._generate_failed, detail)
        except Exception as exc:
            self.after(0, self._generate_failed, str(exc))
        else:
            self.after(0, self._generate_done, output, playlist_path)

    def _generate_done(self, output: Path, playlist_path: Path) -> None:
        self.generate_button.configure(state="normal")
        self.status.set(f"已生成：{output}")
        messagebox.showinfo("已完毕", f"已生成音频：{output}\n\n最终歌单：{playlist_path}", parent=self)

    def _generate_failed(self, detail: str) -> None:
        log_path = write_error_log("生成失败", detail)
        self.generate_button.configure(state="normal")
        self.status.set("生成失败。")
        messagebox.showerror("生成失败", f"{detail}\n\n完整错误已保存到：{log_path}", parent=self)


if __name__ == "__main__":
    App().mainloop()
