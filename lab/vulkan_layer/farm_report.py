"""Generate an offline, read-only report from a farm snapshot. No raw UI data."""
import argparse
import json
from html import escape
from pathlib import Path

if __package__:
    from .farm import show, inspect_model, Reader
else:
    from farm import show, inspect_model, Reader


def report(f):
    info = show(f)
    plots, _ = inspect_model(f)
    fields = []
    for b in sorted(plots, key=lambda x: x["slot"]):
        c = b["crop"]
        color = "mature" if c["effective"] == 4 else ("used" if c["seedId"] else "")
        name = c.get("cropName") or ("未读到名称" if c["seedId"] else "无种子")
        tip = escape(f'{name} · 区块 {b["block"]} · 格号 {b["grid"]}')
        fields.append(f'<button class="{color}" title="{tip}" onclick="describe(this)">{b["slot"]}</button>')
    crops = []
    for row in info["crops"]:
        pct = row["stage_pct"]
        progress = f'<progress max="100" value="{pct}"></progress> {pct:.1f}%' if pct is not None else "—"
        when = row["finish"][5:19].replace("T", " ") if row["finish"] else "未计时"
        state = ["空", "已播种", "生长一阶段", "生长二阶段", "已成熟"][row["state"]]
        crops.append(f'<tr><td>#{row["slot"]}</td><td>{escape(row["name"] or "未知")} · {row["grade"]}★</td>'
                     f'<td>{state}</td><td>{progress}</td><td>{row["water"][0]}/{row["water"][1]}</td>'
                     f'<td>{when}</td></tr>')
    stock = []
    for row in sorted(info["stock"], key=lambda t: (-t["quantity"], t["item"])):
        grade = f'{row["grade"]}★' if row["grade"] else "—"
        stock.append(f'<tr><td>{escape(row["name"] or "未知")}</td><td>{grade}</td>'
                     f'<td>{row["item"]}</td><td>{row["quantity"]:,}</td></tr>')
    numbers = [("田地记录", info["plots"]), ("有作物", len(crops)), ("当前成熟", info["mature"]),
               ("背包种子", info["bag_count"]), ("小屋队列", sum(info["queue"].values())),
               ("待领物品", sum(info["pending"].values()))]
    metrics = "".join(f'<div><small>{title}</small><b>{n:,}</b></div>' for title, n in numbers)
    return '''<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>家园观测 · 田地与库存</title>
<style>
*{box-sizing:border-box}body{margin:auto;padding:28px 4vw 50px;max-width:1180px;color:#183b36;background:#f4f6ef;
font:15px/1.6 system-ui,"Microsoft YaHei",sans-serif;font-variant-numeric:tabular-nums}
header{display:flex;gap:12px;align-items:center;justify-content:space-between;flex-wrap:wrap}
h1{font-size:30px;letter-spacing:.04em;margin:6px 0}h2{font-size:18px;margin:0 0 10px}
small,p,header span{color:#51655c;font-size:13px}p{margin:9px 0 0}
section{margin-top:16px;border:1px solid #dde3d9;background:white;border-radius:16px;padding:18px 21px;overflow:auto}
.metrics{display:grid;grid-template-columns:repeat(6,1fr);background:#103d35;color:white;padding:23px 12px;gap:16px 0}
.metrics div{padding-left:16px;border-left:1px solid #33645a}.metrics div:first-child{border:0}
.metrics small{color:#b3d7c7}.metrics b{display:block;font-size:26px}
.grid{display:grid;grid-template-columns:repeat(16,1fr);gap:6px}
button{color:#435950;padding:6px 0;background:#f0f3ed;font:inherit;border:1px solid #e3e8dd;border-radius:6px;cursor:pointer}
.used{background:#167763;color:white}.mature{background:#ffce59;color:#65420d}button:hover,button:focus{outline:2px solid #dc9734}
table{width:100%;border-collapse:collapse;text-align:left;white-space:nowrap}
th,td{padding:8px 14px;border-bottom:1px solid #e7ede5}th{color:#587266;background:#eff5ef;font-size:13px}
td:last-child,th:last-child{text-align:right}progress{accent-color:#167763;width:90px;height:11px}
input{padding:9px;border-radius:6px;border:1px solid #bdccc3;max-width:100%;margin-bottom:10px}
@media(max-width:740px){.metrics{grid-template-columns:repeat(3,1fr)}.grid{grid-template-columns:repeat(8,1fr)}
section{padding:14px}.metrics b{font-size:21px}th,td{padding:6px}}
</style><header><h1>家园观测</h1>''' + f'''
<span>离线快照 · {info["at"][:19].replace("T"," ")} UTC+8</span></header>
<section class="metrics">{metrics}</section>
<section><h2>作物 · 按预计成熟时间排序</h2>
<table><thead><tr><th>田地</th><th>作物</th><th>状态</th><th>阶段进度</th><th>水量</th><th>预计成熟</th></tr></thead>
<tbody>{"".join(crops)}</tbody></table><p>进度按当前阶段起止时间估算。时间取自本次快照，后续加速或浇水可能改变结果。</p></section>
<section><h2>田地 · {info["no_seed"]} 块未记录种子</h2>
<div class="grid">{"".join(fields)}</div>
<p id="detail">选择编号查看地块信息。绿色表示有作物，黄色表示成熟。按会话编号排列，不代表地图坐标或可播种范围。</p></section>
<section><header><h2>背包种子 · {info["bag_types"]} 种</h2>
<input type="search" aria-label="搜索库存" placeholder="输入作物名称或物品 ID" oninput="filterStock(this.value)"></header>
<table><thead><tr><th>作物</th><th>品阶</th><th>物品 ID</th><th>持有数量</th></tr></thead>
<tbody id="stock">{"".join(stock)}</tbody></table></section>''' + '''
<script>
function describe(b){document.getElementById("detail").textContent="田地 #"+b.textContent+" · "+b.title}
function filterStock(value){for(const r of document.querySelectorAll("#stock tr"))
  r.hidden=![...r.cells].slice(0,3).some(c=>c.textContent.includes(value.trim()))}
</script></html>'''


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--serial")
    source.add_argument("--file", type=Path, help="A single farm projection, JSON")
    parser.add_argument("--adb", default="adb")
    args = parser.parse_args()
    model = (json.loads(args.file.read_text("utf8")) if args.file else
             Reader(args.adb, args.serial).sample()["farm"])
    page = report(model)
    with args.output.open("x", encoding="utf8") as fp:
        fp.write(page)
