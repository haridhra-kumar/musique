import { useState } from "react";

interface CopyCodePillProps {
  code: string;
  prefix?: string;
  size?: "sm" | "md";
}

export default function CopyCodePill({ code, prefix, size = "md" }: CopyCodePillProps) {
  const [copied, setCopied] = useState(false);

  const handleCopy = async (e: React.MouseEvent) => {
    e.stopPropagation();
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      // Fallback ignored if clipboard permission unavailable
    }
  };

  return (
    <button
      type="button"
      onClick={handleCopy}
      title={`Copy code ${code}`}
      className={`inline-flex items-center gap-2 rounded-full border border-border bg-bg-input hover:border-[#3F7D52] transition-colors cursor-pointer font-mono ${
        size === "sm" ? "px-3 py-1 text-[11px]" : "px-3.5 py-1.5 text-[13px]"
      }`}
    >
      {prefix && <span className="font-sans text-text-dim">{prefix}</span>}
      <span className="text-[#141414] font-medium">{code}</span>
      <span className={`font-sans text-[10px] ${copied ? "text-[#3F7D52] font-semibold" : "text-text-soft"}`}>
        {copied ? "Copied ✓" : "Copy"}
      </span>
    </button>
  );
}
