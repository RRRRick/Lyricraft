# Lyricraft T01–T03 开发记录与测试报告

2026-12-15 · AI 合成试听稿 · 绮萱 Qixuan v2.7.0 · DiffSinger / OpenVPI

[试听 A · We still hear the rain fall](../../examples/preview/qixuan/a.wav) ｜ [试听 B · We still see the stars glow](../../examples/preview/qixuan/b.wav) ｜ [输入与输出清单](../../examples/preview/qixuan/manifest.json) ｜ [环境与模型探测](probe.json)

## 开发记录

- **T01**　本机初查只找到 SOFA 日语对齐检查点。指定 Python 3.12.8 环境只有 pip，项目起初没有 .venv，NVIDIA 驱动不可用。使用 uv 补齐基础环境，从本机 uv 缓存隔离加载 NumPy 2.2.6、ONNX Runtime 1.20.1。CPU 为 i7-7700，单会话 4 线程。官方声库是 OpenUtau ONNX 包，含英日中三种语言 ID，另配 [OpenVPI 社区声码器](https://openvpi.github.io/vocoders/)。八个 ONNX 会话的签名、各文件 SHA-256、配置及依赖见 probe.json。默认图优化导致 ORT 原生断言终止，禁用图优化后成功。仅验证该版声学模型，适配器以哈希识别。
- **T02**　[夹具](../../examples/preview/en_pair.json) 采用实施文档提供的英文词、七音六槽、相对毫秒、MIDI、12 秒全曲偏移。九词读音按包内 dsdur/dsdict-en.yaml 的首选读音手工录入，音素时值由开发时分配，未经人工听辨。每版单独绑定，使用项目 Candidate、Alignment、Constraints、VocalSlot、Note。第三词后 1750–2000 ms 为 SP，最后一个元音跨 n6/n7。边界累计取整再作差。F0 按谱面 MIDI 转 Hz，音间线性过渡 58 ms，SP 区间保持连续音高条件。
- **T03**　参考 [OpenUtau 渲染器](https://github.com/openutau/OpenUtau/blob/7e4e0f8de24473fd72ca2a6d90816794c44c5fd2/OpenUtau.Core/DiffSinger/DiffSingerRenderer.cs) 和 [表现参数推理](https://github.com/openutau/OpenUtau/blob/7e4e0f8de24473fd72ca2a6d90816794c44c5fd2/OpenUtau.Core/DiffSinger/DiffSingerVariance.cs)。用各自音素表运行 linguistic 和 variance，全帧 retake 预测 breathiness、voicing。声学网络产生 128 维 mel，PC-NSF-HiFiGAN 用 mel 与同一 F0 生成波形。核对 44100 Hz、hop 512、FFT/窗 2048、40–16000 Hz、自然对数、Slaney。声线中性，原速，32 步，声学 depth 0.6。生成时检查形状、有限值、时长、解码、非静音和文件差异。两版都通过后才发布新目录，不覆盖已有输出。
- 新增代码在 [preview](../../src/lyricraft/preview/)，命令由 cli.py 分派，恢复 scripts/lyricraft 执行权限。试听不加载歌曲存档，不写 Feedback、approved、kept 或 revision。模型及依赖仅保存在本地忽略目录。公开使用前核对[绮萱条款](https://github.com/yqzhishen/qixuan-diffsinger/blob/main/terms_of_use/Terms_of_Use.zh-CN.md)及包内 PDF，明显标明 AI 合成、绮萱和 DiffSinger。

## 本机复现

在仓库根目录运行。已准备好 .cache/svs 和 .cache/preview。每次使用空的新路径，模型含随机采样，复现流程和输入，不保证 WAV 字节一致。

```bash
set -eu
export PYTHONDONTWRITEBYTECODE=1
./scripts/python -m pytest -rs
export PYTHONPATH="$PWD/.cache/preview"
VOICE_DIR="$PWD/.cache/svs/Qixuan_v2.7.0_DiffSinger_OpenUtau"
VOCODER_DIR="$PWD/.cache/svs/vocoder"
RUN=$(mktemp -d)
./scripts/lyricraft preview doctor --voice-dir "$VOICE_DIR" --vocoder-dir "$VOCODER_DIR" --output "$RUN/probe.json"
./scripts/lyricraft preview compile --fixture examples/preview/en_pair.json --output "$RUN/scores.json"
./scripts/lyricraft preview render --voice-dir "$VOICE_DIR" --vocoder-dir "$VOCODER_DIR" --fixture examples/preview/en_pair.json --out "$RUN/audio"
./scripts/python examples/preview/check_pitch.py "$RUN/audio"
```

## 新环境准备

先安装 uv 和 7z，阅读[绮萱发布页](https://github.com/yqzhishen/qixuan-diffsinger/releases/tag/v2.7.0)与声库条款。以下用于新工作区。主项目按 pyproject 安装，推理依赖只在显式设置 PYTHONPATH 的命令中加载。

```bash
set -eu
uv sync --python 3.12
uv pip install --python .venv/bin/python --target .cache/preview onnxruntime==1.20.1 numpy==2.2.6 pyyaml==6.0.5
mkdir -p .cache/svs
(
  cd .cache/svs
  curl -fL https://github.com/yqzhishen/qixuan-diffsinger/releases/download/v2.7.0/Qixuan_v2.7.0_DiffSinger_OpenUtau.zip -o voice.zip
  curl -fL https://github.com/openvpi/vocoders/releases/download/pc-nsf-hifigan-44.1k-hop512-128bin-2025.02/pc_nsf_hifigan_44.1k_hop512_128bin_2025.02.oudep -o vocoder.oudep
  echo 'fe8ee7c95883d327a2b7facbbe832a7a53e1344918dc791ca83fc23b08034110  voice.zip' | sha256sum -c -
  echo 'ba7d43142d41f6900c8264b5662ca7125a50feb8760bb8b9615c61a8f5e6902e  vocoder.oudep' | sha256sum -c -
  7z x voice.zip
  7z x -tzip -ovocoder vocoder.oudep
)
```

声库包哈希与发布 API 一致，声码器哈希为本次下载实测。无需训练、常驻服务或桌面程序。

## 已运行

- 指定解释器 pytest **67 通过，1 跳过**。其中 [14 项试听测试](../../tests/test_preview.py) 覆盖单位、引用、跨休止、版本冲突、音素、缺声库、文件保护及交付音频与输入哈希。主环境缺 NumPy，SOFA 专用 test_time_priors.py 跳过。推理进程有独立 NumPy。
- 另用本机复现命令从 .cache/svs 重跑一批，probe.json 逐字节一致，加载 2.92 s，A/B 分别 8.95 s 和 8.83 s，均成功发布并完成波形抽查。
- 交付批次模型加载与探测 2.59 s，首次 A 推理 9.08 s，同进程 B 推理 9.48 s，各一条，未计 WAV 写盘。两版经 ffprobe 解码均为 PCM S16LE 单声道、44100 Hz、5.398639 s。乐谱播放区间为文件内 [200, 5200) ms，前余量 200 ms，后余量约 198.64 ms。PCM 无编码预跳，模型声学延迟未独立标定。
- 实际波形抽查见 check_pitch.py。以乐谱相对秒 0.30、0.80、1.36、2.25、2.92、3.65、4.50 为中心，100 ms 窗自相关估计两版均约 260.9、294.0、329.1、294.0、350.0、329.1、260.9 Hz。休止中心 1.875 秒 RMS 分别为 0.00096、0.00053，全播放区间为 0.05638、0.06227。该脚本只针对此音区，不能确认歌词辨识度。

## 未运行

OpenUtau GUI 对照、GPU 显存、自动音长和音高预测、中文及混合歌词未测。缓存起播、并发切句和试听选择属于后续任务。当前只支持显式提供单音节英文词读音和时值的 A/B 夹具。新词需另行准备读音及时值。

## 人耳待确认

听辨 hear / see、rain fall / stars glow、第三词后停顿、末字两音和首尾完整度。尤其留意 stars 的辅音群及 fall 的收尾。未作人工保留或真人跟唱确认。
