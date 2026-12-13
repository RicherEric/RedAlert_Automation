"""Replay a recorded live game through the build-stage logic of the current code, offline.

Live stalls (a stage that never ends, so the army never leaves) have each come from a new cause
and each cost a live game to find (series_v20 games 2-4). This feeds a game's recorded snapshots
(logs/<tag>.jsonl) and its build events (logs/<tag>.txt) to PolicyExecutor's stage logic as it is
now (done, the STALL_FRAMES safety net) and to the scouting strategy, and prints when each stage
would have ended, against what the game did. It decides nothing live: no bridge, no model.

  .venv\\Scripts\\python.exe tools\\replay_build.py series_v20_scout_20261115_3
"""
from __future__ import annotations

import argparse
import ast
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

EVENT = re.compile(r"^\s+(\d+) 幀  (start|done|lost|cancel)\s+.*\((\w+)\)")
DROP = re.compile(r"^\s+(\d+) 幀  傘兵空降 ")
PLAN = re.compile(r"目標 (\{.*?\})(?:，先蓋 (\{.*?\}))?")


class Silent:
    """A bridge that accepts every order and does nothing."""
    def __getattr__(self, name):
        return lambda *a, **kw: None


def read_text(path: Path):
    targets = early = None
    events = []
    for line in path.read_text(encoding="utf-8").splitlines():
        m = PLAN.search(line)
        if m and targets is None:
            targets = ast.literal_eval(m.group(1))
            early = ast.literal_eval(m.group(2)) if m.group(2) else {}
        m = EVENT.match(line)
        if m:
            events.append((int(m.group(1)), m.group(2), m.group(3)))
        m = DROP.match(line)
        if m:
            events.append((int(m.group(1)), "drop", ""))
    return targets, early, events


def replay(tag: str, scout: bool = True, stall: int | None = None) -> dict:
    from calibrate_tactics import load_game

    import execute
    from ra2opt import load_calibration, load_db
    from ra2tools.env import MCVS, BuildEnv
    from ra2tools.live_policy import PolicyExecutor, first_stage
    from ra2tools.steward import Steward

    db = load_db()
    targets, early, events = read_text(ROOT / "logs" / f"{tag}.txt")
    if targets is None:
        raise SystemExit(f"{tag}.txt 裡找不到「目標 {{...}}」")
    total = dict(Counter(targets) + Counter(early))
    snaps = load_game(tag)
    if not snaps:
        raise SystemExit(f"{tag}.jsonl 沒有快照")
    country = snaps[0].player.country if snaps[0].player else "Russians"
    cal = load_calibration({"country": country}).as_bot()
    env = BuildEnv(db, country, first_stage(db, country, early) if early else total, cal)
    ex = PolicyExecutor(db, [], Silent(), env=env, then=total if early else None)
    if stall is not None:
        ex.stall_frames = stall
    ex.deploy_frame = snaps[0].frame
    ex.army = Counter({t: n for t, n in ex.owned(snaps[0]).items()
                       if t not in MCVS and db.technos.get(t) is not None and db.technos[t].kind != "building"})
    steward = Steward(db, Silent(), country, garrison=0)
    from ra2tools.paradrop import DROPS
    drop = DROPS["ParaDropSpecial" if country == "Russians" else "AmerParaDropSpecial"]
    out = {"stage": None, "done": None, "forced": [], "frames": snaps[-1].frame}
    for snap in snaps:
        ex._snap = snap
        ex.events = [e for e in events if e[0] <= snap.frame and e[1] != "drop"]
        kind, n = drop
        ex.gifts = Counter({kind: n * sum(1 for e in events if e[0] <= snap.frame and e[1] == "drop")})
        if scout:
            steward.tick(snap)
            execute.scout(steward, snap, ex, total)
        ex._watch(snap)
        if ex.done:
            out["done"] = snap.frame
            break
        if ex.then is None and out["stage"] is None:
            out["stage"] = snap.frame
    out["forced"] = ex.forced
    out["targets"] = dict(ex.targets)
    out["short"] = {t: f"{ex._have()[t]}/{n}" for t, n in ex.targets.items() if ex._have()[t] < n}
    return out


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("tags", nargs="+", help="logs/ 底下的場次名稱（不含副檔名）")
    ap.add_argument("--no-scout", dest="scout", action="store_false", help="不跑偵察戰略（execute.scout）")
    ap.add_argument("--stall", type=int, help="安全網幀數（預設 live_policy.STALL_FRAMES）")
    args = ap.parse_args()
    for tag in args.tags:
        r = replay(tag, args.scout, args.stall)
        print(f"{tag}（記錄到第 {r['frames']} 幀）")
        print(f"  開局階段結束：{r['stage'] if r['stage'] is not None else '沒有結束'}")
        print(f"  建造完成（可以出發）：{r['done'] if r['done'] is not None else '沒有完成'}")
        for frame, stage, why in r["forced"]:
            print(f"  安全網 第 {frame} 幀：{why}")
        if r["done"] is None:
            print(f"  卡在 {r['targets']}，還缺 {r['short']}")


if __name__ == "__main__":
    main()
