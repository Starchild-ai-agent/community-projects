# repo-map

Scan a Python/JS/TS codebase and turn its module + import graph into **one self-contained
interactive HTML diagram** — no dependencies, no network, offline-openable.

## What

接手陌生仓库时，第一件事不是读代码，而是搞清「谁依赖谁」。现有工具要么要装一堆依赖
（graphviz / d3 / mermaid CLI），要么只能画 Mermaid 文本、看不清真实文件关系。
repo-map 用 Python 标准库遍历目录、解析导入，直接画成一张能发给别人的 HTML。

- Python：`import a.b`、`from a.b import x`、`from . import x`、`from .rel import y`
- JS/TS：`import ... from 'x'`、`import 'x'`、`require('x')`、`export ... from 'x'`
- 相对路径按导入方解析，自动尝试 `.py/.js/.jsx/.ts/.tsx`、`__init__.py`、`index.js`
- 裸包名（react、requests、os）记为 external 计数，不画边
- 按依赖深度分列布局；环上节点不会死循环（松弛上限 12 层）
- 悬停模块 → 高亮出入边，其余淡化

## Required env

无。不需要任何 API key、token 或网络访问。仅需 Python 3.8+（标准库）。

## How to start

```bash
python3 scripts/repo_map.py <repo-root> -o repo-map.html
# 打开生成的 repo-map.html（双击即可，离线可用）
```

常用参数：

```bash
python3 scripts/repo_map.py . -o arch.html --json arch.json --max-files 200
```

| 参数 | 默认 | 说明 |
|---|---|---|
| `-o, --out` | `repo-map.html` | 输出 HTML |
| `--max-files` | `400` | 最多扫描文件数 |
| `--json` | 无 | 额外写一份 JSON 摘要 |

## Outputs

- **HTML 图**：深色画布、按依赖深度分列（左→右）、本地导入为曲线箭头、模块=圆角矩形+文件名、右侧 Top 12 外部依赖包计数。零外部请求。
- **stdout JSON 摘要**：

```json
{"root": "/abs/path", "files": 42, "local_edges": 67,
 "external": {"requests": 9, "os": 7}, "html": "/abs/repo-map.html"}
```

## Troubleshooting

- **图里几乎没边**：项目大量使用绝对导入的裸包名，或文件扩展名不在 `.py/.js/.jsx/.ts/.tsx` 内 → 用 `--max-files` 放大并在子目录单独扫描。
- **文件被跳过 / warn**：非 UTF-8 或权限不足的文件会在 stderr 打一行 warn 后跳过，不影响整体。
- **目录不存在**：退出码 2，并输出空摘要 JSON，方便管道串联。
- **大 monorepo 跑很久**：先扫子目录，或调小 `--max-files`。
- **不是依赖安全审计**：它只解析导入，不读 lockfile、不做符号解析。
