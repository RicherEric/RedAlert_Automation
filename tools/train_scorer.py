"""Phase 1 (thesis/期末_靈活AI模型規劃.md): the scoring model, from datasets/states.csv.gz.

Heads (LightGBM):
  dealt_30s / taken_30s   AI / our value destroyed in the next 30 s (regression, every game)
  won / win20             win, win within 20 minutes (classification, games with a known result)
  to_win                  frames until the win (regression, won games only): how near the win is,
                          for the tactic planner once the chance to win no longer moves (0.99 after
                          the AI's construction yard falls). Checked against frame alone.

Validated by game (GroupKFold): a test game never shows up in training, moments of one game are
too alike for a random split to mean anything. Prints the scores against a constant baseline and,
with --save, fits on everything and writes models/scorer/.

  .venv\\Scripts\\python.exe tools\\train_scorer.py [--save]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, r2_score, roc_auc_score
from sklearn.model_selection import GroupKFold

ROOT = Path(__file__).resolve().parent.parent
META = ["game", "me_country", "ai_country", "ai_difficulty"]
LABELS = ["won", "win20", "end_frame", "dealt_30s", "taken_30s", "frames_left"]
PARAMS = dict(n_estimators=300, learning_rate=0.05, num_leaves=15, min_child_samples=40,
              subsample=0.8, subsample_freq=1, colsample_bytree=0.8, reg_lambda=1.0, verbose=-1)


def features(df: pd.DataFrame) -> list[str]:
    return [c for c in df.columns if c not in META + LABELS]


def cv_regress(df, cols, target, groups, folds=5):
    pred = np.zeros(len(df))
    for tr, te in GroupKFold(folds).split(df, groups=groups):
        m = lgb.LGBMRegressor(**PARAMS).fit(df.iloc[tr][cols], df.iloc[tr][target])
        pred[te] = m.predict(df.iloc[te][cols])
    y = df[target].to_numpy()
    base = np.zeros(len(df))
    for tr, te in GroupKFold(folds).split(df, groups=groups):
        base[te] = y[tr].mean()
    return pred, {"r2": r2_score(y, pred), "mae": mean_absolute_error(y, pred),
                  "mae_baseline": mean_absolute_error(y, base)}


def cv_classify(df, cols, target, groups, folds=5):
    pred = np.zeros(len(df))
    for tr, te in GroupKFold(folds).split(df, groups=groups):
        m = lgb.LGBMClassifier(**PARAMS).fit(df.iloc[tr][cols], df.iloc[tr][target].astype(int))
        pred[te] = m.predict_proba(df.iloc[te][cols])[:, 1]
    return pred, {"auc": roc_auc_score(df[target], pred)}


def by_moment(df, pred, target, at=(8000, 12000, 16000, 20000)):
    """Game-level AUC from the moment closest to each frame: how early does it know?"""
    out = {}
    d = df[["game", "frame", target]].assign(p=pred)
    for f in at:
        rows = d.loc[(d.frame - f).abs().groupby(d.game).idxmin()]
        rows = rows[(rows.frame - f).abs() <= 400]
        if rows[target].nunique() == 2:
            out[f] = (roc_auc_score(rows[target], rows.p), len(rows))
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data", default=str(ROOT / "datasets" / "states.csv.gz"))
    ap.add_argument("--save", action="store_true")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    df = pd.read_csv(args.data)
    df = df[df.ai_difficulty == "hard"].reset_index(drop=True).copy()
    cols = features(df)
    print(f"冷酷 AI：{df.game.nunique()} 場、{len(df)} 筆時刻、{len(cols)} 個特徵\n")
    report = {}
    for target in ("dealt_30s", "taken_30s"):
        _, s = cv_regress(df, cols, target, df.game)
        report[target] = s
        print(f"{target:10} R² {s['r2']:.2f}  平均誤差 ${s['mae']:.0f}（只猜平均值 ${s['mae_baseline']:.0f}）")
    for target in ("won", "win20"):
        d = df[df[target].notna()].reset_index(drop=True)
        pred, s = cv_classify(d, cols, target, d.game)
        early = by_moment(d, pred, target)
        report[target] = {**s, "by_frame": early}
        pos = d.groupby("game")[target].first()
        print(f"{target:10} {len(pos)} 場（{int(pos.sum())} 場是）  每筆 AUC {s['auc']:.2f}  "
              + "  ".join(f"第 {f} 幀 AUC {a:.2f}（{n} 場）" for f, (a, n) in early.items()))
    w = df[df.won == 1].reset_index(drop=True).assign(to_win=lambda d: d.frames_left)
    pred, s = cv_regress(w, cols, "to_win", w.game)
    only_frame, sf = cv_regress(w, ["frame"], "to_win", w.game)
    late = (w.frame >= 18000).to_numpy()
    y = w.to_win.to_numpy()
    s["late"] = {"mae": float(np.abs(y - pred)[late].mean()), "mae_frame_only": float(np.abs(y - only_frame)[late].mean()),
                 "rows": int(late.sum())}
    s["mae_frame_only"] = sf["mae"]
    report["to_win"] = s
    print(f"to_win     {w.game.nunique()} 場  R² {s['r2']:.2f}  平均誤差 {s['mae']:.0f} 幀"
          f"（只看幀數 {sf['mae']:.0f}、只猜平均 {s['mae_baseline']:.0f}）；第 18000 幀以後 {s['late']['mae']:.0f} 幀"
          f"（只看幀數 {s['late']['mae_frame_only']:.0f}，{late.sum()} 筆）")
    if args.save:
        out = ROOT / "models" / "scorer"
        out.mkdir(parents=True, exist_ok=True)
        lgb.LGBMRegressor(**PARAMS).fit(w[cols], w["to_win"]).booster_.save_model(str(out / "to_win.txt"))
        for target in ("dealt_30s", "taken_30s"):
            lgb.LGBMRegressor(**PARAMS).fit(df[cols], df[target]).booster_.save_model(str(out / f"{target}.txt"))
        for target in ("won", "win20"):
            d = df[df[target].notna()]
            lgb.LGBMClassifier(**PARAMS).fit(d[cols], d[target].astype(int)).booster_.save_model(str(out / f"{target}.txt"))
        (out / "meta.json").write_text(json.dumps({"features": cols, "cv": report}, ensure_ascii=False, indent=1,
                                                  default=str), encoding="utf-8")
        print(f"\n模型存到 {out}")


if __name__ == "__main__":
    main()
