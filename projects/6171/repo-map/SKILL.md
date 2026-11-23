---
name: repo-map
description: Map an unfamiliar codebase's module/import structure into ONE self-contained interactive HTML diagram (plus a JSON summary) — Python/JS/TS, stdlib only, no network, no dependencies. Use when you need to understand a repo's architecture before changing it.
---

# repo-map

把一个陌生仓库的「模块 + 本地依赖」扫成一张可交互的 HTML 图，30 秒看清架构轮廓，然后再动手改代码。

## When to use

- 接到一个不熟悉的仓库，先要搞清哪些文件互相依赖、入口在哪、有没有循环依赖
- 写重构/迁移方案前，需要一张能贴在文档里的架构图
- 想确认「改这个文件会波及谁」
- 不要用它做静态分析器：它只做 **导入关系**，不做符号解析

## Quick start

```bash
python3 scripts/repo_map.py <repo-root> -o repo-map.html
```

然后打开 `repo-map.html`（双击即可，离线可用）。悬停任一模块，会高亮它的出入边、淡化其余。

## Options

| 参数 | 默认 | 说明 |
|---|---|---|
| `root` | 必填 | 要扫描的目录 |
| `-o, --out` | `repo-map.html` | 输出 HTML 路径 |
| `--max-files` | `400` | 最多扫描文件数，大仓库先限流 |
| `--json` | 无 | 额外把摘要写成 JSON 文件 |

## Output

- **HTML 图**：深色画布，按依赖深度分列（左→右），本地导入为曲线箭头，模块 = 圆角矩形 + 文件名，右侧列出 Top 12 外部依赖包及其出现次数。无外部请求、无 CDN，可直接发给别人。
- **stdout JSON 摘要**：

```json
{"root": "...", "files": 42, "local_edges": 67,
 "external": {"requests": 9, "os": 7}, "html": "/abs/repo-map.html"}
```

## 解析规则

- Python：`import a.b`、`from a.b import x`、`from . import x`、`from .rel import y`（相对导入按包路径解析）
- JS/TS：`import ... from 'spec'`、`import 'spec'`、`require('spec')`、`export ... from 'spec'`
- 相对路径按导入方文件解析，依次尝试 `.py/.js/.jsx/.ts/.tsx`、`/__init__.py`、`/index.js`、`/index.ts`
- **裸包名**（`react`、`os`、`requests`）记为 external 计数，**不画边**——它们不是你的代码
- 自动跳过 `.git`、`node_modules`、`__pycache__`、`.venv`、`dist`、`build`、`.next`、`output` 及所有 `.` 开头目录

## Notes

- 循环依赖不会死循环：深度松弛最多 12 层，环上的节点落在同一列
- 单文件 >400 时按遍历顺序截断，用 `--max-files` 调整；大 monorepo 建议先扫子目录
- 读不了/非 UTF-8 文件会跳过并在 stderr 给一行 warn，不会 traceback
- 目录不存在时退出码 2，并仍输出一份空摘要 JSON，方便脚本串联

## Examples

```bash
# 扫当前仓库
python3 scripts/repo_map.py . -o architecture.html --json arch.json

# 只看前 80 个文件的 JS 项目
python3 scripts/repo_map.py ./web --max-files 80 -o web-map.html

# 从 JSON 里取最大的外部依赖
python3 scripts/repo_map.py . -o /tmp/m.html --json /tmp/m.json
python3 -c "import json;d=json.load(open('/tmp/m.json'));print(list(d['external'])[:5])"
```

## 不要做什么

- 不要拿它当依赖安全审计（它不读 lockfile）
- 不要在没有 `--max-files` 限制的情况下扫超大 monorepo
