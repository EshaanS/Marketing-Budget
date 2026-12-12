"""Turns creatives into images the model can read. Videos become a timestamped contact sheet of the footage that
actually played: when segment reports give a playback window, only that window is sampled."""
from __future__ import annotations

import base64
import functools

import cv2
import numpy as np

from . import data


def playback_window(delivery_ids: list[str], as_of: str):
    segs = [s for d in delivery_ids for s in data.segments(d, as_of)]
    return (min(s["segment_start_ms"] for s in segs), max(s["segment_end_ms"] for s in segs)) if segs else None


def stamp(ms: float) -> str:
    return f"{int(ms // 60000):02d}:{ms % 60000 / 1000:04.1f}"


def _jpeg(img) -> str:
    return base64.standard_b64encode(cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 85])[1].tobytes()).decode()


def _gallery(cards: list[str]) -> tuple[str, str]:
    tiles = []
    for n, p in enumerate(cards, 1):
        img = cv2.imdecode(np.fromfile(data.DATASET / p.strip(), np.uint8), cv2.IMREAD_COLOR)
        img = cv2.resize(img, (int(img.shape[1] * 480 / img.shape[0]), 480), interpolation=cv2.INTER_AREA)
        bar = np.zeros((26, img.shape[1], 3), np.uint8)
        cv2.putText(bar, f"card {n}", (6, 19), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1, cv2.LINE_AA)
        tiles.append(np.vstack([bar, img]))
    w = max(t.shape[1] for t in tiles)
    tiles = [cv2.copyMakeBorder(t, 0, 0, 0, w - t.shape[1], cv2.BORDER_CONSTANT) for t in tiles]
    tiles += [np.zeros_like(tiles[0])] * (-len(tiles) % 4 if len(tiles) > 4 else 0)
    step = 4 if len(tiles) > 4 else len(tiles)
    sheet = np.vstack([np.hstack(tiles[i:i + step]) for i in range(0, len(tiles), step)])
    return _jpeg(sheet), f"swipeable gallery of {len(cards)} cards in order, each labeled with its position"


@functools.lru_cache(maxsize=256)
def render(media_path: str, window=None) -> tuple[str, str]:
    """Returns (base64 jpeg, description)."""
    cards = [p for p in media_path.splitlines() if p.strip()]
    if len(cards) > 1:
        return _gallery(cards)
    path = data.DATASET / cards[0]
    if path.suffix.lower() != ".mp4":
        img = cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_COLOR)
        s = min(1, 1000 / max(img.shape[:2]))
        return _jpeg(cv2.resize(img, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)), "still image, shown in full"
    cap = cv2.VideoCapture(str(path))
    total = 1000 * cap.get(cv2.CAP_PROP_FRAME_COUNT) / (cap.get(cv2.CAP_PROP_FPS) or 30)
    a, b = window or (0, total)
    b = min(b, total)
    n = 6 if window else 8
    edge = min(150, (b - a) / 10)
    if window:
        times = np.linspace(a + edge, b - edge, n)
    else:  # weight the opening: 0s, 1s, 2.5s, then evenly to the end
        times = np.concatenate([[edge, 1000, 2500], np.linspace(4000, b - edge, n - 3)]) if b > 5500 else np.linspace(edge, b - edge, n)
    tiles = []
    for t in times:
        cap.set(cv2.CAP_PROP_POS_MSEC, float(t))
        ok, f = cap.read()
        if not ok:
            continue
        f = cv2.resize(f, (360, int(f.shape[0] * 360 / f.shape[1])), interpolation=cv2.INTER_AREA)
        bar = np.zeros((26, 360, 3), np.uint8)
        cv2.putText(bar, stamp(t), (6, 19), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1, cv2.LINE_AA)
        tiles.append(np.vstack([bar, f]))
    cap.release()
    cols = (len(tiles) + 1) // 2
    tiles += [np.zeros_like(tiles[0])] * (cols * 2 - len(tiles))
    sheet = np.vstack([np.hstack(tiles[:cols]), np.hstack(tiles[cols:])])
    note = (f"frames from the playback window {stamp(a)}-{stamp(b)} ({(b - a) / 1000:.1f}s) that ran in this delivery"
            if window else f"frames across the full {total / 1000:.1f}s video")
    return _jpeg(sheet), note + "; each frame is labeled with its time in the original video"
