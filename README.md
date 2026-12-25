<h1 align="center">
  <img src="desktop/public/icons/icon_256x256.png" width="40" height="40" align="absmiddle" alt="">
  字幕工作台 <sub>Caption&nbsp;Workbench</sub>
</h1>

<p align="center">
  开源的 Windows 字幕工具。为视频和录音生成字幕，也能直接编辑已有的字幕文件。
</p>

<p align="center">
  <a href="#快速上手">快速上手</a> · <a href="#翻译方式"><strong>三种翻译方式怎么选</strong></a> · <a href="#常见问题">常见问题</a>
</p>

## 下载与安装

<p align="center">
  <strong>Windows x64</strong> · <a href="https://github.com/wangshaojie/caption-workbench/releases/tag/v0.3.19">v0.3.19</a> · <a href="CHANGELOG.md">更新记录</a> · <a href="#文件校验">文件校验</a>
</p>

<p align="center">
  <a href="https://github.com/wangshaojie/caption-workbench/releases/download/v0.3.19/Caption-Workbench-0.3.19-Setup-x64.exe"><img src="docs/desktop/download-setup.svg" width="196" alt="下载 Windows x64 安装版 EXE（139 MB）"></a>
  <a href="https://github.com/wangshaojie/caption-workbench/releases/download/v0.3.19/Caption-Workbench-0.3.19-win-x64.zip"><img src="docs/desktop/download-zip.svg" width="196" alt="下载 Windows x64 解压绿色版 ZIP（174 MB）"></a>
</p>

- **安装版 · 139 MB（推荐）**　双击安装包，按提示安装，以后从快捷方式打开。
- **绿色版 · 174 MB**　无需安装。将压缩包**完整解压**，双击文件夹里的 `Caption Workbench.exe`。请保留同一文件夹里的其他文件。

打开「设置」，左下角就能看到当前版本号，可与 [GitHub 最新版](https://github.com/wangshaojie/caption-workbench/releases/latest) 对照。

> [!TIP]
> **只想[修改已有字幕](#已有字幕)？** 打开软件就能开始，无需另外下载。<br>
> **第一次自动生成字幕**时，按提示下载约 **659 MB** 的文件，之后就能离线使用。想节省流量，可以先在「设置 → 识别模型」里选择更小的 Tiny 模型并设为默认。

## 项目特点

- **[本地识别](#快速上手)**　支持 14 种语言。无需注册，完成首次下载后就能离线生成字幕。
- **[逐句校对](#字幕有错怎么办)**　点字幕回看原片，边听边改。出错的片段可以单独重新识别。
- **[双语字幕](#翻译方式)**　支持本地机翻、在线翻译和大模型 API 翻译。原文和译文可分别设置样式。
- **[批量处理](#批量添加字幕)**　多个视频共用一套设置，各自保存工程。失败的任务可单独重试。
- **[多种导出](#导出格式)**　把字幕压进画面、添加可开关的字幕轨，或单独保存字幕文件。

![校对与样式页。左侧预览中英文双语字幕，下方逐句定位和编辑，右侧选择样式预设与上下顺序。](docs/desktop/workbench.png)

<p align="center">
  <a href="docs/desktop/lake-bilingual.mp4"><strong>16 秒双语成片</strong></a> · <a href="#做出和示例一样的双语字幕">同款字幕样式</a> · <a href="docs/desktop/README.md">图文教程</a>
  <br><sub>示例字幕为手写，黄色是中文译文，白色是英文原文。</sub>
</p>

## 快速上手

[已有字幕](#已有字幕) · [三种翻译方式](#翻译方式) · [制作双语字幕](#做出和示例一样的双语字幕) · [导出格式](#导出格式)

### 给视频加上原文字幕

1. **[导入视频](docs/desktop/import.png)**<br>
   把视频或音频拖到首页，或按 <kbd>Ctrl</kbd> + <kbd>I</kbd>。首次使用时点「安装并导入」，安装完成后会自动打开文件。
2. **[生成字幕](docs/desktop/generate.png)**<br>
   视频语言选「自动检测」。首次点「安装引擎和 Small 模型」，看到「可离线识别」后点「生成字幕」。
3. **[校对与样式](#字幕有错怎么办)**<br>
   点文字定位画面，点右侧的**铅笔**修改文字和时间。试听后点「保存」，再到「原文样式」调整字体和颜色。
4. **[导出视频](#导出格式)**<br>
   点「下一步，导出视频」，选「压制字幕到视频」和「原文」，再点「导出带字幕视频 · MP4」。

### 已有字幕

- **只改字幕**　首页点「导入字幕 → 导入 SRT / VTT」，选择字幕文件并保存为 `.db` 工程。改完点「下一步，导出字幕」。可用[示例 SRT](examples/sample.srt) 试一遍，无需下载识别模型。
- **把字幕放进视频**　先导入原视频，再点预览区上方的「导入字幕 → 导入 SRT / VTT」。校对后直接进入第 4 步，无需重新识别。
- **接着上次做**　展开首页的「最近工程」，或按 <kbd>Ctrl</kbd> + <kbd>O</kbd> 打开保存的 `.db` 文件。若预览区提示载入原视频，点「导入视频」重新关联原片。

## 翻译方式

| 翻&nbsp;译&nbsp;方&nbsp;式 | 什么时候选 |
| --- | --- |
| **本地机翻** | **适合离线使用或批量处理。** 翻译在电脑上完成，不限字数，目前仅支持中英互译。 |
| **在线翻译** | **适合临时试译短片。** 无需注册，每天限 5,000 字符，填写有效邮箱后可提高到 50,000 字符。 |
| **接入 API** | **重视译文质量时推荐。** 大模型能结合前后文翻译，统一人名和术语。效果因模型而异，可能收费。 |

### 在软件里怎么设置

打开「设置 → 翻译服务」，按下方说明选一种方式，再选好目标语言，点「保存设置」。

1. **本地机翻**　选[离线翻译（中英）](docs/desktop/offline-translation.png)，按提示安装翻译包。比如把英文视频译成中文，就选「英语 → 中文」。
2. **在线翻译**　选[在线翻译（试用）](docs/desktop/test-translation.png)。邮箱可以留空，用完 [MyMemory 每日额度](https://mymemory.translated.net/doc/usagelimits.php)后，已完成的译文会保留。
3. **接入大模型 API**　选[自定义大模型](docs/desktop/llm-presets.png)，选择[服务商](docs/language.md#大模型服务商预设)，填入该平台提供的 API 密钥，确认模型后点「测试连接」。

> [!IMPORTANT]
> **不想把字幕发到网上？** 在「文本优化」里选「本地整理」，在「翻译服务」里选「离线翻译（中英）」。只改翻译方式不会关闭 AI 校正。<br>
> 在线翻译会把字幕和选填的邮箱发给 MyMemory。AI 校正和大模型翻译会把字幕、前后文和相关术语发给所选服务，可能分别收费。音视频文件留在本机。

### 做出和示例一样的双语字幕

- **从英文视频开始**　在第 2 步打开「翻译字幕」，目标语言选中文，点「生成并翻译字幕」。
- **从英文字幕开始**　在第 3 步点「更多」，目标语言选中文，点「翻译全部」。想先看效果，可以点「翻译选中句」。

在「校对与样式」中，原文选「经典白字」，译文选「亮黄强调」。两行位置都选「底部」，上下顺序选「译文在上」。最后把导出页的**字幕内容设为「双语」**，选压制 MP4 或导出 ASS 即可保留两套样式。

## 字幕有错怎么办

**点文字定位，点铅笔编辑。** 在编辑窗口切换「原文」或「译文」，也可以按毫秒调整起止时间。载入原片后点「试听」，确认无误再保存。

<p align="center"><img src="docs/desktop/edit-cue.png" width="500" alt="编辑字幕窗口，可切换原文和译文、修改起止时间、锁定、试听和保存"></p>

| 遇到的问题 | 操作入口 |
| --- | --- |
| 人名或术语反复出错 | 在「设置 → 文本优化」每行填一个词，也可写成 `威斯珀 → Whisper`。回到字幕列表点「文本优化 → 预览修改」，勾选要应用的建议。[查看校正示例](docs/desktop/optimization-review.png) |
| 只有一小段听错 | 载入原片后点「更多 → 局部重新识别」，设好起点和终点，点「重识别此段」。 |
| 一行字幕太长 | 点「更多 → 字幕断行」，设置最大行宽后点「重新断行」。需要同时调整译文时勾选「处理译文」。 |
| 改完原文，旧译文对不上 | 点「待复核」筛选，逐句编辑译文，或点「更多 → 重新翻译所有待复核句」。 |
| 翻译中途失败 | 恢复连接或补足额度后点「重试翻译」。重新打开工程后，可在「更多」勾选「翻译全部时仅补齐缺失译文」，再点「翻译全部」。 |
| 担心覆盖已校对的内容 | 在编辑窗口点「锁定」保护该句。需要撤销改动时，在「历史」中恢复之前的版本。 |

## 导出格式

| 预期效果 | [第 4 步的导出设置](docs/desktop/out.png) | 格式 |
| --- | --- | --- |
| 字幕固定在画面里 | **压制字幕到视频**，保留预览样式 | MP4 |
| 观看时可以关闭字幕 | **添加可切换字幕轨**，样式由播放器决定 | MP4 / MKV |
| 交给剪辑软件或视频平台 | **仅导出字幕文件**，选择通用字幕或网页字幕 | SRT / VTT |
| 单独保存带样式的字幕 | **仅导出字幕文件**，选择「ASS · 保留样式」 | ASS |
| 保存所有字幕轨道 | **仅导出字幕文件**，选择「JSON · 全部轨道」 | JSON |

除 JSON 外，可在「字幕内容」中选择原文、译文或双语。只导入音频时，点「下一步，导出字幕」保存独立字幕文件。导出会保留源文件和工程。完成后点「制作下一个视频」直接返回首页，拖入新视频即可沿用本次设置。

## 批量添加字幕

把多个视频一起拖到首页，或点「批量添加字幕 → 选择视频」。首次使用请先装好媒体工具、识别引擎和模型。

1. 在右侧统一选择语言、模型和翻译方式。批量识别使用第一个音轨。
2. 选好导出方式和字幕内容，点「选择文件夹」指定输出目录。默认保留同名文件，新文件名会追加 `-2`、`-3`。
3. 点「开始批量处理」。单个视频失败时会继续处理下一个。停止后可继续处理剩余视频，也可以单独重试失败项。

> [!WARNING]
> 批量模式默认开启「优化文本并自动覆盖原文」，数字和否定词的改动也会直接写入。想保留识别原文，请在开始前关闭此项。每个视频都有独立工程，可在「历史」中恢复。

<details>
<summary><strong>查看批量处理界面</strong></summary>

![批量处理时，左侧显示每个视频的进度，右侧设置识别、优化、翻译与导出选项。](docs/desktop/batch.png)

[批量处理图文教程](docs/desktop/README.md#批量添加字幕) · [查看完成后的文件列表](docs/desktop/batch-done.png)

</details>

## 常见问题

如果这里没有你遇到的问题，可以到 [GitHub Issues](https://github.com/wangshaojie/caption-workbench/issues) 反馈。

<details>
<summary><strong>模型下载慢，能换下载源或手动安装吗？</strong></summary>

可以。媒体工具和引擎到「设置 → 运行环境」切换下载源，识别模型到「设置 → 识别模型」切换。faster-whisper 模型默认优先使用魔搭 ModelScope，也可以选 HF Mirror 或 Hugging Face。

[手动安装运行组件](docs/desktop/README.md#运行环境) · [手动放置识别模型](docs/desktop/README.md#手动安装识别模型)

</details>

<details>
<summary><strong>识别错字多、没有声音，或想换识别引擎怎么办？</strong></summary>

- 普通话视频可把「视频语言」固定为「中文」。支持中、英、日等 14 种语言。先用短片对比 Tiny 和 Small，长片也可试 Medium 或 Large v3。
- 没有声音时检查「高级设置 → 识别音轨」。若原片本身没有音轨，可以直接导入已有字幕。
- 默认的 faster-whisper 支持词级时间戳、语音活动检测和 CUDA。想试内置的 whisper.cpp，在「高级设置 → 识别引擎」切换。两个引擎的模型不能混用。

</details>

<details>
<summary><strong>取消识别、运行失败或中途退出后如何继续？</strong></summary>

取消后，视频保留在第 2 步，确认模型后重新点「生成字幕」。失败任务可到「高级设置 → 任务记录与恢复」重试。已经生成的工程会自动保存在本机，重启后可从「最近工程」继续。

</details>

<details>
<summary><strong>能同时去掉原文和译文的标点吗？怎么把繁体转成简体？</strong></summary>

在「校对与样式」或导出页打开「去除标点」。工程仍保留原始文字，关闭开关即可恢复标点。小数点和时间中的冒号也会被去掉，例如 `3.14` 会显示成 `3 14`，导出前请核对。已有繁体字幕可点「更多 → 原文转简体」。

</details>

<details>
<summary><strong>怎样换主题或调整字幕外观？</strong></summary>

「设置 → 外观」可在暗金与暖白浅色之间切换。字幕样式有 8 种预设，也可分别调整原文和译文的字体、字号、颜色、描边、位置与边距。[查看样式设置](docs/desktop/README.md#翻译与样式)

</details>

<details>
<summary><strong>模型和运行组件下载到哪里？升级或卸载会删除吗？</strong></summary>

安装版默认存到**安装文件夹**，绿色版默认存到**解压文件夹**。例如把软件放在 `D:\Caption Workbench`，下载的文件会分开放在以下两个目录。

| 下载内容 | 默认位置 | 查看实际位置 |
| --- | --- | --- |
| 识别模型、离线翻译包 | `D:\Caption Workbench\models` | 设置 → 识别模型 |
| 音视频工具、识别和翻译所需的运行组件 | `D:\Caption Workbench\components` | 设置 → 运行环境 |

请把绿色版解压到可以写入的文件夹。安装版如果没有写入权限，会提示并暂用当前用户的应用数据目录。升级时会复用校验通过的组件。卸载默认保留模型、运行组件、工程与设置，勾选「删除个人文件」并确认后才会清理。

在「设置 → 识别模型 → 更改目录」可把模型和离线翻译包迁到其他盘，例如 `D:\字幕模型`。运行组件不会随模型移动。[查看迁移步骤](docs/desktop/README.md#更改模型存储位置)

</details>

## 文件校验

v0.3.19 未做代码签名。下载对应的 [安装版 SHA-256](https://github.com/wangshaojie/caption-workbench/releases/download/v0.3.19/Caption-Workbench-0.3.19-Setup-x64.exe.sha256) 或 [绿色版 SHA-256](https://github.com/wangshaojie/caption-workbench/releases/download/v0.3.19/Caption-Workbench-0.3.19-win-x64.zip.sha256) 校验文件。在下载目录打开 PowerShell，运行与下载文件对应的那一行。

```powershell
(Get-FileHash -Algorithm SHA256 -LiteralPath '.\Caption-Workbench-0.3.19-Setup-x64.exe').Hash
(Get-FileHash -Algorithm SHA256 -LiteralPath '.\Caption-Workbench-0.3.19-win-x64.zip').Hash
```

将输出和校验文件开头的 64 位字符逐位比对，大小写可忽略。若不一致，请重新下载。

## 开发与文档

桌面端使用 Electron 和 Vue。Python 调用 faster-whisper 或 whisper.cpp 在本机识别语音，SQLite 保存工程和修订历史，FFmpeg 负责音视频处理与导出。源码采用 [MIT 许可](LICENSE)，[第三方组件](docs/THIRD_PARTY.md) 各有自己的许可。

- [桌面端图文教程](docs/desktop/README.md) · [翻译与大模型设置](docs/language.md)
- [源码运行与命令行](docs/development.md) · [桌面构建与发布](desktop/README.md) · [更新记录](CHANGELOG.md)

## English

**Caption Workbench** is a Windows x64 subtitle editor with a Chinese interface. Transcribe speech locally, edit timing and text, or import SRT and VTT files. Export a video with burned-in subtitles, a switchable subtitle track, or a separate subtitle file. Audio and video stay on your computer. Online translation and AI correction send text to the selected provider.

[Download the latest installer or portable ZIP](https://github.com/wangshaojie/caption-workbench/releases/latest) · [Report an issue](https://github.com/wangshaojie/caption-workbench/issues)
