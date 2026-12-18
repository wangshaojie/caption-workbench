# 源码运行与命令行

普通用户可以从[项目首页](../README.md)下载 Windows 安装包。以下操作面向希望从源码运行、参与开发或批量处理字幕的用户。

## Windows 源码启动

需要 Python 3.10+、Node.js 22.12+ 和 FFmpeg/FFprobe。把 FFmpeg 的 bin 加入 PATH。在解压后的项目根目录打开 PowerShell，运行以下命令。

~~~powershell
python --version
ffmpeg -version
python -m pip install ".[asr]"
Set-Location desktop
npm.cmd ci
npm.cmd start
~~~

仅手工编辑字幕时不需要安装 ASR，也不需要 API 账号。首次安装依赖和在线模型名称对应的模型需要下载。桌面会优先识别项目根目录的 .venv。Windows 桌面端优先使用同一环境的 pythonw.exe 在后台执行，找不到虚拟环境时尝试 pyw -3、py -3 和 python。如果识别依赖装到了其他虚拟环境，设置 CAPTION_PYTHON 为该环境的 python.exe，再启动桌面。可在 PowerShell 中执行 `$env:CAPTION_PYTHON = "C:\your-env\Scripts\python.exe"`。macOS/Linux 从项目根目录改用 python3，并在桌面目录运行 npm ci、npm start。

也可在准备好 Python、FFmpeg 和 Node.js 后双击 run-desktop.cmd 启动。源码版会识别本机环境和已缓存的模型。默认使用 Tiny，可以在「设置 → 识别模型」手动下载，或在第 2 步「高级设置」选择本地模型目录。

「设置 → 识别模型」按 **faster-whisper** 和 **whisper.cpp** 分组。选中引擎分类后可点击「下载」，完成后点击「设为默认」并保存即可同时选择引擎与模型。第 2 步只列出当前引擎可用的模型，临时选择不会改写默认模型。

「模型存储位置」显示两个引擎共用的根目录。开发版默认使用项目下的 `.cache/huggingface/models`，绿色版和安装版默认使用程序旁的 `models`。安装目录不可写时，安装版会提示并改用用户数据目录。旧版默认目录中的模型仍可直接使用。可[更改目录、迁移已有模型或恢复默认目录](desktop/README.md#更改模型存储位置)，保存后生效。

自行下载时，点击「手动安装说明」选择型号，再点击「打开下载页」和「打开模型目录」。以 Small 为例，faster-whisper 的文件放入该目录下的 `small` 文件夹，whisper.cpp 的 `ggml-small.bin` 直接放进该引擎目录，最后点击「刷新」。参见[放置示例](desktop/README.md#手动安装识别模型)。

### 可选的环境变量

- CAPTION_PYTHON：桌面所用 Python 解释器。
- CAPTION_FFMPEG / CAPTION_FFPROBE：媒体可执行文件路径。
- `CAPTION_LLM_BASE_URL`、`CAPTION_LLM_MODEL`、`CAPTION_LLM_API_KEY` 用于自定义大模型。在线翻译和离线翻译均不需要这些配置。

## CLI 样例

在项目根目录运行。以下样例无需模型、FFmpeg、API 或 GPU。

~~~powershell
python -m caption_workbench import demo.db examples/sample.srt
python -m caption_workbench show demo.db
python -m caption_workbench qc demo.db --duration-ms 5500 --max-cps 12
python -m caption_workbench export demo.db demo.vtt
python -m caption_workbench align alignment.db examples/script.txt examples/words.json
python -m caption_workbench qc alignment.db
~~~

`simplify` 可将原文转为简体。`export` 和 `burn` 可加 `--strip-punctuation` 去除标点。

对齐样例会留下 1 条刻意未录入音轨的旁白。未匹配行用 resolve PROJECT LINE START_MS END_MS 手工补入真实时间。确认省略时显式使用 export --allow-pending。字幕常用格式以扩展名区分。导出文件已存在时需换文件名。质检退出码 0 表示无硬错误（可能有警告）。2 为发现硬错误。1 为输入或运行失败。

### 实际识别、审阅和导出

~~~powershell
python -m caption_workbench jobs jobs.db add episode.db input.mp4 --model small --language zh
python -m caption_workbench jobs jobs.db run JOB_ID
python -m caption_workbench jobs jobs.db get JOB_ID
python -m caption_workbench export episode.db episode.srt
python -m caption_workbench burn episode.db input.mp4 episode-hard.mp4
python -m caption_workbench burn episode.db input.mp4 episode-soft.mp4 --soft
~~~

JOB_ID 替换为 add 返回的 id。选区重识别以现有工程为目标，提供 --start-ms、--end-ms。失败的任务使用 jobs retry 后再次运行 jobs run。已取消的识别任务不能重试，请使用 jobs add 按当前参数创建新任务。任务数据库旁有 .artifacts 目录，保留音频和原始识别结果以便续跑。没有任务运行且不再需要重试时方可清理。可使用 --engine whisper.cpp --model 本地GGML模型路径切换识别引擎。中文等非纯英文素材请选多语言模型。

### 语言和版本

~~~powershell
python -m caption_workbench edit demo.db CUE_ID --text "The river runs through the city." --lang en
python -m caption_workbench language demo.db translate --lang en --resume
python -m caption_workbench language demo.db translate --lang en --variant dubbing
python -m caption_workbench layout demo.db --width 40 --lang en
python -m caption_workbench history demo.db
python -m caption_workbench restore demo.db 1
~~~

CUE_ID 替换为 show 返回的字幕 ID。语言命令可重复传 --id、用 --glossary terms.json 指定术语库。手工改配音稿加 edit --lang en --dubbing --text。恢复旧版会追加新版本，历史不会删除。JSON 保留所有轨道、词级输入的识别原稿另存于任务目录。

## 边界

- 不含自动说话人分离、声音克隆、平台下载或多人协作。配音功能处理的是文案，不生成音轨。
- 原稿匹配基于 ASR 词时间戳，不是音频强制对齐。重复句、多人重叠和稿音不一致时仍需要试听。超过 150000 个归一化字符需分节。长稿无法定位的段落会标待校对。VTT 导入不保留复杂样式。
- 预览依赖 Electron 支持的编解码器。FFmpeg 支持并不代表 Chromium 能直接预览该文件。项目和任务库应放本地盘。
- MIT 不覆盖独立安装的运行时、FFmpeg、模型和字体，分发二进制前请另外核对。

## 验证

~~~powershell
python -X utf8 -m unittest discover -s tests -v
Set-Location desktop
npm.cmd test
npm.cmd run build
~~~

测试使用合成素材和模拟语言服务。识别测试支持 CAPTION_TEST_WHISPER_MODEL 指定本地模型，默认缺模型会跳过该项。Windows/Linux CI 配置在源码中。

详见[验收记录](verification.md)、[更新记录](../CHANGELOG.md)和[Windows 运行组件](THIRD_PARTY.md)。在准备好本地资源的 Windows x64 环境中，可从 desktop 运行 `npm.cmd run release:check`，进行[发布前检查](../desktop/README.md#发布前检查)。该命令不会生成 Windows 发布文件或上传内容。
