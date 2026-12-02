#!/usr/bin/env bash
# Play/convert a video as ASCII art. Pass any video path, or drop it on this
# script. With no arguments it plays 1.mp4 from the script's directory.
cd "$(dirname "$0")" || exit 1
exec python3 video_to_ascii.py "$@"
