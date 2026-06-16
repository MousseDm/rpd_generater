# 随机宅舞音频生成器

一个用于录入歌曲片段、随机排序并生成 RPD 音频的桌面小工具。

## 功能

- 从 YouTube / Bilibili 下载指定时间戳的音频片段。
- 生成前随机打乱歌曲顺序，并让用户先确认歌单。
- 生成最终 MP3，同时输出带每首歌开始时间的最终歌单。
- 生成时自动做基础音量均衡，并给每首歌最后 3 秒加渐弱效果。

## 运行和打包

需要 Python 3，并安装依赖：

```bash
pip install -r requirements.txt
```

开发时可直接运行：

```bash
python app.py
```

Windows 打包：

```bat
build_windows.bat
```

macOS 打包请看：

```text
mac_source_release/README_MAC.txt
```

## 普通用户说明

- Windows 用户看 `WINDOWS_USER_README.txt`
- macOS 用户看 `MAC_USER_README.txt`

## 注意

不要上传 `cookies.txt`、`songs/`、生成出来的随机音频、构建缓存或打包产物。仓库里的 `.gitignore` 已经默认排除了这些文件。
