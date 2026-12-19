#!/usr/bin/env python3
"""Break a reference Reel (or image) into numbers + a contact sheet the agent can look at.

Usage:
  $SPACE_PY $SPACE_SCRIPTS/analyze_ref.py --in <video or image> --out $SPACE_SHARED/references/<name>

Writes into --out:
  ref.mp4 / ref.jpg     a copy of the reference
  sheet.jpg             frames at every cut (up to 24), 4 per row, with timestamps
  first2s.jpg           6 frames from the first 2 seconds (the hook)
  colors.txt            dominant colours (hex) across the frames
  report.json           duration, size, fps, cut times, shots, average/min/max shot length, audio yes/no
Then the agent VIEWS sheet.jpg and first2s.jpg and writes the style notes itself.
"""
import argparse, json, os, re, shutil, subprocess, sys


def run(cmd, check=True):
    p = subprocess.run(cmd, capture_output=True, text=True)
    if check and p.returncode:
        sys.exit(" ".join(cmd[:5]) + " failed:\n" + p.stderr[-800:])
    return p


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="src", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--scene", type=float, default=0.32, help="cut sensitivity (lower = more cuts)")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    ext = os.path.splitext(a.src)[1].lower()

    if ext in (".jpg", ".jpeg", ".png", ".webp"):
        dst = os.path.join(a.out, "ref" + ext)
        shutil.copy(a.src, dst)
        run(["ffmpeg", "-y", "-loglevel", "error", "-i", dst, "-vf", "scale=720:-1", os.path.join(a.out, "sheet.jpg")])
        print(json.dumps({"kind": "image", "sheet": os.path.join(a.out, "sheet.jpg")}))
        return

    dst = os.path.join(a.out, "ref.mp4")
    if os.path.abspath(a.src) != os.path.abspath(dst):
        shutil.copy(a.src, dst)
    info = json.loads(run(["ffprobe", "-v", "error", "-show_entries",
                           "stream=codec_type,width,height,r_frame_rate:format=duration", "-of", "json", dst]).stdout)
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    dur = float(info["format"].get("duration") or 0)
    num, den = (v.get("r_frame_rate") or "30/1").split("/")
    fps = round(float(num) / float(den or 1), 2)

    # cut detection
    p = run(["ffmpeg", "-hide_banner", "-i", dst, "-vf", f"select='gt(scene,{a.scene})',showinfo",
             "-an", "-f", "null", "-"], check=False)
    cuts = [round(float(m), 2) for m in re.findall(r"pts_time:([0-9.]+)", p.stderr)]
    cuts = [c for c in cuts if 0.15 < c < dur - 0.15]
    bounds = [0.0] + cuts + [dur]
    shots = [round(bounds[i + 1] - bounds[i], 2) for i in range(len(bounds) - 1)]

    # contact sheet: one frame a bit into each shot
    times = [round(min(bounds[i] + 0.25, bounds[i + 1] - 0.05), 2) for i in range(len(bounds) - 1)][:24]
    tmp = os.path.join(a.out, "_f"); os.makedirs(tmp, exist_ok=True)
    for i, t in enumerate(times):
        run(["ffmpeg", "-y", "-loglevel", "error", "-ss", str(t), "-i", dst, "-frames:v", "1",
             "-vf", f"scale=270:-2,drawtext=text='{t:.1f}s':x=8:y=8:fontsize=22:fontcolor=yellow:box=1:boxcolor=black@0.6",
             os.path.join(tmp, f"{i:02d}.jpg")], check=False)
    frames = sorted(f for f in os.listdir(tmp) if f.endswith(".jpg"))
    if frames:
        cols = 4
        rows = (len(frames) + cols - 1) // cols
        run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", "1", "-i", os.path.join(tmp, "%02d.jpg"),
             "-vf", f"tile={cols}x{rows}:padding=4:color=black", "-frames:v", "1", os.path.join(a.out, "sheet.jpg")])
    # hook frames
    run(["ffmpeg", "-y", "-loglevel", "error", "-t", "2", "-i", dst,
         "-vf", "fps=3,scale=240:-2,tile=6x1:padding=4", "-frames:v", "1", os.path.join(a.out, "first2s.jpg")], check=False)
    # dominant colours (8-colour palette)
    pal = os.path.join(tmp, "pal.png")
    run(["ffmpeg", "-y", "-loglevel", "error", "-i", dst, "-vf", "fps=1,scale=160:-1,palettegen=max_colors=8:reserve_transparent=0",
         pal], check=False)
    hexes = []
    pr = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", pal, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                        capture_output=True)
    raw = pr.stdout if pr.returncode == 0 else b""
    for i in range(0, min(len(raw), 256 * 3) - 2, 3):
        hx = "#%02x%02x%02x" % tuple(raw[i:i + 3])
        if hx not in hexes:
            hexes.append(hx)
    open(os.path.join(a.out, "colors.txt"), "w").write("\n".join(hexes[:8]) + "\n")
    shutil.rmtree(tmp, ignore_errors=True)

    rep = {"kind": "video", "file": dst, "seconds": round(dur, 2), "width": v.get("width"), "height": v.get("height"),
           "fps": fps, "audio": any(s["codec_type"] == "audio" for s in info["streams"]),
           "cuts": cuts, "shots": len(shots),
           "avg_shot_s": round(sum(shots) / len(shots), 2) if shots else None,
           "min_shot_s": min(shots) if shots else None, "max_shot_s": max(shots) if shots else None,
           "sheet": os.path.join(a.out, "sheet.jpg"), "hook": os.path.join(a.out, "first2s.jpg"),
           "colors": hexes[:8]}
    json.dump(rep, open(os.path.join(a.out, "report.json"), "w"), indent=1)
    print(json.dumps(rep))


if __name__ == "__main__":
    main()
