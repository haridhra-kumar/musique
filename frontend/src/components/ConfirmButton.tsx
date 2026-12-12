import { useState } from "react";

interface ConfirmButtonProps {
  label: string;
  confirmLabel?: string;
  onConfirm: () => void;
  disabled?: boolean;
  className?: string;
}

export default function ConfirmButton({
  label,
  confirmLabel = "Confirm?",
  onConfirm,
  disabled = false,
  className = "text-[11px] text-text-soft hover:text-error cursor-pointer transition-colors",
}: ConfirmButtonProps) {
  const [confirming, setConfirming] = useState(false);

  if (confirming) {
    return (
      <span
        className="inline-flex items-center gap-1.5"
        onClick={(e) => e.stopPropagation()}
      >
        <button
          type="button"
          disabled={disabled}
          onClick={(e) => {
            e.stopPropagation();
            setConfirming(false);
            onConfirm();
          }}
          className="px-2.5 py-0.5 rounded-full text-[11px] font-medium bg-[#D9541E]/20 text-error border border-[#D9541E] hover:bg-[#D9541E]/30 cursor-pointer"
        >
          {confirmLabel}
        </button>
        <button
          type="button"
          onClick={(e) => {
            e.stopPropagation();
            setConfirming(false);
          }}
          className="px-1.5 py-0.5 rounded text-[11px] text-text-soft hover:text-text-primary cursor-pointer"
        >
          Cancel
        </button>
      </span>
    );
  }

  return (
    <button
      type="button"
      disabled={disabled}
      onClick={(e) => {
        e.stopPropagation();
        setConfirming(true);
      }}
      className={className}
    >
      {label}
    </button>
  );
}
