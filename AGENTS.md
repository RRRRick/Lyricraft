# SØNICIDE 项目约定

## 创作

- 以 ORIGIN.md、CORE.md 为需求依据。旋律适配再创作优先，不逐字翻译，不预设语言比例。
- 每次处理一个段落，初稿提供英文 A、中文 B、自然混合 C。中文应有凝练意象、情绪和文学性，英文避免翻译腔；不强制使用 BREAK THE SILENCE。
- 区分发音音节、发声槽位、音符和日语 mora；数量相符不等于可唱。缺旋律时提出具体待确认项。
- 有适配问题时使用 A–F 跨语言替换策略，至少给三个不同策略的候选，说明语义与文学取舍。
- 跟唱通过只能由用户反馈确认。已通过句子禁止主动修改；用户明确要求后先 reopen，并保留历史。只改指定句子及必要衔接。
- 所有报告区分词典、人工标注、规则、声学证据和 LLM 内容；不以精确综合分数包装可唱性。

## 工程

- 创作入口：`skills/sonicide-lyrics-fitting/SKILL.md`；本地 CLI：`scripts/sonicide`。不依赖常驻服务。
- 使用 `~/.pyenv/versions/lyrics-fitting/bin/python3`；uv 管理项目依赖。受限环境的离线验证方式见 README.md。
- 保存前用 Pydantic 校验。JSON 是权威存档；候选内容和反馈历史不可覆盖，修改须创建新版本并注明原因。
- 运行 `PYTHONPATH=src:.venv/lib/python3.12/site-packages ~/.pyenv/versions/lyrics-fitting/bin/python3 -m pytest` 验证行为。不要将测试中的模拟跟唱结果写进真实歌曲。
- `VISION/` 是用户预留的歌曲目录。设计与任务放在 `docs/`，原创演示放在 `examples/`。没有针对该歌的任务时不修改 VISION。
- Spotify 与其他分享链接音频入口属于第二阶段。保留来源模型；不把曲目识别当作已取得完整音频，不把试听片段当作整曲。
