随机宅舞音频生成器 - Windows 使用说明

你只需要双击程序，不需要安装 Python、ffmpeg 或其他代码环境。


一、文件怎么放

请把这两个文件放在同一个文件夹里：

1. RPD_Audio_Generator.exe
2. 倒计时.mp3

如果你收到的 exe 文件名类似 RPD_Audio_Generator_new_18606.exe，也可以直接用。


二、怎么下载歌曲片段

1. 双击打开 exe。
2. 点击“录入新片段”。
3. 选择 YouTube 或 Bilibili。
4. 粘贴视频链接。
   B站分享出来的一整段文字也可以直接粘贴。
5. 输入时间戳。
   例子：
   0130-0205
   1:30-2:05
   123:45-130:00
6. 输入歌曲名字。
7. 点击下载。

下载好的片段会自动保存在 songs 文件夹里。


三、怎么生成随机音频

1. 所有歌曲片段都下载完后，回到首页。
2. 点击“生成 RPD 音频”。
3. 等提示完成。

生成结果会出现在当前文件夹，文件名类似：

随机宅舞_20260614_225136.mp3


四、Bilibili 下载失败怎么办

如果看到 HTTP Error 412、Precondition Failed、需要登录、cookies 之类的报错，说明 B站拒绝了匿名下载。

解决方法：

1. 用 Chrome 或 Edge 登录 Bilibili。
2. 安装浏览器插件：Get cookies.txt LOCALLY。
3. 打开 https://www.bilibili.com/
4. 点击插件，导出 cookies.txt。
5. 回到本软件首页。
6. 点击“选择 B站 cookies.txt”。
7. 选择刚导出的 cookies.txt。
8. 再重新下载 B站视频。

注意：
不要手动复制 cookie 文本。
不要把网页另存为 txt。
需要使用插件导出的 Netscape 格式 cookies.txt。


五、常见问题

1. 没有找到倒计时.mp3
   请把 倒计时.mp3 放到 exe 同一个文件夹里。

2. 下载完成但找不到歌曲
   请看 exe 同级目录下的 songs 文件夹。

3. 生成失败
   请确认 songs 文件夹里至少有一个 mp3，并且 exe 同级目录下有 倒计时.mp3。

4. 软件报错
   当前文件夹里会生成 error_log.txt，把这个文件发给制作者排查。
