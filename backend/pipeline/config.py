"""
Central configuration for all tunable pipeline parameters.
Every threshold, weight, and magic number lives here so calibration
is a config change, not a code change.
"""

SAMPLE_RATE = 16_000  # Hz — universal rate; CREPE expects 16 kHz

# ── Audio loader ──────────────────────────────────────────────
SILENCE_TRIM_TOP_DB = 25          # dB below peak to consider silence
NOISE_REDUCE_PROP_DECREASE = 0.6  # 0 = none, 1 = full; 0.6 avoids eating quiet vocals
NOISE_REDUCE_STATIONARY = True    # True = constant-noise assumption (fan/AC)

# ── Quality check ─────────────────────────────────────────────
SNR_WARNING_THRESHOLD = 10.0  # dB — below this, flag quality_warning
NOISE_FLOOR_PERCENTILE = 10   # lowest-energy N% of frames = noise estimate

# ── Pitch detection ───────────────────────────────────────────
CREPE_MODEL_CAPACITY = "tiny"     # tiny | small | medium | large | full
CREPE_STEP_SIZE = 20              # ms per frame (50 fps — optimal for vocal analysis)
CREPE_CONFIDENCE_THRESHOLD = 0.50 # below this = unvoiced / unreliable
PYIN_FMIN = 65.0                  # Hz — lowest expected vocal pitch (C2)
PYIN_FMAX = 1000.0                # Hz — highest expected vocal pitch (B5)
PYIN_AGREEMENT_CENTS = 30.0       # if CREPE & pYIN within this, boost confidence
OCTAVE_JUMP_CENTS = 1100.0        # detect tracker octave errors (< 1200 for tolerance)

# ── Key detection ─────────────────────────────────────────────
MIN_DURATION_FOR_KEY = 3.0  # seconds — below this, key detection unreliable

# ── Rhythm & tempo ────────────────────────────────────────────
USE_MADMOM = True                  # use madmom as secondary beat tracker
BEAT_AGREEMENT_TOLERANCE = 0.07    # seconds — within this, beats agree
TEMPO_DRIFT_WINDOW = 8            # beats — sliding window for drift detection
TEMPO_MIN_CONFIDENCE = 0.45       # minimum beat confidence to emit tempo flags
TEMPO_MIN_BEATS = 8               # minimum beats before judging local tempo drift

# ── Scoring weights ───────────────────────────────────────────
WEIGHT_PITCH = 0.50
WEIGHT_RHYTHM = 0.25
WEIGHT_TEMPO = 0.15
WEIGHT_VOCAL_STABILITY = 0.10

# ── Mistake & deviation detection ─────────────────────────────
# Calibrated thresholds: smooth short vibrato cycles (~0.28s pitch center),
# enforce confidence & continuity across rests, and merge contiguous runs.
MISTAKE_MERGE_WINDOW = 3.0        # seconds — merge nearby deviations of same type
TEMPO_MERGE_WINDOW = 5.0          # seconds — merge nearby tempo segments
PITCH_DEVIATION_MEDIUM = 60       # cents — >½ semitone center drift
PITCH_DEVIATION_HIGH = 115        # cents — >1 semitone wrong note
PITCH_SUSTAINED_MIN_SEC = 0.45    # off-pitch center must persist this long
PITCH_MIN_RUN_POINTS = 4          # minimum aligned points to emit a pitch flag
PITCH_GAP_SPLIT_SEC = 0.35        # flush pitch run across rests larger than this
PITCH_SMOOTH_WINDOW_SEC = 0.28    # centered window for vibrato-resilient pitch center
RHYTHM_DEVIATION_MEDIUM = 0.08    # seconds early/late for "medium"
RHYTHM_DEVIATION_HIGH = 0.15      # seconds early/late for "high"
SOLO_TEMPO_DEVIATION_MEDIUM = 0.14  # 14% local solo tempo drift threshold
SOLO_TEMPO_DEVIATION_HIGH = 0.25    # 25% severe local solo tempo drift
COMP_TEMPO_DEVIATION_MEDIUM = 0.16  # 16% reference-vs-student tempo difference
TEMPO_SEGMENT_MIN_SEC = 2.5       # minimum continuous tempo segment duration
LOCAL_WARP_RUSH_RATIO = 1.20      # ref_dt / stu_dt >= 1.20 -> rushing
LOCAL_WARP_DRAG_RATIO = 0.82      # ref_dt / stu_dt <= 0.82 -> dragging

# ── Feedback score bands ──────────────────────────────────────
SCORE_EXCELLENT = 85
SCORE_GOOD = 70
SCORE_FAIR = 55
SCORE_NEEDS_WORK = 40  # below this = "needs significant work"
