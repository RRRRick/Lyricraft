# 第一阶段实现记录

日期：2026-11-18。架构选择：项目 Skill + 本地 Python CLI，核心模块可直接调用；不启动独立服务。

## 已实现

- Pydantic 项目/候选/槽位/音符/映射/证据/反馈/版本模型与 JSON Schema；预留音乐链接和音频来源。
- cmudict/pypinyin 适配器，中英文本切分、读音候选与偏移覆盖、音节可能值及未知信息处理。
- 有前提才执行的重音、声调与位置检查；数量差、密度、长音、辅音、切换、气息人工检查点。
- phonetic_substitution 五个接口、A–F 策略、Codex 文件交接、陈旧请求校验、语义/文学说明存档。
- 反馈、通过保护、授权重开、最终版；旧候选/反馈/约束历史保留；JSON revision、锁与原子写入。
- CLI、JSON/Markdown/CSV 交换、项目 AGENTS.md、仓库 Skill、原创 A/B/C 与实际交接示例。

## 环境与验证边界

指定解释器 `~/.pyenv/versions/lyrics-fitting/bin/python3`，实际版本 3.12.8。Pydantic 2.11.4 与 pytest 8.3.4 等从本机 wheel 缓存安装到项目 `.venv`，没有更改全局 Python 环境。`scripts/sonicide` 仍由指定解释器执行。

终端下载依赖时 DNS 解析失败，uv/cmudict/pypinyin 无本地缓存，未安装。未生成假的 uv.lock。项目构建后端 hatchling 也尚未下载，因此本轮验证通过仓库 launcher 运行，没有验证标准 wheel 安装。

规则测试和 CLI 流程使用显式 annotation 读音或固定词典夹具；真实词典 smoke tests 单列，依赖缺失时跳过。原创演示中的词不是自动词典查询，全部带 Codex 标注来源。

Skill 已由 skill-creator quick_validate 验证，可通过仓库路径 `skills/sonicide-lyrics-fitting/` 显式使用。

最新结果：33 项测试通过，2 项真实词典 smoke tests 因缺少 cmudict/pypinyin 跳过；项目 Skill 校验通过。实际运行了指定解释器的 CLI，并完成原创候选、替换请求/响应导入、项目保存和分析报告生成。示例 JSON 交接还包含可重复回放的测试。

## 尚待完成

1. 网络可用后用 uv sync 安装全部依赖、生成 uv.lock，实测 cmudict/pypinyin 并验证标准包安装；此项是第一阶段完整验收的剩余条件。
2. 使用真实歌曲和用户旋律标注、实际跟唱反馈验收；当前只提供原创假设槽位演示，未进行真实演唱验证。
3. 第二阶段：平台分享链接适配（含 Spotify 曲目标识）、独立音频关联、可获取音源缓存、人声与旋律分析。现新增实验 SOFA CPU 后端并跑通本地片段推理，但尚未生成已确认的发声槽位，不声称可读取 Spotify 全曲。

T03–T16 的文本工作流代码已具备，T05/T06 的真实依赖验证、T01/T02 的在线安装和锁定仍待网络恢复。详见 README 中安装与测试命令。

## SOFA 实验补充

独立的 `.sofa-venv` 环境通过了 checkpoint 严格加载、CPU CTC 诊断和多组发音假设的强制对齐。按需加载 RMVPE 后，对齐流程可独立启动。发音输入依照人工确认整理，模型音素边界仍待复核。后端与发音输入说明见 [原唱对齐方案](AUDIO_ALIGNMENT.md)。

## 后续对照与人工锚点

已完成基线、DSP 预处理、特征参数和人工时间锚点的对照，并支持重跑汇总。粗位置经人工复核后可用于约束源词位置，进一步的音素边界和槽位仍需逐项复核。

锚点约束在动态规划所有转移之后作用于具体状态，防止跳转路径绕过时间窗；同名元音各次出现相互独立。不带锚点的真实音频重跑与旧基线的音素和源词区间完全一致。

该阶段验证结果为主解释器 51 passed、3 skipped（两项词典测试及一个可选音频后端模块），独立 SOFA 环境的 3 项 CPU 解码器测试通过。已核对 DSP 音频时长、发音输入序列和锚点范围。Skill 校验通过。
