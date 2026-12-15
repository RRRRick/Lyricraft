# Lyricraft

Lyricraft 是一个本地中英双语填词工具。你可以围绕同一段旋律比较多版歌词，检查发音和节奏，按反馈逐句修改，并保留每次创作和审核记录。

[听合成示例](#听同一段旋律的两版填词) · [快速开始](#快速开始) · [本地配置](#本地配置) · [创作流程](#创作流程) · [开发与测试](#开发与测试)

## 听同一段旋律的两版填词

| 版本 | 歌词 | AI 合成试听 |
| --- | --- | --- |
| A | We still hear the rain fall | [播放或下载 a.wav](examples/preview/qixuan/a.wav) |
| B | We still see the stars glow | [播放或下载 b.wav](examples/preview/qixuan/b.wav) |

两版由绮萱 Qixuan v2.7.0 和 DiffSinger 合成。五秒旋律有七个音符、六个发声槽位。第三个词后停顿 250 毫秒，最后一个词唱两个音。可以重点听 **hear / see** 的起音和 **fall / glow** 的延音。

直接试听无需安装模型。当前合成入口使用[手工标注的英文乐谱和读音](examples/preview/en_pair.json)，新词需要提供音素和时长。[声库安装、渲染命令与测试报告](docs/preview/README.md)单独维护。

## 快速开始

在 Linux 或兼容的 POSIX 环境下使用 Bash、Python 3.12 和 uv。以下命令从仓库根目录执行。歌词分析可以独立运行，无需下载声库或启动服务。

### 1. 安装并检查环境

```bash
uv sync --python 3.12
./scripts/lyricraft doctor
./scripts/lyricraft --help
```

### 2. 比较一行歌词

```bash
./scripts/lyricraft compare --project examples/original.json --line embers-line1
```

[原创示例](examples/original.json)给同一句话安排了三种写法。按示例标注，三版都是六个音节。实际选词还要看重音、连读和长音落在哪些音符上。

| 方向 | 候选歌词 |
| --- | --- |
| 英文 | Through the ashes, we rise |
| 中文 | 余烬中生微光 |
| 中英混合 | 穿过余烬，we rise |

### 3. 回放一次改词并导出报告

以下命令将示例导入临时目录，读入已有的改词响应，不会修改原始示例。打开最后打印的 Markdown 路径即可查看新旧候选、读音和待确认项。

```bash
demo=$(mktemp -d)
./scripts/lyricraft import examples/original.json --format json --project "$demo/song.json"
./scripts/lyricraft substitute ingest examples/substitutions.json \
  --request examples/demo-request.json --project "$demo/song.json"
./scripts/lyricraft export --project "$demo/song.json" --format markdown --output "$demo/report.md"
echo "$demo/report.md"
```

## 本地配置

默认使用仓库的 `.venv/bin/python`。已有独立的 Python 3.12 解释器时，首次配置可复制模板，再编辑根目录的 `.env`。

```bash
cp -n .env.example .env
```

```dotenv
LYRICRAFT_PYTHON=/absolute/path/to/python3
```

- 解释器选择顺序为当前进程的 `LYRICRAFT_PYTHON`、根目录 `.env`、项目 `.venv/bin/python`。
- 支持绝对路径、以 `~/` 开头的路径和相对仓库根目录的路径。每行写一个 `键=值`，不执行 Shell 表达式。
- `./scripts/lyricraft` 与 `./scripts/python` 共用这项配置，并加载项目 `.venv` 中的依赖。直接运行 `uv` 或其他 Python 命令时由各自的环境设置决定解释器。
- 用 `./scripts/lyricraft doctor` 核对实际路径和依赖。Git 忽略 `.env`，只共享 [配置模板](.env.example)。

## 创作流程

| 步骤 | 操作 | 结果 |
| --- | --- | --- |
| 建档 | `init`、`line-add` | 记录段落、原文、含义和已知旋律约束 |
| 写入与比较 | `candidate-add`、`analyze`、`compare` | 查看音节、发声槽位、重音、声调和换气风险 |
| 局部改词 | `substitute request`、`substitute ingest` | 生成请求，校验并追加创作者或 Codex 提供的候选 |
| 跟唱与定稿 | `feedback`、`finalize`、`reopen` | 根据真人反馈记录状态，保留历史 |
| 交付 | `export`、`import` | 导出可读报告或交换候选数据 |

从自己的第一句开始，可以先记录创作意图，稍后补充音符和槽位。

```bash
./scripts/lyricraft init song.json --title '歌曲名称'
./scripts/lyricraft line-add --project song.json --section verse1 --id line1 \
  --original '原文' --meaning '这一句想表达的情绪和画面'
```

使用 Codex 时，可指定 [lyricraft-lyrics-fitting Skill](skills/lyricraft-lyrics-fitting/SKILL.md) 逐段创作。CLI 负责计算、校验和存档。候选 JSON、改词请求和审核命令见[完整工作流](skills/lyricraft-lyrics-fitting/references/workflow.md)。

### 存档与审核

- **JSON** 保存完整项目和版本历史，结构见 [Project Schema](schemas/project.schema.json)。修改歌词或唱法时新增候选，更新旋律约束时递增版本。
- **Markdown** 包含可读报告和末尾的项目快照。导入读取快照，单独修改展示表格不会更新存档。
- **CSV** 用于按表交换数据。向已有项目追加候选时只保留新行，重复 ID 会被拒绝。
- **人工确认** 由真人跟唱反馈决定。虚拟歌手试听、词典读音和规则检查都不会自动写入通过状态。已通过的句子需明确授权后重开。

## 开发与测试

```bash
./scripts/python -m pytest -rs
```

离线环境可以复用已安装的项目依赖，或在 uv 缓存完整时使用 `uv sync --offline --python 3.12`。缺少词典时，分析会标记缺失信息。SOFA 对齐测试使用独立环境，准备方法见[原唱对齐方案](docs/AUDIO_ALIGNMENT.md)。

| 入口 | 内容 |
| --- | --- |
| [src/lyricraft](src/lyricraft/) | 发音分析、适配检查、版本管理和 CLI |
| [preview](src/lyricraft/preview/) | 乐谱编译、声库探测与 ONNX 推理 |
| [examples](examples/) | 原创歌词、改词请求、响应和合成音频 |
| [tests](tests/) | 命令、数据校验、审核保护和音频回归测试 |
| [路线图](docs/Lyricraft_Roadmap_v3.md) | 四句播放器、改词对听和后续计划 |
| [项目约定](AGENTS.md) · [第三方依赖](NOTICE.md) | 贡献规范和依赖说明 |
