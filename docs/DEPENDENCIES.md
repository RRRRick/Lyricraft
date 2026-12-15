# 开源工具初评

核查日期：2026-11-18。以下记录设计阶段基于官方仓库、发布页和文档的初评；实际安装与测试状态见 [实现记录](IMPLEMENTATION.md)。cmudict/pypinyin 尚未安装实测，准确版本、Python 3.12 兼容性与安装包 LICENSE 须在 T02 实测后锁定。

## 文本分析

| 工具 | 维护与许可证核查 | API / 能力 | 设计选择 |
|---|---|---|---|
| CMU 发音词典数据 | 上游说明持续接收修订；数据许可证应与包装代码分开看 | ARPAbet 读音、元音核上的 0/1/2 重音 | 推荐作为英文基础数据，不含歌唱适配判断。[官方仓库](https://github.com/cmusphinx/cmudict) |
| Python cmudict | 有版本化发布；官方仓库标注 GPL-3.0；不可将词典数据许可直接当代码许可 | `cmudict.dict()`、`entries()`、`license_string()` | 可直接复用；MVP 推荐通过独立适配器调用，记录代码及数据许可证。若后续分发要求不兼容 GPL，再换直接读取词典数据的适配器，不在当前阶段假设限制。[仓库与 API](https://github.com/prosegrinder/python-cmudict)、[发布页](https://pypi.org/project/cmudict/) |
| pronouncing | 发布页列出 2026-04-17 的 0.3.0；历史说明 BSD 与当前 metadata MIT 并存，需核对所选分发包 | `phones_for_word()`、`syllable_count()`、`stresses()`；文档保留多个读音 | 与直接 cmudict 功能重叠，暂不增加依赖；以后需要押韵检索时再引入。不能只凭旧版发布时间判定停止维护。[发布及许可说明](https://pypi.org/project/pronouncing/)、[官方教程](https://pronouncing.readthedocs.io/en/latest/tutorial.html) |
| pypinyin | 发布页当前显示 0.55.0（2025-07-20），MIT，列出 Python 3.12 | `pinyin()` / `lazy_pinyin()`、`heteronym`、`Style.TONE3` / `INITIALS` / `FINALS`、轻声与可选变调 | 推荐复用；词组读音、人工覆盖与多音歧义由项目处理。变调选项须核对安装版本，不能默认是实际唱法。[发布页](https://pypi.org/project/pypinyin/)、[官方用法](https://pypinyin.readthedocs.io/zh-cn/master/usage.html) |
| jieba | PyPI 显示最近发布 2020-01-20，MIT；发布节奏较慢，不能据此断言仓库完全无维护 | `jieba.cut()`、自定义词典与分词 | 可选，不作为 MVP 必需依赖；pypinyin 先按中文连续片段处理，分词不决定音节数。[发布页](https://pypi.org/project/jieba/)、[官方仓库](https://github.com/fxsjy/jieba) |

英文词典偏美式读音，不自动等同歌手采用的口音；音节计数可复用，语境读音选择、弱读、连音、英文辅音的精确音节归属仍需规则与人工标注。

## 音频扩展

| 工具 | 已核查信息 | 选择 |
|---|---|---|
| librosa | 官方文档提供音频与音乐信号分析；代码为 ISC。具体 `load`、`beat.beat_track`、`pyin` API 在第二阶段按锁定版本实测 | 第二阶段可选依赖；节拍、基频估计不能直接当主唱槽位或可靠对齐。[官方文档](https://librosa.org/doc/latest/index.html)、[许可证](https://github.com/librosa/librosa/blob/main/LICENSE.md) |
| Demucs | Meta 官方仓库标明 2025-01-01 归档、MIT；README 提供 CLI 处理方式 | 不作为 MVP 依赖；第二阶段再评估维护分支、权重及环境。分离人声仍不等于获取旋律和歌词对齐。[官方仓库](https://github.com/facebookresearch/demucs) |
| 日语歌词对齐工具 | 第一阶段不需要，尚未选型 | 第二阶段实际验证日语、歌声、拉长音及伴奏干扰，未验证前不承诺自动提取可用槽位 |

## 需要自行实现与人工判断的能力

- 自行实现：带偏移的中英切分、读音候选与覆盖、槽位/音符映射、前提检查、风险证据模型、替换请求与候选比较、反馈及版本保护、格式交换。
- 人工判断：实际可唱性、气息与舞蹈影响、音区及元音调整、语义与文学表达、自然切换、最终取舍。
- LLM 辅助：A/B/C 创作、A–F 策略候选、语义与文学性说明；词典、确定性计算和跟唱记录共同约束推荐。

Pydantic 与 pytest 按用户要求采用；工程初始化时一并核验选定版本的许可证、API 与 Python 3.12 安装结果。uv 管理及锁定依赖，使用用户指定解释器。此次没有执行安装或测试，不将文档核查当兼容性实测。

## 分享链接与 Spotify（新增）

- Spotify 官方 Web API 用于可用的曲目元数据；Get Track 的 `preview_url` 已弃用且可为空。Web Playback SDK 是浏览器播放能力，不是完整音频下载 API。设计采用链接识别与独立音频绑定，不依赖试听地址。[Get Track](https://developer.spotify.com/documentation/web-api/reference/get-track)、[播放 SDK](https://developer.spotify.com/documentation/web-playback-sdk)
- Spotify Developer Policy 对内容分析及进入 AI 模型有限制；Spotify 来源内容不接入本项目音频分析或生成模型。独立音源另存来源和使用范围，不能以换来源名义复用 Spotify 流。[官方政策](https://developer.spotify.com/policy)
- yt-dlp 可作为其他平台获取器的候选，上游明确列出的站点也不保证持续可用。是否采用取决于用户选定平台、实际样例、所选版本及其依赖许可证；不当作 Spotify 完整音频获取方案。[上游支持列表](https://github.com/yt-dlp/yt-dlp/blob/master/supportedsites.md)
- FFmpeg 用于允许获取的 HTTP/HLS 素材解码与裁剪；安装构建选项会影响能力与许可证，第二阶段核验实际二进制。它不负责把任意音乐平台分享页面解析成可用音频。[官方协议文档](https://ffmpeg.org/ffmpeg-protocols.html)

本轮仅核查官方文档并调整设计，尚未安装解析器、调用 Spotify API 或实测分享链接。
