"""The tactic planner in a live game: PlannedAssault (execute.py --tactics order|planner|squads).

Gathering and the opening wait are the Assault's (assault.py); once the attack starts the current
snapshot goes, now and then, to a worker process that builds a Skirmish from it and lets the
Planner (tactic_planner.py) choose. The control loop never waits for it: until the first answer,
and for units the answer does not cover, the Assault's own rule.

order (since live series_v17 game 1, 2026-11-14): every ORDER_EVERY frames the attack order of the
  AI's building groups, or the rule when no order beats it clearly (brute force). Each step each
  unit shoots back at an enemy in its range that can hurt it, else goes for the nearest it can hurt
  in the first group of the order with anything left, else plays the rule (as Skirmish.sequence).
  Designators (Boris) always play the rule: a new order restarts the laser.
planner / squads (the first version, every `every` frames, 15 s ahead): a group of the AI's things
  to go for, pull back, or the rule, for the whole army or per squad. Live it chased a rifleman 40
  cells off and switched targets every few seconds.
"""
from __future__ import annotations

import json
import math
import multiprocessing as mp
import time
from dataclasses import dataclass, field
from pathlib import Path

from .assault import Assault
from .bridge import BridgeError
from .memory import ObjectState, Snapshot

ROOT = Path(__file__).resolve().parent.parent
PARAMS = ROOT / "models" / "tactics_params_free.json"
MOVER = ROOT / "models" / "ai_move"
ORDER_EVERY = 630   # frames between attack-order decisions (one takes 0.6-2 s on one core)


def skirmish_from(snap: Snapshot, before: Snapshot | None, db, cal, params, mover):
    """A Skirmish of a live moment; `before` (about ai_move.HORIZON frames earlier) gives velocities."""
    from .state_features import ai_index
    from .tactics import Skirmish
    me, ai = snap.player_index, ai_index(snap)
    objects = [o for o in snap.objects if o.on_map and o.health > 0 and o.owner in (me, ai)]
    vel = {}
    if before is not None:
        then = {o.address: o for o in before.objects}
        vel = {o.address: (o.x - then[o.address].x, o.y - then[o.address].y) for o in objects if o.address in then}
    return Skirmish(db, objects, me, ai, params=params, cal=cal, mover=mover, velocity=vel)


def _serve(conn, country: str, mode: str, win_weight: float) -> None:
    import sys
    # Its prints go to the same log as execute.py's: in the console's code page they broke
    # live_series.py reading it as UTF-8 (series_v18 game 1).
    sys.stdout.reconfigure(encoding="utf-8")
    sys.path.insert(0, str(ROOT))
    from ra2opt import load_calibration, load_db
    from .ai_move import AIMover
    from .tactic_planner import Planner, WinValue
    from .tactics import TacticsParams
    db = load_db()
    cal = load_calibration({"country": country})
    raw = json.loads(PARAMS.read_text(encoding="utf-8"))
    params = TacticsParams(**{k: v for k, v in raw.items() if k in TacticsParams.__dataclass_fields__})
    mover = AIMover(MOVER)
    value = WinValue(db, head="to_win") if win_weight else None
    planner = Planner(db, value=value, win_weight=win_weight)
    conn.send("ready")
    while True:
        msg = conn.recv()
        if msg is None:
            break
        snap, before, army, fixed = msg
        t = time.perf_counter()
        try:
            sk = skirmish_from(snap, before, db, cal, params, mover)
            if mode == "order":
                name, order = planner.decide_order(sk, [a for a in army if a in sk.index], snap, fixed)
                conn.send({"frame": snap.frame, "seconds": time.perf_counter() - t, "order": name,
                           "groups": [g.members for g in order], "labels": [g.name for g in order],
                           "scores": {k: round(v) for k, v in planner.last.items()}})
                continue
            squads = mode == "squads"
            groups = planner.split(sk, army) if squads else {"army": [a for a in army if a in sk.index]}
            groups = {k: v for k, v in groups.items() if v}
            if squads:
                chosen = planner.decide_squads(sk, groups, snap)
                scores = planner.last
            else:
                chosen = {"army": planner.decide(sk, groups["army"], snap)} if groups else {}
                scores = {"army": planner.last}
            out = {name: {"squad": groups[name], "kind": c.kind, "label": c.label,
                          "members": c.group.members if c.group else [], "cell": c.cell}
                   for name, c in chosen.items()}
            conn.send({"frame": snap.frame, "seconds": time.perf_counter() - t, "choices": out,
                       "scores": {n: {k: round(v) for k, v in s.items()} for n, s in scores.items()}})
        except Exception as e:  # noqa: BLE001 - the game goes on with the rule
            conn.send({"frame": snap.frame, "error": repr(e)})


class PlannerWorker:
    """The planner in its own process; submit() a moment, poll() for the answer."""

    def __init__(self, country: str = "Russians", mode: str = "order", win_weight: float = 1.0):
        ctx = mp.get_context("spawn")
        self.mode = mode
        self.conn, child = ctx.Pipe()
        self.proc = ctx.Process(target=_serve, args=(child, country, mode, win_weight), daemon=True)
        self.proc.start()
        self.ready = False
        self.busy = False

    def poll(self):
        """The answer to the last submit (a dict), or None when there is none yet."""
        try:
            while self.conn.poll():
                msg = self.conn.recv()
                if msg == "ready":
                    self.ready = True
                    continue
                self.busy = False
                return msg
        except (EOFError, OSError):
            self.ready = self.busy = False
        return None

    def submit(self, snap: Snapshot, before: Snapshot | None, army: list[int], fixed: list[int] = ()) -> bool:
        if not self.ready or self.busy or not self.proc.is_alive():
            return False
        self.conn.send((snap, before, army, list(fixed)))
        self.busy = True
        return True

    def close(self) -> None:
        try:
            self.conn.send(None)
        except (OSError, BrokenPipeError):
            pass
        self.proc.join(timeout=5)
        if self.proc.is_alive():
            self.proc.terminate()


@dataclass
class PlannedAssault(Assault):
    worker: PlannerWorker | None = None
    every: int = 105                    # frames between planner / squads decisions
    plan_log: list = field(default_factory=list)   # the worker's answers
    _choice: dict = field(default_factory=dict)    # planner / squads: squad -> choice
    _order: list = field(default_factory=list)     # order: groups of AI building addresses
    _history: list = field(default_factory=list)   # recent snapshots, for the AI's velocities
    _back_to: dict = field(default_factory=dict)   # our unit -> cell of its pull-back MOVE
    _next_plan: int = 0

    def _before(self, snap: Snapshot) -> Snapshot | None:
        from .ai_move import HORIZON
        if not self._history or snap.frame - self._history[-1].frame >= 21:
            self._history.append(snap)
            self._history = [s for s in self._history if snap.frame - s.frame <= HORIZON * 2]
        older = [s for s in self._history if snap.frame - s.frame >= HORIZON]
        return older[-1] if older else None

    @property
    def _order_mode(self) -> bool:
        return self.worker is not None and self.worker.mode == "order"

    def _engage(self, snap: Snapshot, army: list[ObjectState], enemies: list[ObjectState]) -> None:
        before = self._before(snap)
        if self.worker is not None:
            r = self.worker.poll()
            if r is not None:
                self.plan_log.append(r)
                self._answer(snap, r)
            fixed = [u.address for u in army if self.designator(u.type_id)]
            if snap.frame >= self._next_plan and self.worker.submit(snap, before, [u.address for u in army], fixed):
                self._next_plan = snap.frame + (ORDER_EVERY if self._order_mode else self.every)
        if self._order_mode:
            self._engage_order(snap, army, enemies)
            return
        by = {o.address: o for o in enemies}
        rule_units = []
        squad_of = {a: c for c in self._choice.values() for a in c["squad"]}
        for unit in army:
            c = squad_of.get(unit.address)
            if c is None or c["kind"] == "rule":
                rule_units.append(unit)
            elif c["kind"] == "focus":
                if not self._focus_order(snap, unit, [by[m] for m in c["members"] if m in by]):
                    rule_units.append(unit)
            elif c["kind"] == "back":
                self._back_order(snap, unit, c["cell"])
        if rule_units:
            super()._engage(snap, rule_units, enemies)

    def _answer(self, snap: Snapshot, r: dict) -> None:
        if "error" in r:
            print(f"  {snap.frame:>6} 幀  戰術規劃失敗，照規則：{r.get('error')}")
            self._choice, self._order = {}, []
        elif self._order_mode:
            self._order = r["groups"]
            head = "、".join(r["labels"][:3]) + ("…" if len(r["labels"]) > 3 else "")
            print(f"  {snap.frame:>6} 幀  攻擊順序：{r['order']}" + (f"（{head}）" if head else "（規則硬拆）")
                  + f"，{r['seconds']:.1f} 秒")
        else:
            self._choice = r["choices"]
            print(f"  {snap.frame:>6} 幀  戰術：" + "、".join(
                f"{n} {c['label']}" for n, c in self._choice.items()) + f"（{r['seconds']:.1f} 秒）")

    def _engage_order(self, snap: Snapshot, army: list[ObjectState], enemies: list[ObjectState]) -> None:
        """The bottom level of the attack order (as Skirmish.sequence)."""
        if not self._order:
            super()._engage(snap, army, enemies)
            return
        by = {o.address: o for o in enemies}
        groups = [[by[m] for m in g if m in by] for g in self._order]
        self._commitments(army, enemies)
        rule_units = []
        for unit in army:
            if self.designator(unit.type_id):
                rule_units.append(unit)
                continue
            d = lambda e: math.dist((unit.x, unit.y), (e.x, e.y))
            # A target it already has stays while it still qualifies: the nearest changes as the
            # units move, and each new ATTACK makes it turn (offline replay of series_v16 game 1:
            # 1387 ATTACKs in 6000 frames re-picking the nearest every step).
            cur = by.get(self._target.get(unit.address))
            back = [e for e in enemies if self._range(e, unit) >= 0 and 0 <= self._range(unit, e)
                    and d(e) <= self._range(unit, e) + 1]
            if back:
                if cur not in back:
                    self._attack(snap, unit, max(back, key=lambda e: (self._focus(unit, e, self._dps(unit, e)), -d(e))))
                continue
            for g in groups:
                can = [e for e in g if self._range(unit, e) >= 0]
                if can:
                    if cur not in can:
                        self._attack(snap, unit, min(can, key=d))
                    break
            else:
                rule_units.append(unit)
        if rule_units:
            super()._engage(snap, rule_units, enemies)

    def _attack(self, snap: Snapshot, unit: ObjectState, target: ObjectState) -> None:
        """ATTACK, unless that is already its order."""
        if self._target.get(unit.address) == target.address:
            return
        try:
            self.commander.attack(unit.address, target.address)
        except BridgeError:
            return
        self._target[unit.address] = target.address
        self._ordered_at[unit.address] = snap.frame
        self.orders += 1
        self.order_log.append((snap.frame, unit.type_id, target.type_id, round(target.x), round(target.y)))

    def _focus_order(self, snap: Snapshot, unit: ObjectState, group: list[ObjectState]) -> bool:
        """ATTACK the nearest of `group` the unit can hurt; False when there is none."""
        can = [e for e in group if self._range(unit, e) >= 0]
        if not can:
            return False
        self._attack(snap, unit, min(can, key=lambda e: math.dist((unit.x, unit.y), (e.x, e.y))))
        return True

    def _back_order(self, snap: Snapshot, unit: ObjectState, cell) -> None:
        cell = (round(cell[0]), round(cell[1]))
        if self._target.get(unit.address) == -2 and self._back_to.get(unit.address) == cell:
            return
        if self._order_move(snap, unit, cell, why="back"):
            self._target[unit.address] = -2
            self._back_to[unit.address] = cell
            self._ordered_at[unit.address] = snap.frame
