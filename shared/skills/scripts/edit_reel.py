#!/usr/bin/env python3
"""Cut a finished 9:16 Reel from clips/stills + voiceover + captions (FFmpeg only, free).

Usage:
  $SPACE_PY $SPACE_SCRIPTS/edit_reel.py --shots shots.json --voice voice.wav --out final.mp4 \
      [--captions voice.captions.json] [--music bed.mp3] [--cover-text "WHAT IF..."]

shots.json: ordered list, each item
  {"file": "clips/01.mp4", "seconds": 5}      video clip (trimmed or held to `seconds`)
  {"file": "img/02.jpg",   "seconds": 4}      still image, slow push-in (Ken Burns)
  optional "label": small line shown while the shot is on screen, e.g. "Artist's impression"
                    or a credit like "Image: NASA/ESA/CSA"
The total is stretched/looped to the voice length + 0.6 s, so `seconds` are targets, not exact.

Output: 1080x1920, 30 fps, H.264 + AAC, loudness about -14 LUFS, captions burned in.
Prints a JSON report (duration, size, checks) for QC.
"""
import argparse, json, os, subprocess, sys, tempfile

W, H, FPS = 1080, 1920, 30
FONTS = os.environ.get("SPACE_FONTS", "/opt/data/space-shared/fonts")
FONT_NAME = os.environ.get("SPACE_FONT", "Anton")


def run(cmd):
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode:
        raise RuntimeError(" ".join(cmd[:6]) + " ...\n" + p.stderr[-1500:])
    return p.stdout


def probe_dur(path):
    out = run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path])
    return float(out.strip() or 0)


def norm_clip(src, secs, dst):
    ext = os.path.splitext(src)[1].lower()
    fit = f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1"
    if ext in (".jpg", ".jpeg", ".png", ".webp"):
        frames = int(secs * FPS)
        vf = (f"scale={W*2}:{H*2}:force_original_aspect_ratio=increase,crop={W*2}:{H*2},"
              f"zoompan=z='min(zoom+0.0009,1.12)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
              f":d={frames}:s={W}x{H}:fps={FPS},setsar=1")
        run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-i", src, "-vf", vf,
             "-frames:v", str(frames), "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
             "-pix_fmt", "yuv420p", dst])
    else:
        have = probe_dur(src)
        vf = f"{fit},fps={FPS}"
        if have + 0.05 < secs:  # hold the last frame instead of a jump
            vf += f",tpad=stop_mode=clone:stop_duration={secs - have:.2f}"
        run(["ffmpeg", "-y", "-loglevel", "error", "-i", src, "-t", f"{secs:.3f}", "-vf", vf, "-an",
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", dst])


def ass_time(t):
    h, r = divmod(max(t, 0), 3600); m, s = divmod(r, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def write_ass(caps, path, cover_text=None, labels=()):
    esc = lambda s: s.replace("\\", "").replace("{", "(").replace("}", ")").replace("\n", " ")
    lines = [
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: Cap,{FONT_NAME},104,&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,0,0,0,0,100,100,1,0,1,6,2,2,80,80,560,1",
        f"Style: Cover,{FONT_NAME},110,&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,0,0,0,0,100,100,1,0,1,7,3,8,70,70,300,1",
        f"Style: Label,{FONT_NAME},40,&H00E6E6E6,&H00FFFFFF,&H00000000,&H64000000,0,0,0,0,100,100,1,0,1,3,1,9,50,50,120,1",
        "", "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    if cover_text:
        lines.append(f"Dialogue: 1,{ass_time(0)},{ass_time(1.6)},Cover,,0,0,0,,{esc(cover_text.upper())}")
    for st, en, lab in labels:
        lines.append(f"Dialogue: 2,{ass_time(st)},{ass_time(en)},Label,,0,0,0,,{esc(lab)}")
    for c in caps:
        lines.append(f"Dialogue: 0,{ass_time(c['start'])},{ass_time(c['end'])},Cap,,0,0,0,,"
                     f"{{\\fad(60,40)}}{esc(c['text'].upper())}")
    open(path, "w", encoding="utf-8").write("\n".join(lines) + "\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--shots", required=True)
    ap.add_argument("--voice", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--captions")
    ap.add_argument("--music")
    ap.add_argument("--music-db", type=float, default=-20)
    ap.add_argument("--cover-text")
    a = ap.parse_args()

    shots = json.load(open(a.shots))
    if not shots:
        sys.exit("no shots")
    base = os.path.dirname(os.path.abspath(a.shots))
    vdur = probe_dur(a.voice)
    target = vdur + 0.6
    planned = sum(float(s.get("seconds", 5)) for s in shots)
    scale = target / planned if planned else 1

    tmp = tempfile.mkdtemp(prefix="reel-")
    parts, total, i, labels = [], 0.0, 0, []
    while total < target - 0.01:  # loop the shot list if the voice runs long
        s = shots[i % len(shots)]
        secs = min(float(s.get("seconds", 5)) * scale, target - total)
        if secs < 0.4:
            break
        src = s["file"] if os.path.isabs(s["file"]) else os.path.join(base, s["file"])
        dst = os.path.join(tmp, f"p{i:03d}.mp4")
        norm_clip(src, secs, dst)
        if s.get("label"):
            labels.append((total, total + secs, str(s["label"])[:60]))
        parts.append(dst); total += secs; i += 1
    lst = os.path.join(tmp, "list.txt")
    open(lst, "w").write("".join(f"file '{p}'\n" for p in parts))
    silent = os.path.join(tmp, "video.mp4")
    run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", silent])

    vf = "null"
    captions_ok = False
    if a.captions and os.path.exists(a.captions):
        ass = os.path.join(tmp, "caps.ass")
        write_ass(json.load(open(a.captions)), ass, a.cover_text, labels)
        fd = f":fontsdir={FONTS}" if os.path.isdir(FONTS) else ""
        vf = f"subtitles={ass}{fd}"
        captions_ok = True

    inputs = ["-i", silent, "-i", a.voice]
    if a.music:
        inputs += ["-stream_loop", "-1", "-i", a.music]
        af = (f"[1:a]aresample=48000,apad[v];[2:a]aresample=48000,volume={a.music_db}dB[m];"
              f"[v][m]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11[a]")
    else:
        af = "[1:a]aresample=48000,apad,loudnorm=I=-14:TP=-1.5:LRA=11[a]"
    cmd = ["ffmpeg", "-y", "-loglevel", "error", *inputs, "-filter_complex", f"[0:v]{vf}[vv];{af}",
           "-map", "[vv]", "-map", "[a]", "-t", f"{target:.3f}", "-c:v", "libx264", "-preset", "veryfast",
           "-crf", "20", "-pix_fmt", "yuv420p", "-r", str(FPS), "-c:a", "aac", "-b:a", "192k",
           "-movflags", "+faststart", a.out]
    try:
        run(cmd)
    except RuntimeError as e:
        if not captions_ok:
            raise
        print(f"captions failed, rendering without them: {str(e)[-300:]}", file=sys.stderr)
        cmd[cmd.index("-filter_complex") + 1] = f"[0:v]null[vv];{af}"
        captions_ok = False
        run(cmd)

    info = json.loads(run(["ffprobe", "-v", "error", "-show_entries",
                           "stream=codec_type,width,height:format=duration,size", "-of", "json", a.out]))
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    has_audio = any(s["codec_type"] == "audio" for s in info["streams"])
    dur = float(info["format"]["duration"])
    report = {"out": a.out, "seconds": round(dur, 2), "width": v["width"], "height": v["height"],
              "audio": has_audio, "captions": captions_ok, "mb": round(int(info["format"]["size"]) / 1e6, 1),
              "checks": {"9x16": v["width"] * 16 == v["height"] * 9, "30-60s": 30 <= dur <= 60.5,
                         "audio": has_audio, "under_100mb": int(info["format"]["size"]) < 100e6}}
    print(json.dumps(report))


if __name__ == "__main__":
    main()
