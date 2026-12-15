# SØNICIDE 填词工作流设计

状态：第一阶段文本工作流已开发；在线依赖安装、真实词典验证和第二阶段待完成，详见 [实现记录](IMPLEMENTATION.md)。依据：根目录 ORIGIN.md、CORE.md。整理日期：2026-11-18。

## 1. 目标与边界

建立以 Codex CLI 为创作入口、Python 为可复现检查工具、人工跟唱为最终审核的逐段填词工作流。核心是旋律约束下的再创作，以及出现问题时主动进行跨语言发音适配替换。

第一阶段覆盖文本、人工音乐标注、候选比较、局部替换、反馈与版本保存、JSON/CSV/Markdown 交换。支持英文、中文和自然混合表达，不预设语言比例，不要求每首歌直接呼应 BREAK THE SILENCE。

第二阶段再增加音频、人声分离、时间轴、MIDI/MusicXML、可视化；音频入口须支持音乐平台分享链接，Spotify 明确列入支持范围，其他首批平台待用户指定。第一阶段预留来源模型，音频获取与分析仍属第二阶段。第一阶段不建设 Web 界面、不接飞书在线 API；Markdown 报告应便于整理到飞书。

用户已要求开始开发；当前实现以第一阶段为范围，平台音频功能仍按第二阶段执行。

默认创作单位为一个段落，修改单位为句子。四名成员可记录演唱人及不同跟唱反馈，但 MVP 不自动分配声部或编舞。

## 2. 系统分工

```mermaid
flowchart LR
    U[用户：歌词、标注、跟唱反馈] --> S[Codex / sonicide-lyrics-fitting Skill]
    S --> G[A/B/C 创作与 A–F 替换]
    S --> C[Python CLI]
    G --> C
    C --> P[发音特征与约束检查]
    P --> R[比较报告：事实、风险、缺失信息]
    R --> U
    C --> D[本地 JSON 项目与版本记录]
    D --> E[Markdown / CSV 导出]
```

- Skill：理解原文情绪、叙事与旋律约束；创作英文优先 A、中文优先 B、混合 C；解释取舍；只修改指定句子及必要衔接。
- Python：解析和验证输入，提取可追溯的发音信息，检查已知约束，管理版本与反馈。自动检查不能设为“人工通过”。
- 用户：确认音乐标注、发音选择、实际换气及跟唱效果，选择最终版本。

本轮实施采用“Codex/Skill 生成，Python 导入检查”；独立模型 API 用 provider 接口扩展，不默认引入 API Key 或外部服务依赖。

## 3. 核心数据模型

Pydantic 模型生成 JSON Schema；UTF-8 JSON 是权威存档。使用稳定 ID、schema_version、项目 revision，禁止靠行号或 A/B/C 标签定位历史版本。

| 模型 | 主要字段及约束 |
|---|---|
| SongProject | id、title、schema_version、revision、sections、项目级配置 |
| Section | id、名称、情绪/叙事摘要、line_ids、相邻句风格与韵脚说明 |
| LyricLine | id、日文原文、可选起止秒数、语义说明、constraints、candidate_ids、final_candidate_id |
| MelodyConstraints | version、可选 target_slot_count、slots、notes、人工确认范围；未知字段为 null，不用 0 代表未知 |
| VocalSlot | id、可选 onset/duration、节拍重度、允许的发音数范围、长音提示、来源及确认状态 |
| Note | id、可选音高、起点、时值；不要求第一阶段必须有 notes |
| Candidate | id、line_id、family A/B/C、text、parent_id、替换策略列表、修改原因、生成来源 |
| PronunciationVariant | token 与字符偏移、语言、候选读音、音素/拼音、音节核与重音、选择来源 |
| Alignment | candidate_id、约束版本、音节到槽位/音符映射、连音/拖音/弱读标记、人工确认状态 |
| Finding | code、句子/音节位置、结论类别、证据来源、原因、缺失前提、建议、规则版本 |
| SingingFeedback | candidate_id、约束版本、结果、自由文本、结构化问题标签、可选演唱人/时间 |
| ReviewEvent | 类型、对象 ID、父版本、修改原因、时间；包含通过、重开、选择最终版等动作 |
| MusicSource | id、平台、规范化分享链接、track_id、可选曲名/艺人/ISRC/时长、元数据来源、解析能力与状态；第一阶段可记录链接 |
| AudioAsset | id、source_id、独立音频来源、缓存路径、内容哈希、真实解码时长/采样率、版本描述、整曲/片段及时间偏移、与曲目关联的确认状态；第二阶段使用 |

### 3.1 音节、槽位、音符分开建模

- 音节是发音单位；英文从元音核识别计数，中文从所选读音产生，不从汉字数直接推导旋律映射。
- 槽位是一次发声的时间位置，可跨多个音符；音符是旋律事件。日语 mora 不自动转换成目标槽位。
- 用 Alignment 显式表达一字多音、连音和压缩；普通情况下可生成“一音节对一槽位”的临时方案，但必须标为假设。
- target_slot_count 只有人工提供数量时也可使用；此时只能做数量比较，不能推断强拍、时值或声调走势。
- 默认一音节一槽位的数量差是确定性算术结果，但“差不为零”只表示需要修改或显式演唱映射，并不证明不可唱。
- 多读音且未选择时报告已知数量可能值；有未知词时数量不完整，不能给出虚假的精确总数。

### 3.2 证据与判断分别记录

证据来源：`acoustic` 实际声学数据、`dictionary` 词典、`annotation` 人工标注、`rule` 规则推断、`llm` 生成内容。每项记录来源标识、依赖版本和适用范围。

结论类别：`deterministic` 确定性规则、`heuristic` 风险、`missing_information` 前提不足、`human_confirmation` 人工结论。

例如“该词词典重音为 01”是词典信息，“该重音与当前强拍映射可能冲突”是启发式提示，“该句已通过某成员跟唱”是人工结论，三者不可互相替代。

## 4. 发音分析与检查

处理顺序：保留原始文本 → 带偏移的语言片段切分 → 各语言读音候选 → 人工覆盖 → 音节特征 → 映射验证 → 风险检查。

| 能力 | MVP 做法 | 限制与输出 |
|---|---|---|
| 英文音节与重音 | CMU 词典 ARPAbet 元音核、0/1/2 重音；保留多读音 | 单词重音不等于句重音；不默认选择最有利于槽位的读音 |
| 英文未知词 | 自定义读音词典；可选规则估计 | 专名、缩写、数字读法需确认；估计单列，不能当已知事实 |
| 中文拼音声调 | pypinyin 词组上下文、声母/韵母/TONE3；保留多音候选 | 区分词典声调、变调和实际演唱；儿化及特殊唱法允许覆盖 |
| 中英切分 | 保留缩写撇号和连字符，标点不计音节 | 不按空格推断中文边界；未支持文字显式提示，不能静默丢失 |
| 槽位数量 | 对选定读音和已知目标计数求差 | 无目标输出未知；无完整读音不宣称精确差值 |
| 英文强拍风险 | 映射后的词重音与人工标注拍重度比较 | 无强拍或映射时跳过并列缺失信息；属于启发式 |
| 中文声调风险 | 在有音高走向和映射时标记潜在冲突 | 字间旋律方向不能代表完整字调；不以声调不符直接判失败 |
| 辅音与语言切换 | 标记连续辅音、词尾释放及切换边界 | 拼音与 ARPAbet 不直接当同一音标；输出检查点及理由 |
| 长音、高音 | 结合所选元音、韵母、已知时值和音区 | 不建立“某元音一定更好唱”的固定结论 |
| 气息与密度 | 已知时间下计算音节/秒，记录连续段和标注气口 | 阈值可配置，仅提醒；缺时间时只输出人工检查项 |

词典只有整词音素及元音核，不保证提供精确英文音节边界。辅音归属采用明确标注的规则估计，允许人工纠正。标点可以提示可能的气口，不能当实际休止。

比较输出采用并列指标和文字理由，不输出“可唱性 93 分”。语义、文学性、自然度由 LLM 提议并由用户评审，不混入确定性得分。已通过句子的自动分析可以追加报告，但不得重写其文本。

## 5. Phonetic Substitution 模块

独立包 `phonetic_substitution/`，复用公共发音分析，不重复实现词典处理。

```python
extract_phonetic_features(text, pronunciation_overrides) -> PhoneticAnalysis
detect_fit_issues(analysis, constraints, alignment, feedback) -> list[Finding]
generate_substitutions(request, provider) -> GenerationResult
evaluate_substitutions(candidates, constraints) -> ComparisonReport
record_singing_feedback(project, feedback, expected_revision) -> SongProject
```

`request` 必须包含句子版本、问题、已知与未知约束、原文语义/情绪、必要的相邻句、允许修改范围。生成结果记录 provider、提示模板版本及生成来源。

初次创作 A/B/C 是语言方向；替换策略 A–F 是另外一个字段：同语言同义、英转中、中转英、句内切换、音素/韵母适配、韵律重构。两套标签不得混用。

每次触发替换，至少给出三个使用不同策略的候选，各自注明策略和原因。不能用同一句的轻微改写冒充策略差异。若输入不足，返回问题清单与未验证候选，不声称已经满足旋律。

默认 provider 采用文件交接：Python 生成请求 → Codex/Skill 根据请求创作 → 结构化响应导入 → Python 校验与比较。`generate_substitutions()` 应能返回 `awaiting_generation` 及请求文件，不能以模板或固定词库伪装 LLM 生成。未来 API provider 可在同一接口内直接返回候选。

触发条件覆盖数量、重音、声调/快速吐字、长音、辅音、语言衔接，以及用户认为表达平淡或多次修改仍不顺。后两者来自反馈或创作评审，程序不自行判定文学水平。

## 6. 状态、版本与局部修改

候选状态：`awaiting_singing` 待跟唱、`needs_revision` 待修改、`approved` 已通过。候选可未选择为最终版；`final_candidate_id` 只指向已通过的候选。

1. 新候选默认待跟唱；自动检查结果是独立报告，不改变为已通过。
2. 用户跟唱反馈可将候选置为待修改或已通过；通过必须记录反馈及对应约束版本。
3. 修改创建新 Candidate，原文本、原因、反馈和报告保留；新版本不继承旧版通过状态。
4. 已通过候选禁止自动替换。用户明确要求修改时先记录重开事件，再生成派生候选；原通过记录仍保留。
5. 修改相邻句需要列出必要原因；若相邻句已通过，也必须获得明确修改授权。
6. 旋律约束或所选读音变更使相关分析失效。旧通过记录保留其历史范围，新上下文需要复核，不自动视为当前通过。
7. MVP 面向本地单用户；用 revision 防止过期结果覆盖，临时文件加原子替换保证 JSON 不被部分写入。整个项目（含事件）一次保存，不维护两个可能不同步的权威文件。

## 7. CLI 与数据交换

命令名称是接口草案，尚不可运行。入口建议 `sonicide`，使用标准库 argparse 减少依赖。

```text
sonicide init <project.json>
sonicide import <input> --format json|markdown|csv --project <project.json>
sonicide analyze --project <project.json> --section <section-id>
sonicide compare --project <project.json> --line <line-id>
sonicide substitute request --project <project.json> --line <line-id>
sonicide substitute ingest <response.json> --project <project.json>
sonicide feedback --project <project.json> --candidate <id> --status approved --note <text>
sonicide reopen --project <project.json> --candidate <id> --reason <text>
sonicide finalize --project <project.json> --line <id> --candidate <id>
sonicide export --project <project.json> --format markdown|csv|json --output <path>
```

分析可输出机器可读 JSON 和供人阅读的报告；输入错误、未知音乐信息和适配风险须区别处理，不把未知信息当程序崩溃。

- JSON：完整往返，含约束、读音覆盖、映射、版本与反馈；Schema 校验后才落盘。
- CSV：定义 `lines.csv`、`candidates.csv`、`feedback.csv` 三种固定表头，以 ID 关联。用于批量录入和查看，不宣称完整历史可无损往返。冲突或缺外键时拒绝导入。
- Markdown：规定带稳定 ID 的段落模板，支持原文、时间、人工约束、A/B/C 候选、反馈；报告导出包含需求中的比较字段、缺失信息、最终版。只保证项目模板可解析，不承诺任意自由排版可无损导入。
- 所有导入先验证，再显示变更或保存；不静默覆盖已通过候选。CSV/Markdown 新文本形成新版本，引用旧版本不会绕过保护。

## 8. 目录规划

```text
AGENTS.md                         # 实现阶段建立的长期创作及工程规则
skills/sonicide-lyrics-fitting/    # 使用仓库路径显式调用
  SKILL.md                        # 项目 Skill，按 skill-creator 规范创建
  references/                     # 工作流、候选与反馈模板
pyproject.toml
uv.lock
src/sonicide_lyrics_fitting/
  cli.py
  models.py
  phonetics/                      # 中英读音与切分适配器
  fitting/                        # 映射校验、规则与比较
  phonetic_substitution/          # 替换编排、provider、反馈入口
  storage.py                      # JSON、revision、原子保存
  formats/                        # Markdown / CSV
tests/
examples/                         # 原创示例，不使用真实歌曲冒充适配成果
docs/                             # 设计、任务、依赖评估与使用说明
```

解释器固定为 `~/.pyenv/versions/lyrics-fitting/bin/python3`，实际 Python 3.12.8。以 uv 管理依赖；当前受终端 DNS 限制，已从本机缓存建立项目测试环境，但 uv 和词典依赖的在线安装、uv.lock 生成待完成。具体命令见根目录 README。

## 9. 验收示例与第二阶段接口

第一阶段端到端示例使用原创片段，例如“穿过余烬，we rise”，配英文优先和中文优先候选。展示读音来源、音节核、未知项和人工检查点。若使用合成槽位，明确为测试标注，不能宣称适配任何原曲。

验收流程：导入一个段落 → 生成 A/B/C → 分析 → 对有问题的一句生成三种不同策略替换 → 比较 → 记录跟唱 → 选择最终版 → 再次请求修改验证保护 → 导出报告。无旋律数据的分支必须显示待确认音乐信息。

第二阶段通过 `AudioAnalyzer` / `MelodyImporter` 输出带来源、模型版本、人工修订记录的 MelodyConstraints，不改变第一阶段的候选与反馈模型。节拍估计不是发声槽位，人声分离不是歌词对齐；日语强制对齐方案在第二阶段另行评估。

## 10. 音乐平台分享链接导入（新增需求）

### 10.1 用户流程与能力边界

目标入口是粘贴音乐平台分享文字或链接，不要求用户先找音频直链。解析流程：提取链接 → 识别平台与短链 → 解析单曲身份 → 显示曲目及可用能力 → 若来源允许获取分析音频则缓存 → 绑定音频版本 → 分析。

支持分为 `identify_track` 曲目识别、`open_playback` 打开平台试听、`fetch_analysis_audio` 获取分析素材三种独立能力，不能以成功识别歌曲或播放成功代表可获得音频文件。

首批明确支持 Spotify 的单曲分享链接、Spotify track URI；短分享链接在验证真实样例后适配。专辑或歌单返回选曲提示，不自动批量下载。其他平台使用相同适配器，具体首批名单待用户指定；网易云、QQ 音乐只是候选，不视为用户已选定。

### 10.2 Spotify 的具体设计

Spotify 官方 Get Track 返回曲目信息；`preview_url` 是可空、已弃用的预览字段，不能当完整歌曲来源。Web Playback SDK 用于浏览器播放，不是提供完整音频文件的接口。[Get Track](https://developer.spotify.com/documentation/web-api/reference/get-track)、[Web Playback SDK](https://developer.spotify.com/documentation/web-playback-sdk)

Spotify Developer Policy 对 Spotify 内容分析及进入 AI 模型存在明确限制。因此，本项目的 Spotify 适配器仅用于曲目标识、允许范围内的元数据展示与打开原链接，不将 Spotify 播放流、试听或受保护缓存接入旋律分析或 LLM。[官方政策](https://developer.spotify.com/policy)

预期体验：粘贴 Spotify 链接 → 识别 track_id 并在具备 API 访问条件时补全信息 → 状态为 `needs_audio` → 关联用户提供的原曲音频或其他独立授权音源 → 确认歌曲版本和时间偏移 → 分析独立音频。元数据取不到时仍保存链接与 track_id，允许用户补充曲名。

独立音源必须单独记录出处与使用范围；Spotify 内容不自动进入生成请求。跨来源匹配不能只看标题：结合艺人、版本描述、ISRC（若可用）、时长，并由用户确认是否为同一录音。重录、现场版、不同剪辑即使同名也可能无法共用时间轴。

### 10.3 适配器、缓存与失败处理

```python
resolve_share_link(text_or_url) -> MusicSource
get_source_capabilities(source) -> SourceCapabilities
fetch_audio(source, options) -> AudioAsset | AcquisitionResult
attach_audio(source_id, local_path, version_confirmation) -> AudioAsset
```

- 平台解析器与音频获取器分离；按平台维护能力表，不设计万能下载承诺。API 登录条件在平台实现前核验，认证失败不影响已有本地音频工作流。
- 仅对允许获取音频的来源评估 yt-dlp 等现有解析器，再用 FFmpeg 解码；分享页面不能直接传给 librosa。工具支持站点列表不代表每条链接都可用。[yt-dlp 支持说明](https://github.com/yt-dlp/yt-dlp/blob/master/supportedsites.md)、[FFmpeg 协议文档](https://ffmpeg.org/ffmpeg-protocols.html)
- 原始素材按内容哈希缓存；分析副本保留重采样和裁剪参数、片段在原曲的偏移。重复输入相同素材复用缓存，重新获取不同内容产生新 AudioAsset，不静默沿用旧标注。
- 状态至少区分 `resolved`、`needs_audio`、`needs_auth`、`preview_only`、`unavailable`、`unsupported`、`ready`。试听片段不能冒充整曲；来源变更需要重新确认时间轴。
- 网络获取设置超时、重定向次数、文件大小和时长限制；只允许 HTTP(S)，逐跳验证目标地址，避免重定向到本机或私网。解码作为受限子进程执行，不拼接 shell 命令。凭据和临时签名地址不写入报告。
- 用户工作流只展示曲目、素材是否齐备和下一步动作；无法自动取得分析音频时提示关联本地文件，已保存的候选与跟唱记录继续可用。

第二阶段 CLI 草案：

```text
sonicide source add --project <project.json> --url <share-url>
sonicide source inspect --project <project.json> --source <id>
sonicide audio fetch --project <project.json> --source <id>
sonicide audio attach --project <project.json> --source <id> --file <audio-path>
```

尚未实现或实测任何平台链接。Spotify 验收标准是曲目标识与独立音频绑定流程，不是从 Spotify 下载完整歌曲。
