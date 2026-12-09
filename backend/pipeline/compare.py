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


def _extract_voiced(pitch_data: list[dict]) -> list[dict]:
    return [
        p for p in (pitch_data or [])
        if (p.get("freq") or 0) > 0 and (p.get("confidence") or 0) >= 0.4
    ]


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


def _score_aligned_pitch(aligned: list[dict], fallback_score: int) -> tuple[int, float | None, str]:
    if not aligned:
        return int(fallback_score), None, "insufficient_data"

    total = 0.0
    abs_diffs: list[float] = []
    signed_diffs: list[float] = []

    for pt in aligned:
        c = abs(pt["cents_diff"])
        abs_diffs.append(c)
        signed_diffs.append(pt["cents_diff"])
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


def _compare_rhythm_tempo(ref_result: dict, stu_result: dict) -> tuple[int, int, float | None]:
    ref_rhythm = ref_result.get("rhythm_data") or {}
    stu_rhythm = stu_result.get("rhythm_data") or {}

    ref_bpm = ref_result.get("tempo_bpm") or ref_rhythm.get("tempo") or 0.0
    stu_bpm = stu_result.get("tempo_bpm") or stu_rhythm.get("tempo") or 0.0

    if ref_bpm > 0 and stu_bpm > 0:
        tempo_diff_bpm = round(float(stu_bpm - ref_bpm), 1)
        rel_diff = abs(stu_bpm - ref_bpm) / max(float(ref_bpm), 1.0)
        tempo_accuracy = int(max(0, min(100, round(100.0 * (1.0 - min(rel_diff * 2.5, 1.0))))))
    else:
        tempo_diff_bpm = None
        tempo_accuracy = int(stu_result.get("tempo_score") or 0)

    stu_rhythm_score = int(stu_result.get("rhythm_score") or 0)
    ref_curve = ref_rhythm.get("tempo_curve") or []
    stu_curve = stu_rhythm.get("tempo_curve") or []

    if len(ref_curve) >= 3 and len(stu_curve) >= 3 and ref_bpm > 0 and stu_bpm > 0:
        ref_bpms = np.array([p["bpm"] for p in ref_curve], dtype=float)
        stu_bpms = np.array([p["bpm"] for p in stu_curve], dtype=float)
        # Normalize local BPM curves relative to each track's tempo to compare phrasing/steadiness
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

    return rhythm_accuracy, tempo_accuracy, tempo_diff_bpm


def _detect_difference_segments(
    aligned: list[dict],
    ref_bpm: float | None,
    stu_result: dict,
) -> list[dict]:
    segments: list[dict] = []

    # 1. Pitch divergence runs
    run_points: list[dict] = []

    def flush_run() -> None:
        nonlocal run_points
        if len(run_points) < 2:
            run_points = []
            return
        start_t = run_points[0]["time"]
        end_t = run_points[-1]["time"]
        if end_t - start_t < 0.35:
            run_points = []
            return
        avg_cents = float(np.mean([p["cents_diff"] for p in run_points]))
        abs_avg = abs(avg_cents)
        severity = "high" if abs_avg >= cfg.PITCH_DEVIATION_HIGH else "medium"
        direction = "sharp" if avg_cents > 0 else "flat"

        # Find representative notes
        mid = run_points[len(run_points) // 2]
        ref_note = mid.get("ref_note") or "reference"
        stu_note = mid.get("student_note") or "sung note"

        if segments and segments[-1]["type"] == "pitch" and (start_t - segments[-1]["end_time"]) < cfg.MISTAKE_MERGE_WINDOW:
            prev = segments[-1]
            prev["end_time"] = round(end_t, 2)
            prev["timestamp_label"] = f"{_format_ts(prev['start_time'])}–{_format_ts(end_t)}"
            if severity == "high":
                prev["severity"] = "high"
            run_points = []
            return

        segments.append({
            "start_time": round(start_t, 2),
            "end_time": round(end_t, 2),
            "timestamp_label": f"{_format_ts(start_t)}–{_format_ts(end_t)}",
            "type": "pitch",
            "severity": severity,
            "avg_cents_diff": round(avg_cents, 1),
            "description": (
                f"Pitch averaged {int(round(abs_avg))} cents {direction} vs reference "
                f"({stu_note} vs {ref_note})."
            ),
        })
        run_points = []

    for pt in aligned:
        if abs(pt["cents_diff"]) >= cfg.PITCH_DEVIATION_MEDIUM:
            run_points.append(pt)
        else:
            flush_run()
    flush_run()

    # 2. Tempo divergence sections vs reference BPM
    stu_curve = (stu_result.get("rhythm_data") or {}).get("tempo_curve") or []
    if ref_bpm and ref_bpm > 0 and stu_curve:
        last_tempo_t = -999.0
        for pt in stu_curve:
            t = float(pt.get("time", 0.0))
            bpm = float(pt.get("bpm", 0.0))
            if bpm <= 0:
                continue
            rel = (bpm - ref_bpm) / ref_bpm
            if abs(rel) >= 0.15 and (t - last_tempo_t) >= 4.0:
                direction = "faster" if rel > 0 else "slower"
                end_t = round(t + 2.0, 2)
                segments.append({
                    "start_time": round(t, 2),
                    "end_time": end_t,
                    "timestamp_label": f"{_format_ts(t)}–{_format_ts(end_t)}",
                    "type": "tempo",
                    "severity": "high" if abs(rel) >= 0.25 else "medium",
                    "avg_cents_diff": None,
                    "description": (
                        f"Tempo at {round(bpm)} BPM was {abs(round(bpm - ref_bpm))} BPM "
                        f"{direction} than the {round(ref_bpm)} BPM reference."
                    ),
                })
                last_tempo_t = t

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
) -> list[str]:
    areas: list[str] = []

    if octave_offset != 0:
        reg = "higher" if octave_offset > 0 else "lower"
        areas.append(
            f"You performed one octave {reg} than the reference track; pitch comparison was aligned to your register."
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


def compare_to_reference(reference_result: dict, student_result: dict) -> dict:
    """Compare an analyzed student performance dict against an analyzed reference track dict."""
    ref_voiced = _extract_voiced(reference_result.get("pitch_data") or [])
    stu_voiced = _extract_voiced(student_result.get("pitch_data") or [])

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
