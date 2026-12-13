"""Which group of the AI's things a squad goes for: try each in the tactical sim, keep the best.

Phase 3 of thesis/期末_靈活AI模型規劃.md, the decision the sim was built for. The live Assault
picks each unit's target by a fixed priority list (assault.py `_choose`: armed enemies near it, then
the construction yard, superweapons, power, factories ...). Here the choice is scored instead:
from the current moment, each candidate is played forward `horizon` frames in a clone of the
Skirmish (the AI moving by the learned model, ai_move.py), and the squad takes the one with the most
value traded (AI value destroyed - `our_weight` x our value lost).

Candidates
  rule     the live Assault's own choices (re-targeting as it does): the planner can only do
           better than the rule in the sim, never worse, as long as the sim is right
  focus G  every unit of the squad goes for group G: the AI's objects near the squad, clustered
           by position (buildings and units apart), the `max_groups` nearest
  back     pull back `back_cells` cells toward our base

Squads (`split`, `decide_squads`): air, artillery and the ground army choose apart, one at a time
with the others playing what they chose.

Attack order (`orders`, `decide_order`; live series_v17 game 1, 2026-11-14: deciding every 5 s
over 15 s the army chased a rifleman 40 cells off, switched targets every few seconds and pulled
back with Apocalypses enough to raze the base by brute force). Two levels:
  top     every ~30 s the whole army's order of the AI's building groups, from a few ways to
          rank them (nearest first, defences first, production first, most value first) and the
          rule, each played forward `order_horizon` frames (1.5 min). The best must beat the rule
          by `margin` (else the rule: brute force), and the order in use stays unless another
          beats it by `margin` too.
  bottom  each unit, each step (Skirmish.sequence / PlannedAssault): an enemy in its range that
          can hurt it first, then the first group of the order with anything left it can hurt.

Value traded over a few seconds alone is short-sighted: right after the AI's construction yard fell
(series_v16 games 1-2) pulling back scored best, the AI chasing into our fire, although the game is
won by razing the base (5000-7500 more frames there). With `value` (WinValue: the phase-1 scoring
model's chance to win within 20 minutes, models/scorer win20) each candidate also gets
`win_weight` x the change in that chance between now and the end of its rollout.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field, replace
from pathlib import Path

import numpy as np

from .assault import ARTILLERY_RANGE, Assault
from .state_features import CONSTRUCTION_YARDS
from .memory import Snapshot
from .state_features import Featurizer
from .tactics import Skirmish

SCORER_DIR = Path(__file__).resolve().parent.parent / "models" / "scorer"


class WinValue:
    """How good a Skirmish's state is, by the phase-1 scoring model: P(win) for the classification
    heads (won, win20), minus the frames still to the win for to_win (higher is better either way)."""

    def __init__(self, db, model_dir: Path | str = SCORER_DIR, head: str = "win20"):
        import lightgbm as lgb
        d = Path(model_dir)
        self.booster = lgb.Booster(model_file=str(d / f"{head}.txt"))
        self.names = json.loads((d / "meta.json").read_text(encoding="utf-8"))["features"]
        self.fz = Featurizer(db)
        self.sign = -1.0 if head == "to_win" else 1.0

    @staticmethod
    def snapshot(sk: Skirmish, base: Snapshot) -> Snapshot:
        """`base` (the moment the Skirmish started from) as the sim has it now: what the sim holds
        moved and hurt or gone, what it does not hold (off the map, other houses) as it was."""
        objs = []
        for o in base.objects:
            i = sk.index.get(o.address)
            if i is None:
                objs.append(o)
            elif sk.alive[i]:
                objs.append(replace(o, x=float(sk.pos[i, 0]), y=float(sk.pos[i, 1]), health=int(sk.hp[i])))
        return replace(base, frame=base.frame + sk.frame, objects=objs)

    def __call__(self, sk: Skirmish, base: Snapshot) -> float:
        f = self.fz.features(self.snapshot(sk, base))
        x = np.array([[f.get(k, np.nan) for k in self.names]], float)
        return self.sign * float(self.booster.predict(x)[0])


@dataclass
class Group:
    name: str
    members: list[int]          # addresses
    centre: tuple[float, float]
    value: float
    armed: bool = False         # anything in it shoots (defences, garrisons)
    makes: bool = False         # a construction yard or factory in it


@dataclass
class Choice:
    kind: str                   # rule / focus / back
    group: Group | None = None
    cell: tuple[float, float] | None = None

    @property
    def label(self) -> str:
        return self.group.name if self.kind == "focus" else self.kind


class _Commander:
    """Turns the live Assault's bridge orders into Skirmish orders."""

    def __init__(self, sk: Skirmish):
        self.sk = sk

    def attack(self, unit: int, target: int) -> str:
        self.sk.attack(unit, target)
        return "ok"

    def move(self, unit: int, cell) -> str:
        self.sk.move(unit, cell)
        return "ok"


class RulePolicy:
    """The live Assault target rule (assault.py `_engage`), playing in a Skirmish."""

    def __init__(self, sk: Skirmish, db, squad: list[int]):
        self.assault = Assault(db, _Commander(sk), sk.ai)
        self.squad = set(squad)

    def act(self, sk: Skirmish) -> None:
        self.assault.commander.sk = sk
        army, enemies = [], []
        for i, o in enumerate(sk.objs):
            if not sk.alive[i]:
                continue
            now = replace(o, x=float(sk.pos[i, 0]), y=float(sk.pos[i, 1]), health=int(max(sk.hp[i], 1)))
            if sk.side[i] == 0 and o.address in self.squad:
                army.append(now)
            elif sk.side[i] == 1:
                enemies.append(now)
        if army and enemies:
            self.assault._engage(_Frame(sk.frame), army, enemies)


@dataclass
class _Frame:
    frame: int


@dataclass
class Planner:
    db: object                      # GameData (the original one: Assault reads type ids)
    horizon: int = 315              # frames each candidate is played forward
    our_weight: float = 1.0
    max_groups: int = 6
    radius: float = 30.0            # AI objects this near the squad's centre are candidates
    link: float = 4.0               # cells: objects this close are one group
    back_cells: float = 12.0
    # What the planner imagines with, if not the world's own (None: the Skirmish's): to test it
    # against a world that is not its own model (tools/eval_tactics.py).
    params: object | None = None
    mover: object | None = None
    value: WinValue | None = None
    win_weight: float = 0.0         # $ per unit of `value` (1.0 of win chance / 1 frame nearer the win); 0: off
    last: dict = field(default_factory=dict)   # label -> score of the last decision
    order_horizon: int = 1800       # frames an attack order is played forward
    order_link: float = 6.0         # cells: buildings this close are one group of an order
    margin: float = 500.0           # $ an order must beat the rule (and the order in use) by
    current: str = "rule"           # the attack order in use

    # ------------------------------------------------------------------ attack order
    def building_groups(self, sk: Skirmish) -> list[Group]:
        """The AI's buildings, clustered by position."""
        b = sk.battle
        idx = np.nonzero(sk.alive & (sk.side == 1) & b.building)[0]
        out = []
        for comp in _clusters(sk.pos[idx], self.order_link):
            m = idx[comp]
            p = sk.pos[m].mean(axis=0)
            top = max(m, key=lambda i: b.cost[i])
            g = Group(f"{sk.objs[top].type_id}@{p[0]:.0f},{p[1]:.0f}", [sk.objs[i].address for i in m],
                      (float(p[0]), float(p[1])), float((b.cost[m] * sk.hp[m] / np.maximum(b.max_hp[m], 1)).sum()))
            g.armed = bool((b.dmg[m] > 0).any())
            g.makes = any(sk.objs[i].type_id in CONSTRUCTION_YARDS or getattr(self.db.technos.get(sk.objs[i].type_id),
                                                                                  "factory", None) for i in m)
            out.append(g)
        return out

    def orders(self, sk: Skirmish, army: list[int]) -> dict[str, list[Group]]:
        """Ways to order the AI's building groups. Within a class, a chain: each next group the
        nearest to the last one."""
        start = self.squad_centre(sk, army)
        groups = self.building_groups(sk)
        if start is None or not groups:
            return {}

        def chain(gs, frm):
            left, out, at = list(gs), [], frm
            while left:
                g = min(left, key=lambda g: math.dist(g.centre, at))
                left.remove(g)
                out.append(g)
                at = g.centre
            return out

        def first(pick):
            head = chain([g for g in groups if pick(g)], start)
            return head + chain([g for g in groups if not pick(g)], head[-1].centre if head else start)
        out = {"near": chain(groups, start), "defences": first(lambda g: g.armed),
               "production": first(lambda g: g.makes),
               "value": sorted(groups, key=lambda g: -g.value / (5.0 + math.dist(g.centre, start)))}
        seen, uniq = set(), {}
        for name, o in out.items():   # the same order under two names is tried once
            key = tuple(g.name for g in o)
            if key not in seen:
                seen.add(key)
                uniq[name] = o
        return uniq

    def order_rollout(self, sk: Skirmish, army: list[int], order: list[Group] | None, fixed: list[int],
                      base: Snapshot | None, p0) -> float:
        trial = sk.clone()
        if self.params is not None:
            trial.params = replace(self.params, dt=sk.params.dt)
        if self.mover is not None:
            trial.mover = self.mover
        me0, ai0 = trial.value_lost()
        rules = [RulePolicy(trial, self.db, fixed)] if fixed else []
        if order is None:
            rules.append(RulePolicy(trial, self.db, army))
        else:
            for a in army:
                trial.sequence(a, [g.members for g in order])
        end = trial.frame + self.order_horizon
        while trial.frame < end:
            for r in rules:
                r.act(trial)
            trial.step()
        me, ai = trial.value_lost()
        out = (ai - ai0) - self.our_weight * (me - me0)
        if self.value is not None and self.win_weight and base is not None:
            out += self.win_weight * (self.value(trial, base) - p0)
        return out

    def decide_order(self, sk: Skirmish, army: list[int], base: Snapshot | None = None,
                     fixed: list[int] = ()) -> tuple[str, list[Group]]:
        """The attack order to use: (name, groups); ("rule", []) for the rule. `fixed`: units that
        always play the rule (designators: a new order would restart Boris's laser)."""
        army = [a for a in army if a not in set(fixed)]
        cands = self.orders(sk, army)
        p0 = self.value(sk, base) if self.value is not None and base is not None else None
        scores = {"rule": self.order_rollout(sk, army, None, list(fixed), base, p0)}
        for name, o in cands.items():
            scores[name] = self.order_rollout(sk, army, o, list(fixed), base, p0)
        self.last = scores
        best = max(scores, key=scores.get)
        keep = self.current if self.current in scores else "rule"
        if best != keep and scores[best] - scores[keep] < self.margin:
            best = keep           # not clearly better: stay
        if best != "rule" and scores[best] - scores["rule"] < self.margin:
            best = "rule"         # not clearly better than brute force
        self.current = best
        return best, cands.get(best, [])

    def squad_centre(self, sk: Skirmish, squad: list[int]) -> np.ndarray | None:
        idx = [sk.index[a] for a in squad if a in sk.index and sk.alive[sk.index[a]]]
        return sk.pos[idx].mean(axis=0) if idx else None

    def groups(self, sk: Skirmish, squad: list[int]) -> list[Group]:
        c = self.squad_centre(sk, squad)
        if c is None:
            return []
        b = sk.battle
        ai = np.nonzero(sk.alive & (sk.side == 1))[0]
        ai = ai[np.hypot(*(sk.pos[ai] - c).T) <= self.radius]
        out = []
        for building in (True, False):
            idx = ai[b.building[ai] == building]
            for comp in _clusters(sk.pos[idx], self.link):
                m = idx[comp]
                p = sk.pos[m].mean(axis=0)
                top = max(m, key=lambda i: b.cost[i])
                name = f"{'B' if building else 'U'}:{sk.objs[top].type_id}@{p[0]:.0f},{p[1]:.0f}"
                out.append(Group(name, [sk.objs[i].address for i in m], (float(p[0]), float(p[1])),
                                 float((b.cost[m] * sk.hp[m] / np.maximum(b.max_hp[m], 1)).sum())))
        out.sort(key=lambda g: math.dist(g.centre, c))
        return out[: self.max_groups]

    def candidates(self, sk: Skirmish, squad: list[int]) -> list[Choice]:
        out = [Choice("rule")] + [Choice("focus", group=g) for g in self.groups(sk, squad)]
        c = self.squad_centre(sk, squad)
        home = sk.pos[(sk.side == 0) & sk.battle.building & sk.alive]
        if c is not None and len(home):
            v = home.mean(axis=0) - c
            d = float(np.hypot(*v))
            if d > 1:
                out.append(Choice("back", cell=tuple(c + v / d * min(self.back_cells, d))))
        return out

    def apply(self, sk: Skirmish, choice: Choice, squad: list[int], rule: RulePolicy | None) -> RulePolicy | None:
        """Give the squad its orders; returns the RulePolicy to call each step (rule) or None."""
        for a in squad:
            sk.orders.pop(sk.index.get(a, -1), None)
        if choice.kind == "focus":
            for a in squad:
                sk.focus(a, choice.group.members)
        elif choice.kind == "back":
            for a in squad:
                sk.move(a, choice.cell)
        else:
            return rule or RulePolicy(sk, self.db, squad)
        return None

    def score(self, sk: Skirmish, choice: Choice, squad: list[int], base: Snapshot | None = None,
              p0: float | None = None) -> float:
        return self.rollout(sk, [(squad, choice)], base, p0)

    def rollout(self, sk: Skirmish, plan: list[tuple[list[int], Choice]], base: Snapshot | None = None,
                p0: float | None = None) -> float:
        """Play each squad's choice forward `horizon` frames in a clone of `sk`; the score."""
        trial = sk.clone()
        if self.params is not None:
            trial.params = replace(self.params, dt=sk.params.dt)
        if self.mover is not None:
            trial.mover = self.mover
        me0, ai0 = trial.value_lost()
        rules = [r for squad, choice in plan if (r := self.apply(trial, choice, squad, None)) is not None]
        end = trial.frame + self.horizon
        while trial.frame < end:
            for r in rules:
                r.act(trial)
            trial.step()
        me, ai = trial.value_lost()
        out = (ai - ai0) - self.our_weight * (me - me0)
        if self.value is not None and self.win_weight and base is not None:
            out += self.win_weight * (self.value(trial, base) - p0)
        return out

    def decide(self, sk: Skirmish, squad: list[int], base: Snapshot | None = None) -> Choice:
        """`base`: the Snapshot the Skirmish started from (needed for the win chance)."""
        cands = self.candidates(sk, squad)
        p0 = self.value(sk, base) if self.value is not None and base is not None else None
        scores = [self.score(sk, c, squad, base, p0) for c in cands]
        self.last = {c.label: s for c, s in zip(cands, scores)}
        return cands[int(np.argmax(scores))]

    # ------------------------------------------------------------------ squads
    def split(self, sk: Skirmish, army: list[int]) -> dict[str, list[int]]:
        """The army by role: air, artillery (outranges the defences: V3), ground. Empty ones left out."""
        out: dict[str, list[int]] = {"air": [], "artillery": [], "ground": []}
        for a in army:
            i = sk.index.get(a)
            if i is None:
                continue
            t = self.db.technos.get(sk.objs[i].type_id)
            reach = max((w.range for w in t.combat_weapons), default=0.0) if t is not None else 0.0
            role = "air" if sk.battle.air[i] else "artillery" if reach >= ARTILLERY_RANGE else "ground"
            out[role].append(a)
        return {k: v for k, v in out.items() if v}

    def decide_squads(self, sk: Skirmish, squads: dict[str, list[int]], base: Snapshot | None = None,
                      rounds: int = 1) -> dict[str, Choice]:
        """Each squad's choice, one squad at a time with the others playing their current choice
        (all start on the rule): coordinate ascent over the squads, `rounds` passes."""
        current = {name: Choice("rule") for name in squads}
        p0 = self.value(sk, base) if self.value is not None and base is not None else None
        self.last = {}
        for _ in range(rounds):
            for name, squad in squads.items():
                others = [(squads[o], current[o]) for o in squads if o != name]
                cands = self.candidates(sk, squad)
                scores = [self.rollout(sk, others + [(squad, c)], base, p0) for c in cands]
                current[name] = cands[int(np.argmax(scores))]
                self.last[name] = {c.label: sc for c, sc in zip(cands, scores)}
        return current


def _clusters(pos: np.ndarray, link: float) -> list[np.ndarray]:
    """Single-linkage clusters of points closer than `link` (indices into pos)."""
    n = len(pos)
    if n == 0:
        return []
    near = np.hypot(pos[:, None, 0] - pos[None, :, 0], pos[:, None, 1] - pos[None, :, 1]) <= link
    seen = np.zeros(n, bool)
    out = []
    for s in range(n):
        if seen[s]:
            continue
        stack, comp = [s], []
        seen[s] = True
        while stack:
            k = stack.pop()
            comp.append(k)
            for j in np.nonzero(near[k] & ~seen)[0]:
                seen[j] = True
                stack.append(j)
        out.append(np.array(comp))
    return out
