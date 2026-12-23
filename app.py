import os, re, uuid, subprocess, shutil
from pathlib import Path
from flask import Flask, render_template, request, jsonify, send_from_directory
from werkzeug.utils import secure_filename

BASE = Path(__file__).resolve().parent
UPLOADS = BASE / "uploads"
OUTPUTS = BASE / "outputs"
UPLOADS.mkdir(exist_ok=True); OUTPUTS.mkdir(exist_ok=True)
app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 2 * 1024 * 1024 * 1024

def run(cmd):
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if p.returncode:
        raise RuntimeError((p.stderr or p.stdout)[-2500:])
    return p.stdout

def ffmpeg_path():
    return shutil.which("ffmpeg")

def download_video(url, dest):
    # Only process videos the user owns or is authorized to download/edit.
    from yt_dlp import YoutubeDL
    opts = {
        "outtmpl": str(dest.with_suffix(".%(ext)s")),
        "format": "bestvideo[height<=1080]+bestaudio/best[height<=1080]",
        "merge_output_format": "mp4",
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
    }
    with YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=True)
        path = Path(ydl.prepare_filename(info))
        if not path.exists():
            candidates = list(dest.parent.glob(dest.name + ".*"))
            if candidates: path = candidates[0]
        if not path.exists(): raise RuntimeError("Video download did not produce a file.")
        return path

def transcribe(path):
    from faster_whisper import WhisperModel
    model = WhisperModel(os.getenv("WHISPER_MODEL", "tiny"), device="cpu", compute_type="int8")
    segments, info = model.transcribe(str(path), vad_filter=True, word_timestamps=True)
    out = []
    for s in segments:
        txt = (s.text or "").strip()
        if txt: out.append({"start": float(s.start), "end": float(s.end), "text": txt})
    return out

def score_segment(text):
    t = text.lower()
    cues = ["but", "because", "secret", "mistake", "important", "best", "worst", "never",
            "always", "surprising", "imagine", "why", "how", "number one", "actually",
            "crazy", "amazing", "incredible", "देखो", "क्योंकि", "सबसे", "गलती", "कमाल"]
    score = min(len(text) / 55, 2.0)
    score += sum(0.7 for w in cues if w in t)
    score += min(text.count("!") * 0.25, 0.75)
    return score

def choose_clips(segments, duration, target=38, count=5):
    if not segments: raise RuntimeError("Speech was not detected. Try a clearer video.")
    candidates = []
    step = max(8, target // 3)
    start = 0.0
    while start < duration:
        end = min(duration, start + target)
        bits = [s for s in segments if s["end"] > start and s["start"] < end]
        text = " ".join(s["text"] for s in bits)
        if bits and end - start >= 12:
            density = len(text.split()) / max(end-start, 1)
            score = score_segment(text) + min(density, 3) * 0.5
            candidates.append((score, start, end, text))
        start += step
    candidates.sort(reverse=True)
    chosen = []
    for c in candidates:
        if all(abs(c[1] - x[1]) > target * .65 for x in chosen):
            chosen.append(c)
        if len(chosen) >= count: break
    return sorted(chosen, key=lambda x: x[1])

def srt_time(sec):
    ms = int(sec * 1000); h, ms = divmod(ms, 3600000); m, ms = divmod(ms, 60000); s, ms = divmod(ms, 1000)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"

def make_srt(segments, start, end, out):
    lines=[]; idx=1
    for seg in segments:
        a=max(seg["start"], start); b=min(seg["end"], end)
        if b <= a: continue
        txt=seg["text"].replace("-->", "→").strip()
        lines += [str(idx), f"{srt_time(a-start)} --> {srt_time(b-start)}", txt, ""]
        idx += 1
    out.write_text("\n".join(lines), encoding="utf-8")

def render_clip(video, segments, start, end, output):
    srt = output.with_suffix(".srt")
    make_srt(segments, start, end, srt)
    sub = str(srt.resolve()).replace("\\", "/").replace(":", r"\:")
    vf = f"crop='if(gt(iw/ih,9/16),ih*9/16,iw)':'if(gt(iw/ih,9/16),ih,iw*16/9)',scale=1080:1920,subtitles='{sub}':force_style='FontName=Arial,FontSize=17,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,BorderStyle=1,Outline=2,Shadow=1,Alignment=2,MarginV=100'"
    run(["ffmpeg", "-y", "-ss", str(start), "-i", str(video), "-t", str(end-start),
         "-vf", vf, "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
         "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(output)])
    srt.unlink(missing_ok=True)

@app.get("/")
def index(): return render_template("index.html")

@app.post("/api/create")
def create():
    job = uuid.uuid4().hex[:10]
    try:
        url = (request.form.get("url") or "").strip()
        upload = request.files.get("video")
        if not url and (not upload or not upload.filename):
            return jsonify(error="Paste a video URL or upload a video you have permission to edit."), 400
        if not ffmpeg_path():
            return jsonify(error="FFmpeg is not installed. Install FFmpeg and add it to PATH, then restart the app."), 500
        source = UPLOADS / f"{job}_source"
        if upload and upload.filename:
            ext = Path(secure_filename(upload.filename)).suffix or ".mp4"
            video = source.with_suffix(ext)
            upload.save(video)
        else:
            if not re.match(r"^https?://", url, re.I):
                return jsonify(error="Please enter a valid http/https video URL."), 400
            video = download_video(url, source)
        probe = run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(video)])
        duration = float(probe.strip())
        target = max(15, min(60, int(request.form.get("length", "38"))))
        count = max(1, min(8, int(request.form.get("count", "5"))))
        segments = transcribe(video)
        clips = choose_clips(segments, duration, target=target, count=count)
        results=[]
        for i, (_, start, end, text) in enumerate(clips, 1):
            name=f"{job}_clip_{i}.mp4"; out=OUTPUTS/name
            render_clip(video, segments, start, end, out)
            results.append({"name": name, "start": round(start), "end": round(end), "title": "AI moment " + str(i), "transcript": text[:180]})
        return jsonify(clips=results, note="Moment ranking is an automatic transcript-based heuristic, not a guarantee of virality.")
    except Exception as e:
        return jsonify(error=str(e)), 500

@app.get("/download/<path:name>")
def download(name): return send_from_directory(OUTPUTS, name, as_attachment=True)

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "5000")), debug=False)
