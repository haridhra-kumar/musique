"""Unit tests for reference-vs-student comparison engine."""
from pipeline.compare import compare_to_reference


def _make_pitch_curve(freq: float, note: str, count: int = 80, step: float = 0.06) -> list[dict]:
    return [
        {"time": round(i * step, 2), "freq": freq, "confidence": 0.92, "note": note}
        for i in range(count)
    ]


def _make_analysis(
    freq: float = 440.0,
    note: str = "A4",
    bpm: float = 120.0,
    key: str = "A minor",
    pitch_score: int = 90,
    rhythm_score: int = 88,
    stability: int = 86,
) -> dict:
    return {
        "overall_score": 88,
        "pitch_score": pitch_score,
        "rhythm_score": rhythm_score,
        "tempo_score": 90,
        "vocal_stability_score": stability,
        "key_detected": key,
        "tempo_bpm": bpm,
        "duration_seconds": 5.0,
        "pitch_data": _make_pitch_curve(freq, note),
        "waveform_data": [{"time": i * 0.1, "amp": 0.6} for i in range(50)],
        "rhythm_data": {
            "tempo": bpm,
            "beat_count": 10,
            "beat_confidence": 0.9,
            "tempo_curve": [{"time": i * 1.0, "bpm": bpm} for i in range(5)],
        },
    }


def test_identical_performance_scores_high():
    ref = _make_analysis(freq=440.0, note="A4", bpm=120.0)
    stu = _make_analysis(freq=440.0, note="A4", bpm=120.0)
    res = compare_to_reference(ref, stu)

    assert res["pitch_accuracy"] >= 95
    assert res["tempo_accuracy"] >= 95
    assert res["overall_comparison_score"] >= 90
    assert res["difference_segments"] == []
    assert res["key_match"] is True
    assert len(res["aligned_pitch_comparison"]) > 10


def test_flat_pitch_section_detected():
    ref = _make_analysis(freq=440.0, note="A4", bpm=120.0)
    stu = _make_analysis(freq=440.0, note="A4", bpm=120.0)
    # Make middle section noticeably flat (~150 cents below A4)
    for i in range(25, 45):
        stu["pitch_data"][i]["freq"] = 403.5
        stu["pitch_data"][i]["note"] = "G#4"

    res = compare_to_reference(ref, stu)
    assert res["pitch_accuracy"] < 90
    pitch_segs = [s for s in res["difference_segments"] if s["type"] == "pitch"]
    assert len(pitch_segs) >= 1
    assert pitch_segs[0]["avg_cents_diff"] < -50


def test_octave_offset_handled_fairly():
    ref = _make_analysis(freq=440.0, note="A4", bpm=120.0)
    stu = _make_analysis(freq=220.0, note="A3", bpm=120.0)
    res = compare_to_reference(ref, stu)

    assert res["octave_offset_semitones"] == -12
    assert res["pitch_accuracy"] >= 90


def test_tempo_mismatch_reduces_tempo_accuracy():
    ref = _make_analysis(bpm=100.0)
    stu = _make_analysis(bpm=135.0)
    res = compare_to_reference(ref, stu)

    assert res["tempo_diff_bpm"] == 35.0
    assert res["tempo_accuracy"] < 50


def test_real_wav_pipeline_and_comparison(tmp_path):
    """Run real pipeline.analyze() + compare_to_reference() on synthesized WAV audio."""
    import numpy as np
    import soundfile as sf

    from pipeline.analyze import analyze

    sr = 16_000
    t = np.linspace(0, 2.5, int(sr * 2.5), endpoint=False)
    ref_wave = 0.4 * np.sin(2 * np.pi * 440.0 * t)
    stu_wave = 0.4 * np.sin(2 * np.pi * 440.0 * t)
    # Introduce a flat section (G4 = 392 Hz) in the middle 1.0s
    mid_start, mid_end = int(0.8 * sr), int(1.8 * sr)
    stu_wave[mid_start:mid_end] = 0.4 * np.sin(2 * np.pi * 392.0 * t[mid_start:mid_end])

    ref_path = str(tmp_path / "ref.wav")
    stu_path = str(tmp_path / "stu.wav")
    sf.write(ref_path, ref_wave, sr)
    sf.write(stu_path, stu_wave, sr)

    ref_res = analyze(ref_path)
    stu_res = analyze(stu_path)
    comp = compare_to_reference(ref_res, stu_res)

    assert len(ref_res["waveform_data"]) >= 16
    assert len(stu_res["waveform_data"]) >= 16
    assert 0 <= comp["overall_comparison_score"] <= 100
    assert len(comp["difference_segments"]) >= 1


def _make_melodic_sequence(
    notes_midi: list[int],
    *,
    dt: float = 0.06,
    frames_per_note: int = 10,
    shift_st: float = 0.0,
    vibrato_cents: float = 0.0,
    time_scale: float = 1.0,
    per_note_scale: dict[int, float] | None = None,
    per_note_drift: dict[int, float] | None = None,
    bpm: float = 100.0,
) -> dict:
    import math

    frames: list[dict] = []
    t = 0.0
    for idx, m in enumerate(notes_midi):
        n_scale = (per_note_scale or {}).get(idx, 1.0) * time_scale
        step_dt = dt / max(0.3, n_scale)
        drift = (per_note_drift or {}).get(idx, 0.0)
        for j in range(frames_per_note):
            vib = vibrato_cents * math.sin(2.0 * math.pi * 5.5 * t) if vibrato_cents else 0.0
            midi_val = m + shift_st + (drift + vib) / 100.0
            freq = 440.0 * (2.0 ** ((midi_val - 69.0) / 12.0))
            frames.append({
                "time": round(t, 3),
                "freq": round(freq, 2),
                "confidence": 0.94,
                "note": f"M{int(round(midi_val))}",
            })
            t += step_dt

    eff_bpm = bpm * time_scale
    curve = [{"time": round(k * 1.0, 2), "bpm": round(eff_bpm, 1)} for k in range(max(4, int(t)))]
    return {
        "overall_score": 92,
        "pitch_score": 92,
        "rhythm_score": 94,
        "tempo_score": 94,
        "vocal_stability_score": 88,
        "key_detected": "C major",
        "tempo_bpm": round(eff_bpm, 1),
        "duration_seconds": round(t, 2),
        "pitch_data": frames,
        "waveform_data": [{"time": round(k * 0.1, 2), "amp": 0.6} for k in range(max(16, int(t * 10)))],
        "rhythm_data": {
            "tempo": round(eff_bpm, 1),
            "beat_count": max(8, int(t * eff_bpm / 60.0)),
            "beat_confidence": 0.88,
            "tempo_curve": curve,
        },
    }


def test_vibrato_tolerated_while_wrong_note_caught():
    melody = [60, 62, 64, 65, 67, 69, 67, 65, 64, 62, 60, 64, 67, 65, 64, 60]
    ref = _make_melodic_sequence(melody)
    stu_vib = _make_melodic_sequence(melody, vibrato_cents=60.0)
    res_vib = compare_to_reference(ref, stu_vib)

    assert res_vib["pitch_accuracy"] >= 92
    assert [s for s in res_vib["difference_segments"] if s["type"] == "pitch"] == []

    stu_wrong = _make_melodic_sequence(melody, per_note_drift={4: 165.0, 5: 165.0})
    res_wrong = compare_to_reference(ref, stu_wrong)
    pitch_segs = [s for s in res_wrong["difference_segments"] if s["type"] == "pitch"]
    assert len(pitch_segs) >= 1
    assert any(s["avg_cents_diff"] > 100 for s in pitch_segs)


def test_transposition_modes_and_wrong_note_in_transposed_take():
    melody = [60, 62, 64, 65, 67, 69, 67, 65, 64, 62, 60, 64, 67, 65, 64, 60]
    ref = _make_melodic_sequence(melody)
    stu_trans = _make_melodic_sequence(melody, shift_st=5.0)

    res_tol = compare_to_reference(ref, stu_trans, key_mode="allow_transposition")
    assert res_tol["detected_transposition_semitones"] == 5
    assert res_tol["is_transposed"] is True
    assert res_tol["pitch_accuracy"] >= 95
    assert [s for s in res_tol["difference_segments"] if s["type"] == "pitch"] == []

    res_exact = compare_to_reference(ref, stu_trans, key_mode="exact_key")
    assert res_exact["detected_transposition_semitones"] == 0
    assert res_exact["pitch_accuracy"] < 30
    assert res_exact["reference_coverage"] >= 0.85

    # Transposed singing WITH a genuine wrong note must still isolate the wrong note
    stu_trans_wrong = _make_melodic_sequence(melody, shift_st=5.0, per_note_drift={4: 165.0, 5: 165.0})
    res_trans_wrong = compare_to_reference(ref, stu_trans_wrong, key_mode="allow_transposition")
    assert res_trans_wrong["detected_transposition_semitones"] == 5
    pitch_segs = [s for s in res_trans_wrong["difference_segments"] if s["type"] == "pitch"]
    assert len(pitch_segs) >= 1
    assert any(s["avg_cents_diff"] > 110 for s in pitch_segs)


def test_anti_excuse_guard_rejects_chaotic_pitch():
    melody = [60, 62, 64, 65, 67, 69, 67, 65, 64, 62, 60, 64, 67, 65, 64, 60]
    ref = _make_melodic_sequence(melody)
    chaotic_drifts = {i: (220.0 if i % 2 == 0 else -180.0) for i in range(len(melody))}
    stu_bad = _make_melodic_sequence(melody, shift_st=3.0, per_note_drift=chaotic_drifts)
    res_bad = compare_to_reference(ref, stu_bad, key_mode="allow_transposition")
    assert res_bad["is_transposed"] is False
    assert res_bad["pitch_accuracy"] < 70


def test_steady_vs_localized_tempo_and_beat_octave_artifact():
    melody = [60, 62, 64, 65, 67, 69, 67, 65, 64, 62, 60, 64, 67, 65, 64, 60, 62, 64, 65, 67]
    ref = _make_melodic_sequence(melody, frames_per_note=12, bpm=100.0)

    # Steady slower (0.76x): should produce ONE cohesive pacing flag, keeping high rhythm score
    stu_slow = _make_melodic_sequence(melody, frames_per_note=12, time_scale=0.76, bpm=100.0)
    res_slow = compare_to_reference(ref, stu_slow)
    t_segs_slow = [s for s in res_slow["difference_segments"] if s["type"] == "tempo"]
    assert len(t_segs_slow) == 1
    assert res_slow["rhythm_accuracy"] >= 85
    assert res_slow["tempo_accuracy"] < 60

    # Local rushing in middle passage
    stu_rush = _make_melodic_sequence(
        melody,
        frames_per_note=14,
        per_note_scale={k: 1.45 for k in range(7, 13)},
        bpm=100.0,
    )
    res_rush = compare_to_reference(ref, stu_rush)
    t_segs_rush = [s for s in res_rush["difference_segments"] if s["type"] == "tempo"]
    assert any("rushing" in s["description"].lower() for s in t_segs_rush)

    # Beat-tracker 1.5x octave artifact (150 BPM reported when singing is 1:1 in time)
    stu_oct_bpm = _make_melodic_sequence(melody, frames_per_note=12, bpm=100.0)
    stu_oct_bpm["tempo_bpm"] = 150.0
    stu_oct_bpm["rhythm_data"]["tempo"] = 150.0
    stu_oct_bpm["rhythm_data"]["beat_confidence"] = 0.50
    stu_oct_bpm["rhythm_data"]["tempo_curve"] = [{"time": k * 1.0, "bpm": 150.0} for k in range(10)]
    res_oct = compare_to_reference(ref, stu_oct_bpm)
    assert res_oct["tempo_accuracy"] >= 80
    assert [s for s in res_oct["difference_segments"] if s["type"] == "tempo"] == []


def test_partial_singing_and_spoken_intro_and_legacy_fallback():
    import random

    rng = random.Random(42)
    melody = [60, 62, 64, 65, 67, 69, 67, 65, 64, 62, 60, 64, 67, 65, 64, 60]
    ref = _make_melodic_sequence(melody, frames_per_note=12)

    # Spoken intro (~2.2s rapid jumpy low f0) + pause (0.4s) + first half of melody
    frames: list[dict] = []
    t = 0.0
    for k in range(55):
        f0 = 120.0 + rng.uniform(-35.0, 55.0)
        frames.append({"time": round(t, 3), "freq": round(f0, 2), "confidence": 0.90, "note": "C3"})
        t += 0.04
    t += 0.45
    partial_ref = _make_melodic_sequence(melody[:8], frames_per_note=12)
    for pf in partial_ref["pitch_data"]:
        frames.append({**pf, "time": round(t + pf["time"], 3)})

    stu_partial = {
        **partial_ref,
        "duration_seconds": round(t + partial_ref["duration_seconds"], 2),
        "pitch_data": frames,
    }
    res = compare_to_reference(ref, stu_partial)
    assert len(res["spoken_segments"]) >= 1
    assert 0.35 <= res["reference_coverage"] <= 0.68
    assert res["overall_comparison_score"] <= 80
    assert [s for s in res["difference_segments"] if s["type"] == "pitch"] == []

    # Legacy fallback remains operational
    res_legacy = compare_to_reference(ref, ref, use_legacy_fallback=True)
    assert res_legacy["alignment_method"] == "full_sequence_dtw"
    assert res_legacy["overall_comparison_score"] >= 90


def test_signed_cancellation_prevented_and_merge_metadata_consistent():
    from pipeline.compare import _detect_difference_segments

    # Two alternating sharp (+140c) and flat (-140c) runs close together
    aligned = []
    for i in range(12):
        aligned.append({
            "time": round(i * 0.08, 2),
            "ref_time": round(i * 0.08, 2),
            "ref_freq": 440.0,
            "student_freq": 477.0,
            "ref_note": "A4",
            "student_note": "A#4",
            "cents_diff": 140.0,
            "confidence": 0.92,
        })
    for i in range(12, 24):
        aligned.append({
            "time": round((i + 10) * 0.08, 2),
            "ref_time": round((i + 10) * 0.08, 2),
            "ref_freq": 440.0,
            "student_freq": 406.0,
            "ref_note": "A4",
            "student_note": "G#4",
            "cents_diff": -140.0,
            "confidence": 0.92,
        })

    segs = _detect_difference_segments(aligned, ref_bpm=100.0, stu_result={"rhythm_data": {}})
    pitch_segs = [s for s in segs if s["type"] == "pitch"]
    assert len(pitch_segs) == 1
    assert pitch_segs[0]["severity"] == "high"
    # Must NOT say "0 cents" or "4 cents flat" on a 140-cent fluctuation
    assert abs(pitch_segs[0]["avg_cents_diff"]) >= 100
    assert "4 cents" not in pitch_segs[0]["description"]


def test_solo_map_mistakes_emits_spans_and_clusters_tempo():
    from pipeline.timestamps import map_mistakes

    # Low beat_confidence must suppress noisy solo tempo flags
    rhythm_noisy = {
        "tempo": 120.0,
        "beat_count": 12,
        "beat_confidence": 0.30,
        "tempo_curve": [{"time": float(i), "bpm": 150.0} for i in range(12)],
    }
    assert map_mistakes([], rhythm_data=rhythm_noisy) == []

    # Valid beat_confidence + sustained rushing clusters into 1 span with start/end
    rhythm_valid = {
        "tempo": 100.0,
        "beat_count": 12,
        "beat_confidence": 0.85,
        "tempo_curve": [{"time": float(i), "bpm": 130.0 if 2 <= i <= 6 else 100.0} for i in range(12)],
    }
    tempo_ms = map_mistakes([], rhythm_data=rhythm_valid)
    assert len(tempo_ms) == 1
    assert tempo_ms[0]["start_time"] == 2.0
    assert tempo_ms[0]["end_time"] == 6.0


def test_neighbor_overlapping_wrong_notes_not_masked():
    """Sustained wrong notes that match the adjacent reference note must not be hidden by DTW."""
    melody = [60, 62, 64, 65, 67, 69, 67, 65, 64, 62, 60, 64, 67, 65, 64, 60]
    ref = _make_melodic_sequence(melody)

    # Notes 8 & 9 (E4=64, D4=62) sung 200c flat -> D4, C4, directly overlapping notes 9 & 10
    stu_overlap_down = _make_melodic_sequence(melody, per_note_drift={8: -200.0, 9: -200.0})
    res_down = compare_to_reference(ref, stu_overlap_down, key_mode="allow_octave")
    pitch_segs_down = [s for s in res_down["difference_segments"] if s["type"] == "pitch"]
    assert len(pitch_segs_down) >= 1
    assert any(s["avg_cents_diff"] <= -100 for s in pitch_segs_down)

    # Note 4 (G4=67) sung 200c sharp -> A4=69, directly matching neighbor peak note 5
    stu_overlap_up = _make_melodic_sequence(melody, per_note_drift={4: 200.0})
    res_up = compare_to_reference(ref, stu_overlap_up, key_mode="allow_octave")
    pitch_segs_up = [s for s in res_up["difference_segments"] if s["type"] == "pitch"]
    assert len(pitch_segs_up) >= 1
    assert any(s["avg_cents_diff"] >= 100 for s in pitch_segs_up)

    # Default comparison mode must NEVER silently excuse transposition
    stu_trans_5 = _make_melodic_sequence(melody, shift_st=5.0)
    res_default = compare_to_reference(ref, stu_trans_5)
    assert res_default["key_mode"] == "allow_octave"
    assert res_default["is_transposed"] is False
    assert res_default["pitch_accuracy"] < 75



