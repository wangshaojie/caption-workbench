# Caption Workbench 桌面端

## Windows 从源码运行

先装 Python 3.10+、FFmpeg（需要同时找到 `ffmpeg` 和 `ffprobe`）与 Node.js 22.12+。从项目根目录在 PowerShell 中运行：

~~~powershell
cd desktop
npm ci
npm start
~~~

可通过 CAPTION_PYTHON 指定解释器，其次自动识别项目根目录的 .venv，再尝试系统 Python 启动器。Windows 项目已有 .venv 时可双击根目录的 run-local.cmd 启动，模型缓存默认保存在项目的 .cache/huggingface 下。

- 首页「批量添加字幕」进入独立批量页：一次选择或拖入多个视频，按识别、文本优化、翻译和导出流程顺序处理，并为每个视频显示流程节点与实时进度。批量优化会自动覆盖原文（含高风险修改），每个视频仍保存独立工程；导出文件默认命名为 `<视频名>-带字幕.<扩展名>`，同名自动追加序号，可按需开启覆盖同名文件。
- 已有字幕：导入 SRT/VTT 或打开已有工程；选择媒体可播放、定位字幕或试听。
- 载入媒体，选择引擎、语言、音轨后直接生成字幕。有原稿时可先载入 UTF-8 TXT，按行对齐。新视频工程自动保存在 Electron 用户数据目录的 `projects` 子目录，首页按修改时间列出最近四个自动保存的工程。「打开工程」默认打开此位置。首页快捷键为 `Ctrl+I` 导入视频和 `Ctrl+O` 打开工程。
- 自动翻译出错后，在预览上方查看错误原因。点「翻译设置」可改服务地址、模型和密钥，点「重试翻译」只补缺失译文。
- 「设置 → 文本优化」管理本地识别提示和校正规则。第 2 步默认开启自动优化，识别后直接应用未标记的修改，开启翻译时接着翻译。第 3 步可手动优化已有字幕，检查标记项并试听音频。使用本地整理无需外部服务。
- 运行源码时，在项目根目录运行 `python -m pip install ".[asr]"` 安装识别依赖和简繁转换组件。中文识别结果默认转为简体。旧工程可点「更多 → 原文转简体」。
- 质检：错误可跳到对应字幕；待对齐行可手动填写实测时间。视频容器或编解码器若不能被播放器预览，可先用工具转成设备支持的 MP4；这与识别引擎支持是两回事。
- 取消识别后，调整模型或其他设置，点击「生成字幕」新建任务。已取消的任务只能查看记录。失败任务可在「任务记录与恢复」中重试，排队或挂起的任务可点「启动 / 恢复」。
- 「设置 → 翻译服务」把离线翻译（中英）和自定义大模型排在前面，在线翻译（试用）作为免密钥入口保留，可填写联系邮箱把 MyMemory 每日额度从 5,000 提高到 50,000 字符。在线翻译向 MyMemory 逐句提交待译字幕。[用量限制、数据范围与离线模型来源](../docs/language.md#翻译与校正服务)。
- 离线翻译在本机运行。源码环境的 `.[asr]` 已包含相应依赖，单独使用翻译功能可安装 `.[translation]`。Windows 轻量版在「设置 → 运行环境」安装离线推理组件，和 faster-whisper 共用。翻译包由用户按需下载。
- 点击右上角「设置 → 翻译服务 → 自定义大模型」，选择[服务商预设](../docs/language.md#大模型服务商预设)自动填写地址和模型，或手动填写兼容 Chat Completions 的服务。填好密钥后可直接测试连接，也可以点击「获取模型」。程序会向基址下的 `/models` 发起 GET 请求，完整的 `/chat/completions` 地址也可使用。输入关键词筛选模型，选中后点「保存设置」。
- 获取列表只使用服务地址和密钥，不会提交字幕或改写已保存的设置。没有本机设置时沿用 CAPTION_LLM_BASE_URL、CAPTION_LLM_MODEL、CAPTION_LLM_API_KEY。使用自定义大模型翻译会发送相关字幕及上下文。更换服务地址后需要重新填写密钥。
- 桌面端支持导出 SRT、VTT、ASS、JSON、压制字幕的 MP4 或含可切换字幕轨的 MP4、MKV。在保存窗口确认覆盖后，软件会先完成导出再替换已有文件。源视频不会被覆盖。命令行仍要求使用新文件名。

## 识别组件与 Windows 构建

Windows 轻量版包含 Python 3.12、OpenCC、NumPy、py3langid 和 whisper.cpp CPU 程序。识别模型默认选用多语言 Small（均衡），所有模型均由用户主动下载或指定。识别页可一次准备所需的引擎和模型。选择「设置 → 识别模型」也可以单独下载其他模型，点击「设为默认」并保存。

| 按需安装 | 首次下载量 | 触发位置 |
| --- | --- | --- |
| FFmpeg 与 FFprobe | 91.2 MB | 选择媒体后点击「安装并导入」 |
| 离线推理组件 | 24.5 MB | 「设置 → 运行环境」，供离线翻译和 faster-whisper 共用 |
| faster-whisper | 82.0 MB，含离线推理组件 | 识别页或「设置 → 运行环境」 |
| Tiny | faster-whisper 78.2 MB，whisper.cpp 77.7 MB | 识别页或「设置 → 识别模型」 |

组件的 Windows x64 文件名、仓库路径、长度和 SHA-256 固定在 [components.json](../caption_workbench/components.json)。安装时只读取清单指定的 wheel 文件，按组校验和试运行后启用。每组使用独立版本目录。用「设置 → 运行环境 → 组件目录与手动安装」可以取到当前缺少的组件链接，离线文件放在组件根目录下的 `offline`。

安装版和绿色版默认使用程序旁的 `components`。安装版检查运行环境时，会将旧用户目录中当前版本的完整组件复制到新目录，按文件清单和大小校验，保留原文件且不覆盖已有组件。安装目录不可写时，安装版会暂用 Electron 用户数据目录下的 `components`。源码版默认使用项目的 `.cache/components`。详见[使用说明](../docs/desktop/README.md#运行环境)。

仅开发测试时，在 `desktop` 执行 `npm run prepare:tiny` 可从下载目录或 Hugging Face 本地快照准备 Tiny。也可执行 `npm run prepare:tiny -- "D:\models\faster-whisper-tiny"` 指定已有的本地文件夹。脚本只校验并复制本地文件。生成的 `resources/models/faster-whisper-tiny` 不提交到 Git，两个 Windows 发布配置均排除此目录。

### 发布前检查

普通开发仍可使用上述环境。下面是针对 Windows x64 分发的额外准备。

1. 在项目根目录用 CPython 3.12 x64 创建独立 `.venv`。用该环境执行 `python -m pip install -r desktop/windows-requirements.txt`。也可用 `CAPTION_PYTHON` 指定已准备好的虚拟环境解释器。版本清单只用于 Windows 构建。
2. 按下文说明准备 whisper.cpp CPU 程序。无需预下载任何识别模型或 FFmpeg。
3. 在 desktop 中执行 `npm.cmd run prepare:vc`。首次从微软获取约 3.4 MB 的 x64 组件包，按 [vc-redist.json](vc-redist.json) 校验组件包、8 个 DLL 的 SHA-256 和文件架构。文件保存在 `resources/vc-redist/<版本>/x64`，不提交到 Git。校验通过后可以离线复用。
4. 在 desktop 中执行 `npm.cmd ci`、`npm.cmd test`、`npm.cmd run build`，最后执行 `npm.cmd run release:check`。build 仅构建界面。release:check 核对两份构建配置、基础引擎版本、Visual C++ 运行库、依赖和 whisper.cpp，列出各组组件下载量，不生成 Windows 发布文件。

离线构建机可复制上述已校验的资源目录，或将 `CAPTION_VC_REDIST` 指向 Visual Studio 的 `VC/Redist/MSVC/<版本>/x64` 目录。后者会验证微软签名、统一的 14.x 文件版本和 x64 架构。每个 DLL 应只有一份，包含 CRT 和 OpenMP，不能使用 Windows 系统目录。

### 正式构建时

明确准备生成成品时，选择 `npm.cmd run release:zip` 或 `npm.cmd run release:installer`。输出目录为项目根目录的 release，包含对应文件的 SHA-256 校验值。两个命令均关闭自动上传。

两个构建命令都会先执行 `prepare:vc`。构建钩子将当前源码的 caption_workbench、标准库和基础依赖写入 resources/runtime。Visual C++ DLL 随各自的可执行程序放在 `resources/runtime/python` 和 `resources/whisper.cpp/win32-x64`，构建时核对两份副本并检查 Python 实际加载的 DLL 路径。应用启动时核对所需文件和字幕引擎版本。发布前还需核对[第三方材料](../docs/THIRD_PARTY.md)，在未预装开发工具和 VC++ 运行库的干净电脑上分别测试解压版和安装版，覆盖离线启动、首次安装组件和断网后再次使用。

默认引擎使用 SYSTRAN 转换的 [Whisper 模型](https://huggingface.co/Systran/faster-whisper-small)。五个多语言模型的仓库版本、字节数和内容摘要记录在 `asr-catalog.json`。更新清单时固定仓库提交，使用 Git 文件对象 ID 和大文件 SHA-256。应用下载完成并校验后自动使用，标准安装包可以排除模型缓存、测试工程和开发环境。

### 模型存储位置与发布方式

「设置 → 识别模型」显示当前模型根目录。点击「更改目录」或「恢复默认目录」，选择是否迁移，保存后立即生效。打开手动安装说明可查看当前引擎的完整路径。按下「打开模型目录」可创建并打开该子目录。

| 运行方式 | 默认模型根目录 | 目录设置 |
| --- | --- | --- |
| 源码运行 | 项目下的 `.cache/huggingface/models`，已设置 `HF_HOME` 时使用 `HF_HOME/models` | 用户数据目录下的 `dev-model-storage.json` |
| Windows 单文件绿色版 | [electron-builder 的 portable 启动器](https://github.com/electron-userland/electron-builder/blob/master/packages/app-builder-lib/templates/nsis/portable.nsi) 提供的 `PORTABLE_EXECUTABLE_DIR` 下的 `models` | 外层程序旁的 `caption-model-storage.json` |
| Windows 解压绿色版 | 含 `portable.flag` 的程序目录下的 `models` | 程序旁的 `caption-model-storage.json` |
| 安装版 | 当前安装目录下的 `models`，不可写时回退到用户数据目录下的 `models` | [Electron 用户数据目录](https://www.electronjs.org/docs/latest/api/app#appgetpathname) 下的 `model-storage.json` |

当前提供解压绿色版 ZIP 和 NSIS 安装版的构建配置。绿色版请保留可执行文件旁的 `portable.flag` 标记。选择程序目录内的文件夹时记录相对路径，移动整套程序后仍能找到模型。选择外部盘符会记录绝对路径。上述规则只控制模型和目录偏好。

迁移会把两个引擎的完整模型、离线翻译包及可用的本地快照按清单复制到新目录，核对文件大小与摘要，保留原文件供其他程序和旧任务使用。跳过开发测试资源和无关文件。取消或失败时保留原目录设置。安装版在默认位置还会查找旧版用户数据目录下的 `models` 和 `HF_HOME/models`。卸载程序默认保留安装目录下的 `models`；卸载时勾选「删除个人文件」并确认后，会一并删除模型、运行组件、用户数据，以及自定义模型/缓存目录中由本应用管理的文件。模型根目录下各子目录的用途如下。

- faster-whisper 使用 `<模型根目录>/faster-whisper/<型号>/`。文件名与大小须符合 `asr-catalog.json`。保留对旧的 `faster-whisper-<型号>-<版本>` 文件夹和 Hub 快照的兼容。
- whisper.cpp 使用 `<模型根目录>/whisper.cpp/ggml-<型号>.bin`。多语言模型清单固定在 `whisper-cpp-catalog.json`，文件来自 [ggerganov/whisper.cpp](https://huggingface.co/ggerganov/whisper.cpp/tree/main)。同名的两个引擎模型互不替代。首次启动不下载 GGML 模型。
- 离线翻译包直接放在 `<模型根目录>/translation/`，保留 `.argosmodel` 文件名，无需解压。
- 桌面下载会验证文件长度及 SHA-256 或 Git 对象摘要，完成后才放入目标位置。手动安装后，点击「刷新」检查目录结构、文件名与大小，手动选择本地模型的优先级最高。

在 Windows x64 上，从项目根目录用 PowerShell 执行 `& .\desktop\prepare-whisper-cpp.ps1` 准备 CPU 运行程序。脚本将 [whisper.cpp b5907 发布包](https://github.com/ggml-org/whisper.cpp/releases/tag/b5907) 与许可放入项目的 `.cache`，核对 SHA-256 后只提取 CLI、依赖库及许可至 `desktop/resources/whisper.cpp/win32-x64`。源码开发时优先使用 `CAPTION_WHISPER_CLI` 或 PATH 中的程序，其次查找随附的 CPU 版本。Windows 成品固定使用随附的 CPU 版本。其他平台需提供可执行的 `whisper-cli`。

## 开发验证

在 Windows 上，将 `$env:NSISDIR` 指向包含 `makensis.exe` 的 NSIS 根目录，在 `desktop` 中运行 `.\smoke-install-paths.ps1`。脚本在项目的 `.cache` 下单独测试安装步骤，检查「为所有用户安装」时新建的 `models` 和 `components` 是否允许安装账号写入，以及重装时是否保留已有目录的权限和文件。

构建界面后，使用 Playwright 运行 `node smoke-light.cjs`。指定 `CAPTION_TEST_WHEEL` 为媒体组件 wheel 的路径、`CAPTION_TEST_CPP_TINY` 为本地 ggml-tiny.bin 路径，可离线测试手动安装及 whisper.cpp。另一种测试方式是只设置 `CAPTION_TEST_COMPONENT_NETWORK=1`，在线下载约 251 MB 的媒体工具、faster-whisper 及 Tiny，测试首次安装、识别和导出。测试使用独立配置和临时目录，结束后清理。

用 `CAPTION_TEST_TRANSLATION_DIR` 指定离线翻译包目录，再运行 `node smoke-translation.cjs` 测试识别、翻译、停止、续译与双语视频导出。需要 Playwright、FFmpeg 及 `prepare:tiny` 生成的开发资源。额外设置 `CAPTION_TEST_TRANSLATION_NETWORK=1` 会向 MyMemory 查询固定示例 Hello world，并下载英语转中文测试包。测试采用独立配置。

`npm test` 检验模型下载、媒体请求、模型列表和设置保存。`npm run build` 检查 TypeScript 并构建生产资源。另有可选的 `smoke-electron.cjs` 原生集成验收。它用 Playwright 启动 Electron，使用 FFmpeg 生成真实媒体，跑通预览、定位字幕、导入、编辑、简体转换、质检和导出。安装 Playwright 后执行 `node smoke-electron.cjs`。准备好 Tiny 后设置 `CAPTION_TEST_BUNDLED=1`，可在隔离的空缓存中验证默认模型、离线识别和视频导出。Linux 无桌面时可设置 `CAPTION_HEADLESS=1`，并以 `CAPTION_PLAYWRIGHT` 指定已经安装的 Playwright 包路径。
