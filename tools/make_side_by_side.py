"""Game footage and the top-down battle map side by side, in step frame for frame.

    .venv\\Scripts\\python.exe tools\\make_side_by_side.py thesis\\videos\\raw_hard_v22_wide -o thesis\\videos\\side_hard_v22.mp4

<raw> is a tools/record_match.py --out prefix (<raw>.mp4, .json, .jsonl, _execute.json). The right
half is battle_movie.py rendered every --step game frames; for each of its frames the left half
takes the video frame recorded at that game frame (through the monitor log's perf_counter time of
each frame and the capture start), so lag in the game never puts the two halves out of step.
Default span: from a little before the army leaves to a moment after the win.
"""
from __future__ import annotations

import argparse
import bisect
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
PY = str(ROOT / ".venv" / "Scripts" / "python.exe")
W, H = 1280, 720  # each half


def reader(cmd: list[str], w: int, h: int):
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    size = w * h * 3
    while True:
        buf = p.stdout.read(size)
        if len(buf) < size:
            break
        yield np.frombuffer(buf, np.uint8).reshape(h, w, 3)
    p.wait()


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("raw")
    ap.add_argument("-o", "--out", required=True)
    ap.add_argument("--from", dest="start", type=int, help="first game frame (default: departure - 300)")
    ap.add_argument("--to", dest="end", type=int, help="last game frame (default: victory + 100)")
    ap.add_argument("--step", type=int, default=8, help="game frames per output frame (8 at 20 fps ≈ 7.7x)")
    ap.add_argument("--fps", type=int, default=20)
    ap.add_argument("--title", default="NSGA-II 方案 vs 困難 AI")
    args = ap.parse_args()
    raw = Path(args.raw)
    cap = json.loads(raw.with_suffix(".json").read_text(encoding="utf-8"))
    ex_path = raw.parent / (raw.name + "_execute.json")
    att = json.loads(ex_path.read_text(encoding="utf-8")).get("attack") or {}
    start = args.start if args.start is not None else att["start"] - 300
    end = args.end if args.end is not None else (att.get("victory") or att.get("defeated")) + 100

    frames, walls = [], []
    for line in open(raw.with_suffix(".jsonl"), encoding="utf-8"):
        r = json.loads(line)
        if r.get("frame") and (not frames or r["frame"] > frames[-1]):
            frames.append(r["frame"]); walls.append(r["wall_time"])

    def vt(frame: float) -> float:
        i = min(max(bisect.bisect_left(frames, frame), 1), len(frames) - 1)
        f0, f1, w0, w1 = frames[i - 1], frames[i], walls[i - 1], walls[i]
        return walls[i - 1] + (w1 - w0) * (frame - f0) / max(f1 - f0, 1) - cap["capture_start"]

    tmp = Path(tempfile.mkdtemp())
    top = tmp / "top.mp4"
    subprocess.run([PY, "battle_movie.py", str(raw.with_suffix(".jsonl")), "--from", str(start), "--to", str(end),
                    "--step", str(args.step), "--fps", str(args.fps), "--execute", str(ex_path),
                    "--title", args.title, "-o", str(top)], cwd=ROOT, check=True)
    first = frames[bisect.bisect_left(frames, start)]  # battle_movie starts at the first record >= start
    targets = [vt(f) for f in range(first, frames[bisect.bisect_right(frames, end) - 1] + 1, args.step)]

    t0 = max(0.0, targets[0] - 1)
    src_fps = 20  # record_match captures at 20 fps
    game = reader(["ffmpeg", "-loglevel", "error", "-ss", f"{t0:.3f}", "-i", str(raw.with_suffix(".mp4")),
                   "-vf", f"fps={src_fps},scale={W}:{H}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], W, H)
    tops = reader(["ffmpeg", "-loglevel", "error", "-i", str(top), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], W, H)
    enc = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
                            "-s", f"{2 * W}x{H}", "-r", str(args.fps), "-i", "-", "-c:v", "libx264", "-crf", "20",
                            "-preset", "veryfast", "-pix_fmt", "yuv420p", args.out], stdin=subprocess.PIPE)
    n, cur, cur_t = 0, next(game), t0
    for want, right in zip(targets, tops):
        while cur_t + 1 / src_fps <= want:
            nxt = next(game, None)
            if nxt is None:
                break
            cur, cur_t = nxt, cur_t + 1 / src_fps
        enc.stdin.write(np.hstack([cur, right]).tobytes())
        n += 1
    enc.stdin.close(); enc.wait()
    speed = args.step * args.fps / ((frames[-1] - frames[0]) / (walls[-1] - walls[0]))
    print(f"已輸出 {args.out}：第 {first}–{end} 幀，{n} 格 {n / args.fps:.0f} 秒，約 {speed:.1f} 倍速，{2 * W}x{H}")


if __name__ == "__main__":
    main()
