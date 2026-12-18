# 字幕语言处理

## 自动优化与手动校对

「设置 → 文本优化」中的主题和术语保存在本机偏好中。生成和局部重识别时，会取主题与规范写法中前 200 字以内的完整条目作为识别提示，并在本机任务记录中保留。提示即使在未开启识别后优化时也会生效。只填与本期视频相关的词，避免模型把不相关的专名带入字幕。提示不能保证识别正确。

桌面端第 2 步的「文本优化」默认开启，关闭后会记住选择。整段识别完成后自动应用未标记的修改，无需弹窗确认。如果同时开启翻译，程序会等优化结束后再翻译。校正服务请求失败时会提示原因，保留识别原文并按原设置继续翻译。打开已有工程、导入字幕和局部重识别不会触发自动优化。

- 本地整理无需联网。按最长匹配替换显式错词，尝试补足中文标点，可以关闭口语精简。独立的术语如 `OpenAI` 可提示正确大小写，`威斯珀 → Whisper` 指定误写替换。每行一个，最多 60 行。
- AI 校正通过「翻译服务」发送待处理文字、每句前后各两句、主题和规范写法。锁定句可能出现在前后文中，但不会被改写。仅启用翻译时不会额外运行校正。校正与翻译分别请求，可能分别计费。
- 常见数字、否定词有变化或与预期文本相差较大的句子会被标记，自动优化时保留原文。在校对页手动点击「文本优化」可以预览和选择修改，标记项默认不勾选。提示无法发现所有语义错误。保存时会检查工程版本，一次优化的所有修改只生成一条历史记录。已有译文与配音稿保留并提示复核，时间与锁定句保持不变。

## 翻译与校正服务

识别原文、忠实翻译和口语配音稿是三个字段。修订原文不会覆盖已存在的译文；修订译文不会覆盖配音稿，旧版会标为待复核。只有所选且未锁定的字幕会被改写。模型不能改时间或创建字幕，结构、字幕 ID、非空文本、术语规则由程序验证。

在「设置 → 翻译服务」选择默认方式。识别时和校对页的「更多」也可以切换。翻译开关默认关闭。在线翻译的「自动中英互译」优先使用语音识别得到的语言。导入字幕或打开缺少识别记录的旧工程时，会在本机用 py3langid 检测开头一段字幕。也可以手动指定语言。

- 在线翻译调用 [MyMemory 的 GET 接口](https://mymemory.translated.net/doc/spec.php)。每次只提交待译文本和语言方向，不附带大模型地址、密钥、音视频、时间轴、术语或邻近字幕。文本位于 HTTPS 请求的查询参数中，敏感内容请选离线翻译。[匿名额度](https://mymemory.translated.net/doc/usagelimits.php)每天 5,000 字符，单次最多 500 个 UTF-8 字节。超长字幕会拆分请求再合并，保留时间轴。在线额度不足时停止，已完成的句子保留。
- 离线翻译按方向读取 [Argos Translate](https://www.argosopentech.com/) 1.9 翻译包。程序按清单校验 SHA-256，使用 SentencePiece 分词，使用 CTranslate2 在 CPU 上推理。无需安装 Argos 应用。两个包中的说明标明原始模型来自 Jörg Tiedemann 与 Santhosh Thottingal 的 OPUS-MT（2020），原始模型许可为 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。[中文转英语](https://argos-net.com/v1/translate-zh_en-1_9.argosmodel)和[英语转中文](https://argos-net.com/v1/translate-en_zh-1_9.argosmodel)均按需下载，缺少文件或校验失败会中止，不会切换到在线服务。
- 自定义大模型用于上下文翻译、AI 校正和口语配音稿。支持兼容 Chat Completions 的地址和模型。地址可填 `https://provider.example/v1` 或以 `/chat/completions` 结尾的完整请求地址。远程地址要求 HTTPS，本机环回地址支持无密钥 HTTP。密钥从 `CAPTION_LLM_API_KEY` 读取，不写入项目或命令参数。大模型接收相关文字与设定范围的上下文。AI 校正可以和离线翻译同时开启，此时校正仍会访问大模型。

### 大模型服务商预设

在「设置 → 翻译服务 → 自定义大模型」选择服务商，软件会填好服务地址和一个推荐模型。填写该站点的 API 密钥，点「测试连接」后保存。只使用 AI 校正时，也可以在「翻译服务」下方展开「配置大模型」。

预设包含服务地址和模型名。软件不附带云端模型文件、密钥或服务额度。下表列出对应的官方接口说明，实际可用模型以账号权限为准。

| 服务商 | 默认选择的模型 |
| --- | --- |
| [智谱 AI](https://docs.bigmodel.cn/cn/guide/develop/openai/introduction) | [glm-4.7-flash](https://docs.bigmodel.cn/cn/guide/models/free/glm-4.7-flash) |
| [MiniMax 国内站](https://platform.minimaxi.com/docs/api-reference/text-openai-api) 和 [MiniMax 国际站](https://platform.minimax.io/docs/api-reference/text-openai-api) | MiniMax-M3.1-Flash |
| [DeepSeek](https://api-docs.deepseek.com/zh-cn/) | deepseek-flash |
| [通义千问 · 阿里云百炼北京地域](https://help.aliyun.com/zh/model-studio/compatibility-of-openai-with-dashscope) | [qwen3.8-flash](https://help.aliyun.com/zh/model-studio/models) |
| [Kimi · 月之暗面](https://platform.kimi.com/docs/get-api-key) | kimi-k3.1-pro |
| [OpenAI](https://developers.openai.com/api/docs/models/gpt-5.4-mini) | gpt-5.4-mini |
| [Google Gemini](https://ai.google.dev/gemini-api/docs/openai) | gemini-4-hydrogen |
| [Anthropic Claude](https://platform.claude.com/docs/en/api/openai-sdk) | [claude-haiku-5-5](https://platform.claude.com/docs/en/models/haiku-5-5/overview) |

点击「语言模型」可查看同一服务商的其他预设，也可手动输入名称。「获取模型」会用当前地址和密钥查询在线列表，获取失败时仍可使用预设。更换地址时会清空正在输入的密钥。保存设置后仅保留当前服务的配置。其他兼容服务可选择「自定义地址」后手动填写。

### CLI 选择翻译方式

默认保留 `--provider llm`，显式指定 `online` 才会访问 MyMemory。省略 `--source` 会自动检测原文语言。`--model-dir` 指向直接包含翻译包的目录。

~~~powershell
python -m caption_workbench language demo.db translate --provider online --source zh --lang en --resume
python -m caption_workbench language demo.db translate --provider offline --model-dir "D:\字幕模型\translation" --source en --lang zh --resume
~~~

### 术语与续译

- 大模型的术语表支持 UTF-8 JSON 对象（原文到目标写法）或第一行是 source,target 的 UTF-8 CSV。匹配到的术语是硬约束；服务商未保留时，该批不提交。纠错用术语表的目标列应为源语言中的规范写法。
- 翻译记忆保存在工程旁的 SQLite 文件中。在线、离线和自定义大模型之间不共享结果，在线和离线记忆也区分原文语言。记忆包含处理过的文本，请像工程一样保管。
- 每批验证通过的译文都会写入翻译记忆。完成、停止或服务报错时，将已经完成的改动合并为一个工程版本，保留期间手工修改或锁定的内容。意外退出后，用相同服务与设置继续时可复用已保存的译文。尚未写入记忆的请求可能再次计费。
- 点「重试翻译」或使用 `--resume` 可跳过目标语言已有译文。切换方式后可继续补缺，也可在「更多」中取消只补缺失译文，重新翻译全部未锁定的字幕。停止时会等待当前请求或推理结束，刚完成但还未验证的批次不会提交。
- 规则断句：使用 ASR 各词原始时间，按语句标点、停顿及行长合并。超过阈值但不能不重叠地拆开时保留原段，后续由质检提醒或人工校对。
