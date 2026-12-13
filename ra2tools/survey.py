"""Map survey at the start of a live game: the whole map is revealed in our skirmishes, so read
where both bases and every tech building are before planning captures.

Live vs hard 2026-11-14 (series_v19): the tech airport sat 39 cells from our base and 45 from the
AI's, yet the engineers went derricks-first, the second one walking 54 cells to the far derrick,
and the AI took the airport (frame 7995 in game 3, 15977 in game 2). Its paratroopers then went to
the AI and the assault detoured to raze it. The survey ranks capture sites by distance from our
base only, whatever their kind, and lists the ones the AI is closer to.

The Steward takes a survey again every SURVEY_EVERY frames while the army is built (user,
2026-11-14: "建軍的過程當中也要隨時去偵查"): what the AI base holds (defences, superweapons,
factories, army value), who owns each tech site, and `strategy` turns it at once into a plan:
how many engineers for which sites, and the focus-fire spot (Assault._siege_point) the planned
army would take against the base as it stands.
"""
from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass, field

from .gamedata import GameData
from .memory import Snapshot

AIRPORTS = {"CAAIRP"}


@dataclass
class Site:
    type_id: str
    address: int
    x: float
    y: float
    owner: int
    d_us: float
    d_ai: float | None   # to the nearest AI base; None if no AI building is seen yet

    @property
    def ours_first(self) -> bool:
        return self.d_ai is None or self.d_us <= self.d_ai


SURVEY_EVERY = 600   # frames between surveys while the army is built
MAX_ENGINEERS = 3


@dataclass
class Survey:
    frame: int
    home: tuple[float, float]
    ai_homes: dict = field(default_factory=dict)   # house index -> (x, y)
    sites: list = field(default_factory=list)      # Site, nearest our base first
    ai_base: Counter = field(default_factory=Counter)  # defence / superweapon / factory / building counts
    ai_army: float = 0.0                           # cost of the AI's armed units
    superweapons: list = field(default_factory=list)   # type ids
    held: int = 0                                  # capture sites already ours

    def changes(self, before: "Survey | None") -> list[str]:
        """What is new since `before`, one line each (empty for the first survey)."""
        if before is None:
            return []
        out = []
        was = {s.address: s.owner for s in before.sites}
        for s in self.sites:
            if s.address in was and was[s.address] != s.owner:
                out.append(f"{s.type_id} ({s.x:.0f}, {s.y:.0f}) 換手：{was[s.address]} → {s.owner}")
        for t in sorted(set(self.superweapons) - set(before.superweapons)):
            out.append(f"AI 蓋了超級武器 {t}")
        for k in ("defence", "factory"):
            if self.ai_base[k] != before.ai_base[k]:
                out.append(f"AI {('防禦', '工廠')[k == 'factory']} {before.ai_base[k]} → {self.ai_base[k]}")
        return out

    def lines(self) -> list[str]:
        out = [f"地圖偵察（第 {self.frame} 幀）：我方基地 ({self.home[0]:.0f}, {self.home[1]:.0f})"
               + "".join(f"，AI {h} 基地 ({x:.0f}, {y:.0f})" for h, (x, y) in self.ai_homes.items())]
        out.append(f"  AI 基地：建築 {self.ai_base['building']}、防禦 {self.ai_base['defence']}、工廠 "
                   f"{self.ai_base['factory']}、超級武器 {self.superweapons or '無'}，部隊 ${self.ai_army:,.0f}")
        for s in self.sites:
            ai = f"{s.d_ai:.0f}" if s.d_ai is not None else "?"
            out.append(f"  {s.type_id} ({s.x:.0f}, {s.y:.0f})  離我方 {s.d_us:.0f} 格、離 AI {ai} 格"
                       + ("" if s.ours_first else "（AI 比較近）"))
        return out

    def as_log(self) -> dict:
        return {"frame": self.frame, "home": self.home, "ai_homes": self.ai_homes,
                "sites": [(s.type_id, s.x, s.y, s.owner, round(s.d_us, 1), s.d_ai and round(s.d_ai, 1)) for s in self.sites],
                "ai_base": dict(self.ai_base), "ai_army": self.ai_army, "superweapons": self.superweapons}


def _centre(points):
    return (sum(x for x, _ in points) / len(points), sum(y for _, y in points) / len(points)) if points else None


def capture_value(db: GameData, type_id: str) -> bool:
    t = db.technos.get(type_id)
    return bool(t and t.capturable and (t.cash_amount or type_id in AIRPORTS))


def survey(db: GameData, snap: Snapshot) -> Survey | None:
    me = snap.player_index
    neutral = {h.index for h in snap.houses if h.country in ("Neutral", "Special")}
    alive = [o for o in snap.objects if o.on_map and o.health > 0]
    home = _centre([(o.x, o.y) for o in alive if o.owner == me and o.kind == "building"]) \
        or _centre([(o.x, o.y) for o in alive if o.owner == me])
    if home is None:
        return None
    ai = {}
    for o in alive:
        if o.owner not in neutral and o.owner != me and o.kind == "building":
            ai.setdefault(o.owner, []).append((o.x, o.y))
    ai_homes = {h: _centre(p) for h, p in ai.items()}
    sites, held = [], 0
    for o in alive:
        held += o.kind == "building" and o.owner == me and capture_value(db, o.type_id)
        if o.kind == "building" and o.owner != me and capture_value(db, o.type_id):
            d_ai = min((math.dist((o.x, o.y), c) for c in ai_homes.values()), default=None)
            sites.append(Site(o.type_id, o.address, o.x, o.y, o.owner, math.dist((o.x, o.y), home), d_ai))
    sites.sort(key=lambda s: s.d_us)
    from .assault import SUPERWEAPONS
    base, army, sws = Counter(), 0.0, []
    for o in alive:
        t = db.technos.get(o.type_id)
        if o.owner not in ai or t is None:
            continue
        if o.kind == "building":
            base["building"] += 1
            base["defence"] += bool(t.combat_weapons)
            base["factory"] += bool(t.factory)
            if o.type_id in SUPERWEAPONS:
                sws.append(o.type_id)
        elif t.combat_weapons and not t.harvester:
            army += t.cost or 0
    return Survey(snap.frame, home, ai_homes, sites, base, army, sorted(sws), held)


def strategy(db: GameData, snap: Snapshot, s: Survey, plan: dict, enemy: int,
             capture_range: float = 80.0) -> dict:
    """The plan from a survey, at once: engineers for the tech sites we reach first (nearest
    first, at most MAX_ENGINEERS), and the focus-fire spot the planned army (`plan`: type -> count,
    placed at our base) would take against the AI base as it stands in `snap`."""
    from .assault import Assault
    from .memory import ObjectState
    sites = [x for x in s.sites if x.ours_first and x.d_us <= capture_range][:max(0, MAX_ENGINEERS - s.held)]
    out = {"frame": s.frame, "engineers": s.held + len(sites), "held": s.held,
           "capture": [(x.type_id, round(x.x), round(x.y)) for x in sites], "siege": None}
    units = [t for t, n in plan.items() for _ in range(n)
             if db.technos.get(t) is not None and db.technos[t].combat_weapons and db.technos[t].kind != "building"]
    army = [ObjectState(-1 - i, "vehicle", t, -1, 1, s.home[0], s.home[1], True, False) for i, t in enumerate(units)]
    a = Assault(db, None, enemy)
    if army and a._siege_point(army, a.enemies(snap)) is not None:
        out["siege"] = a.siege_log
    return out


def strategy_lines(st: dict) -> list[str]:
    out = [f"戰略配置（第 {st['frame']} 幀）：工程師 {st['engineers']} 個（已佔 {st['held']}）→ "
           + ("、".join(f"{t} ({x}, {y})" for t, x, y in st["capture"]) or "沒有要佔的")]
    if st["siege"]:
        g = st["siege"]
        out.append(f"  集火點 {g['cell']}：射程 {g['reach']:.1f} 格內 {g['hits']}，"
                   f"暴露於 {g['covered_by'] or '無'}")
    return out
