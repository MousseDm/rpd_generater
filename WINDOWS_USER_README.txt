RPD Audio Generator - Windows User Guide

You only need to double-click the program. You do not need to install Python, ffmpeg, or any development tools.


1. Required Files

Put these two files in the same folder:

1. RPD_Audio_Generator.exe
2. 倒计时.mp3

If the exe file you received has a name like RPD_Audio_Generator_new_18606.exe, you can use it directly.


2. Download Song Clips

1. Double-click the exe to open the app.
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


3. Generate Random Audio

1. After all song clips have been downloaded, return to the home screen.
2. Click "生成 RPD 音频".
3. The app will show a randomly shuffled playlist preview.
4. Drag any song up or down to change its position. You can also select a song and use the Up or Down button.
5. When the order looks good, click "开始生成". Click Cancel if you want to return without generating.
6. Wait for the completion message.

The final audio will appear in the current folder with a name like:

随机宅舞_20260614_225136.mp3

The app will also create a final playlist file with a name like:

随机宅舞_20260614_225136_歌单.txt

The playlist file shows the start timestamp of each song in the final audio. During generation, the app also applies basic loudness normalization and adds a 3-second fade-out to the end of each song clip.


4. Bilibili Download Failures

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

Important:

Do not manually copy cookie text.
Do not save a web page as a txt file.
You need the Netscape-format cookies.txt exported by the browser extension.


5. FAQ

1. The app says it cannot find 倒计时.mp3
   Put 倒计时.mp3 in the same folder as the exe.

2. The download finished, but I cannot find the song
   Check the songs folder next to the exe.

3. Audio generation failed
   Make sure the songs folder contains at least one mp3 file and that 倒计时.mp3 is in the same folder as the exe.

4. The app shows an error
   The app will create error_log.txt in the current folder. Send that file to the creator for troubleshooting.
