# SØNICIDE — Bilingual Lyrics Fitting

逐段进行中英歌词再创作，由 Codex Skill 负责创作与局部替换，Python CLI 负责发音检查、版本保存、人工跟唱记录和导出。

采用 **Skill + 本地 CLI**：创作需要与人反复讨论，本地文件便于保存；核心逻辑可独立调用，未来再封装 HTTP 服务。当前不需要常驻进程、独立模型 API Key 或数据库。

## 当前功能

- 中文、英文、混合文本的带偏移切分；cmudict/pypinyin 适配器与人工读音覆盖。
- 音节可能值、槽位差异、显式映射、重音/声调/长音/辅音/语言切换/密度/气息检查。
- A/B/C 比较；A–F 替换请求、Codex 文件交接、三个不同策略候选的响应校验。
- 待跟唱/待修改/已通过；最终版选择；授权重开；候选、反馈、音乐约束历史保留。
- JSON 权威存档、revision 冲突保护、文件锁和原子替换；Markdown/CSV 交换。
- 分享链接与音频来源的数据结构。Spotify 解析、音频导入及分析尚未实现，属于第二阶段。

规则结果、启发式风险、缺失信息和人工确认分列。没有真实旋律或跟唱时，不宣称适配成功。

## 安装与运行

要求 Linux/POSIX、Python 3.12 和 uv。使用指定解释器：

```bash
UV_CACHE_DIR="$PWD/.cache/uv" uv sync --python "$HOME/.pyenv/versions/lyrics-fitting/bin/python3"
./scripts/sonicide doctor
./scripts/sonicide --help
```

`uv sync` 将生成 `uv.lock` 并安装项目。正常安装后也可运行 `uv run sonicide`。仓库的 `scripts/sonicide` 直接调用指定 Python，同时加载仓库 `.venv` 的依赖；如需其他解释器，用 `SONICIDE_PYTHON` 显式指定。

**本次环境情况：**终端 DNS 解析失败，无法下载 uv、cmudict、pypinyin；因此没有生成未经解析的 `uv.lock`。已从本机缓存安装 Pydantic 2.11.4、pydantic-core 2.33.2、pytest 8.3.4 及测试依赖到项目 `.venv`，可直接运行 `./scripts/sonicide`。缺词典时输出缺失信息，不做伪词典回退；原创示例用明确注明来源的建议读音覆盖，所以在当前环境也可运行。恢复网络后执行上述安装命令，再运行全部测试，真实词典接口测试不应继续跳过。

## 开始填词

让 Codex 阅读并使用项目 Skill：

```text
使用 skills/sonicide-lyrics-fitting/SKILL.md，逐段处理我的歌曲；先确认已知旋律约束。
```

Skill 随仓库提供，可按上述路径显式调用。长期规范见 [AGENTS.md](AGENTS.md)，命令与响应格式见 [工作流参考](skills/sonicide-lyrics-fitting/references/workflow.md)。

```bash
./scripts/sonicide init song.json --title '歌曲名称'
./scripts/sonicide line-add --project song.json --section verse1 --id line1 --original '用户提供的原文' --meaning '情绪与叙事作用'
./scripts/sonicide candidate-add --project song.json --line line1 --input candidate.json
./scripts/sonicide analyze --project song.json --line line1
./scripts/sonicide compare --project song.json --section verse1
```

Candidate 的最小 JSON：

```json
{"id":"line1-c","family":"C","text":"穿过余烬，we rise","origin":"llm:codex","reason":"中文画面与英文句尾"}
```

音乐约束通过 `line-add --constraints constraints.json` 或 `constraints-set --input constraints.json` 录入。新约束必须增加 version；原约束保存到历史，旧映射不用于新版本位置检查，旧通过不会成为当前通过。改文本、读音或映射须新增 Candidate，设置 parent_id，不改旧候选。

## 跨语言替换

```bash
./scripts/sonicide substitute request --project song.json --line line1 --candidate line1-c --instruction '最后一个音不好拖' --output request.json
./scripts/sonicide schema --kind response --output response.schema.json
```

CLI 返回 `awaiting_generation`。由 Codex/Skill 读取请求后创作至少三个不同策略的候选，写入 response.json：

```bash
./scripts/sonicide substitute ingest response.json --request request.json --project song.json
```

Python 不在后台调用模型，也不自动生成固定歌词。请求绑定整个项目快照与 revision；任何项目修改后均需重新生成请求。响应需提供语义与文学取舍说明，保存为 LLM 来源，自动指标单独计算。

## 跟唱与最终版本

只有用户实际反馈后才记录通过：

```bash
./scripts/sonicide feedback --project song.json --candidate line1-c --status needs_revision --note '用户反馈：句尾太挤' --tag density
./scripts/sonicide feedback --project song.json --candidate line1-c --status approved --note '用户明确确认跟唱通过'
./scripts/sonicide finalize --project song.json --line line1 --candidate line1-c
./scripts/sonicide export --project song.json --format markdown --output song-report.md
```

用户明确要求修改已通过句子时，先 `reopen --line line1 --candidate line1-c --reason '用户要求及修改范围'`。工具保护状态和版本；是否得到用户授权由创作交互环节确认，不能把自动检测或测试模拟结果写成真实跟唱反馈。

## 导入导出

- JSON：完整存档，Schema 见 [schemas/project.schema.json](schemas/project.schema.json)。
- Markdown：可读报告及末尾标记 JSON。导入解析 JSON 块，编辑展示表格本身不会更新项目。只接受项目模板，不解析任意 Markdown。
- CSV：`--table lines|candidates|feedback`，用导出文件获得准确表头。按 ID 追加，重复 ID 报错，不自动覆盖；CSV 不承诺完整项目无损往返。
- 已有项目的 JSON/Markdown 导入只允许追加候选。更改约束、审核和最终版须使用相应命令。导入失败不保存部分结果。

```bash
./scripts/sonicide export --project song.json --format csv --table candidates --output candidates.csv
./scripts/sonicide import candidates.csv --format csv --table candidates --project song.json
```

直接重导出同一候选表会因重复 ID 被拒绝。批量增加时，只保留新候选行。

## 原创示例

[original.json](examples/original.json) 提供初稿 A/B/C；[demo-session.json](examples/demo-session.json) 保存本次 Codex 创作并导入三种策略替换后的项目；[analysis.md](examples/analysis.md) 是可读分析结果。

| 方向 | 原创歌词 | 按建议读音计数 |
|---|---|---|
| A | Through the ashes, we rise | 6 |
| B | 余烬中生微光 | 6 |
| C | 穿过余烬，we rise | 6 |

假设目标六槽位、时长两秒，仅用于演示计算。没有真实旋律、强拍、音高或跟唱结果，不能证明适配。所有示例候选均为待跟唱，音素/拼音是 Codex 提议的 annotation，不是当前环境的真实词典查询。

在全新临时目录回放这次文件交接，不联网调用模型：

```bash
SONICIDE_DEMO="$(mktemp -d)"
./scripts/sonicide import examples/original.json --format json --project "$SONICIDE_DEMO/song.json"
./scripts/sonicide substitute ingest examples/substitutions.json --request examples/demo-request.json --project "$SONICIDE_DEMO/song.json"
./scripts/sonicide compare --project "$SONICIDE_DEMO/song.json" --line embers-line1
./scripts/sonicide export --project "$SONICIDE_DEMO/song.json" --format markdown --output "$SONICIDE_DEMO/report.md"
```

这些候选由本次 Codex 创作，文件回放用于演示；处理真实歌曲时必须读取新请求后重新创作。

## 测试与实现状态

本地音频支持实验 SOFA CPU 后端，源码位于 `vendor/SOFA/`。后端在独立的 Python 3.10 环境中以 torch 2.3.1 验证过，主项目使用 Python 3.12。运行示例需要自行准备后端环境、兼容的 checkpoint、音频和发音分组 JSON。下面的文件名用来表示这些输入，请换成实际路径。

```bash
.sofa-venv/bin/python scripts/sofa_align.py \
  --audio clip.wav --checkpoint model.ckpt \
  --input pronunciation.json \
  --output alignment-review.json
```

如果音频从整曲中裁剪，添加 `--offset` 并传入裁剪起点的秒数。输出 JSON 与同名 TextGrid，默认保留原始预测。省略 `--input` 时，JSON 仅包含无约束 CTC 诊断。音素边界须经人工复核才能用于填词。

可用 `--anchors time-anchors.json` 提供人工时间锚点。每个锚点约束发音序列中的具体位置，输出保留人工来源与实验容差。独立评估识别效果时应使用无锚点的结果。对齐流程与 DSP 对照方法见 [原唱对齐方案](docs/AUDIO_ALIGNMENT.md)。

SOFA 解码器的可选 CPU 集成测试在后端环境运行（当前系统 pytest 较旧，需关闭断言重写）：

```bash
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 .sofa-venv/bin/python -m pytest --assert=plain -q tests/audio_backend
```

```bash
PYTHONPATH=src:.venv/lib/python3.12/site-packages ~/.pyenv/versions/lyrics-fitting/bin/python3 -m pytest -q
```

如已安装 `skill-creator`，可用随 Skill 提供的 `quick_validate.py` 校验 `skills/sonicide-lyrics-fitting/`。

真实 cmudict/pypinyin 测试在依赖缺失时明确跳过；其余测试使用带来源的固定读音，验证规则、缺失处理、事务、版本及审核保护。[实现记录](docs/IMPLEMENTATION.md) 记录验证范围和待完成项，[设计](docs/DESIGN.md) 与 [任务拆分](docs/TASKS.md) 说明后续路线。
