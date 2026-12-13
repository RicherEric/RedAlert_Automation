"""Train the AI movement model (ra2tools/ai_move.py) from the hard-AI live logs.

Rows: every `--every`-th snapshot, every mobile AI combat unit on the map that is still there
ai_move.HORIZON frames later; target its displacement. Teleports (> ai_move.JUMP cells) are dropped.
Validated by game (GroupKFold), then fitted on everything with --save.

  .venv\\Scripts\\python.exe tools\\train_ai_move.py [--save]
"""
from __future__ import annotations

import argparse
import json
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from calibrate_tactics import fold_games, load_game, mover_dir, test_games  # noqa: E402
from ra2opt import load_db  # noqa: E402
from ra2tools.ai_move import FEATURES, HORIZON, JUMP, MODEL_DIR, features, moves, static_of  # noqa: E402
from ra2tools.state_features import ai_index  # noqa: E402

PARAMS = dict(n_estimators=300, learning_rate=0.05, num_leaves=31, min_child_samples=50, verbose=-1)
_db = None


def _init():
    global _db
    _db = load_db()


def at_frame(snaps, k, frames_back):
    """Index of the snapshot about `frames_back` frames before k (k itself if none)."""
    j = k
    while j > 0 and snaps[k].frame - snaps[j].frame < frames_back:
        j -= 1
    return j


def game_rows(args):
    game, every = args
    snaps = load_game(game)
    if len(snaps) < 50:
        return None
    me, ai = snaps[0].player_index, ai_index(snaps[0])
    X, Y = [], []
    for k in range(0, len(snaps), every):
        s = snaps[k]
        a, b = at_frame(snaps, k, HORIZON), k
        while b < len(snaps) - 1 and snaps[b].frame - s.frame < HORIZON:
            b += 1
        if a == k or snaps[b].frame - s.frame < HORIZON * 0.9:
            continue
        before = {o.address: o for o in snaps[a].objects}
        after = {o.address: o for o in snaps[b].objects}
        ours = [o for o in s.objects if o.owner == me and o.on_map and o.health > 0]
        op = np.array([[o.x, o.y] for o in ours], float).reshape(-1, 2)
        ob = np.array([o.kind == "building" for o in ours], bool)
        ab = np.array([[o.x, o.y] for o in s.objects if o.owner == ai and o.health > 0 and o.kind == "building"],
                      float).reshape(-1, 2)
        units = []
        for o in s.objects:
            t = _db.technos.get(o.type_id)
            if o.owner != ai or not o.on_map or o.health <= 0 or not moves(t):
                continue
            p, q = before.get(o.address), after.get(o.address)
            if p is None or q is None or not q.on_map:
                continue
            v, dxy = (o.x - p.x, o.y - p.y), (q.x - o.x, q.y - o.y)
            if np.hypot(*v) > JUMP or np.hypot(*dxy) > JUMP:
                continue
            units.append((o, t, v, dxy))
        if not units:
            continue
        pos = np.array([[o.x, o.y] for o, *_ in units], float)
        vel = np.array([v for *_, v, _ in units], float)
        static = np.array([static_of(t) for _, t, *_ in units], float)
        hp = np.array([o.health / max(t.strength, 1) for o, t, *_ in units], float)
        X.append(features(pos, vel, static, hp, op, ob, ab))
        Y.append(np.array([d for *_, d in units], float))
    if not X:
        return None
    return game, np.vstack(X), np.vstack(Y)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--every", type=int, default=5)
    ap.add_argument("--save", action="store_true")
    ap.add_argument("--holdout", action="store_true",
                    help="leave out calibrate_tactics' held-out games, save to models/ai_move_holdout")
    ap.add_argument("--folds", type=int, default=0,
                    help="with --save: one model per cross-validation fold, each without that fold's games")
    ap.add_argument("--jobs", type=int, default=12)
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    import lightgbm as lgb
    import pandas as pd
    from sklearn.model_selection import GroupKFold
    df = pd.read_csv(ROOT / "datasets" / "states.csv.gz", usecols=["game", "ai_difficulty"])
    games = sorted(df[df.ai_difficulty == "hard"].game.unique())
    out_dir = MODEL_DIR
    if args.holdout:
        games = [g for g in games if g not in test_games()]
        out_dir = MODEL_DIR.with_name("ai_move_holdout")
    with Pool(args.jobs, initializer=_init) as pool:
        res = [r for r in pool.map(game_rows, [(g, args.every) for g in games], chunksize=1) if r]
    X = np.vstack([r[1] for r in res])
    Y = np.vstack([r[2] for r in res])
    groups = np.concatenate([[r[0]] * len(r[1]) for r in res])
    moving = np.hypot(*Y.T) > 0.5
    print(f"{len(res)} 場、{len(X)} 筆 AI 單位 × 時刻，{HORIZON} 幀內有移動的 {moving.mean():.0%}")
    pred = np.zeros_like(Y)
    for tr, te in GroupKFold(5).split(X, groups=groups):
        for c in range(2):
            pred[te, c] = lgb.LGBMRegressor(**PARAMS).fit(X[tr], Y[tr, c]).predict(X[te])

    def report(name, p):
        e = np.hypot(*(Y - p).T)
        r2 = 1 - ((Y - p) ** 2).sum() / (Y ** 2).sum()
        print(f"  {name:8} R² {r2:.2f}  平均誤差 {e.mean():.2f} 格（移動中的 {e[moving].mean():.2f}）")
        return r2
    report("不動", np.zeros_like(Y))
    report("照原速", X[:, [FEATURES.index("vx"), FEATURES.index("vy")]])
    r2 = report("模型", pred)
    if not args.save:
        return
    targets = [(out_dir, np.ones(len(X), bool))]
    if args.folds:
        targets = [(mover_dir(i, args.folds), ~np.isin(groups, list(fold_games(i, args.folds))))
                   for i in range(args.folds)]
    for d, keep in targets:
        d.mkdir(parents=True, exist_ok=True)
        for c, name in enumerate(("dx", "dy")):
            m = lgb.LGBMRegressor(**PARAMS).fit(pd.DataFrame(X[keep], columns=FEATURES), Y[keep, c])
            m.booster_.save_model(str(d / f"{name}.txt"))
        (d / "meta.json").write_text(json.dumps({"features": FEATURES, "horizon": HORIZON, "cv_r2": r2,
                                                 "games": len(set(groups[keep])), "rows": int(keep.sum())}, indent=1),
                                     encoding="utf-8")
        print(f"模型存到 {d}（{len(set(groups[keep]))} 場）")


if __name__ == "__main__":
    main()
