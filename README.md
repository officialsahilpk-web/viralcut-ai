# YouTube Cutter

Mobile-friendly YouTube URL cutter. Select start/end time and export MP4 using the best available stream, up to 4K where the source provides it.

## Deploy
This repository includes a Dockerfile. Deploy it to a Docker-capable host and set the environment variable APP_PASSWORD to a private password. Without APP_PASSWORD the app is not password protected.

Free hosting availability, sleeping, storage and YouTube network access depend on the host. This repository update does not itself publish a live website.

## Limitations
YouTube may block automated downloads (403/bot checks). Private, age-restricted, members-only or geo-restricted videos may fail. Stream-copy cuts are fast but may land on a nearby keyframe. Use only content you own or have permission to download and edit.
