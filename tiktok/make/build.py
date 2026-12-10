#!/usr/bin/env python3
"""Собирает ролики. Запуск: python3 build.py [номера роликов] — без номеров собирает все."""
import importlib
import json
import os
import sys
from multiprocessing import Pool

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "video")


def all_videos():
    vs = []
    for m in "abcd":
        try:
            vs += importlib.import_module("videos_" + m).VIDEOS
        except ModuleNotFoundError:
            pass
    return vs


def jobs(v):
    js = [(f"L{v['id']:02d}_{v['slug']}.mp4", dict(v, long=True), "Разбор")]
    for i, sh in enumerate(v["shorts"]):
        s = dict(id=v["id"] * 10 + i, seed=v["id"] * 31 + i * 7 + 1, title=sh["title"], hook=sh["hook"],
                 scenes=[v["scenes"][j] for j in sh["scenes"]], cta=sh["cta"], len="1 минута")
        js.append((f"S{v['id']:02d}{'abc'[i]}_{v['slug']}.mp4", s, "Коротко"))
    return js


def run(job):
    import engine
    name, v, label = job
    path = os.path.join(OUT, name)
    if os.path.exists(path):
        return name, None
    dur = engine.render(v, path + ".tmp.mp4", label)
    os.rename(path + ".tmp.mp4", path)
    return name, round(dur, 1)


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    ids = {int(a) for a in sys.argv[1:]}
    todo = [j for v in all_videos() if not ids or v["id"] in ids for j in jobs(v)]
    with Pool(3) as p:
        for name, dur in p.imap_unordered(run, todo):
            print(name, dur, flush=True)
