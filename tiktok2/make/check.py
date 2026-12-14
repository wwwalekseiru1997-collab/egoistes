import sys, re, importlib.util
sys.path.insert(0, ".")
import engine
spec = importlib.util.spec_from_file_location("m", sys.argv[1]); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
VIZ = {"chart", "ma", "boll", "levels", "rsi", "macd", "callput"}
bad = 0
def err(v, msg):
    global bad; bad += 1; print(f"  [{v.get('id')}] {msg}")
print("роликов:", len(m.VIDEOS))
if len(m.VIDEOS) != 9: bad += 1; print("  нужно ровно 9")
for v in m.VIDEOS:
    for k in "id slug title hook scenes cta desc tags pin yt_title shorts".split():
        if k not in v: err(v, "нет поля " + k)
    if not re.fullmatch(r"[a-z0-9-]{5,40}", v["slug"]): err(v, "slug")
    if len(v["title"]) > 46: err(v, f"title длинный {len(v['title'])}")
    if len(v["yt_title"]) > 90: err(v, "yt_title длинный")
    if len(v["scenes"]) != 7: err(v, "сцен не 7")
    if len(v["tags"]) != 5 or v["tags"][0] != "трейдинг" or any(" " in t or "#" in t for t in v["tags"]): err(v, "tags")
    if not 180 <= len(v["desc"]) <= 340: err(v, f"desc {len(v['desc'])} знаков")
    if "#" in v["desc"]: err(v, "хэштег в desc")
    hw = len(engine.say(v["hook"]).split())
    if not 14 <= hw <= 26: err(v, f"hook {hw} слов")
    tot = 0
    for i, s in enumerate(v["scenes"]):
        if s.get("viz") not in VIZ: err(v, f"сцена {i} viz")
        if len(s["h"]) > 26: err(v, f"сцена {i} h длинный: {s['h']}")
        if not 2 <= len(s["pts"]) <= 3: err(v, f"сцена {i} пунктов {len(s['pts'])}")
        for p in s["pts"]:
            if len(p) > 34: err(v, f"сцена {i} пункт длинный ({len(p)}): {p}")
        if len(s.get("tag", "")) > 9: err(v, f"сцена {i} tag длинный")
        w = len(engine.say(s["say"]).split()); tot += w
        if not 24 <= w <= 40: err(v, f"сцена {i} say {w} слов")
    if v["scenes"][-1].get("tag") != "ИТОГ": err(v, "последняя сцена без tag ИТОГ")
    if not 205 <= tot <= 240: err(v, f"сумма say {tot} слов (нужно 205–240)")
    for txt in [v["hook"], v["cta"]] + [s["say"] for s in v["scenes"]]:
        sp = engine.say(txt)
        if re.search(r"\d", sp): err(v, "цифра в озвучке: " + sp[:70])
        if re.search(r"[A-Za-z]{2,}", sp): err(v, "латиница в озвучке: " + re.search(r"[A-Za-z]{2,}", sp).group(0))
        if re.search(r"[%$€]", sp): err(v, "знак %/$ в озвучке: " + sp[:70])
        for x in engine.sentences(txt):
            if len(engine.disp(x)) > 125: err(v, f"фраза длинная ({len(engine.disp(x))}): " + x[:50])
    if "xoption" in str(v) or "ксопшен" in str(v): err(v, "упоминание платформы")
print("ВСЁ В ПОРЯДКЕ" if not bad else f"ОШИБОК: {bad}")
