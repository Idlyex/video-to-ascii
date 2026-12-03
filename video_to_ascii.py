"""
video_to_ascii - turn any video or GIF into glowing ASCII character art.

Every frame is decoded by ffmpeg, sampled onto a character grid, colourised
from the source pixels and finished with a bloom pass.

    python video_to_ascii.py 1.mp4
    python video_to_ascii.py 1.mp4 --full            # fullscreen (Esc quits)
    python video_to_ascii.py 1.mp4 --bg navy --size 1920x1080
    python video_to_ascii.py 1.mp4 --save out.mp4    # one loop, max quality
    python video_to_ascii.py 1.mp4 --invert          # glowing figures on black
    python video_to_ascii.py 1.mp4 --record          # dump PNG frames
    python video_to_ascii.py 1.mp4 --preview p.png --at 2

Tuning: --font 3..20 (default 8), --threshold 0.2..0.7 (default 0.45),
        --fps 30 for slower machines, --no-glow to disable bloom.
Export: --size WxH, --bg black|#1a1a2e|20,20,40, --crf 0..51, --preset slow.
Keys: SPACE restart, ESC quit.
"""
import atexit
import os
import shutil
import subprocess
import sys

os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"

import numpy as np
import pygame

# ---------------------------------------------------------------- settings
WIDTH, HEIGHT = 1280, 720
FPS = 60
BG = (0, 0, 0)
WINDOW_TITLE = "video to ascii"

FONT_SIZE = 8
MIN_FONT = 3           # below this the grid gets too dense to stay readable
RAMP = ".:;-=+*xo%#&@"
SLASH = "-/|\\"
CHARSET = RAMP + SLASH
SLASH_ORDER = "-/|\\"

THRESHOLD = 0.45       # cells darker than this are left empty
EDGE_STRENGTH = 0.16   # gradient magnitude that turns a cell into a slash
EDGE_MIN_LIGHT = 0.06
CONTRAST = (0.01, 1.12)  # (floor, gain) applied to luminance
INVERT_MODE = "off"     # off | on | auto (auto picks based on the first frame)
INVERT = False          # resolved at runtime
GLOW = 1.0
RECORD = False
RECORD_FRAMES = 0       # 0 = record until the video loops
BENCH = 0
PREVIEW = None
PREVIEW_AT = 0.0
OUT_DIR = "frames_video"
SAVE = None
FULLSCREEN = False
CRF = 18
PRESET = "medium"

NAMED_COLOURS = {
    "black": (0, 0, 0),
    "white": (255, 255, 255),
    "gray": (128, 128, 128),
    "grey": (128, 128, 128),
    "silver": (192, 192, 192),
    "red": (220, 40, 40),
    "green": (40, 200, 80),
    "lime": (0, 255, 0),
    "blue": (60, 90, 255),
    "navy": (10, 16, 60),
    "cyan": (0, 220, 220),
    "aqua": (0, 255, 255),
    "teal": (0, 128, 128),
    "magenta": (220, 40, 220),
    "fuchsia": (255, 0, 255),
    "purple": (90, 20, 130),
    "yellow": (240, 220, 40),
    "orange": (240, 140, 30),
    "pink": (255, 120, 180),
    "brown": (110, 70, 40),
    "olive": (100, 100, 20),
    "maroon": (110, 20, 20),
}

TIMING = np.array([0.299, 0.587, 0.114], dtype=np.float32)
LVL = 15  # 4 bits per colour channel in the glyph cache


# ---------------------------------------------------------------- argv
def parse_colour(text):
    t = text.strip().lower()
    if t in NAMED_COLOURS:
        return NAMED_COLOURS[t]
    if t.startswith("#"):
        t = t[1:]
    if "," in t:
        parts = [int(p) for p in t.split(",")]
        if len(parts) != 3:
            raise SystemExit(f"bad --bg value: {text}")
        return tuple(max(0, min(255, p)) for p in parts)
    if len(t) == 3:
        t = "".join(ch * 2 for ch in t)
    if len(t) == 6:
        return tuple(int(t[i:i + 2], 16) for i in (0, 2, 4))
    raise SystemExit(f"bad --bg value: {text}")


def parse_size(text):
    try:
        w, h = text.lower().replace("*", "x").split("x")
        w, h = int(w), int(h)
    except ValueError:
        raise SystemExit(f"bad --size value: {text} (expected WxH, e.g. 1920x1080)")
    if w < 160 or h < 120 or w > 7680 or h > 4320:
        raise SystemExit(f"--size out of range: {text}")
    return w - (w % 2), h - (h % 2)  # even dimensions keep yuv420p happy


def parse_args(argv):
    global INVERT_MODE, RECORD, RECORD_FRAMES, BENCH, PREVIEW, PREVIEW_AT, FONT_SIZE, OUT_DIR, THRESHOLD, SAVE, FULLSCREEN, FPS, GLOW, WIDTH, HEIGHT, BG, CRF, PRESET
    video, out_dir = None, None
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--invert":
            INVERT_MODE = "on"
        elif a == "--no-invert":
            INVERT_MODE = "off"
        elif a == "--full":
            FULLSCREEN = True
        elif a == "--no-glow":
            GLOW = 0
        elif a == "--size":
            i += 1
            WIDTH, HEIGHT = parse_size(argv[i])
        elif a == "--bg":
            i += 1
            BG = parse_colour(argv[i])
        elif a == "--crf":
            i += 1
            CRF = max(0, min(51, int(argv[i])))
        elif a == "--preset":
            i += 1
            PRESET = argv[i]
        elif a == "--fps":
            i += 1
            FPS = max(1, min(240, int(argv[i])))
        elif a == "--record":
            RECORD = True
        elif a == "--save":
            i += 1
            SAVE = argv[i]
        elif a == "--threshold":
            i += 1
            THRESHOLD = float(argv[i])
        elif a == "--preview":
            i += 1
            PREVIEW = argv[i]
        elif a == "--at":
            i += 1
            PREVIEW_AT = float(argv[i])
        elif a == "--font":
            i += 1
            FONT_SIZE = int(argv[i])
        elif a == "--frames":
            i += 1
            RECORD_FRAMES = int(argv[i])
        elif a == "--bench":
            i += 1
            BENCH = int(argv[i])
        elif a == "--out":
            i += 1
            out_dir = argv[i]
        elif a in ("-h", "--help"):
            print(__doc__)
            sys.exit(0)
        elif not a.startswith("--"):
            video = a
        i += 1
    if out_dir:
        OUT_DIR = out_dir
    return video or "1.mp4"


# ---------------------------------------------------------------- ffmpeg
FFMPEG = shutil.which("ffmpeg")
if FFMPEG is None:
    for candidate in (
        os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WinGet\Links\ffmpeg.exe"),
        os.path.expandvars(r"%ProgramFiles%\ffmpeg\bin\ffmpeg.exe"),
    ):
        if os.path.isfile(candidate):
            FFMPEG = candidate
            break


class Video:
    """Loops a video file as raw RGB frames at exactly the grid resolution."""

    def __init__(self, path, grid_w, grid_h, fps, start=0.0):
        if FFMPEG is None:
            raise SystemExit(
                "ffmpeg not found. Install it (winget install ffmpeg) or put ffmpeg.exe on PATH."
            )
        if not os.path.isfile(path):
            raise SystemExit(f"video not found: {path}")
        self.path = path
        self.w, self.h = grid_w, grid_h
        self.fps = fps
        self.start = start
        self.proc = None
        self.frame_bytes = grid_w * grid_h * 3
        self.restarted = False
        atexit.register(self.close)
        self._open()

    def _open(self):
        cmd = [FFMPEG, "-v", "error"]
        if self.start:
            cmd += ["-ss", f"{self.start:.3f}"]
        cmd += [
            "-i", self.path,
            "-an",
            "-vf", (
                f"scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=decrease:flags=bicubic,"
                f"pad={WIDTH}:{HEIGHT}:(ow-iw)/2:(oh-ih)/2,"
                f"scale={self.w}:{self.h}:flags=area,fps={self.fps}"
            ),
            "-f", "rawvideo",
            "-pix_fmt", "rgb24",
            "pipe:1",
        ]
        self.proc = subprocess.Popen(
            cmd,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            bufsize=self.frame_bytes * 4,
        )
        self.restarted = False

    def _read(self, n):
        parts, got = [], 0
        while got < n:
            chunk = self.proc.stdout.read(n - got)
            if not chunk:
                break
            parts.append(chunk)
            got += len(chunk)
        return b"".join(parts)

    def next(self):
        data = self._read(self.frame_bytes)
        if len(data) < self.frame_bytes:
            self.close()
            self._open()
            data = self._read(self.frame_bytes)
            self.restarted = True
        if len(data) < self.frame_bytes:
            raise SystemExit("ffmpeg returned no frames")
        return np.frombuffer(data, dtype=np.uint8).reshape(self.h, self.w, 3)

    def close(self):
        if self.proc is not None and self.proc.poll() is None:
            try:
                self.proc.kill()
            except OSError:
                pass
        self.proc = None


# ---------------------------------------------------------------- glyph atlas
BASE = LVL + 1
NCODE = len(CHARSET) + 1
EMPTY_CODE = len(CHARSET)


def setup_font():
    font = pygame.font.SysFont(
        "consolas,menlo,dejavusansmono,liberationmono,couriernew", FONT_SIZE, bold=True
    )
    cw, ch = font.size("M")
    return font, cw, ch


class Composer:
    """Pre-renders every glyph/colour tile once, then mosaics frames with numpy.

    Blitting tens of thousands of tiny surfaces per frame is slow at small font
    sizes. Here every possible tile is baked into one atlas and a whole frame is
    assembled by a single vectorised numpy gather, so cost stays roughly flat.
    """

    def __init__(self, font, cw, ch, rows, cols):
        self.cw, self.ch = cw, ch
        self.rows, self.cols = rows, cols
        self.codes_ramp = np.array([CHARSET.index(c) for c in RAMP], dtype=np.uint8)
        self.codes_slash = np.array([CHARSET.index(c) for c in SLASH_ORDER], dtype=np.uint8)

        vals = (np.arange(BASE, dtype=np.uint16) * 255 // LVL)
        pal = np.stack(np.meshgrid(vals, vals, vals, indexing="ij"), -1)  # (r,g,b,3)
        bg = np.array(BG, dtype=np.uint16)
        atlas = np.zeros((NCODE, BASE, BASE, BASE, ch, cw, 3), np.uint8)
        atlas[EMPTY_CODE] = bg.astype(np.uint8)  # empty cells show the background
        for code, char in enumerate(CHARSET):
            surf = pygame.Surface((cw, ch), pygame.SRCALPHA)
            surf.blit(font.render(char, True, (255, 255, 255)), (0, 0))
            alpha = pygame.surfarray.array_alpha(surf).T.astype(np.uint16)  # (ch, cw)
            a = alpha[None, None, None, :, :, None]
            # Composite the glyph over the background colour once, so the final
            # frame is opaque and can be blitted without per-pixel alpha.
            atlas[code] = (
                pal[:, :, :, None, None, :] * a
                + bg[None, None, None, None, None, :] * (255 - a)
            ) // 255
        self.atlas = atlas.reshape(NCODE * BASE ** 3, ch * cw * 3)

    def indices(self, frame):
        rgb = frame.astype(np.float32) / 255.0
        if INVERT:
            rgb = 1.0 - rgb
        rgb = np.clip(rgb * 1.08, 0.0, 1.0)

        light = rgb @ TIMING
        floor, gain = CONTRAST
        light = np.clip((light - floor) * gain, 0.0, 1.0)

        # Central differences instead of np.gradient: fewer temporaries.
        gx = np.zeros_like(light)
        gy = np.zeros_like(light)
        gx[:, 1:-1] = (light[:, 2:] - light[:, :-2]) * 0.5
        gy[1:-1, :] = (light[2:, :] - light[:-2, :]) * 0.5

        # Edge strength squared (no sqrt) and an atan2-free slash picker.
        ax, ay = np.abs(gx), np.abs(gy)
        edge = (gx * gx + gy * gy > EDGE_STRENGTH ** 2) & (light > EDGE_MIN_LIGHT)
        slash = np.full(light.shape, self.codes_slash[3], np.uint8)  # "\"
        diag = ~(ax * 0.41421 > ay) & ~(ax < ay * 0.41421)
        slash[diag & (gx * gy > 0)] = self.codes_slash[1]            # "/"
        slash[ax * 0.41421 > ay] = self.codes_slash[2]               # "|"
        slash[ax < ay * 0.41421] = self.codes_slash[0]               # "-"

        level = np.clip((light * (len(RAMP) - 1)).astype(np.int32), 0, len(RAMP) - 1)
        codes = np.where(edge, slash, self.codes_ramp[level]).astype(np.int32)

        q = np.clip((rgb * LVL + 0.5).astype(np.int32), 0, LVL)
        lit = light > THRESHOLD
        codes = np.where(lit, codes, EMPTY_CODE)
        q = np.where(lit[..., None], q, 0)

        return (((codes * BASE + q[..., 0]) * BASE + q[..., 1]) * BASE + q[..., 2]).ravel()

    def mosaic(self, frame):
        idx = self.indices(frame)
        tiles = self.atlas[idx].reshape(self.rows, self.cols, self.ch, self.cw, 3)
        out = np.empty((self.rows * self.ch, self.cols * self.cw, 3), np.uint8)
        view = np.lib.stride_tricks.as_strided(
            out,
            shape=tiles.shape,
            strides=(self.ch * self.cols * self.cw * 3,
                     self.cw * 3,
                     self.cols * self.cw * 3,
                     3, 1),
            writeable=True,
        )
        view[:] = tiles
        return pygame.image.frombuffer(
            out.tobytes(), (self.cols * self.cw, self.rows * self.ch), "RGB"
        )


# ---------------------------------------------------------------- encoder
class Encoder:
    """Pipes finished frames into ffmpeg and muxes the original audio back in."""

    def __init__(self, path, audio_source=None):
        if FFMPEG is None:
            raise SystemExit("ffmpeg not found; cannot encode video")
        if not os.path.splitext(path)[1]:
            path += ".mp4"
        self.path = path
        cmd = [
            FFMPEG, "-y", "-loglevel", "error",
            "-f", "rawvideo", "-pix_fmt", "rgb24",
            "-s", f"{WIDTH}x{HEIGHT}", "-r", str(FPS), "-i", "pipe:0",
        ]
        if audio_source and os.path.isfile(audio_source):
            cmd += ["-i", audio_source, "-map", "0:v:0", "-map", "1:a?",
                    "-c:a", "aac", "-b:a", "192k", "-shortest"]
        cmd += ["-c:v", "libx264", "-preset", PRESET, "-crf", str(CRF),
                "-profile:v", "high", "-pix_fmt", "yuv420p",
                "-movflags", "+faststart", path]
        self.proc = subprocess.Popen(
            cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )

    def write(self, surface):
        try:
            self.proc.stdin.write(pygame.image.tobytes(surface, "RGB"))
        except (BrokenPipeError, OSError):
            pass

    def close(self):
        if self.proc is None:
            return
        try:
            self.proc.stdin.close()
        except OSError:
            pass
        self.proc.wait()
        self.proc = None


# ---------------------------------------------------------------- frame
def blurred_copy(surface, steps=5):
    """Area-average a surface down the power-of-two pyramid.

    A single 1/8 nearest-neighbour downscale aliases the periodic text rows into
    broad horizontal moiré bands. Repeated half-size smoothscales behave like a
    box filter, so the bloom stays a smooth glow instead of striping the frame.
    """
    soft = surface
    for _ in range(steps):
        w, h = soft.get_size()
        nw, nh = max(1, w // 2), max(1, h // 2)
        if (nw, nh) == (w, h):
            break
        soft = pygame.transform.smoothscale(soft, (nw, nh))
    return soft


def compose(screen, ascii_surface):
    screen.fill(BG)
    screen.blit(ascii_surface, (0, 0))
    if GLOW:
        soft = blurred_copy(screen)
        # Drop the flat background colour before blooming, so a light --bg
        # doesn't wash the whole frame out.
        if BG != (0, 0, 0):
            soft.fill(BG, special_flags=pygame.BLEND_SUB)
        screen.blit(
            pygame.transform.smoothscale(soft, (WIDTH, HEIGHT)),
            (0, 0),
            special_flags=pygame.BLEND_ADD,
        )


def resolve_invert(frame):
    global INVERT
    if INVERT_MODE == "on":
        INVERT = True
    elif INVERT_MODE == "off":
        INVERT = False
    else:
        rgb = frame.astype(np.float32) / 255.0
        INVERT = float((rgb @ TIMING).mean()) > 0.5


# ---------------------------------------------------------------- main
def main():
    global FONT_SIZE
    video_path = parse_args(sys.argv[1:])
    if FONT_SIZE < MIN_FONT:
        print(f"font {FONT_SIZE} is too dense to stay smooth; using {MIN_FONT}")
        FONT_SIZE = MIN_FONT

    pygame.init()
    flags = pygame.FULLSCREEN | pygame.SCALED if FULLSCREEN else 0
    screen = pygame.display.set_mode((WIDTH, HEIGHT), flags)
    pygame.display.set_caption(WINDOW_TITLE)
    clock = pygame.time.Clock()

    font, CellWidth, CellHeight = setup_font()
    columns, rows = WIDTH // CellWidth, HEIGHT // CellHeight
    composer = Composer(font, CellWidth, CellHeight, rows, columns)

    video = Video(video_path, columns, rows, FPS, start=PREVIEW_AT)
    first = video.next()
    resolve_invert(first)

    if PREVIEW:
        compose(screen, composer.mosaic(first))
        pygame.image.save(screen, PREVIEW)
        print(f"saved {PREVIEW} (invert={INVERT})")
        video.close()
        pygame.quit()
        return

    if BENCH:
        import time
        frames, elapsed = 0, 0.0
        for _ in range(BENCH):
            pygame.event.pump()
            frame = video.next()
            t0 = time.perf_counter()
            compose(screen, composer.mosaic(frame))
            pygame.display.flip()
            elapsed += time.perf_counter() - t0
            frames += 1
        ms = elapsed / frames * 1000.0
        print(f"{ms:.2f} ms/frame -> {1000 / ms:.1f} fps  (grid {columns}x{rows}, invert={INVERT})")
        video.close()
        pygame.quit()
        return

    if RECORD:
        os.makedirs(OUT_DIR, exist_ok=True)

    stop_on_loop = RECORD or bool(SAVE)
    encoder = Encoder(SAVE, video_path) if SAVE else None

    running, count = True, 0
    frame = first
    while running:
        for e in pygame.event.get():
            if e.type == pygame.QUIT or (e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE):
                running = False
            elif e.type == pygame.KEYDOWN and e.key == pygame.K_SPACE:
                video.close()
                video._open()
                frame = video.next()

        compose(screen, composer.mosaic(frame))
        pygame.display.flip()

        if RECORD:
            pygame.image.save(screen, f"{OUT_DIR}/f_{count:04d}.png")
        if encoder:
            encoder.write(screen)

        count += 1
        if RECORD_FRAMES and count >= RECORD_FRAMES:
            running = False

        frame = video.next()
        if stop_on_loop and video.restarted:
            running = False
        elif not stop_on_loop:
            clock.tick(FPS)

    if encoder:
        encoder.close()
        print(f"saved {encoder.path}")
    video.close()
    pygame.quit()


if __name__ == "__main__":
    main()
