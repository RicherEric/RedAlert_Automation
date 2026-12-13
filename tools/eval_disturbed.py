"""The build model on the live plan with live events (paradrops, raid losses), in the sim.

Step 2 of the flexible-AI plan (2026-11-15): compare models on what went wrong live
(series_v20: 7 war factories; a stage that never ended), not only on the GA teacher's tasks.
Both stages as live (first_stage, then everything), the same Disturbance schedules per seed.

  .venv\\Scripts\\python.exe tools\\eval_disturbed.py models\\build_v1_20261115 models\\build --seeds 40
"""
from __future__ import annotations

import argparse
import random
import sys
from collections import Counter
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

TARGETS = dict(APOC=10, BORIS=1, E2=3, FLAKT=2, HTK=8, V3=4, ZEP=1)
EARLY = dict(E2=4, HARV=2, NAREFN=1, SENGINEER=2, NAINDP=1, NAWEAP=1)


def capped(db, env, obs, cap: int | None):
    """The live factory cap (PolicyExecutor: MAX_FACTORIES per queue, or the target count)."""
    if cap is None:
        return obs
    made = Counter(db.technos[t].factory for t, n in env.state.owned.items() for _ in range(n)
                   if db.technos.get(t) is not None and db.technos[t].factory)
    mask = obs.mask.copy()
    for i, t in enumerate(env.vocab):
        f = db.technos[t].factory
        if f and made[f] >= max(cap, env.targets.get(t, 0)):
            mask[i + 1] = False
    return replace(obs, mask=mask)


def run(db, cal, policy, seed: int, disturb: bool, cap: int | None = None) -> dict:
    from ra2tools.env import BuildEnv
    from ra2tools.live_policy import first_stage
    from ra2tools.teacher import Disturbance
    rng = random.Random(seed)
    events = Disturbance.draw(random.Random(seed), "Russians") if disturb else Disturbance()
    if disturb and events.gift is None and not events.losses:  # every seed disturbed here
        events = Disturbance(gift=("E2", 9), gift_at=random.Random(seed).uniform(4000, 9000),
                             losses=[random.Random(seed + 1).uniform(6000, 20000)])
    total = dict(Counter(TARGETS) + Counter(EARLY))
    weights = {"frames": 1.0, "spent": 0.0}
    state, stages = None, [first_stage(db, "Russians", EARLY), total]
    for i, targets in enumerate(stages):
        env = BuildEnv(db, "Russians", targets, cal, vocab=policy.vocab, max_frames=40000)
        obs = env.reset(state)
        steps = 0
        while obs is not None and steps < 2000:
            if events.apply(db, env, rng):
                if env.finished(env.state):
                    break
                obs = env.redo(obs)
                if obs is None:
                    break
            obs = env.step(policy.act(env, capped(db, env, obs, cap), weights))
            steps += 1
        state = env.state
        if not env.finished(state):
            return {"finished": False, "stage": i, "frame": state.frame, "factories": state.owned["NAWEAP"],
                    "events": events.log}
    return {"finished": True, "frame": state.frame, "factories": state.owned["NAWEAP"], "spent": state.spent,
            "events": events.log}


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("models", nargs="+")
    ap.add_argument("--seeds", type=int, default=30)
    ap.add_argument("--cap", type=int, help="實機的工廠上限（live_policy.MAX_FACTORIES = 3）")
    args = ap.parse_args()
    from datagen import load
    from ra2tools.policy import BuildPolicy
    db, cal = load()
    cal = replace(cal, start_credits=10000)
    for path in args.models:
        policy = BuildPolicy(Path(path))
        for disturb in (False, True):
            rs = [run(db, cal, policy, s, disturb, args.cap) for s in range(args.seeds if disturb else 1)]
            done = [r for r in rs if r["finished"]]
            frames = sorted(r["frame"] for r in done)
            fac = Counter(r["factories"] for r in rs)
            print(f"{path:32} {'有干擾' if disturb else '無干擾'}：完成 {len(done)}/{len(rs)}，"
                  f"完成幀中位數 {frames[len(frames) // 2] if frames else 0:.0f}，戰車工廠數 {dict(sorted(fac.items()))}，"
                  f"解卡 {policy.unstuck}")
            for r in rs:
                if not r["finished"]:
                    print(f"    沒完成：階段 {r['stage']}，停在第 {r['frame']:.0f} 幀，事件 {r['events']}")


if __name__ == "__main__":
    main()
