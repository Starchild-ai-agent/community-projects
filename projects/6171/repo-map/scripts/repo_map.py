#!/usr/bin/env python3
"""repo-map — scan a Python/JS/TS codebase and emit one self-contained interactive HTML import map.

Usage:
  python3 repo_map.py <root> [-o report.html] [--max-files 400] [--json out.json]

Stdlib only. No network requests in the generated HTML.
"""
import argparse
import json
import os
import re
import sys

SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build",
             ".next", "output", ".mypy_cache", ".pytest_cache", "coverage", ".cache"}
EXTS = (".py", ".js", ".jsx", ".ts", ".tsx")

RE_IMPORT = re.compile(r"^\s*import\s+([\w\.]+)", re.M)
RE_FROM = re.compile(r"^\s*from\s+(\.*[\w\.]*)\s+import\s+", re.M)
RE_JS = re.compile(r"""(?:import\s+(?:[^'"]*?\s+from\s+)?|require\s*\(\s*|export\s+[^'"]*?\s+from\s+)['"]([^'"]+)['"]""", re.M)


def collect(root, max_files):
    files = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS and not d.startswith("."))
        for fn in sorted(filenames):
            if fn.endswith(EXTS):
                files.append(os.path.join(dirpath, fn))
                if len(files) >= max_files:
                    return files
    return files


def read_text(path):
    try:
        with open(path, "r", encoding="utf-8", errors="strict") as f:
            return f.read()
    except Exception as exc:  # noqa: BLE001
        print("warn: skip %s (%s)" % (path, exc.__class__.__name__), file=sys.stderr)
        return ""


def py_specs(text):
    specs = []
    for m in RE_FROM.finditer(text):
        specs.append(m.group(1))
    for m in RE_IMPORT.finditer(text):
        specs.append(m.group(1))
    return specs


def resolve(spec, src_path, root, index):
    """Resolve an import spec to a collected file path, or None (external)."""
    if spec.startswith("."):
        base = os.path.dirname(src_path)
        dots = len(spec) - len(spec.lstrip("."))
        rest = spec[dots:]
        for _ in range(dots - 1):
            base = os.path.dirname(base)
        target = os.path.normpath(os.path.join(base, rest.replace(".", os.sep))) if rest else base
        cands = [target, target + ".py", target + ".js", target + ".ts",
                 os.path.join(target, "__init__.py"), os.path.join(target, "index.js"),
                 os.path.join(target, "index.ts")]
        for c in cands:
            c = os.path.normpath(c)
            if c in index:
                return index[c]
        return None
    # absolute-looking python module or bare package
    if spec in index:
        return index[spec]
    return None


def build(root, max_files):
    paths = collect(root, max_files)
    rel = {p: os.path.relpath(p, root).replace(os.sep, "/") for p in paths}
    index = {rel[p][:-3] if False else rel[p]: p for p in paths}
    for p in paths:  # also index extensionless and dotted module names
        r = rel[p]
        index.setdefault(r.rsplit(".", 1)[0], p)
        if r.endswith(".py"):
            mod = r[:-3].replace("/", ".")
            if mod.endswith(".__init__"):
                mod = mod[: -len(".__init__")]
            index.setdefault(mod, p)

    nodes = [{"id": rel[p], "path": p} for p in paths]
    edges = []
    external = {}
    for p in paths:
        text = read_text(p)
        if not text:
            continue
        specs = RE_JS.findall(text) if rel[p].endswith((".js", ".jsx", ".ts", ".tsx")) else py_specs(text)
        for spec in specs:
            if spec.startswith(".") or (not rel[p].endswith((".js", ".jsx", ".ts", ".tsx")) and spec.split(".")[0] in index):
                tgt = resolve(spec, p, root, index)
                if tgt and tgt != p:
                    edges.append((rel[p], rel[tgt]))
                elif tgt is None and not spec.startswith("."):
                    external[spec] = external.get(spec, 0) + 1
            else:
                if rel[p].endswith((".js", ".jsx", ".ts", ".tsx")):
                    external[spec] = external.get(spec, 0) + 1
                else:
                    top = spec.split(".")[0]
                    tgt = index.get(top)
                    if tgt and tgt != p:
                        edges.append((rel[p], rel[tgt]))
                    else:
                        external[top] = external.get(top, 0) + 1
    # dedupe
    seen, ded = set(), []
    for e in edges:
        if e not in seen:
            seen.add(e)
            ded.append(e)
    return nodes, ded, external


def layout(nodes, edges):
    ids = [n["id"] for n in nodes]
    depth = {i: 0 for i in ids}
    for _ in range(14):
        changed = False
        for a, b in edges:
            if b in depth and a in depth and depth[b] < depth[a] + 1 and depth[a] + 1 <= 12:
                depth[b] = depth[a] + 1
                changed = True
        if not changed:
            break
    cols = {}
    for i in ids:
        cols.setdefault(depth[i], []).append(i)
    pos = {}
    W, PAD, GAPY = 1600, 60, 26
    maxd = max(cols) if cols else 0
    colw = (W - PAD * 2) / (maxd + 1) if maxd >= 0 else W
    for d, members in cols.items():
        y = PAD
        for i in members:
            pos[i] = (PAD + d * colw, y)
            y += 34 + GAPY
    return pos, W


def esc(s):
    return (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
             .replace('"', "&quot;"))


def render_html(nodes, edges, external, root):
    pos, W = layout(nodes, edges)
    maxy = max([p[1] for p in pos.values()] + [400]) + 80
    H = max(600, maxy)
    BW, BH = 150, 26
    parts = []
    parts.append('<svg viewBox="0 0 %d %d" width="100%%" preserveAspectRatio="xMidYMin meet">' % (W, H))
    parts.append('<defs><marker id="a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
                 'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#c8ff4d" opacity=".8"/></marker></defs>')
    byid = {n["id"]: n for n in nodes}
    for a, b in edges:
        if a not in pos or b not in pos:
            continue
        x1, y1 = pos[a]
        x2, y2 = pos[b]
        x1 += BW
        y1 += BH / 2
        y2 += BH / 2
        mx = (x1 + x2) / 2
        parts.append('<path class="e" data-src="%s" data-dst="%s" d="M%.1f,%.1f C%.1f,%.1f %.1f,%.1f %.1f,%.1f" '
                     'fill="none" stroke="rgba(255,255,255,.26)" stroke-width="1" marker-end="url(#a)"/>'
                     % (esc(a), esc(b), x1, y1, mx, y1, mx, y2, x2 - 4, y2))
    for n in nodes:
        i = n["id"]
        if i not in pos:
            continue
        x, y = pos[i]
        label = i.split("/")[-1]
        if len(label) > 21:
            label = label[:20] + "…"
        parts.append('<g class="n" data-id="%s"><rect x="%.1f" y="%.1f" width="%d" height="%d" rx="3" '
                     'fill="#12161d" stroke="rgba(255,255,255,.16)"/>'
                     '<rect x="%.1f" y="%.1f" width="2" height="%d" fill="#c8ff4d" opacity=".55"/>'
                     '<text x="%.1f" y="%.1f" fill="#e8ecf1" font-size="11" font-family="ui-monospace,Menlo,monospace">%s</text>'
                     '<title>%s</title></g>'
                     % (esc(i), x, y, BW, BH, x, y, BH, x + 9, y + 17, esc(label), esc(i)))
    parts.append("</svg>")
    ext_items = sorted(external.items(), key=lambda kv: -kv[1])[:12]
    ext_html = "".join('<li><span>%s</span><b>%d</b></li>' % (esc(k), v) for k, v in ext_items) or "<li><span>—</span><b>0</b></li>"
    return """<!DOCTYPE html>
<html lang="zh"><head><meta charset="utf-8"><title>repo-map — %s</title>
<style>
:root{--bg:#0b0d11;--line:rgba(255,255,255,.14);--ink:#e8ecf1;--dim:#8b95a5;--faint:#5b6473;--accent:#c8ff4d}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:14px/1.6 -apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC",sans-serif}
header{padding:18px 24px;border-bottom:1px solid var(--line);display:flex;gap:18px;align-items:baseline;flex-wrap:wrap}
h1{margin:0;font:600 13px/1 ui-monospace,Menlo,monospace;letter-spacing:.16em;text-transform:uppercase}
h1 span{color:var(--accent)}
.stat{font:11px ui-monospace,Menlo,monospace;color:var(--dim);letter-spacing:.06em}
.stat b{color:var(--accent)}
main{display:flex;gap:0;min-height:calc(100vh - 58px)}
#map{flex:1;padding:16px 24px;overflow:auto}
aside{width:268px;flex:0 0 268px;border-left:1px solid var(--line);padding:18px 20px}
aside h2{font:10px ui-monospace,Menlo,monospace;letter-spacing:.18em;text-transform:uppercase;color:var(--faint);margin:0 0 12px}
ul{list-style:none;margin:0;padding:0}li{display:flex;justify-content:space-between;font:11.5px ui-monospace,Menlo,monospace;padding:5px 0;border-bottom:1px solid rgba(255,255,255,.06);color:var(--dim)}
li b{color:var(--accent);font-weight:600}
.legend{margin-top:22px;font:11px ui-monospace,Menlo,monospace;color:var(--faint);line-height:1.9}
.legend i{display:inline-block;width:9px;height:9px;border:1px solid rgba(255,255,255,.3);margin-right:7px;vertical-align:middle}
.e,.n{transition:opacity .15s}.dim{opacity:.12}.hot rect{stroke:#c8ff4d}.hot text{fill:#c8ff4d}
</style></head><body>
<header><h1>repo<span>·</span>map</h1>
<div class="stat">root <b>%s</b></div>
<div class="stat">files <b>%d</b></div>
<div class="stat">local imports <b>%d</b></div>
<div class="stat">external pkgs <b>%d</b></div></header>
<main><div id="map">%s</div>
<aside><h2>Top external</h2><ul>%s</ul>
<div class="legend"><i></i>module (file)<br><i style="background:#c8ff4d;border-color:#c8ff4d"></i>local import edge<br><span style="color:var(--dim)">hover a module to isolate its edges</span></div>
</aside></main>
<script>
var svg=document.querySelector('svg');
svg.addEventListener('mouseover',function(ev){var g=ev.target.closest('.n');if(!g)return;
 var id=g.dataset.id,keep={};keep[id]=1;
 document.querySelectorAll('.e').forEach(function(e){if(e.dataset.src===id||e.dataset.dst===id){
   keep[e.dataset.src]=1;keep[e.dataset.dst]=1;e.classList.remove('dim');e.classList.add('hot');}else{e.classList.add('dim');e.classList.remove('hot');}});
 document.querySelectorAll('.n').forEach(function(n){if(keep[n.dataset.id]){n.classList.add('hot');n.classList.remove('dim');}else{n.classList.add('dim');n.classList.remove('hot');}});});
svg.addEventListener('mouseout',function(){document.querySelectorAll('.e,.n').forEach(function(x){x.classList.remove('dim','hot');});});
</script></body></html>""" % (esc(os.path.basename(os.path.abspath(root))), esc(root), len(nodes), len(edges), len(external), "".join(parts), ext_html)


def main():
    ap = argparse.ArgumentParser(description="Map a codebase's import graph into one interactive HTML file.")
    ap.add_argument("root")
    ap.add_argument("-o", "--out", default="repo-map.html")
    ap.add_argument("--max-files", type=int, default=400)
    ap.add_argument("--json", default=None)
    a = ap.parse_args()

    if not os.path.isdir(a.root):
        print("error: not a directory: %s" % a.root, file=sys.stderr)
        print(json.dumps({"root": a.root, "files": 0, "local_edges": 0, "external": {}, "html": None}))
        return 2

    nodes, edges, external = build(a.root, a.max_files)
    html = render_html(nodes, edges, external, a.root)
    try:
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(html)
    except OSError as exc:
        print("error: cannot write %s (%s)" % (a.out, exc), file=sys.stderr)
        return 1

    summary = {
        "root": os.path.abspath(a.root),
        "files": len(nodes),
        "local_edges": len(edges),
        "external": dict(sorted(external.items(), key=lambda kv: -kv[1])[:15]),
        "html": os.path.abspath(a.out),
    }
    if a.json:
        try:
            with open(a.json, "w", encoding="utf-8") as f:
                json.dump(summary, f, ensure_ascii=False, indent=2)
        except OSError as exc:
            print("warn: cannot write json (%s)" % exc, file=sys.stderr)
    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
