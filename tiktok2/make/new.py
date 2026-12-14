#!/usr/bin/env python3
"""Новая пачка (ролики 21–56). python3 new.py synth | build | список"""
import importlib, os, sys
from concurrent.futures import ThreadPoolExecutor
from multiprocessing import Pool

OUT = "/tmp/claude-0/s/438720990248/scratchpad/out/ролики"
H = [52, 48, 49, 56, 50, 51, 53, 54, 55]


def videos():
    by = {}
    for m in "efgh":
        try:
            mod = importlib.import_module("videos_" + m)
        except Exception as ex:
            print("нет", m, type(ex).__name__, file=sys.stderr)
            continue
        for v in mod.VIDEOS:
            by[v["id"]] = v
    order = []
    for i in range(9):
        order += [21 + i, H[i], 30 + i, 39 + i]
    return [dict(by[k], n=n + 1, long=True) for n, k in enumerate(order) if k in by]


def name(v):
    return f"{v['n']:02d}_{v['slug']}.mp4"


def run(v):
    import engine
    path = os.path.join(OUT, name(v))
    if os.path.exists(path):
        return name(v), None
    dur = engine.render(v, path + ".tmp.mp4", "Разбор")
    os.rename(path + ".tmp.mp4", path)
    return name(v), round(dur, 1)


if __name__ == "__main__":
    import engine
    vs = videos()
    if sys.argv[1] == "synth":
        texts = [engine.AD_SAY, engine.OUTRO_SAY]
        for v in vs:
            texts += [v["hook"] + " " + engine.INTRO_SAY, v["cta"]] + [s["say"] for s in v["scenes"]]
        segs = list(dict.fromkeys(" ".join(engine.say(x) for x in engine.sentences(t)) for t in texts))
        done = 0
        with ThreadPoolExecutor(int(sys.argv[2]) if len(sys.argv) > 2 else 3) as ex:
            for _ in ex.map(engine.tts_segment, segs):
                done += 1
                if done % 20 == 0:
                    print(done, "из", len(segs), flush=True)
        print("готово", len(segs))
    elif sys.argv[1] == "build":
        os.makedirs(OUT, exist_ok=True)
        with Pool(4) as p:
            for nm, dur in p.imap_unordered(run, vs):
                print(nm, dur, flush=True)
    else:
        for v in vs:
            print(v["n"], v["id"], v["title"])
