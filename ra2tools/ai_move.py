"""Where an AI unit goes next, learned from the live logs (phase 3, thesis/期末_靈活AI模型規劃.md).

The positional tactical sim (tactics.py) in free mode had the AI's units only chase what came near
their weapon range: with the AI's positions forced from the log the held-out AI-loss R² was 0.69,
moving on their own 0.51 (2026-11-13). Hand rules do worse than standing still: "go straight for
our nearest unit" R² -3.1, "keep the last velocity" 0.48; LightGBM on the features below 0.80
(validated by game; 80% of AI units don't move in 5 s, the rules send them all off).

One prediction: an AI unit's displacement (dx, dy) in cells over the next HORIZON frames, from
  - what it is: air / infantry, speed, weapon range, health share
  - its velocity: displacement over the last HORIZON frames
  - where we are: vectors to our nearest object, our nearest unit, our buildings' centre; how many
    of our objects within 10 cells
  - where home is: vector to the AI's buildings' centre
The same `features` is used to build the training rows (tools/train_ai_move.py) and in the sim.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

HORIZON = 105      # frames: 5 logged snapshots
JUMP = 25.0        # cells in HORIZON frames: chronoshifted / dropped / unloaded, not movement
NEAR = 10.0
FEATURES = ["air", "inf", "speed", "rng", "hp", "vx", "vy", "ex", "ey", "ed", "ux", "uy", "ud",
            "bx", "by", "hx", "hy", "n_near"]
MODEL_DIR = Path(__file__).resolve().parent.parent / "models" / "ai_move"


def features(pos: np.ndarray, vel: np.ndarray, static: np.ndarray, hp: np.ndarray,
             ours: np.ndarray, ours_building: np.ndarray, ai_buildings: np.ndarray) -> np.ndarray:
    """Rows of FEATURES for AI units.

    pos, vel      (n, 2) position, displacement over the last HORIZON frames
    static        (n, 4) air, infantry, Techno.speed, longest weapon range
    hp            (n,)   health / strength
    ours          (m, 2) our objects on the map; ours_building (m,) which are buildings
    ai_buildings  (k, 2) the AI's buildings"""
    n = len(pos)
    out = np.zeros((n, len(FEATURES)))
    if n == 0:
        return out
    out[:, 0:4] = static
    out[:, 4] = hp
    out[:, 5:7] = vel
    if len(ours):
        rel = ours[None, :, :] - pos[:, None, :]                 # (n, m, 2)
        d = np.hypot(rel[..., 0], rel[..., 1])
        i = d.argmin(axis=1)
        ar = np.arange(n)
        out[:, 7:9] = rel[ar, i]
        out[:, 9] = d[ar, i]
        du = np.where(ours_building[None, :], np.inf, d)
        iu = du.argmin(axis=1)
        unit = np.isfinite(du[ar, iu])
        out[:, 10:12] = np.where(unit[:, None], rel[ar, iu], 0.0)
        out[:, 12] = np.where(unit, du[ar, iu], 999.0)
        centre = ours[ours_building].mean(axis=0) if ours_building.any() else ours.mean(axis=0)
        out[:, 13:15] = centre - pos
        out[:, 17] = (d <= NEAR).sum(axis=1)
    else:
        out[:, 9] = out[:, 12] = 999.0
    if len(ai_buildings):
        out[:, 15:17] = ai_buildings.mean(axis=0) - pos
    return out


def static_of(t) -> list[float]:
    """The constant features of a gamedata.Techno."""
    return [float(t.is_air), float(t.kind == "infantry"), float(t.speed),
            max((w.range for w in t.combat_weapons), default=0.0)]


def moves(t) -> bool:
    """AI objects the model drives: mobile combat units (not buildings or harvesters)."""
    return t is not None and t.kind != "building" and not t.harvester and bool(t.speed)


class AIMover:
    """Loads models/ai_move/{dx,dy}.txt."""

    def __init__(self, model_dir: Path | str = MODEL_DIR):
        import lightgbm as lgb
        d = Path(model_dir)
        self.dx = lgb.Booster(model_file=str(d / "dx.txt"))
        self.dy = lgb.Booster(model_file=str(d / "dy.txt"))

    def predict(self, x: np.ndarray) -> np.ndarray:
        if len(x) == 0:
            return np.zeros((0, 2))
        return np.stack([self.dx.predict(x), self.dy.predict(x)], axis=1)
