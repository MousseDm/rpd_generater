# RPD Audio Generator

A small desktop tool for collecting dance-song audio clips, shuffling them into a random order, and generating one final RPD audio file.

## Features

- Download timestamped audio clips from YouTube or Bilibili.
- Shuffle the song order before generation, then let the user drag songs into the desired order before confirming.
- Generate a final MP3 and a final playlist text file with each song's start timestamp.
- Normalize every song clip to a consistent perceived loudness during generation.
- Add a 3-second fade-out at the end of each song clip.
- Show long playlist previews in a scrollable confirmation window.

## Run From Source

Install Python 3, then install the dependencies:

```bash
pip install -r requirements.txt
```

Run the app:

```bash
python app.py
```

## Build

Windows:

```bat
build_windows.bat
```

macOS:

```bash
chmod +x build_mac.sh
./build_mac.sh
```

For more detailed macOS instructions, see:

```text
mac_source_release/README_MAC.txt
```

## User Guides

- Windows users: `WINDOWS_USER_README.txt`
- macOS users: `MAC_USER_README.txt`

## Notes

Do not commit `cookies.txt`, `songs/`, generated random audio files, playlist outputs, build caches, or packaged release files. The repository `.gitignore` excludes these by default.
