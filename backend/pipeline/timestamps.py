"""
Timestamp mapping: converts low-confidence / off-pitch frames into
user-facing mistake entries with MM:SS timestamps.
Applies the silence-trim offset so timestamps match the original file.
Merges nearby mistakes into single events.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from . import config as cfg


@dataclass
class Mistake:
    timestamp: str       # "M:SS" in original file time
    time_seconds: float  # raw seconds in original file (start_time)
    start_time: float    # seconds in original file
    end_time: float      # seconds in original file
    type: str            # "pitch" | "rhythm" | "tempo" | "unclear"
    severity: str        # "low" | "medium" | "high"
    description: str     # human-readable
    confidence: float    # how sure are we this is real


def map_mistakes(
    pitch_frames: list[dict],
    rhythm_data: dict | None = None,
    trim_offset: float = 0.0,
) -> list[dict]:
    mistakes: list[Mistake] = []

    # ── Pitch mistakes ───────────────────────────────────────
    _extract_pitch_mistakes(pitch_frames, trim_offset, mistakes)

    # ── Rhythm / Tempo mistakes ──────────────────────────────
    if rhythm_data:
        _extract_rhythm_mistakes(rhythm_data, trim_offset, mistakes)

    # ── Merge nearby mistakes of the same type ───────────────
    pitch_mistakes = _merge_nearby(
        [m for m in mistakes if m.type == "pitch"],
        cfg.MISTAKE_MERGE_WINDOW,
    )
    tempo_mistakes = _merge_nearby(
        [m for m in mistakes if m.type != "pitch"],
        cfg.TEMPO_MERGE_WINDOW,
    )
    merged = pitch_mistakes + tempo_mistakes
    merged.sort(key=lambda m: m.time_seconds)

    return [
        {
            "timestamp": m.timestamp,
            "time_seconds": round(m.time_seconds, 2),
            "start_time": round(m.start_time, 2),
            "end_time": round(m.end_time, 2),
            "type": m.type,
            "severity": m.severity,
            "description": m.description,
            "confidence": round(m.confidence, 2),
        }
        for m in merged
    ]


_NOTE_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")


def _midi_cents_from_nearest(midi_val: float) -> tuple[float, str]:
    nearest = int(round(midi_val))
    signed_cents = (midi_val - nearest) * 100.0
    name = f"{_NOTE_NAMES[nearest % 12]}{(nearest // 12) - 1}"
    return signed_cents, name


def _smooth_solo_frames(frames: list[dict]) -> list[tuple[float, float, float, str, float]]:
    """Return confident voiced frames with vibrato-smoothed pitch centers.

    Each tuple is (time, abs_cents, signed_cents, nearest_note, confidence).
    Smoothing runs strictly inside uninterrupted voiced runs (gap <= 0.12s)
    so vibrato (±50-70 cents around an in-tune note center) does not flip
    individual frames over the deviation threshold, while genuine wrong notes
    (sustained > 0.45s off center) remain intact.
    """
    voiced: list[tuple[int, float, float, float]] = []
    for idx, f in enumerate(frames):
        freq = float(f.get("freq") or f.get("frequency") or 0.0)
        conf = float(f.get("confidence", 0.0) or 0.0)
        is_voiced = bool(f.get("is_voiced", freq > 0))
        if not is_voiced or conf < cfg.CREPE_CONFIDENCE_THRESHOLD or freq <= 0:
            continue
        midi = 69.0 + 12.0 * math.log2(freq / 440.0)
        voiced.append((idx, float(f.get("time", 0.0)), midi, conf))

    if not voiced:
        return []

    half_win = cfg.PITCH_SMOOTH_WINDOW_SEC * 0.5
    max_neighbor_gap = 0.12
    n = len(voiced)
    result: list[tuple[float, float, float, str, float]] = []

    for i in range(n):
        _, t_i, midi_i, conf_i = voiced[i]
        win_vals = [midi_i]
        # Walk backwards within uninterrupted voiced span
        j = i - 1
        prev_t = t_i
        while j >= 0:
            t_j = voiced[j][1]
            if (prev_t - t_j) > max_neighbor_gap or (t_i - t_j) > half_win:
                break
            win_vals.append(voiced[j][2])
            prev_t = t_j
            j -= 1
        # Walk forwards within uninterrupted voiced span
        j = i + 1
        prev_t = t_i
        while j < n:
            t_j = voiced[j][1]
            if (t_j - prev_t) > max_neighbor_gap or (t_j - t_i) > half_win:
                break
            win_vals.append(voiced[j][2])
            prev_t = t_j
            j += 1

        center_midi = float(np.mean(win_vals))
        signed_cents, note_name = _midi_cents_from_nearest(center_midi)
        result.append((t_i, abs(signed_cents), signed_cents, note_name, conf_i))

    return result


def _extract_pitch_mistakes(
    frames: list[dict], trim_offset: float, out: list[Mistake]
) -> None:
    """Flag only sustained off-pitch centers, resilient to natural vibrato."""
    smoothed = _smooth_solo_frames(frames)
    if not smoothed:
        return

    step = cfg.CREPE_STEP_SIZE / 1000.0
    max_gap_break = 0.25

    run_start: float | None = None
    run_last_t: float = 0.0
    run_cents_abs: list[float] = []
    run_cents_signed: list[float] = []
    run_worst_cents = 0.0
    run_worst_note = ""
    run_conf = 0.0

    def flush(run_end: float) -> None:
        nonlocal run_start, run_last_t, run_cents_abs, run_cents_signed
        nonlocal run_worst_cents, run_worst_note, run_conf
        if run_start is None:
            return
        duration = max(0.0, run_end - run_start)
        if duration >= cfg.PITCH_SUSTAINED_MIN_SEC and len(run_cents_abs) >= cfg.PITCH_MIN_RUN_POINTS:
            mean_abs = float(np.mean(run_cents_abs))
            signed_mean = float(np.mean(run_cents_signed))
            direction = "sharp" if signed_mean > 0 else "flat"
            if mean_abs >= cfg.PITCH_DEVIATION_HIGH or run_worst_cents >= cfg.PITCH_DEVIATION_HIGH * 1.15:
                severity = "high"
                desc = (
                    f"Pitch {direction} on {run_worst_note} (~{mean_abs:.0f} cents off)"
                    if run_worst_note
                    else f"Pitch noticeably {direction} (~{mean_abs:.0f} cents off)"
                )
                mistake_conf = min(run_conf, 0.92)
            else:
                severity = "medium"
                desc = f"Pitch drifts {direction} around {run_worst_note or 'this note'} (~{mean_abs:.0f} cents)"
                mistake_conf = min(run_conf * 0.88, 0.82)

            orig_start = run_start + trim_offset
            orig_end = max(orig_start + step, run_end + trim_offset)
            out.append(Mistake(
                timestamp=_format_time(orig_start),
                time_seconds=orig_start,
                start_time=orig_start,
                end_time=orig_end,
                type="pitch",
                severity=severity,
                description=desc,
                confidence=mistake_conf,
            ))
        run_start = None
        run_last_t = 0.0
        run_cents_abs = []
        run_cents_signed = []
        run_worst_cents = 0.0
        run_worst_note = ""
        run_conf = 0.0

    for t, abs_cents, signed_cents, note_name, conf in smoothed:
        if run_start is not None and (t - run_last_t) > max_gap_break:
            flush(run_last_t + step)

        if abs_cents < cfg.PITCH_DEVIATION_MEDIUM:
            if run_start is not None:
                flush(t)
            continue

        if run_start is None:
            run_start = t
        run_last_t = t
        run_cents_abs.append(abs_cents)
        run_cents_signed.append(signed_cents)
        if abs_cents > run_worst_cents:
            run_worst_cents = abs_cents
            run_worst_note = note_name or run_worst_note
        run_conf = max(run_conf, conf)

    if run_start is not None:
        flush(run_last_t + step)


def _extract_rhythm_mistakes(
    rhythm_data: dict, trim_offset: float, out: list[Mistake]
) -> None:
    """Cluster sustained beat-level tempo deviations into cohesive spans."""
    tempo_curve = rhythm_data.get("tempo_curve", [])
    global_tempo = float(rhythm_data.get("tempo", 0) or 0)
    beat_conf = float(rhythm_data.get("beat_confidence", 0.0) or 0.0)
    beat_count = int(rhythm_data.get("beat_count", len(tempo_curve)) or 0)

    if (
        not tempo_curve
        or global_tempo <= 0
        or beat_conf < cfg.TEMPO_MIN_CONFIDENCE
        or beat_count < cfg.TEMPO_MIN_BEATS
    ):
        return

    run_points: list[tuple[float, float, float]] = []

    def flush_tempo_run() -> None:
        nonlocal run_points
        if not run_points:
            return
        start_t = run_points[0][0]
        end_t = run_points[-1][0]
        span = end_t - start_t
        if span >= 2.0 and len(run_points) >= 4:
            bpms = [p[1] for p in run_points]
            devs = [p[2] for p in run_points]
            avg_bpm = float(np.mean(bpms))
            max_dev = max(devs)
            # Determine direction over the sustained span
            faster = sum(1 for b in bpms if b > global_tempo)
            slower = len(bpms) - faster
            direction = "rushing" if faster >= slower else "dragging"

            if max_dev >= cfg.SOLO_TEMPO_DEVIATION_HIGH:
                severity = "high"
                desc = (
                    f"Tempo {direction} significantly here "
                    f"({avg_bpm:.0f} BPM vs {global_tempo:.0f} BPM average)"
                )
            else:
                severity = "medium"
                desc = (
                    f"Tempo drifting ({direction}) in this passage "
                    f"({avg_bpm:.0f} BPM vs {global_tempo:.0f} BPM average)"
                )

            orig_start = start_t + trim_offset
            orig_end = end_t + trim_offset
            out.append(Mistake(
                timestamp=_format_time(orig_start),
                time_seconds=orig_start,
                start_time=orig_start,
                end_time=orig_end,
                type="tempo",
                severity=severity,
                description=desc,
                confidence=round(min(0.85, 0.45 + 0.4 * beat_conf), 2),
            ))
        run_points = []

    for point in tempo_curve:
        t = float(point["time"])
        bpm = float(point["bpm"])
        if bpm <= 0:
            flush_tempo_run()
            continue
        deviation = abs(bpm - global_tempo) / global_tempo

        # Ignore octave-level beat-tracker glitches (exact ~0.5x / ~2.0x flips)
        ratio = bpm / global_tempo
        if 0.45 <= ratio <= 0.56 or 1.80 <= ratio <= 2.20:
            flush_tempo_run()
            continue

        if deviation < cfg.SOLO_TEMPO_DEVIATION_MEDIUM:
            flush_tempo_run()
            continue

        # Check sign consistency: split if rushing switches straight to dragging
        if run_points:
            prev_fast = run_points[-1][1] > global_tempo
            curr_fast = bpm > global_tempo
            gap = t - run_points[-1][0]
            if prev_fast != curr_fast or gap > 3.5:
                flush_tempo_run()

        run_points.append((t, bpm, deviation))

    flush_tempo_run()


def _merge_nearby(mistakes: list[Mistake], window: float) -> list[Mistake]:
    if not mistakes:
        return []

    mistakes.sort(key=lambda m: m.time_seconds)
    merged: list[Mistake] = [mistakes[0]]

    for m in mistakes[1:]:
        prev = merged[-1]
        if m.type == prev.type and (m.start_time - prev.end_time) < window:
            new_start = min(prev.start_time, m.start_time)
            new_end = max(prev.end_time, m.end_time)
            winner = m if _severity_rank(m.severity) > _severity_rank(prev.severity) else prev
            merged[-1] = Mistake(
                timestamp=_format_time(new_start),
                time_seconds=new_start,
                start_time=new_start,
                end_time=new_end,
                type=winner.type,
                severity=winner.severity,
                description=winner.description,
                confidence=max(prev.confidence, m.confidence),
            )
        else:
            merged.append(m)

    return merged


def _severity_rank(s: str) -> int:
    return {"low": 0, "medium": 1, "high": 2}.get(s, 0)


def _format_time(seconds: float) -> str:
    seconds = max(0, seconds)
    mins = int(seconds // 60)
    secs = int(seconds % 60)
    return f"{mins}:{secs:02d}"
