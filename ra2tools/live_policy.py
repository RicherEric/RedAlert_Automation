"""Play a build task live with the trained policy: every empty queue asks the model on the spot.

Same job tracking, placement and MCV deploy as BuildExecutor, but instead of a fixed sequence each
idle production queue builds an EconomyState from the memory snapshot (state_from_snapshot), masks
the legal items with the same rules as BuildEnv and lets the policy choose. A WAIT holds that queue
until something finishes, or for one step when nothing is building, as in training. Frames are counted from the MCV deploy order, like the
simulation's frame 0. Units the skirmish starts with (tanks, infantry) are left out of the
model's state and the target count, since every simulated game starts with just the MCV.
"""
from __future__ import annotations

import time
from collections import Counter
from dataclasses import dataclass, field

from .bridge import BridgeError
from .env import MCVS, WAIT, BuildEnv, Observation, state_from_snapshot
from .executor import CATEGORIES, BuildExecutor, _Job
from .memory import Snapshot

VANISHED = 3  # units of a type finished in a row without one reaching the map: stop ordering it
UNPLACEABLE = 3000  # frames a building cancelled for want of room is not ordered again
# Safety net, whatever the cause: no progress for this long ends the stage (the next one, or the
# build). Progress is a target item still needed, or a building type we never had (a tech step).
# Live series_v20 game 2 (a 4th engineer that could not be built) and game 3 (paradropped
# conscripts the count did not see) each stalled a stage for 10000+ frames, each for a new reason.
STALL_FRAMES = 3000
FORCE_SHARE = 0.7  # the last stage is only forced with this share of its value built
MAX_FACTORIES = 3   # per queue: the retrained model (2026-11-08) uses 3 for a $47k army; live it built 4 for $35k


@dataclass
class PolicyExecutor(BuildExecutor):
    env: BuildEnv | None = None
    policy: object = None          # BuildPolicy (anything with act(env, obs, weights))
    weights: dict = field(default_factory=lambda: {"frames": 1.0, "spent": 0.0})
    decisions: list[dict] = field(default_factory=list)  # every model call: frame, queue, choice, ms
    spent: float = 0.0
    _snap: Snapshot | None = None
    _waiting: set = field(default_factory=set)
    _woke: int = -10**9
    army: Counter = field(default_factory=Counter)  # starting units, not ours to count
    hidden: Counter = field(default_factory=Counter)  # ours but off the map (Steward.inside)
    # Targets after the current ones (execute.py --early): the early defence first, then all.
    then: dict | None = None
    cancelled: dict = field(default_factory=dict)  # building -> frame it was cancelled unplaced
    gifts: Counter = field(default_factory=Counter)  # units we got without building (paradrops)
    stall_frames: int = STALL_FRAMES
    forced: list = field(default_factory=list)     # (frame, stage targets, reason) per forced end
    _forced_done: bool = False
    _progress: tuple | None = None
    _progress_at: int = 0

    @property
    def targets(self) -> dict[str, int]:
        return self.env.targets

    def _have(self) -> Counter:
        """Per type: what we finished or what we have now, the larger. Count what we finished, not
        only what stands: units lost defending are not rebuilt before the attack (live 2026-11-03:
        replacing dead HTKs held it back 10000+ frames). What stands counts too: units we got
        without building them. Paradrops (gifts) count as built: live series_v20 game 3 they gave
        14 conscripts, the build count stayed at 6 of 7 and the stage never ended; what stood did
        not show it either, as the 12 starting conscripts are taken off (army)."""
        built = self._built()
        have = Counter(self.owned(self._snap)) + self.hidden - self.army
        return Counter({t: max(built[t], have[t]) for t in set(built) | set(have)})

    def _built(self) -> Counter:
        built = Counter(t for _, k, t in self.events if k == "done")
        # A refinery's free harvester has no "done" event of its own. Live 2026-11-06 stage 1 asked
        # for 5 harvesters, 4 were built + 1 free: the model saw 5 and never built another, the
        # stage never ended and it rebuilt lost HTKs for 50000 frames instead of teching up.
        built += Counter(self.db.technos[t].free_unit for t, n in list(built.items()) for _ in range(n)
                         if self.db.technos.get(t) is not None and self.db.technos[t].free_unit)
        return built + self.gifts

    def _next_stage(self) -> bool:
        """Move to the next stage; False when this was the last."""
        if self.then is None:
            return False
        self.env.targets, self.then = dict(self.then), None
        self._waiting.clear()
        return True

    @property
    def done(self) -> bool:
        if self._snap is None or self.deploy_frame is None:
            return False
        if self._forced_done:
            return True
        have = self._have()
        if all(have[t] >= n for t, n in self.targets.items()):
            if not self._next_stage():
                return True
        return False

    def _watch(self, snap: Snapshot) -> None:
        """STALL_FRAMES without progress: end the stage anyway."""
        if self.deploy_frame is None or self._forced_done:
            return
        have = self._have()
        tech = frozenset(t for _, k, t in self.events if k == "done" and self.db.technos[t].kind == "building")
        key = (self.then is None, sum(min(have[t], n) for t, n in self.targets.items()), tech)
        if key != self._progress:
            self._progress, self._progress_at = key, snap.frame
            return
        if snap.frame - self._progress_at < self.stall_frames:
            return
        short = {t: f"{have[t]}/{n}" for t, n in self.targets.items() if have[t] < n}
        cost = lambda t: self.db.technos[t].cost or 0
        share = (sum(cost(t) * min(have[t], n) for t, n in self.targets.items())
                 / max(1, sum(cost(t) * n for t, n in self.targets.items())))
        if self.then is None and share < FORCE_SHARE:
            # The last stage with a small army: leaving would only lose it. Say so and keep waiting
            # (live series_v20 game 2 the model built war factories, not the army: forcing it
            # would have sent 4 conscripts).
            self.forced.append((snap.frame, dict(self.targets), f"{self.stall_frames} 幀沒有進度，還缺 {short}，"
                                f"部隊只有 {share:.0%}，不強制出發"))
            self._progress_at = snap.frame
            return
        self.forced.append((snap.frame, dict(self.targets), f"{self.stall_frames} 幀沒有進度，還缺 {short}"))
        if not self._next_stage():
            self._forced_done = True
        self._progress, self._progress_at = None, snap.frame

    def tick(self, snap: Snapshot) -> None:
        self._snap = snap
        if self.deploy_frame is None:
            self.army = Counter({t: n for t, n in self.owned(snap).items()
                                 if t not in MCVS and self.db.technos.get(t) is not None
                                 and self.db.technos[t].kind != "building"})
        before = sum(1 for e in self.events if e[1] == "done")
        super().tick(snap)
        self._watch(snap)
        if sum(1 for e in self.events if e[1] == "done") != before:
            self._waiting.clear()  # something finished: prerequisites may have changed
        elif self._waiting and not any(self._jobs.values()) and snap.frame - self._woke >= self.env.dt:
            # Nothing is building, so nothing will finish to end the wait: as in BuildEnv, WAIT
            # then lasts one step. Live 2026-11-06 every queue waited for money at 4962 and the
            # game sat on $15k until the timeout.
            self._waiting.clear()
            self._woke = snap.frame

    def _retry(self, cat: str, job) -> None:
        self.spent -= self.db.technos[job.type_id].cost  # the policy decides again

    def _unplaceable(self, cat: str, job, frame: int) -> None:
        self._retry(cat, job)
        self.cancelled[job.type_id] = frame
        self._waiting.clear()  # the other queues waited on it to finish

    def _state(self, snap: Snapshot):
        state = state_from_snapshot(self.env.sim, snap)
        state.owned += self.hidden  # garrisoned infantry is off the map but still ours
        state.owned -= self.army
        # Units count as in _have (built or standing, the larger): live 2026-12-19 (amer_mirage3
        # game 2) 3 of the 5 starting Grizzlies died defending, each Grizzly built after them only
        # refilled the starting 5 that `army` takes off, the model saw 0 of its 2 and built 7 more
        # instead of the Mirage and Prism tanks, and the army left 4800 frames late.
        for t, n in self._built().items():
            tech = self.db.technos.get(t)
            if tech is not None and tech.kind != "building" and n > state.owned.get(t, 0):
                state.owned[t] = n
        offset = self.deploy_frame or 0
        state.frame = float(snap.frame - offset)
        state.spent = self.spent
        state.events = [(f - offset, k, t) for f, k, t in self.events if k in ("start", "done")]
        return state

    def _start_next(self, cat: str, frame: int, owned: dict[str, int]) -> None:
        snap = self._snap
        if snap is None or cat in self._waiting or self.done:
            return
        state = self._state(snap)
        mask = self.env.legal(state, cat)
        for t, n in self.vanished.items():
            if n >= VANISHED and t in self.env.vocab:
                mask[self.env.vocab.index(t) + 1] = False  # finished again and again, never arrived
        for t, at in self.cancelled.items():
            if frame - at < UNPLACEABLE and t in self.env.vocab:
                mask[self.env.vocab.index(t) + 1] = False  # no room for it just now
        # Live 2026-11-08 the model built 4 war factories for a V3 plan it had hardly seen.
        made = Counter(self.db.technos[t].factory for t, n in owned.items() for _ in range(n)
                       if self.db.technos.get(t) is not None and self.db.technos[t].factory)
        # A factory in the targets may go up to its target count, no further: live series_v20 game 2
        # (early NAWEAP=1, a stage that could not finish) it built 7 war factories.
        for i, t in enumerate(self.env.vocab):
            f = self.db.technos[t].factory
            if f and made[f] >= max(MAX_FACTORIES, self.targets.get(t, 0)):
                mask[i + 1] = False
        if not mask[1:].any():
            return
        t0 = time.perf_counter()
        a = self.policy.act(self.env, Observation(state, cat, mask, self.targets), self.weights)
        ms = (time.perf_counter() - t0) * 1000
        type_id = None if a == WAIT else self.env.vocab[a - 1]
        # The model's inputs in readable form, to trace live decisions that differ from the sim.
        self.decisions.append({"frame": frame, "queue": cat, "choice": type_id or "WAIT", "ms": ms,
                               "money": state.money, "owned": dict(state.owned),
                               "jobs": {c: [j.techno.id, round(j.progress, 3)] for c, j in state.jobs.items() if j},
                               "harvesters": len(state.harvesters), "docks": len(state.dock_free)})
        if type_id is None:
            self._waiting.add(cat)
            return
        try:
            self.commander.produce(type_id)
        except BridgeError as e:
            if "cannot build" in str(e):
                return  # the game disagrees (e.g. still placing); ask again next tick
            raise
        self.spent += self.db.technos[type_id].cost
        self._jobs[cat] = _Job(type_id, frame, owned.get(type_id, 0))
        self.events.append((frame, "start", type_id))


HARVESTERS_FIRST = 3  # what the policy owns anyway by mid-game; without them stage 1 starves the economy


def first_stage(db, country: str, early: dict[str, int]) -> dict[str, int]:
    """Targets of the early-defence stage: the defence plus the harvesters. Asked for 8 flak
    tracks alone, the policy built them with one harvester and the army came 6500 frames later;
    with 3 harvesters only ~1500 later (sim, 2026-11-02)."""
    harv = db.basics(country)["harvester"]
    return {**early, harv: max(early.get(harv, 0), HARVESTERS_FIRST)}


def simulate(env: BuildEnv, policy, weights: dict, early: dict | None = None) -> tuple[list, float, float, bool]:
    """The same policy in the simulator from the start: (events, finish frame, spent, finished).
    `early` is built first, as PolicyExecutor.then does live."""
    state = None
    if early:
        first = BuildEnv(env.db, env.country, first_stage(env.db, env.country, early), env.cal, vocab=env.vocab)
        obs = first.reset()
        while obs is not None:
            obs = first.step(policy.act(first, obs, weights))
        state = first.state
    obs = env.reset(state)
    while obs is not None:
        obs = env.step(policy.act(env, obs, weights))
    s = env.state
    return list(s.events), s.frame, s.spent, env.finished(s)


__all__ = ["PolicyExecutor", "simulate", "first_stage", "CATEGORIES"]
