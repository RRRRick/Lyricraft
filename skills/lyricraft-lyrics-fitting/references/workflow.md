# CLI 与候选交接

从仓库根目录运行，先执行 `./scripts/lyricraft doctor`。常规联网安装和完整项目说明见根目录 README.md。

## 创建段落与候选

```bash
./scripts/lyricraft init song.json --title '歌曲名称'
./scripts/lyricraft line-add --project song.json --section verse1 --section-name '主歌一' --id line1 --original '用户提供的原文' --meaning '情绪及叙事作用'
./scripts/lyricraft schema --kind project --output /tmp/project.schema.json
```

`line-add` 可附加 `--start`、`--end`、`--constraints <json文件>`。没有音乐资料时不要填入虚构时间或槽位。完整的段落也可用 `import --format json` 导入新文件。

为 A/B/C 各写 Candidate JSON，再逐个导入。最低字段：

```json
{"id":"line1-c","family":"C","text":"穿过余烬，we rise","reason":"中文叙事与英文句尾结合","origin":"llm:codex"}
```

```bash
./scripts/lyricraft candidate-add --project song.json --line line1 --input candidate.json
./scripts/lyricraft analyze --project song.json --line line1
./scripts/lyricraft compare --project song.json --section verse1
```

查阅 `examples/original.json` 获取人工读音覆盖实例。覆盖键可以是词/字，也可以是 `@start:end` 字符偏移；覆盖值为 Pronunciation。完整句子音节映射使用 Candidate.alignment.bindings，只有已选定全部读音才执行位置检查。改读音或映射也要创建派生候选，保留 parent_id。

## 替换

```bash
./scripts/lyricraft substitute request --project song.json --line line1 --candidate line1-c --instruction '最后一个音不好拖' --output request.json
./scripts/lyricraft schema --kind response --output /tmp/response.schema.json
```

request.json 外层是 `status` 和 `request`。读 request.payload 内的音乐约束、风险和只读相邻句，写响应：

```json
{
  "request_id": "复制 request.id",
  "provider": "codex",
  "editorial_comparison": "比较语义、意象、自然度及仍需跟唱的点，不虚构实际演唱结果。",
  "candidates": [
    {"id":"line1-r1","family":"B","text":"灰烬托起微光","parent_id":"line1-c","strategies":["B"],"reason":"以中文意象替代英文句尾"},
    {"id":"line1-r2","family":"C","text":"余烬生光，we rise","parent_id":"line1-c","strategies":["D"],"reason":"在完整短语边界切换"},
    {"id":"line1-r3","family":"A","text":"We rise beyond the ash","parent_id":"line1-c","strategies":["F"],"reason":"重构为英文短句；保留余烬中的生长意象"}
  ]
}
```

这是格式示例，不是通用可唱替换库。实际文本必须按该次请求创作。三个候选的首个策略至少有三种不同值；程序仅验证标签差异，创作仍需解释其实际差异。

```bash
./scripts/lyricraft substitute ingest response.json --request request.json --project song.json
```

响应只可用于请求时的项目 revision；期间任何项目修改会使请求失效。不要绕过 stale 检查。

## 人工反馈与导出

仅在用户提供真实跟唱结果后执行反馈命令，例如：

```bash
./scripts/lyricraft feedback --project song.json --candidate line1-r2 --status needs_revision --note '用户反馈：切换处太挤' --tag language_switch
./scripts/lyricraft feedback --project song.json --candidate line1-r1 --status approved --note '用户明确确认跟唱通过'
./scripts/lyricraft finalize --project song.json --line line1 --candidate line1-r1
./scripts/lyricraft export --project song.json --format markdown --output song-report.md
```

用户明确要求修改已通过句子时才执行：

```bash
./scripts/lyricraft reopen --project song.json --line line1 --candidate line1-r1 --reason '记录用户明确要求的修改范围'
```

Markdown 报告尾部带完整 JSON 存档。导入只解析标记中的 JSON；编辑展示表格不会更新项目。对已有项目的 JSON/Markdown 导入只允许追加候选，不能改旧版本、约束或审核历史。CSV 通过 `--table lines|candidates|feedback` 选择固定表头；重复 ID 拒绝导入，不会覆盖。
