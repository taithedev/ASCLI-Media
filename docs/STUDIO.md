# ASCLI Media Studio 3.0

Run `python ascli.py` or pass one or more media file paths. The original terminal player remains under menu item 03 or `--legacy`.

The studio supports video, still images and audio waveform playback, a file queue (drop files into the window to append and open), a seekable timeline, volume, mute, loop, fullscreen, and image/text frame exports in your home directory under ASCLI Exports.

| Key | Action |
| --- | --- |
| Space | Pause or play |
| Left / Right | Seek five seconds |
| Up / Down | Volume |
| M | Mute |
| F11 / Esc | Fullscreen / exit |
| P / O | Next / previous rendering preset |
| R | Switch dots, glyphs, pixels |
| 1 / 2 | Brightness |
| 3 / 4 | Contrast |
| L | Loop |
| H | Toggle controls |
| N / B | Next / previous file |
| S / T | Export image / ASCII text |

Preferences are persisted in the local ASCLI-Media folder. Menu item 02 supports custom glyph ramps, uncapped requested dot counts (limited by display resolution), frame rate, speed, brightness and contrast.

The 512 JSON files are portable descriptions of built-in presets; IDs map exactly to the runtime preset selector. No additional downloads are required to select them. Audio is converted to seekable Ogg Vorbis at the selected playback speed before opening. Large media can take time to prepare. Source tests: `python ascli.py --self-test`.
