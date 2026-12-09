import { useState } from "react";
import { Link } from "react-router-dom";

export interface ChecklistStep {
  id: string;
  title: string;
  description: string;
  done: boolean;
  actionLabel?: string;
  actionTo?: string;
}

interface SetupChecklistProps {
  storageKey: string;
  heading: string;
  subtitle: string;
  steps: ChecklistStep[];
}

export default function SetupChecklist({
  storageKey,
  heading,
  subtitle,
  steps,
}: SetupChecklistProps) {
  const [dismissed, setDismissed] = useState<boolean>(() => {
    try {
      return localStorage.getItem(storageKey) === "dismissed";
    } catch {
      return false;
    }
  });

  const completedCount = steps.filter((s) => s.done).length;
  const allDone = completedCount === steps.length;

  if (dismissed || allDone) {
    return null;
  }

  const handleDismiss = () => {
    try {
      localStorage.setItem(storageKey, "dismissed");
    } catch {
      // ignore storage errors
    }
    setDismissed(true);
  };

  return (
    <div className="card mb-6" style={{ borderColor: "rgba(155,170,154,0.38)" }}>
      <div className="flex items-start justify-between gap-4 mb-4">
        <div>
          <div className="flex items-center gap-2.5">
            <p className="card-title !mb-0 !text-[#9BAA9A]">{heading}</p>
            <span className="h-badge !text-[#9BAA9A] !border-[#9BAA9A]/35">
              {completedCount} of {steps.length} done
            </span>
          </div>
          <p className="text-[12px] text-text-dim mt-1">{subtitle}</p>
        </div>
        <button
          type="button"
          onClick={handleDismiss}
          className="text-[11px] text-text-faint hover:text-[#F3EBDD] cursor-pointer shrink-0"
        >
          Dismiss
        </button>
      </div>

      <div className="space-y-2.5">
        {steps.map((step, idx) => (
          <div
            key={step.id}
            className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 rounded-md border border-border-soft bg-[#202833] px-3.5 py-2.5"
          >
            <div className="flex items-start gap-3">
              <span
                className="w-5 h-5 rounded-full flex items-center justify-center text-[11px] font-semibold shrink-0 mt-0.5"
                style={
                  step.done
                    ? { background: "#9BAA9A", color: "#171D25", border: "1px solid #9BAA9A" }
                    : { background: "rgba(234,224,200,0.14)", color: "#EAE0C8", border: "1px solid rgba(234,224,200,0.38)" }
                }
              >
                {step.done ? "✓" : idx + 1}
              </span>
              <div>
                <p className={`text-[13px] ${step.done ? "text-text-faint line-through" : "text-text-primary font-medium"}`}>
                  {step.title}
                </p>
                <p className="text-[12px] text-text-dim mt-0.5">{step.description}</p>
              </div>
            </div>
            {!step.done && step.actionLabel && step.actionTo && (
              <Link to={step.actionTo} className="shrink-0">
                <button type="button" className="btn-secondary !py-1.5 !px-3 !text-[12px]">
                  {step.actionLabel}
                </button>
              </Link>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
