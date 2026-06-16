随机宅舞音频生成器 - macOS 自行构建说明

因为制作者没有 Mac 电脑，所以 macOS 版本需要你在自己的 Mac 上构建一次。
构建完成后，以后就可以双击打开，不需要每次都运行命令。


一、你需要准备什么

1. 一台 Mac。
2. Python 3.10 或更新版本。
3. 本文件夹里的全部文件。

本程序会在当前文件夹里自动创建 .venv_build 虚拟环境，依赖只会安装到 .venv_build，不会污染系统 Python 或 base 环境。


二、安装 Python

如果你的 Mac 没有 Python 3，请打开：

https://www.python.org/downloads/macos/

下载安装最新版 Python 3。

安装完成后，打开“终端”，输入：

python3 --version

如果能看到 Python 版本号，就可以继续。


三、构建 Mac 版本

1. 打开“终端”。
2. 输入 cd，然后拖拽本文件夹到终端窗口里，再按回车。
   例子：
   cd /Users/你的名字/Downloads/mac_source_release
3. 运行：

chmod +x build_mac.sh
./build_mac.sh

第一次构建会下载依赖，可能需要几分钟。


四、打开程序

构建完成后，查看 dist 文件夹。

如果里面有：

RPD_Audio_Generator.app

就双击这个 app。

如果里面是：

RPD_Audio_Generator

就双击它，或在终端运行：

./dist/RPD_Audio_Generator

如果 macOS 提示“无法打开，因为无法验证开发者”，请右键点击程序，选择“打开”，再确认打开。


五、文件怎么放

请把 倒计时.mp3 放在程序运行所在的文件夹里。

本源码包里已经附带了 倒计时.mp3。


六、怎么下载歌曲片段

1. 打开程序。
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


七、怎么生成随机音频

1. 所有歌曲片段都下载完后，回到首页。
2. 点击“生成 RPD 音频”。
3. 软件会先随机生成一份歌单预览。
4. 如果顺序没问题，点击 OK 开始生成；如果不满意，点击 Cancel 取消，然后重新点“生成 RPD 音频”获得新的随机顺序。
5. 等提示完成。

生成结果会出现在当前文件夹，文件名类似：

随机宅舞_20260614_225136.mp3

同时会生成最终歌单，文件名类似：

随机宅舞_20260614_225136_歌单.txt

歌单里会标出每首歌在最终音频里的开始时间。生成时软件会自动做基础音量均衡，并给每首歌片段最后 3 秒加渐弱效果。


八、Bilibili 下载失败怎么办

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

不要使用别人的 cookies.txt。cookies 是登录凭证，应该只使用自己的。


九、常见问题

1. 构建时报 python3: command not found
   请先安装 Python 3。

2. 构建时报网络错误
   请检查网络，或换一个可以访问 Python 包下载源的网络。

3. 没有找到倒计时.mp3
   请把 倒计时.mp3 放到程序运行所在的文件夹里。

4. 软件报错
   当前文件夹里会生成 error_log.txt，把这个文件发给制作者排查。
