"""Positional tactical simulator: one real moment of a game, played forward a few seconds.

Phase 3 of thesis/期末_靈活AI模型規劃.md. combat.Battle fights two armies lined up on an empty
field; here every object starts where it really is (a live Snapshot or a logged one) with the health
it really has, our units take orders (attack this / go there) and the AI's units and defences act on
their own. That is what a tactics model needs: try another decision from the same moment and see what
it costs. The weapon tables (damage, rate of fire, range, armour, splash, Prism Tower chains, deploy
to fire) are combat.Battle's.

Calibrated against the live logs by tools/calibrate_tactics.py:
  replay mode   positions forced from the log every step, the sim only decides who shoots whom
                and for how much: checks targeting and damage
  free mode     our units walk to where the log has them at the end, the AI on its own: checks
                movement and the AI's behaviour too

Lightning Storm (the Allied AI's Weather Controller) as an event: `Storm(x, y, start, end)`, bolts as
[General] Lightning* and IonWH say, expected damage per step. The logs do not record superweapons:
`find_storms` infers them from damage to our objects with no AI weapon in reach (2026-11-13: the ten
replay windows the sim missed most, $7-17k lost against $0-3k simulated, were mostly storms on our base).

Not modelled (yet): terrain and pathfinding (units walk straight), collisions, veterancy,
production and repair during the window, where an aircraft rearms (it just can't fire for
Calibration.aircraft_reload_frames), who is inside a garrison, a chronoed unit being frozen,
the Chronosphere in free mode. Garrisons, C4 and chrono erasing: see tactical_db.
"""
from __future__ import annotations

import copy
from collections import Counter
from dataclasses import dataclass, field, replace

import numpy as np

from . import ai_move
from .combat import Battle
from .gamedata import GameData, Techno
from .rules import ARMOR_TYPES
from .memory import ObjectState
from .params import Calibration


@dataclass
class TacticsParams:
    """Fitted by tools/calibrate_tactics.py."""
    ai_damage: float = 1.0      # AI damage multiplier (combat.Battle b_damage)
    our_damage: float = 1.0
    acquire: float = 3.0        # cells beyond weapon range a unit notices and goes for an enemy
    ai_chase: float = 8.0       # AI units go for our units this far beyond their range (guard area)
    dt: int = 21                # frames per step (one logged snapshot)
    storm: float = 1.0          # Lightning Storm damage multiplier
    garrison: float = 0.5       # how full the AI keeps a garrisoned building (the log can't see inside)
    ai_repair: float = 0.0      # share of the AI's damaged buildings under repair ([General] RepairStep/Rate);
                                # off: 0.5 and 1.0 made held-out AI losses worse (R² 0.70 -> 0.66 -> 0.60, 2026-11-13)


@dataclass
class Storm:
    """A Lightning Storm centred on (x, y), bolts from `start` to `end` (frames from the sim's start)."""
    x: float
    y: float
    start: float
    end: float


STORM_SLACK = 3.0      # cells beyond an AI weapon's range that still count as "it could have been that"
STORM_MIN_HP = 200     # unexplained hp lost in one step that starts a storm
STORM_OVERRUN = 63     # frames past LightningStormDuration still part of the same storm (log steps)
GARRISON_RANGE = 8.0   # infantry in a garrisoned building (off the map) outrange their own weapon (OccupyWeaponRange)
FRAMES_PER_MINUTE = 900  # superweapon RechargeTime is in game minutes


def find_storms(db: GameData, snaps: list, me: int, ai: int) -> list[tuple[float, float, int, int]]:
    """Lightning Storms in a logged game: (x, y, first frame, last frame) in game frames.

    A storm is damage to our objects with no AI weapon within its range + STORM_SLACK, while the AI
    owns a Weather Controller; centre = the hp-weighted mean of where it landed. A garrisoned
    building counts as a weapon (its infantry are off the map). A storm lasts LightningStormDuration
    (+ STORM_OVERRUN) and the next comes at least 90% of the recharge time later: series_v7/v10/v11/v12
    had their storms 9020-9073 frames apart (RechargeTime=10 minutes). Without these, garrison fire
    near our army was read as storms lasting 460 frames."""
    g = db.rules
    last = g.get_float("General", "LightningStormDuration", 180.0) + STORM_OVERRUN
    recharge = 0.9 * FRAMES_PER_MINUTE * g.get_float("LightningStormSpecial", "RechargeTime", 10.0)
    reach: dict[str, float] = {}
    out: list[list[float]] = []
    for a, b in zip(snaps, snaps[1:]):
        if not any(o.owner == ai and o.health > 0 and o.type_id == "GAWEAT" for o in a.objects):
            continue
        shooters = []
        for o in a.objects:
            if o.owner != ai or o.health <= 0 or not o.on_map:
                continue
            t = db.technos.get(o.type_id)
            if t and t.combat_weapons:
                r = reach.setdefault(o.type_id, max(w.range for w in t.combat_weapons))
                shooters.append((o.x, o.y, r))
            elif t and t.occupants:  # a civilian building the AI owns is garrisoned
                shooters.append((o.x, o.y, GARRISON_RANGE))
        sh = np.array(shooters, float).reshape(-1, 3)
        now = {o.address: o.health for o in b.objects}
        hp = x = y = 0.0
        for o in a.objects:
            if o.owner != me or o.health <= 0 or not o.on_map:
                continue
            lost = o.health - now.get(o.address, 0)
            if lost <= 0 or (len(sh) and (np.hypot(sh[:, 0] - o.x, sh[:, 1] - o.y) <= sh[:, 2] + STORM_SLACK).any()):
                continue
            hp, x, y = hp + lost, x + lost * o.x, y + lost * o.y
        if hp <= 0:
            continue
        if out and b.frame - out[-1][2] <= last:
            e = out[-1]
            e[0] += x
            e[1] += y
            e[4] += hp
            e[3] = b.frame
        elif hp >= STORM_MIN_HP and (not out or a.frame - out[-1][2] >= recharge):
            out.append([x, y, a.frame, b.frame, hp])
    return [(e[0] / e[4], e[1] / e[4], int(e[2]), int(e[3])) for e in out]


BUILDING_ARMORS = ("wood", "steel", "concrete")
SAPPER_CARRIERS = ("TANY", "GHOST")      # C4 on buildings
TEMPORAL_CARRIERS = ("CLEG",)            # Chrono Legionnaire


def tactical_db(db: GameData, objects: list, ai: int, garrison: float) -> tuple[GameData, dict[int, str]]:
    """combat.Battle's game data with the weapons it can't model stood in for, for this sim only
    (the build search keeps its own): (patched copy, object address -> type id to use).

    - Garrisoned building (a civilian building the AI owns): its infantry fire UCPara (the GI's
      OccupyWeapon) x OccupyDamageMultiplier, `garrison` x MaxNumberOccupants of them.
    - Tanya / Navy SEAL C4 (Sapper, SabotageCursor): Damage on buildings too (on vehicles it is
      already in the base data, gamedata._approximate).
    - Chrono Legionnaire (Temporal): erasing as Damage every frame, the target's Strength in all.
    2026-11-13: in the replay windows that still under-estimated our losses after the storms, these
    stood next to what we lost."""
    rules = db.rules
    extra: dict[str, Techno] = {}
    ids: dict[int, str] = {}
    para = db.weapon("UCPara")
    for o in objects:
        t = db.technos.get(o.type_id)
        if t is None:
            continue
        if o.owner == ai and t.kind == "building" and t.occupants and not t.combat_weapons and para and garrison > 0:
            gid = f"{o.type_id}#garrison"
            if gid not in extra:
                mult = rules.get_float("CombatDamage", "OccupyDamageMultiplier", 1.0) * garrison * t.occupants
                extra[gid] = replace(t, id=gid, weapons=[replace(para, damage=para.damage * mult)])
            ids[o.address] = gid
    for tid in SAPPER_CARRIERS + TEMPORAL_CARRIERS:
        t = db.technos.get(tid)
        if t is None:
            continue
        ws = []
        for w in t.weapons:
            if w.unsupported == "SabotageCursor" or w.approx == "C4 on vehicles":
                # Buildings here; vehicles from the warhead as in the base data (gamedata).
                own = w.verses if w.unsupported is None else np.zeros(len(ARMOR_TYPES))
                verses = np.maximum(own, [1.0 if a in BUILDING_ARMORS else 0.0 for a in ARMOR_TYPES])
                w = replace(w, verses=verses, unsupported=None, approx="C4")
            elif w.unsupported == "Temporal":
                w = replace(w, rof=1, unsupported=None, approx="temporal")
            ws.append(w)
        extra[tid] = replace(t, weapons=ws)
    out = copy.copy(db)
    out.technos = {**db.technos, **extra}
    return out, ids


@dataclass
class Skirmish:
    db: GameData
    objects: list[ObjectState]
    me: int
    ai: int
    params: TacticsParams = field(default_factory=TacticsParams)
    cal: Calibration | None = None
    # address -> frame (from the start) an object joins: produced, dropped or chronoed in later.
    # Until then it is not on the field (replay of a log; the live controller leaves it empty).
    appear: dict[int, int] = field(default_factory=dict)
    storms: list[Storm] = field(default_factory=list)
    # Learned AI movement (ai_move.AIMover): every ai_move.HORIZON frames each mobile AI unit heads
    # where the model says it goes; None: AI units only chase what comes near (the old behaviour).
    mover: object | None = None
    # address -> (dx, dy) an object moved over the last ai_move.HORIZON frames (the model's input)
    velocity: dict[int, tuple[float, float]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        keep = [o for o in self.objects if o.on_map and o.health > 0 and o.owner in (self.me, self.ai)
                and o.type_id in self.db.technos and self.db.technos[o.type_id].strength]
        tdb, ids = tactical_db(self.db, keep, self.ai, self.params.garrison)
        tid = lambda o: ids.get(o.address, o.type_id)
        mine = [o for o in keep if o.owner == self.me]
        theirs = [o for o in keep if o.owner == self.ai]
        # Battle expands {type: n} in insertion order: group by type so index i is objs[i].
        ta, tb = dict.fromkeys(tid(o) for o in mine), dict.fromkeys(tid(o) for o in theirs)
        self.objs = [o for t in ta for o in mine if tid(o) == t] + [o for t in tb for o in theirs if tid(o) == t]
        ca, cb = Counter(tid(o) for o in mine), Counter(tid(o) for o in theirs)
        self.battle = Battle(tdb, {t: ca[t] for t in ta}, {t: cb[t] for t in tb}, cal=self.cal)
        b = self.battle
        n = len(self.objs)
        self.n = n
        self.index = {o.address: i for i, o in enumerate(self.objs)}
        self.side = b.side.copy()
        self.pos = np.array([[o.x, o.y] for o in self.objs], float).reshape(n, 2)
        self.hp = np.minimum(np.array([o.health for o in self.objs], float), b.max_hp)
        self.hp0 = self.hp.copy()
        self.join = np.array([self.appear.get(o.address, 0) for o in self.objs], float)
        self.alive = (self.hp > 0) & (self.join <= 0)
        self.cool = np.zeros(n)
        self.deployed = np.zeros(n, bool)
        # Aircraft ammo (as Battle.run): a Harrier fires its one missile, flies home and rearms.
        # 2026-11-13: without it Harriers fired every ROF (10 frames) and the replay windows the sim
        # over-estimated most (our loss $9-14k against $0.2-2k real) were mostly Harriers.
        self.ammo = b.ammo_max.astype(float).copy()
        self.away = np.zeros(n)
        techs = [self.db.technos.get(o.type_id) for o in self.objs]
        self.ai_mobile = np.array([self.side[i] == 1 and ai_move.moves(t) for i, t in enumerate(techs)], bool)
        self._static = np.array([ai_move.static_of(t) if self.ai_mobile[i] else [0.0] * 4
                                 for i, t in enumerate(techs)], float).reshape(n, 4)
        vel = np.array([self.velocity.get(o.address, (0.0, 0.0)) for o in self.objs], float).reshape(n, 2)
        self._before = self.pos - vel          # where each object was ai_move.HORIZON frames ago
        self.ai_goal = np.full((n, 2), np.nan)
        self._decide_at = 0
        self.orders: dict[int, tuple] = {}   # index -> ("attack", j) | ("move", (x, y))
        self.frame = 0
        g = self.db.rules
        self._bolt = g.get_float("General", "LightningDamage", 250.0)
        self._hit_every = g.get_float("General", "LightningHitDelay", 10.0)
        self._scatter_every = g.get_float("General", "LightningScatterDelay", 5.0)
        half = g.get_float("General", "LightningCellSpread", 10.0) / 2
        self._ion = self.db._verses("IonWH")[b.armor]
        self._ion_spread = g.get_float("IonWH", "CellSpread", 2.0)
        self._ion_pam = g.get_float("IonWH", "PercentAtMax", 0.5)
        u = np.linspace(-half, half, 21)
        self._scatter = np.stack(np.meshgrid(u, u), -1).reshape(-1, 2)  # where a random bolt lands
        self._size = np.where(b.building, 1.0, 0.0)  # buildings span cells: closer than their x, y
        # The hard AI repairs every damaged building: RepairStep hp every RepairRate minutes.
        # 2026-11-13: the sim had the AI's refineries, labs and power plants lose 1.6-9x what they did.
        self._repair = g.get_float("General", "RepairStep", 8.0) / (g.get_float("General", "RepairRate", 0.016) * 900)

    def _falloff(self, d: np.ndarray) -> np.ndarray:
        d = np.maximum(d - self._size[..., None] if d.ndim > 1 else d - self._size, 0)
        return np.where(d <= self._ion_spread, 1 - (1 - self._ion_pam) * d / self._ion_spread, 0.0)

    def _storm_damage(self, dt: float) -> np.ndarray:
        """Expected Lightning Storm damage to each object in the next dt frames."""
        out = np.zeros(self.n)
        ground = self.alive & ~(self.battle.air & ~(self.battle.lands & self.deployed))
        for st in self.storms:
            o = min(self.frame + dt, st.end) - max(self.frame, st.start)
            if o <= 0:
                continue
            c = np.array([st.x, st.y])
            direct = self._falloff(np.hypot(*(self.pos - c).T)) * o / self._hit_every
            pts = c + self._scatter
            dd = np.hypot(self.pos[:, None, 0] - pts[None, :, 0], self.pos[:, None, 1] - pts[None, :, 1])
            scatter = self._falloff(dd).mean(axis=1) * o / self._scatter_every
            out += (direct + scatter) * self._bolt * self._ion * ground
        return out * self.params.storm

    # ------------------------------------------------------------------ orders
    def attack(self, unit: int, target: int) -> None:
        """Our unit `unit` (address) attacks `target` (address)."""
        i, j = self.index.get(unit), self.index.get(target)
        if i is not None and j is not None and self.side[i] == 0:
            self.orders[i] = ("attack", j)

    def move(self, unit: int, cell: tuple[float, float]) -> None:
        """Go there, shooting whatever comes in range on the way, never stopping for it."""
        i = self.index.get(unit)
        if i is not None and self.side[i] == 0:
            self.orders[i] = ("move", (float(cell[0]), float(cell[1])))

    def focus(self, unit: int, targets: list[int]) -> None:
        """Go for the nearest of `targets` (addresses) it can hurt: sequence() with one group."""
        self.sequence(unit, [targets])

    def sequence(self, unit: int, groups: list[list[int]]) -> None:
        """Groups of targets (addresses) in order: the nearest it can hurt of the first group with any
        left, chasing it; when none is left, fight on its own. First, though, it shoots back at an
        enemy in its own range that can hurt it (a Chrono Legionnaire erasing it, a garrisoned
        building): live series_v17 game 1 (2026-11-14) units sent at a group drove past both.
        The attack order of tactic_planner.py; the live side is live_tactics.PlannedAssault."""
        i = self.index.get(unit)
        gs = [np.array([self.index[t] for t in g if t in self.index], int) for g in groups]
        gs = [g for g in gs if len(g)]
        if i is not None and self.side[i] == 0 and gs:
            self.orders[i] = ("seq", gs)

    def attack_move(self, unit: int, cell: tuple[float, float]) -> None:
        """Go there, but stop for (and chase) any enemy noticed on the way."""
        i = self.index.get(unit)
        if i is not None and self.side[i] == 0:
            self.orders[i] = ("amove", (float(cell[0]), float(cell[1])))

    def clone(self) -> "Skirmish":
        """An independent copy to try a decision on (shares the weapon tables and the mover)."""
        c = copy.copy(self)
        for k, v in self.__dict__.items():
            if isinstance(v, np.ndarray):
                setattr(c, k, v.copy())
        c.orders = dict(self.orders)
        return c

    # ------------------------------------------------------------------ results
    def value_lost(self) -> tuple[float, float]:
        """(our, AI) cost destroyed since the start, health weighted."""
        b = self.battle
        gone = np.where(self.alive | (self.join > 0), self.hp, 0.0)  # not joined yet: nothing lost
        lost = b.cost * (self.hp0 - np.clip(gone, 0, None)) / np.maximum(b.max_hp, 1)
        lost = np.clip(lost, 0, None)
        return float(lost[self.side == 0].sum()), float(lost[self.side == 1].sum())

    # ------------------------------------------------------------------ one step
    def step(self, forced: dict[int, tuple[float, float]] | None = None) -> None:
        """Advance params.dt frames. `forced`: index -> position taken from a log (replay mode);
        those units do not move on their own."""
        b, p = self.battle, self.params
        n, dt = self.n, p.dt
        if n == 0:
            return
        joining = (self.join > 0) & (self.join <= self.frame + dt) & (self.hp > 0)
        if joining.any():
            self.alive |= joining
            self.join[joining] = 0
        if forced:
            for i, xy in forced.items():
                self.pos[i] = xy
        present = self.alive
        if self.mover is not None and self.frame >= self._decide_at:
            self._ai_decide(present, forced)
        diff = self.pos[:, None, :] - self.pos[None, :, :]
        dist = np.sqrt((diff ** 2).sum(axis=2))

        if b.deployer.any():  # deploy when an enemy is in deploy-weapon range (as Battle.run)
            air_now = b.air & ~(b.lands & self.deployed)
            dep_eff = np.where(air_now[None, :], b.eff_vs_air[:, :, 1], b.eff_vs_ground[:, :, 1])
            reach = (dep_eff > 0) & present[None, :] & (dist <= b.rng[:, 1:2])
            want = b.deployer & present & reach.any(axis=1)
            want &= ~np.array([self.orders.get(i, ("",))[0] == "move" for i in range(n)])
            self.deployed = want
        best_slot, best_eff, air_now = b._tables(self.deployed)
        armed = present & ~((b.ammo_max > 0) & (self.ammo <= 0))
        valid = (best_eff > 0) & armed[:, None] & present[None, :]
        if b.bomber.any():  # Kirovs only bomb buildings while any stand
            for side in (0, 1):
                standing = b.building & present & (self.side != side)
                if standing.any():
                    valid[np.ix_(b.bomber & (self.side == side), ~standing)] = False
        ar = np.arange(n)
        slot_rng = b.rng[ar[:, None], best_slot]                     # (n, n) range of the slot used
        masked = np.where(valid, dist, np.inf)
        # Who notices whom: weapon range + acquire, AI units chase further, buildings never move.
        reach = slot_rng + np.where(b.building, 0.0, np.where(self.side == 1, p.ai_chase, p.acquire))[:, None]
        noticed = np.where(masked <= reach, masked, np.inf)
        tgt = noticed.argmin(axis=1)
        has = np.isfinite(noticed[ar, tgt])
        go_to = np.full((n, 2), np.nan)
        for i, (kind, arg) in self.orders.items():
            if not present[i]:
                continue
            if kind == "attack" and present[arg] and valid[i, arg]:
                tgt[i], has[i] = arg, True
            elif kind == "seq":
                back = valid[:, i] & (masked[i] <= slot_rng[i])   # in its range and can hurt it
                if back.any():
                    j = int(np.where(back, masked[i], np.inf).argmin())
                    tgt[i], has[i] = j, True
                    continue
                for g in arg:
                    m = masked[i, g]
                    if np.isfinite(m.min()):
                        tgt[i], has[i] = g[int(m.argmin())], True
                        break
            elif kind == "amove":
                if not has[i]:   # nothing noticed: keep walking; else fight it as if unordered
                    go_to[i] = arg
            elif kind == "move":
                go_to[i] = arg
                # on the move: shoot whatever is in range, never stop for it
                in_r = np.where(masked[i] <= slot_rng[i], masked[i], np.inf)
                j = int(in_r.argmin())
                tgt[i], has[i] = j, bool(np.isfinite(in_r[j]))
        if self.mover is not None:  # the AI heads for the model's goal, shooting what is in range
            for i in np.nonzero(self.ai_mobile & present & ~np.isnan(self.ai_goal[:, 0]))[0]:
                go_to[i] = self.ai_goal[i]
                in_r = np.where(masked[i] <= slot_rng[i], masked[i], np.inf)
                j = int(in_r.argmin())
                tgt[i], has[i] = j, bool(np.isfinite(in_r[j]))
        tdist = dist[ar, tgt]
        slot = best_slot[ar, tgt]
        rng = b.rng[ar, slot]
        in_range = has & (tdist <= rng) & (tdist >= b.minr[ar, slot])
        fire = in_range & (self.cool <= 0)

        mobile = ~self.deployed & (b.speed > 0) & ~b.building
        if forced:
            mobile &= ~np.isin(ar, list(forced))
        moving = mobile & ~np.isnan(go_to[:, 0])
        if moving.any():
            mi = np.nonzero(moving)[0]
            vec = go_to[mi] - self.pos[mi]
            d = np.sqrt((vec ** 2).sum(axis=1))
            step = np.minimum(b.speed[mi] * dt, d)
            self.pos[mi] += vec / np.maximum(d, 1e-9)[:, None] * step[:, None]
        chase = mobile & ~moving & has & ~in_range
        if chase.any():
            ci = np.nonzero(chase)[0]
            vec = self.pos[tgt[ci]] - self.pos[ci]
            d = tdist[ci]
            step = np.minimum(b.speed[ci] * dt, np.maximum(d - rng[ci] * 0.95, 0))
            self.pos[ci] += vec / np.maximum(d, 1e-9)[:, None] * step[:, None]

        if fire.any():  # damage with splash, as Battle.run
            fi = np.nonzero(fire)[0]
            fs, ft = slot[fi], tgt[fi]
            shots = np.maximum(1.0, dt / b.rof[fi, fs])
            limited = b.ammo_max[fi] > 0
            shots = np.where(limited, np.minimum(shots, self.ammo[fi]), shots)
            spread = b.spread[fi, fs]
            d2 = dist[ft]
            same = (self.side[None, :] == self.side[ft][:, None]) & (air_now[None, :] == air_now[ft][:, None]) \
                & present[None, :]
            hit = same & ((d2 <= spread[:, None]) | (ar[None, :] == ft[:, None]))
            falloff = 1 - (1 - b.pam[fi, fs])[:, None] * d2 / np.maximum(spread, 1e-9)[:, None]
            falloff = np.where(ar[None, :] == ft[:, None], 1.0, falloff)
            per = b.dmg[fi, fs][:, None] * b.verses[fi, fs][:, b.armor]
            per = per * np.where(self.side[fi] == 1, p.ai_damage, p.our_damage)[:, None]
            self.hp -= (per * falloff * hit * shots[:, None]).sum(axis=0)
            self.cool[fi] = b.rof[fi, fs]
            self.alive[fi[b.suicide[fi, fs]]] = False
            lf = fi[limited]
            self.ammo[lf] -= shots[limited]
            out = lf[self.ammo[lf] <= 0]
            self.away[out] = b.cal.aircraft_reload_frames
        if self.storms:
            self.hp -= self._storm_damage(dt)
        if p.ai_repair > 0:
            fix = self.alive & b.building & (self.side == 1) & (self.hp < b.max_hp)
            self.hp[fix] = np.minimum(self.hp[fix] + p.ai_repair * self._repair * dt, b.max_hp[fix])
        self.alive &= self.hp > 0
        back = (self.away > 0) & (self.away - dt <= 0)
        self.ammo[back] = b.ammo_max[back]
        self.away -= dt
        self.cool -= dt
        self.frame += dt

    def _ai_decide(self, present: np.ndarray, forced: dict | None) -> None:
        """Ask the movement model where each mobile AI unit goes in the next HORIZON frames."""
        b = self.battle
        who = self.ai_mobile & present
        if forced:
            who &= ~np.isin(np.arange(self.n), list(forced))
        idx = np.nonzero(who)[0]
        ours = present & (self.side == 0)
        x = ai_move.features(self.pos[idx], self.pos[idx] - self._before[idx], self._static[idx],
                             self.hp[idx] / np.maximum(b.max_hp[idx], 1), self.pos[ours], b.building[ours],
                             self.pos[present & b.building & (self.side == 1)])
        self.ai_goal[:] = np.nan
        self.ai_goal[idx] = self.pos[idx] + self.mover.predict(x)
        self._before = self.pos.copy()
        self._decide_at = self.frame + ai_move.HORIZON

    def run(self, frames: int) -> tuple[float, float]:
        while self.frame < frames:
            self.step()
        return self.value_lost()
