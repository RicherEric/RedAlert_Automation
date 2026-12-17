"""Unit data for a matchup, from rulesmd.ini: what each side can build and how the simulator sees it.

    .venv\\Scripts\\python.exe tools\\unit_table.py --side Americans --enemy Russians --out docs\\units_americans_vs_russians.md

Lists, for each country, every land/air unit and armed building it can build (buildable_closure:
techlevel, owners, prerequisites; no navy, no stolen tech), with cost, build time at one factory,
strength, armor, speed, weapons, prerequisites and whether ra2tools.combat models it. Then a
counter table: our units against the enemy's, as a rough single-target figure (no splash, no
range, no armor-piercing tricks): how many seconds $1000 of our unit takes to kill $1000 of theirs.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from ra2opt import load_db  # noqa: E402
from ra2tools.params import Calibration  # noqa: E402
from ra2tools.rules import ARMOR_TYPES  # noqa: E402

ARMOR_ZH = {"none": "無", "flak": "防空", "plate": "重步兵", "light": "輕", "medium": "中", "heavy": "重",
            "wood": "木", "steel": "鋼", "concrete": "混凝土", "special_1": "特1", "special_2": "特2"}
KIND_ZH = {"infantry": "步兵", "vehicle": "車輛", "aircraft": "飛機", "building": "建築"}
FPS = 15.0  # logic frames per second at the test speed (calibration fps)
RELOAD = Calibration().aircraft_reload_frames  # Ammo= aircraft fly home to rearm, as ra2tools.combat
# What ra2tools.combat leaves out for these units (its docstring: no mind control, chrono, ...).
MISSING = {
    "FV": "IFV 換乘員換武器（只算預設飛彈）",
    "MGTK": "偽裝成樹",
    "CLEG": "超時空抹除",
    "SPY": "滲透建築",
    "ENGINEER": "佔領建築",
    "SENGINEER": "佔領建築",
    "TANY": "C4 炸建築（只算對車輛）",
    "GGI": "部署後才有長射程",
    "E1": "部署後火力變強",
    "SREF": "光稜折射打多個目標（只算單發加濺射）",
    "MIND": "心靈控制",
    "YURI": "心靈控制",
    "DRON": "寄生（近似）",
    "IVAN": "炸彈（近似）",
    "BORIS": "呼叫空襲（近似）",
    "V3": "V3 飛彈（近似）",
    "ZEP": "飛得慢、炸彈",
    "NAIRON": "鐵幕",
    "NAMISL": "核彈",
    "GACSPH": "超時空傳送",
    "GAWEAT": "閃電風暴",
    "SNIPE": "狙擊（只對步兵）",
    "NACLON": "複製兵",
    "GAGAP": "裂縫產生器",
    "NAPSIS": "雷達偵測",
}


def weapon_text(w) -> str:
    tgt = "/".join(x for x, ok in (("地", w.ag), ("空", w.aa)) if ok) or "-"
    burst = f"×{w.burst}" if w.burst > 1 else ""
    splash = f"，濺射 {w.cell_spread:g} 格" if w.cell_spread > 0 else ""
    note = f"（{w.approx}）" if w.approx else ""
    return f"{w.damage:g}{burst} / 每 {w.rof} 幀，射程 {w.range:g}，打{tgt}{splash}{note}"


def sim_status(t) -> str:
    if t.weapons and not t.combat_weapons:
        return "✗ 武器不支援：" + ", ".join(w.unsupported or "傷害≤1" for w in t.weapons)
    if not t.weapons:
        return "－ 沒有武器"
    return "○ 近似" if any(w.approx for w in t.combat_weapons) else "✓"


def units_of(db, country: str) -> list:
    pool = db.buildable_closure(country)
    out = []
    for tid in pool:
        t = db.technos[tid]
        if t.naval or t.requires_stolen_tech or t.harvester or tid.endswith("MCV") or t.cost <= 0:
            continue
        if t.kind == "building" and not t.weapons:
            continue  # production / economy buildings: not part of a fight
        out.append(t)
    order = {"infantry": 0, "vehicle": 1, "aircraft": 2, "building": 3}
    return sorted(out, key=lambda t: (order[t.kind], t.cost, t.id))


def table(db, country: str) -> list[str]:
    rows = [f"| 單位 | 種類 | $ | 建造秒 | 血量 | 裝甲 | 速度 | 武器（傷害 / 冷卻、射程） | 前置 | 模擬器 | 模擬器沒做的 |",
            "|---|---|---:|---:|---:|---|---:|---|---|---|---|"]
    for t in units_of(db, country):
        ws = "<br>".join(weapon_text(w) for w in t.combat_weapons) or "-"
        if t.ammo > 0:
            ws += f"<br>彈藥 {t.ammo} 發，打完回機場裝彈（模擬器算 {RELOAD:g} 幀）"
        pre = ", ".join(t.prerequisites) or "-"
        secs = db.build_frames(t) / FPS
        speed = "-" if t.kind == "building" else str(t.speed)
        kind = f"飛行{KIND_ZH[t.kind]}" if t.flies and t.kind != "aircraft" else KIND_ZH[t.kind]
        rows.append(f"| {t.name}（{t.id}） | {kind} | {t.cost} | {secs:.0f} | {t.strength} | "
                    f"{ARMOR_ZH[ARMOR_TYPES[t.armor]]} | {speed} | {ws} | {pre} | {sim_status(t)} | {MISSING.get(t.id, '')} |")
    return rows


def kill_seconds(a, b) -> float | None:
    """Seconds $1000 of `a` needs to kill $1000 of `b`, best single weapon, no splash or range."""
    best = 0.0
    for w in a.combat_weapons:
        if (b.is_air and not w.aa) or (not b.is_air and not w.ag):
            continue
        cycle = w.rof
        if a.ammo > 0:  # fires its ammo, then a round trip to rearm (the Harrier: 1 missile)
            cycle = (a.ammo * w.rof + RELOAD) / a.ammo
        dps = w.damage * w.burst * w.verses[b.armor] / cycle * FPS  # one unit's damage per second
        best = max(best, dps)
    if best <= 0 or a.cost <= 0 or b.cost <= 0:
        return None
    return (1000 / b.cost * b.strength) / (best * 1000 / a.cost)


def counters(db, ours: list, theirs: list, corner: str = "我方 ＼ 敵方") -> list[str]:
    head = f"| {corner} | " + " | ".join(f"{t.name}" for t in theirs) + " |"
    rows = [head, "|---|" + "---:|" * len(theirs)]
    for a in ours:
        cells = []
        for b in theirs:
            s = kill_seconds(a, b)
            cells.append("—" if s is None else f"{s:.0f}")
        rows.append(f"| {a.name}（{a.id}） | " + " | ".join(cells) + " |")
    return rows


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--side", default="Americans")
    ap.add_argument("--enemy", default="Russians")
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    db = load_db()
    ours = units_of(db, args.side)
    theirs = units_of(db, args.enemy)
    armed = lambda ts: [t for t in ts if t.combat_weapons]
    lines = [f"# 兵種資料：{args.side}（我的 AI）對 {args.enemy}（電腦）", "",
             "資料來源：`data/rulesmd.ini`（`tools/unit_table.py` 產生）。建造秒是一座工廠、沒有加成，"
             f"以每秒 {FPS:g} 幀換算。模擬器欄：✓ 照規則檔模擬，○ 用簡化的武器代替，✗ 模擬器不會讓它出手，"
             "－ 沒有武器。", "",
             f"## {args.side} 能蓋的單位和防禦建築", "", *table(db, args.side), "",
             f"## {args.enemy} 能蓋的單位和防禦建築", "", *table(db, args.enemy), "",
             "## 相剋表（粗估）", "",
             "$1000 的我方單位打掉 $1000 敵方單位要幾秒，越小越好；只看單一目標的每秒傷害 × 裝甲倍率，"
             "不算濺射、射程、走位、升級、坦克輾壓步兵，也不算模擬器不支援的武器；步兵取部署後的武器（美國大兵、重裝大兵）；"
             f"飛機算上回機場裝彈（{RELOAD:g} 幀）；— 表示打不到（例如不能對空）。", "",
             *counters(db, armed(ours), armed(theirs)), "",
             "## 反過來：敵方打我方", "", "$1000 的敵方單位打掉 $1000 我方單位要幾秒，算法同上。", "", *counters(db, armed(theirs), armed(ours), "敵方 ＼ 我方"), ""]
    text = "\n".join(lines)
    if args.out:
        args.out.write_text(text, encoding="utf-8")
        print(f"已存到 {args.out}（我方 {len(ours)} 種，敵方 {len(theirs)} 種）")
    else:
        print(text)


if __name__ == "__main__":
    main()
