# Windows 运行组件

本表记录当前准备环境。源码不包含下载的模型、解释器和媒体程序。若更换组件，公开发布前应重新核对版本、许可原文、再分发条件和相应源码材料。

| 组件 | 版本或来源 | 材料或存放位置 |
| --- | --- | --- |
| Electron | 45.7.0 | Electron 和 Chromium 的许可文件由构建工具保留 |
| Vue、Lucide Vue Next | 3.5.18、0.525.0 | runtime/licenses 下的原始 LICENSE |
| CPython | 3.12 x64，本机 3.12.13 | runtime/python/LICENSE.txt |
| Microsoft Visual C++ x64 | 默认使用 14.53.37101.0 的 CRT 和 OpenMP 正式版。微软来源地址、组件包和 8 个 DLL 的 SHA-256 见源码 desktop/vc-redist.json | 随各自的程序放在 runtime/python 和 whisper.cpp/win32-x64 |
| 基础 Python 依赖 | runtime/windows-requirements.txt，含 OpenCC、NumPy、py3langid | 保留安装包提供的 dist-info 与许可文件 |
| 推理及识别依赖（按需） | CTranslate2、SentencePiece、faster-whisper、PyAV、ONNX Runtime 等，文件名和 SHA-256 见 caption_workbench/components.json | 组件目录下 inference 和 asr 各版本中的 dist-info 与上游提供的许可文件 |
| FFmpeg、FFprobe（按需） | [ffmpeg-binaries 1.1.0](https://pypi.org/project/ffmpeg-binaries/1.1.0/) 中的 Gyan 6.0 essentials 静态版，随附说明标记为 GPL v3，[对应提交](https://github.com/FFmpeg/FFmpeg/commit/ea3d24bbe3) | 组件目录下 media 版本文件夹内的 LICENSE、README.txt |
| whisper.cpp | [b5907 Windows x64 CPU](https://github.com/ggml-org/whisper.cpp/releases/tag/b5907) | whisper.cpp/win32-x64/LICENSE.txt |
| 多语言模型（按需，默认 Small） | [Systran/faster-whisper-small](https://huggingface.co/Systran/faster-whisper-small/tree/536b0662742c02347bc0e980a01041f333bce120)（同时从魔搭 ModelScope 的 Systran/faster-whisper-small 镜像下载）或 [whisper.cpp GGML](https://huggingface.co/ggerganov/whisper.cpp/tree/5359861c739e955e79d9a303bcbc70fb988958b1)；Tiny、Base、Medium、Large v3 清单见目录文件 | 固定版本和文件摘要见 desktop/asr-catalog.json 与 desktop/whisper-cpp-catalog.json |

## 公开发布前的人工核对

- 对照[微软再分发清单](https://learn.microsoft.com/en-us/visualstudio/releases/2026/redistribution)和实际使用的 Visual Studio 或 Build Tools 许可，核对分发资格及条件。保留 DLL 原始内容，不分发调试版。采用[应用本地部署](https://learn.microsoft.com/en-us/cpp/windows/choosing-a-deployment-method)时，维护者需随应用更新运行库。若使用其他版本，更新上表并核对对应版本的许可和清单。
- 逐项核对上表及其二进制依赖。现有 Python 环境中 CTranslate2、SentencePiece、Tokenizers 的安装记录没有单独的 LICENSE 文件。另行核对并补齐对应版本的许可和声明，包含 Tiny 模型、Silero VAD、OpenCC 字典及本机运行库。
- 按实际 FFmpeg 构建核对依赖和对应源码的提供方式，保留构建信息。上游提交链接仅用于定位版本。
- 其余识别模型和离线翻译包由用户按需获取。在线翻译与自定义大模型会把待处理内容发送到所选服务。详见源码中的 docs/language.md。

本地检查只验证运行资源和配置，不代替发布前的许可审查。
