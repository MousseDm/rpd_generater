RPD Audio Generator - macOS Build Guide

The creator does not have a Mac, so the macOS version needs to be built once on your own Mac.
After the build is complete, you can open the app by double-clicking it. You do not need to run commands every time.


1. Requirements

1. A Mac.
2. Python 3.11 or newer.
3. All files in this folder.

The build script creates a .venv_build virtual environment in the current folder. Dependencies are installed only into .venv_build, so your system Python or base environment will not be changed.


2. Install Python

If your Mac does not have Python 3, open:

https://www.python.org/downloads/macos/

Download and install the latest Python 3 release.

After installation, open Terminal and run:

python3 --version

If you see a Python version number, you can continue.


3. Build the Mac Version

1. Open Terminal.
2. Type cd, then drag this folder into the Terminal window and press Enter.
   Example:
   cd /Users/your-name/Downloads/mac_source_release
3. Run:

chmod +x build_mac.sh
./build_mac.sh

The first build will download dependencies and may take a few minutes.


4. Open the App

After the build finishes, check the dist folder.

If it contains:

RPD_Audio_Generator.app

double-click the app.

If it contains:

RPD_Audio_Generator

double-click it, or run this in Terminal:

./dist/RPD_Audio_Generator

If macOS says the app cannot be opened because the developer cannot be verified, right-click the app, choose Open, and confirm.


5. Required Files

Put 倒计时.mp3 in the folder where the app runs.

This source package already includes 倒计时.mp3.


6. Download Song Clips

1. Open the app.
2. Click "录入新片段".
3. Choose YouTube or Bilibili.
4. Paste the video link.
   You can also paste the full text copied from a Bilibili share message.
5. Enter the timestamp range.
   Examples:
   0130-0205
   1:30-2:05
   123:45-130:00
6. Enter the song name.
7. Click the download button.

Downloaded clips are saved automatically in the songs folder.


7. Generate Random Audio

1. After all song clips have been downloaded, return to the home screen.
2. Click "生成 RPD 音频".
3. The app will show a randomly shuffled playlist preview.
4. If the order looks good, click OK to start generation. If not, click Cancel and click "生成 RPD 音频" again to get a new random order.
5. Wait for the completion message.

The final audio will appear in the current folder with a name like:

随机宅舞_20260614_225136.mp3

The app will also create a final playlist file with a name like:

随机宅舞_20260614_225136_歌单.txt

The playlist file shows the start timestamp of each song in the final audio. During generation, the app also applies basic loudness normalization and adds a 3-second fade-out to the end of each song clip.


8. Bilibili Download Failures

If you see errors such as HTTP Error 412, Precondition Failed, login required, or cookies required, Bilibili has rejected anonymous downloading.

Solution:

1. Log in to Bilibili with Chrome or Edge.
2. Install the browser extension "Get cookies.txt LOCALLY".
3. Open https://www.bilibili.com/
4. Use the extension to export cookies.txt.
5. Return to the app home screen.
6. Click "选择 B站 cookies.txt".
7. Select the cookies.txt file you just exported.
8. Try downloading the Bilibili video again.

Do not use someone else's cookies.txt. Cookies are login credentials, so you should only use your own.


9. FAQ

1. The build says python3: command not found
   Install Python 3 first.

2. The build shows a network error
   Check your network connection, or switch to a network that can access Python package downloads.

3. The app says it cannot find 倒计时.mp3
   Put 倒计时.mp3 in the folder where the app runs.

4. The app shows an error
   The app will create error_log.txt in the current folder. Send that file to the creator for troubleshooting.
