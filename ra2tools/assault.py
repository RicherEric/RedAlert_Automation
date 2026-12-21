"""Send the army at the AI base until the AI is defeated (stage 6, live side of VictoryProblem).

Two phases. Gather: every unit moves to a rally point `gather_distance` cells short of the AI base
(on the side we come from) and the attack waits until `gather_ready` of the army is there, so fast
tanks do not arrive alone (the first live test vs the hard AI lost all its tanks that way). Attack:
YR 1.001 has no attack-move, so every unit gets an explicit ATTACK order: the weakest armed enemy
within `threat_range` cells of it (focus fire on whatever is shooting back: units, pillboxes),
else the construction yard (the AI rebuilds its defences as long as it has one), else the nearest
armed building, else the nearest building, else the nearest enemy object. Orders are re-issued when
a target dies or something more urgent comes close, and at most every `retarget_frames` per unit
otherwise.
"""
from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass, field

from .bridge import BridgeError
from .gamedata import GameData
from .memory import ObjectState, Snapshot

def _seg_dist(p: tuple[float, float], a: tuple[float, float], b: tuple[float, float]) -> float:
    """Distance from point p to the segment a-b."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    n = dx * dx + dy * dy
    t = 0.0 if n == 0 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / n))
    return math.dist(p, (a[0] + t * dx, a[1] + t * dy))


_FOUNDATIONS: dict | None = None  # building type -> (w, h) cells, loaded on first use (Assault._half)

NOT_ARMY = {"AMCV", "SMCV", "PCV", "BPLN"}  # BPLN: the MiGs Boris calls in, not ours to command
CONSTRUCTION_YARDS = {"GACNST", "NACNST", "YACNST"}
PARADROP = {"CAAIRP"}  # tech airport: its owner gets paratroopers
AIRSTRIKE = {"Flare"}  # Boris's laser: on a building it calls in MiGs (damage 1 in the tables)
# Superweapons: the Weather Controller's storm razed our tech, radar, barracks and power in 150
# frames (series_v10 game 2) and the Chronosphere drops tanks in our base; razing them stops both.
SUPERWEAPONS = {"GAWEAT", "GACSPH", "NAMISL", "NAIRON", "YAGNTC", "YAPPET"}
ARTILLERY_RANGE = 14.0  # a unit outranging this (V3, 18 cells) shells buildings from beyond the Prism Towers (8)


# GI sandbags (2026-12-19, user): the GI's deployed gun (Para: 25 damage every 15 frames, 5 cells)
# is ~2x its rifle (M60: 15 / 20, 4 cells) and the only one the sim gives it once deployed, but the
# live controllers never deployed; the 8 paratroopers of each American drop just stood about.
# A GI (any infantry with DeployFire) digs in when an enemy is within its deployed range plus
# DIG_REACH, or at home after DIG_IDLE frames idle; dug in, the controllers give it no orders
# (it fires at what comes in range) until nothing has been in reach for DIG_QUIET frames, then a
# second DEPLOY takes the sandbags down and it is commanded again DIG_TIME frames later.
DIG_REACH = 1.0
DIG_IDLE = 90
DIG_QUIET = 150
DIG_TIME = 30
TEND_REACH = 12.0  # cells: a repair IFV goes to hurt vehicles this close
TEND_EVERY = 150   # frames between its MOVEs


ENGAGED_SHARE = 0.5  # share of the army (by cost) at the rally before a fight there starts the attack
# Live series_v11 game 1 (2026-11-09): after the order to gather, the 17 vehicles stayed at home
# for 3800 frames although a MOVE went to each every 300 frames, while the infantry and Boris
# walked ahead alone and lost 11 units before the rally. Bridge errors were dropped unlogged
# (MOVE answers "ERR event queue full" when the game's event list is full), so now every MOVE
# result goes to `move_log`, a unit that has not moved for STUCK_FRAMES is sent to a free cell
# beside it first, and units more than GATHER_LEAD cells ahead of the army hold.
# 600 until 2026-12-18: in 3 of 8 live games vs the Soviet AI the vehicles did not move on the first
# MOVE to the rally and sat at home 600 frames until the first aside (amer_prism2 4, amer_mirage 1
# and 9); the army left strung out behind the dogs and the AI's second wave caught it piecemeal
# (mirage 9: 11 units left, 5 gathered). The games without it all won their first wave.
STUCK_FRAMES = 300  # the soonest a unit can be ordered again (300-frame order spacing)
STUCK_MOVE = 1.0     # cells: less than this since its order counts as not moving
# Long MOVEs are what the vehicles ignore, short ones they take: in the 4 live games of 2026-12-18
# where they sat (amer_prism2 4 and 13, amer_mirage 1 and 9), every vehicle ignored the ~50-cell MOVE
# to the rally, and in game 13 (STUCK_FRAMES 300) each then took every 8-cell leg, so the army
# arrived but 1100 frames late (300 frames a leg). So a unit that has not moved QUICK_STUCK frames
# after its order goes in legs at once, and the next leg goes as soon as it is LEG_REACHED of the last.
QUICK_STUCK = 90
LEG_REACHED = 2.0
GATHER_LEAD = 10.0   # cells ahead of the army's (value-weighted) median distance to the rally
# The leg to the second rally ends inside the AI's reach, so there nobody may run ahead of the rear
# of the army: within REGROUP_LEAD cells of where the rearmost REGROUP_REAR of its value is. Live
# 2026-12-18 (amer_prism2 game 1) the Grizzlies (speed 6) reached the siege spot, 12 cells from the
# AI yard, 5-10 cells before the Prism tanks (speed 4) and died to 21 conscripts and a Tesla coil;
# only one Prism tank came back. The median rule did not hold them: the Grizzlies were the median.
REGROUP_LEAD = 4.0
REGROUP_REAR = 0.8
# A unit once stuck goes on in legs this long, the last to a cell beside the rally (cycling):
# live series_v19 game 1 the vehicles did not move on a MOVE to the rally (57, 57) but did on each
# 3-cell aside, so they crawled for 9400 frames while the infantry got there.
GATHER_LEG = 8.0
# A priority building this far from a unit, while others are nearer, draws only a detachment:
# units until those on it kill it within DETACH_FRAMES. Live series_v19 game 2 the rule sent the
# whole army 60 cells off to the tech airport (a "maker") while the AI base, down to a few
# pillboxes and a refinery, rebuilt (2 -> 3 buildings); the win came ~2100 frames later.
DETACH_RANGE = 25.0
DETACH_FRAMES = 300
# Wait at the rally for an opening (2026-11-10): over 40 live first waves (series_v6-v12) the
# battle sim could not tell the 11 won from the lost, but where the AI army stood could: our army
# value over the AI's armed units within OPENING_RADIUS of its construction yard: under 1.65 only
# 1 of 13 first waves won, at 2 or more 7 of 19 (under 2: 4 of 21).
OPENING_RADIUS = 20.0
# Second rally at a focus-fire spot (2026-11-14, user: "建築物可以集火的位置"): the whole map is
# visible, so before going in pick, on our side of the AI base, the cell from which the main guns
# reach the most priority-weighted building value with the fewest defences covering it; the old
# second rally was just regroup_distance cells from the base centre towards the army.
SIEGE_RADIUS = 25.0   # candidate cells within this of the AI base centre
SIEGE_STEP = 2        # grid step of the candidates
SIEGE_SLACK = 2.0     # cells a unit at the spot may still have to close in

@dataclass
class Assault:
    db: GameData
    commander: object               # Bridge (attack(unit, target), move(unit, cell))
    enemy: int                      # the AI house index
    threat_range: float = 9.0
    retarget_frames: int = 60
    gather_distance: float = 22.0   # 0: no gathering, attack at once
    gather_radius: float = 6.0      # within this of the rally point counts as gathered
    gather_ready: float = 0.9       # share of the army that must be gathered
    gather_timeout: int = 2000      # frames, then attack with whoever is there
    # Gathering (both rallies and the opening wait) never takes longer than this: live gathers
    # over 4000 frames won 1 of 6 (83 gathers, series_v4-v19), series_v19 game 1 took 9383 and lost 17 units
    # on the way while deaths and crawling counted as progress for the timeout.
    gather_max: int = 4000
    # Second rally this close to the AI base (0: none). From the first rally every unit still
    # moved at its own speed and the Rhinos reached the base ~150 frames before the infantry
    # and died first (live vs medium, 2026-11-01).
    regroup_distance: float = 14.0
    siege: bool = True              # second rally at the focus-fire spot (_siege_point)
    siege_log: dict | None = None   # the spot chosen: cell, reach, what it hits, defences on it
    # Unit types left out of this army: the home guard for the Assault, everyone else for the
    # home Defence while the army is away (see execute.py run_attack).
    exclude: frozenset = frozenset()
    only: frozenset | None = None
    skip: set = field(default_factory=set)   # unit addresses another controller uses (Steward.claimed)
    extra: set = field(default_factory=set)  # unit addresses in this army whatever their type (reinforcements)
    # Frames-of-fire horizon for focus fire: a target the units already on it kill within this
    # many frames gets no more shooters (overkill); one they are still working on draws more.
    focus_frames: int = 45
    # During the attack a ground unit this many cells nearer the AI base than the slowest ground
    # units, with nothing in its own range, falls back to them (0: off). Live 2026-11-06 (game
    # 14) the Rhinos and flak tracks drove 4-8 cells ahead of the Apocalypses into the Prism
    # Towers and died before the Apocalypses fired.
    pace_lead: float = 3.0
    # A designator (Boris) shoots back only at enemy units this close that can hurt him; else he
    # lasers buildings for airstrikes. Live series_v7 his rifle duelled GIs and pillboxes while
    # the MiGs came only when nothing else was left to shoot.
    designator_guard: float = 6.0
    # At the first rally, wait until our army is worth opening_ratio x the AI army at home (0: go
    # at once), at most opening_wait frames: the AI grows meanwhile (sim: each 1000 frames later wins less).
    opening_ratio: float = 2.0
    opening_wait: int = 3000
    opening: dict | None = None     # how the wait ended: frame, ratio, ours, ai_home, waited, reason
    _wait_from: int | None = None
    order_log: list = field(default_factory=list)  # (frame, unit type, target type, x, y) per attack order
    # (frame, unit type, x, y, "ok" | bridge error, why, unit address) per MOVE; why: rally, hold, aside, leg, defend
    move_log: list = field(default_factory=list)
    started: int | None = None
    stage_started: int | None = None
    regrouping: bool = False
    attack_started: int | None = None
    rally: tuple[int, int] | None = None
    _progress: tuple = (-10**9, {})  # (frame, {unit: (cost, distance still to go)}) for the timeout
    _gather_from: int | None = None
    orders: int = 0
    _target: dict[int, int] = field(default_factory=dict)      # our unit -> target address
    _ordered_at: dict[int, int] = field(default_factory=dict)  # our unit -> frame of last order
    _commit: dict[int, float] = field(default_factory=dict)    # enemy -> damage per frame aimed at it
    _moved_from: dict[int, tuple] = field(default_factory=dict)  # our unit -> (frame, x, y) of its gather order
    _unstick: dict[int, int] = field(default_factory=dict)       # our unit -> times sent aside
    _leg_to: dict[int, tuple] = field(default_factory=dict)      # our unit -> its last leg's cell
    _rally_at: dict[int, int] = field(default_factory=dict)      # our unit -> frame of its last MOVE to the rally
    _dug: dict[int, int] = field(default_factory=dict)           # our GI -> frame of its DEPLOY (sandbags up)
    _undug: dict[int, int] = field(default_factory=dict)         # our GI -> frame its sandbags went down
    _reach_at: dict[int, int] = field(default_factory=dict)      # our dug-in GI -> last frame an enemy was in reach
    _still: dict[int, tuple] = field(default_factory=dict)       # our GI -> (frame, x, y) since it has not moved
    dig_log: list = field(default_factory=list)                  # (frame, unit type, x, y, "up" | "down", why)
    # IFVs with a passenger aboard (gunner.Loader.rides: address -> "FV+E1"): their weapon is the
    # passenger's, and the repair ones (medics) follow the army instead of being sent at enemies.
    rides: dict = field(default_factory=dict)
    _tended: dict[int, int] = field(default_factory=dict)        # medic -> frame of its last MOVE

    def army(self, snap: Snapshot) -> list[ObjectState]:
        out = []
        for o in snap.objects:
            t = self.db.technos.get(o.type_id)
            if (o.owner == snap.player_index and o.on_map and o.health > 0 and o.kind != "building"
                    and t is not None and t.combat_weapons and not t.harvester and o.type_id not in NOT_ARMY
                    and o.address not in self.skip
                    and (o.address in self.extra
                         or (o.type_id not in self.exclude and (self.only is None or o.type_id in self.only)))):
                out.append(o)
        return out

    def enemies(self, snap: Snapshot) -> list[ObjectState]:
        return [o for o in snap.objects if o.owner == self.enemy and o.on_map and o.health > 0]

    def defeated(self, snap: Snapshot) -> bool:
        house = next((h for h in snap.houses if h.index == self.enemy), None)
        if house is None:
            return False  # no house data (the match has ended): unknown, not a win
        if house.defeated:
            return True
        return not any(o.kind == "building" for o in self.enemies(snap))

    def _techno(self, o: ObjectState):
        """The object's Techno with the weapons the tables leave out stood in for, as the tactical
        sim has them (tactics.tactical_db): a garrisoned building (a civilian building the AI owns)
        fires its occupants' guns, a Chrono Legionnaire erases, Tanya's C4. Live series_v17 game 1
        (2026-11-14) the Apocalypses ignored a Chrono Legionnaire erasing one of them and drove past
        the AI's garrisoned castle: to the rule both were unarmed."""
        if o.address in self.rides and self.rides[o.address] in self.db.technos:
            return self.db.technos[self.rides[o.address]]
        t = self.db.technos.get(o.type_id)
        if t is None:
            return None
        key = (o.type_id, o.owner == self.enemy and t.kind == "building" and bool(t.occupants)
               and not t.combat_weapons)
        cache = self.__dict__.setdefault("_patched", {})
        if key not in cache:
            from .tactics import tactical_db
            tdb, ids = tactical_db(self.db, [o] if key[1] else [], self.enemy, 1.0)
            cache[key] = tdb.technos.get(ids.get(o.address, o.type_id), t)
        return cache[key]

    def _half(self, o: ObjectState) -> float:
        """Cells from a building's centre to its far edge (half its longer side; 0 for units): a
        gun's range counts from its edge. Live 2026-12-18 (amer_prism2 game 11) the siege spot was
        7.1 cells from the centre of the AI's garrisoned 4x2 house, out of reach by its 6 + 1, and
        the conscripts inside and around it killed 3 Grizzlies there."""
        if o.kind != "building":
            return 0.0
        global _FOUNDATIONS
        if _FOUNDATIONS is None:
            try:
                from .placement import foundations
                _FOUNDATIONS = foundations()
            except OSError:
                _FOUNDATIONS = {}
        return max(_FOUNDATIONS.get(o.type_id, (1, 1))) / 2

    def _armed(self, o: ObjectState) -> bool:
        t = self._techno(o)
        return t is not None and bool(t.combat_weapons)

    def _fighter(self, o: ObjectState) -> bool:
        """Armed and not a free support plane passing over (paradrop, spy plane: cost 0). Live
        2026-11-06 a paradrop plane flying past the rally point started the attack early."""
        t = self.db.technos.get(o.type_id)
        return self._armed(o) and not (t.kind == "aircraft" and not t.cost)

    def _dps(self, unit: ObjectState, target: ObjectState) -> float:
        """Damage per frame of `unit`'s best weapon against `target`'s armour (0: cannot hurt it)."""
        a, b = self._techno(unit), self._techno(target)
        if a is None or b is None:
            return 0.0
        return max((w.damage * w.burst * w.verses[b.armor] / max(w.rof, 1)
                    for w in a.combat_weapons if (w.aa if b.is_air else w.ag)), default=0.0)

    def _focus(self, unit: ObjectState, o: ObjectState, dps: float) -> float:
        """Enemy value destroyed per frame if `unit` joins the units already shooting `o`
        (focus fire), cut to a quarter when those already kill it within focus_frames."""
        others = self._commit.get(o.address, 0.0) - (dps if self._target.get(unit.address) == o.address else 0.0)
        value = self.db.technos[o.type_id].cost or 100
        # ×4 for what can shoot back at this unit (as the battle sim scores armed targets): live
        # 2026-11-06 the Kirovs bombed riflemen while Patriots and GIs brought them down.
        score = value * (dps + others) / max(o.health, 1) * (4.0 if self._dps(o, unit) > 0 else 1.0)
        return score * 0.25 if others * self.focus_frames >= o.health * 1.2 else score

    def _commitments(self, army: list[ObjectState], enemies: list[ObjectState]) -> None:
        by = {o.address: o for o in enemies}
        self._commit = {}
        for u in army:
            t = by.get(self._target.get(u.address))
            if t is not None:
                self._commit[t.address] = self._commit.get(t.address, 0.0) + self._dps(u, t)

    def bomber(self, type_id: str) -> bool:
        """A slow airship that drops bombs straight down (Kirov): it never gets over a unit that moves."""
        t = self.db.technos.get(type_id)
        return t is not None and t.is_air and bool(t.combat_weapons) and max(w.range for w in t.combat_weapons) <= 2

    def designator(self, type_id: str) -> bool:
        t = self.db.technos.get(type_id)
        return t is not None and any(w.id in AIRSTRIKE for w in t.weapons)

    def _airstrike(self, unit: ObjectState, enemies: list[ObjectState]) -> ObjectState | None:
        """The building a designator should laser, or None when he must fight for himself.
        The laser (12 cells) outranges the Prism Towers, so the defences come first: the MiGs
        take them out ahead of the army. The game walks him into laser range, no closer."""
        d = lambda o: math.dist((unit.x, unit.y), (o.x, o.y))
        if any(o.kind != "building" and d(o) <= self.designator_guard and self._dps(o, unit) > 0
               for o in enemies):
            return None
        buildings = [o for o in enemies if o.kind == "building"]
        reach = max((w.range for w in self.db.technos[unit.type_id].weapons if w.id in AIRSTRIKE), default=0.0)
        for group in ([o for o in buildings if o.type_id in SUPERWEAPONS and d(o) <= reach + 4],
                      [o for o in buildings if self._fighter(o)],
                      [o for o in buildings if o.type_id in CONSTRUCTION_YARDS], buildings):
            if group:
                return min(group, key=d)
        return None

    def _choose(self, unit: ObjectState, enemies: list[ObjectState]) -> ObjectState | None:
        if not enemies:
            return None
        d = lambda o: math.dist((unit.x, unit.y), (o.x, o.y))
        if self.bomber(unit.type_id) and any(o.kind == "building" for o in enemies):
            # Buildings only, the nearest that shoots back at it first: live 2026-11-06 the Kirovs
            # chased tanks and GIs across the AI base and razed nothing while Patriots shot them down.
            enemies = [o for o in enemies if o.kind == "building"]
            near = [o for o in enemies if d(o) <= self.threat_range + 4]
            for group in ([o for o in near if self._dps(o, unit) > 0], [o for o in near if self._armed(o)]):
                if group:
                    return min(group, key=d)
        reach = self._range(unit, next((o for o in enemies if o.kind == "building"), enemies[0]))
        if reach >= ARTILLERY_RANGE:
            # Artillery (V3) shells a superweapon in range first, then the defences it outranges.
            for group in ([o for o in enemies if o.type_id in SUPERWEAPONS],
                          [o for o in enemies if o.kind == "building" and self._armed(o)]):
                group = [o for o in group if d(o) <= reach]
                if group:
                    return min(group, key=d)
        threats = [o for o in enemies if self._armed(o) and d(o) <= self.threat_range]
        hurt = [(o, self._dps(unit, o)) for o in threats]
        hurt = [(o, dps) for o, dps in hurt if dps > 0]
        if hurt:
            # Most enemy value destroyed per frame (cost over time to kill): Tesla Troopers take
            # on tanks, conscripts the infantry. Lowest raw health sent everyone at the GIs while
            # the Grizzlies crushed our infantry (live vs medium, 2026-11-01). Counting the
            # damage of the units already on a target makes them finish it together.
            return max(hurt, key=lambda p: (self._focus(unit, p[0], p[1]), -d(p[0])))[0]
        if threats:
            return min(threats, key=lambda o: (o.health, d(o)))
        buildings = [o for o in enemies if o.kind == "building"]
        tech = lambda o: self.db.technos.get(o.type_id)
        # Power plants first while powered defences stand (Prism Towers, Patriots go offline
        # without power: guides' "power cutting"); then what makes and drops units: factories,
        # and the tech airport, whose paratroopers raided our empty base (live vs medium).
        powered = any(self._armed(o) and (tech(o).power or 0) < 0 for o in buildings)
        power = [o for o in buildings if (tech(o).power or 0) > 0] if powered else []
        makers = [o for o in buildings if tech(o).factory or o.type_id in PARADROP]
        nearby = any(d(o) <= DETACH_RANGE for o in buildings)
        # A far one takes units that alone would kill it within 4 x DETACH_FRAMES (not the V3s:
        # 200 x 0.5 every 400 frames, 3200 frames for the 800 of the airport), until it is manned.
        joins = lambda o: self._target.get(unit.address) == o.address or (
            self._commit.get(o.address, 0.0) * DETACH_FRAMES < o.health
            and self._dps(unit, o) * 4 * DETACH_FRAMES >= o.health)
        for group in ([o for o in buildings if o.type_id in CONSTRUCTION_YARDS],
                      [o for o in buildings if o.type_id in SUPERWEAPONS], power, makers,
                      [o for o in buildings if self._armed(o)]):
            if nearby:
                group = [o for o in group if d(o) <= DETACH_RANGE or joins(o)]
            if group:
                return min(group, key=d)
        for group in (buildings, enemies):
            if group:
                return min(group, key=d)
        return None

    def _rally_point(self, army: list[ObjectState], enemies: list[ObjectState],
                     distance: float | None = None) -> tuple[int, int] | None:
        """`distance` (default gather_distance) cells from the AI base centre towards our army."""
        distance = self.gather_distance if distance is None else distance
        pts = [(o.x, o.y) for o in enemies if o.kind == "building"] or [(o.x, o.y) for o in enemies]
        if not pts or not army:
            return None
        bx, by = sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
        ax, ay = sum(o.x for o in army) / len(army), sum(o.y for o in army) / len(army)
        dist = math.dist((ax, ay), (bx, by))
        if dist <= distance:
            return None  # already that close: nothing to gather for
        # Back off (up to 16 cells) out of reach of the AI's guns: live 2026-11-06 a Tesla coil
        # 14 cells from the rally point shot at whoever arrived first.
        guns = [(e.x, e.y, self._half(e)) for e in enemies if e.kind == "building" and self._fighter(e)]
        point = lambda d: (bx + (ax - bx) * d / dist, by + (ay - by) * d / dist)
        reach = self.threat_range + self.gather_radius + 2
        limit = min(distance + 16, dist - 5)
        while distance + 4 <= limit and any(math.dist(point(distance), (x, y)) <= reach + h for x, y, h in guns):
            distance += 4
        x, y = point(distance)
        return round(x), round(y)

    def _siege_weight(self, o: ObjectState, powered: bool) -> float:
        t = self.db.technos.get(o.type_id)
        if o.type_id in CONSTRUCTION_YARDS or o.type_id in SUPERWEAPONS:
            return 3.0
        if t.factory or o.type_id in PARADROP or (powered and (t.power or 0) > 0):
            return 2.0
        return 1.5 if self._armed(o) else 1.0

    def _siege_point(self, army: list[ObjectState], enemies: list[ObjectState]) -> tuple[int, int] | None:
        """Focus-fire spot on our side of the AI base: most priority-weighted building value in
        reach of the army's main guns (value-weighted median ground range at buildings), on a cell
        no defence covers (the army gathers there), nearer our army on ties. None without one."""
        buildings = [o for o in enemies if o.kind == "building"]
        ground = [o for o in army if not self.db.technos[o.type_id].is_air]
        if not buildings or not ground:
            return None
        cost = lambda o: self.db.technos[o.type_id].cost or 1
        ranges = sorted((self._range(o, buildings[0]), cost(o)) for o in ground)
        half, acc, reach = sum(c for _, c in ranges) / 2, 0.0, 0.0
        for r, c in ranges:
            acc += c
            if acc >= half:
                reach = r
                break
        if reach <= 0:
            return None
        bx = sum(o.x for o in buildings) / len(buildings)
        by = sum(o.y for o in buildings) / len(buildings)
        ax, ay = sum(o.x for o in ground) / len(ground), sum(o.y for o in ground) / len(ground)
        home = math.dist((ax, ay), (bx, by))
        powered = any(self._armed(o) and (self.db.technos[o.type_id].power or 0) < 0 for o in buildings)
        worth = {o.address: self._siege_weight(o, powered) * cost(o) for o in buildings}
        # A defence covers a cell if it can hurt the army's typical (median-cost) ground unit there.
        typical = sorted(ground, key=cost)[len(ground) // 2]
        guns = [(o, self._range(o, typical)) for o in enemies if o.kind == "building" and self._range(o, typical) >= 0]
        best, key = None, None
        span = int(SIEGE_RADIUS)
        for dx in range(-span, span + 1, SIEGE_STEP):
            for dy in range(-span, span + 1, SIEGE_STEP):
                c = (round(bx) + dx, round(by) + dy)
                if math.dist(c, (bx, by)) > SIEGE_RADIUS or math.dist(c, (ax, ay)) > home - 4:
                    continue
                hit = [o for o in buildings if math.dist(c, (o.x, o.y)) <= reach + SIEGE_SLACK]
                if not hit:
                    continue
                covered = [o for o, r in guns if math.dist(c, (o.x, o.y)) <= r + 1 + self._half(o)]
                if covered:
                    # The army waits here for the slow ones: live series_v20 game 9 the spot was
                    # under a Tesla coil and a pillbox, the flak tracks got there first and 7 of 8 died.
                    continue
                # Rather a spot whose straight way from the army passes no defence: live 2026-12-18
                # (amer_prism2 game 15) the way to (41, 84) ran past the AI's garrisoned castle,
                # whose conscripts killed a Grizzly, a flak track and a dog before the spot.
                clear = not any(_seg_dist((o.x, o.y), (ax, ay), c) <= r + 1 + self._half(o) for o, r in guns)
                k = (clear, sum(worth[o.address] for o in hit), -math.dist(c, (ax, ay)))
                if key is None or k > key:
                    best, key = (c, hit, covered), k
        if best is None:
            return None
        c, hit, covered = best
        self.siege_log = {"cell": c, "reach": reach, "hits": dict(Counter(o.type_id for o in hit)),
                          "covered_by": dict(Counter(o.type_id for o in covered))}
        return c

    def _gather(self, snap: Snapshot, army: list[ObjectState], enemies: list[ObjectState]) -> bool:
        """Move to the rally point; True once the attack may start."""
        if self.gather_distance <= 0:
            return True
        if self.stage_started is None:
            self.stage_started = snap.frame
        if self._gather_from is None:
            self._gather_from = snap.frame
        if snap.frame - self._gather_from >= self.gather_max:
            if self.opening is None:
                self.opening = {"frame": snap.frame, "waited": snap.frame - self._gather_from, "reason": "gather_max"}
            return True
        if self.rally is None:
            self.rally = self._rally_point(army, enemies)
            if self.rally is None:
                return True
        near = lambda o: math.dist((o.x, o.y), self.rally) <= self.gather_radius
        # By value: 20 conscripts at the rally are not the army while the Kirovs are still far
        # behind (live vs medium: the ground went in alone, the Kirovs arrived 2000+ frames later).
        cost = lambda o: self.db.technos[o.type_id].cost or 1
        # A fight at the rally starts the attack only once most of the army is there: live
        # 2026-11-06 a raider at our base, a paradrop plane or a Tesla coil near the rally each
        # started it with the first fast units, the Kirovs 5000 frames behind (games 4-9).
        engaged = any(self._fighter(e) and math.dist((u.x, u.y), (e.x, e.y)) <= self.threat_range
                      for u in army if near(u) for e in enemies)
        if engaged and sum(cost(o) for o in army if near(o)) >= ENGAGED_SHARE * sum(map(cost, army)):
            return True
        # Jets (kind "aircraft": Harriers, Black Eagles) circle and fly back to their pads, so they
        # never sit at the rally; they catch up in seconds. Live 2026-12-18 (amer_seal game 1) one
        # Harrier, 14% of the army's value, kept the ground units waiting at the rally ~1300 frames
        # while the AI added a fifth defence. Kirovs and other slow airships are still waited for.
        held = [o for o in army if self.db.technos[o.type_id].kind != "aircraft"] or army
        # The timeout counts from the last progress: slow Kirovs still closing in are waited for.
        # Progress of the units alive at both samples only: a death is not progress.
        if snap.frame - self._progress[0] >= 300:
            now = {o.address: (cost(o), 0.0 if near(o) else math.dist((o.x, o.y), self.rally)) for o in held}
            then = self._progress[1]
            both = [a for a in now if a in then]
            if both and sum(now[a][0] * now[a][1] for a in both) < 0.95 * sum(then[a][0] * then[a][1] for a in both):
                self.stage_started = snap.frame
            self._progress = (snap.frame, now)
        if ((sum(cost(o) for o in held if near(o)) >= self.gather_ready * sum(map(cost, held))
                or snap.frame - self.stage_started >= self.gather_timeout)
                and (self.regrouping or self._opening(snap, army, enemies, cost))):
            if self.regrouping or self.regroup_distance <= 0:
                return True
            nxt = self._rally_point(army, enemies, self.regroup_distance)
            if nxt is None:
                return True
            spot = self._siege_point(army, enemies) if self.siege else None
            if spot is not None:
                nxt = spot
            self.regrouping, self.rally, self.stage_started = True, nxt, snap.frame
            self._progress = (-10**9, {})
            self._ordered_at.clear()  # and order everyone on to it below
        lead = (self._lead_limit(army, cost, REGROUP_REAR, REGROUP_LEAD) if self.regrouping
                else self._lead_limit(army, cost))
        fighting = self._fight_on_the_way(snap, [o for o in army if o.address not in self._medics()], enemies)
        for unit in army:
            if near(unit):
                self._moved_from.pop(unit.address, None)
                continue
            if unit.address in fighting:
                self._moved_from[unit.address] = (snap.frame, unit.x, unit.y)  # fighting is not being stuck
                continue
            pos = (unit.x, unit.y)
            seen = self._moved_from.get(unit.address)
            if seen is None or math.dist(pos, seen[1:]) >= STUCK_MOVE:
                self._moved_from[unit.address] = seen = (snap.frame, *pos)
            ahead = lead is not None and math.dist(pos, self.rally) < lead
            if ahead:
                self._moved_from[unit.address] = (snap.frame, *pos)  # waiting is not being stuck
            since = snap.frame - self._ordered_at.get(unit.address, -10**9)
            leg = self._leg_to.get(unit.address)
            leg_done = leg is not None and math.dist(pos, leg) <= LEG_REACHED
            went = self._rally_at.get(unit.address)
            quick = (not self._unstick.get(unit.address) and went is not None
                     and snap.frame - went >= QUICK_STUCK and seen[0] <= went)
            if since < 300 and (ahead or not (leg_done or quick)):
                continue
            if ahead:
                cell, why = (round(unit.x), round(unit.y)), "hold"  # until the army catches up
            elif quick:
                self._unstick[unit.address] = 1
                self._moved_from[unit.address] = (snap.frame, *pos)
                cell, why = self._leg(unit), "leg"
            elif snap.frame - seen[0] >= STUCK_FRAMES:
                cell, why = self._aside(unit), "aside"
                self._moved_from[unit.address] = (snap.frame, *pos)
            elif self._unstick.get(unit.address):
                cell, why = self._leg(unit), "leg"
            else:
                cell, why = self.rally, "rally"
            if self._order_move(snap, unit, cell, why):
                self._ordered_at[unit.address] = snap.frame
                if why == "leg":
                    self._leg_to[unit.address] = cell
                else:
                    self._leg_to.pop(unit.address, None)
                if why == "rally":
                    self._rally_at[unit.address] = snap.frame
                else:
                    self._rally_at.pop(unit.address, None)
        return False

    def ai_home_value(self, enemies: list[ObjectState]) -> float:
        """Cost of the AI's armed units (not buildings, not harvesters) near its construction
        yard, else near the centre of its buildings."""
        yard = next((o for o in enemies if o.type_id in CONSTRUCTION_YARDS), None)
        pts = [(o.x, o.y) for o in enemies if o.kind == "building"]
        if yard is not None:
            home = (yard.x, yard.y)
        elif pts:
            home = (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))
        else:
            return 0.0
        total = 0.0
        for o in enemies:
            t = self.db.technos.get(o.type_id)
            if (o.kind != "building" and self._fighter(o) and not t.harvester
                    and math.dist((o.x, o.y), home) <= OPENING_RADIUS):
                total += t.cost or 0
        return total

    def _opening(self, snap: Snapshot, army: list[ObjectState], enemies: list[ObjectState], cost) -> bool:
        """Gathered at the first rally: go now? Yes once our army is worth opening_ratio x the
        AI army at home, or after opening_wait frames of waiting."""
        if self.opening_ratio <= 0:
            return True
        if self._wait_from is None:
            self._wait_from = snap.frame
        ours, theirs = float(sum(map(cost, army))), self.ai_home_value(enemies)
        ratio = ours / theirs if theirs else math.inf
        waited = snap.frame - self._wait_from
        if ratio >= self.opening_ratio:
            reason = "ratio"
        elif waited >= self.opening_wait:
            reason = "timeout"
        else:
            return False
        self.opening = {"frame": snap.frame, "ratio": round(ratio, 2), "ours": ours, "ai_home": theirs,
                        "waited": waited, "reason": reason}
        return True

    def _lead_limit(self, army: list[ObjectState], cost, share: float = 0.5,
                    lead: float = GATHER_LEAD) -> float | None:
        """Distance to the rally under which a unit is too far ahead of the army and waits: the
        distance by which `share` of the army's value (nearest first; 0.5 = the value-weighted
        median) is counted, minus `lead` (None with fewer than 2 units). Jets are left out."""
        army = [o for o in army if self.db.technos[o.type_id].kind != "aircraft"]
        if len(army) < 2:
            return None
        dists = sorted((math.dist((o.x, o.y), self.rally), cost(o)) for o in army)
        need, acc = sum(c for _, c in dists) * share, 0.0
        for d, c in dists:
            acc += c
            if acc >= need:
                return d - lead
        return None

    def _leg(self, unit: ObjectState) -> tuple[int, int]:
        """For a unit stuck before: GATHER_LEG cells towards the rally, or once that close a cell
        3 from the rally (a different side each time it got stuck)."""
        dx, dy = self.rally[0] - unit.x, self.rally[1] - unit.y
        d = math.hypot(dx, dy) or 1.0
        if d > GATHER_LEG:
            return round(unit.x + dx * GATHER_LEG / d), round(unit.y + dy * GATHER_LEG / d)
        ox, oy = ((-1, -1), (1, -1), (1, 1), (-1, 1))[self._unstick.get(unit.address, 0) % 4]
        return self.rally[0] + 3 * ox, self.rally[1] + 3 * oy

    def _aside(self, unit: ObjectState) -> tuple[int, int]:
        """A cell 3 to the side of a stuck unit (alternating sides) and 2 towards the rally."""
        n = self._unstick.get(unit.address, 0)
        self._unstick[unit.address] = n + 1
        dx, dy = self.rally[0] - unit.x, self.rally[1] - unit.y
        norm = math.hypot(dx, dy) or 1.0
        dx, dy = dx / norm, dy / norm
        side = 1 if n % 2 == 0 else -1
        return round(unit.x - dy * 3 * side + dx * 2), round(unit.y + dx * 3 * side + dy * 2)

    def _digger(self, o: ObjectState):
        """The deployed weapon of a GI-like unit (DeployFire infantry with two weapons), else None."""
        t = self.db.technos.get(o.type_id)
        if t is None or t.kind != "infantry" or not t.deploy_fire or len(t.combat_weapons) < 2:
            return None
        return t.combat_weapons[1]

    def _dig_in(self, snap: Snapshot, army: list[ObjectState], enemies: list[ObjectState],
                home: tuple[float, float] | None = None, home_radius: float = 0.0) -> set:
        """GI sandbags (see DIG_REACH). Returns the addresses the controller leaves alone this tick:
        dug in, or with sandbags going up or down."""
        busy: set = set()
        # _dug/_undug/_reach_at may be shared with the other controllers (share_sandbags), so only
        # the dead are dropped, not GIs another controller commands
        alive = {o.address for o in snap.objects} | {o.address for o in army}
        for d in (self._dug, self._undug, self._reach_at, self._still):
            for k in [k for k in d if k not in alive]:
                d.pop(k)
        for u in army:
            w = self._digger(u)
            if w is None:
                continue
            reach = w.range + DIG_REACH
            near = any(not self.db.technos[o.type_id].is_air and self._armed(o)
                       and math.dist((u.x, u.y), (o.x, o.y)) <= reach + self._half(o)
                       for o in enemies if o.type_id in self.db.technos)
            pos = self._still.get(u.address)
            if pos is None or math.dist((u.x, u.y), pos[1:]) > STUCK_MOVE:
                self._still[u.address] = pos = (snap.frame, u.x, u.y)
            if u.address in self._dug:
                if near:
                    self._reach_at[u.address] = snap.frame
                if snap.frame - self._dug[u.address] < DIG_TIME:
                    busy.add(u.address)
                    continue
                at_home = home is not None and math.dist((u.x, u.y), home) <= home_radius
                quiet = snap.frame - self._reach_at.get(u.address, self._dug[u.address]) >= DIG_QUIET
                if at_home or not quiet:
                    busy.add(u.address)
                    continue
                if self._deploy(snap, u, "down", "quiet"):
                    self._dug.pop(u.address)
                    self._undug[u.address] = snap.frame
                busy.add(u.address)
                continue
            if snap.frame - self._undug.get(u.address, -10**9) < DIG_TIME:
                busy.add(u.address)
                continue
            idle = (home is not None and math.dist((u.x, u.y), home) <= home_radius
                    and snap.frame - pos[0] >= DIG_IDLE
                    and snap.frame - self._ordered_at.get(u.address, -10**9) >= DIG_IDLE)
            if near or idle:
                if self._deploy(snap, u, "up", "enemy" if near else "home"):
                    self._dug[u.address] = snap.frame
                    self._reach_at[u.address] = snap.frame
                    self._target.pop(u.address, None)
                    busy.add(u.address)
        return busy

    def share_sandbags(self, other: "Assault") -> None:
        """Use `other`'s record of which GIs are dug in. The sandbags belong to the GI, not to the
        controller: a GI dug in at home while the army was built ignores the assault's MOVEs until
        it is undeployed (amer_girush 1: 15 of 19 GIs stayed home), so the assault must know."""
        self._dug, self._undug, self._reach_at = other._dug, other._undug, other._reach_at

    def _deploy(self, snap: Snapshot, unit: ObjectState, way: str, why: str) -> bool:
        try:
            self.commander.deploy(unit.address)
        except BridgeError:
            return False
        self.dig_log.append((snap.frame, unit.type_id, round(unit.x), round(unit.y), way, why))
        self.orders += 1
        return True

    def _order_move(self, snap: Snapshot, unit: ObjectState, cell: tuple[int, int], why: str = "defend") -> bool:
        """MOVE through the bridge, the result (ok or the bridge's error) kept in move_log."""
        try:
            self.commander.move(unit.address, cell)
        except BridgeError as e:
            self.move_log.append((snap.frame, unit.type_id, cell[0], cell[1], str(e), why, unit.address))
            return False
        self.move_log.append((snap.frame, unit.type_id, cell[0], cell[1], "ok", why, unit.address))
        self.orders += 1
        return True

    def tick(self, snap: Snapshot) -> None:
        if self.started is None:
            self.started = snap.frame
        enemies = self.enemies(snap)
        army = self.army(snap)
        dug = self._dig_in(snap, army, enemies)
        army = [o for o in army if o.address not in dug]
        if self.attack_started is None:
            if not self._gather(snap, army, enemies):
                return
            self.attack_started = snap.frame
            self._ordered_at.clear()
        medics = self._medics()
        self._engage(snap, [o for o in army if o.address not in medics], enemies)
        self._tend(snap, [o for o in army if o.address in medics], army)

    def _medics(self) -> set:
        return {a for a, v in self.rides.items() if v in self.db.technos and self.db.technos[v].heal is not None}

    def _tend(self, snap: Snapshot, medics: list[ObjectState], army: list[ObjectState]) -> None:
        """Repair IFVs drive to the most hurt vehicle of the army within TEND_REACH (the game
        repairs it once in range), else keep to the army's middle. A MOVE every TEND_EVERY frames."""
        if not medics:
            return
        ground = [o for o in army if o.kind == "vehicle" and o.address not in {m.address for m in medics}
                  and not self.db.technos[o.type_id].is_air]
        if not ground:
            return
        med = lambda v: sorted(v)[len(v) // 2]
        middle = (med([o.x for o in ground]), med([o.y for o in ground]))
        for m in medics:
            if snap.frame - self._tended.get(m.address, -10**9) < TEND_EVERY:
                continue
            hurt = [(o.health / max(1, self.db.technos[o.type_id].strength), o) for o in ground
                    if math.dist((m.x, m.y), (o.x, o.y)) <= TEND_REACH and self.db.technos[o.type_id].strength]
            hurt = [h for h in hurt if h[0] < 0.9]
            if hurt:
                cell = min(hurt, key=lambda h: h[0])[1]
                cell = (round(cell.x), round(cell.y))
            elif math.dist((m.x, m.y), middle) > 4:
                cell = (round(middle[0]), round(middle[1]))
            else:
                continue
            if self._order_move(snap, m, cell, "tend"):
                self._tended[m.address] = snap.frame

    def _core(self, army: list[ObjectState], enemies: list[ObjectState]):
        """(base centre, distance of the slowest ground units to it, their centre), or None."""
        pts = [(o.x, o.y) for o in enemies if o.kind == "building"]
        ground = [o for o in army if not self.db.technos[o.type_id].is_air]
        if self.pace_lead <= 0 or not pts or len(ground) < 2:
            return None
        base = (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))
        # Stragglers left far behind (units still at home) are not the pace: live 2026-11-07
        # conscripts back at the base put the "slow group" 45 cells out.
        far = sorted(math.dist((o.x, o.y), base) for o in ground)[len(ground) // 2] + 20
        ground = [o for o in ground if math.dist((o.x, o.y), base) <= far]
        slow = min(self.db.technos[o.type_id].speed for o in ground)
        core = [o for o in ground if self.db.technos[o.type_id].speed <= slow + 1]
        if len(core) == len(ground):
            return None
        d = sorted(math.dist((o.x, o.y), base) for o in core)[len(core) // 2]
        return base, d, (sum(o.x for o in core) / len(core), sum(o.y for o in core) / len(core))

    def _fight_on_the_way(self, snap: Snapshot, army: list[ObjectState], enemies: list[ObjectState]) -> set:
        """While gathering, a unit with an enemy unit (not a building: no walking into the base)
        that can hurt it already in its reach shoots it instead of walking on; no chasing.
        Returns the addresses now fighting. Live 2026-12-18 (amer_prism2 game 9) three terror
        drones caught the army on its MOVE to the rally near our base and ate 3 Grizzlies, the
        IFV and the dogs, which never fired back; 6 of 13 reached the rally and died there."""
        hunters = [e for e in enemies if e.kind != "building" and self._fighter(e)]
        out: set = set()
        for unit in army:
            reach = [e for e in self._in_reach(unit, hunters) if self._dps(e, unit) > 0]
            if not reach:
                if self._target.pop(unit.address, None) is not None:
                    self._ordered_at.pop(unit.address, None)  # done fighting: walk on at once
                continue
            out.add(unit.address)
            best = max(reach, key=lambda o: (self._focus(unit, o, self._dps(unit, o)),
                                             -math.dist((unit.x, unit.y), (o.x, o.y))))
            if self._target.get(unit.address) == best.address:
                continue
            try:
                self.commander.attack(unit.address, best.address)
            except BridgeError:
                continue
            self._target[unit.address] = best.address
            self._ordered_at[unit.address] = snap.frame
            self.orders += 1
            self.order_log.append((snap.frame, unit.type_id, best.type_id, round(best.x), round(best.y)))
        return out

    def _in_reach(self, unit: ObjectState, enemies: list[ObjectState]) -> list[ObjectState]:
        """Enemies `unit` can hurt without moving (range + 1 of a weapon that hits them)."""
        return [e for e in enemies if math.dist((unit.x, unit.y), (e.x, e.y)) <= self._range(unit, e) + 1]

    def _range(self, a: ObjectState, b: ObjectState) -> float:
        """Longest range of `a`'s weapons that can hurt `b` (-1: none). A flak track's AA gun
        reaches 10 cells, its ground gun 5."""
        ta, tb = self._techno(a), self._techno(b)
        if ta is None or tb is None:
            return -1.0
        return max((w.range for w in ta.combat_weapons
                    if (w.aa if tb.is_air else w.ag) and w.damage * w.verses[tb.armor] > 0), default=-1.0)

    def _under_towers(self, unit: ObjectState, enemies: list[ObjectState]) -> bool:
        """Within range (+1) of an enemy defence building that can hurt `unit`."""
        return any(e.kind == "building"
                   and math.dist((unit.x, unit.y), (e.x, e.y)) <= self._range(e, unit) + 1 + self._half(e)
                   for e in enemies if self._range(e, unit) >= 0)

    def _engage(self, snap: Snapshot, army: list[ObjectState], enemies: list[ObjectState]) -> None:
        alive = {o.address for o in enemies}
        self._commitments(army, enemies)
        core = self._core(army, enemies)
        for unit in army:
            current = self._target.get(unit.address)
            strike = self._airstrike(unit, enemies) if self.designator(unit.type_id) else None
            if strike is not None:
                if strike.address != current:  # a new order would restart the laser
                    try:
                        self.commander.attack(unit.address, strike.address)
                    except BridgeError:
                        continue
                    self._target[unit.address] = strike.address
                    self._ordered_at[unit.address] = snap.frame
                    self.orders += 1
                    self.order_log.append((snap.frame, unit.type_id, strike.type_id, round(strike.x), round(strike.y)))
                continue
            if core is not None and not self.db.technos[unit.type_id].is_air:
                base, d, centre = core
                reach = self._in_reach(unit, enemies)
                ahead = math.dist((unit.x, unit.y), base) < d - self.pace_lead
                if ahead and reach and not self._under_towers(unit, enemies):
                    # Shoot only what is already in range, no chasing: live 2026-11-07 the flak
                    # tracks chased Harriers and Grizzlies into the Prism Towers, 6 of 7 lost
                    # before the Apocalypses arrived.
                    best = max(reach, key=lambda o: (self._focus(unit, o, self._dps(unit, o)),
                                                     -math.dist((unit.x, unit.y), (o.x, o.y))))
                    if best.address != current:
                        try:
                            self.commander.attack(unit.address, best.address)
                        except BridgeError:
                            continue
                        self._target[unit.address] = best.address
                        self._ordered_at[unit.address] = snap.frame
                        self.orders += 1
                        self.order_log.append((snap.frame, unit.type_id, best.type_id, round(best.x), round(best.y)))
                    continue
                if ahead:
                    if self._target.get(unit.address) != -1 or \
                            snap.frame - self._ordered_at.get(unit.address, -10**9) >= self.retarget_frames:
                        try:
                            self.commander.move(unit.address, (round(centre[0]), round(centre[1])))
                        except BridgeError:
                            continue
                        self._target[unit.address] = -1  # holding for the slow ones
                        self._ordered_at[unit.address] = snap.frame
                        self.orders += 1
                    continue
            best = self._choose(unit, enemies)
            if best is None:
                return
            stale = snap.frame - self._ordered_at.get(unit.address, -10**9) >= self.retarget_frames
            urgent = best.address != current and self._armed(best) and current is not None \
                and current in alive and not self._armed(next(o for o in enemies if o.address == current))
            if current in alive and not urgent and not (stale and best.address != current):
                continue
            try:
                self.commander.attack(unit.address, best.address)
            except BridgeError:
                continue  # the unit or target died between the snapshot and the order
            # Counted at once, so the next unit this step sees it (focus fire, detachments).
            old = next((o for o in enemies if o.address == current), None)
            if old is not None and old.address in self._commit:
                self._commit[old.address] -= self._dps(unit, old)
            self._commit[best.address] = self._commit.get(best.address, 0.0) + self._dps(unit, best)
            self._target[unit.address] = best.address
            self._ordered_at[unit.address] = snap.frame
            self.orders += 1
            self.order_log.append((snap.frame, unit.type_id, best.type_id, round(best.x), round(best.y)))


# C4 / capture / infiltrate / erase. The Chrono Legionnaire erases a building outright: live
# 2026-11-11 (series_v13 game 3) two of them took our construction yard (962/1000 HP) in 900
# frames while the guards shot the Grizzlies next to them, and with it went any rebuilding.
SABOTEURS = {"TANY", "GHOST", "ENGINEER", "SENGINEER", "YENGINEER", "SPY", "CLEG"}
# Capturers on foot are crushed rather than shot (_crush_saboteurs); Tanya, SEALs and the Chrono
# Legionnaire are shot: they kill or erase a tank that drives at them.
CRUSHED = {"ENGINEER", "SENGINEER", "YENGINEER", "SPY"}
CRUSH_REACH = 12.0  # cells: Defence sends a crusher at a saboteur on foot this close (_crush_saboteurs)
CRUSH_EVERY = 45    # frames between its MOVEs onto the saboteur's (moving) cell


@dataclass
class Defence(Assault):
    """While the army is still being built: AI combat units (and saboteurs) that come within
    `radius` cells of our base (the centre of our buildings) are fought by our combat units.
    Under ShortGame rules losing the buildings loses the game, and idle units only shoot back at
    what attacks them (the hard AI's first wave razed the base that way, 2026-11-01).

    Live vs hard (2026-11-02) a Nighthawk drew the whole army 11 cells away while it dropped
    Tanya next to the construction yard, whose C4 took the yard and the refinery in 40 frames.
    So: a unit only goes after threats it can hurt (no chasing aircraft it cannot shoot);
    saboteurs and threats close to our buildings come first; the `yard_guard` units nearest the
    construction yard stay within `guard_radius` of it; and with nothing to fight, units that
    wandered more than `return_distance` from home walk back."""
    radius: float = 25.0
    yard_guard: int = 4
    guard_radius: float = 6.0
    return_distance: float = 12.0
    # Only this much of our value per threat value answers a raid, nearest first (at least
    # respond_min units); the rest stay home. Live series_v20 game 3 a lone raider called the whole
    # army out and back 20+ times while it was being built.
    respond_value: float = 3.0
    respond_min: int = 2
    _guards: set = field(default_factory=set)
    _buildings: list = field(default_factory=list)
    _crush_at: dict = field(default_factory=dict)  # unit address -> frame of its last crush MOVE

    def _home(self, snap: Snapshot) -> tuple[float, float] | None:
        ours = [(o.x, o.y) for o in snap.objects
                if o.owner == snap.player_index and o.on_map and o.health > 0 and o.kind == "building"]
        if not ours:
            return None
        return sum(p[0] for p in ours) / len(ours), sum(p[1] for p in ours) / len(ours)

    def _yard(self, snap: Snapshot) -> ObjectState | None:
        return next((o for o in snap.objects if o.owner == snap.player_index and o.on_map and o.health > 0
                     and o.type_id in CONSTRUCTION_YARDS), None)

    def threats(self, snap: Snapshot) -> list[ObjectState]:
        home = self._home(snap)
        if home is None:
            return []
        return [o for o in self.enemies(snap) if o.kind != "building"
                and (self._fighter(o) or o.type_id in SABOTEURS) and math.dist((o.x, o.y), home) <= self.radius]

    def _choose(self, unit: ObjectState, threats: list[ObjectState]) -> ObjectState | None:
        ours = self._buildings
        hurt = [(o, self._dps(unit, o)) for o in threats]
        hurt = [(o, dps) for o, dps in hurt if dps > 0]
        if not hurt:
            return None  # e.g. a tank under a Nighthawk: stay put instead of chasing it
        near = lambda o: min((math.dist((o.x, o.y), b) for b in ours), default=0.0)
        score = lambda p: (self._focus(unit, p[0], p[1]) / (1 + near(p[0]) / 5)
                           * (10 if p[0].type_id in SABOTEURS else 1))
        return max(hurt, key=lambda p: (score(p), -math.dist((unit.x, unit.y), (p[0].x, p[0].y))))[0]

    def _responders(self, units: list[ObjectState], threats: list[ObjectState]) -> set:
        """Addresses of the units that answer these threats: those already on one, then the
        nearest that can hurt one, until respond_value times the threats' value (saboteurs x3)."""
        cost = lambda o: self.db.technos[o.type_id].cost or 0
        need = self.respond_value * sum(cost(t) * (3 if t.type_id in SABOTEURS else 1) for t in threats)
        alive = {t.address for t in threats}
        gap = lambda o: min(math.dist((o.x, o.y), (t.x, t.y)) for t in threats)
        able = [o for o in units if any(self._dps(o, t) > 0 for t in threats)]
        able.sort(key=lambda o: (self._target.get(o.address) not in alive, gap(o)))
        sent, value = set(), 0.0
        for o in able:
            if value >= need and len(sent) >= self.respond_min:
                break
            sent.add(o.address)
            value += cost(o)
        return sent

    def _move(self, snap: Snapshot, unit: ObjectState, cell: tuple[float, float]) -> None:
        if snap.frame - self._ordered_at.get(unit.address, -10**9) < 300:
            return
        if not self._order_move(snap, unit, (round(cell[0]), round(cell[1]))):
            return
        self._target.pop(unit.address, None)
        self._ordered_at[unit.address] = snap.frame

    def tick(self, snap: Snapshot) -> None:
        home = self._home(snap)
        if home is None:
            return
        self._buildings = [(o.x, o.y) for o in snap.objects if o.owner == snap.player_index and o.on_map
                           and o.health > 0 and o.kind == "building"]
        army = self.army(snap)
        threats = self.threats(snap)
        dug = self._dig_in(snap, army, threats, home, self.return_distance) | self._medics()
        army = [o for o in army if o.address not in dug]
        yard = self._yard(snap)
        guards: list[ObjectState] = []
        if yard is not None and self.yard_guard > 0:
            ground = [o for o in army if not self.db.technos[o.type_id].is_air]
            alive = {o.address for o in ground}
            self._guards &= alive
            for o in sorted(ground, key=lambda o: math.dist((o.x, o.y), (yard.x, yard.y))):
                if len(self._guards) >= self.yard_guard:
                    break
                self._guards.add(o.address)
            guards = [o for o in ground if o.address in self._guards]
            at_yard = [t for t in threats if math.dist((t.x, t.y), (yard.x, yard.y)) <= self.guard_radius + 4]
            self._engage(snap, guards, at_yard)
            for g in guards:
                if g.address not in self._target and math.dist((g.x, g.y), (yard.x, yard.y)) > self.guard_radius:
                    self._move(snap, g, (yard.x, yard.y))
        rest = [o for o in army if o.address not in self._guards] if guards else army
        crushing: set = set()
        if threats:
            sent = self._responders(rest, threats)
            for o in rest:
                if o.address not in sent:
                    self._target.pop(o.address, None)  # not needed: back home
            crushing = self._crush_saboteurs(snap, [o for o in rest if o.address in sent], threats)
            self._engage(snap, [o for o in rest if o.address in sent and o.address not in crushing], threats)
        for o in rest:
            # Not the crushers: live 2026-12-18 (amer_mirage game 15) this sent them home on the same
            # tick as their MOVE onto the engineers, who took the war factory 2 cells from them.
            if o.address in crushing:
                continue
            if (o.address not in self._target or not threats) and math.dist((o.x, o.y), home) > self.return_distance:
                self._move(snap, o, home)

    def _crush_saboteurs(self, snap: Snapshot, army: list[ObjectState], threats: list[ObjectState]) -> set:
        """Crushers drive over saboteurs on foot within CRUSH_REACH cells instead of shooting them
        (a MOVE onto their cell, renewed every CRUSH_EVERY frames as they walk). Live 2026-12-18
        (amer_mirage game 2) five Soviet engineers walked 2 cells past four Grizzlies, whose 105mm
        does a quarter of its damage to infantry, and took the Battle Lab: no Prism tank for 6000
        frames. Returns the addresses sent to crush."""
        feet = [t for t in threats if t.type_id in CRUSHED]
        out: set = set()
        if not feet:
            return out
        taken: set = set()
        for unit in army:
            t = self.db.technos.get(unit.type_id)
            if t is None or not t.crusher or t.kind != "vehicle":
                continue
            free = [f for f in feet if f.address not in taken] or feet
            prey = min(free, key=lambda f: math.dist((unit.x, unit.y), (f.x, f.y)))
            if math.dist((unit.x, unit.y), (prey.x, prey.y)) > CRUSH_REACH:
                continue
            taken.add(prey.address)
            out.add(unit.address)
            if snap.frame - self._crush_at.get(unit.address, -10**9) >= CRUSH_EVERY:
                if self._order_move(snap, unit, (round(prey.x), round(prey.y)), "crush"):
                    self._crush_at[unit.address] = snap.frame
                    self._target.pop(unit.address, None)
        return out

    def _engage(self, snap: Snapshot, army: list[ObjectState], enemies: list[ObjectState]) -> None:
        """Like Assault._engage, but a unit with nothing it can hurt drops its target."""
        alive = {o.address for o in enemies}
        self._commitments(army, enemies)
        for unit in army:
            best = self._choose(unit, enemies)
            current = self._target.get(unit.address)
            if best is None:
                if current is not None and current not in alive:
                    self._target.pop(unit.address, None)
                continue
            if current == best.address:
                continue
            stale = snap.frame - self._ordered_at.get(unit.address, -10**9) >= self.retarget_frames
            if current in alive and not stale:
                cur = next(o for o in enemies if o.address == current)
                if not (best.type_id in SABOTEURS and cur.type_id not in SABOTEURS):
                    continue
            try:
                self.commander.attack(unit.address, best.address)
            except BridgeError:
                continue
            self._target[unit.address] = best.address
            self._ordered_at[unit.address] = snap.frame
            self.orders += 1
