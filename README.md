# ASCLI Media Studio 3.0

A customizable local media studio by Zuzify. Play images, video and audio as dots, pixels, or ASCII glyphs; customize density, color, character ramps and speed. Includes a seekable timeline, clickable volume, fullscreen, file queue and image/text export.

[Studio guide and keyboard shortcuts](docs/STUDIO.md)

```sh
python -m pip install -r requirements.txt
python ascli.py
python ascli.py --self-test
```

## Previous release documentation

# ASCLI Media v2.1.0 — By Zuzify

A Windows x64 dot-video player and console app for turning local images and videos into colorful text, with synchronized audio playback and audio-only waveforms.

## Download
Open [GitHub Releases](https://github.com/taithedev/ASCLI-Media/releases) and download ASCLI-Media.exe once a successful build is published. No separate Python installation is required for the packaged build.

## Features
- RGB truecolor, monochrome, dot and solid-block modes; custom ASCII character ramp.
- Auto mode (default): drop a local video or photo, press Enter and view a full-color, aspect-correct preview at the maximum addressable desktop sampling density. Individual dots converge into a normal-looking image at one pixel per sample.
- Manual mode: enter any positive requested dot count; no fixed software cap. The live renderer uses as many samples as the screen can physically display, so requests above screen capacity do not create additional visible detail. A 1080p screen supports up to 2,073,600 samples, a 4K screen up to 8,294,400.
- Res in terminal mode no longer has a fixed maximum; live output still fits the terminal, and full-resolution text exports are limited by available RAM and disk.
- Graphical mode: F11 fullscreen, Space pause, M mute, +/- volume, Esc or Q quit. The preview remains on the final frame. Auto uses 30 FPS; manual mode allows 1–60 FPS.
- Very high resolution or slow hardware may cause dropped frames. Auto maximizes display density, not source detail; it cannot recover detail missing in the original video.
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
