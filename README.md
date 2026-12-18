<p align="center"><img src="desktop/public/icons/icon_256x256.png" width="96" height="96" alt=""></p>

<h1 align="center">字幕工作台 · Caption Workbench</h1>

<p align="center">把视频里说的话变成字幕，逐句听、逐句改，再导出带字幕的 MP4。</p>

<p align="center">
  <a href="https://github.com/wangshaojie/caption-workbench/releases/download/v0.3.5/Caption-Workbench-0.3.5-Setup-x64.exe"><strong>⬇ Windows x64 安装版 · v0.3.5 · 139 MB</strong></a>　·　
  <a href="https://github.com/wangshaojie/caption-workbench/releases/download/v0.3.5/Caption-Workbench-0.3.5-win-x64.zip"><strong>⬇ 解压绿色版 · 175 MB</strong></a>
</p>

<p align="center">
  <a href="https://github.com/wangshaojie/caption-workbench/releases/tag/v0.3.5">版本说明</a>　·　
  <a href="#文件校验">SHA-256 校验</a>　·　
  <a href="docs/desktop/README.md">图文教程</a>　·　
  <a href="https://github.com/wangshaojie/caption-workbench/issues">反馈问题</a>
</p>

**只做原文字幕，无需注册或填写 API 密钥。** 首次按提示下载组件和识别模型，以后就能在本机离线识别。需要双语字幕时，可以选免密钥在线翻译、离线中英互译，或接入自己的大模型。

[![在校对与样式页试听并编辑双语字幕，右侧单独调整黄色中文译文的字号和位置](docs/desktop/workbench.png)](docs/desktop/README.md)

<p align="center">上方是黄色译文，下方是白色原文。<a href="docs/desktop/lake-bilingual.mp4">查看 16 秒双语成片</a> · 示例使用自制画面和手写字幕</p>

## 四步做出第一条带字幕的视频

使用**安装版**时，双击文件名以 `Setup-x64.exe` 结尾的安装包，按提示安装。使用**绿色版**时，将 ZIP 完整解压到可写目录，保留 `portable.flag`，双击 `Caption Workbench.exe`。两版均包含 Python 和所需的 Visual C++ 运行库，首次打开不会自动下载模型。

| 步骤 | 怎么操作 |
| --- | --- |
| **01　导入视频** | 把视频拖进首页。首次点「安装并导入」，下载 FFmpeg 和 FFprobe（约 91 MB），完成后自动打开视频。 |
| **02　生成字幕** | 视频语言选「自动检测」，识别模型保留 Tiny。首次点「安装引擎和 Tiny 模型」（约 160 MB）。显示「可离线识别」后，点「生成字幕」。要做双语，先打开「翻译字幕」，选好翻译方式，再点「生成并翻译字幕」。 |
| **03　校对与样式** | 点时间跳到对应画面，点字幕改文字和起止时间。右侧分别设置「原文样式」和「译文样式」，可调字体、字号、颜色、描边和位置。 |
| **04　导出视频** | 点「下一步，导出视频」，保留「压制字幕到视频」，选原文、译文或双语。点「导出带字幕视频 · MP4」，选择保存位置。完成后点「打开视频」检查成片。 |

默认流程首次还需下载约 **251 MB**。想少下载一些，可在第 2 步「高级设置 → 识别引擎」切到内置的 whisper.cpp，只需下载对应的 Tiny 模型（约 78 MB）。[切换下载源或手动安装](docs/desktop/README.md#运行环境)

**已有 SRT 或 VTT？** 在首页点「导入字幕」就能开始校对，无需识别模型。想把字幕压进视频，先导入原片，再点预览区的「导入字幕」。

## 翻译方式怎么选

| 你的需求 | 选择 | 需要注意 |
| --- | --- | --- |
| 偶尔翻一段短视频，想直接试试 | **在线翻译 · MyMemory** | 无需密钥，联网逐句翻译。匿名额度每天 5,000 字符，长片可能中途用完。 |
| 内部会议、未发布素材，或要断网使用 | **离线翻译** | 在「设置 → 翻译服务」按方向下载中文转英语或英语转中文的翻译包，按提示安装离线推理组件。目前仅支持中英互译。 |
| 访谈、课程、产品介绍，人名和术语多 | **自定义大模型** | 能参考相邻字幕和术语，适合跨句理解和统一译名。需自行配置服务。AI 校正和翻译分别请求，可能分别计费。 |

### 在线翻译能翻多长

MyMemory 按提交的**文字量**计算。举例来说，200 句字幕，每句平均 25 个字符，就接近一天的[匿名额度](https://mymemory.translated.net/doc/usagelimits.php)。[单次请求上限](https://mymemory.translated.net/doc/spec.php)为 500 个 UTF-8 字节，工作台会把过长的字幕拆开翻译再合并。网络不通、请求过快或额度用完都可能中断翻译。

- **自动中英互译**　视频语言选「自动检测」，在线翻译目标选「自动中英互译」。中文默认译成英语，英语默认译成简体中文。多种语言混说时，建议手动选定语言。
- **翻到一半报错**　预览区上方会提示原因。原文和已完成的译文会保留。恢复连接或补足额度后，点「重试翻译」只补缺失的部分，无需重新识别。

### 为什么建议先校正，再用大模型翻译

如果原声说的是「语音识别」，识别结果却写成「语音时别」，直接翻译可能把错误带进译文。**校正先处理原文，翻译再处理意思。** 例如英文里单独一句 “We reached the bank.” 有歧义。前一句提到划船，大模型可以参考这条线索，把 `bank` 译成「河岸」。在线逐句翻译看不到前一句。

1. **先给出正确写法。** 在「设置 → 文本优化」填视频主题、人名和专业术语，每行一个。已知错词可写成 `语音时别 → 语音识别`。默认的「本地整理」就能替换指定错词，整理重复口语和标点。
2. **配置大模型。** 打开「设置 → 翻译服务 → 自定义大模型」，选智谱、MiniMax、DeepSeek、通义千问、Kimi、OpenAI、Gemini 或 Claude。填入自己的 API 密钥，选择有权限使用的模型，点「测试连接」后保存。也可以点「获取模型」或手动填写模型名。
3. **按需要分别开启。** 想校正同音错字，在「设置 → 文本优化」选「AI 校正」，生成时保持「文本优化」开启。需要译文时，另开「翻译字幕」并选「自定义大模型」。两项都开时，识别完成后先优化原文再翻译。

<details>
<summary>查看大模型设置截图和费用说明</summary>

![设置中的服务商预设、密钥输入框、获取模型和测试连接按钮](docs/desktop/llm-presets.png)

预设只提供地址和候选模型，账号和额度需自行准备。测试连接会发送固定示例。AI 校正和翻译分别请求，可能分别计费。大模型根据文字判断，听不到原声。请重点试听人名、数字和否定词。需要撤销时，可在「历史」中恢复。[查看服务商预设与校正规则](docs/language.md)

</details>

> [!IMPORTANT]
> **处理私密素材时**，选「本地整理」，关闭翻译或使用「离线翻译」。即使选择了离线翻译，单独开启的「AI 校正」仍会调用大模型。在线翻译会发送待译文字，大模型还可能收到前后文、主题和术语。这些功能都无需上传音视频。

## 导出时怎么选

| 想得到什么 | 在第 4 步选择 |
| --- | --- |
| 发到社交平台，字幕始终可见，保留字体和颜色 | **压制字幕到视频** · MP4 |
| 让观众在播放器里开关字幕 | **添加可切换字幕轨** · MP4 或 MKV |
| 交给剪辑软件或上传独立字幕 | **仅导出字幕文件** · SRT 或 VTT。要保留样式选 ASS，要保留工程中的多种文字可选 JSON |

导出时可以查看进度或取消。要替换已有成片，在保存窗口确认覆盖即可，导出成功后才会替换。原视频会保留。

## 常见问题

<details>
<summary>取消识别后，怎么换模型重新生成？</summary>

等识别停止后，视频会保留在第 2 步。确认「识别模型」显示的是你想用的模型，再点「生成字幕」或「生成并翻译字幕」。新任务会使用当前设置。已取消的任务只能查看记录。识别失败的任务仍可在「高级设置 → 任务记录与恢复」中按原设置重试。

</details>

<details>
<summary>运行组件和模型存在哪？升级后需要重新下载吗？</summary>

两版默认把运行组件放在程序旁的 `components`，模型放在 `models`。例如，安装在 `D:\Caption Workbench` 时，组件目录为 `D:\Caption Workbench\components`。安装目录不可写时，安装版会暂用当前用户的应用数据目录。

从旧安装版升级后，首次检查运行环境时会自动复制版本匹配且校验通过的组件，保留旧文件，无需重复下载。在「设置 → 运行环境」查看[实际组件目录](docs/desktop/README.md#运行环境)。[更改模型存储位置](docs/desktop/README.md#更改模型存储位置)不会移动运行组件。

</details>

<details>
<summary>中文错字多，或者视频没有声音，怎么处理？</summary>

普通话视频可把「视频语言」固定为「中文」，识别结果会自动转简体。先用一小段视频试试 Small，和 Tiny 对比准确度与速度。识别模型在「设置 → 识别模型」下载。两种引擎的模型不能混用。[查看模型目录与迁移方法](docs/desktop/README.md#更改模型存储位置)

如果底部提示没有音轨或全程静音，多音轨视频可以在「高级设置 → 识别音轨」换一轨。没有人声的视频可以导入已有字幕。

</details>

<details>
<summary>能同时去掉原文和译文的标点吗？</summary>

在「校对与样式」或导出页打开「去除标点」。预览和导出同时生效，工程保留原始文字。小数点和时间里的冒号也会去掉，例如 `3.14` 会显示成 `3 14`，请在导出前核对。

</details>

<details>
<summary>中途退出怎么继续？做完一条怎么开始下一条？</summary>

生成的工程自动保存在本机。回到首页从「最近工程」继续，也可以点「打开工程」选择 `.db` 文件。请保留原视频。导出后点「制作下一个视频」，选新视频就能沿用这次的识别、翻译、样式和导出设置。[恢复处理与清理缓存](docs/desktop/README.md#恢复处理与缓存管理)

</details>

## 文件校验

本版未做代码签名。下载对应的 [安装版 SHA-256](https://github.com/wangshaojie/caption-workbench/releases/download/v0.3.5/Caption-Workbench-0.3.5-Setup-x64.exe.sha256) 或 [绿色版 SHA-256](https://github.com/wangshaojie/caption-workbench/releases/download/v0.3.5/Caption-Workbench-0.3.5-win-x64.zip.sha256)。在下载目录打开 PowerShell，运行与你下载的文件对应的那一行，核对输出与校验文件中的第一串字符是否一致。

```powershell
(Get-FileHash -Algorithm SHA256 -LiteralPath '.\Caption-Workbench-0.3.5-Setup-x64.exe').Hash
(Get-FileHash -Algorithm SHA256 -LiteralPath '.\Caption-Workbench-0.3.5-win-x64.zip').Hash
```

## 关于项目

桌面端使用 Electron 和 Vue，Python 调用 faster-whisper 或 whisper.cpp 在本机识别语音，SQLite 保存工程与修订历史，FFmpeg 负责音视频处理和导出。项目源码采用 [MIT 许可](LICENSE)，[第三方组件](docs/THIRD_PARTY.md)各有自己的许可。

[源码运行与命令行](docs/development.md) · [桌面构建](desktop/README.md) · [更新记录](CHANGELOG.md) · [反馈问题](https://github.com/wangshaojie/caption-workbench/issues)
