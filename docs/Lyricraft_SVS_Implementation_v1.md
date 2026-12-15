# Lyricraft · 虚拟歌手选型与单句渲染实施说明

2026-12-15　｜　配套 Lyricraft_Roadmap_v3.md　｜　决策状态：建议采用，待真实声库验证

## 0. Coding Agent 从这里开始

**第一项交付：同一段约五秒的旋律，两个英文填词版本，程序自动生成两份可独立播放的真实歌声 WAV。** 在本地四句播放器中，创作者听完自己选「保留」或「改词」。不得由模型听评、自动定稿或要求用户先开口试唱。

建议以 OpenVPI DiffSinger 为合成技术，OpenUtau 为参考渲染器，绮萱 Qixuan 多语声库为首个本地实验候选。先查已有资产，再选择运行路径。NNSVS 留作替代研究。不要同时开发三套后端。

证据边界：已核对上游代码、文档、声库说明和 Lyricraft 数据结构。尚未下载实际声库、安装推理环境或生成 WAV。文中的命令分为上游已有命令与拟新增命令。性能、英文清晰度、中文衔接和运行兼容性均待实测。

执行前读仓库 AGENTS.md、ORIGIN.md、CORE.md、docs/AUDIO_ALIGNMENT.md、src/lyricraft/{models,workflow,storage}.py 和路线图 v3。若工作区没有路线图，以本文的首版验收为准。新增原创夹具，不改 VISION/，不覆盖既有项目，不向仓库提交声库、私有音频、模型权重或大缓存。

## 1. 选型决策

| 维度 | OpenVPI DiffSinger | OpenUtau | NNSVS |
|---|---|---|---|
| 角色 | 歌声模型、训练与推理工具 | 桌面编辑器，可承载 DiffSinger 等渲染器 | 参数化歌声合成研究框架 |
| 可核实的入口 | Python 的 variance、acoustic 子命令，另有 ONNX 部署 | UProject、音素转换器、DiffSingerRenderer、PlaybackManager.RenderMixdown | Python SPSVS.svs 或拆分 timing、acoustic、waveform |
| 主要输入 | DS 音素与乐谱参数，或部署模型要求的张量 | 音符、歌词、音轨声库、音素转换器和工程配置 | 与模型匹配的上下文标签，示例由 MusicXML 经 pysinsy 产生 |
| 对英文首版的意义 | 决定性依赖是兼容的英文声库、发音表和声码器 | 能验证具体声库、唱法和音素，提供可听参考 | 已查官方模型注册表只有两项 Yoko，未核实开箱可用的英文组合 |
| 主要成本 | 检查点和 ONNX 两套运行方式容易混淆 | 依赖桌面初始化、音素处理和音源管理，嵌入有工程成本 | 英文前端、问句集、声学模型与声码器需匹配 |
| 首版使用 | 主线 | 参考输出与故障排查 | 暂不接入 |

**先按拿到的资产选路。** 同为 DiffSinger，训练目录和编辑器声库是两种交付格式。只有 ONNX 声库时，禁止把目录重命名成 checkpoints 后交给 infer.py。只有声学网络也不足以完成从英文到 WAV 的全流程。

### 1.1 路径 A · OpenUtau 声库与本地 ONNX 推理，默认探测

1. 从 [绮萱官方发布页](https://github.com/yqzhishen/qixuan-diffsinger/releases) 确认下载的版本、文件哈希、附带条款和可用语言。网页列有 v2.7.0 for OpenUTAU，具体安装包内容仍须检查。不要自动把声库打包进应用。
2. 有桌面环境时，用 OpenUtau 加载同一声库，选 DIFFS-EN，将示例旋律和两版歌词渲染为参考 WAV。记录语言、音素、速度、声线、音符与导出起点。GUI 只用于建立对照，无桌面环境可先完成资产检查和程序渲染，明确对照尚缺。
3. 读取声库根 dsconfig.yaml、音素与语言表、说话人配置、声学模型、音长与音高预测配置及声码器。参考上游 DiffSingerSinger.cs 的 dspitch、dsvariance、dsvocoder 路径处理；实际目录以配置及所选版本为准。检查外置声码器是否缺失。
4. 用 ONNX Runtime 读取每个会话的输入输出名称、形状、dtype。按配置和签名建立映射，禁止凭文件名强行补零。声学模型常用 tokens、durations、f0，可能还要求 languages、spk_embed、steps、depth、energy 等。核对采样率、hop、FFT、窗长、mel 维数及频谱约定。声码器参考输入为 mel 与 f0。
5. 首次无界面验证可使用人工核准的音素、时长与音高曲线，先证明声学网络到声码器能产生歌声。音长转帧用累计边界取整后做差，避免逐音素独立取整漂移。检查总帧数、F0 长度和有效元音。再接自动读音、时长与音高预测，保证输入新词后无需手填逐音素时间。
6. 缺少必要条件时按模块报告错误。若声音异常，对照同一声库的 OpenUtau 音素、起音、调高、停顿、声码器配置。参考渲染成功只能证明素材可用，程序自动合成仍须单独验收。

绮萱使用说明中，主语言英文可用 DIFFS-EN 的基础读音预测。非主语言通常须提供语言前缀并能在字典中查到，例如英文轨上的 zh/ba。不要假设汉字与英文混排能自动正确转换。Lyricraft 的 CMU 读音、拼音、SOFA 标签和声库符号各自独立。保留原始读音、语言、声库音素、词内偏移及人工覆盖。遇到未映射符号，返回原词与位置。

### 1.2 路径 B · 已有兼容的 OpenVPI 检查点时优先走短路径

适用条件为本机已有能唱英文的匹配训练配置、字典、模型及声码器。若已有音素时长、基频和全部所需条件，可只跑 acoustic。若缺预测参数，要使用可补齐相关参数的 variance 模型。官方文档要求 Python 3.10+，建议使用隔离环境。不要改动 Lyricraft 主环境或 SOFA 环境。

以下为上游命令模板，在固定版本的 OpenVPI DiffSinger 根目录执行。事先准备绝对路径 DS_IN、OUT 和对应实验名 VAR_EXP、AC_EXP。多语言或多说话人参数按实际配置补充。

```bash
set -eu
python scripts/infer.py variance --help
python scripts/infer.py acoustic --help
mkdir -p "$OUT"
python scripts/infer.py variance "$DS_IN" --exp "$VAR_EXP" --out "$OUT" --title timing
test -s "$OUT/timing.ds"
python scripts/infer.py acoustic "$OUT/timing.ds" --exp "$AC_EXP" --out "$OUT" --title preview
test -s "$OUT/preview.wav"
```

用 JSON 数组保存 DS 片段。variance 通常读取 ph_seq、ph_num、note_seq、note_dur，推断时长时涉及 note_slur。时值以秒计，休止可用 rest，词组音素数须与实际序列一致。acoustic 读取 ph_seq、ph_dur、f0_seq、f0_timestep 和模型启用的条件。核对参数补齐结果后再进入下一阶段。不要把词组编号、歌词空格和槽位数量直接画等号。

### 1.3 OpenUtau 与 NNSVS 的边界

OpenUtau 的 Program.cs 启动桌面应用。已定位内部异步 RenderMixdown(UProject project, string exportPath, int startTick = 0, int endTick = -1) 和 DiffSinger 渲染逻辑。未在核查范围内确认官方稳定的无界面 CLI。不要编造 openutau render 命令。若直接 ONNX 适配工作量过大，可另开限时验证，测试 .NET 宿主能否初始化声库、完成音素转换、等待轨道就绪并导出 WAV。无法脱离桌面时退回参考导出，明确标记仅可播放预渲染音频。

NNSVS 的优势是可以分离时滞、时长、声学和波形预测。官方示例通过 pysinsy 提取上下文标签，再调用 SPSVS。后续只有在找到可用的英文前端、模型、声码器和对应使用条件，或明确需要单独研究时长模型时才重开选型。不能把日语示例成功当作英文试唱成功。

## 2. Lyricraft 数据合同

新增独立 preview 模块，沿用现有 Candidate、Constraints、Note、VocalSlot 与 Alignment。现有 Note.pitch 是可空浮点数，适配层须显式声明单位。以下样例是建议新增的中间格式，不能直接交给上游模型。

```json
{
  "schema_version": 1,
  "line_id": "demo-01",
  "constraint_version": 1,
  "song_offset_ms": 12000,
  "pitch_unit": "midi",
  "notes": [
    {"id":"n1","start_ms":0,"duration_ms":500,"pitch":60},
    {"id":"n2","start_ms":500,"duration_ms":500,"pitch":62},
    {"id":"n3","start_ms":1000,"duration_ms":750,"pitch":64},
    {"id":"n4","start_ms":2000,"duration_ms":500,"pitch":62},
    {"id":"n5","start_ms":2500,"duration_ms":750,"pitch":65},
    {"id":"n6","start_ms":3250,"duration_ms":750,"pitch":64},
    {"id":"n7","start_ms":4000,"duration_ms":1000,"pitch":60}
  ],
  "slot_note_ids": [["n1"],["n2"],["n3"],["n4"],["n5"],["n6","n7"]],
  "candidates": [
    {"id":"a","language":"en","text":"We still hear the rain fall","syllables":["We","still","hear","the","rain","fall"]},
    {"id":"b","language":"en","text":"We still see the stars glow","syllables":["We","still","see","the","stars","glow"]}
  ]
}
```

夹具包含 7 个音符、6 个槽、6 个单音节词、250 ms 休止和末字一字两音。每个音节按顺序绑定一个槽。n6 与 n7 同属末槽，不额外添加歌词。所有起点为片段内相对毫秒，整段 5000 ms，放回全曲时从第 12 秒开始。前后渲染余量与播放区间分别保存。两版必须各自生成读音与音素时长。

拟新增接口及建议文件，命名可按仓库惯例调整。

| 文件，位于 src/lyricraft/preview/ | 职责 |
|---|---|
| score.py | compile_score(line, candidate) 校验版本、读音、音高单位、休止、映射与时序 |
| backend.py | probe(voice_dir) 返回能力与缺失项，render(score, voice, settings) 返回音频资产或结构化错误 |
| diffsinger_onnx.py 或 diffsinger_cli.py | 仅实现已通过探测的一条路径，隔离第三方依赖 |
| cache.py | 内容寻址、并发去重、原子落盘、失败清理，保留 A/B 历史 |
| decisions.py | 追加试听选择与撤销事件，不改已有真人审核含义 |

音频资产至少记录 candidate_id、constraint_version、input_hash、voice_id、voice_hash、backend_version、wav_path、sample_rate、duration_ms、play_start_ms、play_end_ms、song_offset_ms。哈希覆盖实际文本、读音、音符、绑定、速度、上下文、合成设置、声库及后端版本。不同候选不得引用错误音频，失败任务不得发布缓存。

错误码至少覆盖 MISSING_SCORE、PITCH_UNIT_UNKNOWN、STALE_ALIGNMENT、UNMAPPED_PHONE、VOICE_ASSET_MISSING、UNSUPPORTED_MODEL_INPUT、VOCODER_MISMATCH、RENDER_FAILED。错误带具体字段、原词或缺失资源提示。缺模型时允许独立开发播放器和测试，不能用朗读、正弦波或旧音频冒充新试唱。

## 3. 可直接执行的开发任务

| 序号 | 任务 | 完成证据 |
|---|---|---|
| T01 | 读仓库约定，探测本机已有声库、模型格式、CPU/GPU 和运行环境 | probe.json 列出资源哈希、语言、依赖、缺失项及选路依据 |
| T02 | 实现上述夹具与适配层，运行不依赖音源的测试 | 单位转换、音符引用、休止和版本冲突测试通过 |
| T03 | 用一种实际声库渲染同旋律 A/B | a.wav、b.wav、manifest.json 和复现命令，注明手工准备的字段 |
| T04 | 修改一词自动重渲染，验证缓存与失败处理 | 新词更新音频，原版可找回，未修改的重播不进入模型 |
| T05 | 接入 v3 四句播放器 | 切句不串音，迟到任务不抢播，新旧版可切换，选择可恢复 |

首个 PR 以 T01–T03 为范围。若缺少模型，提交已经可运行的探测与编译测试，列出精确缺口并标注真实合成未通过。继续完成不依赖该资产的工作。不要因此改写原有反馈模块、搭建云服务或训练新模型。

建议提供以下本地命令。这些命令需要开发，当前仓库未提供。

```bash
./scripts/lyricraft preview doctor --voice-dir "$VOICE_DIR" --output probe.json
./scripts/lyricraft preview render --fixture examples/preview/en_pair.json --voice-dir "$VOICE_DIR" --out "$OUT"
```

### 验收与报告

- 自动检查 WAV 可解码、非静音、采样率与配置一致、无非有限采样、两份输出不是同一个文件。校验播放区间对齐 5 秒乐谱，单独报告编码、模型延迟与尾音余量。文件不同只证明渲染有差异。
- 人耳听一次 A/B，核对 hear 与 see、rain fall 与 stars glow、第三词后停顿、末字两音、首辅音和尾音。人听虚拟歌手即可。没有试听者时标记「待听」，禁止自动替人批准。
- 记录冷启动、首次渲染、热渲染、缓存命中起播时间和峰值显存。记录设备、后端、版本、输入长度和重复次数。测量前不作实时性承诺。
- 模拟先请求 A 后请求 B、A 迟到，确认仍展示 B。强制新版本失败，旧版只能带明确标签播放。保留第一句后改第二句，导出试听稿不创建真人 approved 事件。
- 最终报告分列「已运行」「未运行」「人耳待确认」，附改动路径、实际命令、产物位置和下一项风险。没有实际 WAV 时不得宣布首个里程碑完成。

## 4. 声库使用边界

绮萱适合优先验证本地工作流。按官方中文条款，允许开发推理代码，允许将合成结果用于商业或非商业音乐作品。公开发布有 AI 标识、声库和技术署名要求。禁止转换、拆分、修改或微调模型权重。提供网络接口也在再分发范围内，条款限制收费订阅合成与捆绑分发。不能从作品可商用推导出可直接提供付费合成服务。采用时核对实际版本条款，产品化另选许可合适的声库或取得授权。代码、声库、声码器和歌曲素材分别记录来源。

## 5. 上游复核入口

以下链接锁定本次核查的源码快照。运行时记录实际提交、模型版本和哈希。

- **openvpi/DiffSinger**　[GettingStarted.md](https://github.com/openvpi/DiffSinger/blob/17d8140b04baf8ad0cff8338bb59d3c6325e3ead/docs/GettingStarted.md) · [infer.py](https://github.com/openvpi/DiffSinger/blob/17d8140b04baf8ad0cff8338bb59d3c6325e3ead/scripts/infer.py) · [ds_variance.py](https://github.com/openvpi/DiffSinger/blob/17d8140b04baf8ad0cff8338bb59d3c6325e3ead/inference/ds_variance.py) · [ds_acoustic.py](https://github.com/openvpi/DiffSinger/blob/17d8140b04baf8ad0cff8338bb59d3c6325e3ead/inference/ds_acoustic.py)
- **openutau/OpenUtau**　[Program.cs](https://github.com/openutau/OpenUtau/blob/7e4e0f8de24473fd72ca2a6d90816794c44c5fd2/OpenUtau/Program.cs) · [PlaybackManager.cs](https://github.com/openutau/OpenUtau/blob/7e4e0f8de24473fd72ca2a6d90816794c44c5fd2/OpenUtau.Core/PlaybackManager.cs) · [DiffSingerSinger.cs](https://github.com/openutau/OpenUtau/blob/7e4e0f8de24473fd72ca2a6d90816794c44c5fd2/OpenUtau.Core/DiffSinger/DiffSingerSinger.cs) · [DiffSingerRenderer.cs](https://github.com/openutau/OpenUtau/blob/7e4e0f8de24473fd72ca2a6d90816794c44c5fd2/OpenUtau.Core/DiffSinger/DiffSingerRenderer.cs)
- **nnsvs/nnsvs**　[svs.py](https://github.com/nnsvs/nnsvs/blob/4415519486422e01df875f2a8afd69aed76286dc/nnsvs/svs.py) · [__init__.py](https://github.com/nnsvs/nnsvs/blob/4415519486422e01df875f2a8afd69aed76286dc/nnsvs/pretrained/__init__.py)
- **yqzhishen/qixuan-diffsinger**　[Multilingual_Usage_Guidance.en-US.md](https://github.com/yqzhishen/qixuan-diffsinger/blob/593bf442441cfa33a025f63a909b500c57a4a962/multilingual_usage_guidance/Multilingual_Usage_Guidance.en-US.md) · [Terms_of_Use.zh-CN.md](https://github.com/yqzhishen/qixuan-diffsinger/blob/593bf442441cfa33a025f63a909b500c57a4a962/terms_of_use/Terms_of_Use.zh-CN.md)
- **RRRRick/Lyricraft**　[models.py](../src/lyricraft/models.py) · [workflow.py](../src/lyricraft/workflow.py)
