"""Animate a recorded battle as a top-down video (for talks and for seeing what went wrong).

    .venv\\Scripts\\python.exe battle_movie.py logs\\battle_medium_rush2.jsonl --from 2100 --to 5700 ^
        --execute logs\\battle_medium_rush2_execute.json --title "第 6 場：磁爆步兵快攻 vs 中等 AI" -o out.mp4

Reads a monitor.py watch --log-objects log. Our units are red, the AI's blue, neutral city
buildings grey; a cross marks where a unit died and fades out. The right panel shows game time,
army counts and the phase taken from execute.py's log (built, gathered, won/lost). Needs ffmpeg.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.animation import FFMpegWriter  # noqa: E402

from ra2opt import load_db  # noqa: E402

plt.rcParams["font.family"] = ["Microsoft JhengHei", "sans-serif"]
plt.rcParams["axes.unicode_minus"] = False

FPS = 20          # game frames per second at speed setting 3
BG, PANEL, TEXT, MUTED = "#0f1626", "#16213a", "#e8ecf3", "#8d99ae"
OURS, THEIRS, NEUTRAL = "#ff5a4e", "#4ea3ff", "#59606e"
FADE = 60         # game frames a death cross stays visible


def load(path: Path, start: int, end: int) -> list[dict]:
    out = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            if "objects" not in r or not r.get("houses"):
                continue
            if r["frame"] > end:
                break
            if r["frame"] >= start:
                out.append(r)
    return out


def main() -> None:
    global OURS, THEIRS  # --colors replaces the defaults
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("log")
    ap.add_argument("--from", dest="start", type=int, default=0)
    ap.add_argument("--to", dest="end", type=int, default=10**9)
    ap.add_argument("--step", type=int, default=10, help="game frames per video frame")
    ap.add_argument("--fps", type=int, default=20, help="video frames per second")
    ap.add_argument("--execute", help="execute.py --log JSON, for the phase labels")
    ap.add_argument("--title", default="")
    ap.add_argument("--us", default="我方", help="label for our side")
    ap.add_argument("--them", default="AI", help="label for the opponent")
    ap.add_argument("--colors", default=f"{OURS},{THEIRS}", help="our colour,their colour (e.g. the in-game house colours)")
    ap.add_argument("--color-names", default="紅,藍", help="names of those colours for the legend")
    ap.add_argument("--max-half", type=float, default=22.0, help="camera: at most this many cells from centre to top")
    ap.add_argument("--layout", choices=("wide", "dash"), default="wide",
                    help="dash: 1920x1080 with the top-left 1280x720 left for game footage")
    ap.add_argument("--fast-until", type=int, default=0, help="before this game frame use --fast-step")
    ap.add_argument("--fast-step", type=int, default=24)
    ap.add_argument("--frames-out", help="write the list of game frames drawn (JSON)")
    ap.add_argument("-o", "--out", default="battle.mp4")
    args = ap.parse_args()
    OURS, THEIRS = args.colors.split(",")
    us_name, them_name = args.color_names.split(",")

    db = load_db()
    recs = load(Path(args.log), args.start, args.end)
    if not recs:
        sys.exit("這個區間沒有物件紀錄")
    me = recs[0]["player_index"]
    ai = next(h["index"] for h in recs[0]["houses"]
              if not h["is_human"] and h["country"] not in ("Neutral", "Special"))

    events = []  # (frame, label)
    if args.execute:
        a = json.loads(Path(args.execute).read_text(encoding="utf-8")).get("attack") or {}
        if a.get("start"):
            events.append((a["start"], "部隊蓋好，出發"))
        if a.get("gathered"):
            events.append((a["gathered"], "集結完成，一起進攻"))
        if a.get("victory"):
            events.append((a["victory"], args.them + (" " if args.them[-1:].isascii() else "") + "被消滅，獲勝"))
        if a.get("defeated"):
            events.append((a["defeated"], args.us + (" " if args.us[-1:].isascii() else "") + "被擊敗"))

    def kind_of(o):
        t = db.technos.get(o["type_id"])
        if o["kind"] == "building":
            return "building"
        # TechLevel -1: not buildable, i.e. V3/Dreadnought missiles and planes called in (Boris's
        # MiGs, paradrop planes); counted as units they pushed our army past its 40 (2026-12-22)
        if t is None or not t.combat_weapons or t.harvester or t.techlevel < 0:
            return "other"
        return "unit"

    alive = lambda r: {o["address"]: o for o in r["objects"] if o["on_map"] and o["health"] > 0}
    # Camera: follows our army (and keeps the AI base in view when close), zoomed so the fight
    # fills the frame; eased so it glides instead of jumping.
    base = [(o["x"], o["y"]) for o in recs[0]["objects"] if o["owner"] == ai and o["kind"] == "building"]
    ai_base = (sum(p[0] for p in base) / len(base), sum(p[1] for p in base) / len(base))
    dash = args.layout == "dash"
    # dash (1920x1080, 16:9): the top-left 1280x720 is left empty for the game footage
    # (tools/make_side_by_side.py), the map is on its right, the numbers and chart along the bottom.
    MAP = [0.6725, 0.34, 0.3225, 0.65] if dash else [0.02, 0.04, 0.6, 0.92]
    aspect = (MAP[2] * (19.2 if dash else 12.8)) / (MAP[3] * (10.8 if dash else 7.2))  # width / height of the map axes
    cam = {"c": None, "h": None}

    home = [(o["x"], o["y"]) for o in recs[0]["objects"] if o["owner"] == me and o["kind"] == "building"]
    my_base = (sum(p[0] for p in home) / len(home), sum(p[1] for p in home) / len(home)) if home else None

    def camera(objs):
        # Units left at home (defenders, late reinforcements) would pull the view out to the whole
        # map and shrink the fight to dots (2026-12-14, raw_hard_v22_wide): follow the ones out.
        army = [(o["x"], o["y"]) for o in objs if o["owner"] == me and kind_of(o) == "unit"
                and not (my_base and math.dist((o["x"], o["y"]), my_base) < 20)]
        pts = army or [my_base or ai_base]  # before the army leaves (building up): our base
        med = lambda v: sorted(v)[len(v) // 2]
        cx, cy = med([p[0] for p in pts]), med([p[1] for p in pts])
        # The main body: the 75% of units nearest the median (stragglers do not zoom us out).
        need = sorted(max(abs(p[0] - cx) / aspect, abs(p[1] - cy)) for p in pts)
        reach = need[min(len(need) - 1, int(len(need) * 0.75))]
        if army and math.dist((cx, cy), ai_base) < 30:  # at the base: keep its centre in view
            reach = max(reach, max(abs(ai_base[0] - cx) / aspect, abs(ai_base[1] - cy)))
        half = min(max(8.0, reach + 4), args.max_half) if army else 14.0
        if cam["c"] is None:
            cam["c"], cam["h"] = (cx, cy), half
        k = 0.12
        cam["c"] = (cam["c"][0] + (cx - cam["c"][0]) * k, cam["c"][1] + (cy - cam["c"][1]) * k)
        cam["h"] += (half - cam["h"]) * k
        (x, y), h = cam["c"], cam["h"]
        return x - h * aspect, x + h * aspect, y - h, y + h

    if dash:
        fig = plt.figure(figsize=(19.2, 10.8), dpi=100, facecolor=BG)
        side = fig.add_axes([0.005, 0.01, 0.99, 0.32], facecolor=PANEL)
        chart = fig.add_axes([0.42, 0.06, 0.56, 0.24], facecolor=PANEL)
    else:
        fig = plt.figure(figsize=(12.8, 7.2), dpi=100, facecolor=BG)
        side = fig.add_axes([0.64, 0.04, 0.34, 0.92], facecolor=PANEL)
        chart = fig.add_axes([0.67, 0.1, 0.28, 0.25], facecolor=PANEL)
    ax = fig.add_axes(MAP, facecolor=BG)

    first, last = recs[0]["frame"], recs[-1]["frame"]
    if args.fast_until and args.fast_until > first:  # the build-up at --fast-step, the rest at --step
        frames = list(range(first, min(args.fast_until, last + 1), args.fast_step))
        frames += list(range(frames[-1] + args.fast_step, last + 1, args.step))
    else:
        frames = list(range(first, last + 1, args.step))
    if args.frames_out:
        Path(args.frames_out).write_text(json.dumps(frames), encoding="utf-8")
    deaths: list[tuple[int, float, float, int]] = []  # frame, x, y, owner
    history: list[tuple[int, int, int]] = []           # frame, ours, theirs
    lost = {me: 0, ai: 0}
    state = {"i": 0, "prev": alive(recs[0])}

    def record_at(f):
        i = state["i"]
        while i + 1 < len(recs) and recs[i + 1]["frame"] <= f:
            i += 1
            now = alive(recs[i])
            for addr, o in state["prev"].items():
                if addr not in now and o["owner"] in lost and kind_of(o) != "other":
                    deaths.append((recs[i]["frame"], o["x"], o["y"], o["owner"]))
                    lost[o["owner"]] += 1
            state["prev"] = now
        state["i"] = i
        return recs[i]

    def draw(f):
        r = record_at(f)
        objs = list(alive(r).values())
        ax.clear(); ax.set_facecolor(BG)
        x0, x1, y0, y1 = camera(objs)
        ax.set_xlim(x0, x1); ax.set_ylim(y1, y0)  # cell y grows downwards on screen
        ax.set_aspect("equal"); ax.axis("off")
        zoom = 30 / (y1 - y0)  # marker sizes follow the zoom
        for o in objs:
            k = kind_of(o)
            own = o["owner"]
            color = OURS if own == me else THEIRS if own == ai else NEUTRAL
            if k == "building":
                size = (110 if own in (me, ai) else 60) * zoom ** 2
                ax.scatter(o["x"], o["y"], s=size, marker="s", c=color, alpha=0.55 if own in (me, ai) else 0.35,
                           edgecolors="none")
            elif k == "unit" and own in (me, ai):
                big = o["kind"] != "infantry"
                ax.scatter(o["x"], o["y"], s=(110 if big else 45) * zoom ** 2, marker="o", c=color,
                           edgecolors="white" if big else "none", linewidths=0.6)
        for df, dx, dy, own in deaths:
            age = f - df
            if 0 <= age < FADE:
                ax.scatter(dx, dy, s=90 * zoom ** 2, marker="x", c=OURS if own == me else THEIRS,
                           alpha=1 - age / FADE, linewidths=1.6)

        ours = sum(1 for o in objs if o["owner"] == me and kind_of(o) == "unit")
        theirs = sum(1 for o in objs if o["owner"] == ai and kind_of(o) == "unit")
        blds = sum(1 for o in objs if o["owner"] == ai and kind_of(o) == "building")
        history.append((f, ours, theirs))

        side.clear(); side.set_facecolor(PANEL); side.axis("off")
        side.set_xlim(0, 1); side.set_ylim(0, 1)
        secs = f / FPS
        clock = f"遊戲時間 {int(secs // 60)}:{int(secs % 60):02d}（第 {f} 幀）"
        sp = lambda t: t + (" " if t[-1:].isascii() else "")  # "我的 AI 部隊", "電腦部隊"
        rows = [(f"{sp(args.us)}部隊", ours, OURS), (f"{sp(args.them)}部隊", theirs, THEIRS), (f"{sp(args.them)}建築", blds, THEIRS)]
        past = [lab for ef, lab in events if ef <= f]
        if dash:
            step = args.fast_step if args.fast_until and f < args.fast_until else args.step
            side.text(0.015, 0.92, args.title, color=TEXT, fontsize=20, weight="bold", va="top")
            side.text(0.015, 0.76, f"{clock}　約 {step * args.fps / FPS:.0f} 倍速", color=MUTED, fontsize=14, va="top")
            for j, (label, val, col) in enumerate(rows):
                x = 0.015 + j * 0.13
                side.text(x, 0.60, label, color=TEXT, fontsize=15, va="top")
                side.text(x, 0.47, str(val), color=col, fontsize=28, weight="bold", va="top")
            side.text(0.015, 0.22, "▶ " + (past[-1] if past else "照模型決定的順序建造"), color="#fca311",
                      fontsize=17, weight="bold", va="top")
            side.text(0.21, 0.205, f"陣亡　{args.us} {lost[me]}　{args.them} {lost[ai]}", color=MUTED, fontsize=13, va="top")
        else:
            side.text(0.06, 0.95, args.title, color=TEXT, fontsize=15, weight="bold", va="top")
            side.text(0.06, 0.86, clock, color=MUTED, fontsize=11, va="top")
            for j, (label, val, col) in enumerate(rows):
                y = 0.76 - j * 0.075
                side.text(0.06, y, label, color=TEXT, fontsize=13, va="top")
                side.text(0.62, y, str(val), color=col, fontsize=17, weight="bold", va="top")
            side.text(0.06, 0.52, f"陣亡　{args.us} {lost[me]}　{args.them} {lost[ai]}", color=MUTED, fontsize=12, va="top")
            if past:
                side.text(0.06, 0.45, "▶ " + past[-1], color="#fca311", fontsize=14, weight="bold", va="top")
            side.text(0.06, 0.39, f"部隊數量（{us_name}：{args.us}　{them_name}：{args.them}）　×：陣亡", color=MUTED, fontsize=10, va="top")

        chart.clear(); chart.set_facecolor(PANEL)
        hf = [h[0] / FPS / 60 for h in history]
        chart.plot(hf, [h[1] for h in history], color=OURS, lw=2)
        chart.plot(hf, [h[2] for h in history], color=THEIRS, lw=2)
        chart.set_xlim(frames[0] / FPS / 60, frames[-1] / FPS / 60)
        chart.set_ylim(0, max(30, max(max(h[1], h[2]) for h in history) + 3))
        chart.tick_params(colors=MUTED, labelsize=8)
        for sp in chart.spines.values():
            sp.set_color("#2b3a55")
        chart.set_xlabel("分鐘", color=MUTED, fontsize=9)
        if dash:
            chart.set_title(f"部隊數量（{us_name}：{args.us}　{them_name}：{args.them}）　地圖：方塊＝建築　×＝陣亡", color=MUTED, fontsize=12, loc="left")

    writer = FFMpegWriter(fps=args.fps, bitrate=4000, codec="libx264", extra_args=["-pix_fmt", "yuv420p"])
    with writer.saving(fig, args.out, dpi=100):
        for n, f in enumerate(frames):
            draw(f)
            writer.grab_frame(facecolor=BG)
            if n % 50 == 0:
                print(f"  {n}/{len(frames)}", flush=True)
    print(f"已輸出 {args.out}（{len(frames)} 格，約 {len(frames) / args.fps:.0f} 秒）")


if __name__ == "__main__":
    main()
