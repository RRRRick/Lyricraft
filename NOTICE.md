# 第三方依赖记录

这是依赖选型及本次验证记录，不为本项目指定软件许可证。分发时应保留实际锁定依赖与数据的完整许可证文件。

| 依赖 | 许可与用途 | 本次状态 |
|---|---|---|
| Pydantic 2.11.4 / pydantic-core 2.33.2 | MIT；数据校验与 Schema | 已从本机原始 wheel 缓存安装并实测 |
| pytest 8.3.4 | MIT；测试 | 已安装并运行 |
| cmudict | Python 包为 GPL-3.0；词典数据许可独立，不能混同 | 已写适配器，未安装或实测；详见依赖初评 |
| pypinyin | MIT；拼音及多读音 | 已写适配器，未安装或实测 |
| uv | MIT / Apache-2.0；依赖管理 | 网络解析失败，尚未安装；尚无 uv.lock |
| hatchling | MIT；标准 Python 包构建 | pyproject 已配置，未下载或验证 wheel 构建 |

当前离线环境同时安装 annotated-types 0.7.0、typing-extensions 4.13.2、typing-inspection 0.4.0、iniconfig 2.0.0、packaging 25.0 和 pluggy 1.5.0。完整许可随各 distribution 的 dist-info 文件保留，未来由 uv.lock 固定传递依赖。

核查来源和许可差异见 [DEPENDENCIES.md](docs/DEPENDENCIES.md)。项目没有复制 CMU 词典或 pypinyin 数据；examples 中发音为 Codex 作者标注，不是从未安装的词典导出。
