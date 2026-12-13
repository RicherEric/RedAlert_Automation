"""Score the v22 pick, the runner-up and the live APOC10 plan on the search games (v13 and earlier)
and on held-out games (v14-v21). Writes one JSON with per-game results."""
import sys, glob, json, tomllib, time
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
ROOT = Path("D:/RedAlert_Automation"); sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

HELD = ["logs/series_v14_2*_*.jsonl", "logs/series_v15_2*_*.jsonl", "logs/series_v16_2*_*.jsonl",
        "logs/series_v17_2*_*.jsonl", "logs/series_v18_2*_*.jsonl", "logs/series_v19_order_2*_*.jsonl",
        "logs/series_v20_scout_2*_*.jsonl", "logs/series_v21_2*_*.jsonl"]
PLANS = {
    "v22_pick": (dict(APOC=12, BORIS=1, E2=3, FLAKT=2, HTK=10, HTNK=4, SHK=1, V3=7), dict(HARV=2, SENGINEER=2, NAINDP=1)),
    "v22_second": (dict(APOC=12, BORIS=1, E2=3, FLAKT=1, HTK=10, HTNK=4, SHK=1, V3=7), dict(HARV=2, SENGINEER=2, NAINDP=1)),
    "live_APOC10": (dict(APOC=10, BORIS=1, E2=3, FLAKT=2, HTK=8, V3=4, ZEP=1),
                    dict(E2=4, HARV=2, NAREFN=1, SENGINEER=2, NAINDP=1, NAWEAP=1)),
}


def run(job):
    import robust_search as R
    from ra2opt import load_calibration, load_db
    from ra2tools.mission import victory_problem
    plan, split = job
    cfg = tomllib.loads((ROOT / "scenarios/soviet_vs_hard_fast.toml").read_text(encoding="utf-8"))
    cfg["victory"]["robust"] = True
    db = load_db()
    pats = R.LOGS if split == "train" else HELD
    paths = [p for pat in pats for p in sorted(glob.glob(str(ROOT / pat)))]
    games = R.games_from_logs(db, paths, R.Opponent.load(ROOT / "calibration/opponents/hard_americans_firestorm.json"),
                              min_frames=cfg["victory"].get("min_frames", 12000))
    p = victory_problem(db, cfg, load_calibration(cfg), games, str(ROOT / "models/build"))
    t = time.time(); ev = p.evaluate(p.genome_of(*PLANS[plan]))
    vs = {k: v.get("victory_frame") if v["won"] else None for k, v in ev.info["vs"].items()}
    wins = sum(f is not None for f in vs.values())
    return dict(plan=plan, split=split, games=len(vs), wins=wins, win_rate=wins / len(vs),
                per_win=ev.info["per_win"], ready=ev.info["finish_frame"], feasible=ev.feasible,
                objectives=list(ev.objectives), seconds=round(time.time() - t), vs=vs)


if __name__ == "__main__":
    jobs = [(p, s) for p in PLANS for s in ("train", "held")]
    with ProcessPoolExecutor(len(jobs)) as ex:
        out = list(ex.map(run, jobs))
    for r in out:
        print(f"{r['plan']:12} {r['split']:5} {r['wins']}/{r['games']} ({r['win_rate']:.0%})  per_win {r['per_win']:.0f}  ready {r['ready']}  {r['seconds']}s", flush=True)
    Path(sys.argv[1]).write_text(json.dumps(dict(plans={k: [a, b] for k, (a, b) in PLANS.items()}, results=out),
                                            ensure_ascii=False, indent=1), encoding="utf-8")
