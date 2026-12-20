<p align="center"><img src="desktop/public/icons/icon_256x256.png" width="96" height="96" alt="字幕工作台图标"></p>

<h1 align="center">字幕工作台 · Caption Workbench</h1>

<p align="center">
  <strong>给视频添加字幕的 Windows 桌面工具</strong><br>
  自动识别视频里说的话生成字幕，校对、翻译后导出带字幕的 MP4，或 SRT、VTT 等字幕文件。
</p>

<p align="center">
  <a href="https://github.com/wangshaojie/caption-workbench/releases/tag/v0.3.16"><img alt="版本 v0.3.16" src="https://img.shields.io/badge/version-v0.3.16-2b7a78?style=flat-square"></a>
  <img alt="Windows x64" src="https://img.shields.io/badge/platform-Windows%20x64-555555?style=flat-square">
  <img alt="Python 3.12" src="https://img.shields.io/badge/Python-3.12-555555?style=flat-square">
  <img alt="MIT 许可" src="https://img.shields.io/badge/license-MIT-2b7a78?style=flat-square">
  <img alt="本地优先" src="https://img.shields.io/badge/local--first-离线可用-2b7a78?style=flat-square">
</p>

<p align="center">
  <a href="https://github.com/wangshaojie/caption-workbench/releases/download/v0.3.16/Caption-Workbench-0.3.16-Setup-x64.exe"><strong>⬇ Windows x64 安装版（139 MB）</strong></a>　　<a href="https://github.com/wangshaojie/caption-workbench/releases/download/v0.3.16/Caption-Workbench-0.3.16-win-x64.zip"><strong>⬇ 解压绿色版（174 MB）</strong></a>
</p>

<p align="center">
  <a href="#功能">功能</a>　　<a href="#快速上手">快速上手</a>　　<a href="#翻译方式">翻译方式</a>　　<a href="#常见问题">常见问题</a>　　<a href="docs/desktop/README.md">图文教程</a>　　<a href="https://github.com/wangshaojie/caption-workbench/releases/tag/v0.3.16">版本说明</a>　　<a href="https://github.com/wangshaojie/caption-workbench/issues">反馈问题</a>
</p>

> [!NOTE]
> 无需注册或填写 API 密钥即可完成本地识别、校对和导出原文字幕。音视频始终留在本机；只有主动使用在线翻译或自定义大模型时，才会发送待处理的文字。

[![在「校对与样式」页试听并编辑双语字幕，右侧单独调整黄色译文的字号和位置](docs/desktop/workbench.png)](docs/desktop/README.md)

<p align="center">上图为「校对与样式」页：白色为原文、黄色为译文，右侧可分别调整两套字幕样式。<a href="docs/desktop/lake-bilingual.mp4">查看 16 秒双语成片</a></p>

## 功能

- **语音识别**：在本机运行 faster-whisper（默认）或 whisper.cpp，支持中文、英语、日语等 14 种语言，提供 Tiny 到 Large-v3 模型；识别中显示进度与剩余时间，音视频不上传。
- **字幕校对**：逐句修改文字和起止时间、试听片段；支持搜索、锁定和过滤，每句都有修改记录，可在「历史」中恢复。可用本地整理修正错词和口语，或接入自定义大模型做 AI 校正。
- **双语翻译**：原文和译文可同时显示；修改原文后，对应译文会标记「待复核」，可逐句修改或一键重译。
- **字幕样式**：内置 8 种样式预设，原文和译文可分别设置字体、字号、颜色、描边、位置和边距，并可切换原文与译文的上下顺序；支持去除标点与原文转简体。
- **界面主题**：暗金与暖白浅色两套主题，可在「设置 → 外观」随时切换。
- **导出成片**：压制字幕到 MP4、嵌入可切换字幕轨（MP4 / MKV），或仅导出 SRT / VTT / ASS / JSON（原文、译文或双语），不改动源视频。
- **批量添加字幕**：一次拖入多个视频，按同一套设置依次处理，逐个显示阶段与进度；支持停止、继续、重试失败项，每个视频保存独立工程。
- **工程与恢复**：工程自动保存到本机，关闭后可继续；已有 SRT / VTT 字幕可直接导入校对。

## 下载与安装

- **Windows x64 安装版（推荐）**：双击按提示安装，创建快捷方式和卸载项；卸载时可选择是否删除个人文件。
- **Windows x64 解压绿色版**：完整解压到可写目录（保留 `portable.flag`），双击 `Caption Workbench.exe` 运行。

两版均包含 Python 3.12 和所需的 Visual C++ 运行库。FFmpeg、识别模型和离线组件在首次使用时按需下载，首次打开不会自动下载；模型和组件默认放在程序旁的 `models`、`components` 目录（安装目录不可写时改用用户应用数据目录），从旧安装版升级会自动复用校验通过的组件。

## 快速上手

| 步骤 | 操作 |
| --- | --- |
| **01 导入视频** | 把视频或音频拖进首页，首次按提示下载 FFmpeg 和 FFprobe（约 91 MB）。 |
| **02 生成字幕** | 语言保持「自动检测」、模型保留 Small · 均衡，首次下载识别引擎和模型（约 568 MB），显示「可离线识别」后点「生成字幕」。需要双语时先打开「翻译字幕」并选好方式，再点「生成并翻译字幕」。 |
| **03 校对与样式** | 点时间跳到对应画面，点字幕修改文字和起止时间；右侧分别调整原文和译文样式。 |
| **04 导出** | 选择压制字幕、添加可切换字幕轨或仅导出字幕文件，选原文、译文或双语，完成后打开成片检查。 |

默认首次共需下载约 **659 MB**（FFmpeg 约 91 MB、识别引擎约 82 MB、Small 模型约 486 MB）；想少下载一些，可在「设置 → 识别模型」改用 Tiny（约 78 MB）。模型默认优先从魔搭 ModelScope 下载，其次 HF Mirror 和 Hugging Face，也可[切换下载源或手动安装](docs/desktop/README.md#运行环境)。

已有 SRT 或 VTT 字幕时，在首页点「导入字幕」即可直接校对，无需识别模型。

## 翻译方式

| 方式 | 适合 | 说明 |
| --- | --- | --- |
| **离线翻译（中英）** | 中英互译、长期或断网使用 | 本机 Argos 翻译包，下载后不限量；目前仅支持中文 ↔ 英语。 |
| **自定义大模型** | 其他语言、人名术语多、需要更准确的译文 | 支持参考上下文和术语表，也可生成「口语配音稿」；需自行配置兼容 Chat Completions 的服务，AI 校正与翻译分别请求，可能分别计费。 |
| **在线翻译（试用）** | 偶尔翻一小段、不想配置 | MyMemory，免密钥，逐句发送待译文字。匿名每天 5,000 字符，填联系邮箱后每天 50,000 字符；额度按 IP 共享，长片可能中途用完。 |

> [!IMPORTANT]
> 处理私密素材时请选「本地整理」并关闭 AI 校正，翻译选择「离线翻译」或关闭。在线翻译会发送待译文字，AI 校正和自定义大模型还会收到前后文、主题和术语；这些功能都不上传音视频。

## 字幕有错怎么办

- **个别句子有错字、漏字**：在第 3 步点开那句字幕直接修改，可试听核对；改错可在「历史」中恢复。
- **人名、术语反复听错**：在「设置 → 文本优化」填写视频主题和人名术语（每行一个，或写成 `误写 → 正确写法`，如 `威斯珀 → Whisper`）。
- **同音字、标点、口头禅较多**：第 3 步点「文本优化」，选择「本地整理」或「AI 校正」，在「预览修改」中逐条勾选后应用；数字、否定词变化或改动较大的句子默认保留原文。
- **一小段识别得很差**：第 3 步「更多 → 局部重新识别」，只重识别当前范围。
- **整片准确率偏低**：换 Medium 或 Large-v3 模型重新生成；普通话视频把「视频语言」固定为「中文」，多音轨视频确认「识别音轨」选对。
- **改了原文后译文对不上**：点字幕列表旁的「待复核 N」逐句修改，或用「更多 → 重新翻译所有待复核句」。
- **字幕太长、断行不合适**：「更多 → 字幕断行」调整最大行宽。
- **已校对好的句子不想被改写**：在编辑字幕时点「锁定」。

## 常见问题

- **faster-whisper 和 whisper.cpp 怎么选？** 默认用 faster-whisper（词级时间戳、内置 VAD、支持 CUDA）。想临时换引擎，在「生成字幕 → 高级设置」切换；长期使用可在「设置 → 识别模型」设为默认。两个引擎的模型文件不能混用。
- **运行组件和模型存在哪？升级要重新下载吗？卸载会删吗？** 两版默认放在程序旁的 `components` 和 `models` 目录（安装目录不可写时改用用户应用数据目录）；从旧安装版升级会自动复用匹配的组件。卸载默认保留模型、工程和设置，勾选「删除个人文件」才会一并清理。
- **中文错字多，或视频没有声音？** 把「视频语言」固定为「中文」；可先用一小段视频对比 Tiny 和 Small。没有声音时检查「高级设置 → 识别音轨」，多音轨视频可换一轨。
- **取消识别或中途退出怎么办？** 工程自动保存在本机，回首页从「最近工程」继续。取消的任务保留在第 2 步，可换模型后重新生成；失败任务可在「高级设置 → 任务记录与恢复」中重试。
- **能同时去掉原文和译文的标点吗？** 可以，在「校对与样式」或导出页打开「去除标点」即可，工程仍保留原始文字。小数点和时间里的冒号也会被去掉（如 `3.14` 显示为 `3 14`），导出前请核对。

## 文件校验

本版未做代码签名。下载对应的 [安装版 SHA-256](https://github.com/wangshaojie/caption-workbench/releases/download/v0.3.16/Caption-Workbench-0.3.16-Setup-x64.exe.sha256) 或 [绿色版 SHA-256](https://github.com/wangshaojie/caption-workbench/releases/download/v0.3.16/Caption-Workbench-0.3.16-win-x64.zip.sha256)。在下载目录打开 PowerShell，运行与你下载的文件对应的那一行，核对输出与校验文件中的第一串字符是否一致。

```powershell
(Get-FileHash -Algorithm SHA256 -LiteralPath '.\Caption-Workbench-0.3.16-Setup-x64.exe').Hash
(Get-FileHash -Algorithm SHA256 -LiteralPath '.\Caption-Workbench-0.3.16-win-x64.zip').Hash
```

## English

**Caption Workbench** is a Windows desktop app that adds subtitles to your videos. It transcribes speech locally with faster-whisper or whisper.cpp, lets you proofread subtitles and translate them into bilingual subtitles, and exports videos with burned-in subtitles or standalone SRT / VTT / ASS subtitle files. Audio and video stay on your computer. Download the latest Windows x64 installer or portable ZIP from [Releases](https://github.com/wangshaojie/caption-workbench/releases/latest). The app interface is currently in Chinese.

## 开发与文档

桌面端使用 **Electron + Vue**，Python 调用 faster-whisper 或 whisper.cpp 在本机识别语音，SQLite 保存工程与修订历史，FFmpeg 负责音视频处理和导出。项目源码采用 [MIT 许可](LICENSE)，[第三方组件](docs/THIRD_PARTY.md) 各有自己的许可。

| 文档 | 内容 |
| --- | --- |
| [桌面端图文使用教程](docs/desktop/README.md) | 每个页面的详细操作、字幕样式、缓存与恢复 |
| [源码运行与命令行](docs/development.md) | Python CLI / API、测试与开发环境 |
| [桌面构建与发布](desktop/README.md) | Electron 打包、运行库与发布流程 |
| [翻译与大模型规则](docs/language.md) | 翻译批次、并发、术语表与错误处理 |
| [更新记录](CHANGELOG.md) | 各版本新增与修复 |
| [反馈问题](https://github.com/wangshaojie/caption-workbench/issues) | 报告问题或提出建议 |
