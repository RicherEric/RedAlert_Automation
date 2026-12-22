"""Game footage and the top-down battle map side by side, in step frame for frame.

    .venv\\Scripts\\python.exe tools\\make_side_by_side.py thesis\\videos\\raw_hard_v22_wide -o thesis\\videos\\dash_hard_v22.mp4

<raw> is a tools/record_match.py --out prefix (<raw>.mp4, .json, .jsonl, _execute.json). The right
half is battle_movie.py rendered every --step game frames; for each of its frames the left half
takes the video frame recorded at that game frame (through the monitor log's perf_counter time of
each frame and the capture start), so lag in the game never puts the two halves out of step.
Default span: the whole game to a moment after the win; the build-up runs at --fast-step.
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
    ap.add_argument("--from", dest="start", type=int, default=0, help="first game frame (default: the start)")
    ap.add_argument("--to", dest="end", type=int, help="last game frame (default: victory + 100)")
    ap.add_argument("--step", type=int, default=8, help="game frames per output frame (8 at 20 fps ≈ 7.7x)")
    ap.add_argument("--fps", type=int, default=20)
    ap.add_argument("--fast-step", type=int, default=24, help="game frames per output frame before the army leaves")
    ap.add_argument("--layout", choices=("dash", "wide"), default="dash",
                    help="dash: 1920x1080 (16:9), game top-left, map top-right, numbers below; wide: 2560x720 side by side")
    ap.add_argument("--title", default="NSGA-II 方案 vs 困難 AI")
    ap.add_argument("--us", default="我方", help="label for our side")
    ap.add_argument("--them", default="AI", help="label for the opponent")
    ap.add_argument("--colors", help="our colour,their colour on the map and chart (battle_movie default: red, blue)")
    ap.add_argument("--color-names", help="names of those colours for the legend, e.g. 藍綠,綠")
    ap.add_argument("--music", help="audio file laid under the clip, faded in and out to its length")
    ap.add_argument("--volume", type=float, default=0.8)
    args = ap.parse_args()
    raw = Path(args.raw)
    cap = json.loads(raw.with_suffix(".json").read_text(encoding="utf-8"))
    ex_path = raw.parent / (raw.name + "_execute.json")
    att = json.loads(ex_path.read_text(encoding="utf-8")).get("attack") or {}
    start = args.start
    fast_until = att["start"] - 300 if args.fast_step != args.step else 0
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
                    "--title", args.title, "--us", args.us, "--them", args.them, "--layout", args.layout,
                    *(["--colors", args.colors] if args.colors else []), *(["--color-names", args.color_names] if args.color_names else []), "--fast-until", str(fast_until),
                    "--fast-step", str(args.fast_step), "--frames-out", str(tmp / "frames.json"),
                    "-o", str(top)], cwd=ROOT, check=True)
    drawn = json.loads((tmp / "frames.json").read_text(encoding="utf-8"))
    first, targets = drawn[0], [vt(f) for f in drawn]
    TW, TH = (1920, 1080) if args.layout == "dash" else (W, H)

    t0 = max(0.0, targets[0] - 1)
    src_fps = 20  # record_match captures at 20 fps
    game = reader(["ffmpeg", "-loglevel", "error", "-ss", f"{t0:.3f}", "-i", str(raw.with_suffix(".mp4")),
                   "-vf", f"fps={src_fps},scale={W}:{H}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], W, H)
    tops = reader(["ffmpeg", "-loglevel", "error", "-i", str(top), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], TW, TH)
    OW, OH = (TW, TH) if args.layout == "dash" else (2 * W, H)
    enc = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
                            "-s", f"{OW}x{OH}", "-r", str(args.fps), "-i", "-", "-c:v", "libx264", "-crf", "20",
                            "-preset", "veryfast", "-pix_fmt", "yuv420p", str(tmp / "silent.mp4")], stdin=subprocess.PIPE)
    n, cur, cur_t = 0, next(game), t0
    for want, right in zip(targets, tops):
        while cur_t + 1 / src_fps <= want:
            nxt = next(game, None)
            if nxt is None:
                break
            cur, cur_t = nxt, cur_t + 1 / src_fps
        if args.layout == "dash":
            frame = right.copy()
            frame[:H, :W] = cur
        else:
            frame = np.hstack([cur, right])
        enc.stdin.write(frame.tobytes())
        n += 1
    enc.stdin.close(); enc.wait()
    dur = n / args.fps
    if args.music:
        fade = min(4.0, dur / 4)
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(tmp / "silent.mp4"), "-i", args.music,
                        "-filter_complex", f"[1:a]atrim=0:{dur:.2f},asetpts=PTS-STARTPTS,afade=t=in:d=1,"
                        f"afade=t=out:st={dur - fade:.2f}:d={fade:.2f},volume={args.volume}[a]",
                        "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", args.out],
                       check=True)
    else:
        Path(args.out).write_bytes((tmp / "silent.mp4").read_bytes())
    rate = (frames[-1] - frames[0]) / (walls[-1] - walls[0])
    print(f"已輸出 {args.out}：第 {first}–{end} 幀，{n} 格 {n / args.fps:.0f} 秒，{OW}x{OH}；"
          f"出發前約 {args.fast_step * args.fps / rate:.1f} 倍速，之後約 {args.step * args.fps / rate:.1f} 倍速")


if __name__ == "__main__":
    main()
