"""Where to drop our paratroopers (the tech airport's superweapon), decided by the battle sim.

Live series_v20 game 1 (2026-11-14): the engineers took the tech airport, the paradrop charged and
was never used: nothing could fire a superweapon. The bridge now can (SUPERS / SPECIAL). The user
asked for a decision by model rather than a fixed rule: defend or attack?

Each time it is charged, candidate cells are scored with the battle sim (combat.Battle) as the
enemy value the drop destroys minus what it loses, counted against the same fight without it:
  defend   our base, if AI armed units are near it: the local fight there; our buildings near the
           raiders count as saved value when the fight is won (a lost base loses the game)
  assault  our army at the front (units far from home), joining its local fight
  raid     an AI building no defence covers, with few AI units near: the drop alone
  reserve  nothing else after HOLD_MAX with our army home: at home toward the AI, to join the army
A win the drop makes sooner adds FRAME_VALUE per frame saved. The best positive score is fired;
none positive: hold, but after HOLD_MAX frames charged the best one that is not negative (the next
charge only starts once this one is used). Soviet drops are 9 conscripts (rulesmd SovParaDropInf=E2, SovParaDropNum=9; 4 minutes).
"""
from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass, field

from .assault import NOT_ARMY
from .bridge import BridgeError
from .combat import Battle
from .gamedata import GameData
from .memory import ObjectState, Snapshot

DROPS = {"ParaDropSpecial": ("E2", 9), "AmerParaDropSpecial": ("E1", 8)}  # rulesmd [General]
CHECK_EVERY = 60       # frames between looks at the charge
LOCAL = 10.0           # cells: the units on both sides that take part in a local fight
HOME_RADIUS = 25.0     # cells from our base centre: raiders within this make a defend candidate
FRONT = 30.0           # cells from our base: our units further out are the army at the front
RAIDS = 5              # uncovered AI buildings tried, most expensive first
# A raid also meets the AI's armed units this far off: they come to its building within the fight
# (9 conscripts alone raze an unguarded construction yard in ~770 sim frames, which no AI allows).
RESPOND = 20.0
SAVED = 0.5            # share of the value of our buildings near raiders counted as saved by a win
FIGHT_FRAMES = 1500
# A frame the fight ends sooner is worth this much (our production during the attack, live ~2
# credits/frame, problems.VictoryProblem.feed_rate): a drop on a fight we win anyway still pays
# when it wins it faster.
FRAME_VALUE = 2.0
# Charged and nothing positive for this long: drop on the best candidate that is not negative,
# since the next charge only starts once this one is used.
HOLD_MAX = 900
# Still nothing after HOLD_MAX and our army is home: drop at home, this far toward the AI, so the
# conscripts join the army (live series_v20 game 4 one drop at 6739, then the charge sat unused
# 7000+ frames: no raid, no army out, every AI building covered by a defence).
RESERVE_AHEAD = 8.0


@dataclass
class Candidate:
    kind: str          # defend / assault / raid
    cell: tuple[int, int]
    score: float
    detail: dict = field(default_factory=dict)


@dataclass
class Paradrop:
    db: GameData
    commander: object              # Bridge (supers(), special(sw, cell))
    enemy: int | None = None       # AI house index (None: every other non-neutral house)
    log: list = field(default_factory=list)  # (frame, kind, cell, score, detail) per drop
    dropped: Counter = field(default_factory=Counter)  # units the drops gave us, for the build count
    _checked: int = -10**9
    _charged_at: int | None = None

    def _value(self, units: Counter) -> float:
        return float(sum((self.db.technos[t].cost or 0) * n for t, n in units.items()))

    def _fight(self, ours: Counter, theirs: Counter):
        """(enemy value destroyed minus our value lost, CombatResult) of a local fight in the
        battle sim; (0, None) when one side is empty."""
        if not theirs or not ours:
            return 0.0, None
        res = Battle(self.db, dict(ours), dict(theirs), distance=6.0, spacing=1.0).run(5, FIGHT_FRAMES, True, False)
        return (1 - res.b_value_left) * self._value(theirs) - (1 - res.a_value_left) * self._value(ours), res

    def _armed(self, o: ObjectState) -> bool:
        t = self.db.technos.get(o.type_id)
        return t is not None and bool(t.combat_weapons) and not t.harvester and o.type_id not in NOT_ARMY

    def candidates(self, snap: Snapshot, drop: Counter) -> list[Candidate]:
        me = snap.player_index
        neutral = {h.index for h in snap.houses if h.country in ("Neutral", "Special")}
        live = [o for o in snap.objects if o.on_map and o.health > 0 and self.db.technos.get(o.type_id)]
        mine = [o for o in live if o.owner == me]
        enemy = [o for o in live if o.owner != me and o.owner not in neutral and o.type_id not in NOT_ARMY | {"PDPLANE"}
                 and (self.enemy is None or o.owner == self.enemy)]
        buildings = [o for o in mine if o.kind == "building"]
        if not buildings:
            return []
        home = (sum(o.x for o in buildings) / len(buildings), sum(o.y for o in buildings) / len(buildings))
        near = lambda objs, c, r=LOCAL: [o for o in objs if math.dist((o.x, o.y), c) <= r]
        count = lambda objs: Counter(o.type_id for o in objs)
        units = [o for o in mine if o.kind != "building" and self._armed(o)]
        out = []

        def marginal(kind, cell, ours, theirs, bonus=0.0):
            score, res = self._fight(count(ours) + drop, count(theirs))
            if res is None:
                return
            base, alone = self._fight(count(ours), count(theirs))
            gain = score - base
            if res.winner == "A" and alone is not None and alone.winner == "A":
                gain += FRAME_VALUE * max(0, alone.frames - res.frames)  # the same win, sooner
            if bonus and res.winner == "A" and (alone is None or alone.winner != "A"):
                gain += bonus  # the buildings are saved only if the fight is lost without the drop
            out.append(Candidate(kind, (round(cell[0]), round(cell[1])), gain,
                                 {"vs": dict(count(theirs)), "with": dict(count(ours)), "won": res.winner == "A"}))

        raiders = [o for o in enemy if o.kind != "building" and self._armed(o) and math.dist((o.x, o.y), home) <= HOME_RADIUS]
        if raiders:
            c = (sum(o.x for o in raiders) / len(raiders), sum(o.y for o in raiders) / len(raiders))
            saved = SAVED * self._value(count(near(buildings, c)))
            marginal("defend", c, near(units, c), near(enemy, c), saved)
        front = [o for o in units if math.dist((o.x, o.y), home) > FRONT]
        if front:
            c = (sum(o.x for o in front) / len(front), sum(o.y for o in front) / len(front))
            if near(enemy, c, LOCAL + 4):
                marginal("assault", c, near(units, c, LOCAL + 4), near(enemy, c, LOCAL + 4))
        probe = next(iter(drop))
        guns = [o for o in enemy if o.kind == "building" and self._armed(o)]
        reach = lambda g: max((w.range for w in self.db.technos[g.type_id].combat_weapons
                               if w.ag and w.damage * w.verses[self.db.technos[probe].armor] > 0), default=-1.0)
        open_ = [o for o in enemy if o.kind == "building" and not self._armed(o)
                 and not any(math.dist((o.x, o.y), (g.x, g.y)) <= reach(g) + 1 for g in guns)]
        for b in sorted(open_, key=lambda o: -(self.db.technos[o.type_id].cost or 0))[:RAIDS]:
            responders = [o for o in near(enemy, (b.x, b.y), RESPOND) if o.kind != "building" and self._armed(o)]
            marginal("raid", (b.x, b.y), [], near(enemy, (b.x, b.y)) + [o for o in responders
                                                                        if o not in near(enemy, (b.x, b.y))])
        return sorted(out, key=lambda c: -c.score)

    def reserve(self, snap: Snapshot) -> Candidate | None:
        """A drop at home, RESERVE_AHEAD cells toward the AI's buildings, while none of our armed
        units is at the front (there the drop is kept for the assault)."""
        me = snap.player_index
        live = [o for o in snap.objects if o.on_map and o.health > 0 and self.db.technos.get(o.type_id)]
        ours = [o for o in live if o.owner == me and o.kind == "building"]
        neutral = {h.index for h in snap.houses if h.country in ("Neutral", "Special")}
        theirs = [o for o in live if o.kind == "building" and o.owner != me and o.owner not in neutral
                  and (self.enemy is None or o.owner == self.enemy)]
        if not ours:
            return None
        home = (sum(o.x for o in ours) / len(ours), sum(o.y for o in ours) / len(ours))
        if any(o.owner == me and o.kind != "building" and self._armed(o)
               and math.dist((o.x, o.y), home) > FRONT for o in live):
            return None
        cell = home
        if theirs:
            ai = (sum(o.x for o in theirs) / len(theirs), sum(o.y for o in theirs) / len(theirs))
            d = math.dist(home, ai)
            if d > 0:
                k = min(1.0, RESERVE_AHEAD / d)
                cell = (home[0] + (ai[0] - home[0]) * k, home[1] + (ai[1] - home[1]) * k)
        return Candidate("reserve", (round(cell[0]), round(cell[1])), 0.0, {"won": True, "vs": {}, "with": {}})

    def tick(self, snap: Snapshot) -> Candidate | None:
        """Fire the charged drop at the best positive candidate; None when nothing was fired."""
        if snap.frame - self._checked < CHECK_EVERY:
            return None
        self._checked = snap.frame
        try:
            ready = [sw for sw, (charged, _) in (self.commander.supers() or {}).items() if charged and sw in DROPS]
        except BridgeError:
            return None
        if not ready:
            self._charged_at = None
            return None
        if self._charged_at is None:
            self._charged_at = snap.frame
        sw = ready[0]
        kind, n = DROPS[sw]
        cands = self.candidates(snap, Counter({kind: n}))
        waited = snap.frame - self._charged_at >= HOLD_MAX
        # After HOLD_MAX the best fight the drop wins, even at no gain (live series_v20 game 2 a 0
        # score dropped conscripts under two Harriers they cannot shoot).
        fallback = [c for c in cands if c.score >= 0 and c.detail.get("won")] if waited else []
        best = cands[0] if cands and cands[0].score > 0 else (fallback[0] if fallback else None)
        if best is None and waited:
            best = self.reserve(snap)
        if best is None:
            return None
        try:
            self.commander.special(sw, best.cell)
        except BridgeError as e:
            self.log.append((snap.frame, "failed", best.cell, best.score, str(e)))
            return None
        self.log.append((snap.frame, best.kind, best.cell, round(best.score), best.detail))
        self.dropped[kind] += n
        self._charged_at = None
        return best
