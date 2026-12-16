"""Render an /ask response locally. Only --live calls the configured model."""
import argparse
import json
from html import escape
from pathlib import Path

HERE = Path(__file__).resolve().parent


def render(run):
    question, answer = run["input"], run["output"]
    evidence = []
    for n, item in enumerate(answer["依据"], 1):
        sources = "".join(f'<code>{escape(s)}</code>' for s in item["手册来源"])
        excerpt = escape(item["日志证据"]) or "没有对应日志摘录"
        evidence.append(f"""<article><b>证据 {n:02d}</b>
          <div><pre>{excerpt}</pre><p>{escape(item["说明"])}</p>{sources}</div></article>""")
    suggestions = "".join(f"<li>{escape(s)}</li>" for s in answer["建议"])
    return f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>LogAgent · 日志分析报告</title>
<style>
*{{box-sizing:border-box}}body{{margin:0;color:#172743;background:#f2f6fb;
font:16px/1.65 "Microsoft YaHei",sans-serif}}
main{{max-width:1040px;margin:auto;padding:26px 32px}}
header{{display:flex;align-items:center;justify-content:space-between;color:#394d6e}}
strong{{font-size:24px;color:#172743}}small{{font-size:14px}}
em{{background:#d9f5e8;color:#126348;padding:5px 10px;border-radius:6px;font:600 15px Consolas}}
h1{{font-size:24px;margin:22px 0 16px}}h2{{margin:0 0 8px;font-size:19px}}
p{{margin:5px 0}}pre,code{{font:15px/1.7 Consolas,monospace;white-space:pre-wrap;overflow-wrap:anywhere}}
pre{{margin:0;color:#264d83}}section{{margin:16px 0;padding:20px 24px;background:white;
border:1px solid #d8e2f0;border-radius:12px}}.logs{{background:#152845;color:#eff6ff;border:none}}
.logs pre{{color:#edf5ff;font-size:17px}}.logs h2{{color:#99c7fb;font-size:14px;letter-spacing:1px}}
.result{{border-left:5px solid #2575d5}}.result h2,b{{color:#17559b}}
ol{{padding-left:24px;margin:0}}li{{margin-top:10px;padding-left:5px}}li::marker{{color:#2362ad;font-weight:bold}}
article{{display:grid;grid-template-columns:80px 1fr;gap:10px;padding:16px 0;border-top:1px solid #dfebfa}}
article:last-child{{padding-bottom:0}}code{{display:inline-block;background:#eaf2ff;margin:6px 8px 0 0;
padding:2px 8px;color:#164884;border-radius:6px}}footer{{color:#536480;font-size:14px}}
@media(max-width:620px){{main{{padding:12px}}article{{display:block}}header{{flex-wrap:wrap}}}}
</style><main><header><strong>LogAgent &nbsp; / &nbsp; 日志分析报告</strong>
<small>合成案例 &nbsp; · &nbsp; FastAPI &nbsp; POST /ask &nbsp; <em>HTTP {int(run["status"])}</em></small></header>
<h1>{escape(question["question"])}</h1>
<section class="logs"><h2>输入日志</h2><pre>{escape(question["logs"])}</pre></section>
<section class="result"><h2>结论</h2><p>{escape(answer["结论"])}</p></section>
<section id="actions"><h2>排查建议</h2><ol>{suggestions}</ol></section>
<section id="evidence"><h2>日志证据与手册来源</h2>{''.join(evidence)}</section>
<footer>模型生成的排查建议需人工复核。报告仅展示本次接口返回的内容。</footer>
</main></html>"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="调用本机配置的模型，可能产生费用")
    args = parser.parse_args()
    run = json.loads((HERE / "timeout.json").read_text(encoding="utf-8"))
    if args.live:
        from fastapi.testclient import TestClient
        from main import app

        with TestClient(app) as client:
            response = client.post("/ask", json=run["input"])
            response.raise_for_status()
            run.update(status=response.status_code, output=response.json())
    dest = HERE.parent / ".cache" / "report.html"
    dest.parent.mkdir(exist_ok=True)
    dest.write_text(render(run), encoding="utf-8")
    print(dest)


if __name__ == "__main__":
    main()
