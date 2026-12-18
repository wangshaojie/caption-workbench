<p align="center"><img src="desktop/public/icons/icon_256x256.png" width="96" height="96" alt=""></p>

<h1 align="center">字幕工作台 · Caption Workbench</h1>

<p align="center">
  <strong>本机运行的 Windows 桌面字幕工具</strong><br>
  把视频里说的话变成字幕，逐句听、逐句改，需要时翻译成双语，再导出带字幕的成片。
</p>

<p align="center">
  <a href="https://github.com/wangshaojie/caption-workbench/releases/download/v0.3.13/Caption-Workbench-0.3.13-Setup-x64.exe"><strong>⬇ Windows x64 安装版 · v0.3.13 · 139 MB</strong></a>　·　
  <a href="https://github.com/wangshaojie/caption-workbench/releases/download/v0.3.13/Caption-Workbench-0.3.13-win-x64.zip"><strong>⬇ 解压绿色版 · v0.3.13 · 175 MB</strong></a>
</p>

<p align="center">
  <a href="https://github.com/wangshaojie/caption-workbench/releases/tag/v0.3.13">版本说明</a>　·　
  <a href="#文件校验">SHA-256 校验</a>　·　
  <a href="docs/desktop/README.md">图文教程</a>　·　
  <a href="https://github.com/wangshaojie/caption-workbench/issues">反馈问题</a>
</p>

> 无需注册或填写 API 密钥即可完成本地语音识别并导出原文字幕。音视频始终留在本机；只有主动使用在线翻译或自定义大模型时，才会发送需要处理的文字。

[![在校对与样式页试听并编辑双语字幕，右侧单独调整黄色中文译文的字号和位置](docs/desktop/workbench.png)](docs/desktop/README.md)

<p align="center">上方是黄色译文，下方是白色原文。<a href="docs/desktop/lake-bilingual.mp4">查看 16 秒双语成片</a> · 示例使用自制画面和手写字幕</p>

## 核心特点

- **本地语音识别，音视频不上传**　内置 faster-whisper 与 whisper.cpp 两种引擎，默认多语言 Small · 均衡模型，支持中文、英语、日语等 14 种语言。语音识别、字幕时间轴和简体转换都在本机完成；识别过程显示已处理音频时长、真实进度、预计剩余时间和已用时。
- **逐句校对的字幕编辑**　点时间跳到对应画面，逐句修改文字和起止时间，可试听对应片段。字幕列表支持搜索、锁定、待复核过滤和质检；每句都有修改记录，可在历史中恢复任意版本。
- **双语字幕与独立样式**　可同时保留原文与译文，分别调整两套字幕的字体、字号、颜色、描边和位置；支持去除标点、多音轨选择、原文自动转简体。
- **文本优化**　「本地整理」无需联网，支持错词表替换、整理重复口语和标点；也可接入自定义大模型做 AI 校正，提供主题、人名和术语，只把通过校验的修改写回工程。默认识别后自动优化，并默认只优化当前选中句，可切换为全部未锁定字幕。
- **三种翻译方式**　免密钥的在线翻译（MyMemory）、本机离线中英互译、自定义大模型翻译。大模型支持参考上下文和术语，可选择并发速度；遇到限流、超时或内容涉敏返回时自动缩小批次重试，保留已完成译文并支持只补缺失部分。
- **多种导出方式**　可把字幕压制进 MP4，或添加可开关的字幕轨（MP4 / MKV），也可只导出 SRT、VTT、ASS、JSON 字幕文件。导出显示真实进度、可取消；覆盖已有文件前会确认，先在临时文件完成再替换，原视频不会被改动。
- **自动保存与任务恢复**　自动保存工程并在本机 SQLite 中保留修订历史，首页「最近工程」默认折叠，展开后可继续校对或导出。识别任务支持取消、失败重试和排队恢复；中途退出后可继续，缓存可查看占用、按保留天数清理或手动清空。
- **轻量安装，按需下载**　安装包内置 Python 与必要运行库，FFmpeg、离线推理组件和识别模型首次按需下载并校验。所有模型由用户主动选择，默认优先魔搭 ModelScope（仅 faster-whisper），其次 HF Mirror 和 Hugging Face；支持手动安装和更改模型存储位置。
- **已有字幕直接开始**　SRT、VTT 字幕可直接导入校对；有 UTF-8 原稿时可载入后按行对齐。要给已有视频加字幕，先导入视频再导入字幕即可。
- **卸载可清理个人文件**　默认保留已下载的模型和工程；卸载时勾选「删除个人文件」并再次确认后，会一并清理用户数据、模型、运行组件、缓存，以及自定义模型/缓存目录中由本应用管理的文件。

## 下载与安装

| 版本 | 适合 | 说明 |
| --- | --- | --- |
| **Windows x64 安装版**<br>`Setup-x64.exe`（推荐） | 不想手动管理文件 | 双击按提示安装，创建快捷方式和卸载项；卸载时可选是否删除个人文件。 |
| **Windows x64 解压绿色版**<br>`win-x64.zip` | 便携使用或放到其他磁盘 | 完整解压到可写目录，保留 `portable.flag`，双击 `Caption Workbench.exe` 运行。 |

两版均包含 Python 3.12 和所需 Visual C++ 运行库，适用于 Windows x64，首次打开不会自动下载模型。

## 四步做出第一条带字幕的视频

| 步骤 | 怎么操作 |
| --- | --- |
| **01　导入视频** | 把视频或音频拖进首页。首次点「安装并导入」，下载 FFmpeg 和 FFprobe（约 91 MB），完成后自动打开视频。 |
| **02　生成字幕** | 视频语言选「自动检测」，识别模型保留 Small · 均衡。首次点「安装引擎和 Small 模型」（约 568 MB），显示「可离线识别」后点「生成字幕」。需要双语时先打开「翻译字幕」选好翻译方式，再点「生成并翻译字幕」。 |
| **03　校对与样式** | 点时间跳到对应画面，点字幕改文字和起止时间。右侧可分别设置原文和译文的字体、字号、颜色、描边和位置。 |
| **04　导出视频** | 点「下一步，导出视频」，选择压制字幕、添加可切换字幕轨或仅导出字幕文件，选原文、译文或双语，完成后点「打开视频」检查成片。 |

默认流程首次还需下载约 **659 MB**（媒体工具约 91 MB、识别引擎约 82 MB、Small 模型约 486 MB）。想少下载一些，可在「设置 → 识别模型」下载 Tiny（约 78 MB）并设为默认。识别模型默认优先从魔搭 ModelScope 下载，其次 HF Mirror 和 Hugging Face；[切换下载源或手动安装](docs/desktop/README.md#运行环境)。

**已有 SRT 或 VTT？** 在首页点「导入字幕」就能开始校对，无需识别模型。想把字幕压进已有视频，先导入原片，再点预览区的「导入字幕」。

## 翻译方式怎么选

| 你的需求 | 选择 | 需要注意 |
| --- | --- | --- |
| 偶尔翻一段短视频，想直接试试 | **在线翻译 · MyMemory** | 无需密钥，联网逐句翻译。匿名额度每天 5,000 字符，长片可能中途用完。 |
| 内部会议、未发布素材，或要断网使用 | **离线翻译** | 在「设置 → 翻译服务」按方向下载中文转英语或英语转中文的翻译包，并按提示安装离线推理组件。目前仅支持中英互译。 |
| 访谈、课程、产品介绍，人名和术语多 | **自定义大模型** | 能参考相邻字幕和术语，适合跨句理解和统一译名。需自行配置服务；AI 校正和翻译分别请求，可能分别计费。 |

如果原声说的是「语音识别」，识别结果却写成「语音时别」，直接翻译可能把错误带进译文。**校正先处理原文，翻译再处理意思。** 建议先在「设置 → 文本优化」填写主题、人名和术语（已知错词可写成 `语音时别 → 语音识别`），再按需开启 AI 校正和翻译。

> [!IMPORTANT]
> **处理私密素材时**，选「本地整理」，关闭翻译或使用「离线翻译」。即使选择了离线翻译，单独开启的「AI 校正」仍会调用大模型；在线翻译会发送待译文字，大模型还可能收到前后文、主题和术语。这些功能都无需上传音视频。

<details>
<summary>在线翻译额度、大模型设置与费用说明</summary>

MyMemory 按提交的**文字量**计算，200 句平均每句 25 个字符就接近一天的[匿名额度](https://mymemory.translated.net/doc/usagelimits.php)；[单次请求上限](https://mymemory.translated.net/doc/spec.php)为 500 个 UTF-8 字节，工作台会把过长的字幕拆开翻译再合并。网络不通、请求过快或额度用完都可能中断翻译，已完成的译文会保留，恢复后点「重试翻译」只补缺失部分。

![设置中的服务商预设、密钥输入框、获取模型和测试连接按钮](docs/desktop/llm-presets.png)

自定义大模型可在「设置 → 翻译服务」选择智谱、MiniMax、DeepSeek、通义千问、Kimi、OpenAI、Gemini 或 Claude 预设，填入自己的 API 密钥并选择模型，点「测试连接」后保存。预设只提供地址和候选模型，账号和额度需自行准备。AI 校正和翻译分别请求，可能分别计费；大模型根据文字判断，听不到原声，请重点试听人名、数字和否定词。需要撤销时可在「历史」中恢复。[查看服务商预设与校正规则](docs/language.md)

</details>

## 常见问题

<details>
<summary>运行组件和模型存在哪？升级后需要重新下载吗？卸载会删除吗？</summary>

两版默认把运行组件放在程序旁的 `components`，模型放在 `models`。例如安装在 `D:\Caption Workbench` 时，组件目录为 `D:\Caption Workbench\components`。安装目录不可写时，安装版会暂用当前用户的应用数据目录。

从旧安装版升级后，首次检查运行环境时会自动复制版本匹配且校验通过的组件，保留旧文件，无需重复下载。在「设置 → 运行环境」查看[实际组件目录](docs/desktop/README.md#运行环境)。[更改模型存储位置](docs/desktop/README.md#更改模型存储位置)不会移动运行组件。

卸载时默认保留模型、项目和设置；在卸载界面勾选「删除个人文件」并再次确认后，会一并清理用户数据、安装目录中的模型与运行组件、更新缓存，以及自定义模型/缓存目录中由本应用管理的文件。

</details>

<details>
<summary>中文错字多，或者视频没有声音，怎么处理？</summary>

普通话视频可把「视频语言」固定为「中文」，识别结果会自动转简体。先用一小段视频试试 Small，和 Tiny 对比准确度与速度。识别模型在「设置 → 识别模型」下载，两种引擎的模型不能混用。[查看模型目录与迁移方法](docs/desktop/README.md#更改模型存储位置)

如果底部提示没有音轨或全程静音，多音轨视频可以在「高级设置 → 识别音轨」换一轨。没有人声的视频可以导入已有字幕。

</details>

<details>
<summary>取消识别后怎么换模型重新生成？中途退出怎么继续？</summary>

等识别停止后，视频会保留在第 2 步。确认「识别模型」显示的是你想用的模型，再点「生成字幕」或「生成并翻译字幕」，新任务会使用当前设置。已取消的任务只能查看记录；失败任务仍可在「高级设置 → 任务记录与恢复」中按原设置重试。

生成的工程自动保存在本机。回到首页展开「最近工程」即可继续，也可以点「打开工程」选择 `.db` 文件，请保留原视频。导出后点「制作下一个视频」，选新视频就能沿用这次的识别、翻译、样式和导出设置。[恢复处理与清理缓存](docs/desktop/README.md#恢复处理与缓存管理)

</details>

<details>
<summary>能同时去掉原文和译文的标点吗？</summary>

在「校对与样式」或导出页打开「去除标点」，预览和导出会同时生效，工程保留原始文字。小数点和时间里的冒号也会去掉，例如 `3.14` 会显示成 `3 14`，请在导出前核对。

</details>

## 文件校验

本版未做代码签名。下载对应的 [安装版 SHA-256](https://github.com/wangshaojie/caption-workbench/releases/download/v0.3.13/Caption-Workbench-0.3.13-Setup-x64.exe.sha256) 或 [绿色版 SHA-256](https://github.com/wangshaojie/caption-workbench/releases/download/v0.3.13/Caption-Workbench-0.3.13-win-x64.zip.sha256)。在下载目录打开 PowerShell，运行与你下载的文件对应的那一行，核对输出与校验文件中的第一串字符是否一致。

```powershell
(Get-FileHash -Algorithm SHA256 -LiteralPath '.\Caption-Workbench-0.3.13-Setup-x64.exe').Hash
(Get-FileHash -Algorithm SHA256 -LiteralPath '.\Caption-Workbench-0.3.13-win-x64.zip').Hash
```

## 开发与文档

桌面端使用 Electron 和 Vue，Python 调用 faster-whisper 或 whisper.cpp 在本机识别语音，SQLite 保存工程与修订历史，FFmpeg 负责音视频处理和导出。项目源码采用 [MIT 许可](LICENSE)，[第三方组件](docs/THIRD_PARTY.md)各有自己的许可。

- [桌面端图文使用教程](docs/desktop/README.md)
- [源码运行与命令行](docs/development.md)
- [桌面构建与发布](desktop/README.md)
- [翻译与大模型规则](docs/language.md)
- [更新记录](CHANGELOG.md)
- [反馈问题](https://github.com/wangshaojie/caption-workbench/issues)
