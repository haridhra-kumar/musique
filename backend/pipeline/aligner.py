"""
Subsequence alignment, Singing Voice Activity Detection (SVAD), transposition
mode selection, coverage metrics, and local DTW warp analysis.

All alignment scores and contour mappings remain 100% deterministic.
"""
from __future__ import annotations

import math
from typing import Any

import librosa
import numpy as np

from . import config as cfg


def _frame_freq(f: dict) -> float:
    return float(f.get("freq") or f.get("frequency") or 0.0)


def extract_voiced_frames(
    pitch_data: list[dict],
    min_conf: float = cfg.CREPE_CONFIDENCE_THRESHOLD,
) -> list[dict]:
    """Return time-sorted voiced frames that meet confidence and pitch bounds."""
    voiced = [
        f
        for f in (pitch_data or [])
        if f.get("is_voiced", True)
        and _frame_freq(f) > 0
        and float(f.get("confidence", 0.0) or 0.0) >= min_conf
    ]
    voiced.sort(key=lambda f: float(f.get("time", 0.0)))
    return voiced


def _to_midi(freqs: np.ndarray) -> np.ndarray:
    return 69.0 + 12.0 * np.log2(np.maximum(freqs, 1e-3) / 440.0)


def _smooth_contiguous_midi(times: np.ndarray, midi: np.ndarray, win_sec: float = 0.20) -> np.ndarray:
    """Centered rolling average inside uninterrupted voiced spans (gap <= 0.085s)."""
    n = len(midi)
    if n < 3:
        return midi.copy()
    half_win = win_sec * 0.5
    out = np.empty(n, dtype=float)
    for i in range(n):
        acc = [midi[i]]
        t_i = times[i]
        prev = t_i
        j = i - 1
        while j >= 0 and (prev - times[j]) <= 0.085 and (t_i - times[j]) <= half_win:
            acc.append(midi[j])
            prev = times[j]
            j -= 1
        prev = t_i
        j = i + 1
        while j < n and (times[j] - prev) <= 0.085 and (times[j] - t_i) <= half_win:
            acc.append(midi[j])
            prev = times[j]
            j += 1
        out[i] = float(np.mean(acc))
    return out


def compute_svad_features(voiced_frames: list[dict]) -> dict[str, Any]:
    """Distinguish sustained musical vocalization from conversational speech."""
    n = len(voiced_frames)
    if n == 0:
        return {
            "is_singing": False,
            "reason": "empty",
            "dwell_ratio": 0.0,
            "median_conf": 0.0,
            "median_abs_dpitch_dt": 0.0,
            "pitch_span": 0.0,
            "duration": 0.0,
            "frame_count": 0,
        }

    times = np.array([float(f["time"]) for f in voiced_frames], dtype=float)
    freqs = np.array([_frame_freq(f) for f in voiced_frames], dtype=float)
    confs = np.array([float(f.get("confidence", 0.0) or 0.0) for f in voiced_frames], dtype=float)
    midi = _to_midi(freqs)
    smooth_midi = _smooth_contiguous_midi(times, midi, win_sec=0.20)

    duration = float(times[-1] - times[0]) if n > 1 else 0.0
    median_conf = float(np.median(confs))
    pitch_span = float(np.percentile(midi, 95) - np.percentile(midi, 5)) if n >= 4 else 0.0

    # Continuous frame dwell: mark frames belonging to unbroken (>= 0.20s) runs
    # where vibrato-smoothed pitch slope stays musically controlled (|dp/dt| <= 3.5 st/s
    # or step change <= 0.45 st per neighbor).
    dwell_flags = np.zeros(n, dtype=bool)
    run_start_idx = 0
    for i in range(1, n + 1):
        break_run = False
        if i == n:
            break_run = True
        else:
            dt = times[i] - times[i - 1]
            dp = abs(smooth_midi[i] - smooth_midi[i - 1])
            if dt > 0.085 or (dt > 0 and (dp / max(dt, 0.015)) > 4.2 and dp > 0.35):
                break_run = True
        if break_run:
            run_dur = times[i - 1] - times[run_start_idx]
            if run_dur >= 0.22 and (i - run_start_idx) >= 5:
                dwell_flags[run_start_idx:i] = True
            run_start_idx = i

    dwell_ratio = float(np.mean(dwell_flags))

    # Rapid pitch jitter velocity across valid adjacent steps
    rates: list[float] = []
    for i in range(1, n):
        dt = times[i] - times[i - 1]
        if 0.005 <= dt <= 0.085:
            rates.append(abs(midi[i] - midi[i - 1]) / dt)
    median_dp_dt = float(np.median(rates)) if rates else 0.0

    # Decision criteria calibrated for spoken intro vs sung performance
    is_singing = True
    reason = "sustained_pitch"
    if n < 6 or duration < 0.22:
        is_singing = False
        reason = "too_short"
    elif dwell_ratio < 0.24:
        is_singing = False
        reason = "low_sustained_dwell"
    elif dwell_ratio < 0.38 and median_conf < 0.72:
        is_singing = False
        reason = "speech_like_pitch_and_conf"
    elif median_dp_dt > 14.0 and dwell_ratio < 0.45:
        is_singing = False
        reason = "rapid_speech_contours"

    return {
        "is_singing": is_singing,
        "reason": reason,
        "dwell_ratio": round(dwell_ratio, 3),
        "median_conf": round(median_conf, 3),
        "median_abs_dpitch_dt": round(median_dp_dt, 2),
        "pitch_span": round(pitch_span, 2),
        "duration": round(duration, 2),
        "frame_count": n,
    }


def _trim_island_spoken_edges(frames: list[dict]) -> tuple[list[dict], list[dict[str, Any]]]:
    """Trim attached leading/trailing speech (< 0.24s pause) from an otherwise singing island."""
    if len(frames) < 24:
        return frames, []
    times = np.array([float(f["time"]) for f in frames], dtype=float)
    total_dur = float(times[-1] - times[0])
    if total_dur < 3.0:
        return frames, []

    extra_spoken: list[dict[str, Any]] = []
    start_idx = 0
    end_idx = len(frames)

    # Check leading edge (~2.5s window stepped by 0.4s)
    scan_limit = float(times[0]) + min(4.0, total_dur * 0.4)
    pos = 0
    while pos < len(frames) and float(times[pos]) < scan_limit:
        win_end_t = float(times[pos]) + 1.0
        w_idx = int(np.searchsorted(times, win_end_t))
        if w_idx - pos < 6:
            break
        sv = compute_svad_features(frames[pos:w_idx])
        if not sv["is_singing"] and sv["dwell_ratio"] < 0.22:
            start_idx = int(np.searchsorted(times, float(times[pos]) + 0.45))
            pos = start_idx
        else:
            break
    if start_idx > 0 and start_idx < len(frames) - 12:
        sp_frames = frames[:start_idx]
        extra_spoken.append({
            "start": round(float(sp_frames[0]["time"]), 2),
            "end": round(float(sp_frames[-1]["time"]), 2),
            "confidence": 0.85,
            "dwell_ratio": 0.0,
            "reason": "leading_spoken_edge",
        })
        frames = frames[start_idx:]
        times = times[start_idx:]
        end_idx = len(frames)

    # Check trailing edge
    if len(frames) >= 24 and float(times[-1] - times[0]) >= 3.0:
        pos_end = len(frames)
        scan_floor = float(times[-1]) - min(4.0, total_dur * 0.4)
        while pos_end > 12 and float(times[pos_end - 1]) > scan_floor:
            win_start_t = float(times[pos_end - 1]) - 1.0
            w_start = int(np.searchsorted(times, win_start_t))
            if pos_end - w_start < 6:
                break
            sv = compute_svad_features(frames[w_start:pos_end])
            if not sv["is_singing"] and sv["dwell_ratio"] < 0.22:
                end_idx = int(np.searchsorted(times, float(times[pos_end - 1]) - 0.45))
                pos_end = end_idx
            else:
                break
        if end_idx < len(frames) and end_idx >= 12:
            sp_frames = frames[end_idx:]
            extra_spoken.append({
                "start": round(float(sp_frames[0]["time"]), 2),
                "end": round(float(sp_frames[-1]["time"]), 2),
                "confidence": 0.85,
                "dwell_ratio": 0.0,
                "reason": "trailing_spoken_edge",
            })
            frames = frames[:end_idx]

    return frames, extra_spoken


def segment_vocal_islands(
    voiced_frames: list[dict],
    gap_split_sec: float = 0.24,
) -> dict[str, Any]:
    """Split voiced track into islands, separating speech from singing and detecting pauses."""
    if not voiced_frames:
        return {
            "singing_voiced": [],
            "singing_islands": [],
            "spoken_segments": [],
            "long_pauses": [],
        }

    raw_islands: list[list[dict]] = [[voiced_frames[0]]]
    long_pauses: list[dict[str, float]] = []

    for f in voiced_frames[1:]:
        prev_t = float(raw_islands[-1][-1]["time"])
        curr_t = float(f["time"])
        gap = curr_t - prev_t
        if gap >= 1.5:
            long_pauses.append({
                "start": round(prev_t, 2),
                "end": round(curr_t, 2),
                "duration": round(gap, 2),
            })
        if gap > gap_split_sec:
            raw_islands.append([f])
        else:
            raw_islands[-1].append(f)

    # First classify each fine-split sub-island (keeps 0.25-0.45s breath pauses between
    # speech and singing separated cleanly)
    singing_sub_chunks: list[list[dict]] = []
    spoken_segments: list[dict[str, Any]] = []

    for frames in raw_islands:
        svad = compute_svad_features(frames)
        start_t = float(frames[0]["time"])
        end_t = float(frames[-1]["time"])
        if svad["is_singing"]:
            trimmed, extra_spoken = _trim_island_spoken_edges(frames)
            spoken_segments.extend(extra_spoken)
            if trimmed:
                singing_sub_chunks.append(trimmed)
        elif svad["frame_count"] >= 4 and svad["duration"] >= 0.18:
            spoken_segments.append({
                "start": round(start_t, 2),
                "end": round(end_t, 2),
                "confidence": svad["median_conf"],
                "dwell_ratio": svad["dwell_ratio"],
                "reason": svad["reason"],
            })

    # Merge contiguous spoken fragments into cohesive spoken spans
    spoken_segments.sort(key=lambda s: s["start"])
    merged_spoken: list[dict[str, Any]] = []
    for sp in spoken_segments:
        if merged_spoken and sp["start"] - merged_spoken[-1]["end"] <= 0.60:
            prev = merged_spoken[-1]
            prev["end"] = max(prev["end"], sp["end"])
            prev["confidence"] = round((prev["confidence"] + sp["confidence"]) / 2.0, 3)
        else:
            merged_spoken.append(dict(sp))
    spoken_segments = merged_spoken

    # Re-group adjacent singing chunks within 1.0s into musical phrase islands
    singing_islands: list[dict[str, Any]] = []
    singing_voiced: list[dict] = []
    if singing_sub_chunks:
        grouped_singing: list[list[dict]] = [list(singing_sub_chunks[0])]
        for chunk in singing_sub_chunks[1:]:
            gap = float(chunk[0]["time"]) - float(grouped_singing[-1][-1]["time"])
            if gap <= 1.0:
                grouped_singing[-1].extend(chunk)
            else:
                grouped_singing.append(list(chunk))
        for g in grouped_singing:
            sv_g = compute_svad_features(g)
            singing_islands.append({
                "start": round(float(g[0]["time"]), 2),
                "end": round(float(g[-1]["time"]), 2),
                "frames": g,
                "svad": sv_g,
            })
            singing_voiced.extend(g)

    # Fallback: if SVAD filtered everything out on a short valid recording,
    # retain coherent frames rather than returning zero voiced points.
    if not singing_voiced and raw_islands:
        fallback = max(raw_islands, key=len)
        svad_fb = compute_svad_features(fallback)
        if svad_fb["frame_count"] >= 4 and svad_fb["median_conf"] >= cfg.CREPE_CONFIDENCE_THRESHOLD:
            singing_voiced = list(fallback)
            singing_islands = [{
                "start": round(float(fallback[0]["time"]), 2),
                "end": round(float(fallback[-1]["time"]), 2),
                "frames": fallback,
                "svad": svad_fb,
            }]
            spoken_segments = []

    return {
        "singing_voiced": singing_voiced,
        "singing_islands": singing_islands,
        "spoken_segments": spoken_segments,
        "long_pauses": long_pauses,
    }


def _unmask_neighbor_warps(
    aligned: list[dict],
    ref_voiced: list[dict],
    shift_st: int,
    global_warp_rate: float,
) -> list[dict]:
    """Detect and restore local DTW detours that masked wrong notes matching a neighbor pitch.

    When clean anchor segments exist immediately before and after a short (0.40s-2.0s)
    bump where `t_ref_dtw` detoured away from the steady linear chord joining those anchors
    to artificially lower pitch error onto an adjacent note, restore rhythmic alignment
    along the chord so the genuine wrong note is evaluated honestly. Sustained rubato /
    tempo shifts produce persistent phase shifts across flanking phrases and remain intact.
    """
    if len(aligned) < 20 or len(ref_voiced) < 10 or global_warp_rate <= 0:
        return aligned

    ref_times = np.array([float(f["time"]) for f in ref_voiced], dtype=float)
    out = [dict(pt) for pt in aligned]
    n = len(out)

    # Scan candidate interior detours anchored by clean pre/post points
    idx = 4
    while idx < n - 8:
        t_pre = float(out[idx - 1]["time"])
        r_pre = float(out[idx - 1]["ref_time"])
        err_pre = abs(float(out[idx - 1]["cents_diff"])) / 100.0
        if err_pre > 0.55:
            idx += 1
            continue

        # Look ahead 0.45s to 2.0s for a clean exit point back on the same chord
        rejoined_j = None
        for j in range(idx + 4, min(n - 3, idx + 32)):
            dt_s = float(out[j]["time"]) - t_pre
            dt_r = float(out[j]["ref_time"]) - r_pre
            if dt_s < 0.55 or dt_r <= 0.1:
                continue
            if dt_s > 2.6:
                break
            err_j = abs(float(out[j]["cents_diff"])) / 100.0
            chord_slope = dt_r / dt_s
            # Must stay continuous (no huge rests) and rejoin the local macro pace
            if err_j <= 0.55 and abs(chord_slope - global_warp_rate) <= 0.16 * max(1.0, global_warp_rate):
                # Check if interior points detoured significantly from the linear chord
                detours: list[float] = []
                dtw_errs: list[float] = []
                lin_errs: list[float] = []
                lin_replacements: list[tuple[int, dict, float]] = []

                for k in range(idx, j):
                    t_k = float(out[k]["time"])
                    r_exp = r_pre + chord_slope * (t_k - t_pre)
                    detours.append(abs(float(out[k]["ref_time"]) - r_exp))
                    dtw_errs.append(abs(float(out[k]["cents_diff"])) / 100.0)

                    # Find nearest voiced reference frame to expected rhythmic time r_exp
                    ri = int(np.searchsorted(ref_times, r_exp))
                    if ri >= len(ref_voiced):
                        ri = len(ref_voiced) - 1
                    elif ri > 0 and abs(ref_times[ri - 1] - r_exp) < abs(ref_times[ri] - r_exp):
                        ri -= 1
                    rf = ref_voiced[ri]
                    r_hz = float(rf.get("freq") or rf.get("frequency") or 0.0)
                    s_shifted = float(out[k]["student_freq"]) * (2.0 ** (shift_st / 12.0))
                    if r_hz > 0 and s_shifted > 0:
                        lin_cents = 1200.0 * math.log2(s_shifted / r_hz)
                    else:
                        lin_cents = 0.0
                    lin_errs.append(abs(lin_cents) / 100.0)
                    lin_replacements.append((k, rf, lin_cents))

                if (
                    len(detours) >= 4
                    and (float(out[j - 1]["time"]) - float(out[idx]["time"])) >= 0.40
                    and float(np.max(detours)) >= 0.24
                    and float(np.median(dtw_errs)) <= 0.65
                    and float(np.median(lin_errs)) >= 0.90
                ):
                    rejoined_j = (j, lin_replacements)
                    break

        if rejoined_j is not None:
            j_end, replacements = rejoined_j
            for k, rf, lin_cents in replacements:
                r_hz = float(rf.get("freq") or rf.get("frequency") or 0.0)
                out[k]["ref_time"] = round(float(rf["time"]), 2)
                out[k]["ref_freq"] = round(r_hz, 2)
                out[k]["ref_note"] = rf.get("note", "") or rf.get("nearest_note", "") or out[k].get("ref_note", "")
                out[k]["cents_diff"] = round(lin_cents, 1)
            idx = j_end + 1
        else:
            idx += 1

    return out


def _downsample_indices(n: int, max_points: int) -> np.ndarray:
    if n <= max_points:
        return np.arange(n, dtype=int)
    return np.linspace(0, n - 1, max_points, dtype=int)


def _subseq_align(ref_midi: np.ndarray, stu_midi: np.ndarray, shift_st: float) -> tuple[np.ndarray, float, float]:
    """Run slope-regularized subsequence DTW where len(stu_midi) <= len(ref_midi).

    Adding diagonal warp regularization prevents DTW from stalling on an adjacent
    reference note to hide genuine 1-2 note pitch mistakes.
    Returns (wp_forward [[stu_idx, ref_idx], ...], mae_semitones, iqr_semitones).
    """
    cost = np.abs((stu_midi[:, None] + shift_st) - ref_midi[None, :])
    weights_add = np.array([0.0, 0.55, 0.55])
    weights_mul = np.array([1.0, 1.35, 1.35])
    _, wp = librosa.sequence.dtw(
        C=cost,
        subseq=True,
        weights_add=weights_add,
        weights_mul=weights_mul,
    )
    wp_fwd = wp[::-1]
    errs = cost[wp_fwd[:, 0], wp_fwd[:, 1]]
    mae = float(np.mean(errs))
    iqr = float(np.percentile(errs, 75) - np.percentile(errs, 25)) if len(errs) >= 4 else 0.0
    return wp_fwd, mae, iqr


def select_transposition_offset(
    ref_midi: np.ndarray,
    stu_midi: np.ndarray,
    *,
    key_mode: str = "allow_transposition",
    allow_octave_shift: bool = True,
) -> dict[str, Any]:
    """Select global pitch transposition offset obeying assignment key policy.

    - exact_key: returns shift=0 only.
    - allow_octave: evaluates {0, ±12, ±24} only.
    - allow_transposition: evaluates octaves plus integer semitone shifts [-24..24]
      with an anti-excuse guard (requires genuine improvement AND tight error IQR
      so chaotic off-key singing is never excused as transposed).
    """
    # Normalize sequence lengths for fast transposition scoring (M_stu <= N_ref)
    r_idx = _downsample_indices(len(ref_midi), 110)
    s_idx = _downsample_indices(len(stu_midi), min(95, len(r_idx)))
    r_sub = ref_midi[r_idx]
    s_sub = stu_midi[s_idx]

    # Always compute exact-key score as a baseline reference
    _, exact_mae, exact_iqr = _subseq_align(r_sub, s_sub, 0.0)

    if key_mode == "exact_key" or (not allow_octave_shift and key_mode != "allow_transposition"):
        return {
            "shift_semitones": 0,
            "exact_key_mae": round(exact_mae, 3),
            "selected_mae": round(exact_mae, 3),
            "is_transposed": False,
            "is_octave_shifted": False,
        }

    # Octave candidates
    oct_candidates = [0, 12, -12, 24, -24]
    best_oct = 0
    best_oct_mae = exact_mae
    best_oct_iqr = exact_iqr
    for oct_shift in oct_candidates[1:]:
        _, mae_o, iqr_o = _subseq_align(r_sub, s_sub, float(oct_shift))
        if mae_o + 0.25 < best_oct_mae:
            best_oct = oct_shift
            best_oct_mae = mae_o
            best_oct_iqr = iqr_o

    if key_mode == "allow_octave":
        return {
            "shift_semitones": best_oct,
            "exact_key_mae": round(exact_mae, 3),
            "selected_mae": round(best_oct_mae, 3),
            "is_transposed": False,
            "is_octave_shifted": best_oct != 0,
        }

    # allow_transposition: check octave winner vs full semitone candidates
    # Estimate candidate integer shifts near median difference plus range around octaves
    est_diff = int(round(float(np.median(r_sub) - np.median(s_sub))))
    candidates = set(range(max(-24, est_diff - 6), min(25, est_diff + 7)))
    # Also include common transposition range [-11..11] around origin
    for k in range(-12, 13):
        candidates.add(k)
    candidates -= set(oct_candidates)

    best_semi = best_oct
    best_semi_mae = best_oct_mae
    best_semi_iqr = best_oct_iqr
    best_in_tune_frac = 0.0

    for cand in sorted(candidates):
        wp_c, mae_c, iqr_c = _subseq_align(r_sub, s_sub, float(cand))
        errs_c = np.abs((s_sub[wp_c[:, 0]] + cand) - r_sub[wp_c[:, 1]])
        in_tune_frac = float(np.mean(errs_c <= 1.25))
        if mae_c < best_semi_mae:
            best_semi = cand
            best_semi_mae = mae_c
            best_semi_iqr = iqr_c
            best_in_tune_frac = in_tune_frac

    # Anti-excuse guard: accept non-octave transposition ONLY when it dramatically
    # beats exact/octave alignment AND matches the contour coherently.
    if (
        best_semi not in oct_candidates
        and best_semi_mae <= 0.78
        and best_semi_mae < best_oct_mae - 0.50
        and best_semi_iqr <= 1.25
        and best_in_tune_frac >= 0.60
    ):
        return {
            "shift_semitones": int(best_semi),
            "exact_key_mae": round(exact_mae, 3),
            "selected_mae": round(best_semi_mae, 3),
            "is_transposed": True,
            "is_octave_shifted": False,
        }

    return {
        "shift_semitones": int(best_oct),
        "exact_key_mae": round(exact_mae, 3),
        "selected_mae": round(best_oct_mae, 3),
        "is_transposed": False,
        "is_octave_shifted": best_oct != 0,
    }


def _extract_local_tempo_events(
    aligned: list[dict],
    global_warp_rate: float,
) -> list[dict[str, Any]]:
    """Detect localized rushing or dragging along monotonically aligned passages."""
    if len(aligned) < 16 or global_warp_rate <= 0:
        return []

    # Group into monotonic non-jumping runs (no >1.2s discontinuity in ref or stu)
    runs: list[list[dict]] = [[aligned[0]]]
    for pt in aligned[1:]:
        prev = runs[-1][-1]
        d_stu = pt["time"] - prev["time"]
        d_ref = pt["ref_time"] - prev["ref_time"]
        if d_stu > 1.2 or abs(d_ref) > 1.8 or d_ref < -0.5:
            runs.append([pt])
        else:
            runs[-1].append(pt)

    raw_windows: list[dict[str, Any]] = []
    win_stu = 2.0
    for run in runs:
        if len(run) < 12 or (run[-1]["time"] - run[0]["time"]) < 2.2:
            continue
        t_stu = np.array([p["time"] for p in run], dtype=float)
        t_ref = np.array([p["ref_time"] for p in run], dtype=float)
        errs = np.array([abs(p["cents_diff"]) / 100.0 for p in run], dtype=float)

        i = 0
        while i < len(run):
            t0 = t_stu[i]
            # Find end index around t0 + win_stu
            j = int(np.searchsorted(t_stu, t0 + win_stu))
            if j >= len(run):
                break
            d_stu = t_stu[j] - t_stu[i]
            d_ref = t_ref[j] - t_ref[i]
            if d_stu < 1.6 or d_ref <= 0.15:
                i += 2
                continue
            local_rate = d_ref / d_stu
            rel_rate = local_rate / global_warp_rate
            win_err = float(np.median(errs[i:j + 1]))
            # Skip DTW stall/jump artifacts AND inter-phrase silence pauses (max_step_stu <= 0.45)
            # so breath rests cannot masquerade as 40% slower dragging.
            step_dref = np.diff(t_ref[i:j + 1])
            step_dstu = np.diff(t_stu[i:j + 1])
            max_step_ref = float(np.max(step_dref)) if len(step_dref) else 0.0
            max_step_stu = float(np.max(step_dstu)) if len(step_dstu) else 0.0
            stall_frac = float(np.mean(step_dref <= 0.001)) if len(step_dref) else 1.0
            effective_rate = rel_rate if abs(global_warp_rate - 1.0) >= 0.12 else local_rate
            if (
                win_err <= 0.42
                and max_step_ref <= 0.65
                and max_step_stu <= 0.45
                and stall_frac < 0.35
            ):
                if effective_rate >= cfg.LOCAL_WARP_RUSH_RATIO:
                    raw_windows.append({
                        "start_time": float(t0),
                        "end_time": float(t_stu[j]),
                        "kind": "rushing",
                        "warp_ratio": float(effective_rate),
                        "win_err": win_err,
                    })
                elif effective_rate <= cfg.LOCAL_WARP_DRAG_RATIO:
                    raw_windows.append({
                        "start_time": float(t0),
                        "end_time": float(t_stu[j]),
                        "kind": "dragging",
                        "warp_ratio": float(effective_rate),
                        "win_err": win_err,
                    })
            i += max(1, (j - i) // 3)

    if not raw_windows:
        return []

    # Merge contiguous windows of the same kind
    raw_windows.sort(key=lambda w: w["start_time"])
    merged: list[dict[str, Any]] = [raw_windows[0].copy()]
    for w in raw_windows[1:]:
        prev = merged[-1]
        if w["kind"] == prev["kind"] and w["start_time"] <= prev["end_time"] + 1.5:
            prev["end_time"] = max(prev["end_time"], w["end_time"])
            prev["win_err"] = min(prev["win_err"], w["win_err"])
            if w["kind"] == "rushing":
                prev["warp_ratio"] = max(prev["warp_ratio"], w["warp_ratio"])
            else:
                prev["warp_ratio"] = min(prev["warp_ratio"], w["warp_ratio"])
        else:
            merged.append(w.copy())

    candidates = [w for w in merged if (w["end_time"] - w["start_time"]) >= 1.8]
    # Filter compensating DTW stall+catchup ping-pong pairs (dragging paired right next to rushing)
    keep: list[dict[str, Any]] = []
    for idx_w, w in enumerate(candidates):
        has_opposite_neighbor = False
        for idx_o, o in enumerate(candidates):
            if idx_w == idx_o or o["kind"] == w["kind"]:
                continue
            gap = max(0.0, max(w["start_time"] - o["end_time"], o["start_time"] - w["end_time"]))
            if gap <= 2.5 and (w["end_time"] - w["start_time"]) < 4.5 and (o["end_time"] - o["start_time"]) < 4.5:
                has_opposite_neighbor = True
                break
        if not has_opposite_neighbor:
            keep.append(w)

    return [
        {
            "start_time": round(w["start_time"], 2),
            "end_time": round(w["end_time"], 2),
            "kind": w["kind"],
            "warp_ratio": round(w["warp_ratio"], 2),
        }
        for w in keep
    ]


def align_subsequence_and_phrases(
    ref_voiced: list[dict],
    stu_voiced: list[dict],
    *,
    key_mode: str = "allow_transposition",
    allow_octave_shift: bool = True,
    max_points: int = 220,
) -> dict[str, Any]:
    """Run SVAD, transposition selection, and subsequence/phrase-anchored DTW."""
    svad_info = segment_vocal_islands(stu_voiced)
    singing_voiced = svad_info["singing_voiced"]

    if not ref_voiced or not singing_voiced:
        return {
            "aligned": [],
            "octave_shift_semitones": 0,
            "key_mode": key_mode,
            "is_transposed": False,
            "exact_key_mae": None,
            "reference_coverage": 0.0,
            "alignment_confidence": 0.0,
            "alignment_method": "empty",
            "aligned_tempo_rate": 1.0,
            "local_tempo_events": [],
            "spoken_segments": svad_info["spoken_segments"],
            "long_pauses": svad_info["long_pauses"],
            "omitted_sections": [],
            "repeated_sections": [],
        }

    # Note: pitch_data dicts from pipeline use `freq` (or `frequency` in older callers)
    def _freq(frame: dict) -> float:
        return float(frame.get("frequency") or frame.get("freq") or 0.0)

    ref_midi_all = _to_midi(np.array([_freq(f) for f in ref_voiced]))
    stu_midi_all = _to_midi(np.array([_freq(f) for f in singing_voiced]))

    # Guard against flat monotone references (e.g. constant 440Hz synthetic drone)
    if float(np.ptp(ref_midi_all)) < 0.45:
        r_idx = _downsample_indices(len(ref_voiced), max_points)
        s_idx = _downsample_indices(len(singing_voiced), max_points)
        n_pair = min(len(r_idx), len(s_idx))
        shift_st = 0
        if key_mode == "exact_key":
            shift_st = 0
        else:
            diff_med = float(np.median(ref_midi_all) - np.median(stu_midi_all))
            oct_best = int(round(diff_med / 12.0)) * 12 if allow_octave_shift else 0
            if key_mode == "allow_transposition" and abs(diff_med - oct_best) > 2.0:
                shift_st = int(round(diff_med))
            else:
                shift_st = oct_best

        aligned_mono = []
        for k in range(n_pair):
            rf = ref_voiced[r_idx[k]]
            sf = singing_voiced[s_idx[k]]
            s_raw = _freq(sf)
            s_hz = s_raw * (2.0 ** (shift_st / 12.0))
            r_hz = _freq(rf)
            cents = 1200.0 * math.log2(s_hz / r_hz) if r_hz > 0 and s_hz > 0 else 0.0
            aligned_mono.append({
                "time": round(float(sf["time"]), 2),
                "ref_time": round(float(rf["time"]), 2),
                "ref_freq": round(r_hz, 2),
                "student_freq": round(s_raw, 2),
                "student_aligned_freq": round(s_hz, 2),
                "ref_note": rf.get("note", "") or rf.get("nearest_note", ""),
                "student_note": sf.get("note", "") or sf.get("nearest_note", ""),
                "cents_diff": round(cents, 1),
                "confidence": round(float(sf.get("confidence", 0.0) or 0.0), 2),
            })
        return {
            "aligned": aligned_mono,
            "octave_shift_semitones": shift_st,
            "key_mode": key_mode,
            "is_transposed": shift_st not in (0, 12, -12, 24, -24),
            "exact_key_mae": round(float(np.mean(np.abs(ref_midi_all.mean() - stu_midi_all))), 3),
            "reference_coverage": 1.0,
            "alignment_confidence": 0.9,
            "alignment_method": "monotone_fallback",
            "aligned_tempo_rate": 1.0,
            "local_tempo_events": [],
            "spoken_segments": svad_info["spoken_segments"],
            "long_pauses": svad_info["long_pauses"],
            "omitted_sections": [],
            "repeated_sections": [],
        }

    # Select transposition offset respecting key_mode
    trans_info = select_transposition_offset(
        ref_midi_all,
        stu_midi_all,
        key_mode=key_mode,
        allow_octave_shift=allow_octave_shift,
    )
    shift_st = int(trans_info["shift_semitones"])

    # Downsample ref to max_points and student proportionally so equal takes align 1:1 cleanly
    r_idx = _downsample_indices(len(ref_voiced), max_points)
    ref_dur = float(ref_voiced[-1]["time"] - ref_voiced[0]["time"])
    stu_dur = float(singing_voiced[-1]["time"] - singing_voiced[0]["time"])
    # Ensure M_stu <= N_ref so librosa subsequence DTW keeps exact axis orientation
    if len(singing_voiced) <= len(r_idx):
        s_cap = len(singing_voiced)
    else:
        s_cap = len(r_idx)
    s_idx = _downsample_indices(len(singing_voiced), max(1, s_cap))

    ref_sub = [ref_voiced[int(i)] for i in r_idx]
    stu_sub = [singing_voiced[int(i)] for i in s_idx]
    r_midi = _to_midi(np.array([_freq(f) for f in ref_sub]))
    s_midi = _to_midi(np.array([_freq(f) for f in stu_sub]))

    # Global subsequence DTW
    wp_global, global_mae, _ = _subseq_align(r_midi, s_midi, float(shift_st))

    # Global continuity guard: compute shape-shifted path too so steady off-key/exact-key
    # transposed takes stay aligned in time along their true melodic contour while
    # evaluating pitch error strictly against exact key (`shift_st`).
    est_shape_shift = float(round(float(np.median(r_midi) - np.median(s_midi))))
    wp_shape, shape_mae, _ = _subseq_align(r_midi, s_midi, est_shape_shift)
    wp_for_pairing = (
        wp_shape
        if (global_mae > 1.2 and shape_mae <= 0.65 and abs(est_shape_shift - shift_st) >= 1.5)
        else wp_global
    )

    # Build aligned contour points (one per stu_sub frame using median matched ref_idx)
    stu_to_refs: dict[int, list[int]] = {}
    for si, ri in wp_for_pairing:
        stu_to_refs.setdefault(int(si), []).append(int(ri))

    aligned: list[dict] = []
    matched_ref_indices: list[int] = []
    for si in range(len(stu_sub)):
        ris = stu_to_refs.get(si)
        if not ris:
            continue
        ri = int(np.median(ris))
        matched_ref_indices.append(ri)
        rf = ref_sub[ri]
        sf = stu_sub[si]
        s_raw = _freq(sf)
        s_shifted = s_raw * (2.0 ** (shift_st / 12.0))
        r_hz = _freq(rf)
        cents = 1200.0 * math.log2(s_shifted / r_hz) if r_hz > 0 and s_shifted > 0 else 0.0
        aligned.append({
            "time": round(float(sf["time"]), 2),
            "ref_time": round(float(rf["time"]), 2),
            "ref_freq": round(r_hz, 2),
            "student_freq": round(s_raw, 2),
            "student_aligned_freq": round(s_shifted, 2),
            "ref_note": rf.get("note", "") or rf.get("nearest_note", ""),
            "student_note": sf.get("note", "") or sf.get("nearest_note", ""),
            "cents_diff": round(cents, 1),
            "confidence": round(float(sf.get("confidence", 0.0) or 0.0), 2),
        })

    # Detect phrase-level repeats / skips only if continuous global subsequence has
    # high mismatch OR multiple discontinuous singing islands / oversized student length
    ref_dur = float(ref_voiced[-1]["time"] - ref_voiced[0]["time"])
    stu_dur = float(singing_voiced[-1]["time"] - singing_voiced[0]["time"])
    repeated_sections: list[dict[str, float]] = []
    method = "subsequence_dtw"

    if global_mae > 0.70 and shape_mae > 0.70 and len(r_midi) >= 40 and (
        len(svad_info["singing_islands"]) >= 2 or stu_dur > ref_dur * 1.15
    ):
        method = "phrase_subsequence_dtw"
        # Slide coherent ~3.5s chunks of student singing across reference
        win_pts = max(12, min(len(r_midi) // 2, int(round(3.5 / max(0.02, stu_dur / max(1, len(stu_sub)))))))
        step_pts = max(6, win_pts // 2)
        chunk_matches: list[tuple[int, int, int, int, float, np.ndarray]] = []
        for start_s in range(0, len(stu_sub), step_pts):
            end_s = min(len(stu_sub), start_s + win_pts)
            if end_s - start_s < 8:
                continue
            wp_c, mae_c, _ = _subseq_align(r_midi, s_midi[start_s:end_s], float(shift_st))
            r0 = int(wp_c[0, 1])
            r1 = int(wp_c[-1, 1])
            if mae_c <= 1.4 and r1 >= r0:
                chunk_matches.append((start_s, end_s, r0, r1, mae_c, wp_c))

        # Check for repeated reference sections across disjoint student chunks
        for idx_a in range(len(chunk_matches)):
            sa0, sa1, ra0, ra1, _, _ = chunk_matches[idx_a]
            t_sa0 = float(stu_sub[sa0]["time"])
            t_sa1 = float(stu_sub[sa1 - 1]["time"])
            for idx_b in range(idx_a + 1, len(chunk_matches)):
                sb0, sb1, rb0, rb1, _, _ = chunk_matches[idx_b]
                t_sb0 = float(stu_sub[sb0]["time"])
                if t_sb0 - t_sa1 < 1.5:
                    continue
                overlap_r0 = max(ra0, rb0)
                overlap_r1 = min(ra1, rb1)
                span_a = max(1, ra1 - ra0)
                if overlap_r1 > overlap_r0 and (overlap_r1 - overlap_r0) / span_a >= 0.55:
                    r_t0 = float(ref_sub[overlap_r0]["time"])
                    r_t1 = float(ref_sub[overlap_r1]["time"])
                    if r_t1 - r_t0 >= 1.5:
                        repeated_sections.append({
                            "ref_start": round(r_t0, 2),
                            "ref_end": round(r_t1, 2),
                            "student_first_start": round(t_sa0, 2),
                            "student_repeat_start": round(t_sb0, 2),
                        })
                        break

        # Stitch better chunk alignments onto student timeline when genuinely superior
        if chunk_matches and float(np.median([c[4] for c in chunk_matches])) + 0.35 < global_mae:
            best_for_s: dict[int, tuple[float, int]] = {}
            for start_s, _, _, _, mae_c, wp_c in chunk_matches:
                for local_si, ri in wp_c:
                    gs = start_s + int(local_si)
                    prev_entry = best_for_s.get(gs)
                    if prev_entry is None or mae_c < prev_entry[0]:
                        best_for_s[gs] = (mae_c, int(ri))
            if len(best_for_s) >= len(stu_sub) * 0.60:
                stitched_aligned: list[dict] = []
                stitched_refs: list[int] = []
                for si in sorted(best_for_s.keys()):
                    ri = best_for_s[si][1]
                    stitched_refs.append(ri)
                    rf = ref_sub[ri]
                    sf = stu_sub[si]
                    s_raw = _freq(sf)
                    s_shifted = s_raw * (2.0 ** (shift_st / 12.0))
                    r_hz = _freq(rf)
                    cents = 1200.0 * math.log2(s_shifted / r_hz) if r_hz > 0 and s_shifted > 0 else 0.0
                    stitched_aligned.append({
                        "time": round(float(sf["time"]), 2),
                        "ref_time": round(float(rf["time"]), 2),
                        "ref_freq": round(r_hz, 2),
                        "student_freq": round(s_raw, 2),
                        "student_aligned_freq": round(s_shifted, 2),
                        "ref_note": rf.get("note", "") or rf.get("nearest_note", ""),
                        "student_note": sf.get("note", "") or sf.get("nearest_note", ""),
                        "cents_diff": round(cents, 1),
                        "confidence": round(float(sf.get("confidence", 0.0) or 0.0), 2),
                    })
                aligned = stitched_aligned
                matched_ref_indices = stitched_refs

    # Compute reference coverage and omitted sections from matched ref indices
    omitted_sections: list[dict[str, float]] = []
    if matched_ref_indices and len(ref_sub) > 1:
        covered_mask = np.zeros(len(ref_sub), dtype=bool)
        for ri in matched_ref_indices:
            lo = max(0, ri - 1)
            hi = min(len(ref_sub), ri + 2)
            covered_mask[lo:hi] = True
        coverage = float(np.mean(covered_mask))

        # Identify contiguous uncovered spans >= 1.8s
        gap_start_idx: int | None = None
        for idx_r, cov in enumerate(covered_mask):
            if not cov and gap_start_idx is None:
                gap_start_idx = idx_r
            elif cov and gap_start_idx is not None:
                t0 = float(ref_sub[gap_start_idx]["time"])
                t1 = float(ref_sub[idx_r - 1]["time"])
                if (t1 - t0) >= 1.8:
                    omitted_sections.append({"start": round(t0, 2), "end": round(t1, 2)})
                gap_start_idx = None
        if gap_start_idx is not None:
            t0 = float(ref_sub[gap_start_idx]["time"])
            t1 = float(ref_sub[-1]["time"])
            if (t1 - t0) >= 1.8:
                omitted_sections.append({"start": round(t0, 2), "end": round(t1, 2)})
    else:
        coverage = 0.0

    # Estimate global warp rate over ~1.5s+ spans so 1-frame note-plateau quantization
    # does not skew 1:1 tracks away from 1.00x.
    step_rates: list[float] = []
    anchor_k = 0
    for k in range(1, len(aligned)):
        while anchor_k < k - 1 and (aligned[k]["time"] - aligned[anchor_k + 1]["time"]) >= 1.5:
            anchor_k += 1
        dt_s = aligned[k]["time"] - aligned[anchor_k]["time"]
        dt_r = aligned[k]["ref_time"] - aligned[anchor_k]["ref_time"]
        if 1.2 <= dt_s <= 4.5 and 0.3 <= dt_r <= 6.0:
            # Exclude jumps across omitted sections (macro pace should stay locally monotonic)
            local_err = abs(aligned[k]["cents_diff"]) + abs(aligned[anchor_k]["cents_diff"])
            if local_err <= 350.0:
                step_rates.append(dt_r / dt_s)
    if not step_rates and len(aligned) >= 2:
        total_ds = aligned[-1]["time"] - aligned[0]["time"]
        total_dr = aligned[-1]["ref_time"] - aligned[0]["ref_time"]
        if total_ds > 0.5 and total_dr > 0.2:
            step_rates.append(total_dr / total_ds)
    aligned_tempo_rate = float(np.median(step_rates)) if step_rates else 1.0
    aligned_tempo_rate = max(0.4, min(2.4, aligned_tempo_rate))

    # Alignment confidence combines pitch contour error tightness & frame support
    in_tune_1_5 = float(np.mean([abs(p["cents_diff"]) <= 150.0 for p in aligned])) if aligned else 0.0
    err_score = max(0.0, 1.0 - (global_mae / 2.5))
    alignment_confidence = round(min(1.0, 0.55 * err_score + 0.45 * in_tune_1_5), 2)

    # Unmask sustained wrong notes where DTW locally detoured onto a neighboring pitch
    if alignment_confidence >= 0.45 and method == "subsequence_dtw":
        aligned = _unmask_neighbor_warps(aligned, ref_voiced, shift_st, aligned_tempo_rate)

    local_tempo_events = _extract_local_tempo_events(aligned, aligned_tempo_rate)

    return {
        "aligned": aligned,
        "octave_shift_semitones": shift_st,
        "key_mode": key_mode,
        "is_transposed": bool(trans_info["is_transposed"]),
        "exact_key_mae": trans_info["exact_key_mae"],
        "reference_coverage": round(coverage, 3),
        "alignment_confidence": alignment_confidence,
        "alignment_method": method,
        "aligned_tempo_rate": round(aligned_tempo_rate, 3),
        "local_tempo_events": local_tempo_events,
        "spoken_segments": svad_info["spoken_segments"],
        "long_pauses": svad_info["long_pauses"],
        "omitted_sections": omitted_sections,
        "repeated_sections": repeated_sections,
    }
