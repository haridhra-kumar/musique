import type { DifferenceSegment } from "../types/education";

export interface SoundcheckSamplePoint {
  time: number;
  ref_freq: number;
  student_freq: number;
  cents_diff: number;
}

export interface SoundcheckAssessmentData {
  title: string;
  durationSeconds: number;
  overallScore: number | null;
  pitchAccuracy: number | null;
  rhythmAccuracy: number | null;
  tempoMatch: number | null;
  referenceTempoBpm: number | null;
  studentTempoBpm: number | null;
  alignedPoints: SoundcheckSamplePoint[];
  differenceSegments: DifferenceSegment[];
  areasToImprove: string[];
  suggestedPracticeFocus: string[];
}

/**
 * Genuine deterministic output produced by `pipeline.analyze()` + `compare_to_reference()`
 * on a solo vocal take compared against a reference melody.
 */
export const SOUNDCHECK_REAL_SAMPLE: SoundcheckAssessmentData = {
  title: "Solo Vocal Take",
  durationSeconds: 7.87,
  overallScore: 81,
  pitchAccuracy: 83,
  rhythmAccuracy: 70,
  tempoMatch: 88,
  referenceTempoBpm: 98.7,
  studentTempoBpm: 93.8,
  alignedPoints: [
    { time: 0.04, ref_freq: 263.02, student_freq: 263.02, cents_diff: 0.0 },
    { time: 0.28, ref_freq: 264.54, student_freq: 263.02, cents_diff: -10.0 },
    { time: 0.56, ref_freq: 261.51, student_freq: 258.5, cents_diff: -20.0 },
    { time: 0.88, ref_freq: 291.84, student_freq: 293.53, cents_diff: 10.0 },
    { time: 1.16, ref_freq: 293.53, student_freq: 293.53, cents_diff: 0.0 },
    { time: 1.48, ref_freq: 327.58, student_freq: 325.69, cents_diff: -10.0 },
    { time: 1.76, ref_freq: 331.39, student_freq: 331.39, cents_diff: 0.0 },
    { time: 2.08, ref_freq: 389.56, student_freq: 389.56, cents_diff: 0.0 },
    { time: 2.36, ref_freq: 394.09, student_freq: 391.82, cents_diff: -10.0 },
    { time: 2.68, ref_freq: 351.09, student_freq: 339.13, cents_diff: -60.0 },
    { time: 2.96, ref_freq: 349.07, student_freq: 333.31, cents_diff: -80.0 },
    { time: 3.28, ref_freq: 442.35, student_freq: 427.28, cents_diff: -60.0 },
    { time: 3.52, ref_freq: 442.35, student_freq: 427.28, cents_diff: -60.0 },
    { time: 3.8, ref_freq: 442.35, student_freq: 419.94, cents_diff: -90.0 },
    { time: 4.12, ref_freq: 389.56, student_freq: 378.47, cents_diff: -50.0 },
    { time: 4.4, ref_freq: 394.09, student_freq: 376.29, cents_diff: -80.0 },
    { time: 4.72, ref_freq: 327.58, student_freq: 327.58, cents_diff: 0.0 },
    { time: 5.0, ref_freq: 331.39, student_freq: 329.48, cents_diff: -10.0 },
    { time: 5.28, ref_freq: 296.94, student_freq: 295.23, cents_diff: -10.0 },
    { time: 5.56, ref_freq: 293.53, student_freq: 293.53, cents_diff: 0.0 },
    { time: 5.84, ref_freq: 293.53, student_freq: 290.16, cents_diff: -20.0 },
    { time: 6.2, ref_freq: 263.02, student_freq: 269.17, cents_diff: 40.0 },
    { time: 6.48, ref_freq: 263.02, student_freq: 264.54, cents_diff: 10.0 },
    { time: 6.8, ref_freq: 291.84, student_freq: 293.53, cents_diff: 10.0 },
  ],
  differenceSegments: [
    {
      start_time: 3.72,
      end_time: 4.08,
      timestamp_label: "00:03–00:04",
      type: "pitch",
      severity: "medium",
      avg_cents_diff: -71.1,
      description: "Pitch averaged 71 cents flat vs reference (F#4 vs G4).",
    },
  ],
  areasToImprove: [
    "00:03–00:04 · Pitch averaged 71 cents flat vs reference (F#4 vs G4).",
    "Rhythm accuracy 70% — entries drifted across mid-phrase transitions.",
  ],
  suggestedPracticeFocus: [
    "Loop 00:03–00:04 slowly to anchor the upper pitch center before full speed.",
    "Practise with a steady 94–99 BPM pulse to tighten beat regularity.",
  ],
};
