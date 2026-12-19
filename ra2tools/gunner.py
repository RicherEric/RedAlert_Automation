"""Putting passengers into our IFVs (2026-12-19, user): an IFV takes the weapon of the infantry
riding in it (GameData.add_gunners): a GI's machine gun against conscripts, a Guardian GI's
launcher against tanks, an engineer's repair gun. A plan names them "FV+E1" and so on; the
build makes the two parts and this Loader sends an idle passenger of the right kind into an
empty IFV nearby (ENTER) until the plan's count of each is aboard. The GIs need not be built:
the start army's and the paratroopers' do as well (the build model counts those as built).

The snapshot shows a loaded IFV as a plain FV, so the Loader keeps who rides where (`rides`:
IFV address -> "FV+E1"); the controllers use it for the IFV's weapon (Assault.rides), and the
repair IFVs (`medics`) follow the army instead of being sent at enemies."""
from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass, field

from .bridge import BridgeError
from .gamedata import GameData
from .memory import Snapshot

BOARD_RADIUS = 25.0   # cells: a passenger only walks to an IFV this close
BOARD_TIMEOUT = 900   # frames: a passenger not aboard by then is let go (the IFV is free again)
REORDER = 300         # frames between ENTER orders to the same passenger


@dataclass
class Loader:
    db: GameData
    commander: object                   # Bridge: enter(unit, target)
    plan: dict[str, int]                # "FV+E1" -> how many to keep loaded
    claimed: set = field(default_factory=set)   # units other controllers leave alone (Steward.claimed)
    rides: dict[int, str] = field(default_factory=dict)       # IFV address -> its variant id
    boarding: dict[int, tuple] = field(default_factory=dict)  # passenger -> (IFV, variant, first order frame, last order frame)
    log: list = field(default_factory=list)                   # (frame, variant, "order" | "aboard" | "gave up", passenger, IFV)

    def medics(self) -> set:
        """Our IFVs carrying a repair gun."""
        return {a for a, v in self.rides.items() if self.db.technos[v].heal is not None}

    def done(self) -> bool:
        have = Counter(self.rides.values())
        return all(have[v] >= n for v, n in self.plan.items())

    def tick(self, snap: Snapshot) -> None:
        me = snap.player_index
        ours = {o.address: o for o in snap.objects if o.owner == me and o.health > 0}
        on_map = {a: o for a, o in ours.items() if o.on_map}
        for a in [a for a in self.rides if a not in on_map]:
            self.rides.pop(a)  # destroyed (its passenger, if alive, is on foot again)
        for p, (ifv, v, first, last) in list(self.boarding.items()):
            if ifv not in on_map:
                self.boarding.pop(p)
                self.claimed.discard(p)
            elif p not in on_map:  # inside: off the map (or gone from the list)
                self.boarding.pop(p)
                self.claimed.discard(p)
                self.rides[ifv] = v
                self.log.append((snap.frame, v, "aboard", p, ifv))
            elif snap.frame - first >= BOARD_TIMEOUT:
                self.boarding.pop(p)
                self.claimed.discard(p)
                self.log.append((snap.frame, v, "gave up", p, ifv))
            elif snap.frame - last >= REORDER:
                if self._enter(snap, p, ifv, v):
                    self.boarding[p] = (ifv, v, first, snap.frame)
        busy_ifv = set(self.rides) | {b[0] for b in self.boarding.values()}
        have = Counter(self.rides.values()) + Counter(b[1] for b in self.boarding.values())
        for v, n in self.plan.items():
            tech = self.db.technos[v]
            for _ in range(n - have[v]):
                empty = [o for o in on_map.values() if o.type_id == tech.carrier and o.address not in busy_ifv]
                walkers = [o for o in on_map.values() if o.type_id == tech.passenger and o.address not in self.claimed
                           and o.address not in self.boarding]
                pairs = [(math.dist((i.x, i.y), (w.x, w.y)), i, w) for i in empty for w in walkers]
                pairs = [p for p in pairs if p[0] <= BOARD_RADIUS]
                if not pairs:
                    break
                _, ifv, walker = min(pairs, key=lambda p: p[0])
                if not self._enter(snap, walker.address, ifv.address, v):
                    break
                self.boarding[walker.address] = (ifv.address, v, snap.frame, snap.frame)
                self.claimed.add(walker.address)
                busy_ifv.add(ifv.address)

    def _enter(self, snap: Snapshot, passenger: int, ifv: int, v: str) -> bool:
        try:
            self.commander.enter(passenger, ifv)
        except BridgeError:
            return False
        self.log.append((snap.frame, v, "order", passenger, ifv))
        return True
