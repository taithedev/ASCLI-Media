# ASCLI Media v2.0.0 — By Zuzify

A Windows x64 console app for turning local images and videos into colorful text, with synchronized audio playback and audio-only waveforms.

## Download
Open [GitHub Releases](https://github.com/taithedev/ASCLI-Media/releases) and download ASCLI-Media.exe once a successful build is published. No separate Python installation is required for the packaged build.

## Features
- RGB truecolor, monochrome, dot and solid-block modes; custom ASCII character ramp.
- Res is the maximum number of character cells (16–1,000,000). Live output fits your terminal; still-image text export uses the full requested budget where aspect ratio permits.
- Adjustable FPS (1–60), brightness, contrast, volume and looping.
- FFmpeg video and audio decoding, audio-only waveform mode, animated media, image text exports.
- SPACE pause/resume, Q or Esc quit playback, M mute, + and - volume.
- Audio is decoded to a temporary WAV before playback, so long videos require preparation time and disk space. Playback uses an elapsed-time clock and drops late frames. Exact A/V sync depends on device latency and source timestamps.
- Windows Terminal is recommended. Supported formats depend on the bundled FFmpeg/Pillow decoders. Not all codecs or damaged/DRM-protected files are supported.

## Build
Python 3.12 x64 on Windows:
```powershell
py -3.12 -m pip install -r requirements.txt
py -3.12 ascli.py --self-test
py -3.12 -m PyInstaller --noconfirm --clean --onefile --console --name ASCLI-Media --collect-all imageio_ffmpeg ascli.py
```
The executable is in dist/. The GitHub Actions workflow builds, tests, and publishes the binary with dependency notices.

## Third-party components
Uses Python, Pillow, pygame, imageio-ffmpeg and its bundled FFmpeg executable, and PyInstaller. These components retain their own licenses. The release includes dependency notices and links to source. FFmpeg is invoked as a separate process.
