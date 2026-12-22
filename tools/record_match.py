"""Record one automated skirmish to video: launch (menus clicked by autostart), build, attack.

    .venv\\Scripts\\python.exe tools\\record_match.py --ai easy --targets E2=20 SHK=2 --out thesis\\videos\\raw
    .venv\\Scripts\\python.exe tools\\record_match.py --ai hard --tactics order --timeout 2800 --out thesis\\videos\\raw_hard_v22 \\
        --targets APOC=12 BORIS=1 E2=3 FLAKT=2 HTK=10 HTNK=4 SHK=1 V3=7 --early HARV=2 SENGINEER=2 NAINDP=1

Writes <out>.mp4 (the game image at --resolution, captured from the desktop with ffmpeg gdigrab, so the
game window must stay uncovered), <out>.jsonl (monitor.py object log), <out>_execute.json and
<out>.json with the perf_counter time the capture started, to line the video up with game frames.
Uses the menu launch (--menu): the spawner build pauses whenever its window loses focus.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from ra2tools import launcher as L  # noqa: E402
from live_series import idle_seconds  # noqa: E402

PY = str(ROOT / ".venv" / "Scripts" / "python.exe")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    ap = argparse.ArgumentParser()
    ap.add_argument("--ai", default="easy")
    ap.add_argument("--targets", nargs="+", required=True)
    ap.add_argument("--opponent", default=None)
    ap.add_argument("--early", nargs="*", default=[])
    ap.add_argument("--tactics", default=None, help="execute.py --tactics (hard: order, as in live_series)")
    ap.add_argument("--scenario", default=None, help="hard: scenarios/soviet_vs_hard_quantile.toml, as in live_series")
    ap.add_argument("--color", help="autostart.py --color，我方顏色，例如 red")
    ap.add_argument("--ai-color", help="autostart.py --ai-color，電腦的顏色，例如 blue")
    ap.add_argument("--resolution", default="800x600", help="autostart.py --resolution，例如 1600x900")
    ap.add_argument("--idle", type=float, default=120, help="使用者閒置幾秒才開局（開局會動到滑鼠）")
    ap.add_argument("--out", required=True)
    ap.add_argument("--timeout", type=int, default=900)
    args = ap.parse_args()
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    hard = args.ai == "hard"
    opponent = args.opponent or str(ROOT / "calibration" / "opponents" /
                                    ("hard_q80.json" if hard else f"{args.ai}_americans_firestorm.json"))
    scenario = args.scenario or ("scenarios/soviet_vs_hard_quantile.toml" if hard else None)
    print(f"等使用者閒置 {args.idle:.0f} 秒再開局…")
    while idle_seconds() < args.idle:
        time.sleep(5)

    start = subprocess.Popen([PY, "autostart.py", "start", "--menu", "--ai", args.ai, "--resolution", args.resolution,
                              *(["--color", args.color] if args.color else []), *(["--ai-color", args.ai_color] if args.ai_color else [])], cwd=ROOT)
    if start.wait() != 0:
        subprocess.run([PY, "autostart.py", "stop"], cwd=ROOT)
        sys.exit("開局失敗")
    # Capture from here: at a ScreenWidth/Height above 800x600 the menus run in an 800x600 window
    # and the window only grows once the battle starts.
    hwnd, (rw, rh) = L.game_window(), L.game_resolution()
    for _ in range(40):
        if L.shown_resolution(hwnd) == (rw, rh):
            break
        time.sleep(0.5)
        hwnd = L.game_window()
    time.sleep(1)  # let the window settle at its size
    left, top, _ = L.geometry(hwnd)
    rw, rh = L.shown_resolution(hwnd)
    ff = subprocess.Popen(
        ["ffmpeg", "-loglevel", "error", "-y", "-f", "gdigrab", "-framerate", "20",
         "-offset_x", str(int(left)), "-offset_y", str(int(top)), "-video_size", f"{rw}x{rh}",
         "-draw_mouse", "0", "-i", "desktop", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
         "-pix_fmt", "yuv420p", str(out.with_suffix(".mp4"))],
        stdin=subprocess.PIPE)
    t0 = time.perf_counter()
    print(f"錄影開始：視窗 {int(left)},{int(top)} {rw}x{rh}", flush=True)
    mon = subprocess.Popen([PY, "monitor.py", "watch", "--log-objects", "--quiet", "--duration", str(args.timeout + 60),
                            "--log", str(out.with_suffix(".jsonl"))], cwd=ROOT)
    ex = subprocess.run([PY, "execute.py", "--attack", "--camera", "--targets", *args.targets,
                         *(["--early", *args.early] if args.early else []),
                         *(["--tactics", args.tactics] if args.tactics else []),
                         *(["--scenario", scenario] if scenario else []),
                         "--opponent", opponent, "--timeout", str(args.timeout),
                         "--log", str(out.parent / (out.name + "_execute.json"))], cwd=ROOT)
    time.sleep(3)  # a moment of the end screen
    ff.communicate(b"q", timeout=60)
    mon.terminate()
    subprocess.run([PY, "autostart.py", "stop"], cwd=ROOT)  # close the game, restore RA2MD.INI
    (out.with_suffix(".json")).write_text(json.dumps({"capture_start": t0, "window": [left, top, rw, rh],
                                                      "execute_rc": ex.returncode}), encoding="utf-8")
    print("錄影結束")


if __name__ == "__main__":
    main()
