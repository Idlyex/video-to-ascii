#!/usr/bin/env bash
# Fullscreen ASCII video. Pass a video path or drop it on this script.
cd "$(dirname "$0")" || exit 1
if [ "$#" -eq 0 ]; then
    exec python3 video_to_ascii.py 1.mp4 --full
fi
exec python3 video_to_ascii.py "$1" --full "${@:2}"
