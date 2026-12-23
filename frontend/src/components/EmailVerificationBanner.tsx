import { useEffect, useState } from "react";
import { useAuthStore } from "../stores/auth";
import { authApi } from "../lib/api";

const DISMISS_KEY = "musique_hide_verify_banner";

export default function EmailVerificationBanner() {
  const user = useAuthStore((s) => s.user);
  const [dismissed, setDismissed] = useState(() => {
    try {
      return sessionStorage.getItem(DISMISS_KEY) === "1";
    } catch {
      return false;
    }
  });
  const [sending, setSending] = useState(false);
  const [sentMessage, setSentMessage] = useState("");
  const [errorMessage, setErrorMessage] = useState("");
  const [cooldown, setCooldown] = useState(0);

  useEffect(() => {
    if (cooldown <= 0) return;
    const timer = window.setTimeout(() => setCooldown((c) => Math.max(0, c - 1)), 1000);
    return () => window.clearTimeout(timer);
  }, [cooldown]);

  if (!user || user.is_email_verified !== false || dismissed) {
    return null;
  }

  const handleDismiss = () => {
    setDismissed(true);
    try {
      sessionStorage.setItem(DISMISS_KEY, "1");
    } catch {
      // ignore storage errors
    }
  };

  const handleResend = async () => {
    setErrorMessage("");
    setSentMessage("");
    setSending(true);
    try {
      await authApi.resendVerification();
      setSentMessage("Verification link sent — check your inbox.");
      setCooldown(60);
    } catch (err: unknown) {
      const axiosErr = err as { response?: { data?: { detail?: string } } };
      setErrorMessage(
        axiosErr?.response?.data?.detail || "Could not send email right now. Please try again shortly."
      );
    } finally {
      setSending(false);
    }
  };

  return (
    <div
      role="status"
      className="mb-5 rounded-2xl border border-[#141414] bg-[#F4EE9C] px-4 py-3 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3"
    >
      <div className="min-w-0">
        <p className="text-[13px] font-medium text-[#141414]">
          Please verify your email address
        </p>
        <p className="text-[12px] text-[#3A3833] mt-0.5 truncate">
          We sent a verification link to <span className="font-medium">{user.email}</span>.
        </p>
        {sentMessage && (
          <p className="text-[12px] font-medium text-[#3F7D52] mt-1">{sentMessage} ✓</p>
        )}
        {errorMessage && (
          <p className="text-[12px] font-medium text-[#B23A0E] mt-1">{errorMessage}</p>
        )}
      </div>

      <div className="flex items-center gap-2 shrink-0">
        <button
          type="button"
          onClick={handleResend}
          disabled={sending || cooldown > 0}
          className="btn-primary !px-3.5 !py-1.5 !text-[12px] whitespace-nowrap"
        >
          {sending
            ? "Sending…"
            : cooldown > 0
            ? `Resend in ${cooldown}s`
            : "Resend email"}
        </button>
        <button
          type="button"
          onClick={handleDismiss}
          aria-label="Dismiss verification reminder"
          className="p-1.5 text-[#5A574F] hover:text-[#141414] transition-colors cursor-pointer"
        >
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round">
            <path d="M18 6L6 18M6 6l12 12" />
          </svg>
        </button>
      </div>
    </div>
  );
}
