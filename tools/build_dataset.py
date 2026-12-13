"""Phase 0 (thesis/期末_靈活AI模型規劃.md): every recorded live game into one table of moments.

Each row is one moment (every `--every` snapshots, ~210 frames) of one game:
  features  ra2tools.state_features.Featurizer (the same code scores a live Snapshot)
  labels    dealt_30s / taken_30s: AI / our value destroyed in the next WINDOW frames (by object
            address, repairs not counted); won (1/0/NaN); win20: won before frame 25000 (the
            20-minute limit) (1/0/NaN when the log stops early without a result); end_frame
  meta      game (file stem), my / AI country, AI difficulty

  .venv\\Scripts\\python.exe tools\\build_dataset.py            -> datasets/states.csv.gz
"""
from __future__ import annotations

import argparse
import csv
import glob
import json
import sys
from multiprocessing import Pool
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from ra2opt import load_db  # noqa: E402
from ra2tools.state_features import FRAMES_20_MIN, Featurizer, ai_index, snapshot_from_row  # noqa: E402

WINDOW = 630      # frames ahead for the short-term exchange (~30 s)
MIN_FRAMES = 3000  # shorter logs are tests, not games

_db = None
_fz = None


def series_results() -> dict[str, dict]:
    """game stem -> {"result": 贏/輸/逾時, "win": frame, "lost": frame} from the series tables."""
    out = {}
    for tsv in glob.glob(str(ROOT / "logs" / "series_*.tsv")):
        stem = Path(tsv).stem
        with open(tsv, encoding="utf-8") as f:
            for row in csv.DictReader(f, delimiter="\t"):
                num = lambda k: float(row[k]) if row.get(k) not in (None, "") else None
                out[f"{stem}_{row['場次']}"] = {"result": row["結果"], "win": num("獲勝幀"), "lost": num("被擊敗幀")}
    return out


def _init():
    global _db, _fz
    _db = load_db()
    _fz = Featurizer(_db)


def holdings(snap, owner) -> dict[int, float]:
    """object address -> value, on or off the map (units inside a transport are not lost)."""
    return {o.address: _fz.value(o) for o in snap.objects if o.owner == owner and o.health > 0}


def lost(before: dict[int, float], after: dict[int, float]) -> float:
    return sum(max(v - after.get(a, 0.0), 0.0) for a, v in before.items())


def one_game(args) -> list[dict]:
    path, every, known = args
    snaps = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                break  # a log cut mid-line when the game was closed
            if "objects" in r and r.get("houses"):
                snaps.append(snapshot_from_row(r))
    if len(snaps) < 2 or snaps[-1].frame < MIN_FRAMES:
        return []
    me, ai = snaps[0].player_index, ai_index(snaps[0])
    if me is None or ai is None:
        return []
    win = loss = None
    for s in snaps:
        h = {x.index: x for x in s.houses}
        if win is None and h.get(ai) and h[ai].defeated:
            win = s.frame
        if loss is None and h.get(me) and h[me].defeated:
            loss = s.frame
        if win or loss:
            break
    k = known.get(Path(path).stem)
    if k:  # the series table also has wins the snapshots stopped short of
        win = win or (k["win"] if k["result"] == "贏" else None)
        loss = loss or (k["lost"] if k["result"] == "輸" else None)
    last = snaps[-1].frame
    timeout = k is not None and k["result"] == "逾時"
    won = 1.0 if win else 0.0 if (loss or timeout) else float("nan")
    if win:
        win20 = 1.0 if win <= FRAMES_20_MIN else 0.0
    elif loss or timeout or last > FRAMES_20_MIN:
        win20 = 0.0
    else:
        win20 = float("nan")
    end = win or loss or last
    h0 = {x.index: x for x in snaps[0].houses}
    meta = {"game": Path(path).stem, "me_country": h0[me].country, "ai_country": h0[ai].country,
            "ai_difficulty": h0[ai].ai_difficulty or "", "won": won, "win20": win20, "end_frame": end}
    frames = [s.frame for s in snaps]
    rows = []
    j = 0
    for i in range(0, len(snaps), every):
        s = snaps[i]
        if s.frame > end:
            break
        while j < len(snaps) - 1 and frames[j] < s.frame + WINDOW:
            j += 1
        if frames[j] < s.frame + WINDOW * 0.9:
            break  # the log ends before the window does
        nxt = snaps[j]
        row = dict(meta)
        row.update(_fz.features(s))
        row["dealt_30s"] = lost(holdings(s, ai), holdings(nxt, ai))
        row["taken_30s"] = lost(holdings(s, me), holdings(nxt, me))
        row["frames_left"] = end - s.frame
        rows.append(row)
    return rows


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--logs", nargs="*", default=[str(ROOT / "logs" / "*.jsonl")])
    ap.add_argument("--every", type=int, default=10)
    ap.add_argument("--out", default=str(ROOT / "datasets" / "states.csv.gz"))
    ap.add_argument("--jobs", type=int, default=10)
    args = ap.parse_args()
    import pandas as pd
    paths = sorted({p for pat in args.logs for p in glob.glob(pat)})
    known = series_results()
    with Pool(args.jobs, initializer=_init) as pool:
        games = pool.map(one_game, [(p, args.every, known) for p in paths], chunksize=1)
    rows = [r for g in games for r in g]
    df = pd.DataFrame(rows).fillna({c: 0.0 for c in {k for r in rows for k in r} if c.startswith(("me_u_", "ai_u_"))})
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(args.out, index=False)
    used = df.groupby("game").agg(won=("won", "first"), win20=("win20", "first"), rows=("frame", "size"))
    print(f"{len(paths)} 個紀錄檔 → {used.shape[0]} 場、{len(df)} 筆時刻、{df.shape[1]} 欄 → {args.out}")
    print(f"勝負：贏 {int((used.won == 1).sum())}、沒贏 {int((used.won == 0).sum())}、不明 {int(used.won.isna().sum())}；"
          f"20 分鐘內贏 {int((used.win20 == 1).sum())} 場")
    print(df.groupby(["ai_country", "ai_difficulty"]).game.nunique().to_string())


if __name__ == "__main__":
    main()
