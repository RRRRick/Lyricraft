# 余烬 / Embers — 原创演示

音节/槽位相符不代表旋律适配；最终可唱性由人工跟唱确认。

## 原创片段

克制而逐渐抬升；全部旋律参数为演示假设。

### embers-line1

原文：原创示例，无日文原曲

情绪/语义：从燃烧后的余烬中重新生长；克制的希望，而非宣誓口号。

时间：0.0–2.0 秒；目标槽位：6

| 方向 | 候选 ID / 歌词 | 音节可能值 | 槽位差异 | 人工状态 |
|---|---|---|---|---|
| A | embers-a / Through the ashes, we rise | [6] | [0] | awaiting_singing |
| B | embers-b / 余烬中生微光 | [6] | [0] | awaiting_singing |
| C | embers-c / 穿过余烬，we rise | [6] | [0] | awaiting_singing |
| B | embers-rb / 灰烬托起微光 | [6] | [0] | awaiting_singing |
| C | embers-rd / 余烬生光，we rise | [6] | [0] | awaiting_singing |
| A | embers-rf / We rise beyond the ash | [6] | [0] | awaiting_singing |

候选 embers-a 的证据与检查：

来源：llm:codex; original illustrative lyrics；父版本：无；替换策略：初稿；修改原因：英文短句保留余烬与向上生长的意象。

- [deterministic / rule] Syllable counts [6]; slots 6; deltas [0]. Counts alone do not establish fit.
- [missing_information / rule] Explicit resolved syllable-to-slot mapping required for positional checks.
- [missing_information / rule] Musical beat strength unknown; stress check skipped.
- [deterministic / rule] Whole-line density [3.0] syllables/s; this is not a difficulty score.
- [heuristic / rule] No confirmed breathing gap supplied; singer must check phrase length and dance movement. Punctuation is not a rest.
- 读音 Through @0:7：UW (annotation: Codex-authored proposed pronunciation; not a dictionary lookup)
- 读音 the @8:11：AH (annotation: Codex-authored proposed pronunciation; not a dictionary lookup)
- 读音 ashes @12:17：AE IH (annotation: Codex-authored proposed pronunciation; not a dictionary lookup)
- 读音 we @19:21：IY (annotation: Codex-authored proposed pronunciation; not a dictionary lookup)
- 读音 rise @22:26：AY (annotation: Codex-authored proposed pronunciation; not a dictionary lookup)

候选 embers-b 的证据与检查：

来源：llm:codex; original illustrative lyrics；父版本：无；替换策略：初稿；修改原因：以微光表达克制的希望。

- [deterministic / rule] Syllable counts [6]; slots 6; deltas [0]. Counts alone do not establish fit.
- [missing_information / rule] Explicit resolved syllable-to-slot mapping required for positional checks.
- [missing_information / rule] Within-slot melodic contours unknown; tone check skipped.
- [deterministic / rule] Whole-line density [3.0] syllables/s; this is not a difficulty score.
- [heuristic / rule] No confirmed breathing gap supplied; singer must check phrase length and dance movement. Punctuation is not a rest.
- 读音 余 @0:1：yu2 (annotation: Codex-authored proposed pronunciation; confirm with singer; initial/final not annotated; nucleus retains pinyin spelling)
- 读音 烬 @1:2：jin4 (annotation: Codex-authored proposed pronunciation; confirm with singer; initial/final not annotated; nucleus retains pinyin spelling)
- 读音 中 @2:3：zhong1 (annotation: Codex-authored proposed pronunciation; confirm with singer; initial/final not annotated; nucleus retains pinyin spelling)
- 读音 生 @3:4：sheng1 (annotation: Codex-authored proposed pronunciation; confirm with singer; initial/final not annotated; nucleus retains pinyin spelling)
- 读音 微 @4:5：wei1 (annotation: Codex-authored proposed pronunciation; confirm with singer; initial/final not annotated; nucleus retains pinyin spelling)
- 读音 光 @5:6：guang1 (annotation: Codex-authored proposed pronunciation; confirm with singer; initial/final not annotated; nucleus retains pinyin spelling)

候选 embers-c 的证据与检查：

来源：llm:codex; original illustrative lyrics；父版本：无；替换策略：初稿；修改原因：中文给出画面，英文句尾形成短 Hook；切换处待跟唱。

- [deterministic / rule] Syllable counts [6]; slots 6; deltas [0]. Counts alone do not establish fit.
- [missing_information / rule] Explicit resolved syllable-to-slot mapping required for positional checks.
- [missing_information / rule] Musical beat strength unknown; stress check skipped.
- [missing_information / rule] Within-slot melodic contours unknown; tone check skipped.
- [heuristic / rule] Check mouth/vowel transition at '烬' → 'we'.
- [deterministic / rule] Whole-line density [3.0] syllables/s; this is not a difficulty score.
- [heuristic / rule] No confirmed breathing gap supplied; singer must check phrase length and dance movement. Punctuation is not a rest.
- 读音 穿 @0:1：chuan1 (annotation: Codex-authored proposed pronunciation; confirm with singer; initial/final not annotated; nucleus retains pinyin spelling)
- 读音 过 @1:2：guo4 (annotation: Codex-authored proposed pronunciation; confirm with singer; initial/final not annotated; nucleus retains pinyin spelling)
- 读音 余 @2:3：yu2 (annotation: Codex-authored proposed pronunciation; confirm with singer; initial/final not annotated; nucleus retains pinyin spelling)
- 读音 烬 @3:4：jin4 (annotation: Codex-authored proposed pronunciation; confirm with singer; initial/final not annotated; nucleus retains pinyin spelling)
- 读音 we @5:7：IY (annotation: Codex-authored proposed pronunciation; not a dictionary lookup)
- 读音 rise @8:12：AY (annotation: Codex-authored proposed pronunciation; not a dictionary lookup)

候选 embers-rb 的证据与检查：

来源：llm:codex-session-original-demo; template:1；父版本：embers-c；替换策略：B；修改原因：将英文 we rise 转为微光被托起的意象；从主体宣告转向画面，需人工选择语义取舍。

- [deterministic / rule] Syllable counts [6]; slots 6; deltas [0]. Counts alone do not establish fit.
- [missing_information / rule] Explicit resolved syllable-to-slot mapping required for positional checks.
- [missing_information / rule] Within-slot melodic contours unknown; tone check skipped.
- [deterministic / rule] Whole-line density [3.0] syllables/s; this is not a difficulty score.
- [heuristic / rule] No confirmed breathing gap supplied; singer must check phrase length and dance movement. Punctuation is not a rest.
- 读音 灰 @0:1：hui1 (annotation: Codex-authored proposed pronunciation; confirm with singer; initial/final not annotated; nucleus retains pinyin spelling)
- 读音 烬 @1:2：jin4 (annotation: Codex-authored proposed pronunciation; confirm with singer; initial/final not annotated; nucleus retains pinyin spelling)
- 读音 托 @2:3：tuo1 (annotation: Codex-authored proposed pronunciation; confirm with singer; initial/final not annotated; nucleus retains pinyin spelling)
- 读音 起 @3:4：qi3 (annotation: Codex-authored proposed pronunciation; confirm with singer; initial/final not annotated; nucleus retains pinyin spelling)
- 读音 微 @4:5：wei1 (annotation: Codex-authored proposed pronunciation; confirm with singer; initial/final not annotated; nucleus retains pinyin spelling)
- 读音 光 @5:6：guang1 (annotation: Codex-authored proposed pronunciation; confirm with singer; initial/final not annotated; nucleus retains pinyin spelling)

候选 embers-rd 的证据与检查：

来源：llm:codex-session-original-demo; template:1；父版本：embers-c；替换策略：D；修改原因：把切换前的中文组织为完整意象短语，比较“光→we”衔接；不预判比原句更好唱。

- [deterministic / rule] Syllable counts [6]; slots 6; deltas [0]. Counts alone do not establish fit.
- [missing_information / rule] Explicit resolved syllable-to-slot mapping required for positional checks.
- [missing_information / rule] Musical beat strength unknown; stress check skipped.
- [missing_information / rule] Within-slot melodic contours unknown; tone check skipped.
- [heuristic / rule] Check mouth/vowel transition at '光' → 'we'.
- [deterministic / rule] Whole-line density [3.0] syllables/s; this is not a difficulty score.
- [heuristic / rule] No confirmed breathing gap supplied; singer must check phrase length and dance movement. Punctuation is not a rest.
- 读音 余 @0:1：yu2 (annotation: Codex-authored proposed pronunciation; confirm with singer; initial/final not annotated; nucleus retains pinyin spelling)
- 读音 烬 @1:2：jin4 (annotation: Codex-authored proposed pronunciation; confirm with singer; initial/final not annotated; nucleus retains pinyin spelling)
- 读音 生 @2:3：sheng1 (annotation: Codex-authored proposed pronunciation; confirm with singer; initial/final not annotated; nucleus retains pinyin spelling)
- 读音 光 @3:4：guang1 (annotation: Codex-authored proposed pronunciation; confirm with singer; initial/final not annotated; nucleus retains pinyin spelling)
- 读音 we @5:7：IY (annotation: Codex-authored proposed pronunciation; not a dictionary lookup)
- 读音 rise @8:12：AY (annotation: Codex-authored proposed pronunciation; not a dictionary lookup)

候选 embers-rf 的证据与检查：

来源：llm:codex-session-original-demo; template:1；父版本：embers-c；替换策略：F；修改原因：重构为英文主句，句尾由 rise 改为 ash；末尾擦音与元音延展都需跟唱。

- [deterministic / rule] Syllable counts [6]; slots 6; deltas [0]. Counts alone do not establish fit.
- [missing_information / rule] Explicit resolved syllable-to-slot mapping required for positional checks.
- [missing_information / rule] Musical beat strength unknown; stress check skipped.
- [deterministic / rule] Whole-line density [3.0] syllables/s; this is not a difficulty score.
- [heuristic / rule] No confirmed breathing gap supplied; singer must check phrase length and dance movement. Punctuation is not a rest.
- 读音 We @0:2：IY (annotation: Codex-authored proposed pronunciation; not a dictionary lookup)
- 读音 rise @3:7：AY (annotation: Codex-authored proposed pronunciation; not a dictionary lookup)
- 读音 beyond @8:14：IH AA (annotation: Codex-authored proposed pronunciation; not a dictionary lookup)
- 读音 the @15:18：AH (annotation: Codex-authored proposed pronunciation; not a dictionary lookup)
- 读音 ash @19:22：AE (annotation: Codex-authored proposed pronunciation; not a dictionary lookup)

LLM 创作比较（待人工评审）：4b937805948a4938a359174526061a1c; codex-session-original-demo; B 用“托起微光”保留重生情绪，叙事主体由“我们”转为意象；D 保留 we rise 的集体性并重组中文切换前短语；F 将句尾移到 ash，意象直接但少了中文凝练感。按所提议读音三句均为六音节，不能据此判定旋律适配。无强拍、音高及实际换气标注，全部待跟唱，不指定最终版。

最终版本：待人工确认

LLM/user must compare emotional meaning, imagery, naturalness and rhyme; no numeric literary score.

