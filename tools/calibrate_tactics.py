"""Check / fit the tactical simulator (ra2tools/tactics.py) against 30-second windows of live games.

Windows: moments of hard-AI games in datasets/states.csv.gz where at least `--min-action` of value
was destroyed in the next 30 s (fights, not walks). Each window starts the sim from the logged
snapshot and compares what each side lost by the end with what the log shows, for the same objects.

  replay  positions forced from the log each step: targeting and damage only
  free    our units walk to where the log has them at the end, the AI acts on its own
  ours    as free, but the AI's units follow the log: is the gap our movement or the AI's behaviour?

Fitting (--fit) tunes TacticsParams on the training games and reports on held-out games.
--folds K: K-fold cross-validation by game, every game held out once; free mode then uses the AI
mover trained without that fold (tools/train_ai_move.py --folds K --fold i).

  .venv\\Scripts\\python.exe tools\\calibrate_tactics.py [--mode replay|free] [--fit] [--windows 400]
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from dataclasses import asdict, replace
from multiprocessing import Pool
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from ra2opt import load_db  # noqa: E402
from ra2opt import load_calibration  # noqa: E402
from build_dataset import series_results  # noqa: E402
from ra2tools.state_features import ai_index, snapshot_from_row  # noqa: E402
from ra2tools.ai_move import HORIZON, AIMover  # noqa: E402
from ra2tools.tactics import Skirmish, Storm, TacticsParams, find_storms  # noqa: E402

WINDOW = 630
_db = _cal = _mover = None
_known: dict = {}
USE_MOVER = True   # free mode: AI units move by the learned model (False: they only chase)
MOVER_DIR = ROOT / "models" / "ai_move_holdout"   # trained without the held-out games (--holdout)


def _init(mover_dir=MOVER_DIR):
    global _db, _cal, _known, _mover
    _db = load_db()
    _mover = AIMover(mover_dir) if USE_MOVER else None
    _cal = load_calibration({"country": "Russians"})
    _known = series_results()


def load_game(game: str) -> list:
    snaps = []
    with open(ROOT / "logs" / f"{game}.jsonl", encoding="utf-8") as f:
        for line in f:
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                break
            if "objects" in r and r.get("houses"):
                snaps.append(snapshot_from_row(r))
    return snaps


def actual_lost(sk: Skirmish, end) -> tuple[float, float]:
    """What the same objects really lost by `end`: (ours, AI)."""
    hp_end = {o.address: max(o.health, 0) for o in end.objects}
    b = sk.battle
    out = [0.0, 0.0]
    for i, o in enumerate(sk.objs):
        left = min(hp_end.get(o.address, 0), sk.hp0[i])
        out[int(sk.side[i])] += b.cost[i] * (sk.hp0[i] - left) / max(b.max_hp[i], 1)
    return out[0], out[1]


def run_window(snaps, i: int, params: TacticsParams, mode: str, storms=()) -> tuple[float, float, float, float] | None:
    """`storms`: find_storms of the whole game (game frames)."""
    s0 = snaps[i]
    j = i
    while j < len(snaps) - 1 and snaps[j].frame < s0.frame + WINDOW:
        j += 1
    if snaps[j].frame < s0.frame + WINDOW * 0.9:
        return None
    me, ai = s0.player_index, ai_index(s0)
    objects = {o.address: o for o in s0.objects if o.on_map and o.health > 0}
    appear = {}
    for k in range(i + 1, j + 1):  # produced, dropped or chronoed in during the window
        for o in snaps[k].objects:
            if o.address not in objects and o.on_map and o.health > 0 and o.owner in (me, ai):
                objects[o.address] = o
                appear[o.address] = snaps[k].frame - s0.frame
    end = snaps[j].frame
    here = [Storm(x, y, a - s0.frame, b - s0.frame) for x, y, a, b in storms if a < end and b > s0.frame]
    vel = {}
    if mode == "free" and _mover is not None:  # where things were HORIZON frames before: the model's input
        b = i
        while b > 0 and s0.frame - snaps[b].frame < HORIZON:
            b -= 1
        then = {o.address: o for o in snaps[b].objects}
        vel = {a: (o.x - then[a].x, o.y - then[a].y) for a, o in objects.items() if a in then}
    sk = Skirmish(_db, list(objects.values()), me, ai, params=params, cal=_cal, appear=appear, storms=here,
                  mover=_mover if mode == "free" else None, velocity=vel)
    if sk.n == 0:
        return None
    if mode in ("free", "ours"):
        last = {}
        for k in range(i, j + 1):
            for o in snaps[k].objects:
                if o.owner == me and o.on_map and o.health > 0:
                    last[o.address] = (o.x, o.y)
        for o in sk.objs:
            if o.owner == me and o.address in last:
                sk.move(o.address, last[o.address])  # attack_move: worse on held-out (R² 0.49 -> 0.31)
    for k in range(i + 1, j + 1):
        sk.params = replace(sk.params, dt=max(snaps[k].frame - snaps[k - 1].frame, 1))
        forced = None
        if mode in ("replay", "ours"):
            forced = {sk.index[o.address]: (o.x, o.y) for o in snaps[k].objects
                      if o.address in sk.index and o.on_map and o.health > 0 and (mode == "replay" or o.owner == ai)}
        sk.step(forced)
    sim_me, sim_ai = sk.value_lost()
    act_me, act_ai = actual_lost(sk, snaps[j])
    return sim_me, sim_ai, act_me, act_ai


def test_games(min_action: float = 500.0, seed: int = 0) -> set[str]:
    """The held-out games (a quarter, by game). tools/train_ai_move.py --holdout leaves them out too,
    so a model of the AI trained on them can't leak into the held-out score."""
    return fold_games(0, 4, min_action, seed)


def mover_dir(fold: int | None = None, folds: int = 4) -> Path:
    """The AI mover trained without held-out fold `fold` (None: without test_games)."""
    if fold is None:
        return MOVER_DIR
    return ROOT / "models" / f"ai_move_fold{fold}of{folds}"


def fold_games(fold: int, folds: int, min_action: float = 500.0, seed: int = 0) -> set[str]:
    """Games of cross-validation fold `fold` of `folds` (fold 0 of 4 = test_games)."""
    import pandas as pd
    df = pd.read_csv(ROOT / "datasets" / "states.csv.gz", usecols=["game", "ai_difficulty", "dealt_30s", "taken_30s"])
    df = df[(df.ai_difficulty == "hard") & (df.dealt_30s + df.taken_30s >= min_action)]
    games = sorted(df.game.unique())
    random.Random(seed).shuffle(games)
    n = len(games)
    return set(games[n * fold // folds: n * (fold + 1) // folds])


def game_end(game: str, snaps) -> float:
    """Frame a side was defeated (series table or the log), inf if neither: when a side is defeated
    all it has left disappears at once, which is not combat (2026-11-13: v15 game 15, AI \"lost\"
    $23.6k of refineries and miners with none of our units near, 562 frames before the win)."""
    k = _known.get(game) or {}
    end = [f for f in (k.get("win"), k.get("lost")) if f]
    for s in snaps:
        if any(h.defeated for h in s.houses):
            end.append(s.frame)
            break
    return min(end) if end else float("inf")


def game_windows(args):
    game, frames, params, mode = args
    snaps = load_game(game)
    at = {s.frame: k for k, s in enumerate(snaps)}
    end = game_end(game, snaps)
    frames = [f for f in frames if f + WINDOW < end]
    storms = find_storms(_db, snaps, snaps[0].player_index, ai_index(snaps[0])) if snaps else []
    out = []
    for f in frames:
        k = at.get(f)
        if k is None:
            continue
        r = run_window(snaps, k, params, mode, storms)
        if r:
            out.append((game, f, *r))
    return out


def evaluate(windows: dict, params: TacticsParams, mode: str, jobs: int, mover=MOVER_DIR) -> np.ndarray:
    with Pool(jobs, initializer=_init, initargs=(mover,)) as pool:
        res = pool.map(game_windows, [(g, fs, params, mode) for g, fs in windows.items()], chunksize=1)
    return np.array([r[2:] for g in res for r in g], float)


def scores(a: np.ndarray) -> dict:
    out = {}
    for name, s, t in (("ours", 0, 2), ("ai", 1, 3)):
        sim, act = a[:, s], a[:, t]
        ss = ((act - sim) ** 2).sum()
        st = ((act - act.mean()) ** 2).sum()
        out[name] = {"r2": 1 - ss / st, "mae": float(np.abs(act - sim).mean()), "bias": float((sim - act).mean()),
                     "corr": float(np.corrcoef(sim, act)[0, 1])}
    return out


def show(title: str, a: np.ndarray) -> None:
    s = scores(a)
    print(f"{title}（{len(a)} 段）")
    for name, label in (("ours", "我方損失"), ("ai", "AI 損失")):
        x = s[name]
        print(f"  {label}：R² {x['r2']:.2f}  相關 {x['corr']:.2f}  平均誤差 ${x['mae']:.0f}  偏差 {x['bias']:+.0f}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--mode", choices=("replay", "free", "ours"), default="replay")
    ap.add_argument("--windows", type=int, default=400)
    ap.add_argument("--min-action", type=float, default=500.0)
    ap.add_argument("--fit", action="store_true")
    ap.add_argument("--jobs", type=int, default=12)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--set", nargs="*", default=[], metavar="KEY=VALUE",
                    help="start from these parameters (e.g. ai_repair=1.0); without --fit, just evaluate them")
    ap.add_argument("--fixed", nargs="*", default=[], help="parameters --fit must leave alone")
    ap.add_argument("--folds", type=int, default=1, help="K-fold cross-validation by game (1: the fixed test_games)")
    ap.add_argument("--save-folds", help="write each fold's parameters and the pooled held-out windows to this json")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    import pandas as pd
    df = pd.read_csv(ROOT / "datasets" / "states.csv.gz", usecols=["game", "frame", "ai_difficulty", "dealt_30s", "taken_30s"])
    df = df[(df.ai_difficulty == "hard") & (df.dealt_30s + df.taken_30s >= args.min_action)]
    games = sorted(df.game.unique())
    rows = df.sample(min(args.windows, len(df)), random_state=args.seed)
    start = TacticsParams(**{k: float(v) for k, v in (kv.split("=") for kv in args.set)})
    folds = range(args.folds) if args.folds > 1 else [None]
    print(f"模式 {args.mode}；{len(rows)} 段交戰，{len(games)} 場，"
          + (f"{args.folds} 折交叉驗證（按整場分）" if args.folds > 1 else "驗證 = 固定的四分之一場次"))
    pooled, fitted = [], []
    for fold in folds:
        held_out = test_games(args.min_action, args.seed) if fold is None else             fold_games(fold, args.folds, args.min_action, args.seed)
        mover = mover_dir(fold, args.folds)

        def split(test: bool) -> dict:
            out = {}
            for g, f in zip(rows.game, rows.frame):
                if (g in held_out) == test:
                    out.setdefault(g, []).append(int(f))
            return out
        train, test = split(False), split(True)
        tag = "" if fold is None else f"第 {fold + 1} 折："
        print(f"{tag}訓練 {sum(map(len, train.values()))} 段、驗證 {sum(map(len, test.values()))} 段")
        params = start
        if args.fit:
            params = fit(train, start, args, mover)
            fitted.append(asdict(params))
            if fold is None:
                out = ROOT / "models" / f"tactics_params_{args.mode}.json"
                out.parent.mkdir(exist_ok=True)
                out.write_text(json.dumps({"mode": args.mode, **asdict(params)}, indent=1), encoding="utf-8")
                print(f"  參數存到 {out}")
        a = evaluate(test, params, args.mode, args.jobs, mover)
        show(f"{tag}驗證場次（沒參與校正）", a)
        pooled.append(a)
    if len(pooled) > 1:
        show("全部折合併的驗證", np.vstack(pooled))
        for name in ("ours", "ai"):
            r = [scores(a)[name]["r2"] for a in pooled]
            print(f"  {'我方' if name == 'ours' else 'AI'} 各折 R² " + " ".join(f"{x:.2f}" for x in r)
                  + f"（標準差 {np.std(r):.2f}）")
        if fitted:
            print("  各折校正出的參數：")
            for k in fitted[0]:
                print(f"    {k}: " + " ".join(f"{p[k]:g}" for p in fitted))
    if args.save_folds:
        Path(args.save_folds).write_text(json.dumps({"fitted": fitted,
                                                    "pooled": np.vstack(pooled).tolist()}), encoding="utf-8")


def fit(train: dict, params: TacticsParams, args, mover) -> TacticsParams:
    """Coordinate descent on the summed squared error of both sides, over the training windows."""
    show(f"起始參數 {asdict(params)}，訓練場次", evaluate(train, params, args.mode, args.jobs, mover))
    grid = {"ai_damage": [0.15, 0.2, 0.25, 0.3, 0.4, 0.5, 0.6, 0.8, 1.0, 1.25], "our_damage": [0.2, 0.3, 0.4, 0.5, 0.6, 0.8, 1.0],
            "storm": [0.0, 0.5, 0.75, 1.0, 1.25, 1.5],
            "garrison": [0.25, 0.5, 0.75, 1.0], "ai_repair": [0.0, 0.5, 1.0, 1.5]}
    if args.mode != "replay":  # positions are forced in replay: who notices whom barely matters there
        grid.update({"acquire": [0.0, 2.0, 4.0], "ai_chase": [0.0, 4.0, 8.0, 12.0]})
    for key in args.fixed:
        grid.pop(key, None)
    loss = lambda a: ((a[:, 0] - a[:, 2]) ** 2).sum() + ((a[:, 1] - a[:, 3]) ** 2).sum()
    best = loss(evaluate(train, params, args.mode, args.jobs, mover))
    for _ in range(2):
        for key, values in grid.items():
            for v in values:
                trial = replace(params, **{key: v})
                l = loss(evaluate(train, trial, args.mode, args.jobs, mover))
                if l < best:
                    best, params = l, trial
        print(f"  參數 {asdict(params)}")
    show("校正後，訓練場次", evaluate(train, params, args.mode, args.jobs, mover))
    return params

if __name__ == "__main__":
    main()
