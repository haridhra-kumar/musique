"""
Pitch detection using CREPE (primary) with pYIN cross-validation.
Returns per-frame pitch data with confidence scores that incorporate
agreement between the two detectors.
"""
from __future__ import annotations

from dataclasses import dataclass

try:
    import crepe
except ImportError:
    crepe = None

import librosa
import numpy as np

from . import config as cfg


@dataclass
class PitchFrame:
    time: float
    freq: float
    confidence: float
    cents_deviation: float  # deviation from nearest note in cents
    nearest_note: str
    is_voiced: bool


NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


def _hz_to_midi(freq: float) -> float:
    if freq <= 0:
        return 0.0
    return 69 + 12 * np.log2(freq / 440.0)


def _midi_to_note_name(midi: float) -> str:
    midi_int = int(round(midi))
    octave = (midi_int // 12) - 1
    note = NOTE_NAMES[midi_int % 12]
    return f"{note}{octave}"


def _cents_from_nearest(freq: float) -> tuple[float, str]:
    if freq <= 0:
        return 0.0, ""
    midi = _hz_to_midi(freq)
    nearest_midi = round(midi)
    cents = (midi - nearest_midi) * 100
    note_name = _midi_to_note_name(nearest_midi)
    return round(cents, 1), note_name


def detect_pitch(y: np.ndarray, sr: int) -> list[PitchFrame]:
    hop_samples = int(sr * cfg.CREPE_STEP_SIZE / 1000)
    hop_sec = cfg.CREPE_STEP_SIZE / 1000.0

    f0_pyin, voiced_pyin, _ = librosa.pyin(
        y, fmin=cfg.PYIN_FMIN, fmax=cfg.PYIN_FMAX, sr=sr,
        frame_length=2048, hop_length=hop_samples,
    )

    if crepe is not None:
        time_crepe, freq_crepe, conf_crepe, _ = crepe.predict(
            y, sr,
            model_capacity=cfg.CREPE_MODEL_CAPACITY,
            step_size=cfg.CREPE_STEP_SIZE,
            viterbi=True,
        )
    else:
        num_frames = len(f0_pyin)
        time_crepe = np.arange(num_frames) * hop_sec
        freq_crepe = np.nan_to_num(f0_pyin, nan=0.0)
        conf_crepe = voiced_pyin.astype(float)

    frames: list[PitchFrame] = []
    num_pyin = len(voiced_pyin)

    for i in range(len(time_crepe)):
        t = float(time_crepe[i])
        f = float(freq_crepe[i])
        c = float(conf_crepe[i])
        is_voiced = c >= cfg.CREPE_CONFIDENCE_THRESHOLD

        pyin_idx = int(round(t / hop_sec)) if hop_sec > 0 else i
        if 0 <= pyin_idx < num_pyin and voiced_pyin[pyin_idx]:
            pyin_f = float(f0_pyin[pyin_idx])
            if pyin_f > 0 and f > 0:
                diff_cents = abs(1200 * np.log2((f + 1e-10) / (pyin_f + 1e-10)))
                if diff_cents < cfg.PYIN_AGREEMENT_CENTS:
                    c = min(1.0, c * 1.15)
                elif diff_cents > 100:
                    c *= 0.7
                    is_voiced = c >= cfg.CREPE_CONFIDENCE_THRESHOLD

        if f > 0 and is_voiced:
            f = _fix_octave_jump(frames, f)

        cents_dev, note = _cents_from_nearest(f)

        frames.append(PitchFrame(
            time=round(t, 4),
            freq=round(f, 2),
            confidence=round(c, 4),
            cents_deviation=cents_dev,
            nearest_note=note,
            is_voiced=is_voiced,
        ))

    _post_fix_octave_outliers(frames)
    return frames


def _post_fix_octave_outliers(frames: list[PitchFrame]) -> None:
    """Bilateral pass correcting brief multi-frame octave flips missed by causal lookback."""
    voiced_indices = [
        i for i, fr in enumerate(frames)
        if fr.is_voiced and fr.freq > 0 and fr.confidence >= cfg.CREPE_CONFIDENCE_THRESHOLD
    ]
    if len(voiced_indices) < 8:
        return

    times = np.array([frames[i].time for i in voiced_indices], dtype=float)
    freqs = np.array([frames[i].freq for i in voiced_indices], dtype=float)
    corrected = freqs.copy()

    for k, idx in enumerate(voiced_indices):
        t = times[k]
        ctx_mask = (np.abs(times - t) <= 0.70) & (np.arange(len(voiced_indices)) != k)
        if int(np.sum(ctx_mask)) < 5:
            continue
        ctx_med = float(np.median(freqs[ctx_mask]))
        if ctx_med <= 0:
            continue
        ratio = freqs[k] / ctx_med
        # Only snap if BOTH sides (before & after) corroborate ctx_med rather than a real sustained leap
        before_mask = (times >= t - 0.55) & (times < t - 0.06)
        after_mask = (times > t + 0.06) & (times <= t + 0.55)
        if not np.any(before_mask) or not np.any(after_mask):
            continue
        before_med = float(np.median(freqs[before_mask]))
        after_med = float(np.median(freqs[after_mask]))
        if not (0.85 <= before_med / ctx_med <= 1.18 and 0.85 <= after_med / ctx_med <= 1.18):
            continue
        if 1.82 <= ratio <= 2.18:
            corrected[k] = freqs[k] / 2.0
        elif 0.45 <= ratio <= 0.55:
            corrected[k] = freqs[k] * 2.0

    for k, idx in enumerate(voiced_indices):
        if corrected[k] != freqs[k]:
            new_f = float(corrected[k])
            cents_dev, note = _cents_from_nearest(new_f)
            frames[idx].freq = round(new_f, 2)
            frames[idx].cents_deviation = cents_dev
            frames[idx].nearest_note = note



def _fix_octave_jump(prev_frames: list[PitchFrame], freq: float) -> float:
    """Fix single-frame octave jumps from the pitch tracker."""
    if len(prev_frames) < 3:
        return freq

    recent_voiced = [f for f in prev_frames[-5:] if f.is_voiced and f.freq > 0]
    if len(recent_voiced) < 2:
        return freq

    median_freq = float(np.median([f.freq for f in recent_voiced]))
    if median_freq <= 0:
        return freq

    ratio = freq / median_freq
    if 1.8 < ratio < 2.2:
        return freq / 2
    if 0.45 < ratio < 0.55:
        return freq * 2

    return freq
