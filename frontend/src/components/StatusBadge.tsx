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
    color: "#9AA6B3",
    bg: "rgba(105, 117, 131, 0.18)",
    border: "rgba(105, 117, 131, 0.42)",
  },
  published: {
    label: "Open",
    studentLabel: "Ready to practise",
    icon: "●",
    color: "#F3EBDD",
    bg: "rgba(234, 224, 200, 0.14)",
    border: "rgba(234, 224, 200, 0.34)",
  },
  due_soon: {
    label: "Due soon",
    icon: "⏱",
    color: "#D49B9B",
    bg: "rgba(184, 121, 121, 0.18)",
    border: "rgba(184, 121, 121, 0.48)",
  },
  completed: {
    label: "Completed",
    icon: "✓",
    color: "#9BAA9A",
    bg: "rgba(155, 170, 154, 0.18)",
    border: "rgba(155, 170, 154, 0.45)",
  },
  overdue: {
    label: "Overdue",
    icon: "!",
    color: "#DFACAC",
    bg: "rgba(184, 121, 121, 0.24)",
    border: "#B87979",
  },
  archived: {
    label: "Archived",
    icon: "–",
    color: "#697583",
    bg: "rgba(105, 117, 131, 0.14)",
    border: "rgba(105, 117, 131, 0.32)",
  },
  processing: {
    label: "Analysing…",
    icon: "◌",
    color: "#EAE0C8",
    bg: "rgba(234, 224, 200, 0.14)",
    border: "rgba(234, 224, 200, 0.32)",
  },
  analyzed: {
    label: "Needs feedback",
    studentLabel: "Waiting for teacher feedback",
    icon: "●",
    color: "#D49B9B",
    bg: "rgba(184, 121, 121, 0.18)",
    border: "rgba(184, 121, 121, 0.45)",
  },
  pending: {
    label: "Needs feedback",
    studentLabel: "Waiting for teacher feedback",
    icon: "●",
    color: "#D49B9B",
    bg: "rgba(184, 121, 121, 0.18)",
    border: "rgba(184, 121, 121, 0.45)",
  },
  reviewed: {
    label: "Feedback shared",
    studentLabel: "Teacher feedback ready",
    icon: "✓",
    color: "#9BAA9A",
    bg: "rgba(155, 170, 154, 0.18)",
    border: "rgba(155, 170, 154, 0.45)",
  },
  analysis_failed: {
    label: "Analysis failed",
    icon: "!",
    color: "#DFACAC",
    bg: "rgba(184, 121, 121, 0.24)",
    border: "#B87979",
  },
  missing: {
    label: "Not yet submitted",
    icon: "–",
    color: "#D49B9B",
    bg: "rgba(184, 121, 121, 0.18)",
    border: "rgba(184, 121, 121, 0.45)",
  },
};

export default function StatusBadge({ status, audience }: StatusBadgeProps) {
  const cfg = STATUS_STYLES[status] || {
    label: status.replace(/_/g, " "),
    icon: "•",
    color: "#F3EBDD",
    bg: "rgba(243, 235, 221, 0.12)",
    border: "rgba(234, 224, 200, 0.25)",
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
