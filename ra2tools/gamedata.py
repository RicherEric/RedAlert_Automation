"""Typed game database built from rulesmd.ini + ra2md.csf, shared by the simulators."""
from __future__ import annotations

import struct
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .csf import parse_csf
from .ini import Ini
from .rules import ARMOR_TYPES, TECHNO_REGISTRIES, warhead_verses

# The production bar has 54 steps and each step lasts a whole number of frames (truncated),
# verified in game: e.g. 1260-frame rules time -> 23 frames/step -> 1242 frames.
PRODUCTION_STEPS = 54


def _f32(x: float) -> float:
    """Round to the nearest 32-bit float, as the engine stores rules values."""
    return struct.unpack("<f", struct.pack("<f", x))[0]

COUNTRIES = {
    "Americans": ("allied", "美國"),
    "Alliance": ("allied", "韓國"),
    "French": ("allied", "法國"),
    "Germans": ("allied", "德國"),
    "British": ("allied", "英國"),
    "Russians": ("soviet", "蘇俄"),
    "Confederation": ("soviet", "古巴"),
    "Africans": ("soviet", "利比亞"),
    "Arabs": ("soviet", "伊拉克"),
    "YuriCountry": ("yuri", "尤里"),
}

SIDE_BASICS = {
    "allied": {"cnst": "GACNST", "power": "GAPOWR", "proc": "GAREFN", "barracks": "GAPILE",
               "factory": "GAWEAP", "radar": "GAAIRC", "tech": "GATECH", "harvester": "CMIN"},
    "soviet": {"cnst": "NACNST", "power": "NAPOWR", "proc": "NAREFN", "barracks": "NAHAND",
               "factory": "NAWEAP", "radar": "NARADR", "tech": "NATECH", "harvester": "HARV"},
    "yuri": {"cnst": "YACNST", "power": "YAPOWR", "proc": "YAREFN", "barracks": "YABRCK",
             "factory": "YAWEAP", "radar": "NAPSIS", "tech": "YATECH", "harvester": "SMIN"},
}

# Generic prerequisite tokens -> [General] key listing the buildings that satisfy them.
GENERIC_PREREQS = {
    "POWER": "PrerequisitePower",
    "FACTORY": "PrerequisiteFactory",
    "BARRACKS": "PrerequisiteBarracks",
    "RADAR": "PrerequisiteRadar",
    "TECH": "PrerequisiteTech",
    "PROC": "PrerequisiteProc",
}

# Mechanics the combat simulator does not model; weapons using them are skipped.
UNSUPPORTED_WARHEAD_FLAGS = ["MindControl", "IvanBomb", "Temporal", "Parasite", "IsLocomotor",
                             "Psychedelic"]
# SabotageCursor = C4 charges. On a warhead that hurts vehicles (Tanya's and the SEAL's Sapper,
# Mechanical) it is used as a plain weapon: in YR they blow up tanks too (live series_v20 game 6
# Tanya took 7 Apocalypses, two at full health, while tactics and the sim saw her as no threat).
UNSUPPORTED_WEAPON_FLAGS = ["Spawner", "DrainWeapon", "LimboLaunch", "SabotageCursor"]

# Special weapons as plain ones (damage per ROF frames, the warhead's verses), so the battle sim
# and the search see them (2026-11-08; before, they all counted as 0 damage):
# - Spawner (V3): one rocket per SpawnRegenRate, [General] V3RocketDamage, the rocket's V3WH.
# - Parasite (Terror Drone, dog): rides the victim, Damage every ROF; a dog's bite kills infantry.
# - IvanBomb: the bomb goes off IvanTimedDelay later for IvanDamage with IvanWH.
# - AirstrikeFlare (Boris's laser): AirstrikeTeam MiGs, each Burst x Damage of its weapon, every
#   AIRSTRIKE_EVERY frames, half of it landing (AA, misses); live series_v7: MiG pairs came every
#   200-1900 frames while Boris lasered (5-8 MiGs a game).
DOG_BITE = 1000.0
INFANTRY_ARMORS = ("none", "flak", "plate")
AIRSTRIKE_EVERY = 600
AIRSTRIKE_LANDS = 0.5

FACTORY_CATEGORY = {"BuildingType": "building", "InfantryType": "infantry",
                    "UnitType": "vehicle", "AircraftType": "aircraft"}
# A FactoryPlant's price multiplier per production queue (DefensesCostBonus is not modelled).
COST_BONUS = {"infantry": "InfantryCostBonus", "vehicle": "UnitsCostBonus",
              "aircraft": "AircraftCostBonus", "building": "BuildingsCostBonus"}


def _num(value: str | None, default: float) -> float:
    """A number from an INI value with a trailing comment (`450 ;400`), else `default`."""
    try:
        return float((value or "").split(";")[0].strip())
    except ValueError:
        return default


def _yes(value: str | None) -> bool:
    return bool(value) and value.strip().lower()[:1] in ("y", "t", "1")


@dataclass
class Weapon:
    id: str
    damage: float
    rof: int
    range: float
    min_range: float
    burst: int
    verses: np.ndarray  # multiplier per armor index
    aa: bool
    ag: bool
    cell_spread: float
    percent_at_max: float
    suicide: bool
    unsupported: str | None  # reason the simulator can't model it, if any
    approx: str | None = None  # a special mechanic stood in for by this plain weapon (APPROX)

    @property
    def usable(self) -> bool:
        return self.unsupported is None and self.damage > 1


@dataclass
class Techno:
    id: str
    name: str
    kind: str  # infantry / vehicle / aircraft / building
    cost: int
    strength: int
    armor: int  # index into ARMOR_TYPES
    speed: int
    owners: set[str]
    required_houses: set[str]
    forbidden_houses: set[str]
    prerequisites: list[str]
    prerequisite_override: list[str]
    techlevel: int
    build_time_mult: float
    power: int
    factory: str | None  # for buildings: which queue category they enable
    weapons: list[Weapon] = field(default_factory=list)
    ammo: int = -1
    naval: bool = False
    free_unit: str | None = None
    storage: int = 0
    teleporter: bool = False
    harvester: bool = False
    enslaves: str | None = None
    slaves_number: int = 0
    build_limit: int = 0
    crusher: bool = False
    requires_stolen_tech: bool = False  # needs a spy to infiltrate an enemy barracks
    flies: bool = False  # MovementZone=Fly vehicles (Kirov, Siege Chopper) count as aircraft
    deploy_fire: bool = False  # Secondary only usable while deployed (GI, Guardian GI, Siege Chopper)
    engineer: bool = False     # captures buildings (tech oil derricks, airports)
    capturable: bool = False
    occupants: int = 0         # infantry it can garrison (CanBeOccupied, MaxNumberOccupants)
    occupier: bool = False     # infantry that can garrison
    # FactoryPlant=yes (Industrial Plant): price multiplier per queue category while owned
    cost_bonus: dict = field(default_factory=dict)
    # Tech oil derrick: ProduceCashStartup once when captured, then ProduceCashAmount every Delay frames
    cash_startup: int = 0
    cash_amount: int = 0
    cash_delay: int = 0
    # A gunner vehicle with a passenger aboard (GameData.add_gunners): "FV+E1" is an IFV carrying a GI,
    # which fires the weapon the GI's IFVMode picks; `heal` is a repair weapon (an engineer aboard).
    carrier: str | None = None
    passenger: str | None = None
    ore_purifier: bool = False  # OrePurifier=yes: refinery unloads pay PurifierBonus more while powered
    heal: Weapon | None = None

    @property
    def is_air(self) -> bool:
        return self.kind == "aircraft" or self.flies

    @property
    def category(self) -> str:
        return self.kind

    @property
    def combat_weapons(self) -> list[Weapon]:
        return [w for w in self.weapons if w.usable]


class GameData:
    def __init__(self, rules: Ini, strings: dict[str, str] | None = None):
        self.rules = rules
        self.strings = strings or {}
        self.weapons: dict[str, Weapon] = {}
        self.technos: dict[str, Techno] = {}
        g = rules.section("General")
        # The engine keeps these as 32-bit floats: 0.7 becomes 0.69999998, which matters when the
        # build time lands exactly on a whole step (cost 600 -> 378 frames -> 6.9999 -> 6 steps).
        self.build_speed = _f32(float(g.get("BuildSpeed", "0.7")))
        self.multiple_factory = _f32(float(g.get("MultipleFactory", "0.8")))
        self.low_power_penalty = float(g.get("LowPowerPenaltyModifier", "1"))
        self.min_low_power_speed = float(g.get("MinLowPowerProductionSpeed", "0.5"))
        self.max_low_power_speed = float(g.get("MaxLowPowerProductionSpeed", "0.8"))
        self.generic_prereqs = {tok: rules.get_list("General", key) for tok, key in GENERIC_PREREQS.items()}
        self.generic_prereqs["PROC"] += rules.get_list("General", "PrerequisiteProcAlternate")
        self.ore_value = rules.get_int("Riparius", "Value", 25)
        self.purifier_bonus = float(g.get("PurifierBonus", "0.25"))
        for registry, kind in TECHNO_REGISTRIES.items():
            for tid in rules.registry(registry):
                if rules.section(tid) and tid not in self.technos:
                    self.technos[tid] = self._load_techno(tid, kind)

    @classmethod
    def load(cls, data_dir: str | Path) -> "GameData":
        data_dir = Path(data_dir)
        rules = Ini.from_bytes((data_dir / "rulesmd.ini").read_bytes())
        csf = data_dir / "ra2md.csf"
        strings = parse_csf(csf.read_bytes()) if csf.exists() else {}
        return cls(rules, strings)

    # ------------------------------------------------------------------ loading
    def weapon(self, wid: str | None) -> Weapon | None:
        if not wid or wid.lower() == "none" or wid not in self.rules:
            return None
        if wid in self.weapons:
            return self.weapons[wid]
        r = self.rules
        sec = r.section(wid)
        wh_name = sec.get("Warhead", "")
        wh = r.section(wh_name)
        proj = r.section(sec.get("Projectile", ""))
        unsupported = None
        for flag in UNSUPPORTED_WEAPON_FLAGS:
            if _yes(sec.get(flag)):
                unsupported = flag
        for flag in UNSUPPORTED_WARHEAD_FLAGS:
            if _yes(wh.get(flag)):
                unsupported = flag
        if not wh:
            unsupported = unsupported or "NoWarhead"
        verses = warhead_verses(r, wh_name) if wh else {a: 1.0 for a in ARMOR_TYPES}
        w = Weapon(
            id=wid,
            damage=r.get_float(wid, "Damage"),
            rof=max(1, r.get_int(wid, "ROF", 1)),
            range=r.get_float(wid, "Range"),
            min_range=r.get_float(wid, "MinimumRange"),
            burst=max(1, r.get_int(wid, "Burst", 1)),
            verses=np.array([verses[a] for a in ARMOR_TYPES]),
            aa=_yes(proj.get("AA", "no")),
            ag=_yes(proj.get("AG", "yes")),
            cell_spread=r.get_float(wh_name, "CellSpread") if wh else 0.0,
            percent_at_max=r.get_float(wh_name, "PercentAtMax", 1.0) if wh else 1.0,
            suicide=_yes(sec.get("Suicide")),
            unsupported=unsupported,
        )
        w = self._approximate(w, sec, wh) or w
        self.weapons[wid] = w
        return w

    def _approximate(self, w: Weapon, sec: dict, wh: dict) -> Weapon | None:
        """The plain stand-in for a parasite or Ivan bomb weapon (see the notes at DOG_BITE)."""
        from dataclasses import replace
        r, g = self.rules, self.rules.section("General")
        if w.unsupported == "Parasite":
            dog = w.verses[ARMOR_TYPES.index("light")] == 0  # ParasiteDog: infantry armours only
            if dog:
                return replace(w, damage=DOG_BITE, unsupported=None, approx="dog bite")
            # A Terror Drone only jumps vehicles: its warhead lists the infantry armours too.
            verses = w.verses.copy()
            verses[[ARMOR_TYPES.index(a) for a in INFANTRY_ARMORS]] = 0.0
            return replace(w, verses=verses, unsupported=None, approx="parasite")
        if w.unsupported == "SabotageCursor":
            vehicles = [ARMOR_TYPES.index(a) for a in ("light", "medium", "heavy")]
            if w.damage > 1 and w.verses[vehicles].max() > 0:
                return replace(w, unsupported=None, approx="C4 on vehicles")
            return None
        if w.unsupported == "IvanBomb":
            return replace(w, damage=_num(g.get("IvanDamage"), 450.0),
                           rof=max(w.rof, int(_num(g.get("IvanTimedDelay"), 450.0))),
                           verses=self._verses("IvanWH"), cell_spread=r.get_float("IvanWH", "CellSpread"),
                           percent_at_max=r.get_float("IvanWH", "PercentAtMax", 1.0),
                           unsupported=None, approx="Ivan bomb")
        return None

    def _verses(self, warhead: str) -> np.ndarray:
        v = warhead_verses(self.rules, warhead)
        return np.array([v[a] for a in ARMOR_TYPES])

    def _techno_weapons(self, sec: dict, weapons: list[Weapon]) -> list[Weapon]:
        """Stand-ins that depend on the unit: the V3's rocket (Spawns=), Boris's airstrike."""
        from dataclasses import replace
        r, g = self.rules, self.rules.section("General")
        out = []
        for w in weapons:
            if w.unsupported == "Spawner" and sec.get("Spawns") == "V3ROCKET":
                w = replace(w, damage=_num(g.get("V3RocketDamage"), 200.0),
                            rof=int(_num(sec.get("SpawnRegenRate"), w.rof)), verses=self._verses("V3WH"),
                            cell_spread=r.get_float("V3WH", "CellSpread"),
                            percent_at_max=r.get_float("V3WH", "PercentAtMax", 1.0),
                            unsupported=None, approx="V3 rocket")
            elif w.id in self.rules and r.section(w.id).get("Warhead") == "AirstrikeFlare" and sec.get("AirstrikeTeamType"):
                plane = self.weapon(r.section(sec["AirstrikeTeamType"]).get("Primary"))
                if plane is not None:
                    team = int(_num(sec.get("AirstrikeTeam"), 1.0))
                    hit = w.verses > 0  # the laser marks buildings only
                    w = replace(w, damage=team * plane.burst * plane.damage * AIRSTRIKE_LANDS, rof=AIRSTRIKE_EVERY,
                                verses=np.where(hit, plane.verses, 0.0), burst=1,
                                unsupported=None, approx="airstrike")
            out.append(w)
        return out

    def _load_techno(self, tid: str, kind: str) -> Techno:
        r = self.rules
        sec = r.section(tid)
        label = sec.get("UIName", "")
        armor = sec.get("Armor", "none").lower()
        if sec.get("Primary"):
            wids = [sec.get("Primary"), sec.get("Secondary")]
        elif r.get_int(tid, "WeaponCount"):
            # Gattling / multi-weapon units: use the last ground/air stage pair.
            n = r.get_int(tid, "WeaponCount")
            wids = [sec.get(f"Weapon{max(1, n - 1)}"), sec.get(f"Weapon{n}")] if n > 1 else [sec.get("Weapon1")]
        else:
            wids = []
        weapons = self._techno_weapons(sec, [w for w in (self.weapon(x) for x in wids) if w is not None])
        factory = sec.get("Factory")
        return Techno(
            id=tid,
            name=self.strings.get(label.upper(), sec.get("Name", tid)),
            kind=kind,
            cost=r.get_int(tid, "Cost"),
            strength=r.get_int(tid, "Strength"),
            armor=ARMOR_TYPES.index(armor) if armor in ARMOR_TYPES else 0,
            speed=r.get_int(tid, "Speed"),
            owners=set(r.get_list(tid, "Owner")),
            required_houses=set(r.get_list(tid, "RequiredHouses")),
            forbidden_houses=set(r.get_list(tid, "ForbiddenHouses")),
            prerequisites=r.get_list(tid, "Prerequisite"),
            prerequisite_override=r.get_list(tid, "PrerequisiteOverride"),
            techlevel=r.get_int(tid, "TechLevel", -1),
            build_time_mult=_f32(r.get_float(tid, "BuildTimeMultiplier", 1.0)),
            power=r.get_int(tid, "Power"),
            factory=FACTORY_CATEGORY.get(factory) if factory else None,
            weapons=weapons,
            ammo=r.get_int(tid, "Ammo", -1),
            naval=_yes(sec.get("Naval")) or sec.get("MovementZone", "") in ("Water", "AmphibiousCrusher"),
            free_unit=sec.get("FreeUnit"),
            storage=r.get_int(tid, "Storage"),
            teleporter=_yes(sec.get("Teleporter")),
            harvester=_yes(sec.get("Harvester")) or _yes(sec.get("ResourceGatherer")),
            enslaves=sec.get("Enslaves"),
            slaves_number=r.get_int(tid, "SlavesNumber"),
            build_limit=r.get_int(tid, "BuildLimit"),
            crusher=_yes(sec.get("Crusher")),
            flies=sec.get("MovementZone", "") == "Fly" or _yes(sec.get("ConsideredAircraft")),
            deploy_fire=_yes(sec.get("DeployFire")),
            engineer=_yes(sec.get("Engineer")),
            capturable=_yes(sec.get("Capturable")),
            occupants=r.get_int(tid, "MaxNumberOccupants") if _yes(sec.get("CanBeOccupied")) else 0,
            occupier=_yes(sec.get("Occupier")),
            cash_startup=r.get_int(tid, "ProduceCashStartup"),
            cash_amount=r.get_int(tid, "ProduceCashAmount"),
            cash_delay=r.get_int(tid, "ProduceCashDelay"),
            ore_purifier=_yes(sec.get("OrePurifier")),
            requires_stolen_tech=any(_yes(sec.get(f"RequiresStolen{x}Tech")) for x in ("Allied", "Soviet", "Third")),
            cost_bonus={cat: r.get_float(tid, key, 1.0) for cat, key in COST_BONUS.items()}
            if _yes(sec.get("FactoryPlant")) else {},
        )

    # ------------------------------------------------------------- availability
    @staticmethod
    def side_of(country: str) -> str:
        return COUNTRIES[country][0]

    def basics(self, country: str) -> dict[str, str]:
        return SIDE_BASICS[self.side_of(country)]

    def country_can_own(self, t: Techno, country: str) -> bool:
        if not 0 <= t.techlevel <= 10 or country not in t.owners or t.requires_stolen_tech:
            return False
        if t.required_houses and country not in t.required_houses:
            return False
        return country not in t.forbidden_houses

    def prereq_options(self, token: str) -> list[str]:
        """Buildings that satisfy one prerequisite token (generic tokens map to several)."""
        return self.generic_prereqs.get(token.upper(), [token])

    def prereqs_met(self, t: Techno, owned: set[str] | dict[str, int]) -> bool:
        if any(o in owned for o in t.prerequisite_override):
            return True
        return all(any(o in owned for o in self.prereq_options(tok)) for tok in t.prerequisites)

    def can_build(self, tid: str, country: str, owned: set[str] | dict[str, int]) -> bool:
        t = self.technos.get(tid)
        return t is not None and self.country_can_own(t, country) and self.prereqs_met(t, owned)

    def add_gunners(self, passengers: list[str]) -> list[str]:
        """Add "carrier+passenger" technos for every Gunner=yes vehicle and each of `passengers`
        (2026-12-19, user: the IFV takes the weapon of who rides in it, IFVMode -> Weapon{n+1}:
        a GI gives it a machine gun, a Guardian GI an anti-tank launcher, an engineer a repair
        gun). Cost, prerequisites and owners are both units'; speed, armour and strength the
        vehicle's. Returns the ids added. They are not in any build vocabulary: the economy
        builds the two parts (split_gunners)."""
        from dataclasses import replace
        out = []
        for tid in [t.id for t in self.technos.values() if t.kind == "vehicle" and t.carrier is None]:
            sec = self.rules.section(tid)
            if not _yes(sec.get("Gunner")) or not self.rules.get_int(tid, "WeaponCount"):
                continue
            base = self.technos[tid]
            for pid in passengers:
                p = self.technos.get(pid)
                if p is None or p.kind != "infantry":
                    continue
                mode = self.rules.get_int(pid, "IFVMode", 0)
                w = self.weapon(sec.get(f"Weapon{mode + 1}"))
                if w is None:
                    continue
                vid = f"{tid}+{pid}"
                heal = w if w.damage < 0 else None
                self.technos[vid] = replace(
                    base, id=vid, name=f"{base.name}（{p.name}）", cost=base.cost + p.cost,
                    prerequisites=base.prerequisites + [x for x in p.prerequisites if x not in base.prerequisites],
                    owners=base.owners & p.owners if p.owners else base.owners,
                    required_houses=base.required_houses | p.required_houses,
                    forbidden_houses=base.forbidden_houses | p.forbidden_houses,
                    techlevel=max(base.techlevel, p.techlevel),
                    weapons=[] if heal else [w], carrier=tid, passenger=pid, heal=heal)
                out.append(vid)
        return out

    def split_gunners(self, army: dict[str, int]) -> dict[str, int]:
        """`army` with each "carrier+passenger" as its two units, for building it."""
        out: dict[str, int] = {}
        for t, n in army.items():
            tech = self.technos.get(t)
            parts = (tech.carrier, tech.passenger) if tech is not None and tech.carrier else (t,)
            for x in parts:
                out[x] = out.get(x, 0) + n
        return out

    def buildable_closure(self, country: str, owned: set[str] | None = None) -> set[str]:
        """Everything this country could eventually build starting from its construction yard."""
        owned = set(owned or {self.basics(country)["cnst"]})
        changed = True
        while changed:
            changed = False
            for t in self.technos.values():
                if t.id not in owned and t.kind == "building" and self.can_build(t.id, country, owned):
                    owned.add(t.id)
                    changed = True
        result = {t.id for t in self.technos.values() if self.can_build(t.id, country, owned)}
        return result | owned

    def combat_units(self, country: str, owned: set[str] | None = None,
                     include_air: bool = True) -> list[Techno]:
        """Mobile units the country can build that the combat simulator can model."""
        pool = self.buildable_closure(country) if owned is None else {
            t.id for t in self.technos.values() if self.can_build(t.id, country, owned)}
        units = []
        for tid in sorted(pool):
            t = self.technos[tid]
            if t.kind == "building" or t.naval or t.harvester or t.cost <= 0 or not (t.combat_weapons or t.heal):
                continue
            if t.is_air and not include_air:
                continue
            units.append(t)
        return units

    def build_frames(self, t: Techno, factories: int = 1, cost_mult: float = 1.0) -> float:
        """Build time in frames at full power with `factories` factories of that kind; `cost_mult`
        scales the price the time comes from (an Industrial Plant's discount)."""
        raw = t.cost * cost_mult / 1000 * self.build_speed * 900 * t.build_time_mult
        raw *= self.multiple_factory ** max(factories - 1, 0)
        return max(int(raw / PRODUCTION_STEPS), 1) * PRODUCTION_STEPS
