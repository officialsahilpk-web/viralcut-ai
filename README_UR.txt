ViralCut AI — Local Windows setup

1) Python 3.10 or newer install karein.
2) FFmpeg install karein aur ffmpeg/ffprobe ko Windows PATH mein add karein.
3) Is folder mein Command Prompt kholein.
4) Run:
   py -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   py app.py
5) Browser mein http://127.0.0.1:5000 kholein.

Use only videos you own or have permission to download/edit. YouTube may restrict downloading; for those videos, upload a permitted local video file instead.

First run par faster-whisper speech recognition model download ho sakta hai. CPU par processing slow ho sakti hai. AI moment selection is transcript-based heuristic, not a guarantee of virality. For production/public deployment add authentication, job queue, storage limits, malware scanning, and a proper licensed video-source integration.