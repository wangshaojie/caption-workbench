# 音视频与本地识别

- Windows 轻量版通过「设置 → 运行环境」安装 FFmpeg 和 FFprobe。源码版与命令行可通过 PATH 或 CAPTION_FFMPEG、CAPTION_FFPROBE 指定这两个程序。硬字幕需要带 libass、libx264 和 AAC 的 FFmpeg。
- 默认识别适配器依赖 faster-whisper：运行 python -m pip install faster-whisper。CPU 默认 int8；CUDA 默认 float16（需安装与 CTranslate2 版本兼容的 CUDA 组件）。
- 桌面端默认选用 Tiny，首次可在生成页准备识别引擎和模型，也能在「设置 → 识别模型」手动下载。命令行和 Python API 省略模型参数时只查找本地 Tiny，显式指定模型名称（如 small）时可按需下载。程序接口的 local_files_only=True 可阻止模型下载。识别在本地进行，不上传媒体。将标准 WAV 直接转为识别器需要的 PCM 数组，其他输入先用 FFmpeg 转为同格式。
- 桌面版可在「设置 → 识别模型 → whisper.cpp」下载 GGML 模型，或按[手动安装说明](desktop/README.md#手动安装识别模型)放置。Windows x64 桌面版可使用随附的 CPU 运行程序。独立命令行需安装支持 --output-json-full 的 whisper-cli，或用 CAPTION_WHISPER_CLI 指定可执行文件，模型参数传实际 GGML 文件路径。输入为 16kHz PCM WAV。若需要该引擎的 VAD，另准备 VAD 模型并设置 CAPTION_WHISPER_VAD_MODEL。原生 JSON 返回的是 token 时间戳，不保证自然语词边界。
- 抽取支持选择音轨和毫秒片段。硬字幕输出 MP4（重新编码）；软字幕可嵌入 MP4 或 MKV，不重编码音视频，但成片容器须兼容现有编码。MP4 的可选字幕轨不保留 ASS 高级样式。烧录不隐式重排媒体方向或宽高比。
- 只接受本地文件。导出在目标目录中生成临时文件，已存在的同名输出会被保留。Windows 使用独占重命名，其他系统优先使用硬链接，文件系统不支持时独占创建后复制。
- 识别工程记录媒体路径、大小、修改时间和音轨。重新定位素材时先执行 `python -m caption_workbench media-link 工程.db 视频.mp4`，确认选片正确后加 `--bind --audio-track 1` 关联第二轨。旧版没有文件标识的工程按已记录路径核对。
- `burn` 默认使用识别音轨，`--audio-track` 从 0 编号。加 `--all-audio` 保留其他音轨并将所选轨设为默认。硬字幕和可切换字幕均支持这两个选项。
- 跨平台中文字库会影响烧录效果；机器须有 FFmpeg/libass 可用的中日韩字体。
