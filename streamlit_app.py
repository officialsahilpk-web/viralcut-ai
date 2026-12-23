import os, uuid
from pathlib import Path
import streamlit as st
import app as engine

st.set_page_config(page_title="ViralCut AI", page_icon="✂️", layout="centered")
st.title("✂️ ViralCut AI")
st.caption("Paste a video URL or upload a video you own or are authorized to edit. Create vertical clips with captions.")

url = st.text_input("YouTube / video URL", placeholder="https://www.youtube.com/watch?v=...")
uploaded = st.file_uploader("Or upload a video", type=["mp4", "mov", "mkv", "webm"])
length = st.select_slider("Clip length", options=[15, 30, 45, 60], value=30)
count = st.select_slider("Number of clips", options=[1, 3, 5, 8], value=3)

if st.button("Create clips", type="primary", use_container_width=True):
    if not url.strip() and uploaded is None:
        st.error("Paste a video URL or upload a video first.")
        st.stop()
    if not engine.ffmpeg_path():
        st.error("FFmpeg is not available on the server.")
        st.stop()
    job = uuid.uuid4().hex[:10]
    source = engine.UPLOADS / f"{job}_source"
    try:
        with st.status("Processing video…", expanded=True) as status:
            if uploaded is not None:
                ext = Path(uploaded.name).suffix or ".mp4"
                video = source.with_suffix(ext)
                video.write_bytes(uploaded.getbuffer())
                st.write("Video uploaded.")
            else:
                st.write("Fetching video URL…")
                video = engine.download_video(url.strip(), source)
            st.write("Reading video duration…")
            probe = engine.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(video)])
            duration = float(probe.strip())
            st.write("Transcribing speech with Whisper…")
            segments = engine.transcribe(video)
            st.write("Finding moments and rendering vertical clips…")
            moments = engine.choose_clips(segments, duration, target=length, count=count)
            results = []
            for i, (_, start, end, transcript) in enumerate(moments, 1):
                output = engine.OUTPUTS / f"{job}_clip_{i}.mp4"
                engine.render_clip(video, segments, start, end, output)
                results.append((output, start, end, transcript))
            status.update(label="Your clips are ready!", state="complete", expanded=False)
        st.success(f"Created {len(results)} clip(s).")
        for i, (output, start, end, transcript) in enumerate(results, 1):
            st.subheader(f"Clip {i} · {int(start)}s–{int(end)}s")
            st.video(str(output))
            st.caption(transcript[:400])
            st.download_button(f"Download Clip {i}", data=output.read_bytes(), file_name=output.name, mime="video/mp4", key=f"dl_{job}_{i}", use_container_width=True)
        st.info("Moment selection is transcript-based and heuristic; it does not guarantee viral results.")
    except Exception as exc:
        st.error(f"Processing failed: {exc}")
