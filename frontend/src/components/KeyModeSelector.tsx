import type { KeyMode } from "../types/analysis";

export const KEY_MODE_OPTIONS: {
  id: KeyMode;
  label: string;
  shortLabel: string;
  description: string;
}[] = [
  {
    id: "allow_octave",
    label: "Match Key (Allow Octave)",
    shortLabel: "Match Key · Octave OK",
    description:
      "Requires the reference key, while allowing students to sing an octave higher or lower for their vocal range.",
  },
  {
    id: "exact_key",
    label: "Exact Key & Octave",
    shortLabel: "Exact Key Only",
    description:
      "Requires both the exact musical key and exact register/octave of the reference recording.",
  },
  {
    id: "allow_transposition",
    label: "Allow Transposition",
    shortLabel: "Transposition OK",
    description:
      "Automatically detects a consistent shift into another key while still scoring melodic accuracy.",
  },
];

export function formatKeyModeLabel(keyMode?: string | null): string {
  const match = KEY_MODE_OPTIONS.find((opt) => opt.id === keyMode);
  return match ? match.shortLabel : "Match Key · Octave OK";
}

export function KeyModeBadge({
  keyMode,
  className = "",
}: {
  keyMode?: string | null;
  className?: string;
}) {
  if (!keyMode) return null;
  const label = formatKeyModeLabel(keyMode);
  return (
    <span
      className={`h-badge border border-border-soft ${
        keyMode === "exact_key"
          ? "!text-[#B23A0E] bg-[#D9541E]/10"
          : keyMode === "allow_transposition"
            ? "!text-[#3F7D52] bg-[#3F7D52]/10"
            : "text-text-secondary bg-[#FBF8F1]"
      } ${className}`}
      title={KEY_MODE_OPTIONS.find((o) => o.id === keyMode)?.description}
    >
      {label}
    </span>
  );
}

interface KeyModeSelectorProps {
  value: KeyMode;
  onChange: (mode: KeyMode) => void;
  label?: string;
  helper?: string;
  compact?: boolean;
}

export default function KeyModeSelector({
  value,
  onChange,
  label = "Key Comparison Mode",
  helper,
  compact = false,
}: KeyModeSelectorProps) {
  return (
    <div className="space-y-2">
      <div>
        <label className="input-label !mb-0.5">{label}</label>
        {helper && <p className="text-[11px] text-text-dim">{helper}</p>}
      </div>
      <div className={`grid gap-2.5 ${compact ? "sm:grid-cols-3" : "md:grid-cols-3"}`}>
        {KEY_MODE_OPTIONS.map((opt) => {
          const active = value === opt.id;
          return (
            <button
              key={opt.id}
              type="button"
              onClick={() => onChange(opt.id)}
              aria-pressed={active}
              className={`text-left rounded-2xl border p-3 transition-colors cursor-pointer ${
                active
                  ? "border-[#141414] bg-[#F4EE9C]/55 shadow-sm"
                  : "border-border-soft bg-[#FBF8F1] hover:border-border-hover"
              }`}
            >
              <div className="flex items-center justify-between gap-2">
                <span className="text-[12px] font-semibold text-ink">{opt.label}</span>
                {active && (
                  <span
                    aria-hidden="true"
                    className="w-2 h-2 rounded-full bg-[#141414] shrink-0"
                  />
                )}
              </div>
              {!compact && (
                <p className="text-[11px] text-text-dim leading-snug mt-1">
                  {opt.description}
                </p>
              )}
            </button>
          );
        })}
      </div>
    </div>
  );
}
