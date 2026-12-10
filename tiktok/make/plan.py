#!/usr/bin/env python3
"""Делает расписание публикаций, раскладывает ролики по датам и пишет страницу с описаниями."""
import datetime
import html
import json
import os
import shutil

import build
import engine

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
SRC = os.path.join(ROOT, "video")
DST = os.path.join(ROOT, "ролики_по_датам")
START = datetime.date(2026, 12, 11)
DAYS = 31
SHORT_EVENINGS = {3, 6, 9, 12, 15, 18, 21, 24, 27, 30, 31}  # вечера с коротким роликом (остальные — разборы)
ORDER = [1, 2, 3, 4, 5, 13, 6, 12, 7, 16, 8, 14, 19, 9, 17, 15, 10, 18, 11, 20]
WD = ["пн", "вт", "ср", "чт", "пт", "сб", "вс"]
MON = {12: "декабря", 1: "января"}
RISK = "⚠️ Обучающий материал, не финансовая рекомендация. Торговля связана с риском."


def tags(v):
    return " ".join("#" + t for t in v["tags"])


def schedule():
    vs = {v["id"]: v for v in build.all_videos()}
    slots, pool, longs = [], [], iter(ORDER)
    for d in range(1, DAYS + 1):
        date = START + datetime.timedelta(days=d - 1)
        morning = evening = None
        if d not in SHORT_EVENINGS:
            v = vs[next(longs)]
            sh = v["shorts"][0]
            morning = dict(kind="short", v=v, i=0, teaser=True)
            evening = dict(kind="long", v=v)
            new = [dict(kind="short", v=v, i=i, teaser=False) for i in range(1, len(v["shorts"]))]
        else:
            morning, evening, new = pool.pop(0), None, []
            j = next(k for k, s in enumerate(pool) if s["v"]["id"] != morning["v"]["id"]) if len(pool) > 1 else 0
            evening = pool.pop(j)
        for time, s in (("09:00", morning), ("20:00", evening)):
            slots.append(dict(s, date=date, time=time))
        pool += new
    assert not pool, pool
    return slots


def fill(s, n):
    v, date = s["v"], s["date"]
    if s["kind"] == "long":
        s["src"] = f"L{v['id']:02d}_{v['slug']}.mp4"
        s["cover"] = v["title"]
        s["desc"] = f"{v['desc']}\n\n{RISK}\n\n{tags(v)}"
        s["pin"] = engine.disp(v["cta"])
        s["type"] = "Разбор 2+ мин"
    else:
        sh = v["shorts"][s["i"]]
        s["src"] = f"S{v['id']:02d}{'abc'[s['i']]}_{v['slug']}.mp4"
        s["cover"] = sh["title"]
        where = "Полный разбор выйдет сегодня вечером — подпишись, чтобы не пропустить." if s["teaser"] \
            else f"Полный разбор «{v['title']}» уже в профиле."
        s["desc"] = f"{sh['title']}. {engine.disp(sh['hook'])} {where} {engine.disp(sh['cta'])} 👇\n\n{RISK}\n\n{tags(v)}"
        s["pin"] = engine.disp(sh["cta"])
        s["type"] = "Короткий ~1 мин"
    s["file"] = f"{n:02d}_{date.day:02d}-{date.month:02d}_{s['time'].replace(':', '-')}_{v['slug']}" \
                f"{'' if s['kind'] == 'long' else '_korotkiy' + str(s['i'] + 1)}.mp4"
    return s


CSS = """
body{font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;background:#0f0e0b;color:#efe9dc;margin:0;padding:16px;line-height:1.45}
main{max-width:860px;margin:0 auto}h1{font-size:26px;color:#f1dfae}h2{font-size:20px;color:#d8b56a;margin-top:34px}
.box{background:#1a1711;border:1px solid #3a3224;border-radius:14px;padding:14px 16px;margin:12px 0}
table{border-collapse:collapse;width:100%;font-size:15px}td,th{border-bottom:1px solid #3a3224;padding:6px 8px;text-align:left}
th{color:#9a917f;font-weight:600}.num{text-align:right;font-variant-numeric:tabular-nums}
.day{margin-top:26px;font-size:18px;color:#f1dfae;font-weight:700}
.slot h3{margin:0 0 6px;font-size:17px}.time{display:inline-block;background:#d8b56a;color:#0f0e0b;border-radius:20px;padding:2px 12px;font-weight:700;margin-right:8px}
.meta{color:#9a917f;font-size:14px;margin:4px 0}.desc{white-space:pre-wrap;background:#0f0e0b;border-radius:10px;padding:10px 12px;margin:8px 0;font-size:15px}
button{background:#d8b56a;color:#0f0e0b;border:0;border-radius:20px;padding:8px 16px;font-weight:700;font-size:14px;cursor:pointer;margin-right:8px}
code{background:#0f0e0b;padding:1px 6px;border-radius:6px;font-size:13px;word-break:break-all}li{margin:5px 0}
"""


def page(slots):
    e = html.escape
    out = [f"<!DOCTYPE html><html lang='ru'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
           f"<title>План ТикТок до 10 января</title><style>{CSS}</style></head><body><main>",
           open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "intro.html"), encoding="utf8").read(),
           "<h2>Расписание: 11 декабря — 10 января (время Бишкека)</h2>",
           "<p class='meta'>Файлы в папке идут по порядку публикации: номер в начале имени = очередь. "
           "Нажмите «Скопировать описание» и вставьте в ТикТок.</p>"]
    cur = None
    for k, s in enumerate(slots):
        if s["date"] != cur:
            cur = s["date"]
            out.append(f"<div class='day'>{cur.day} {MON[cur.month]}, {WD[cur.weekday()]}</div>")
        out.append(f"<div class='box slot'><h3><span class='time'>{s['time']}</span>{e(s['cover'])}</h3>"
                   f"<div class='meta'>{s['type']} · файл: <code>{e(s['file'])}</code></div>"
                   f"<div class='meta'>Текст на обложку: <b>{e(s['cover'])}</b></div>"
                   f"<div class='desc' id='d{k}'>{e(s['desc'])}</div>"
                   f"<button onclick=\"cp('d{k}',this)\">Скопировать описание</button>"
                   f"<div class='meta' style='margin-top:10px'>Закрепить свой комментарий: <span id='p{k}'>{e(s['pin'])}</span> "
                   f"<button onclick=\"cp('p{k}',this)\">Скопировать</button></div></div>")
    out.append("<script>function cp(id,b){navigator.clipboard.writeText(document.getElementById(id).innerText);"
               "var t=b.innerText;b.innerText='Скопировано ✓';setTimeout(function(){b.innerText=t},1500)}</script></main></body></html>")
    return "\n".join(out)


if __name__ == "__main__":
    slots = [fill(s, n + 1) for n, s in enumerate(schedule())]
    assert len({s["src"] for s in slots}) == len(slots) == 62
    shutil.rmtree(DST, ignore_errors=True)
    os.makedirs(DST)
    missing = 0
    for s in slots:
        src = os.path.join(SRC, s["src"])
        if os.path.exists(src):
            os.link(src, os.path.join(DST, s["file"]))
        else:
            missing += 1
    with open(os.path.join(ROOT, "план.html"), "w", encoding="utf8") as f:
        f.write(page(slots))
    with open(os.path.join(ROOT, "расписание.txt"), "w", encoding="utf8") as f:
        for s in slots:
            f.write(f"{s['date'].strftime('%d.%m')} {WD[s['date'].weekday()]} {s['time']}  {s['type']:<16} {s['cover']}\n"
                    f"      файл: {s['file']}\n")
    print("роликов:", len(slots), "не хватает файлов:", missing)
