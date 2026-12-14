#!/usr/bin/env python3
"""Пишет план.html, описания.txt и анализ.html для новой пачки."""
import html, os, subprocess, datetime
import new, engine

ROOT = "/tmp/claude-0/s/438720990248/scratchpad/out"
RISK = "⚠️ Обучающий материал, не финансовая рекомендация. Торговля связана с риском."
START = datetime.date(2026, 12, 15)
WD = "пн вт ср чт пт сб вс".split()
CSS = """body{background:#0b0a08;color:#efe9dc;font:17px/1.55 system-ui,Segoe UI,Arial,sans-serif;max-width:860px;margin:0 auto;padding:24px}
h1,h2{color:#f1dfae;font-family:Georgia,serif}h2{margin-top:36px;border-top:1px solid #3a3224;padding-top:22px}
.card{background:#16140f;border:1px solid #3a3224;border-radius:14px;padding:16px 18px;margin:16px 0}
.t{display:inline-block;background:#d8b56a;color:#0b0a08;font-weight:700;border-radius:20px;padding:2px 12px;margin-right:8px}
.f{color:#9a917f;font-size:14px;word-break:break-all}pre{white-space:pre-wrap;background:#0f0e0b;border:1px solid #3a3224;border-radius:10px;padding:12px;font:15px/1.5 inherit;margin:6px 0}
button{background:#d8b56a;border:0;border-radius:8px;padding:6px 14px;font-weight:700;cursor:pointer;margin-bottom:8px}
table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #3a3224;padding:6px 8px;text-align:left}th{color:#d8b56a}
small,.m{color:#9a917f}a{color:#d8b56a}li{margin:6px 0}"""
JS = "<script>function cp(id,b){navigator.clipboard.writeText(document.getElementById(id).innerText).then(()=>{b.innerText='Скопировано ✓';setTimeout(()=>b.innerText='Скопировать',1500)})}</script>"


def dur(path):
    try:
        return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                                    capture_output=True, text=True).stdout)
    except ValueError:
        return 0


def tt_desc(v):
    return f"{v['desc']}\n\n{RISK}\n\n" + " ".join("#" + t for t in v["tags"])


def yt_desc(v):
    pts = "\n".join(f"• {s['h']}" for s in v["scenes"])
    return (f"{v['desc'].replace(' 👇', '').replace('👇', '')}\n\nВ ролике:\n{pts}\n\n{RISK}\n"
            "Реклама: демо-счёт на exoption-trade.com\n\n#shorts " + " ".join("#" + t for t in v["tags"][:4]))


if __name__ == "__main__":
    vs = new.videos()
    e = html.escape
    rows, txt, blocks = [], [], []
    for v in vs:
        day = START + datetime.timedelta(days=v["n"] - 1)
        ds = f"{day:%d.%m} {WD[day.weekday()]} 14:00"
        d = dur(os.path.join(new.OUT, new.name(v)))
        ln = f"{int(d // 60)}:{int(d % 60):02d}" if d else "—"
        rows.append(f"<tr><td>{v['n']:02d}</td><td>{ds}</td><td>{e(v['title'])}</td><td>{ln}</td></tr>")
        n = v["n"]
        blocks.append(f"""<div class=card><span class=t>{n:02d}</span><span class=t>{ds}</span><b>{e(v['title'])}</b> <small>· {ln}</small>
<div class=f>Файл: ролики/{e(new.name(v))}</div>
<p class=m>Описание для ТикТока:</p><button onclick="cp('d{n}',this)">Скопировать</button><pre id=d{n}>{e(tt_desc(v))}</pre>
<p class=m>Закрепить свой комментарий:</p><button onclick="cp('p{n}',this)">Скопировать</button><pre id=p{n}>{e(v['pin'])}</pre>
<p class=m>Ютуб — заголовок:</p><button onclick="cp('y{n}',this)">Скопировать</button><pre id=y{n}>{e(v['yt_title'])}</pre>
<p class=m>Ютуб — описание:</p><button onclick="cp('z{n}',this)">Скопировать</button><pre id=z{n}>{e(yt_desc(v))}</pre></div>""")
        txt.append(f"===== {n:02d} · {ds} · {v['title']} ({ln}) =====\nФайл: {new.name(v)}\n\n--- ТикТок, описание ---\n{tt_desc(v)}\n\n"
                   f"--- Закреплённый комментарий ---\n{v['pin']}\n\n--- Ютуб, заголовок ---\n{v['yt_title']}\n\n--- Ютуб, описание ---\n{yt_desc(v)}\n")
    intro = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "analiz.html"), encoding="utf8").read()
    head = f"<!doctype html><html lang=ru><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'><style>{CSS}</style>{JS}"
    with open(os.path.join(ROOT, "план.html"), "w", encoding="utf8") as f:
        f.write(head + f"<title>Новые ролики: план и описания</title><h1>Новые ролики: план и описания</h1>"
                f"<p>{len(vs)} роликов по 2–3 минуты. У каждого: описание для ТикТока с хэштегами, закреплённый комментарий, заголовок и описание для Ютуба. Время — по Бишкеку. "
                "При загрузке включайте «Раскрытие коммерческого контента» → «Продвижение бренда».</p>"
                "<table><tr><th>№</th><th>Когда</th><th>Обложка</th><th>Длина</th></tr>" + "".join(rows) + "</table><h2>Описания</h2>" + "".join(blocks))
    with open(os.path.join(ROOT, "анализ.html"), "w", encoding="utf8") as f:
        f.write(head + "<title>Анализ ТикТока и тем</title>" + intro)
    with open(os.path.join(ROOT, "описания.txt"), "w", encoding="utf8") as f:
        f.write("\n".join(txt))
    print("план готов:", len(vs))
