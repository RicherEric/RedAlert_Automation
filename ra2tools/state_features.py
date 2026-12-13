"""Features of one moment of a game, for the learned scoring model (plan: thesis/期末_靈活AI模型規劃.md).

The same function runs offline on recorded logs (tools/build_dataset.py) and live on a Snapshot, so
the model sees exactly what it will see in a game. Everything is from both sides' point of view:
`me_*` our house, `ai_*` the first AI house.

Values are cost weighted by health left (an Apocalypse at half health counts $875).
"""
from __future__ import annotations

import ast
import math
from collections import defaultdict

from .gamedata import GameData
from .memory import HouseState, ObjectState, Snapshot

CONSTRUCTION_YARDS = {"GACNST", "NACNST", "YACNST"}
SUPERWEAPONS = {"GAWEAT", "GACSPH", "NAMISL", "NAIRON", "YAGNTC", "YAPPET"}
BATTLE_LABS = {"GATECH", "NATECH", "YATECH"}
BUILDING_KINDS = ("yard", "factory", "power", "refinery", "defence", "lab", "superweapon", "other")
NEAR = 20.0       # cells: "at" a base
RAID = 25.0       # cells around our base where AI units count as raiders
TOWER_REACH = 15.0
FRAMES_20_MIN = 25000  # the 20-minute limit at game speed 3 (20.8 fps)


def snapshot_from_row(row: dict) -> Snapshot:
    """A logged jsonl row (monitor.py --log-objects) back into a Snapshot."""
    houses = row["houses"]
    objects = row["objects"]
    if isinstance(houses, str):
        houses = ast.literal_eval(houses)
    if isinstance(objects, str):
        objects = ast.literal_eval(objects)
    return Snapshot(row.get("wall_time", 0.0), row["frame"], row.get("frame_rate", 0), row.get("player_index"),
                    [HouseState(**h) for h in houses], [ObjectState(**o) for o in objects])


def ai_index(snap: Snapshot) -> int | None:
    return next((h.index for h in snap.houses if h.index != snap.player_index
                 and h.country not in ("Neutral", "Special")), None)


class Featurizer:
    def __init__(self, db: GameData):
        self.db = db
        self._kind: dict[str, str] = {}

    # ------------------------------------------------------------------ object classes
    def value(self, o: ObjectState) -> float:
        t = self.db.technos.get(o.type_id)
        if t is None or not t.cost:
            return 0.0
        return t.cost * min(max(o.health, 0) / max(t.strength or 1, 1), 1.0)

    def building_kind(self, type_id: str) -> str:
        if type_id not in self._kind:
            t = self.db.technos.get(type_id)
            if type_id in CONSTRUCTION_YARDS:
                k = "yard"
            elif type_id in SUPERWEAPONS:
                k = "superweapon"
            elif type_id in BATTLE_LABS:
                k = "lab"
            elif t is not None and t.factory in ("vehicle", "infantry", "aircraft"):
                k = "factory"
            elif t is not None and t.free_unit and getattr(self.db.technos.get(t.free_unit), "harvester", False):
                k = "refinery"
            elif t is not None and t.combat_weapons:
                k = "defence"
            elif t is not None and (t.power or 0) > 0:
                k = "power"
            else:
                k = "other"
            self._kind[type_id] = k
        return self._kind[type_id]

    def combat(self, o: ObjectState) -> bool:
        """An armed unit that moves (not a harvester, not a building, not a free support plane)."""
        t = self.db.technos.get(o.type_id)
        return (t is not None and o.kind != "building" and bool(t.combat_weapons) and not t.harvester
                and (t.speed or 0) > 0 and bool(t.cost))

    # ------------------------------------------------------------------ features
    def features(self, snap: Snapshot) -> dict[str, float]:
        me, ai = snap.player_index, ai_index(snap)
        f: dict[str, float] = {"frame": snap.frame, "left_20min": FRAMES_20_MIN - snap.frame}
        sides = {"me": me, "ai": ai}
        alive = [o for o in snap.objects if o.on_map and o.health > 0]
        by = {s: [o for o in alive if o.owner == idx] for s, idx in sides.items()}
        houses = {h.index: h for h in snap.houses}
        centre = {}
        for s, idx in sides.items():
            h = houses.get(idx)
            f[f"{s}_credits"] = h.credits if h else 0
            f[f"{s}_power"] = (h.power_output - h.power_drain) if h else 0
            blds = [o for o in by[s] if o.kind == "building"]
            centre[s] = (sum(o.x for o in blds) / len(blds), sum(o.y for o in blds) / len(blds)) if blds else None
            kinds = defaultdict(float)
            counts = defaultdict(int)
            for o in blds:
                k = self.building_kind(o.type_id)
                kinds[k] += self.value(o)
                counts[k] += 1
            for k in BUILDING_KINDS:
                f[f"{s}_bld_{k}_n"] = counts[k]
                f[f"{s}_bld_{k}_value"] = kinds[k]
            f[f"{s}_bld_value"] = sum(kinds.values())
            army = [o for o in by[s] if self.combat(o)]
            f[f"{s}_army_value"] = sum(self.value(o) for o in army)
            f[f"{s}_army_n"] = len(army)
            per = defaultdict(float)
            for o in army:
                per[o.type_id] += self.value(o)
            for t, v in per.items():
                f[f"{s}_u_{t}"] = v
            air = sum(self.value(o) for o in army if self.db.technos[o.type_id].is_air)
            inf = sum(self.value(o) for o in army if o.kind == "infantry")
            f[f"{s}_army_air"] = air
            f[f"{s}_army_inf"] = inf
            f[f"{s}_army_veh"] = f[f"{s}_army_value"] - air - inf
            f[f"{s}_harv_n"] = sum(1 for o in by[s] if getattr(self.db.technos.get(o.type_id), "harvester", False))
        # Where the armies are relative to the bases.
        my_army = [o for o in by["me"] if self.combat(o)]
        ai_army = [o for o in by["ai"] if self.combat(o)]
        mv = sum(self.value(o) for o in my_army) or 1.0
        if my_army:
            cx = sum(self.value(o) * o.x for o in my_army) / mv
            cy = sum(self.value(o) * o.y for o in my_army) / mv
        else:
            cx = cy = None
        aib, myb = centre["ai"], centre["me"]
        dist = lambda o, p: math.dist((o.x, o.y), p)
        f["bases_apart"] = math.dist(aib, myb) if aib and myb else -1
        f["army_to_ai_base"] = math.dist((cx, cy), aib) if aib and cx is not None else -1
        f["army_spread"] = (sum(self.value(o) * math.dist((o.x, o.y), (cx, cy)) for o in my_army) / mv
                            if cx is not None else 0.0)
        f["me_army_at_ai_base"] = sum(self.value(o) for o in my_army if aib and dist(o, aib) <= NEAR)
        f["me_army_home"] = sum(self.value(o) for o in my_army if myb and dist(o, myb) <= NEAR)
        f["ai_army_home"] = sum(self.value(o) for o in ai_army if aib and dist(o, aib) <= NEAR)
        f["ai_army_raiding"] = sum(self.value(o) for o in ai_army if myb and dist(o, myb) <= RAID)
        ai_def = [o for o in by["ai"] if o.kind == "building" and self.building_kind(o.type_id) == "defence"]
        f["ai_towers_near_army"] = (sum(1 for o in ai_def if math.dist((o.x, o.y), (cx, cy)) <= TOWER_REACH)
                                    if cx is not None else 0)
        f["ai_army_near_army"] = (sum(self.value(o) for o in ai_army if math.dist((o.x, o.y), (cx, cy)) <= TOWER_REACH)
                                  if cx is not None else 0.0)
        f["army_ratio"] = f["me_army_value"] / (f["ai_army_value"] + f["ai_bld_defence_value"] + 1.0)
        return f
