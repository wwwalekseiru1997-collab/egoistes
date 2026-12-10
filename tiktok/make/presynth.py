#!/usr/bin/env python3
"""Заранее озвучивает все сцены всех роликов, чтобы сборка шла без ожидания."""
import sys
from concurrent.futures import ThreadPoolExecutor
import build, engine

if __name__ == "__main__":
    texts = [engine.AD_SAY, engine.OUTRO_SAY]
    for v in build.all_videos():
        texts += [v["hook"] + " " + engine.INTRO_SAY, v["cta"]] + [s["say"] for s in v["scenes"]]
        texts += [x for sh in v["shorts"] for x in (sh["hook"], sh["cta"])]
    segs = list(dict.fromkeys(" ".join(engine.say(x) for x in engine.sentences(t)) for t in texts))
    voice = sys.argv[1] if len(sys.argv) > 1 else engine.EDGE_VOICE
    done = 0
    with ThreadPoolExecutor(2) as ex:
        for _ in ex.map(lambda s: engine.tts_segment(s, voice), segs):
            done += 1
            if done % 20 == 0:
                print(done, "из", len(segs), flush=True)
    print("готово", len(segs))
