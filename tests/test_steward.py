"""Base upkeep (Steward), live adaptation (adapt), map fields and the economy's oil derricks."""
import math
from collections import Counter
from pathlib import Path

import pytest

from ra2tools.gamedata import GameData
from ra2tools.memory import FactoryState, HouseState, ObjectState, Snapshot

DATA = Path(__file__).resolve().parent.parent / "data"
ME, AI, NEUTRAL = 0, 1, 2


@pytest.fixture(scope="module")
def db():
    return GameData.load(DATA)


class Recorder:
    def __init__(self):
        self.calls = []

    def __getattr__(self, name):
        return lambda *a: self.calls.append((name, *a)) or "ok"


def obj(addr, tid, owner, x, y, health=100, kind=None, db=None):
    kind = kind or (db.technos[tid].kind if db and tid in db.technos else "building")
    return ObjectState(addr, kind, tid, owner, health, x, y, True, False)


def snap(frame, objects, credits=5000, factories=()):
    houses = [HouseState(1, ME, "Russians", True, True, False, credits, 0, 0),
              HouseState(2, AI, "Americans", False, False, False, 0, 0, 0),
              HouseState(3, NEUTRAL, "Neutral", False, False, False, 0, 0, 0)]
    return Snapshot(0.0, frame, 30, ME, houses, list(objects), list(factories))


def test_repairs_most_important_damaged_building_first(db):
    from ra2tools.steward import Steward
    bridge = Recorder()
    st = Steward(db, bridge, "Russians", garrison=0, max_repairs=1)
    yard, power = db.technos["NACNST"].strength, db.technos["NAPOWR"].strength
    st.tick(snap(100, [obj(1, "NAPOWR", ME, 10, 10, int(power * 0.5), "building"),
                       obj(2, "NACNST", ME, 12, 10, int(yard * 0.7), "building")]))
    assert bridge.calls == [("repair", 2)]
    # Healed: the game stops by itself, so the slot frees up for the power plant.
    st.tick(snap(200, [obj(1, "NAPOWR", ME, 10, 10, int(power * 0.5), "building"),
                       obj(2, "NACNST", ME, 12, 10, yard, "building")]))
    assert bridge.calls[-1] == ("repair", 1)


def test_no_repair_when_broke(db):
    from ra2tools.steward import Steward
    bridge = Recorder()
    st = Steward(db, bridge, "Russians", garrison=0)
    st.tick(snap(100, [obj(2, "NACNST", ME, 12, 10, 100, "building")], credits=100))
    assert not bridge.calls


def test_engineer_goes_for_nearest_neutral_derrick(db):
    from ra2tools.steward import Steward
    bridge = Recorder()
    st = Steward(db, bridge, "Russians", garrison=0)
    objs = [obj(1, "NACNST", ME, 10, 10, 1000, "building"), obj(5, "SENGINEER", ME, 11, 11, 75, "infantry"),
            obj(7, "CAOILD", NEUTRAL, 15, 20, 1000, "building"), obj(8, "CAOILD", NEUTRAL, 60, 60, 1000, "building"),
            obj(9, "CAAIRP", NEUTRAL, 22, 24, 800, "building")]
    st.tick(snap(100, objs))
    assert bridge.calls == [("capture", 5, 7, "d")]
    assert 5 in st.claimed
    st.tick(snap(1100, objs))  # still not taken after 900 frames: again, the target in another slot
    assert bridge.calls[-1] == ("capture", 5, 7, "td")


def test_survey_sends_engineers_to_the_near_airport_before_a_far_derrick(db):
    # series_v19: airport 39 cells from us (45 from the AI), second derrick 54 away; derricks-first
    # sent the second engineer to the far derrick and the AI took the airport.
    from ra2tools.steward import Steward
    bridge = Recorder()
    st = Steward(db, bridge, "Russians", garrison=0)
    objs = [obj(1, "NACNST", ME, 63, 23, 1000, "building"), obj(2, "GACNST", AI, 48, 88, 1000, "building"),
            obj(5, "SENGINEER", ME, 64, 24, 75, "infantry"), obj(6, "SENGINEER", ME, 64, 25, 75, "infantry"),
            obj(7, "CAOILD", NEUTRAL, 71, 31, 1000, "building"), obj(8, "CAOILD", NEUTRAL, 97, 64, 1000, "building"),
            obj(9, "CAAIRP", NEUTRAL, 31, 46, 800, "building"), obj(10, "CAOILD", NEUTRAL, 44, 91, 1000, "building")]
    st.tick(snap(1100, objs))
    assert sorted(c[2] for c in bridge.calls) == [7, 9]
    s = st.survey
    assert [x.type_id for x in s.sites][:3] == ["CAOILD", "CAAIRP", "CAOILD"]
    assert s.sites[1].ours_first and not s.sites[-1].ours_first
    assert "AI 比較近" in s.lines()[-1]


def test_idle_harvester_goes_to_gems(db):
    from ra2tools.mapdata import Field
    from ra2tools.steward import Steward
    bridge = Recorder()
    gems = Field("gem", [(40, 40, 10), (41, 40, 12)], 50)
    ore = Field("ore", [(35, 35, 12)], 25)  # nearer, but half the value per bale
    st = Steward(db, bridge, "Russians", fields=[ore, gems], garrison=0)
    base = [obj(1, "NACNST", ME, 10, 10, 1000, "building"), obj(2, "NAREFN", ME, 12, 12, 1000, "building")]
    harv = obj(3, "HARV", ME, 25, 25, 1000, "vehicle")
    for f in (100, 400, 700):
        st.tick(snap(f, base + [harv]))
    assert bridge.calls == [("harvest", 3, (41, 40))]  # gems a bit farther still win


def test_garrison_nearest_civilian_building(db):
    from ra2tools.steward import Steward
    bridge = Recorder()
    st = Steward(db, bridge, "Russians", garrison=2)
    objs = [obj(1, "NACNST", ME, 10, 10, 1000, "building"), obj(20, "CATEXS07", NEUTRAL, 18, 18, 1000, "building"),
            obj(21, "CATEXS06", NEUTRAL, 30, 30, 1000, "building")] + \
        [obj(100 + i, "E2", ME, 10 + i, 12, 125, "infantry") for i in range(4)]
    st.tick(snap(100, objs))
    assert [c[0] for c in bridge.calls] == ["capture", "capture"] and {c[2] for c in bridge.calls} == {20}
    assert len(st.claimed) == 2


def test_counter_pick_adds_anti_air_against_aircraft(db):
    from ra2tools.adapt import counter_pick
    from ra2tools.params import Calibration
    from ra2tools.problems import CombatSettings
    cal = Calibration(speed_to_cells=0.009154)
    add = counter_pick(db, cal, CombatSettings(focus=True), {"HTNK": 4}, {"ORCA": 4},
                       ["HTNK", "FLAKT", "HTK"], budget=4000)
    assert add and set(add) <= {"FLAKT", "HTK"}  # tanks cannot shoot aircraft


def test_engineer_captures_derrick_in_economy(db):
    from ra2tools.economy import EconomySim
    from ra2tools.params import Calibration
    cal = Calibration(derricks=[10.0])
    sim = EconomySim(db, "Russians", cal)
    with_eng = sim.run(["NAPOWR", "NAREFN", "NAHAND", "SENGINEER", "NAWEAP"], {"NAWEAP": 1, "SENGINEER": 1})
    plain = EconomySim(db, "Russians", Calibration()).run(["NAPOWR", "NAREFN", "NAHAND", "SENGINEER", "NAWEAP"],
                                                          {"NAWEAP": 1, "SENGINEER": 1})
    assert with_eng.owned["CAOILD"] == 1 and not plain.owned["CAOILD"]
    assert with_eng.income >= plain.income + db.technos["CAOILD"].cash_startup


def test_live_state_counts_derrick_as_its_engineer(db):
    from ra2tools.economy import EconomySim
    from ra2tools.env import state_from_snapshot
    from ra2tools.params import Calibration
    sim = EconomySim(db, "Russians", Calibration(derricks=[10.0, 50.0]))
    s = snap(3000, [obj(1, "NACNST", ME, 10, 10, 1000, "building"), obj(2, "NAHAND", ME, 12, 10, 500, "building"),
                    obj(7, "CAOILD", ME, 15, 20, 1000, "building")])
    state = state_from_snapshot(sim, s)
    assert state.owned["SENGINEER"] == 1 and state.derricks_sent == 1
    assert any(h[1] == db.technos["CAOILD"].cash_amount for h in state.harvesters)


def test_map_fields_of_skirmish_map(db):
    from ra2tools.mapdata import load_fields
    fields = load_fields()
    if not fields:
        pytest.skip("game data not installed")
    kinds = Counter(f.kind for f in fields)
    assert kinds["gem"] >= 1 and kinds["ore"] >= 1
    home = min(fields, key=lambda f: (f.centre[0] - 65) ** 2 + (f.centre[1] - 20) ** 2)
    assert home.kind == "ore" and 8000 < home.credits < 14000  # ~ the fitted ore_home_credits


def test_lcw_round_trip_literals_and_copies():
    from ra2tools.mapdata import lcw_decode
    # 0x83 = copy 3 literal bytes; 0x10 0x03 = copy 4 from 3 back (relative); 0xFE fill; 0x80 end
    src = bytes([0x83]) + b"abc" + bytes([0x10, 0x03, 0xFE, 0x02, 0x00, ord("z"), 0x80])
    assert lcw_decode(src, 64) == b"abcabca" + b"zz"


def test_storms_push_back_finish(db):
    from types import SimpleNamespace
    from ra2tools.problems import VictoryProblem
    p = VictoryProblem.__new__(VictoryProblem)
    p.db, p.country = db, "Russians"
    opp = SimpleNamespace(frames=[0, 20000], buildings=[{}, {"GAWEAT": 1}])
    assert p.storms(opp)[0] == 20000 + VictoryProblem.STORM_FIRST
    finish, hits = p.stormed(40000, opp)
    assert hits >= 1 and finish > 40000
    assert p.stormed(30000, opp) == (30000, 0)


def test_assault_focus_prefers_target_others_are_killing(db):
    from ra2tools.assault import Assault
    a = Assault(db, Recorder(), AI)
    u1, u2 = obj(1, "HTNK", ME, 0, 0, 400, "vehicle"), obj(2, "HTNK", ME, 0, 1, 400, "vehicle")
    t1, t2 = obj(10, "MTNK", AI, 3, 0, 300, "vehicle"), obj(11, "MTNK", AI, 3, 1, 300, "vehicle")
    a._target = {1: 10}
    a._commitments([u1, u2], [t1, t2])
    assert a._choose(u2, [t1, t2]).address == 10  # join the attack on the same tank


def test_rebuilds_lost_factory_after_the_build(db):
    from ra2tools.steward import Steward
    bridge = Recorder()
    st = Steward(db, bridge, "Russians", garrison=0)
    base = [obj(1, "NACNST", ME, 10, 10, 1000, "building"), obj(2, "NAPOWR", ME, 12, 10, 750, "building")]
    st.tick(snap(100, base + [obj(3, "NAWEAP", ME, 14, 10, 1000, "building")]))
    st.tick(snap(200, base))  # the war factory is gone, but the build policy still owns the queues
    assert not [c for c in bridge.calls if c[0] == "produce"]
    st.rebuild = True
    st.tick(snap(300, base))
    assert ("produce", "NAWEAP") in bridge.calls


def test_raider_at_home_does_not_start_the_attack(db):
    from ra2tools.assault import Assault
    a = Assault(db, Recorder(), AI)
    base = [obj(50, "GACNST", AI, 52, 97, 1000, "building")]
    army = [obj(1, "HTNK", ME, 65, 20, 400, "vehicle"), obj(2, "ZEP", ME, 66, 21, 2000, "aircraft")]
    raider = obj(60, "MTNK", AI, 66, 22, 300, "vehicle")
    s = snap(1000, army + base + [raider])
    assert not a._gather(s, a.army(s), a.enemies(s))  # still gathering
    # a fight at the rally point does start it
    rx, ry = a.rally
    army = [obj(1, "HTNK", ME, rx, ry, 400, "vehicle"), obj(2, "ZEP", ME, rx + 1, ry, 2000, "aircraft")]
    s = snap(1100, army + base + [obj(60, "MTNK", AI, rx + 2, ry, 300, "vehicle")])
    assert a._gather(s, a.army(s), a.enemies(s))


def test_rally_point_backs_off_from_the_ai_army(db):
    from ra2tools.assault import Assault
    a = Assault(db, Recorder(), AI)
    base = [obj(50, "GACNST", AI, 52, 97, 1000, "building")]
    army = [obj(1, "HTNK", ME, 52, 20, 400, "vehicle")]
    camp = [obj(60, "ATESLA", AI, 52, 80, 600, "building")]  # a gun near the default rally
    s = snap(1000, army + base + camp)
    x, y = a._rally_point(a.army(s), a.enemies(s))
    assert all(math.dist((x, y), (e.x, e.y)) > a.threat_range + a.gather_radius + 2 for e in camp)


def test_paradrop_plane_or_first_units_under_fire_do_not_start_the_attack(db):
    from ra2tools.assault import Assault
    a = Assault(db, Recorder(), AI)
    base = [obj(50, "GACNST", AI, 52, 97, 1000, "building")]
    army = [obj(1, "HTK", ME, 52, 20, 400, "vehicle"), obj(2, "ZEP", ME, 52, 21, 2000, "aircraft")]
    s = snap(1000, army + base)
    a._gather(s, a.army(s), a.enemies(s))
    rx, ry = a.rally
    # the fast AA tank is at the rally, the Kirov still far: a plane and a tank shoot at it
    army = [obj(1, "HTK", ME, rx, ry, 400, "vehicle"), obj(2, "ZEP", ME, 52, 40, 2000, "aircraft")]
    for t, f in (("PDPLANE", 1100), ("MTNK", 1200)):
        s = snap(f, army + base + [obj(60, t, AI, rx + 2, ry, 300, db=db)])
        assert not a._gather(s, a.army(s), a.enemies(s)), t


def test_kirov_bombs_the_anti_air_first(db):
    from ra2tools.assault import Assault
    a = Assault(db, Recorder(), AI)
    kirov = obj(1, "ZEP", ME, 50, 50, 2000, "aircraft")
    rifle = obj(10, "E1", AI, 52, 50, 125, "infantry")
    sam = obj(11, "NASAM", AI, 53, 51, db.technos["NASAM"].strength, "building")
    assert a._choose(kirov, [rifle, sam]).address == 11


def test_kirov_leaves_moving_units_for_the_buildings(db):
    # Live 2026-11-06 the Kirovs chased tanks and GIs across the AI base and razed nothing.
    from ra2tools.assault import Assault
    a = Assault(db, Recorder(), AI)
    kirov = obj(1, "ZEP", ME, 50, 50, 2000, "aircraft")
    gi = obj(10, "GGI", AI, 51, 50, 100, "infantry")
    tank = obj(11, "MTNK", AI, 51, 51, 300, "vehicle")
    pill = obj(12, "GAPILL", AI, 56, 50, 400, "building")
    power = obj(13, "GAPOWR", AI, 54, 50, 750, "building")
    sam = obj(14, "NASAM", AI, 58, 52, 900, "building")
    assert a._choose(kirov, [gi, tank, pill, power, sam]).address == 14  # the one that shoots it
    assert a._choose(kirov, [gi, tank, pill, power]).address == 12      # then the nearest armed one
    assert a._choose(kirov, [gi, tank]).address in (10, 11)              # no buildings left: units


def test_fast_tanks_hold_for_the_apocalypses(db):
    # Live 2026-11-06 (game 14) the Rhinos drove ahead of the Apocalypses into the Prism Towers.
    from ra2tools.assault import Assault
    rec = Recorder()
    a = Assault(db, rec, AI)
    apocs = [obj(i, "APOC", ME, 50 + i, 50, 800, "vehicle") for i in (1, 2, 3)]
    ahead = obj(10, "HTNK", ME, 52, 62, 400, "vehicle")   # 12 cells nearer the base
    beside = obj(11, "HTNK", ME, 54, 51, 400, "vehicle")
    prism = obj(20, "ATESLA", AI, 52, 80, 600, "building")
    yard = obj(21, "GACNST", AI, 52, 84, 1000, "building")
    a._engage(snap(100, []), [*apocs, ahead, beside], [prism, yard])
    moved = {c[1] for c in rec.calls if c[0] == "move"}
    attacked = {c[1] for c in rec.calls if c[0] == "attack"}
    assert 10 in moved and 10 not in attacked
    assert 11 in attacked and {1, 2, 3} <= attacked
    rec.calls.clear()
    tank = obj(10, "HTNK", ME, 52, 66, 400, "vehicle")  # a target in its own range: it fights
    gi = obj(22, "E1", AI, 52, 70, 125, "infantry")
    a._engage(snap(200, []), [*apocs, tank, beside], [gi, prism, yard])
    assert ("attack", 10, 22) in rec.calls


def test_leading_units_do_not_chase_into_the_towers(db):
    # Live 2026-11-07 the flak tracks chased Harriers and Grizzlies into the Prism Towers.
    from ra2tools.assault import Assault
    rec = Recorder()
    a = Assault(db, rec, AI)
    apocs = [obj(i, "APOC", ME, 50 + i, 50, 800, "vehicle") for i in (1, 2, 3)]
    prism = obj(20, "ATESLA", AI, 52, 80, 600, "building")
    yard = obj(21, "GACNST", AI, 52, 84, 1000, "building")
    flak = obj(10, "HTK", ME, 52, 66, 300, "vehicle")
    grizzly = obj(22, "MTNK", AI, 52, 74, 300, "vehicle")  # in sight, not in reach
    a._engage(snap(100, []), [*apocs, flak], [grizzly, prism, yard])
    assert any(c[0] == "move" and c[1] == 10 for c in rec.calls)
    assert not any(c[0] == "attack" and c[1] == 10 for c in rec.calls)
    rec.calls.clear()
    flak = obj(10, "HTK", ME, 52, 75, 300, "vehicle")  # under the Prism Tower: back, even with a target
    a._engage(snap(200, []), [*apocs, flak], [obj(23, "E1", AI, 52, 77, 125, "infantry"), prism, yard])
    assert any(c[0] == "move" and c[1] == 10 for c in rec.calls)
    assert not any(c[0] == "attack" and c[1] == 10 for c in rec.calls)


def test_rebuilder_spends_the_bank_on_the_plan_mix(db):
    from ra2tools.adapt import Rebuilder
    bridge = Recorder()
    rb = Rebuilder(db, bridge, {"APOC": 8, "BORIS": 1, "E2": 2, "HTK": 4})
    assert "BORIS" not in rb.plan  # BuildLimit: the game refuses a second one
    rb.tick(snap(100, [], credits=10000), Counter({"HTK": 2, "E2": 1}))
    assert ("produce", "APOC") in bridge.calls and ("produce", "E2") in bridge.calls
    bridge.calls.clear()
    rb.tick(snap(200, [], credits=10000, factories=[FactoryState("vehicle", "APOC", 0.5, False)]), Counter())
    assert bridge.calls == [("produce", "E2")]
    assert not rb.broke(snap(300, [], credits=10000))
    assert rb.broke(snap(300, [], credits=1550))
    assert not rb.broke(snap(300, [], credits=1550, factories=[FactoryState("vehicle", "HTK", 0.5, False)]))


def test_boris_lasers_the_towers_for_airstrikes(db):
    # Live series_v7 Boris duelled GIs and pillboxes with his rifle; the MiGs came only when
    # nothing else was left to shoot.
    from ra2tools.assault import Assault
    rec = Recorder()
    a = Assault(db, rec, AI)
    assert a.designator("BORIS") and not a.designator("E2")
    boris = obj(1, "BORIS", ME, 52, 60, 200, "infantry")
    gi = obj(20, "E1", AI, 52, 69, 125, "infantry")       # 9 cells: not his business
    prism = obj(21, "ATESLA", AI, 52, 74, 600, "building")
    yard = obj(22, "GACNST", AI, 52, 70, 1000, "building")
    a._engage(snap(100, []), [boris], [gi, prism, yard])
    assert rec.calls == [("attack", 1, 21)]
    a._engage(snap(200, []), [boris], [gi, prism, yard])
    assert len(rec.calls) == 1  # same target: no new order, the laser keeps going
    rec.calls.clear()
    near = obj(23, "E1", AI, 52, 64, 125, "infantry")     # 4 cells: shoot back
    a._engage(snap(300, []), [boris], [near, gi, prism, yard])
    assert rec.calls == [("attack", 1, 23)]
    rec.calls.clear()
    a._engage(snap(400, []), [boris], [gi, yard])           # the tower is gone: the yard
    assert rec.calls == [("attack", 1, 22)]


def test_reinforcer_buys_a_guard_for_the_chrono_drop(db):
    from ra2tools.adapt import Reinforcer
    from ra2tools.params import Calibration
    from ra2tools.problems import CombatSettings
    rec = Recorder()
    r = Reinforcer(db, rec, Calibration(speed_to_cells=0.009154), CombatSettings(focus=True), AI,
                   ["HTNK", "APOC", "HTK"], home_threat={"MTNK": 4, "SREF": 1, "MGTK": 1})
    r.tick(snap(1000, [], credits=6000))  # the AI fields nothing now: only the drop asks for units
    assert any(c[0] == "produce" and c[1] in ("HTNK", "APOC") for c in rec.calls)


def test_rebuild_moves_on_when_a_prerequisite_is_gone_too(db):
    # Live 2026-11-09 (series_v10 game 2): radar and tech centre both lost; the tech centre's
    # rebuild could never start and nothing else (radar, power, barracks) was rebuilt.
    from ra2tools.bridge import BridgeError
    from ra2tools.steward import REBUILD_START, Steward

    class NoTech(Recorder):
        def produce(self, tid):
            if tid == "NATECH":
                raise BridgeError("cannot build NATECH now (CanBuild=0)")
            self.calls.append(("produce", tid))
            return "ok"

    bridge = NoTech()
    st = Steward(db, bridge, "Russians", garrison=0, rebuild=True)
    base = [obj(1, "NACNST", ME, 10, 10, 1000), obj(2, "NAPOWR", ME, 12, 10, 750), obj(3, "NAWEAP", ME, 14, 10),
            obj(4, "NAREFN", ME, 16, 10), obj(7, "NAPOWR", ME, 12, 14, 750), obj(8, "NAPOWR", ME, 12, 18, 750)]
    # (three plants: enough power without the largest, so no power reserve gets in the way)
    st.tick(snap(100, base + [obj(5, "NARADR", ME, 18, 10), obj(6, "NATECH", ME, 20, 10)], credits=20000))
    for f in range(200, 200 + REBUILD_START + 200, 30):
        st.tick(snap(f, base, credits=20000))
    assert ("produce", "NARADR") in bridge.calls


def test_rebuilder_falls_back_to_what_the_factory_can_make(db):
    from ra2tools.adapt import Rebuilder
    from ra2tools.bridge import BridgeError

    class NoTech(Recorder):
        def produce(self, tid):
            if tid == "APOC":
                raise BridgeError("cannot build APOC now (CanBuild=0)")
            self.calls.append(("produce", tid))
            return "ok"

    bridge = NoTech()
    rb = Rebuilder(db, bridge, {"APOC": 9, "HTK": 5})
    rb.tick(snap(100, [], credits=20000), Counter({"HTK": 3}))
    assert bridge.calls == [("produce", "HTK")]


def test_rebuilder_stops_each_type_at_its_plan_count(db):
    # Live 2026-11-09 (series_v10 game 4): wave 2 left with 83 conscripts and 4 Apocalypses.
    from ra2tools.adapt import Rebuilder
    bridge = Recorder()
    rb = Rebuilder(db, bridge, {"APOC": 9, "E2": 2})
    rb.tick(snap(100, [], credits=20000, factories=[FactoryState("vehicle", "APOC", 0.5, False)]),
            Counter({"E2": 2, "APOC": 3}))
    assert bridge.calls == []  # the barracks stay idle: two conscripts are the plan


def test_rebuilder_adds_war_factories_with_a_full_bank(db):
    # Live 2026-11-09 (series_v10 game 5) $22k sat unspent through every regroup.
    from ra2tools.adapt import Rebuilder
    yard, weap = obj(1, "NACNST", ME, 60, 20), obj(2, "NAWEAP", ME, 66, 20)
    bridge = Recorder()
    rb = Rebuilder(db, bridge, {"APOC": 8}, factory="NAWEAP")
    rb.tick(snap(100, [yard, weap], credits=3000), Counter())
    assert ("produce", "NAWEAP") not in bridge.calls  # not twice its price to spare
    rb.tick(snap(200, [yard, weap], credits=20000), Counter())
    assert ("produce", "NAWEAP") in bridge.calls and rb._adding is not None
    full = Rebuilder(db, Recorder(), {"APOC": 8}, factory="NAWEAP")
    four = [yard] + [obj(10 + i, "NAWEAP", ME, 66, 20 + 4 * i) for i in range(4)]
    full.tick(snap(100, four, credits=20000), Counter())
    assert ("produce", "NAWEAP") not in full.commander.calls


def test_gather_sends_a_stuck_unit_aside_and_holds_runaways(db):
    """series_v11 game 1: vehicles sat at home for 3800 frames while the infantry ran ahead."""
    from ra2tools.assault import GATHER_LEG, STUCK_FRAMES, Assault
    rec = Recorder()
    a = Assault(db, rec, AI)
    base = [obj(50, "GACNST", AI, 52, 97, 1000, "building")]
    tanks = [obj(i, "APOC", ME, 66, 20 + i, 800, "vehicle") for i in range(1, 5)]
    s = snap(1000, tanks + base + [obj(9, "E2", ME, 66, 26, 125, "infantry")])
    a._gather(s, a.army(s), a.enemies(s))
    rally = a.rally
    assert sum(1 for c in rec.calls if c[0] == "move" and c[2] == rally) == 5
    assert [m[4] for m in a.move_log] == ["ok"] * 5
    # the tanks never move; the conscript walks far ahead of them
    rec.calls.clear()
    f = 1000 + STUCK_FRAMES + 10
    e2 = obj(9, "E2", ME, rally[0], rally[1] - 15, 125, "infantry")
    s = snap(f, tanks + base + [e2])
    a._gather(s, a.army(s), a.enemies(s))
    moves = {c[1]: c[2] for c in rec.calls if c[0] == "move"}
    assert all(moves[i] != rally for i in range(1, 5))                # each tank: a short leg instead
    assert all(math.dist(moves[i], (66, 20 + i)) <= GATHER_LEG + 1 for i in range(1, 5))
    # a leg reached: the next one goes at once, not 300 frames after the last order
    rec.calls.clear()
    f2 = f + 40
    moved = [obj(i, "APOC", ME, *moves[i], 800, "vehicle") for i in range(1, 5)]
    s = snap(f2, moved + base + [e2])
    a._gather(s, a.army(s), a.enemies(s))
    nxt = {c[1]: c[2] for c in rec.calls if c[0] == "move"}
    assert all(math.dist(nxt[i], rally) < math.dist(moves[i], rally) for i in range(1, 5))
    assert moves[9] == (round(e2.x), round(e2.y))                      # the conscript holds


def test_gather_logs_bridge_errors(db):
    from ra2tools.assault import Assault
    from ra2tools.bridge import BridgeError

    class Full(Recorder):
        def move(self, *a):
            raise BridgeError("event queue full")

    a = Assault(db, Full(), AI)
    base = [obj(50, "GACNST", AI, 52, 97, 1000, "building")]
    s = snap(1000, [obj(1, "APOC", ME, 66, 20, 800, "vehicle")] + base)
    a._gather(s, a.army(s), a.enemies(s))
    assert [m[:5] for m in a.move_log] == [(1000, "APOC", *a.rally, "event queue full")]
    assert 1 not in a._ordered_at  # retried on the next tick


def test_reinforcer_does_not_claim_units_made_while_it_was_paused(db):
    # Live 2026-11-10 (series_v12 game 2): it resumed after a regroup and took the rebuilt wave.
    from ra2tools.adapt import Reinforcer
    from ra2tools.params import Calibration
    from ra2tools.problems import CombatSettings
    r = Reinforcer(db, Recorder(), Calibration(speed_to_cells=0.009154), CombatSettings(focus=True), AI,
                   ["APOC"], reserve=10**9)
    tank = lambda a: obj(a, "APOC", ME, 10, 10, db=db)
    r._queued = {"vehicle": "APOC"}
    r.tick(snap(1000, [tank(1)], credits=0))
    r._queued = {"vehicle": "APOC"}
    r.tick(snap(1030, [tank(1), tank(2)], credits=0))  # came out while it watched: its own
    assert r.units == {2}
    r._queued = {"vehicle": "APOC"}
    r.tick(snap(9000, [tank(1), tank(2)] + [tank(a) for a in range(3, 20)], credits=0))  # after a pause
    assert r.units == {2}


def test_gather_waits_for_an_opening(db):
    # 2026-11-10: first waves won only when the AI army at home was small next to ours.
    from ra2tools.assault import Assault
    a = Assault(db, Recorder(), AI, regroup_distance=0, opening_wait=3000)
    base = [obj(50, "GACNST", AI, 52, 97, 1000, "building")]
    s = snap(1000, [obj(1, "APOC", ME, 66, 20, 800, "vehicle")] + base)
    a._gather(s, a.army(s), a.enemies(s))
    rx, ry = a.rally
    ours = [obj(i, "APOC", ME, rx, ry, 800, "vehicle") for i in range(1, 5)]   # 4 x $1750
    grizzlies = [obj(20 + i, "MTNK", AI, 52, 95, 300, "vehicle") for i in range(6)]  # 6 x $700 at home
    s = snap(1100, ours + base + grizzlies)
    assert not a._gather(s, a.army(s), a.enemies(s)) and a.opening is None   # 7000 / 4200 < 2
    away = [obj(20 + i, "MTNK", AI, 70, 30, 300, "vehicle") for i in range(6)]  # its army goes out
    s = snap(1400, ours + base + grizzlies[:2] + away[2:])
    assert a._gather(s, a.army(s), a.enemies(s))
    assert a.opening["reason"] == "ratio" and a.opening["waited"] == 300
    b = Assault(db, Recorder(), AI, regroup_distance=0, opening_wait=3000, rally=a.rally)
    assert not b._gather(snap(1000, ours + base + grizzlies), ours, base + grizzlies)
    assert b._gather(snap(4000, ours + base + grizzlies), ours, base + grizzlies)
    assert b.opening["reason"] == "timeout"


def test_defence_shoots_the_chrono_legionnaire_before_the_tanks(db):
    # Live 2026-11-11 (series_v13 game 3): two of them erased our yard while we shot Grizzlies.
    from ra2tools.assault import Defence
    rec = Recorder()
    d = Defence(db, rec, AI, yard_guard=0)
    yard = obj(1, "NACNST", ME, 10, 10, 1000, "building")
    rhino = obj(2, "HTNK", ME, 14, 10, 400, "vehicle")
    grizzly = obj(30, "MTNK", AI, 15, 11, 300, "vehicle")
    cleg = obj(31, "CLEG", AI, 11, 12, 100, "infantry")
    d.tick(snap(100, [yard, rhino, grizzly]))
    assert ("attack", 2, 30) in rec.calls
    d.tick(snap(130, [yard, rhino, grizzly, cleg]))  # it drops the tank at once
    assert rec.calls[-1] == ("attack", 2, 31)


def test_reinforcer_answers_a_raid_quickly_and_only_while_it_wins(db):
    # Live 2026-11-11 (series_v13 game 3): a raid razed the base while $12k sat unspent.
    from ra2tools.adapt import Reinforcer
    from ra2tools.params import Calibration
    from ra2tools.problems import CombatSettings
    rec = Recorder()
    r = Reinforcer(db, rec, Calibration(speed_to_cells=0.009154), CombatSettings(focus=True), AI,
                   ["HTNK", "E2"], every=600)
    r.tick(snap(1000, [], credits=12000))  # its usual pick vs an empty AI army: nothing
    r.raid, r.defenders = {"MTNK": 3, "E1": 6}, {"E2": 1}
    r.tick(snap(1060, [], credits=12000))  # 60 frames on, not 600: the raid cannot wait
    made = [c[1] for c in rec.calls if c[0] == "produce"]
    assert made and set(made) <= {"HTNK", "E2"}
    calls = len(rec.calls)
    r.defenders = {"HTNK": 8, "E2": 10}  # home already wins: back to its usual pace
    r._queued.clear()
    r.tick(snap(1130, [], credits=12000))
    assert len(rec.calls) == calls


def test_power_reserve_after_the_build_survives_losing_the_largest_plant(db):
    # At departure live: 4 Tesla reactors (600) for 485 drain; one lost slowed production to 80%.
    from ra2tools.steward import Steward
    st = Steward(db, Recorder(), "Russians", garrison=0)
    base = [obj(1, "NACNST", ME, 10, 10, 1000, "building"), obj(2, "NAINDP", ME, 14, 10, 1000, "building"),
            obj(3, "NAREFN", ME, 18, 10, 1000, "building"), obj(4, "NARADR", ME, 22, 10, 1000, "building"),
            obj(5, "NAWEAP", ME, 26, 10, 1000, "building")]
    plants = [obj(10 + i, "NAPOWR", ME, 10 + 3 * i, 20, 750, "building") for i in range(4)]
    # drain 325 without the lab: 3 plants (450 - 150 < 325) need a reserve, 4 do not
    assert st._reserve_plant(base + plants[:3]) == "NAPOWR"        # no battle lab: a Tesla reactor
    assert st._reserve_plant(base + plants) is None
    lab = [obj(9, "NATECH", ME, 30, 10, 1000, "building"), obj(8, "NAHAND", ME, 34, 10, 1000, "building"),
           obj(6, "NAWEAP", ME, 38, 10, 1000, "building"), obj(7, "NAWEAP", ME, 42, 10, 1000, "building")]
    assert st._reserve_plant(base + plants + lab) == "NANRCT"       # 485 drain: 600 - 150 < 485, nuclear
    nuke = [obj(20, "NANRCT", ME, 30, 20, 1000, "building")]
    assert st._reserve_plant(base + plants + lab + nuke) is None    # without it 600 >= 485


class Drops(Recorder):
    """A bridge whose paradrop is charged (SUPERS) and that records SPECIAL."""
    def __init__(self, ready=True):
        super().__init__()
        self.ready = ready

    def supers(self):
        return {"ParaDropSpecial": (self.ready, 0 if self.ready else 900)}


def test_paradrop_defends_a_base_that_falls_without_it(db):
    # Three GIs at our refinery and power plant, one conscript home: the drop wins the fight there
    # (six GIs beat ten conscripts in the sim). The AI yard is guarded, so no raid there.
    from ra2tools.paradrop import Paradrop
    bridge = Drops()
    p = Paradrop(db, bridge)
    objs = [obj(1, "NACNST", ME, 10, 10, 1000, "building"), obj(2, "NAREFN", ME, 16, 10, 900, "building"),
            obj(3, "NAPOWR", ME, 16, 14, 750, "building"), obj(4, "E2", ME, 15, 12, 125, "infantry"),
            obj(50, "GACNST", AI, 90, 90, 1000, "building")] + \
           [obj(30 + i, "MTNK", AI, 95, 90 + i, 300, "vehicle") for i in range(3)] + \
           [obj(10 + i, "E1", AI, 17 + i % 2, 12 + i // 2, 125, "infantry") for i in range(3)]
    best = p.tick(snap(1000, objs))
    assert best is not None and best.kind == "defend" and best.detail["won"]
    assert bridge.calls == [("special", "ParaDropSpecial", best.cell)]


def test_paradrop_holds_a_drop_that_would_only_die_at_the_pillboxes(db):
    # Our army at the AI base wins anyway; conscripts dropped by three pillboxes only die, so hold,
    # and after HOLD_MAX a candidate that is still negative is not fired either.
    from ra2tools.paradrop import HOLD_MAX, Paradrop
    bridge = Drops()
    p = Paradrop(db, bridge)
    objs = [obj(1, "NACNST", ME, 10, 10, 1000, "building")] + \
           [obj(20 + i, "APOC", ME, 80 + i, 80, 800, "vehicle") for i in range(8)] + \
           [obj(50, "GACNST", AI, 86, 84, 1000, "building")] + \
           [obj(60 + i, "GAPILL", AI, 84 + 2 * i, 82, 400, "building") for i in range(3)]
    assert p.tick(snap(1000, objs)) is None
    assert p.tick(snap(1000 + HOLD_MAX + 60, objs)) is None or p.log[-1][3] >= 0
    assert not any(c[0] == "special" for c in bridge.calls) or p.log[-1][3] >= 0


def test_paradrop_waits_for_the_charge(db):
    from ra2tools.paradrop import Paradrop
    bridge = Drops(ready=False)
    p = Paradrop(db, bridge)
    objs = [obj(1, "NACNST", ME, 10, 10, 1000, "building")] + \
           [obj(10 + i, "E1", AI, 12, 12 + i, 125, "infantry") for i in range(6)]
    assert p.tick(snap(1000, objs)) is None and not bridge.calls


def test_paradrop_charged_with_nothing_to_fight_drops_at_home_toward_the_ai(db):
    # Live series_v20 game 4: no raid, army home, every AI building covered: the charge sat unused.
    from ra2tools.paradrop import HOLD_MAX, Paradrop
    bridge = Drops()
    p = Paradrop(db, bridge)
    objs = [obj(1, "NACNST", ME, 10, 10, 1000, "building"), obj(2, "APOC", ME, 12, 12, 800, "vehicle"),
            obj(50, "GACNST", AI, 90, 90, 1000, "building"), obj(51, "GAPILL", AI, 88, 88, 400, "building")]
    assert p.tick(snap(1000, objs)) is None  # hold for a fight first
    best = p.tick(snap(1000 + HOLD_MAX, objs))
    assert best is not None and best.kind == "reserve"
    assert math.dist(best.cell, (10, 10)) <= 9 and best.cell[0] > 10 and best.cell[1] > 10
    away = [o if o.address != 2 else obj(2, "APOC", ME, 60, 60, 800, "vehicle") for o in objs]
    q = Paradrop(db, Drops())
    q.tick(snap(1000, away))
    assert q.tick(snap(1000 + HOLD_MAX, away)) is None  # army out: kept for the assault


def test_steward_reports_a_reserve_drop(db):
    # Live series_v20 game 5: the reserve drop had no 'vs' and the news line crashed execute.py.
    from ra2tools.paradrop import HOLD_MAX, Paradrop
    from ra2tools.steward import Steward
    bridge = Drops()
    st = Steward(db, bridge, "Russians", garrison=0)
    st.paradrop = Paradrop(db, bridge)
    objs = [obj(1, "NACNST", ME, 10, 10, 1000, "building"), obj(2, "APOC", ME, 12, 12, 800, "vehicle"),
            obj(50, "GACNST", AI, 90, 90, 1000, "building"), obj(51, "GAPILL", AI, 88, 88, 400, "building")]
    st.tick(snap(1000, objs))
    st.tick(snap(1000 + HOLD_MAX, objs))
    assert any("傘兵空降 reserve" in line for _, line in st.news)
    assert st.paradrop.dropped["E2"] == 9


def test_defence_crushes_engineers_instead_of_shooting(db):
    # Live 2026-12-18 (amer_mirage game 2): five Soviet engineers walked past four Grizzlies
    # shooting at them and took the Battle Lab.
    from ra2tools.assault import Defence
    rec = Recorder()
    d = Defence(db, rec, AI, yard_guard=0)
    yard = obj(1, "GACNST", ME, 10, 10, 1000, "building")
    grizzly = obj(2, "MTNK", ME, 14, 10, 300, "vehicle")
    eng = obj(31, "SENGINEER", AI, 16, 12, 75, "infantry")
    d.tick(snap(100, [yard, grizzly, eng]))
    assert ("move", 2, (16, 12)) in rec.calls
    assert not any(c[0] == "attack" and c[1] == 2 for c in rec.calls)


def test_air_defence_tower_per_side(db):
    from ra2tools.adapt import AirDefence
    assert AirDefence.tower_for(db, "Americans") == "NASAM"   # Patriot
    assert AirDefence.tower_for(db, "Russians") == "NAFLAK"   # flak cannon


def test_gather_shoots_back_on_the_way(db):
    # Live 2026-12-18 (amer_prism2 game 9): terror drones ate the army on its way to the rally.
    from ra2tools.assault import Assault
    rec = Recorder()
    a = Assault(db, rec, AI)
    base = [obj(50, "NACNST", AI, 52, 97, 1000, "building")]
    tank = obj(1, "MTNK", ME, 64, 30, 300, "vehicle")
    s = snap(1000, [tank] + base)
    a._gather(s, a.army(s), a.enemies(s))
    assert ("move", 1, a.rally) in rec.calls
    rec.calls.clear()
    drone = obj(60, "DRON", AI, 64, 33, 200, "vehicle")
    s = snap(1100, [tank, drone] + base)
    a._gather(s, a.army(s), a.enemies(s))
    assert rec.calls == [("attack", 1, 60)]
    rec.calls.clear()
    s = snap(1200, [tank] + base)          # the drone is dead: on to the rally at once
    a._gather(s, a.army(s), a.enemies(s))
    assert ("move", 1, a.rally) in rec.calls


def test_crusher_far_from_home_is_not_called_back(db):
    # Live 2026-12-18 (amer_mirage game 15): the walk-home order undid the crush order each tick.
    from ra2tools.assault import Defence
    rec = Recorder()
    d = Defence(db, rec, AI, yard_guard=0)
    yard = obj(1, "GACNST", ME, 10, 10, 1000, "building")
    grizzly = obj(2, "MTNK", ME, 10, 26, 300, "vehicle")     # 16 cells out (> return_distance)
    eng = obj(31, "SENGINEER", AI, 10, 30, 75, "infantry")
    d.tick(snap(100, [yard, grizzly, eng]))
    moves = [c for c in rec.calls if c[0] == "move" and c[1] == 2]
    assert moves == [("move", 2, (10, 30))]


def test_rebuilder_spends_a_full_bank_beyond_the_plan(db):
    # Live 2026-12-18 (amer_prism2 game 15): the army was at the plan's counts and $15k sat unspent.
    from ra2tools.adapt import Rebuilder
    r = Rebuilder(db, Recorder(), {"MTNK": 3, "SREF": 4})
    have = Counter({"MTNK": 3, "SREF": 4})
    price = 3 * db.technos["MTNK"].cost + 4 * db.technos["SREF"].cost
    assert r.scale(price - 1, have) == 1
    assert r.scale(price, have) == 2
    assert r.scale(100 * price, have) == 3
    assert r.scale(price, Counter({"MTNK": 3})) == 1   # first the plan's own missing units


def test_gun_reach_counts_from_the_building_edge(db):
    # Live 2026-12-18 (amer_prism2 game 11): 7.1 cells from a garrisoned 4x2 house was "out of reach".
    from ra2tools.assault import Assault, _seg_dist
    a = Assault(db, Recorder(), AI)
    house = obj(50, "CAMIAM01", AI, 50, 50, 1000, "building")
    tank = obj(1, "MTNK", ME, 50, 58, 300, "vehicle")
    assert a._half(house) == 2.0 and a._half(tank) == 0.0
    assert a._under_towers(tank, [house])
    assert _seg_dist((5, 5), (0, 0), (10, 0)) == 5.0 and _seg_dist((15, 0), (0, 0), (10, 0)) == 5.0


def test_gis_dig_in_at_home_and_against_enemies(db):
    # 2026-12-19 (user): the live controllers never deployed GIs, so paratroopers fought with rifles.
    from ra2tools.assault import DIG_IDLE, DIG_QUIET, DIG_TIME, Assault, Defence
    rec = Recorder()
    d = Defence(db, rec, AI, yard_guard=0)
    yard = obj(1, "GACNST", ME, 10, 10, 1000, "building")
    gi = obj(2, "E1", ME, 12, 10, 125, "infantry")
    d.tick(snap(100, [yard, gi]))
    assert not any(c[0] == "deploy" for c in rec.calls)          # not idle long enough yet
    d.tick(snap(100 + DIG_IDLE, [yard, gi]))
    assert ("deploy", 2) in rec.calls                            # idle at home: sandbags up
    rec.calls.clear()
    conscript = obj(30, "E2", AI, 20, 10, 125, "infantry")       # a raider in range of others
    for f in (300, 300 + DIG_QUIET + 10):
        d.tick(snap(f, [yard, gi, conscript]))
    assert rec.calls == [c for c in rec.calls if c[1] != 2]      # dug in at home: never ordered
    assert not any(c[1] == 2 for c in rec.calls)

    # In the attack: a GI walking digs in when an armed enemy is within its deployed range,
    # and takes the sandbags down once nothing has been in reach for DIG_QUIET frames.
    rec = Recorder()
    a = Assault(db, rec, AI, gather_distance=0)
    gi = obj(2, "E1", ME, 40, 40, 125, "infantry")
    base = obj(50, "NACNST", AI, 80, 80, 1000, "building")
    e2 = obj(30, "E2", AI, 45, 40, 125, "infantry")
    a.tick(snap(1000, [gi, base, e2]))
    assert ("deploy", 2) in rec.calls and not any(c[0] == "attack" and c[1] == 2 for c in rec.calls)
    rec.calls.clear()
    a.tick(snap(1000 + DIG_TIME, [gi, base]))                    # the conscript died
    assert rec.calls == []
    a.tick(snap(1000 + DIG_QUIET, [gi, base]))
    assert rec.calls == [("deploy", 2)]                          # sandbags down
    rec.calls.clear()
    a.tick(snap(1000 + DIG_QUIET + DIG_TIME, [gi, base]))
    assert ("attack", 2, 50) in rec.calls                        # commanded again


def test_assault_undeploys_gis_dug_in_while_building(db):
    # Live 2026-12-21 (amer_girush 1): 15 of 19 GIs dug in at home during the build ignored the
    # assault's MOVEs, so 5 tanks and 4 GIs attacked. The assault shares the build Defence's record.
    from ra2tools.assault import DIG_IDLE, DIG_TIME, Assault, Defence
    rec = Recorder()
    d = Defence(db, rec, AI, yard_guard=0)
    yard = obj(1, "GACNST", ME, 10, 10, 1000, "building")
    gi = obj(2, "E1", ME, 12, 10, 125, "infantry")
    base = obj(50, "NACNST", AI, 80, 80, 1000, "building")
    d.tick(snap(100, [yard, gi]))
    d.tick(snap(100 + DIG_IDLE, [yard, gi]))
    assert ("deploy", 2) in rec.calls
    rec.calls.clear()
    a = Assault(db, rec, AI, gather_distance=0)
    a.share_sandbags(d)
    home = Defence(db, rec, AI, only=frozenset({"GACNST"}))
    home.share_sandbags(d)
    home.tick(snap(1000, [yard, gi, base]))                      # the guard does not forget it
    a.tick(snap(1000, [yard, gi, base]))
    assert rec.calls == [("deploy", 2)]                          # sandbags down first
    rec.calls.clear()
    a.tick(snap(1000 + DIG_TIME, [yard, gi, base]))
    assert any(c[1] == 2 and c[0] in ("attack", "move") for c in rec.calls)


def test_loader_puts_passengers_into_empty_ifvs(db):
    # 2026-12-19 (user): an IFV takes the weapon of who rides in it; the plan says "FV+E1".
    from ra2tools.gunner import Loader
    db.add_gunners(["E1", "ENGINEER"])
    rec = Recorder()
    claimed = {9}
    ld = Loader(db, rec, {"FV+E1": 1, "FV+ENGINEER": 1}, claimed=claimed)
    ifv1, ifv2 = obj(1, "FV", ME, 10, 10, 200, "vehicle"), obj(2, "FV", ME, 12, 10, 200, "vehicle")
    gi, held, eng = obj(3, "E1", ME, 11, 12, 125, "infantry"), obj(9, "E1", ME, 10, 11, 125, "infantry"), \
        obj(4, "ENGINEER", ME, 13, 12, 75, "infantry")
    ld.tick(snap(100, [ifv1, ifv2, gi, held, eng]))
    assert ("enter", 3, 1) in rec.calls or ("enter", 3, 2) in rec.calls
    assert not any(c[1] == 9 for c in rec.calls)          # a claimed GI (garrison) is left alone
    assert {3, 4} <= claimed and not ld.done()
    aboard = lambda o: ObjectState(o.address, o.kind, o.type_id, ME, o.health, o.x, o.y, False, False)
    ld.tick(snap(200, [ifv1, ifv2, aboard(gi), held, aboard(eng)]))
    assert ld.done() and sorted(ld.rides.values()) == ["FV+E1", "FV+ENGINEER"]
    assert len(ld.medics()) == 1 and 3 not in claimed
    from ra2tools.assault import Assault
    a = Assault(db, rec, AI, rides=ld.rides)
    medic = next(iter(ld.medics()))
    assert a._techno(obj(medic, "FV", ME, 0, 0, 200, "vehicle")).heal is not None
