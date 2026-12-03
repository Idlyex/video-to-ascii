# video-to-ascii

Turn **any** video or GIF into glowing ASCII character art.

Every frame is decoded by `ffmpeg`, sampled onto a character grid, colourised
from the source pixels and finished with a bloom pass. It plays in a window or
fullscreen, and can render the result back to a high-quality `.mp4` — with the
original audio, a custom resolution and a background colour of your choice.

```
.:;-=+*xo%#&@   <- brightness ramp
-/|\            <- edge slashes
```

## Features

- Works with any video/GIF that ffmpeg can read (mp4, mkv, webm, mov, gif, ...)
- Fullscreen mode (`--full`), `Esc` to quit — Windows, Linux and macOS
- Custom canvas size with `--size WxH`
- Custom background colour with `--bg` (name, `#hex` or `R,G,B`)
- High-quality MP4 export with the original audio (`--save out.mp4`)
- Aspect ratio is preserved (automatic letterboxing)
- Optional inverted look: glowing figures on a black background (`--invert`)
- Pre-rendered glyph atlas: stays smooth even with very dense grids
- PNG frame dump (`--record`)

## Demo

A 13-second **1080p / 60 fps** render is attached to the
[v1.0.0 release](https://github.com/Idlyex/video-to-ascii/releases/tag/v1.0.0)
(`video-to-ascii-demo-1080p60.mp4`), made with
`--size 1920x1080 --crf 14 --preset slow`.

## Requirements

- Python 3.8+
- `pygame` and `numpy`
- `ffmpeg` / `ffprobe` available on `PATH`

```bash
# Debian / Ubuntu
sudo apt install ffmpeg
python3 -m pip install -r requirements.txt

# Fedora
sudo dnf install ffmpeg
python3 -m pip install -r requirements.txt

# macOS (Homebrew)
brew install ffmpeg
python3 -m pip install -r requirements.txt

# Windows (winget)
winget install ffmpeg
python -m pip install -r requirements.txt
```

## Quick start

```bash
python video_to_ascii.py 1.mp4
```

or double-click `run_video.bat` (Windows) / `./run_video.sh` (Linux/macOS).
On Linux/macOS make the launchers executable once:

```bash
chmod +x run_video.sh run_fullscreen.sh
```

You can also drag a video file onto `run_video.bat` / `run_fullscreen.bat`.

Controls: **Space** — restart, **Esc** — quit.

## Options

| Option | Description |
|---|---|
| `VIDEO` | Path to the input video/GIF (default: `1.mp4`) |
| `--full` | Fullscreen (uses `pygame.SCALED`, works on Linux too) |
| `--size WxH` | Output canvas size, e.g. `1920x1080` (default `1280x720`) |
| `--bg COLOUR` | Background colour: `black`, `navy`, `#1a1a2e`, `20,20,40`, ... |
| `--invert` | Invert brightness: bright figures on black instead of a bright field |
| `--no-invert` | Force the normal look (default) |
| `--font N` | Glyph size, `3`–`20` (default `8`). Smaller = denser grid |
| `--threshold F` | Cells darker than `F` are left empty, `0.0`–`1.0` (default `0.45`) |
| `--fps N` | Render/decode rate (default `60`). Use `30` on slower machines |
| `--no-glow` | Disable the bloom pass (faster) |
| `--save out.mp4` | Render one full loop to `out.mp4` (keeps original audio) |
| `--crf N` | x264 quality, `0`–`51`; lower = better/bigger (default `18`) |
| `--preset P` | x264 speed preset: `ultrafast` … `slow` (default `medium`) |
| `--record` | Dump every frame as PNG into `frames_video/` |
| `--frames N` | Stop after `N` frames (with `--record` / `--save`) |
| `--out DIR` | Output directory for `--record` (default `frames_video`) |
| `--preview out.png` | Save a single still instead of playing |
| `--at SECONDS` | Seek position for `--preview` |
| `--bench N` | Benchmark `N` frames and print average ms/fps |
| `-h`, `--help` | Show help |

### Background colours

`--bg` accepts:

- a name — `black`, `white`, `gray`, `red`, `green`, `blue`, `navy`, `teal`,
  `purple`, `orange`, `pink`, `brown`, `olive`, `maroon`, ...
- a hex value — `#1a1a2e`, `1a1a2e`, `#f0f`
- `R,G,B` — `20,20,40`

Empty cells become transparent-to-background, so the colour shows through the
letterbox bars and every dark area of the frame.

## High-quality export

Render the whole clip to a shareable MP4 at 1080p, 60 fps, with sound:

```bash
python video_to_ascii.py input.mp4 --save output.mp4 \
    --size 1920x1080 --crf 14 --preset slow
```

- `--crf 14` is visually near-lossless; `18` is the default balance.
- `--preset slow` squeezes out the best quality per byte (slower encode).
- Audio from the source is muxed back automatically; playback stays silent.
- `--frames N` limits the export to `N` frames (handy for quick tests).

## Examples

```bash
# windowed, any file
python video_to_ascii.py "C:\videos\clip.mkv"

# fullscreen, glowing figures on black
python video_to_ascii.py clip.mp4 --full --invert

# very dense grid, 30 fps for a weak laptop
python video_to_ascii.py clip.mp4 --font 4 --fps 30

# dark blue background, Full HD output
python video_to_ascii.py clip.mp4 --bg navy --size 1920x1080 --full

# render a shareable video (one loop, with sound)
python video_to_ascii.py clip.mp4 --save out.mp4

# max-quality 1080p export
python video_to_ascii.py clip.mp4 --save out.mp4 --size 1920x1080 --crf 14 --preset slow

# still frame for a thumbnail
python video_to_ascii.py clip.mp4 --preview shot.png --at 4.5 --font 8

# check performance
python video_to_ascii.py clip.mp4 --bench 120 --font 6
```

## Performance

Rendering cost depends mostly on the canvas resolution and the grid density.
The glyph atlas makes small fonts usable — the old per-cell blitting approach
dropped to ~20 fps at `--font 5`, while the current implementation stays around
60+ fps on the same machine.

Approximate numbers at the default `1280x720` canvas (Windows, Python 3.13):

| `--font` | grid | fps |
|---|---|---|
| 3 | 640×240 | ~30 |
| 4 | 426×180 | ~46 |
| 6 | 320×120 | ~57 |
| 8 | 256×90 | ~64 |
| 11 | 213×65 | ~63 |
| 14 | 160×51 | ~66 |

Font sizes below 3 are clamped to 3. If you still drop frames, try `--fps 30`
or `--no-glow`.

## How it works

1. `ffmpeg` decodes the video, scales each frame to the exact character grid
   and pads it to keep the aspect ratio. Raw RGB frames are piped straight into
   Python — no temporary files.
2. Luminance picks a glyph from the ramp, the gradient direction picks an edge
   slash, and the source colour is quantised to 4 bits per channel.
3. Every (glyph, colour) combination is pre-rendered once into a numpy atlas,
   composited over the chosen background. A frame is assembled with a single
   vectorised gather + scatter, so dense grids don't mean thousands of
   Python-level blits.
4. A properly area-filtered bloom (half-size pyramid → upscale → additive blend)
   gives the glow without aliasing the text rows into horizontal bands.

## Project layout

```
video_to_ascii.py    the renderer
run_video.bat        Windows launcher
run_fullscreen.bat   Windows fullscreen launcher
run_video.sh         Linux/macOS launcher
run_fullscreen.sh    Linux/macOS fullscreen launcher
requirements.txt     Python dependencies
```

## Notes

- There is no bundled sample footage: pass any video path, or drop your own
  file in as `1.mp4`.
- Audio is only used when exporting with `--save`; live playback is silent.

## License

MIT — see [LICENSE](LICENSE).
