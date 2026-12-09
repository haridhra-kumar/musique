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

