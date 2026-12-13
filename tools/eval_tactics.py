"""Offline check of the tactic planner (ra2tools/tactic_planner.py) on real assault moments.

Moments: hard-AI fight windows (as calibrate_tactics.py) where at least `--near` of our army's value
is within NEAR_BASE cells of an AI building: we are attacking. From each moment, over WINDOW frames
of the tactical sim (free mode, the AI moving by the learned model), the same squad plays:

  auto     no orders: every unit fights what it notices
  rule     the live Assault target rule (assault.py), re-targeting as live
  plan     the planner, deciding every `--every` frames, the whole army as one squad
  squads   the planner, air / artillery / ground squads choosing apart (Planner.decide_squads)
  order    the attack order (Planner.decide_order every ORDER_EVERY frames, Skirmish.sequence)
  logged   our units walk to where the log has them at the end (what we really did, as calibrated)

To keep the planner from grading its own homework, the world it is graded in is not the one it
plans with: the world uses models/tactics_params_free.json and the AI mover trained without the
game's fold (calibrate_tactics.py --folds 4), the planner the mover trained on all games and the
per-fold median parameters (2026-11-14 cross-validation).

  .venv\\Scripts\\python.exe tools\\eval_tactics.py [--windows 120] [--every 105] [--horizon 315]
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from multiprocessing import Pool
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import calibrate_tactics as ct  # noqa: E402
from ra2tools.ai_move import HORIZON, AIMover  # noqa: E402
from ra2tools.assault import NOT_ARMY, Assault  # noqa: E402
from ra2tools.live_tactics import ORDER_EVERY  # noqa: E402
from ra2tools.state_features import ai_index  # noqa: E402
from ra2tools.tactic_planner import Planner, RulePolicy, WinValue  # noqa: E402
from ra2tools.tactics import Skirmish, Storm, TacticsParams, find_storms  # noqa: E402

FOLDS = 4
NEAR_BASE = 12.0
POLICIES = {"auto": "不下命令", "rule": "現行規則", "order": "攻擊順序", "plan": "規劃器", "squads": "分組規劃",
            "logged": "實際走位"}
PLAN_PARAMS = dict(ai_damage=0.3, our_damage=0.4, acquire=3.0, ai_chase=0.0, storm=0.75, garrison=0.75, ai_repair=0.0)
_world_params = _plan_params = _plan_mover = _to_win = None
_movers: dict = {}
_fold_of: dict = {}


def _init(fold_of):
    global _world_params, _plan_params, _plan_mover, _fold_of, _to_win
    ct._init()
    _to_win = WinValue(ct._db, head="to_win")
    raw = json.loads((ROOT / "models" / "tactics_params_free.json").read_text(encoding="utf-8"))
    _world_params = TacticsParams(**{k: v for k, v in raw.items() if k in TacticsParams.__dataclass_fields__})
    _plan_params = TacticsParams(**PLAN_PARAMS)
    _plan_mover = AIMover(ROOT / "models" / "ai_move")
    _fold_of = fold_of


def world_mover(game):
    f = _fold_of.get(game)
    if f is None:
        return _plan_mover
    if f not in _movers:
        _movers[f] = AIMover(ct.mover_dir(f, FOLDS))
    return _movers[f]


def squad_of(sk: Skirmish, db) -> list[int]:
    out = []
    for i, o in enumerate(sk.objs):
        t = db.technos.get(o.type_id)
        if (sk.side[i] == 0 and sk.alive[i] and not sk.battle.building[i] and t is not None
                and t.combat_weapons and not t.harvester and o.type_id not in NOT_ARMY):
            out.append(o.address)
    return out


def setup(snaps, i, storms, mover):
    """The world at snapshot i: (Skirmish, squad, logged end positions), or None."""
    s0 = snaps[i]
    j = i
    while j < len(snaps) - 1 and snaps[j].frame < s0.frame + ct.WINDOW:
        j += 1
    if snaps[j].frame < s0.frame + ct.WINDOW * 0.9:
        return None
    me, ai = s0.player_index, ai_index(s0)
    objects = {o.address: o for o in s0.objects if o.on_map and o.health > 0}
    appear = {}
    for k in range(i + 1, j + 1):
        for o in snaps[k].objects:
            if o.address not in objects and o.on_map and o.health > 0 and o.owner in (me, ai):
                objects[o.address] = o
                appear[o.address] = snaps[k].frame - s0.frame
    here = [Storm(x, y, a - s0.frame, b - s0.frame) for x, y, a, b in storms if a < snaps[j].frame and b > s0.frame]
    b = i
    while b > 0 and s0.frame - snaps[b].frame < HORIZON:
        b -= 1
    then = {o.address: o for o in snaps[b].objects}
    vel = {a: (o.x - then[a].x, o.y - then[a].y) for a, o in objects.items() if a in then}
    sk = Skirmish(ct._db, list(objects.values()), me, ai, params=_world_params, cal=ct._cal, appear=appear,
                  storms=here, mover=mover, velocity=vel)
    if sk.n == 0:
        return None
    last = {}
    for k in range(i, j + 1):
        for o in snaps[k].objects:
            if o.owner == me and o.on_map and o.health > 0:
                last[o.address] = (o.x, o.y)
    return sk, squad_of(sk, ct._db), last


def attacking(sk: Skirmish, squad: list[int], near: float, min_value: float) -> bool:
    b = sk.battle
    idx = np.array([sk.index[a] for a in squad], int)
    ai_b = sk.pos[(sk.side == 1) & b.building & sk.alive]
    if not len(idx) or not len(ai_b):
        return False
    value = b.cost[idx]
    d = np.hypot(sk.pos[idx, None, 0] - ai_b[None, :, 0], sk.pos[idx, None, 1] - ai_b[None, :, 1]).min(axis=1)
    return value.sum() >= min_value and value[d <= NEAR_BASE].sum() >= near * value.sum()


def play(sk: Skirmish, squad, policy: str, last, planner: Planner | None, every: int, base=None):
    sk = sk.clone()
    rule = RulePolicy(sk, ct._db, squad) if policy == "rule" else None
    if policy == "logged":
        for a in squad:
            if a in last:
                sk.move(a, last[a])
    picks = []
    next_plan = 0
    squads = planner.split(sk, squad) if policy == "squads" else {}
    rules: dict[str, RulePolicy] = {}
    if policy == "order":
        a = Assault(ct._db, None, sk.ai)
        fixed = [x for x in squad if a.designator(sk.objs[sk.index[x]].type_id)]
        movers = [x for x in squad if x not in fixed]
        if fixed:
            rules["fixed"] = RulePolicy(sk, ct._db, fixed)
    while sk.frame < ct.WINDOW:
        if policy == "order" and sk.frame >= next_plan:
            name, order = planner.decide_order(sk, movers, base, fixed)
            picks.append(name)
            for x in movers:
                sk.orders.pop(sk.index[x], None)
            if name == "rule":
                rule = rule or RulePolicy(sk, ct._db, movers)
            else:
                rule = None
                for x in movers:
                    sk.sequence(x, [g.members for g in order])
            next_plan = sk.frame + ORDER_EVERY
        if policy == "plan" and sk.frame >= next_plan:
            ch = planner.decide(sk, squad, base)
            picks.append(ch.kind)
            rule = planner.apply(sk, ch, squad, rule if ch.kind == "rule" else None)
            next_plan = sk.frame + every
        if policy == "squads" and sk.frame >= next_plan:
            for name, ch in planner.decide_squads(sk, squads, base).items():
                picks.append(f"{name}:{ch.kind}")
                r = planner.apply(sk, ch, squads[name], rules.get(name) if ch.kind == "rule" else None)
                if r is None:
                    rules.pop(name, None)
                else:
                    rules[name] = r
            next_plan = sk.frame + every
        if rule is not None:
            rule.act(sk)
        for r in rules.values():
            r.act(sk)
        sk.step()
    me, ai = sk.value_lost()
    b = sk.battle
    gone = np.where(sk.alive, sk.hp, 0.0)
    bld = float((b.cost * (sk.hp0 - np.clip(gone, 0, None)) / np.maximum(b.max_hp, 1))[(sk.side == 1) & b.building].sum())
    return me, ai, picks, -_to_win(sk, base) if base is not None else float("nan"), bld


def window(args):
    game, frames, opts = args
    ct.WINDOW = opts["window"]
    snaps = ct.load_game(game)
    if not snaps:
        return []
    end = ct.game_end(game, snaps)
    at = {s.frame: k for k, s in enumerate(snaps)}
    storms = find_storms(ct._db, snaps, snaps[0].player_index, ai_index(snaps[0]))
    out = []
    for f in frames:
        k = at.get(f)
        if k is None or f + ct.WINDOW >= end:
            continue
        r = setup(snaps, k, storms, world_mover(game))
        if r is None:
            continue
        sk, squad, last = r
        if not squad or not attacking(sk, squad, opts["near"], opts["min_value"]):
            continue
        res = {"game": game, "frame": f}
        for pol in opts["policies"]:
            planner = Planner(ct._db, horizon=opts["horizon"], params=_plan_params, mover=_plan_mover,
                              value=_to_win if opts["win_weight"] else None, win_weight=opts["win_weight"],
                              margin=opts["margin"])
            me, ai, picks, left, bld = play(sk, squad, pol, last, planner, opts["every"], snaps[k])
            res[pol] = (me, ai, left, bld)
            if picks:
                res["picks"] = picks
        out.append(res)
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--windows", type=int, default=120, help="assault windows to keep")
    ap.add_argument("--candidates", type=int, default=1500, help="fight windows to look through")
    ap.add_argument("--near", type=float, default=0.5)
    ap.add_argument("--min-value", type=float, default=3000.0)
    ap.add_argument("--every", type=int, default=105)
    ap.add_argument("--horizon", type=int, default=315)
    ap.add_argument("--win-weight", type=float, default=1.0,
                    help="$ per frame nearer the win (models/scorer to_win) added to the planner's score")
    ap.add_argument("--window", type=int, default=630, help="frames each moment is played")
    ap.add_argument("--policies", nargs="+", default=list(POLICIES), choices=list(POLICIES))
    ap.add_argument("--margin", type=float, default=500.0, help="$ an attack order must beat the rule by")
    ap.add_argument("--jobs", type=int, default=12)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--out", help="write the per-window results to this json")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    import pandas as pd
    df = pd.read_csv(ROOT / "datasets" / "states.csv.gz", usecols=["game", "frame", "ai_difficulty", "dealt_30s", "taken_30s"])
    df = df[(df.ai_difficulty == "hard") & (df.dealt_30s + df.taken_30s >= 500)]
    fold_of = {g: f for f in range(FOLDS) for g in ct.fold_games(f, FOLDS)}
    rows = df.sample(min(args.candidates, len(df)), random_state=args.seed)
    by = {}
    for g, f in zip(rows.game, rows.frame):
        by.setdefault(g, []).append(int(f))
    opts = dict(near=args.near, min_value=args.min_value, every=args.every, horizon=args.horizon,
                win_weight=args.win_weight, window=args.window, policies=args.policies, margin=args.margin)
    with Pool(args.jobs, initializer=_init, initargs=(fold_of,)) as pool:
        res = [r for g in pool.imap_unordered(window, [(g, fs, opts) for g, fs in by.items()]) for r in g]
    res = res[: args.windows] if len(res) > args.windows else res
    print(f"{len(res)} 個進攻時刻（{len({r['game'] for r in res})} 場），每個 {args.window} 幀；"
          f"規劃每 {args.every} 幀、往前看 {args.horizon} 幀")
    pols = args.policies
    traded = {p: np.array([r[p][1] - r[p][0] for r in res]) for p in pols}
    for p in pols:
        me = np.mean([r[p][0] for r in res])
        ai = np.mean([r[p][1] for r in res])
        left = np.nanmean([r[p][2] for r in res])
        bld = np.mean([r[p][3] for r in res])
        print(f"  {POLICIES[p]:6} 我方損失 ${me:6.0f}  AI 損失 ${ai:6.0f}（建築 ${bld:6.0f}）  交換 {traded[p].mean():+7.0f}"
              f"  預測還要 {left:5.0f} 幀才贏")
    rng = np.random.default_rng(0)
    pairs = [(p, "rule") for p in pols if p not in ("rule", "logged")] + [("rule", "logged")]
    for a, b in [x for x in pairs if x[0] in pols and x[1] in pols]:
        d = traded[a] - traded[b]
        boot = [rng.choice(d, len(d)).mean() for _ in range(2000)]
        lo, hi = np.percentile(boot, [2.5, 97.5])
        dl = np.array([r[a][2] - r[b][2] for r in res])
        print(f"  {a} − {b}：還要的幀數 {np.nanmean(dl):+.0f}；交換 平均 {d.mean():+.0f}（95% 區間 {lo:+.0f} ~ {hi:+.0f}），"
              f"較好 {np.sum(d > 1)}、一樣 {np.sum(np.abs(d) <= 1)}、較差 {np.sum(d < -1)}")
    picks = Counter(p for r in res for p in r.get("picks", []))
    print("  規劃器選了：" + "、".join(f"{k} {v}" for k, v in picks.most_common()))
    if args.out:
        Path(args.out).write_text(json.dumps(res, default=float), encoding="utf-8")


if __name__ == "__main__":
    main()
