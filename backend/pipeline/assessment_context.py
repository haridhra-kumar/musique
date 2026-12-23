"""Deterministic confidence & validity metadata derived purely from audio pipeline outputs."""
from __future__ import annotations

from . import config as cfg


def compute_solo_validity(
    result: dict,
    *,
    voiced_frame_count: int | None = None,
    mean_pitch_confidence: float | None = None,
) -> dict:
    """Compute validity/confidence flags for a single analyzed recording."""
    pitch_data = result.get("pitch_data") or []
    voiced = [
        p for p in pitch_data
        if (p.get("freq") or 0) > 0 and (p.get("confidence") or 0) >= cfg.CREPE_CONFIDENCE_THRESHOLD
    ]
    if mean_pitch_confidence is None and voiced:
        mean_pitch_confidence = round(
            sum(float(p.get("confidence") or 0) for p in voiced) / len(voiced),
            3,
        )

    effective_voiced = voiced_frame_count if voiced_frame_count is not None else (len(voiced) * 5)
    rhythm = result.get("rhythm_data") or {}
    beat_count = int(rhythm.get("beat_count") or 0)
    beat_conf = float(rhythm.get("beat_confidence") or 0.0)
    duration = float(result.get("duration_seconds") or 0.0)
    key = result.get("key_detected")
    tempo = float(result.get("tempo_bpm") or rhythm.get("tempo") or 0.0)

    return {
        "pitch_valid": len(voiced) >= 5,
        "vocal_stability_valid": effective_voiced >= 20,
        "key_valid": bool(key and key != "unknown" and duration >= cfg.MIN_DURATION_FOR_KEY),
        "rhythm_valid": beat_count >= 4 and beat_conf >= 0.4,
        "tempo_valid": tempo > 0,
        "mean_pitch_confidence": mean_pitch_confidence,
        "beat_confidence": round(beat_conf, 2) if beat_count > 0 else None,
        "quality_warning": bool(result.get("quality_warning", False)),
        "snr_db": result.get("snr_db"),
    }


def compute_comparison_validity(
    ref_result: dict,
    stu_result: dict,
    comparison: dict,
) -> dict:
    """Compute validity/confidence flags for a reference-vs-student comparison."""
    stu_val = stu_result.get("validity") or compute_solo_validity(stu_result)
    ref_val = ref_result.get("validity") or compute_solo_validity(ref_result)

    aligned = comparison.get("aligned_pitch_comparison") or []
    ref_key = comparison.get("reference_key")
    stu_key = comparison.get("student_key")

    key_valid = bool(
        stu_val.get("key_valid")
        and ref_val.get("key_valid")
        and ref_key
        and stu_key
        and ref_key != "unknown"
        and stu_key != "unknown"
    )
    dtw_valid = len(aligned) >= 5

    return {
        "dtw_valid": dtw_valid,
        "aligned_points_count": len(aligned),
        "pitch_valid": bool(stu_val.get("pitch_valid") and ref_val.get("pitch_valid") and dtw_valid),
        "vocal_stability_valid": bool(stu_val.get("vocal_stability_valid")),
        "key_valid": key_valid,
        "rhythm_valid": bool(stu_val.get("rhythm_valid")),
        "tempo_valid": bool(stu_val.get("tempo_valid") and ref_val.get("tempo_valid")),
        "mean_pitch_confidence": stu_val.get("mean_pitch_confidence"),
        "beat_confidence": stu_val.get("beat_confidence"),
        "quality_warning": bool(stu_val.get("quality_warning")),
        "snr_db": stu_val.get("snr_db"),
    }
