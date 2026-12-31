import os, re, uuid, subprocess
from pathlib import Path
from flask import Flask, request, send_file, abort, render_template_string
import yt_dlp

app = Flask(__name__)
OUT = Path("outputs")
OUT.mkdir(exist_ok=True)
APP_PASSWORD = os.getenv("APP_PASSWORD", "")

PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>YouTube Cutter</title><style>
*{box-sizing:border-box}body{margin:0;background:#10131b;color:#f5f7fb;font-family:Arial}
main{max-width:580px;margin:24px auto;padding:22px;background:#1b2232;border-radius:16px}
input,select,button{display:block;width:100%;padding:14px;margin:8px 0 16px;border-radius:9px;border:1px solid #526078;background:#101724;color:white;font-size:16px}
button{background:#477fff;border:0;font-weight:bold}.grid{display:flex;gap:12px}.grid>div{flex:1}
small{color:#bdc8d9;line-height:1.5}@media(max-width:600px){main{margin:12px}}
</style></head><body><main><h2>YouTube Cutter</h2>
<p>Paste a YouTube link, set the start and end time, then create an MP4 clip.</p>
<form action="/cut" method="post">
<label>YouTube video link</label><input name="url" type="url" required placeholder="https://www.youtube.com/watch?v=...">
<div class="grid"><div>Start (HH:MM:SS)<input name="start" value="00:00:00" required></div>
<div>End (HH:MM:SS)<input name="end" value="00:01:00" required></div></div>
<label>Video quality</label><select name="quality">
<option value="best">Best available (up to 4K)</option><option value="2160">4K / 2160p</option>
<option value="1440">1440p</option><option value="1080">1080p</option></select>
""" + ('<label>Private password</label><input type="password" name="password" required>' if APP_PASSWORD else '') + """
<button type="submit">Create clip</button></form>
<small>4K is available only when the original video has a 4K stream. Some videos may be blocked by YouTube download restrictions. Use only videos you own or are authorized to edit.</small>
</main></body></html>"""

def to_seconds(value):
    parts = [int(x) for x in value.strip().split(":")]
    if not 1 <= len(parts) <= 3 or any(x < 0 for x in parts):
        raise ValueError("Use HH:MM:SS or MM:SS for time.")
    total = 0
    for part in parts:
        total = total * 60 + part
    return total

@app.get("/")
def home():
    return render_template_string(PAGE)

@app.post("/cut")
def cut():
    if APP_PASSWORD and request.form.get("password", "") != APP_PASSWORD:
        return "Incorrect password.", 401
    url = request.form.get("url", "").strip()
    if not re.match(r"^https?://(www\.)?(youtube\.com|youtu\.be)/", url):
        return "Enter a valid YouTube URL.", 400
    try:
        start, end = to_seconds(request.form["start"]), to_seconds(request.form["end"])
        if end <= start:
            raise ValueError("End time must be after start time.")
        if end - start > 1800:
            raise ValueError("Maximum clip length is 30 minutes.")
        quality = request.form.get("quality", "best")
        if quality not in {"best", "2160", "1440", "1080"}:
            raise ValueError("Invalid quality.")
        fmt = "bestvideo*+bestaudio/best" if quality == "best" else f"bestvideo[height<={quality}]+bestaudio/best[height<={quality}]"
        name = uuid.uuid4().hex
        source_template = str(OUT / (name + "_source.%(ext)s"))
        output = OUT / (name + ".mp4")
        opts = {"format": fmt, "outtmpl": source_template, "merge_output_format": "mp4",
                "noplaylist": True, "quiet": True, "no_warnings": True, "retries": 2}
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=True)
            candidate = Path(ydl.prepare_filename(info))
        merged = candidate.with_suffix(".mp4")
        source = merged if merged.exists() else candidate
        if not source.exists():
            matches = list(OUT.glob(name + "_source.*"))
            if not matches:
                raise RuntimeError("Downloaded video file was not found.")
            source = matches[0]
        cmd = ["ffmpeg", "-y", "-ss", str(start), "-i", str(source), "-t", str(end-start),
               "-map", "0", "-c", "copy", "-movflags", "+faststart", str(output)]
        result = subprocess.run(cmd, capture_output=True, text=True)
        source.unlink(missing_ok=True)
        if result.returncode:
            raise RuntimeError((result.stderr or "FFmpeg failed")[-900:])
        if not output.exists() or output.stat().st_size == 0:
            raise RuntimeError("Clip file was not created.")
        return f"<h2>Clip ready</h2><p><a href='/download/{name}'>Download MP4</a></p><p><a href='/'>Create another</a></p>"
    except Exception as exc:
        return "Could not create clip: " + str(exc)[:1000], 500

@app.get("/download/<name>")
def download(name):
    if not re.fullmatch(r"[0-9a-f]{32}", name):
        abort(404)
    path = OUT / (name + ".mp4")
    if not path.exists():
        abort(404)
    return send_file(path, as_attachment=True, download_name="youtube-clip.mp4")

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "7860")))
