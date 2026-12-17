"""Multi-objective search against every recorded hard-AI game at once (VictoryProblem robust mode):
win rate over the games, mean victory frame, spent, army left. TopK seeds as in ra2opt victory.

    .venv\Scripts\python.exe tools\robust_search.py scenarios\soviet_vs_hard_quantile.toml
    .venv\Scripts\python.exe tools\robust_search.py scenarios\americans_vs_hard_soviet.toml

[victory] logs / template / results_prefix pick the recorded games, the opponent template and the
results file name; without them it is the original matchup (Soviet vs the hard American AI).
"""
from __future__ import annotations

import argparse
import glob
import json
import subprocess
import sys
import time
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from ra2opt import label, load_calibration, load_db  # noqa: E402
from ra2tools.mission import choose_victory, pareto, victory_problem, victory_seeds  # noqa: E402
from ra2tools.opponent import Opponent, games_from_logs  # noqa: E402

LOGS = ["logs/ai_hard.jsonl", "logs/battle_hard*.jsonl", "logs/observe_hard_[0-9].jsonl", "logs/challenge_hard_q.jsonl",
        "logs/challenge_hard_robust*.jsonl", "logs/series_hard_2*_[0-9].jsonl",
        "logs/series_v4_2*.jsonl", "logs/series_v5_2*.jsonl", "logs/series_v6_2*.jsonl", "logs/series_v7_2*.jsonl",
        "logs/series_v8_2*.jsonl", "logs/series_v10_2*.jsonl",
        "logs/series_v11_2*.jsonl", "logs/series_v12_2*.jsonl", "logs/series_v13_2*.jsonl"]  # games under 16000 frames (aborted 2, 3) are skipped
PREFER = {"win_rate": 1.0, "frames": 0.4, "spent": 0.2, "survive": 0.2}


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    ap = argparse.ArgumentParser()
    ap.add_argument("scenario")
    ap.add_argument("--template", help="同難度的對手 json（預設 [victory] template，再預設 hard_americans_firestorm）")
    ap.add_argument("--generations", type=int)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--workers", type=int, help="override [victory] workers (fewer = less memory)")
    args = ap.parse_args()
    cfg = tomllib.loads(Path(args.scenario).read_text(encoding="utf-8"))
    v = cfg["victory"]
    prefer = v.get("robust_prefer", PREFER)  # e.g. frames first for the shortest time per win
    db = load_db()
    logs = v.get("logs", LOGS)
    template = args.template or v.get("template", "calibration/opponents/hard_americans_firestorm.json")
    prefix = v.get("results_prefix", "soviet_vs_hard_robust")
    paths = [p for pattern in logs for p in sorted(glob.glob(str(ROOT / pattern)))]
    # min_frames (2026-11-11): at 16000 nearly every series_v6/v7 game was dropped (the record
    # stops when we reach the AI, ~16000 there), leaving only later, stronger AIs for an early army.
    games = games_from_logs(db, paths, Opponent.load(ROOT / template), min_frames=v.get("min_frames", 16000))
    print(f"對手：{len(games)} 場真實對局（{', '.join(g.name for g in games)}）")
    v = {**v, **({"workers": args.workers} if args.workers else {})}
    cfg = {**cfg, "victory": {**v, "robust": True}}
    problem = victory_problem(db, cfg, load_calibration(cfg), games, model=str(ROOT / "models" / "build"))
    known = list(v.get("seeds", []))
    patterns = v.get("seed_results", [])
    for pattern in [patterns] if isinstance(patterns, str) else patterns + [f"results/{prefix}_*.json"]:
        for path in sorted(glob.glob(str(ROOT / pattern))):
            front = json.loads(Path(path).read_text(encoding="utf-8")).get("front", [])  # not the _cv_ results
            known += [{**r["army"], **({"early": r["early"]} if r.get("early") else {})}
                      for r in front if r.get("feasible")]
    pop = v.get("pop_size", 60)
    seeds = victory_seeds(problem, known, v.get("top_k", pop // 4), workers=v.get("workers", 1))
    print(f"初始族群：{len(known)} 個已知方案中挑最好的 {len(seeds)} 個，其餘隨機")
    stamp = time.strftime('%Y%m%d_%H%M%S')
    generations = args.generations or v.get("generations", 40)
    # Everything the report needs to describe and repeat the run (2026-12-13, user)
    settings = {"scenario": args.scenario, "seed": args.seed, "pop_size": pop, "generations": generations,
                "top_k": v.get("top_k", pop // 4), "workers": v.get("workers", 1), "tournament": 2,
                "crossover_rate": 0.7, "objectives": ["-win_rate", "frames_per_win", "spent", "-army_left"],
                "pick": "shortest frames per win" if v.get("fail_frames") else prefer,
                "fail_frames": v.get("fail_frames"), "min_frames": v.get("min_frames", 16000),
                "max_units": v.get("max_units"), "max_early": v.get("max_early"), "candidates": problem.candidates,
                "early": problem.early, "combat": cfg.get("combat", {}), "model": "models/build",
                "commit": subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True,
                                         text=True).stdout.strip(),
                "known_plans": len(known), "seeds": [{"army": problem.army(g), "early": problem.early_of(g)} for g in seeds],
                "games": [g.name for g in games], "template": template, "country": cfg["country"], "started": time.strftime('%Y-%m-%d %H:%M:%S')}
    gen_csv = ROOT / "results" / f"{prefix}_{stamp}_generations.csv"
    gen_csv.write_text("generation,seconds,front_size,best_frames_per_win,its_win_rate,best_win_rate,its_spent,its_ready,its_plan\n",
                       encoding="utf-8")
    gen_log = []
    t0 = time.time()

    def on_generation(g, front):
        """Per generation: the front's shortest time per win (with its plan) and best win rate,
        written at once so an interrupted run keeps its convergence curve."""
        ok = [e for e in front if e.feasible] or front
        b = min(ok, key=lambda e: e.objectives[1])
        plan = " ".join(f"{t}={n}" for t, n in sorted(b.info["army"].items())) + (
            " | early " + " ".join(f"{t}={n}" for t, n in sorted(b.info["early"].items())) if b.info["early"] else "")
        row = {"generation": g, "seconds": round(time.time() - t0), "front_size": len(front),
               "best_frames_per_win": round(b.objectives[1]), "its_win_rate": round(-b.objectives[0], 4),
               "best_win_rate": round(max(-e.objectives[0] for e in ok), 4), "its_spent": round(b.objectives[2]),
               "its_ready": round(b.info["finish_frame"]), "its_plan": plan}
        gen_log.append(row)
        with open(gen_csv, "a", encoding="utf-8") as f:
            f.write(",".join(str(row[k]) for k in row) + "\n")
        print(f"  第 {g:>2} 代  前緣 {len(front)} 個  每贏一場 {row['best_frames_per_win']:>6} 幀"
              f"（勝率 {row['its_win_rate']:.0%}）  {row['seconds']:5}s  {plan}")

    res = pareto(problem, pop_size=pop, generations=generations, seed=args.seed,
                 workers=v.get("workers", 1), seeds=seeds, on_generation=on_generation)
    pick = choose_victory(problem, res, prefer)
    if v.get("fail_frames"):  # time per win already weighs the win rate: take the shortest (the
        # unnormalised Tchebycheff pick chose a 43% plan over an 84% one that was faster, 2026-11-12)
        pick = min(range(len(res.front)), key=lambda i: res.evals[i].objectives[1])
    rows = []
    order = sorted(range(len(res.front)), key=lambda i: (res.evals[i].objectives[0], res.evals[i].objectives[1]))
    print(f"\n=== 前緣 {len(res.front)} 個（依勝率排序）===\n   #  勝率  平均幀    花費  剩下   蓋好  部隊")
    for i in order:
        g, ev = res.front[i], res.evals[i]
        army, early = problem.army(g), problem.early_of(g)
        rate, mean, spent, left = -ev.objectives[0], ev.objectives[1], ev.objectives[2], -ev.objectives[3]
        print(f"{'←' if i == pick else ' '} {i:>2} {rate:>5.0%} {mean:>7.0f} {spent:>7.0f} {left:>4.0%} "
              f"{ev.info['finish_frame']:>6.0f}  "
              + (("先蓋 " + ", ".join(f"{label(db, t)}x{n}" for t, n in early.items()) + " → ") if early else "")
              + ", ".join(f"{label(db, t)}x{n}" for t, n in army.items()))
        rows.append({"army": army, "early": early, "win_rate": rate, "mean_frame": mean, "spent": spent,
                     "survive": left, "ready": ev.info["finish_frame"], "feasible": ev.feasible,
                     "games": {o.name: ev.info["vs"][o.name]["victory_frame"] for o in games}})
    c = rows[order.index(pick)]
    print(f"\n偏好 {prefer} → 第 {pick} 個：勝率 {c['win_rate']:.0%}，花費 ${c['spent']:.0f}")
    for name, w in c["games"].items():
        print(f"  {name:<20} " + (f"第 {w:.0f} 幀獲勝" if w else "輸"))
    print("實機執行：execute.py --attack --targets " + " ".join(f"{t}={n}" for t, n in c["army"].items())
          + (" --early " + " ".join(f"{t}={n}" for t, n in c["early"].items()) if c["early"] else ""))
    out = ROOT / "results" / f"{prefix}_{stamp}.json"
    settings["finished"] = time.strftime('%Y-%m-%d %H:%M:%S')
    out.write_text(json.dumps({"games": [g.name for g in games], "preference": prefer, "front": rows,
                               "chosen": order.index(pick), "history": res.history, "settings": settings,
                               "generations": gen_log}, ensure_ascii=False, indent=1),
                   encoding="utf-8")
    print(f"結果已存到 {out}")


if __name__ == "__main__":
    main()
