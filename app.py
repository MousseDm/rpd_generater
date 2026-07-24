import contextlib
import csv
import os
import queue
import random
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from tkinter import BOTH, LEFT, RIGHT, Canvas, Listbox, StringVar, Tk, Toplevel, filedialog, messagebox, ttk


APP_TITLE = "随机宅舞音频生成器"


def resource_path(filename: str) -> Path:
    bundled_root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return bundled_root / filename


def application_work_dir() -> Path:
    if sys.platform == "darwin" and getattr(sys, "frozen", False):
        return Path.home() / "Documents" / "RPD Audio Generator"
    return Path.cwd()


WORK_DIR = application_work_dir()
SONG_DIR = WORK_DIR / "songs"
_BUNDLED_COUNTDOWN = resource_path("倒计时.mp3")
COUNTDOWN_FILE = _BUNDLED_COUNTDOWN if getattr(sys, "frozen", False) and _BUNDLED_COUNTDOWN.exists() else WORK_DIR / "倒计时.mp3"
ERROR_LOG = WORK_DIR / "error_log.txt"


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
MAX_SIMULTANEOUS_DOWNLOADS = 3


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


def read_csv_text(path: Path) -> str:
    data = path.read_bytes()
    if data.startswith((b"\xff\xfe", b"\xfe\xff")) or b"\x00" in data[:200]:
        encodings = ("utf-16", "utf-8-sig", "gb18030", "cp932")
    else:
        encodings = ("utf-8-sig", "gb18030", "cp932", "utf-16")

    errors = []
    for encoding in encodings:
        try:
            return data.decode(encoding)
        except UnicodeDecodeError as exc:
            errors.append(f"{encoding}: {exc}")
    raise ValueError("无法识别 CSV 编码。\n" + "\n".join(errors))


def read_csv_table(path: Path) -> tuple[list[str], list[tuple[int, list[str]]]]:
    text = read_csv_text(path)
    sample = text[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel

    all_rows = list(csv.reader(text.splitlines(), dialect))
    first_data_index = next((index for index, row in enumerate(all_rows) if any(cell.strip() for cell in row)), None)
    if first_data_index is None:
        raise ValueError("CSV 是空文件。")

    headers = [cell.strip() for cell in all_rows[first_data_index]]
    if not headers or any(not header for header in headers):
        raise ValueError("CSV 第一行表头存在空白列名，请为每一列填写名称。")
    if len({header.casefold() for header in headers}) != len(headers):
        raise ValueError("CSV 第一行存在重复表头，请把每一列改成不同的名称。")

    # Catch the common mistake where a headerless file's first song is consumed
    # as column names.
    header_has_url = any(re.match(r"^https?://", extract_video_url(header), re.IGNORECASE) for header in headers)
    header_has_time = False
    for header in headers:
        try:
            parse_mmss_range(header)
        except Exception:
            continue
        header_has_time = True
        break
    if header_has_url or header_has_time:
        raise ValueError("CSV 第一行看起来是歌曲数据，不是表头。请先增加一行表头，例如：歌名,链接,时间戳")

    data_rows = [
        (row_number, row)
        for row_number, row in enumerate(all_rows[first_data_index + 1:], first_data_index + 2)
        if any(cell.strip() for cell in row)
    ]
    if not data_rows:
        raise ValueError("CSV 只有表头，没有歌曲数据。")
    return headers, data_rows


def parse_mapped_csv_downloads(
    headers: list[str],
    data_rows: list[tuple[int, list[str]]],
    name_header: str,
    url_header: str,
    time_header: str,
) -> list[dict]:
    indexes = {header: index for index, header in enumerate(headers)}
    selected = (name_header, url_header, time_header)
    if any(header not in indexes for header in selected):
        raise ValueError("选择的表头不存在，请重新导入 CSV。")
    if len(set(selected)) != 3:
        raise ValueError("歌名、链接和时间戳必须选择三个不同的列。")

    parsed_rows: list[dict] = []
    seen_names: set[str] = set()
    for row_number, raw_row in data_rows:
        padded = list(raw_row) + [""] * max(0, len(headers) - len(raw_row))
        name_value = padded[indexes[name_header]].strip()
        url_value = padded[indexes[url_header]].strip()
        time_value = padded[indexes[time_header]].strip()
        errors = []

        try:
            song_name = safe_song_name(name_value)
        except Exception as exc:
            song_name = name_value
            errors.append(f"歌名：{exc}")

        try:
            url = extract_video_url(url_value)
            if not re.match(r"^https?://", url, re.IGNORECASE):
                raise ValueError("不是 http/https 链接")
        except Exception as exc:
            url = url_value
            errors.append(f"链接：{exc}")

        try:
            start, end = parse_mmss_range(time_value)
        except Exception as exc:
            start = end = ""
            errors.append(f"时间戳：{exc}")

        song_key = song_name.casefold()
        if song_key and song_key in seen_names:
            errors.append("CSV 内歌曲名字重复")
        elif song_key:
            seen_names.add(song_key)

        parsed_rows.append({
            "row": row_number,
            "name": song_name,
            "url": url,
            "time": time_value,
            "start": start,
            "end": end,
            "error": "；".join(errors),
            "skip": "",
            "raw": " | ".join(raw_row),
        })

    return parsed_rows


def write_error_log(context: str, detail: str) -> Path:
    ERROR_LOG.parent.mkdir(parents=True, exist_ok=True)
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


def find_js_runtime() -> tuple[str, str] | None:
    """Find a JavaScript runtime supported by current yt-dlp releases."""
    bundled_root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    suffix = ".exe" if os.name == "nt" else ""
    runtimes = (
        ("deno", f"deno{suffix}"),
        ("node", f"node{suffix}"),
        ("quickjs", f"qjs{suffix}"),
    )

    for runtime, executable in runtimes:
        bundled = bundled_root / executable
        if bundled.exists():
            return runtime, str(bundled)

        found = shutil.which(executable)
        if found:
            return runtime, found

    return None


class BufferedYTDLPLogger:
    def __init__(self) -> None:
        self.messages: list[str] = []

    def debug(self, message: str) -> None:
        if not message.startswith("[debug] "):
            self.messages.append(message)

    def info(self, message: str) -> None:
        self.messages.append(message)

    def warning(self, message: str) -> None:
        self.messages.append(f"WARNING: {message}")

    def error(self, message: str) -> None:
        self.messages.append(f"ERROR: {message}")

    def detail(self) -> str:
        return "\n".join(message for message in self.messages if message).strip()


def run_ytdlp(args: list[str], progress_callback=None) -> None:
    try:
        import yt_dlp
    except Exception as exc:
        raise RuntimeError("没有找到 yt-dlp。打包版本应该会自动内置 yt-dlp，请重新打包。") from exc

    parsed = yt_dlp.parse_options(args)
    logger = BufferedYTDLPLogger()
    options = dict(parsed.ydl_opts)
    options["logger"] = logger
    options["quiet"] = True
    options["noprogress"] = True

    if progress_callback:
        def progress_hook(data: dict) -> None:
            status = data.get("status")
            if status == "downloading":
                downloaded = data.get("downloaded_bytes") or 0
                total = data.get("total_bytes") or data.get("total_bytes_estimate") or 0
                percent = (downloaded / total * 100.0) if total else None
                progress_callback(percent, "正在下载")
            elif status == "finished":
                progress_callback(100.0, "下载完成，准备裁切")

        options["progress_hooks"] = [progress_hook]

    try:
        with yt_dlp.YoutubeDL(options) as downloader:
            result = downloader.download(parsed.urls)
        if result not in (0, None):
            raise RuntimeError(logger.detail() or f"yt-dlp 退出码：{result}")
    except Exception as exc:
        detail = logger.detail()
        if detail:
            raise RuntimeError(detail) from exc
        raise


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
    temp_template: str,
    cookie_source: tuple[str, str] | None = None,
) -> list[str]:
    args = [
        "--force-overwrites",
        "--format",
        "bestaudio/best",
        "--no-playlist",
        "--output",
        temp_template,
    ]

    js_runtime = find_js_runtime()
    if js_runtime:
        runtime, path = js_runtime
        args.extend(["--js-runtimes", f"{runtime}:{path}"])

    if cookie_source:
        source_type, source_value = cookie_source
        if source_type == "file":
            args.extend(["--cookies", source_value])
        elif source_type == "browser":
            args.extend(["--cookies-from-browser", source_value])

    args.append(url)
    return args


def ffmpeg_timestamp_seconds(value: str) -> int:
    parts = value.split(":")
    if len(parts) != 3 or any(not part.isdigit() for part in parts):
        raise ValueError(f"无效的 ffmpeg 时间戳：{value}")
    hours, minutes, seconds = (int(part) for part in parts)
    return hours * 3600 + minutes * 60 + seconds


def cut_local_audio(ffmpeg: Path, source: Path, output: Path, start: str, end: str) -> None:
    duration = ffmpeg_timestamp_seconds(end) - ffmpeg_timestamp_seconds(start)
    staged_output = source.parent / "clip.mp3"
    command = [
        str(ffmpeg),
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-ss",
        start,
        "-i",
        source.name,
        "-t",
        str(duration),
        "-map",
        "0:a:0",
        "-vn",
        "-c:a",
        "libmp3lame",
        "-q:a",
        "2",
        staged_output.name,
    ]
    result = subprocess.run(
        command,
        cwd=source.parent,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if result.returncode != 0:
        detail = result.stderr.strip() or result.stdout.strip()
        raise RuntimeError(f"ffmpeg 本地裁切失败（退出码 {result.returncode}）：\n{detail}")
    if not staged_output.exists() or staged_output.stat().st_size == 0:
        raise RuntimeError("ffmpeg 没有生成有效的 MP3，请检查时间戳是否超出视频长度。")
    shutil.move(str(staged_output), str(output))


def download_segment(url: str, start: str, end: str, song_name: str, progress_callback=None) -> Path:
    ffmpeg = Path(find_ffmpeg())

    SONG_DIR.mkdir(parents=True, exist_ok=True)
    output = SONG_DIR / f"{safe_song_name(song_name)}.mp3"

    # Public videos normally work without login. Let yt-dlp select the correct
    # current headers for each site, and only fall back to cookies if needed.
    attempts: list[tuple[str, tuple[str, str] | None]] = [("direct request", None)]
    if COOKIES_FILE.exists():
        attempts.append((f"cookies file: {COOKIES_FILE}", ("file", str(COOKIES_FILE))))

    if is_bilibili_url(url):
        for browser in BROWSER_COOKIE_SOURCES:
            attempts.append((f"{browser} browser cookies", ("browser", browser)))

    with tempfile.TemporaryDirectory(prefix="rpd_download_") as temp_dir:
        temp_root = Path(temp_dir)
        temp_template = str(temp_root / "source.%(ext)s")
        errors = []
        source = None
        if progress_callback:
            progress_callback(None, "正在解析视频")

        def report_download_progress(percent: float | None, status: str) -> None:
            if not progress_callback:
                return
            mapped = None if percent is None else min(90.0, percent * 0.9)
            progress_callback(mapped, status)

        for label, cookie_source in attempts:
            try:
                run_ytdlp(
                    build_ytdlp_args(url, temp_template, cookie_source),
                    progress_callback=report_download_progress,
                )
                candidates = [
                    path
                    for path in temp_root.glob("source.*")
                    if path.is_file() and not path.name.endswith((".part", ".ytdl"))
                ]
                if not candidates:
                    raise RuntimeError("yt-dlp 下载完成后没有找到音频源文件。")
                source = max(candidates, key=lambda path: path.stat().st_size)
                break
            except Exception as exc:
                errors.append(f"--- {label} ---\n{exc}")
        else:
            raise RuntimeError("\n\n".join(errors))

        if progress_callback:
            progress_callback(95.0, "正在裁切 MP3")
        cut_local_audio(ffmpeg, source, output, start, end)
        if progress_callback:
            progress_callback(100.0, "已完成")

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
    # A playlist timestamp must never point after the song has already begun.
    # Rounding caused a repeating pattern of late timestamps as MP3 fractional
    # durations accumulated across the playlist.
    seconds = max(0, int(total_seconds))
    hours, remainder = divmod(seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    if hours:
        return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
    return f"{minutes:02d}:{seconds:02d}"


def format_playlist_preview(songs: list[Path]) -> str:
    lines = [f"{index}. {song.stem}" for index, song in enumerate(songs, 1)]
    return "\n".join(lines)


class PlaylistPreviewDialog(Toplevel):
    """Playlist confirmation whose songs can be reordered by dragging."""

    def __init__(self, parent: Tk, songs: list[Path]):
        super().__init__(parent)
        self.result: list[Path] | None = None
        self.songs = list(songs)
        self._drag_index: int | None = None
        self.title("确认随机歌单")
        self.geometry("560x520")
        self.minsize(420, 300)
        self.transient(parent)

        container = ttk.Frame(self, padding=12)
        container.pack(fill=BOTH, expand=True)
        container.rowconfigure(1, weight=1)
        container.columnconfigure(0, weight=1)
        ttk.Label(container, text="拖动歌曲可调整播放顺序：").grid(row=0, column=0, sticky="w", pady=(0, 8))

        list_frame = ttk.Frame(container)
        list_frame.grid(row=1, column=0, sticky="nsew")
        list_frame.rowconfigure(0, weight=1)
        list_frame.columnconfigure(0, weight=1)
        self.playlist = Listbox(list_frame, activestyle="dotbox", exportselection=False, cursor="hand2")
        scrollbar = ttk.Scrollbar(list_frame, orient="vertical", command=self.playlist.yview)
        self.playlist.configure(yscrollcommand=scrollbar.set)
        self.playlist.grid(row=0, column=0, sticky="nsew")
        scrollbar.grid(row=0, column=1, sticky="ns")
        self._refresh_playlist()
        self.playlist.bind("<Button-1>", self._start_drag)
        self.playlist.bind("<B1-Motion>", self._drag_song)
        self.playlist.bind("<ButtonRelease-1>", self._stop_drag)

        reorder_buttons = ttk.Frame(container)
        reorder_buttons.grid(row=2, column=0, sticky="w", pady=(8, 0))
        ttk.Button(reorder_buttons, text="上移", command=lambda: self._move_selected(-1)).pack(side=LEFT)
        ttk.Button(reorder_buttons, text="下移", command=lambda: self._move_selected(1)).pack(side=LEFT, padx=(8, 0))

        buttons = ttk.Frame(container)
        buttons.grid(row=3, column=0, sticky="ew", pady=(12, 0))
        ttk.Button(buttons, text="取消", command=self._cancel).pack(side=RIGHT)
        ttk.Button(buttons, text="开始生成", command=self._confirm).pack(side=RIGHT, padx=(0, 8))

        self.protocol("WM_DELETE_WINDOW", self._cancel)
        self.bind("<Escape>", lambda _event: self._cancel())
        self.bind("<Return>", lambda _event: self._confirm())
        self.grab_set()
        self.wait_window()

    def _refresh_playlist(self, selected_index: int | None = None) -> None:
        top_fraction = self.playlist.yview()[0] if self.playlist.size() else 0.0
        self.playlist.delete(0, "end")
        for index, song in enumerate(self.songs, 1):
            self.playlist.insert("end", f"{index}. {song.stem}")
        self.playlist.yview_moveto(top_fraction)

        if selected_index is not None:
            self.playlist.selection_set(selected_index)
            self.playlist.activate(selected_index)
            self.playlist.see(selected_index)

    def _start_drag(self, event) -> str:
        self._drag_index = self.playlist.nearest(event.y)
        self.playlist.selection_clear(0, "end")
        self.playlist.selection_set(self._drag_index)
        self.playlist.activate(self._drag_index)
        return "break"

    def _drag_song(self, event) -> str:
        if self._drag_index is None:
            return "break"

        if event.y < 0:
            self.playlist.yview_scroll(-1, "units")
        elif event.y >= self.playlist.winfo_height():
            self.playlist.yview_scroll(1, "units")

        new_index = self.playlist.nearest(event.y)
        if new_index != self._drag_index:
            song = self.songs.pop(self._drag_index)
            self.songs.insert(new_index, song)
            self._drag_index = new_index
            self._refresh_playlist(new_index)
        return "break"

    def _stop_drag(self, _event) -> str:
        self._drag_index = None
        return "break"

    def _move_selected(self, offset: int) -> None:
        selection = self.playlist.curselection()
        if not selection:
            return

        old_index = selection[0]
        new_index = old_index + offset
        if not 0 <= new_index < len(self.songs):
            return

        self.songs[old_index], self.songs[new_index] = self.songs[new_index], self.songs[old_index]
        self._refresh_playlist(new_index)

    def _confirm(self) -> None:
        self.result = list(self.songs)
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
        "pcm_s16le",
        "-ar",
        "44100",
        "-ac",
        "2",
        str(output),
    ]
    subprocess.run(command, check=True, capture_output=True, text=True, encoding="utf-8", errors="replace")


def process_countdown_for_mix(ffmpeg: str, output: Path) -> None:
    command = [
        ffmpeg,
        "-y",
        "-i",
        str(COUNTDOWN_FILE),
        "-vn",
        "-c:a",
        "pcm_s16le",
        "-ar",
        "44100",
        "-ac",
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
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    output = WORK_DIR / f"随机宅舞_{stamp}.mp3"
    playlist_path = WORK_DIR / f"随机宅舞_{stamp}_歌单.txt"
    list_file = WORK_DIR / f".concat_{stamp}.txt"
    temp_dir = WORK_DIR / f".rpd_audio_work_{stamp}"

    sequence = []
    playlist_entries: list[tuple[Path, float]] = []

    try:
        temp_dir.mkdir(exist_ok=False)
        processed_countdown = temp_dir / "countdown.wav"
        process_countdown_for_mix(ffmpeg, processed_countdown)
        countdown_duration = probe_audio_duration(ffmpeg, processed_countdown)
        current_time = 0.0

        for index, song in enumerate(songs, 1):
            duration = probe_audio_duration(ffmpeg, song)
            processed_song = temp_dir / f"{index:03d}.wav"
            process_song_for_mix(ffmpeg, song, processed_song, duration)
            processed_duration = probe_audio_duration(ffmpeg, processed_song)

            sequence.append(processed_countdown)
            sequence.append(processed_song)
            song_start = current_time + countdown_duration
            playlist_entries.append((song, song_start))
            current_time = song_start + processed_duration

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
            "-b:a",
            "192k",
            "-id3v2_version",
            "3",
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


class CSVColumnMappingDialog(Toplevel):
    def __init__(self, parent: Toplevel, path: Path, headers: list[str]):
        super().__init__(parent)
        self.result: tuple[str, str, str] | None = None
        self.title(f"选择 CSV 表头 - {path.name}")
        self.resizable(False, False)
        self.transient(parent)
        self.name_header = StringVar()
        self.url_header = StringVar()
        self.time_header = StringVar()

        aliases = {
            "name": {"name", "song", "title", "名字", "名称", "歌名", "歌曲"},
            "url": {"url", "link", "链接", "网址"},
            "time": {"time", "timestamp", "range", "时间", "时间戳", "时间范围"},
        }
        for header in headers:
            normalized = re.sub(r"[\s_-]+", "", header).casefold()
            if normalized in aliases["name"] and not self.name_header.get():
                self.name_header.set(header)
            elif normalized in aliases["url"] and not self.url_header.get():
                self.url_header.set(header)
            elif normalized in aliases["time"] and not self.time_header.get():
                self.time_header.set(header)

        frame = ttk.Frame(self, padding=16)
        frame.pack(fill=BOTH, expand=True)
        ttk.Label(
            frame,
            text="CSV 第一行已作为表头。请选择三列分别代表什么：",
        ).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 12))

        mappings = (
            ("歌曲名字列", self.name_header),
            ("视频链接列", self.url_header),
            ("时间戳列", self.time_header),
        )
        for row_index, (label, variable) in enumerate(mappings, 1):
            ttk.Label(frame, text=label).grid(row=row_index, column=0, padx=(0, 12), pady=6, sticky="w")
            ttk.Combobox(
                frame,
                textvariable=variable,
                values=headers,
                state="readonly",
                width=36,
            ).grid(row=row_index, column=1, pady=6, sticky="ew")

        buttons = ttk.Frame(frame)
        buttons.grid(row=4, column=0, columnspan=2, sticky="ew", pady=(14, 0))
        ttk.Button(buttons, text="取消", command=self.destroy).pack(side=RIGHT)
        ttk.Button(buttons, text="下一步：校验全部数据", command=self._confirm).pack(side=RIGHT, padx=(0, 8))

        self.protocol("WM_DELETE_WINDOW", self.destroy)
        self.grab_set()
        self.wait_window()
        if parent.winfo_exists():
            parent.grab_set()

    def _confirm(self) -> None:
        selected = (self.name_header.get(), self.url_header.get(), self.time_header.get())
        if any(not value for value in selected):
            messagebox.showerror("尚未选择", "请分别选择歌曲名字、视频链接和时间戳对应的表头。", parent=self)
            return
        if len(set(selected)) != 3:
            messagebox.showerror("表头重复", "三项必须选择三个不同的表头。", parent=self)
            return
        self.result = selected
        self.destroy()


class CSVPreviewDialog(Toplevel):
    def __init__(self, parent: Toplevel, path: Path, rows: list[dict]):
        super().__init__(parent)
        self.result: list[dict] | None = None
        self.rows = rows
        self.title(f"CSV 导入预览 - {path.name}")
        self.geometry("920x520")
        self.minsize(720, 360)
        self.transient(parent)

        invalid_count = sum(bool(row["error"]) for row in rows)
        skipped_count = sum(bool(row.get("skip")) and not row["error"] for row in rows)
        valid_count = len(rows) - invalid_count - skipped_count
        container = ttk.Frame(self, padding=12)
        container.pack(fill=BOTH, expand=True)
        container.rowconfigure(1, weight=1)
        container.columnconfigure(0, weight=1)
        summary = f"共 {len(rows)} 行：校验通过 {valid_count} 行"
        if invalid_count:
            summary += f"，有问题 {invalid_count} 行。请修正 CSV 后重新导入；当前不会开始任何下载。"
        elif skipped_count:
            summary += "，其余数据校验通过。"
        else:
            summary += "，所有歌曲均可下载。"
        if skipped_count:
            summary += f" 另有 {skipped_count} 行已存在或正在下载，将自动跳过。"
        ttk.Label(container, text=summary).grid(row=0, column=0, sticky="w", pady=(0, 8))

        columns = ("row", "name", "time", "url", "status")
        self.preview = ttk.Treeview(container, columns=columns, show="headings")
        headings = {
            "row": "行",
            "name": "歌曲名字",
            "time": "时间戳",
            "url": "链接",
            "status": "校验结果",
        }
        widths = {"row": 45, "name": 170, "time": 100, "url": 350, "status": 190}
        for column in columns:
            self.preview.heading(column, text=headings[column])
            self.preview.column(column, width=widths[column], minwidth=40, stretch=column in ("name", "url", "status"))

        scrollbar = ttk.Scrollbar(container, orient="vertical", command=self.preview.yview)
        self.preview.configure(yscrollcommand=scrollbar.set)
        self.preview.grid(row=1, column=0, sticky="nsew")
        scrollbar.grid(row=1, column=1, sticky="ns")
        self._row_by_item: dict[str, dict] = {}
        for row in rows:
            item = self.preview.insert(
                "",
                "end",
                values=(
                    row["row"],
                    row["name"] or "—",
                    row["time"] or "—",
                    row["url"] or "—",
                    row["error"] or row.get("skip") or "可以导入",
                ),
            )
            self._row_by_item[item] = row
        self.preview.bind("<Double-1>", self._show_selected_detail)

        buttons = ttk.Frame(container)
        buttons.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(12, 0))
        ttk.Button(buttons, text="取消", command=self.destroy).pack(side=RIGHT)
        import_button = ttk.Button(
            buttons,
            text=f"全部确认并开始下载（{valid_count}）",
            command=self._confirm,
        )
        import_button.pack(side=RIGHT, padx=(0, 8))
        if not valid_count or invalid_count:
            import_button.configure(state="disabled")

        self.protocol("WM_DELETE_WINDOW", self.destroy)
        self.grab_set()
        self.wait_window()
        if parent.winfo_exists():
            parent.grab_set()

    def _show_selected_detail(self, _event=None) -> None:
        selection = self.preview.selection()
        if not selection:
            return
        row = self._row_by_item[selection[0]]
        detail = row["error"] or row.get("skip") or "这一行校验通过。"
        messagebox.showinfo(
            f"CSV 第 {row['row']} 行",
            f"{detail}\n\n原始内容：\n{row['raw']}",
            parent=self,
        )

    def _confirm(self) -> None:
        self.result = [row for row in self.rows if not row["error"] and not row.get("skip")]
        self.destroy()


class DownloadTaskRow:
    def __init__(self, parent, task_id: int, song_name: str, show_detail) -> None:
        self.frame = ttk.Frame(parent, padding=(6, 6))
        self.frame.grid(row=task_id, column=0, sticky="ew")
        self.frame.columnconfigure(1, weight=1)
        self.status = StringVar(value="等待开始")
        self.detail = ""

        ttk.Label(self.frame, text=song_name, width=20).grid(row=0, column=0, padx=(0, 8), sticky="w")
        self.progress = ttk.Progressbar(self.frame, mode="indeterminate", maximum=100, length=250)
        self.progress.grid(row=0, column=1, sticky="ew")
        ttk.Label(self.frame, textvariable=self.status, width=20).grid(row=0, column=2, padx=8, sticky="w")
        self.detail_button = ttk.Button(
            self.frame,
            text="详情",
            width=6,
            state="disabled",
            command=lambda: show_detail(self),
        )
        self.detail_button.grid(row=0, column=3)

    def update_progress(self, percent: float | None, status: str) -> None:
        self.status.set(status)
        if percent is None:
            self.progress.configure(mode="indeterminate")
            self.progress.start(12)
        else:
            self.progress.stop()
            self.progress.configure(mode="determinate", value=max(0.0, min(percent, 100.0)))

    def complete(self, output: Path) -> None:
        self.progress.stop()
        self.progress.configure(mode="determinate", value=100)
        self.status.set("已完成")
        self.detail = f"已保存到：\n{output}"
        self.detail_button.configure(state="normal")

    def fail(self, detail: str) -> None:
        self.progress.stop()
        self.progress.configure(mode="determinate", value=0)
        self.status.set("下载失败")
        self.detail = detail
        self.detail_button.configure(state="normal")


class DownloaderWindow(Toplevel):
    def __init__(self, root: Tk, last_platform: StringVar, batch_mode: bool = False):
        super().__init__(root)
        self.batch_mode = batch_mode
        self.title("CSV 批量下载" if batch_mode else "录入新片段")
        self.geometry("720x590")
        self.minsize(640, 460)
        self.resizable(True, True)
        self.last_platform = last_platform
        self.platform = StringVar(value=last_platform.get() or "youtube")
        self.url = StringVar()
        self.timerange = StringVar()
        self.song_name = StringVar()
        self.status = StringVar(
            value=(
                "请选择 CSV；校验全部通过后会加入下载队列。"
                if batch_mode
                else "填写信息后添加任务；下载期间可以继续录入下一首。"
            )
        )
        self._events: queue.Queue = queue.Queue()
        self._tasks: dict[int, dict] = {}
        self._active_song_names: set[str] = set()
        self._active_count = 0
        self._next_task_id = 1
        self._download_slots = threading.Semaphore(MAX_SIMULTANEOUS_DOWNLOADS)

        self.columnconfigure(1, weight=1)
        ttk.Label(self, text="平台").grid(row=0, column=0, padx=12, pady=8, sticky="w")
        platform_frame = ttk.Frame(self)
        platform_frame.grid(row=0, column=1, padx=12, pady=8, sticky="ew")
        ttk.Radiobutton(platform_frame, text="YouTube", variable=self.platform, value="youtube").pack(side=LEFT)
        ttk.Radiobutton(platform_frame, text="Bilibili", variable=self.platform, value="bilibili").pack(side=LEFT, padx=(12, 0))

        ttk.Label(self, text="视频链接").grid(row=1, column=0, padx=12, pady=8, sticky="w")
        self.url_entry = ttk.Entry(self, width=44, textvariable=self.url)
        self.url_entry.grid(row=1, column=1, padx=12, pady=8, sticky="ew")

        ttk.Label(self, text="时间戳").grid(row=2, column=0, padx=12, pady=8, sticky="w")
        ttk.Entry(self, textvariable=self.timerange).grid(row=2, column=1, padx=12, pady=8, sticky="ew")

        ttk.Label(self, text="歌曲名字").grid(row=3, column=0, padx=12, pady=8, sticky="w")
        ttk.Entry(self, textvariable=self.song_name).grid(row=3, column=1, padx=12, pady=8, sticky="ew")

        self.status_label = ttk.Label(self, textvariable=self.status)
        self.status_label.grid(row=4, column=0, columnspan=2, padx=12, pady=(8, 0), sticky="w")

        button_frame = ttk.Frame(self)
        button_frame.grid(row=5, column=0, columnspan=2, padx=12, pady=12, sticky="ew")
        if batch_mode:
            ttk.Button(button_frame, text="选择 CSV", command=self.import_csv).pack(side=RIGHT)
            ttk.Button(button_frame, text="保存 CSV 模板", command=self.save_csv_template).pack(side=RIGHT, padx=(0, 8))
        else:
            self.download_button = ttk.Button(button_frame, text="添加下载任务", command=self.start_download)
            self.download_button.pack(side=RIGHT)
        ttk.Button(button_frame, text="返回初始页面", command=self._close).pack(side=RIGHT, padx=(0, 8))

        if batch_mode:
            for row_number in range(5):
                for widget in self.grid_slaves(row=row_number):
                    widget.grid_remove()
            ttk.Label(
                self,
                text="第一行必须是表头。选择 CSV 后，再指定歌名、链接和时间戳对应的列。",
            ).grid(row=0, column=0, columnspan=2, padx=12, pady=(12, 4), sticky="w")
            self.status_label.grid(row=1, column=0, columnspan=2, padx=12, pady=4, sticky="w")
            button_frame.grid(row=2, column=0, columnspan=2, padx=12, pady=8, sticky="ew")
            queue_row = 3
        else:
            queue_row = 6

        queue_box = ttk.LabelFrame(self, text="下载任务", padding=6)
        queue_box.grid(row=queue_row, column=0, columnspan=2, padx=12, pady=(0, 12), sticky="nsew")
        self.rowconfigure(queue_row, weight=1)
        queue_box.rowconfigure(0, weight=1)
        queue_box.columnconfigure(0, weight=1)
        self.task_canvas = Canvas(queue_box, highlightthickness=0, height=230)
        task_scrollbar = ttk.Scrollbar(queue_box, orient="vertical", command=self.task_canvas.yview)
        self.task_canvas.configure(yscrollcommand=task_scrollbar.set)
        self.task_canvas.grid(row=0, column=0, sticky="nsew")
        task_scrollbar.grid(row=0, column=1, sticky="ns")
        self.task_list = ttk.Frame(self.task_canvas)
        self.task_list.columnconfigure(0, weight=1)
        self._task_window = self.task_canvas.create_window((0, 0), window=self.task_list, anchor="nw")
        self.task_list.bind(
            "<Configure>",
            lambda _event: self.task_canvas.configure(scrollregion=self.task_canvas.bbox("all")),
        )
        self.task_canvas.bind(
            "<Configure>",
            lambda event: self.task_canvas.itemconfigure(self._task_window, width=event.width),
        )

        if not batch_mode:
            self.bind("<Return>", lambda _event: self.start_download())
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.grab_set()
        if not batch_mode:
            self.url_entry.focus_set()
        self.after(100, self._drain_events)

    def start_download(self) -> None:
        try:
            url = extract_video_url(self.url.get())
            start, end = parse_mmss_range(self.timerange.get())
            song_name = safe_song_name(self.song_name.get())
        except Exception as exc:
            messagebox.showerror("输入有误", str(exc), parent=self)
            return

        song_key = song_name.casefold()
        if song_key in self._active_song_names:
            messagebox.showerror("任务重复", f"“{song_name}”正在下载，请使用不同的歌曲名字。", parent=self)
            return

        self.last_platform.set(self.platform.get())
        self._enqueue_task(url, start, end, song_name)

        self.url.set("")
        self.timerange.set("")
        self.song_name.set("")
        self.url_entry.focus_set()

    def import_csv(self) -> None:
        source = filedialog.askopenfilename(
            parent=self,
            title="选择批量下载 CSV",
            filetypes=[("CSV files", "*.csv"), ("All files", "*.*")],
        )
        if not source:
            return

        try:
            source_path = Path(source)
            headers, data_rows = read_csv_table(source_path)
        except Exception as exc:
            messagebox.showerror("CSV 读取失败", str(exc), parent=self)
            return

        mapping_dialog = CSVColumnMappingDialog(self, source_path, headers)
        if mapping_dialog.result is None:
            return

        try:
            rows = parse_mapped_csv_downloads(headers, data_rows, *mapping_dialog.result)
        except Exception as exc:
            messagebox.showerror("CSV 映射失败", str(exc), parent=self)
            return

        for row in rows:
            if not row["error"] and row["name"].casefold() in self._active_song_names:
                row["skip"] = "同名歌曲正在下载，已跳过"
            output = SONG_DIR / f"{row['name']}.mp3" if row["name"] else None
            if not row["error"] and output and output.exists():
                row["skip"] = "目标 MP3 已存在，已跳过"

        dialog = CSVPreviewDialog(self, source_path, rows)
        if dialog.result is None:
            return

        imported = 0
        for row in dialog.result:
            if self._enqueue_task(row["url"], row["start"], row["end"], row["name"]):
                imported += 1
        self.status.set(
            f"已加入 {imported} 个 CSV 任务；最多同时下载 {MAX_SIMULTANEOUS_DOWNLOADS} 首，其余自动排队。"
        )

    def save_csv_template(self) -> None:
        destination = filedialog.asksaveasfilename(
            parent=self,
            title="保存 CSV 模板",
            defaultextension=".csv",
            initialfile="RPD批量下载模板.csv",
            filetypes=[("CSV files", "*.csv")],
        )
        if not destination:
            return
        try:
            with Path(destination).open("w", encoding="utf-8-sig", newline="") as handle:
                writer = csv.writer(handle)
                writer.writerow(["歌名", "链接", "时间戳"])
                writer.writerow(["示例歌曲", "https://www.youtube.com/watch?v=视频ID", "0130-0205"])
        except Exception as exc:
            messagebox.showerror("模板保存失败", str(exc), parent=self)
            return
        messagebox.showinfo("模板已保存", destination, parent=self)

    def _enqueue_task(self, url: str, start: str, end: str, song_name: str) -> bool:
        song_key = song_name.casefold()
        if song_key in self._active_song_names:
            return False

        task_id = self._next_task_id
        self._next_task_id += 1
        row = DownloadTaskRow(self.task_list, task_id, song_name, self._show_task_detail)
        row.update_progress(None, "正在排队")
        self._tasks[task_id] = {"row": row, "song_key": song_key}
        self._active_song_names.add(song_key)
        self._active_count += 1
        self._update_summary()

        thread = threading.Thread(
            target=self._download_worker,
            args=(task_id, url, start, end, song_name),
            daemon=True,
        )
        thread.start()
        return True

    def _download_worker(self, task_id: int, url: str, start: str, end: str, song_name: str) -> None:
        def report_progress(percent: float | None, status: str) -> None:
            self._events.put(("progress", task_id, percent, status))

        with self._download_slots:
            try:
                output = download_segment(url, start, end, song_name, progress_callback=report_progress)
            except subprocess.CalledProcessError as exc:
                detail = exc.stderr.strip() or exc.stdout.strip() or str(exc)
                self._events.put(("failed", task_id, detail))
            except Exception as exc:
                self._events.put(("failed", task_id, str(exc)))
            else:
                self._events.put(("done", task_id, output))

    def _drain_events(self) -> None:
        try:
            while True:
                event = self._events.get_nowait()
                event_type, task_id, *values = event
                task = self._tasks.get(task_id)
                if not task:
                    continue
                row: DownloadTaskRow = task["row"]

                if event_type == "progress":
                    row.update_progress(values[0], values[1])
                elif event_type == "done":
                    row.complete(values[0])
                    self._finish_task(task)
                elif event_type == "failed":
                    detail = explain_download_error(values[0])
                    log_path = write_error_log("下载失败", detail)
                    row.fail(f"{detail}\n\n完整错误已保存到：{log_path}")
                    self._finish_task(task)
        except queue.Empty:
            pass

        if self.winfo_exists():
            self.after(100, self._drain_events)

    def _finish_task(self, task: dict) -> None:
        self._active_song_names.discard(task["song_key"])
        self._active_count = max(0, self._active_count - 1)
        self._update_summary()

    def _update_summary(self) -> None:
        if self._active_count:
            self.status.set(f"后台正在下载 {self._active_count} 首；可以继续添加任务。")
        else:
            self.status.set("所有下载任务都已结束，可以继续添加或返回。")

    def _show_task_detail(self, row: DownloadTaskRow) -> None:
        messagebox.showinfo("任务详情", row.detail, parent=self)

    def _close(self) -> None:
        if self._active_count:
            messagebox.showinfo("仍在下载", "请等待所有后台下载任务结束后再返回。", parent=self)
            return
        self.destroy()


class App(Tk):
    def __init__(self):
        super().__init__()
        self.title(APP_TITLE)
        self.geometry("420x290")
        self.resizable(False, False)
        self.last_platform = StringVar(value="youtube")
        self.status = StringVar(value=f"歌曲片段会保存在：{SONG_DIR}")

        frame = ttk.Frame(self, padding=20)
        frame.pack(fill=BOTH, expand=True)
        frame.columnconfigure(0, weight=1)

        ttk.Label(frame, text=APP_TITLE, font=("", 16, "bold")).grid(row=0, column=0, pady=(0, 18))
        ttk.Button(frame, text="录入新片段", command=self.open_downloader).grid(row=1, column=0, sticky="ew", pady=6)
        ttk.Button(frame, text="从 CSV 批量下载", command=self.open_csv_downloader).grid(row=2, column=0, sticky="ew", pady=6)
        self.generate_button = ttk.Button(frame, text="生成 RPD 音频", command=self.start_generate)
        self.generate_button.grid(row=3, column=0, sticky="ew", pady=6)
        ttk.Button(frame, text="选择 B站 cookies.txt", command=self.choose_cookies).grid(row=4, column=0, sticky="ew", pady=6)
        ttk.Button(frame, text="选择工作目录", command=self.choose_workdir).grid(row=5, column=0, sticky="ew", pady=6)
        ttk.Label(frame, textvariable=self.status, wraplength=360).grid(row=6, column=0, pady=(16, 0), sticky="w")

    def open_downloader(self) -> None:
        DownloaderWindow(self, self.last_platform)

    def open_csv_downloader(self) -> None:
        window = DownloaderWindow(self, self.last_platform, batch_mode=True)
        window.after(100, window.import_csv)

    def choose_workdir(self) -> None:
        directory = filedialog.askdirectory(parent=self)
        if directory:
            import os

            os.chdir(directory)
            global WORK_DIR, SONG_DIR, COUNTDOWN_FILE, ERROR_LOG
            WORK_DIR = Path.cwd()
            SONG_DIR = WORK_DIR / "songs"
            COUNTDOWN_FILE = (
                _BUNDLED_COUNTDOWN
                if getattr(sys, "frozen", False) and _BUNDLED_COUNTDOWN.exists()
                else WORK_DIR / "倒计时.mp3"
            )
            ERROR_LOG = WORK_DIR / "error_log.txt"
            self.status.set(f"当前工作目录：{WORK_DIR}")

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
        if dialog.result is None:
            self.status.set("已取消生成，可以重新点击生成随机新的歌单。")
            return
        songs = dialog.result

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
