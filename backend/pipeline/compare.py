"""
Reference-vs-Student performance comparison engine.

Reuses the existing Musique audio analysis outputs (`pipeline.analyze` dicts)
to align pitch contours via Dynamic Time Warping (DTW), compare rhythm and tempo
curves, score pitch/rhythm/tempo accuracy relative to the teacher's reference,
and identify timestamped sections where the student's performance differs.
"""
from __future__ import annotations

import math

import librosa
import numpy as np

from . import config as cfg
from .aligner import align_subsequence_and_phrases, extract_voiced_frames
from .assessment_context import compute_comparison_validity
from .scoring import overall_score


def _hz_to_midi(freq: float) -> float:
    if freq <= 0:
        return 0.0
    return 69.0 + 12.0 * math.log2(freq / 440.0)


def _format_ts(seconds: float) -> str:
    seconds = max(0.0, seconds)
    mins = int(seconds // 60)
    secs = int(seconds % 60)
    return f"{mins:02d}:{secs:02d}"


def _extract_voiced(
    pitch_data: list[dict],
    min_conf: float = cfg.CREPE_CONFIDENCE_THRESHOLD,
) -> list[dict]:
    return extract_voiced_frames(pitch_data or [], min_conf=min_conf)


def _align_pitch_contours(
    ref_voiced: list[dict],
    stu_voiced: list[dict],
    max_points: int = 160,
) -> tuple[list[dict], int]:
    """Align voiced reference and student pitch frames using DTW in MIDI space.

    Returns (aligned_points, octave_offset_semitones).
    Each aligned point uses student timestamp as `time` so clicking a timestamp
    maps directly to the student's submitted recording.
    """
    if len(ref_voiced) < 5 or len(stu_voiced) < 5:
        return [], 0

    ref_midi = np.array([_hz_to_midi(p["freq"]) for p in ref_voiced], dtype=float)
    stu_midi = np.array([_hz_to_midi(p["freq"]) for p in stu_voiced], dtype=float)

    # Detect consistent octave difference (e.g., male student singing an octave below teacher)
    median_diff = float(np.median(stu_midi) - np.median(ref_midi))
    octave_offset = 0
    if abs(abs(median_diff) - 12.0) <= 2.0:
        octave_offset = 12 if median_diff > 0 else -12

    stu_midi_norm = stu_midi - octave_offset

    # Subsequence/full DTW in MIDI space
    _, wp = librosa.sequence.dtw(
        X=ref_midi.reshape(1, -1),
        Y=stu_midi_norm.reshape(1, -1),
        metric="euclidean",
    )
    # wp is returned backwards from end to start
    wp = wp[::-1]

    # Collapse multiple matches per student frame so time advances monotonically
    seen_stu: dict[int, list[int]] = {}
    for r_idx, s_idx in wp:
        seen_stu.setdefault(int(s_idx), []).append(int(r_idx))

    aligned_raw: list[dict] = []
    for s_idx in sorted(seen_stu.keys()):
        r_indices = seen_stu[s_idx]
        # Pick median reference index in the matched run
        r_idx = r_indices[len(r_indices) // 2]
        rp = ref_voiced[r_idx]
        sp = stu_voiced[s_idx]

        r_m = ref_midi[r_idx]
        s_m = stu_midi_norm[s_idx]
        cents_diff = round((s_m - r_m) * 100.0, 1)

        aligned_raw.append({
            "time": round(float(sp.get("time", 0.0)), 2),
            "ref_time": round(float(rp.get("time", 0.0)), 2),
            "ref_freq": round(float(rp.get("freq", 0.0)), 2),
            "student_freq": round(float(sp.get("freq", 0.0)), 2),
            "ref_note": rp.get("note", ""),
            "student_note": sp.get("note", ""),
            "cents_diff": cents_diff,
        })

    if len(aligned_raw) <= max_points:
        return aligned_raw, octave_offset

    step = max(1, len(aligned_raw) // max_points)
    return aligned_raw[::step][:max_points], octave_offset


def _smooth_aligned_cents(aligned: list[dict], win_sec: float = cfg.PITCH_SMOOTH_WINDOW_SEC) -> list[float]:
    """Compute vibrato-resilient centered residual (in cents) inside unbroken aligned runs."""
    n = len(aligned)
    if n == 0:
        return []
    half_win = win_sec * 0.5
    max_neighbor_gap = 0.16
    smoothed: list[float] = []
    for i in range(n):
        t_i = float(aligned[i]["time"])
        acc = [float(aligned[i]["cents_diff"])]
        prev = t_i
        j = i - 1
        while j >= 0:
            t_j = float(aligned[j]["time"])
            if (prev - t_j) > max_neighbor_gap or (t_i - t_j) > half_win:
                break
            acc.append(float(aligned[j]["cents_diff"]))
            prev = t_j
            j -= 1
        prev = t_i
        j = i + 1
        while j < n:
            t_j = float(aligned[j]["time"])
            if (t_j - prev) > max_neighbor_gap or (t_j - t_i) > half_win:
                break
            acc.append(float(aligned[j]["cents_diff"]))
            prev = t_j
            j += 1
        smoothed.append(float(np.mean(acc)))
    return smoothed


def _score_aligned_pitch(aligned: list[dict], fallback_score: int) -> tuple[int, float | None, str]:
    if not aligned:
        return int(fallback_score), None, "insufficient_data"

    smoothed = _smooth_aligned_cents(aligned)
    total = 0.0
    abs_diffs: list[float] = []
    signed_diffs: list[float] = []

    for pt, s_cents in zip(aligned, smoothed):
        raw_c = abs(float(pt["cents_diff"]))
        center_c = abs(float(s_cents))
        # Blend smoothed note center with mild instantaneous excursion so symmetrical
        # vibrato stays fair without masking genuine off-pitch singing.
        c = 0.70 * center_c + 0.30 * raw_c
        abs_diffs.append(raw_c)
        signed_diffs.append(float(pt["cents_diff"]))
        if c <= 20:
            total += 1.0
        elif c <= 40:
            total += 0.85
        elif c <= 65:
            total += 0.60
        elif c <= 100:
            total += 0.30
        else:
            total += 0.05

    score = int(round((total / len(aligned)) * 100))
    mean_abs = round(float(np.mean(abs_diffs)), 1)
    mean_signed = float(np.mean(signed_diffs))
    if mean_signed > 15:
        bias = "sharp"
    elif mean_signed < -15:
        bias = "flat"
    else:
        bias = "centered"
    return score, mean_abs, bias


def _is_beat_tracker_octave_artifact(
    ref_bpm: float,
    stu_bpm: float,
    aligned_tempo_rate: float | None,
    stu_beat_conf: float,
    alignment_confidence: float | None = None,
    reference_coverage: float | None = None,
) -> bool:
    """Detect half-time / double-time / harmonic subdivision beat-tracker illusions."""
    if ref_bpm <= 0 or stu_bpm <= 0:
        return False
    ratio = stu_bpm / ref_bpm
    near_octave = any(abs(ratio - m) <= 0.08 * m for m in (0.5, 2.0, 1.5, 2.0 / 3.0))
    trusted_warp = (
        aligned_tempo_rate is not None
        and (alignment_confidence is None or alignment_confidence >= 0.58)
        and (reference_coverage is None or reference_coverage >= 0.65)
    )
    if near_octave:
        if trusted_warp and 0.84 <= aligned_tempo_rate <= 1.18:
            return True
        return stu_beat_conf < 0.62

    # When contour alignment is high confidence and solidly 1:1 in real time, a 5:4 / 4:5
    # rhythmic subdivision ratio is also a beat-tracker illusion rather than true speed change.
    near_subdiv = any(abs(ratio - m) <= 0.06 * m for m in (1.25, 0.8))
    if (
        near_subdiv
        and trusted_warp
        and (alignment_confidence or 0.0) >= 0.65
        and (reference_coverage or 0.0) >= 0.85
        and 0.90 <= float(aligned_tempo_rate or 0.0) <= 1.12
    ):
        return True
    return False


def _compare_rhythm_tempo(
    ref_result: dict,
    stu_result: dict,
    aligned_tempo_rate: float | None = None,
    local_tempo_events: list[dict] | None = None,
    alignment_confidence: float | None = None,
    reference_coverage: float | None = None,
) -> tuple[int, int, float | None]:
    ref_rhythm = ref_result.get("rhythm_data") or {}
    stu_rhythm = stu_result.get("rhythm_data") or {}

    ref_bpm = float(ref_result.get("tempo_bpm") or ref_rhythm.get("tempo") or 0.0)
    stu_bpm = float(stu_result.get("tempo_bpm") or stu_rhythm.get("tempo") or 0.0)
    stu_beat_conf = float(stu_rhythm.get("beat_confidence", 0.0) or 0.0)

    warp_trusted = (
        aligned_tempo_rate is not None
        and aligned_tempo_rate > 0
        and (alignment_confidence is None or alignment_confidence >= 0.58)
        and (reference_coverage is None or reference_coverage >= 0.65)
    )
    eff_warp_rate = aligned_tempo_rate if warp_trusted else None

    octave_artifact = _is_beat_tracker_octave_artifact(
        ref_bpm,
        stu_bpm,
        eff_warp_rate,
        stu_beat_conf,
        alignment_confidence=alignment_confidence,
        reference_coverage=reference_coverage,
    )

    if eff_warp_rate is not None and eff_warp_rate > 0:
        warp_rel_diff = abs(eff_warp_rate - 1.0)
        warp_tempo_score = 100.0 * (1.0 - min(warp_rel_diff * 2.5, 1.0))
    else:
        warp_rel_diff = None
        warp_tempo_score = None

    if ref_bpm > 0 and stu_bpm > 0 and not octave_artifact:
        tempo_diff_bpm = round(float(stu_bpm - ref_bpm), 1)
        bpm_rel_diff = abs(stu_bpm - ref_bpm) / max(float(ref_bpm), 1.0)
        bpm_tempo_score = 100.0 * (1.0 - min(bpm_rel_diff * 2.5, 1.0))
        if warp_tempo_score is not None and stu_beat_conf < 0.65:
            tempo_accuracy = int(max(0, min(100, round(0.45 * bpm_tempo_score + 0.55 * warp_tempo_score))))
        elif warp_tempo_score is not None:
            tempo_accuracy = int(max(0, min(100, round(0.65 * bpm_tempo_score + 0.35 * warp_tempo_score))))
        else:
            tempo_accuracy = int(max(0, min(100, round(bpm_tempo_score))))
    elif warp_tempo_score is not None:
        effective_bpm = round(ref_bpm * eff_warp_rate, 1) if ref_bpm > 0 else stu_bpm
        tempo_diff_bpm = round(effective_bpm - ref_bpm, 1) if ref_bpm > 0 else None
        tempo_accuracy = int(max(0, min(100, round(warp_tempo_score))))
    else:
        tempo_diff_bpm = None
        tempo_accuracy = int(stu_result.get("tempo_score") or 0)

    # Penalize localized rushing / dragging moderately on tempo_accuracy while keeping
    # steady rhythm regularity intact (skip local penalty when strong global offset holds).
    if local_tempo_events and warp_trusted and abs((eff_warp_rate or 1.0) - 1.0) < 0.16:
        local_penalty = min(22, len(local_tempo_events) * 10)
        tempo_accuracy = max(0, tempo_accuracy - local_penalty)

    stu_rhythm_score = int(stu_result.get("rhythm_score") or 0)
    ref_curve = ref_rhythm.get("tempo_curve") or []
    stu_curve = stu_rhythm.get("tempo_curve") or []

    if len(ref_curve) >= 3 and len(stu_curve) >= 3 and ref_bpm > 0 and stu_bpm > 0 and not octave_artifact:
        ref_bpms = np.array([p["bpm"] for p in ref_curve], dtype=float)
        stu_bpms = np.array([p["bpm"] for p in stu_curve], dtype=float)
        # Normalize local BPM curves relative to each track's own tempo to keep rhythm
        # (pulse steadiness) decoupled from global tempo speed.
        ref_rel = ref_bpms / float(ref_bpm)
        stu_rel = stu_bpms / float(stu_bpm)
        x_target = np.linspace(0.0, 1.0, 20)
        ref_interp = np.interp(x_target, np.linspace(0.0, 1.0, len(ref_rel)), ref_rel)
        stu_interp = np.interp(x_target, np.linspace(0.0, 1.0, len(stu_rel)), stu_rel)
        curve_diff = float(np.mean(np.abs(ref_interp - stu_interp)))
        curve_score = int(max(0, min(100, round(100.0 * (1.0 - min(curve_diff * 4.0, 1.0))))))
        rhythm_accuracy = int(round(0.6 * stu_rhythm_score + 0.4 * curve_score))
    else:
        rhythm_accuracy = stu_rhythm_score

    if local_tempo_events:
        rhythm_accuracy = max(0, rhythm_accuracy - min(12, len(local_tempo_events) * 5))

    return rhythm_accuracy, tempo_accuracy, tempo_diff_bpm


def _rebuild_pitch_segment(points: list[dict], cents_vals: list[float]) -> dict:
    start_t = float(points[0]["time"])
    end_t = float(points[-1]["time"])
    abs_mean = float(np.mean([abs(c) for c in cents_vals]))
    signed_mean = float(np.mean(cents_vals))
    severity = "high" if abs_mean >= cfg.PITCH_DEVIATION_HIGH else "medium"
    mid = points[len(points) // 2]
    ref_note = mid.get("ref_note") or "reference"
    stu_note = mid.get("student_note") or "sung note"

    # Guard against +/- oscillation cancelling signed mean into misleading "4 cents flat"
    if abs_mean >= 45 and abs(signed_mean) < 0.45 * abs_mean:
        avg_out = round(abs_mean if signed_mean >= 0 else -abs_mean, 1)
        desc = (
            f"Pitch fluctuated noticeably (~{int(round(abs_mean))} cents average offset vs reference, "
            f"{stu_note} vs {ref_note})."
        )
    else:
        direction = "sharp" if signed_mean >= 0 else "flat"
        mag = int(round(abs(signed_mean)))
        avg_out = round(signed_mean, 1)
        desc = (
            f"Pitch averaged {mag} cents {direction} vs reference "
            f"({stu_note} vs {ref_note})."
        )

    return {
        "start_time": round(start_t, 2),
        "end_time": round(end_t, 2),
        "timestamp_label": f"{_format_ts(start_t)}–{_format_ts(end_t)}",
        "type": "pitch",
        "severity": severity,
        "avg_cents_diff": avg_out,
        "description": desc,
        "_points": points,
        "_cents": cents_vals,
    }


def _detect_difference_segments(
    aligned: list[dict],
    ref_bpm: float | None,
    stu_result: dict,
    *,
    aligned_tempo_rate: float | None = None,
    local_tempo_events: list[dict] | None = None,
    alignment_confidence: float | None = None,
    reference_coverage: float | None = None,
) -> list[dict]:
    pitch_segments: list[dict] = []

    # 1. Pitch divergence runs (vibrato-smoothed center + confidence + gap breaks)
    smoothed = _smooth_aligned_cents(aligned)
    run_points: list[dict] = []
    run_cents: list[float] = []

    def flush_run() -> None:
        nonlocal run_points, run_cents
        if len(run_points) < cfg.PITCH_MIN_RUN_POINTS:
            run_points = []
            run_cents = []
            return
        start_t = float(run_points[0]["time"])
        end_t = float(run_points[-1]["time"])
        if (end_t - start_t) < cfg.PITCH_SUSTAINED_MIN_SEC:
            run_points = []
            run_cents = []
            return

        mean_abs = float(np.mean([abs(c) for c in run_cents]))
        if mean_abs < cfg.PITCH_DEVIATION_MEDIUM * 0.85:
            run_points = []
            run_cents = []
            return

        if (
            pitch_segments
            and (start_t - pitch_segments[-1]["end_time"]) < cfg.MISTAKE_MERGE_WINDOW
        ):
            prev = pitch_segments[-1]
            merged_pts = prev["_points"] + run_points
            merged_cents = prev["_cents"] + run_cents
            pitch_segments[-1] = _rebuild_pitch_segment(merged_pts, merged_cents)
        else:
            pitch_segments.append(_rebuild_pitch_segment(list(run_points), list(run_cents)))

        run_points = []
        run_cents = []

    for idx, pt in enumerate(aligned):
        if run_points and (float(pt["time"]) - float(run_points[-1]["time"])) > cfg.PITCH_GAP_SPLIT_SEC:
            flush_run()
        pt_conf = float(pt.get("confidence", 1.0) or 1.0)
        if pt_conf < cfg.CREPE_CONFIDENCE_THRESHOLD:
            flush_run()
            continue
        if abs(smoothed[idx]) >= cfg.PITCH_DEVIATION_MEDIUM:
            run_points.append(pt)
            run_cents.append(float(pt["cents_diff"]))
        else:
            flush_run()
    flush_run()

    # Strip internal merge scratch keys
    segments: list[dict] = []
    for seg in pitch_segments:
        seg.pop("_points", None)
        seg.pop("_cents", None)
        segments.append(seg)

    # 2. Tempo divergence segments (cohesive global vs localized rushing/dragging)
    tempo_segments: list[dict] = []
    stu_rhythm = stu_result.get("rhythm_data") or {}
    stu_bpm = float(stu_result.get("tempo_bpm") or stu_rhythm.get("tempo") or 0.0)
    stu_beat_conf = float(stu_rhythm.get("beat_confidence", 0.0) or 0.0)
    stu_curve = stu_rhythm.get("tempo_curve") or []

    warp_trusted = (
        aligned_tempo_rate is not None
        and aligned_tempo_rate > 0
        and (alignment_confidence is None or alignment_confidence >= 0.58)
        and (reference_coverage is None or reference_coverage >= 0.65)
    )
    eff_warp_rate = aligned_tempo_rate if warp_trusted else None

    octave_artifact = bool(
        ref_bpm
        and stu_bpm
        and _is_beat_tracker_octave_artifact(
            float(ref_bpm),
            stu_bpm,
            eff_warp_rate,
            stu_beat_conf,
            alignment_confidence=alignment_confidence,
            reference_coverage=reference_coverage,
        )
    )

    # First check cohesive global tempo difference vs reference BPM
    global_warp_diff = abs((eff_warp_rate or 1.0) - 1.0) if eff_warp_rate else 0.0
    global_tempo_rel: float | None = None
    global_tempo_seg: dict | None = None
    if (
        ref_bpm
        and ref_bpm > 0
        and (
            (
                stu_bpm > 0
                and not octave_artifact
                and stu_beat_conf >= cfg.TEMPO_MIN_CONFIDENCE
                and abs(stu_bpm - ref_bpm) / ref_bpm >= cfg.COMP_TEMPO_DEVIATION_MEDIUM
            )
            or (eff_warp_rate is not None and global_warp_diff >= cfg.COMP_TEMPO_DEVIATION_MEDIUM)
        )
    ):
        if aligned:
            span_start = float(aligned[0]["time"])
            span_end = float(aligned[-1]["time"])
        else:
            span_start = 0.0
            span_end = float(stu_result.get("duration_seconds") or 0.0)

        if stu_bpm > 0 and not octave_artifact and abs(stu_bpm - ref_bpm) / ref_bpm >= cfg.COMP_TEMPO_DEVIATION_MEDIUM:
            eff_bpm = stu_bpm
        else:
            eff_bpm = float(ref_bpm) * float(eff_warp_rate or 1.0)

        rel = (eff_bpm - float(ref_bpm)) / float(ref_bpm)
        if abs(rel) >= cfg.COMP_TEMPO_DEVIATION_MEDIUM and (span_end - span_start) >= cfg.TEMPO_SEGMENT_MIN_SEC:
            global_tempo_rel = rel
            direction = "faster" if rel > 0 else "slower"
            global_tempo_seg = {
                "start_time": round(span_start, 2),
                "end_time": round(span_end, 2),
                "timestamp_label": f"{_format_ts(span_start)}–{_format_ts(span_end)}",
                "type": "tempo",
                "severity": "high" if abs(rel) >= 0.25 else "medium",
                "avg_cents_diff": None,
                "description": (
                    f"Steady overall pacing around {round(eff_bpm)} BPM was "
                    f"{abs(round(eff_bpm - float(ref_bpm)))} BPM {direction} than the {round(ref_bpm)} BPM reference."
                ),
            }

    # Emit genuine localized rushing/dragging from trusted DTW warp (filtering noise opposite to steady global shift)
    filtered_local_events = []
    if warp_trusted:
        for ev in (local_tempo_events or []):
            kind = ev["kind"]
            if global_tempo_rel is not None:
                if global_tempo_rel >= 0.16 and kind == "dragging":
                    continue
                if global_tempo_rel <= -0.16 and kind == "rushing":
                    continue
            filtered_local_events.append(ev)

    for ev in filtered_local_events:
        s_t = float(ev["start_time"])
        e_t = float(ev["end_time"])
        kind = ev["kind"]
        ratio = float(ev["warp_ratio"])
        pct = int(round(abs(ratio - 1.0) * 100))
        sev = "high" if (ratio >= 1.32 or ratio <= 0.72) else "medium"
        tempo_segments.append({
            "start_time": round(s_t, 2),
            "end_time": round(e_t, 2),
            "timestamp_label": f"{_format_ts(s_t)}–{_format_ts(e_t)}",
            "type": "tempo",
            "severity": sev,
            "avg_cents_diff": None,
            "description": (
                f"Localized {kind} in this passage (~{pct}% {('faster' if kind == 'rushing' else 'slower')} than reference pulse)."
            ),
        })

    if global_tempo_seg is not None:
        # Show the cohesive global pacing summary whenever localized cards don't replace it
        if not tempo_segments or abs(global_tempo_rel or 0.0) >= 0.20:
            tempo_segments.append(global_tempo_seg)
    elif (
        not tempo_segments
        and ref_bpm
        and ref_bpm > 0
        and stu_curve
        and stu_beat_conf >= cfg.TEMPO_MIN_CONFIDENCE
        and not octave_artifact
    ):
        # Cluster contiguous beat-curve deviations >= threshold (min 2.5s, merge < 5.0s)
        t_run: list[tuple[float, float]] = []

        def flush_tempo_run() -> None:
            nonlocal t_run
            if len(t_run) >= 3 and (t_run[-1][0] - t_run[0][0]) >= cfg.TEMPO_SEGMENT_MIN_SEC:
                s_t = t_run[0][0]
                e_t = t_run[-1][0]
                avg_b = float(np.mean([p[1] for p in t_run]))
                rel_b = (avg_b - float(ref_bpm)) / float(ref_bpm)
                direction = "faster" if rel_b > 0 else "slower"
                sev = "high" if abs(rel_b) >= 0.25 else "medium"
                if tempo_segments and (s_t - tempo_segments[-1]["end_time"]) < cfg.TEMPO_MERGE_WINDOW:
                    prev = tempo_segments[-1]
                    prev["end_time"] = round(e_t, 2)
                    prev["timestamp_label"] = f"{_format_ts(prev['start_time'])}–{_format_ts(e_t)}"
                    if sev == "high":
                        prev["severity"] = "high"
                else:
                    tempo_segments.append({
                        "start_time": round(s_t, 2),
                        "end_time": round(e_t, 2),
                        "timestamp_label": f"{_format_ts(s_t)}–{_format_ts(e_t)}",
                        "type": "tempo",
                        "severity": sev,
                        "avg_cents_diff": None,
                        "description": (
                            f"Tempo averaged {round(avg_b)} BPM ({abs(round(avg_b - float(ref_bpm)))} BPM "
                            f"{direction} than the {round(ref_bpm)} BPM reference)."
                        ),
                    })
            t_run = []

        for pt in stu_curve:
            t_val = float(pt.get("time", 0.0))
            bpm_val = float(pt.get("bpm", 0.0))
            if bpm_val <= 0:
                flush_tempo_run()
                continue
            rel = abs(bpm_val - float(ref_bpm)) / float(ref_bpm)
            if rel < cfg.COMP_TEMPO_DEVIATION_MEDIUM:
                flush_tempo_run()
                continue
            if t_run and ((t_val - t_run[-1][0]) > 3.5 or (t_run[-1][1] > ref_bpm) != (bpm_val > ref_bpm)):
                flush_tempo_run()
            t_run.append((t_val, bpm_val))
        flush_tempo_run()

    segments.extend(tempo_segments)
    segments.sort(key=lambda s: s["start_time"])
    return segments


def _build_improvement_areas(
    pitch_accuracy: int,
    rhythm_accuracy: int,
    tempo_accuracy: int,
    mean_abs_cents: float | None,
    pitch_bias: str,
    tempo_diff_bpm: float | None,
    ref_bpm: float | None,
    octave_offset: int,
    segments: list[dict],
    *,
    is_transposed: bool = False,
    reference_coverage: float = 1.0,
    spoken_segments: list[dict] | None = None,
    omitted_sections: list[dict] | None = None,
) -> list[str]:
    areas: list[str] = []

    if octave_offset != 0:
        reg = "higher" if octave_offset > 0 else "lower"
        if abs(octave_offset) in (12, 24) and not is_transposed:
            areas.append(
                f"You performed one octave {reg} than the reference track; pitch comparison was aligned to your register."
            )
        else:
            st_mag = abs(octave_offset)
            areas.append(
                f"Transposition detected: performance was consistently ~{st_mag} semitones {reg} than reference and aligned before local pitch scoring."
            )

    if spoken_segments:
        areas.append(
            f"Spoken section(s) excluded from pitch scoring ({len(spoken_segments)} spoken segment detected)."
        )

    if reference_coverage < 0.85:
        pct = int(round(reference_coverage * 100))
        areas.append(
            f"Reference coverage was {pct}% — some sections of the reference melody were omitted or not performed."
        )

    if pitch_accuracy < 75 and mean_abs_cents is not None:
        bias_note = f" (tending {pitch_bias})" if pitch_bias in ("sharp", "flat") else ""
        areas.append(
            f"Focus on pitch matching: average deviation from reference was {mean_abs_cents:.0f} cents{bias_note}."
        )
    elif pitch_accuracy >= 85:
        areas.append("Strong pitch alignment with the teacher's reference melody.")

    if tempo_diff_bpm is not None and ref_bpm and abs(tempo_diff_bpm) >= 6:
        dir_word = "faster" if tempo_diff_bpm > 0 else "slower"
        areas.append(
            f"Adjust pacing: your tempo averaged {abs(tempo_diff_bpm):.1f} BPM {dir_word} than the reference ({ref_bpm:.0f} BPM)."
        )
    elif tempo_accuracy >= 85:
        areas.append("Tempo closely matched the reference track.")

    if rhythm_accuracy < 75:
        areas.append("Practice with a steady pulse or along with the reference track to tighten beat regularity.")

    pitch_segs = [s for s in segments if s["type"] == "pitch"]
    if pitch_segs:
        top = ", ".join(s["timestamp_label"] for s in pitch_segs[:3])
        areas.append(f"Revisit flagged pitch sections: {top}.")

    if not areas:
        areas.append("Solid overall match with the reference recording — keep refining dynamics and phrasing.")

    return areas


def _resolve_key_mode(
    key_mode: str | None,
    allow_octave_shift: bool | None,
    allow_transposition: bool | None,
) -> tuple[str, bool]:
    if key_mode in ("exact_key", "allow_octave", "allow_transposition"):
        return key_mode, (key_mode != "exact_key")
    if allow_transposition is True:
        return "allow_transposition", True
    if allow_transposition is False:
        if allow_octave_shift is False:
            return "exact_key", False
        return "allow_octave", True
    if allow_octave_shift is False:
        return "exact_key", False
    return "allow_octave", True


def _compare_to_reference_full_dtw(reference_result: dict, student_result: dict) -> dict:
    """Preserved full-sequence DTW fallback implementation."""
    ref_voiced = _extract_voiced(reference_result.get("pitch_data") or [], min_conf=0.4)
    stu_voiced = _extract_voiced(student_result.get("pitch_data") or [], min_conf=0.4)

    aligned_pitch, octave_offset = _align_pitch_contours(ref_voiced, stu_voiced)
    pitch_accuracy, mean_abs_cents, pitch_bias = _score_aligned_pitch(
        aligned_pitch,
        fallback_score=int(student_result.get("pitch_score") or 0),
    )

    rhythm_accuracy, tempo_accuracy, tempo_diff_bpm = _compare_rhythm_tempo(
        reference_result, student_result
    )
    stu_stability = int(student_result.get("vocal_stability_score") or 80)
    comp_overall = overall_score(pitch_accuracy, rhythm_accuracy, tempo_accuracy, stu_stability)

    ref_bpm = reference_result.get("tempo_bpm")
    stu_bpm = student_result.get("tempo_bpm")
    ref_key = reference_result.get("key_detected")
    stu_key = student_result.get("key_detected")
    key_match = bool(ref_key and stu_key and ref_key == stu_key)

    segments = _detect_difference_segments(aligned_pitch, ref_bpm, student_result)
    areas = _build_improvement_areas(
        pitch_accuracy=pitch_accuracy,
        rhythm_accuracy=rhythm_accuracy,
        tempo_accuracy=tempo_accuracy,
        mean_abs_cents=mean_abs_cents,
        pitch_bias=pitch_bias,
        tempo_diff_bpm=tempo_diff_bpm,
        ref_bpm=ref_bpm,
        octave_offset=octave_offset,
        segments=segments,
    )

    comparison = {
        "overall_comparison_score": comp_overall,
        "pitch_accuracy": pitch_accuracy,
        "rhythm_accuracy": rhythm_accuracy,
        "tempo_accuracy": tempo_accuracy,
        "vocal_stability_score": stu_stability,
        "mean_abs_cents_diff": mean_abs_cents,
        "pitch_bias": pitch_bias,
        "octave_offset_semitones": octave_offset,
        "key_mode": "allow_octave",
        "is_transposed": False,
        "reference_coverage": 1.0,
        "alignment_confidence": 0.7,
        "alignment_method": "full_sequence_dtw",
        "spoken_segments": [],
        "long_pauses": [],
        "omitted_sections": [],
        "repeated_sections": [],
        "reference_tempo_bpm": ref_bpm,
        "student_tempo_bpm": stu_bpm,
        "tempo_diff_bpm": tempo_diff_bpm,
        "reference_key": ref_key,
        "student_key": stu_key,
        "key_match": key_match,
        "reference_duration_seconds": reference_result.get("duration_seconds"),
        "student_duration_seconds": student_result.get("duration_seconds"),
        "aligned_pitch_comparison": aligned_pitch,
        "reference_waveform": reference_result.get("waveform_data") or [],
        "student_waveform": student_result.get("waveform_data") or [],
        "reference_pitch_data": (reference_result.get("pitch_data") or [])[:250],
        "student_pitch_data": (student_result.get("pitch_data") or [])[:250],
        "difference_segments": segments,
        "areas_for_improvement": areas,
    }
    comparison["validity"] = compute_comparison_validity(
        reference_result, student_result, comparison
    )
    return comparison


def compare_to_reference(
    reference_result: dict,
    student_result: dict,
    *,
    key_mode: str | None = None,
    allow_octave_shift: bool | None = None,
    allow_transposition: bool | None = None,
    use_legacy_fallback: bool = False,
) -> dict:
    """Compare an analyzed student performance dict against an analyzed reference track dict."""
    if use_legacy_fallback:
        return _compare_to_reference_full_dtw(reference_result, student_result)

    resolved_mode, allow_oct = _resolve_key_mode(key_mode, allow_octave_shift, allow_transposition)

    ref_voiced = _extract_voiced(reference_result.get("pitch_data") or [])
    stu_voiced = _extract_voiced(student_result.get("pitch_data") or [])

    if len(ref_voiced) < 5 or len(stu_voiced) < 5:
        return _compare_to_reference_full_dtw(reference_result, student_result)

    align_info = align_subsequence_and_phrases(
        ref_voiced,
        stu_voiced,
        key_mode=resolved_mode,
        allow_octave_shift=allow_oct,
    )
    aligned_pitch = align_info["aligned"]
    # Musique convention: octave_offset_semitones = student - reference (e.g. A3 vs A4 => -12)
    octave_offset = -int(align_info["octave_shift_semitones"])
    reference_coverage = float(align_info["reference_coverage"])
    aligned_tempo_rate = float(align_info["aligned_tempo_rate"])
    local_tempo_events = align_info["local_tempo_events"]

    alignment_confidence = float(align_info["alignment_confidence"])

    pitch_accuracy, mean_abs_cents, pitch_bias = _score_aligned_pitch(
        aligned_pitch,
        fallback_score=int(student_result.get("pitch_score") or 0),
    )

    rhythm_accuracy, tempo_accuracy, tempo_diff_bpm = _compare_rhythm_tempo(
        reference_result,
        student_result,
        aligned_tempo_rate=aligned_tempo_rate,
        local_tempo_events=local_tempo_events,
        alignment_confidence=alignment_confidence,
        reference_coverage=reference_coverage,
    )
    stu_stability = int(student_result.get("vocal_stability_score") or 80)
    comp_overall = overall_score(pitch_accuracy, rhythm_accuracy, tempo_accuracy, stu_stability)

    # Guard against partial takes receiving a falsely inflated overall score
    if reference_coverage < 0.80:
        coverage_cap = int(round(35 + 65 * reference_coverage))
        comp_overall = min(comp_overall, coverage_cap)

    ref_bpm = reference_result.get("tempo_bpm")
    stu_bpm = student_result.get("tempo_bpm")
    ref_key = reference_result.get("key_detected")
    stu_key = student_result.get("key_detected")
    key_match = bool(ref_key and stu_key and ref_key == stu_key)

    segments = _detect_difference_segments(
        aligned_pitch,
        ref_bpm,
        student_result,
        aligned_tempo_rate=aligned_tempo_rate,
        local_tempo_events=local_tempo_events,
        alignment_confidence=alignment_confidence,
        reference_coverage=reference_coverage,
    )
    areas = _build_improvement_areas(
        pitch_accuracy=pitch_accuracy,
        rhythm_accuracy=rhythm_accuracy,
        tempo_accuracy=tempo_accuracy,
        mean_abs_cents=mean_abs_cents,
        pitch_bias=pitch_bias,
        tempo_diff_bpm=tempo_diff_bpm,
        ref_bpm=ref_bpm,
        octave_offset=octave_offset,
        segments=segments,
        is_transposed=bool(align_info["is_transposed"]),
        reference_coverage=reference_coverage,
        spoken_segments=align_info["spoken_segments"],
        omitted_sections=align_info["omitted_sections"],
    )

    comparison = {
        "overall_comparison_score": comp_overall,
        "pitch_accuracy": pitch_accuracy,
        "rhythm_accuracy": rhythm_accuracy,
        "tempo_accuracy": tempo_accuracy,
        "vocal_stability_score": stu_stability,
        "mean_abs_cents_diff": mean_abs_cents,
        "pitch_bias": pitch_bias,
        "octave_offset_semitones": octave_offset,
        "detected_transposition_semitones": octave_offset,
        "detected_transposition_cents": octave_offset * 100,
        "key_mode": resolved_mode,
        "is_transposed": bool(align_info["is_transposed"]),
        "exact_key_mae_semitones": align_info["exact_key_mae"],
        "reference_coverage": reference_coverage,
        "alignment_confidence": align_info["alignment_confidence"],
        "alignment_method": align_info["alignment_method"],
        "aligned_tempo_rate": aligned_tempo_rate,
        "spoken_segments": align_info["spoken_segments"],
        "long_pauses": align_info["long_pauses"],
        "omitted_sections": align_info["omitted_sections"],
        "repeated_sections": align_info["repeated_sections"],
        "reference_tempo_bpm": ref_bpm,
        "student_tempo_bpm": stu_bpm,
        "tempo_diff_bpm": tempo_diff_bpm,
        "reference_key": ref_key,
        "student_key": stu_key,
        "key_match": key_match,
        "reference_duration_seconds": reference_result.get("duration_seconds"),
        "student_duration_seconds": student_result.get("duration_seconds"),
        "aligned_pitch_comparison": aligned_pitch,
        "reference_waveform": reference_result.get("waveform_data") or [],
        "student_waveform": student_result.get("waveform_data") or [],
        "reference_pitch_data": (reference_result.get("pitch_data") or [])[:250],
        "student_pitch_data": (student_result.get("pitch_data") or [])[:250],
        "difference_segments": segments,
        "areas_for_improvement": areas,
    }
    comparison["validity"] = compute_comparison_validity(
        reference_result, student_result, comparison
    )
    return comparison
