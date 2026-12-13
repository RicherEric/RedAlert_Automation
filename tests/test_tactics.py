"""Positional tactical sim: Lightning Storms (events and their inference from a log)."""
from pathlib import Path
from types import SimpleNamespace

import pytest

from ra2tools.gamedata import GameData
from ra2tools.memory import ObjectState
from ra2tools.tactics import Skirmish, Storm, TacticsParams, find_storms

DATA = Path(__file__).parent.parent / "data"
pytestmark = pytest.mark.skipif(not (DATA / "rulesmd.ini").exists(), reason="run extract.py first")
ME, AI = 0, 1


@pytest.fixture(scope="module")
def db():
    return GameData.load(DATA)


def obj(addr, tid, owner, x, y, hp=None, kind="building", db=None):
    return ObjectState(addr, kind, tid, owner, hp if hp is not None else db.technos[tid].strength, x, y, True, False)


def base(db):
    """Our factory at the storm's centre, a power plant at the edge, a refinery far away; the AI's
    Weather Controller far off."""
    return [obj(1, "NAWEAP", ME, 60, 20, db=db), obj(2, "NAPOWR", ME, 64, 20, db=db),
            obj(3, "NAREFN", ME, 80, 20, db=db), obj(9, "GAWEAT", AI, 140, 140, db=db)]


def test_storm_hits_hardest_at_its_centre(db):
    sk = Skirmish(db, base(db), ME, AI, storms=[Storm(60, 20, 0, 180)])
    sk.run(210)
    lost = {o.type_id: sk.hp0[i] - sk.hp[i] for i, o in enumerate(sk.objs)}
    assert lost["NAWEAP"] > lost["NAPOWR"] > 0
    assert lost["NAREFN"] == 0 and lost["GAWEAT"] == 0
    assert sk.value_lost()[0] > 1000


def test_no_storm_no_damage(db):
    sk = Skirmish(db, base(db), ME, AI)
    sk.run(210)
    assert sk.value_lost() == (0.0, 0.0)


def test_storm_outside_its_frames_does_nothing(db):
    sk = Skirmish(db, base(db), ME, AI, storms=[Storm(60, 20, 400, 580)])
    sk.run(210)
    assert sk.value_lost() == (0.0, 0.0)


def test_find_storms_from_unexplained_damage(db):
    """Our base loses hp with no AI weapon anywhere near: a storm there, at those frames."""
    snaps = []
    for k in range(12):
        hp = db.technos["NAWEAP"].strength - 250 * min(max(k - 3, 0), 7)  # one bolt a step, k = 4..10
        snaps.append(SimpleNamespace(frame=1000 + 21 * k, objects=[
            obj(1, "NAWEAP", ME, 60, 20, hp=max(hp, 1), db=db), obj(9, "GAWEAT", AI, 140, 140, db=db)]))
    storms = find_storms(db, snaps, ME, AI)
    assert len(storms) == 1
    x, y, a, b = storms[0]
    assert (round(x), round(y)) == (60, 20) and 1000 + 21 * 3 <= a + 21 and b <= 1000 + 21 * 10


def test_damage_next_to_an_ai_unit_is_not_a_storm(db):
    snaps = []
    for k in range(6):
        snaps.append(SimpleNamespace(frame=21 * k, objects=[
            obj(1, "NAWEAP", ME, 60, 20, hp=db.technos["NAWEAP"].strength - 200 * k, db=db),
            obj(9, "GAWEAT", AI, 140, 140, db=db), obj(10, "MTNK", AI, 62, 20, kind="vehicle", db=db)]))
    assert find_storms(db, snaps, ME, AI) == []


def test_a_second_burst_before_the_recharge_is_not_a_storm(db):
    """Storms come a recharge (RechargeTime) apart: a burst 2000 frames later is something else."""
    snaps, hp = [], db.technos["NAWEAP"].strength
    for k in range(120):
        if k in (5, 6, 100, 101):
            hp -= 250
        snaps.append(SimpleNamespace(frame=21 * k, objects=[
            obj(1, "NAWEAP", ME, 60, 20, hp=hp, db=db), obj(9, "GAWEAT", AI, 140, 140, db=db)]))
    assert len(find_storms(db, snaps, ME, AI)) == 1


def test_a_harrier_fires_once_then_rearms(db):
    """Ammo=1: one missile, then it flies home; it must not fire every ROF (10 frames)."""
    objs = [obj(1, "NAPOWR", ME, 60, 20, db=db), obj(2, "ORCA", AI, 61, 20, kind="aircraft", db=db)]
    sk = Skirmish(db, objs, ME, AI)
    sk.run(210)
    i = next(i for i, o in enumerate(sk.objs) if o.type_id == "NAPOWR")
    one = db.technos["ORCA"].weapons[0].damage
    assert 0 < sk.hp0[i] - sk.hp[i] <= one * 1.01


def test_a_garrisoned_building_shoots(db):
    """A civilian building the AI owns has infantry inside: it fires at our infantry next to it."""
    objs = [obj(1, "CASTL02", AI, 60, 20, db=db), obj(2, "E2", ME, 63, 20, kind="infantry", db=db)]
    sk = Skirmish(db, objs, ME, AI)
    sk.run(210)
    assert sk.value_lost()[0] > 0
    empty = Skirmish(db, objs, ME, AI, params=TacticsParams(garrison=0.0))
    empty.run(210)
    assert empty.value_lost()[0] == 0


def test_tanya_blows_up_a_building_and_a_tank(db):
    objs = [obj(1, "NAPOWR", ME, 60, 20, db=db), obj(2, "TANY", AI, 61, 20, kind="infantry", db=db)]
    sk = Skirmish(db, objs, ME, AI, params=TacticsParams(ai_damage=1.0))
    sk.run(42)
    assert not sk.alive[next(i for i, o in enumerate(sk.objs) if o.type_id == "NAPOWR")]
    # YR C4 takes tanks too: live series_v20 game 6 Tanya blew up Apocalypses at full health.
    tank = Skirmish(db, [obj(1, "APOC", ME, 60, 20, kind="vehicle", db=db), objs[1]], ME, AI,
                    params=TacticsParams(ai_damage=1.0, our_damage=0.0))
    tank.run(42)
    assert not tank.alive[0]


def test_a_chrono_legionnaire_erases_an_apocalypse(db):
    """Temporal: Damage every frame until the target's Strength is gone (800 / 8 = 100 frames)."""
    objs = [obj(1, "APOC", ME, 60, 20, kind="vehicle", db=db), obj(2, "CLEG", AI, 63, 20, kind="infantry", db=db)]
    sk = Skirmish(db, objs, ME, AI, params=TacticsParams(ai_damage=1.0, our_damage=0.0))
    sk.run(84)
    assert sk.alive[0]
    sk.run(147)
    assert not sk.alive[next(i for i, o in enumerate(sk.objs) if o.type_id == "APOC")]


def test_the_ai_repairs_its_buildings_ours_do_not_heal(db):
    """RepairStep 8 hp every RepairRate 0.016 minutes (~14 frames): ~350 hp in 30 s, AI buildings only."""
    objs = [obj(1, "GAPOWR", AI, 60, 20, hp=300, db=db), obj(2, "NAPOWR", ME, 90, 90, hp=300, db=db)]
    sk = Skirmish(db, objs, ME, AI, params=TacticsParams(ai_repair=1.0))
    sk.run(630)
    hp = {o.type_id: sk.hp[i] for i, o in enumerate(sk.objs)}
    assert 600 <= hp["GAPOWR"] <= 700 and hp["NAPOWR"] == 300


def test_attack_move_stops_to_fight_move_walks_past(db):
    """A tank sent past an enemy tank: on attack-move it fights it, on a plain move it drives on."""
    def run(order):
        objs = [obj(1, "HTNK", ME, 40, 20, kind="vehicle", db=db), obj(2, "MTNK", AI, 50, 24, kind="vehicle", db=db)]
        sk = Skirmish(db, objs, ME, AI, params=TacticsParams(ai_damage=0.0, our_damage=1.0, ai_chase=0.0))
        getattr(sk, order)(1, (90, 20))
        sk.run(420)
        return sk.value_lost()[1], sk.pos[0, 0]
    fought, x_fought = run("attack_move")
    passed, x_passed = run("move")
    assert fought > passed and x_passed > x_fought


def test_clone_is_independent(db):
    objs = [obj(1, "HTNK", ME, 40, 20, kind="vehicle", db=db), obj(2, "GAPOWR", AI, 44, 20, db=db)]
    sk = Skirmish(db, objs, ME, AI, params=TacticsParams(ai_damage=0.0, our_damage=1.0))
    c = sk.clone()
    c.run(300)
    assert c.value_lost()[1] > 0 and sk.value_lost() == (0.0, 0.0) and sk.frame == 0


def test_focus_goes_past_the_nearest_enemy(db):
    """Told to hit the barracks, the tank drives past the power plant next to it."""
    objs = [obj(1, "HTNK", ME, 40, 20, kind="vehicle", db=db), obj(2, "GAPOWR", AI, 43, 20, db=db),
            obj(3, "GAPILE", AI, 55, 20, db=db)]
    sk = Skirmish(db, objs, ME, AI, params=TacticsParams(ai_damage=0.0, our_damage=1.0))
    sk.focus(1, [3])
    sk.run(210)
    hp = dict(zip([o.address for o in sk.objs], sk.hp))
    assert hp[2] == db.technos["GAPOWR"].strength and hp[3] < db.technos["GAPILE"].strength


def test_planner_tries_rule_groups_and_pulling_back(db):
    from ra2tools.tactic_planner import Planner
    objs = [obj(1, "HTNK", ME, 40, 20, kind="vehicle", db=db), obj(2, "HTNK", ME, 41, 21, kind="vehicle", db=db),
            obj(5, "NACNST", ME, 10, 20, db=db),
            obj(3, "GAPOWR", AI, 46, 20, db=db), obj(4, "GAPILE", AI, 60, 30, db=db)]
    sk = Skirmish(db, objs, ME, AI, params=TacticsParams(ai_damage=0.0, our_damage=1.0))
    p = Planner(db, horizon=210)
    choice = p.decide(sk, [1, 2])
    assert {"rule", "back"} <= set(p.last) and len(p.last) == 4    # rule, two groups, back
    assert choice.kind != "back" and p.last[choice.label] == max(p.last.values()) > 0
    assert sk.frame == 0 and sk.value_lost() == (0.0, 0.0)          # trying left the world alone


def test_win_value_snapshot_follows_the_sim(db):
    """The sim's state back into a Snapshot: hurt objects updated, dead ones gone, objects the sim
    does not hold (off the map) kept as they were."""
    from ra2tools.memory import Snapshot
    from ra2tools.tactic_planner import WinValue
    objs = [obj(1, "HTNK", ME, 40, 20, kind="vehicle", db=db), obj(2, "GAPOWR", AI, 44, 20, db=db)]
    inside = ObjectState(7, "infantry", "E2", ME, 125, 0, 0, False, False)
    base = Snapshot(0.0, 1000, 60, ME, [], objs + [inside])
    sk = Skirmish(db, objs, ME, AI, params=TacticsParams(ai_damage=0.0, our_damage=1.0))
    sk.focus(1, [2])
    sk.run(840)
    snap = WinValue.snapshot(sk, base)
    by = {o.address: o for o in snap.objects}
    assert snap.frame == 1000 + sk.frame and 7 in by and by[7] is inside
    assert by[2].health == int(sk.hp[1]) < db.technos["GAPOWR"].strength
    sk.alive[1] = False
    assert 2 not in {o.address for o in WinValue.snapshot(sk, base).objects}


def test_squads_split_by_role_and_choose_apart(db):
    from ra2tools.tactic_planner import Planner
    objs = [obj(1, "HTNK", ME, 40, 20, kind="vehicle", db=db), obj(2, "V3", ME, 30, 20, kind="vehicle", db=db),
            obj(3, "ZEP", ME, 38, 22, kind="aircraft", db=db), obj(5, "NACNST", ME, 10, 20, db=db),
            obj(4, "GAPOWR", AI, 46, 20, db=db)]
    sk = Skirmish(db, objs, ME, AI, params=TacticsParams(ai_damage=0.0, our_damage=1.0))
    p = Planner(db, horizon=105)
    squads = p.split(sk, [1, 2, 3])
    assert squads == {"air": [3], "artillery": [2], "ground": [1]}
    choice = p.decide_squads(sk, squads)
    assert set(choice) == set(squads) == set(p.last) and sk.frame == 0


def test_sequence_shoots_back_first_then_the_order(db):
    """Sent at a far barracks, the tank first kills the Chrono Legionnaire erasing it."""
    objs = [obj(1, "HTNK", ME, 40, 20, kind="vehicle", db=db), obj(2, "CLEG", AI, 43, 20, kind="infantry", db=db),
            obj(3, "GAPILE", AI, 55, 20, db=db), obj(4, "GAPOWR", AI, 47, 26, db=db)]
    sk = Skirmish(db, objs, ME, AI, params=TacticsParams(ai_damage=1.0, our_damage=1.0, ai_chase=0.0))
    sk.sequence(1, [[3], [4]])
    sk.run(105)
    hp = dict(zip([o.address for o in sk.objs], sk.hp))
    assert hp[2] < db.technos["CLEG"].strength and hp[3] == db.technos["GAPILE"].strength


def test_attack_order_falls_back_to_the_rule_unless_clearly_better(db):
    from ra2tools.tactic_planner import Planner
    objs = [obj(1, "HTNK", ME, 40, 20, kind="vehicle", db=db), obj(2, "HTNK", ME, 41, 21, kind="vehicle", db=db),
            obj(3, "GAPOWR", AI, 46, 20, db=db), obj(4, "GAPILE", AI, 70, 40, db=db)]
    sk = Skirmish(db, objs, ME, AI, params=TacticsParams(ai_damage=0.0, our_damage=1.0))
    p = Planner(db, order_horizon=420, margin=1e9)
    name, order = p.decide_order(sk, [1, 2])
    assert name == "rule" and order == [] and "near" in p.last and sk.frame == 0
    p = Planner(db, order_horizon=420, margin=-1e9)   # any order beats the rule
    name, order = p.decide_order(sk, [1, 2])
    assert name != "rule" and {a for g in order for a in g.members} == {3, 4}


def test_the_rule_sees_chrono_legionnaires_and_garrisons(db):
    from ra2tools.assault import Assault
    a = Assault(db, None, AI)
    apoc = obj(1, "APOC", ME, 0, 0, kind="vehicle", db=db)
    cleg = obj(2, "CLEG", AI, 3, 0, kind="infantry", db=db)
    castle, neutral = obj(3, "CASTL02", AI, 5, 0, db=db), obj(4, "CASTL02", 7, 5, 0, db=db)
    assert a._armed(cleg) and a._range(cleg, apoc) > 0 and a._dps(cleg, apoc) > 0
    assert a._armed(castle) and a._range(castle, apoc) > 0 and not a._armed(neutral)
