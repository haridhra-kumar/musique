interface StatusBadgeProps {
  status: string;
  audience?: "teacher" | "student";
}

const STATUS_STYLES: Record<
  string,
  { label: string; studentLabel?: string; icon: string; color: string; bg: string; border: string }
> = {
  draft: {
    label: "Draft",
    icon: "✎",
    color: "#5A574F",
    bg: "rgba(105, 117, 131, 0.18)",
    border: "rgba(105, 117, 131, 0.42)",
  },
  published: {
    label: "Open",
    studentLabel: "Ready to practise",
    icon: "●",
    color: "#2A2A2A",
    bg: "rgba(20, 20, 20, 0.14)",
    border: "rgba(20, 20, 20, 0.34)",
  },
  due_soon: {
    label: "Due soon",
    icon: "⏱",
    color: "#C2410C",
    bg: "rgba(217, 84, 30, 0.18)",
    border: "rgba(217, 84, 30, 0.48)",
  },
  completed: {
    label: "Completed",
    icon: "✓",
    color: "#3F7D52",
    bg: "rgba(63, 125, 82, 0.18)",
    border: "rgba(63, 125, 82, 0.45)",
  },
  overdue: {
    label: "Overdue",
    icon: "!",
    color: "#B23A0E",
    bg: "rgba(217, 84, 30, 0.24)",
    border: "#D9541E",
  },
  archived: {
    label: "Archived",
    icon: "–",
    color: "#8A8476",
    bg: "rgba(105, 117, 131, 0.14)",
    border: "rgba(105, 117, 131, 0.32)",
  },
  processing: {
    label: "Analysing…",
    icon: "◌",
    color: "#141414",
    bg: "rgba(20, 20, 20, 0.14)",
    border: "rgba(20, 20, 20, 0.32)",
  },
  analyzed: {
    label: "Needs feedback",
    studentLabel: "Waiting for teacher feedback",
    icon: "●",
    color: "#C2410C",
    bg: "rgba(217, 84, 30, 0.18)",
    border: "rgba(217, 84, 30, 0.45)",
  },
  pending: {
    label: "Needs feedback",
    studentLabel: "Waiting for teacher feedback",
    icon: "●",
    color: "#C2410C",
    bg: "rgba(217, 84, 30, 0.18)",
    border: "rgba(217, 84, 30, 0.45)",
  },
  reviewed: {
    label: "Feedback shared",
    studentLabel: "Teacher feedback ready",
    icon: "✓",
    color: "#3F7D52",
    bg: "rgba(63, 125, 82, 0.18)",
    border: "rgba(63, 125, 82, 0.45)",
  },
  analysis_failed: {
    label: "Analysis failed",
    icon: "!",
    color: "#B23A0E",
    bg: "rgba(217, 84, 30, 0.24)",
    border: "#D9541E",
  },
  missing: {
    label: "Not yet submitted",
    icon: "–",
    color: "#C2410C",
    bg: "rgba(217, 84, 30, 0.18)",
    border: "rgba(217, 84, 30, 0.45)",
  },
  verified: {
    label: "Verified",
    icon: "✓",
    color: "#3F7D52",
    bg: "rgba(63, 125, 82, 0.16)",
    border: "rgba(63, 125, 82, 0.45)",
  },
  unverified: {
    label: "Unverified",
    icon: "!",
    color: "#B23A0E",
    bg: "rgba(217, 84, 30, 0.16)",
    border: "rgba(217, 84, 30, 0.48)",
  },
};

export default function StatusBadge({ status, audience }: StatusBadgeProps) {
  const cfg = STATUS_STYLES[status] || {
    label: status.replace(/_/g, " "),
    icon: "•",
    color: "#2A2A2A",
    bg: "rgba(20, 20, 20, 0.12)",
    border: "rgba(20, 20, 20, 0.25)",
  };
  const text = audience === "student" && cfg.studentLabel ? cfg.studentLabel : cfg.label;

  return (
    <span
      className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-medium whitespace-nowrap"
      style={{
        color: cfg.color,
        background: cfg.bg,
        border: `1px solid ${cfg.border}`,
      }}
    >
      <span aria-hidden="true" className="text-[10px] leading-none">{cfg.icon}</span>
      <span>{text}</span>
    </span>
  );
}
