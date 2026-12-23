import { useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import AuthShell from "../components/AuthShell";
import { authApi } from "../lib/api";
import { useAuthStore } from "../stores/auth";

type VerifyState = "verifying" | "success" | "error" | "missing";

export default function VerifyEmail() {
  const [searchParams] = useSearchParams();
  const { token: authToken, setUser } = useAuthStore();
  const initialToken = useRef(searchParams.get("token")?.trim() || "");
  const sentHint = searchParams.get("sent") === "1";

  const [state, setState] = useState<VerifyState>(
    initialToken.current ? "verifying" : "missing"
  );
  const [message, setMessage] = useState("");
  const [resendEmail, setResendEmail] = useState("");
  const [resending, setResending] = useState(false);
  const [resendDone, setResendDone] = useState("");
  const [resendError, setResendError] = useState("");
  const startedRef = useRef(false);

  useEffect(() => {
    const rawToken = initialToken.current;
    if (!rawToken || startedRef.current) return;
    startedRef.current = true;

    // Strip sensitive token from address bar immediately after reading
    window.history.replaceState({}, document.title, window.location.pathname);

    authApi
      .verifyEmail(rawToken)
      .then(async (res) => {
        setState("success");
        setMessage(res.data?.message || "Your email has been verified.");
        if (authToken) {
          try {
            const meRes = await authApi.me();
            setUser(meRes.data);
          } catch {
            // ignore profile refresh failure
          }
        }
      })
      .catch((err: unknown) => {
        const axiosErr = err as { response?: { data?: { detail?: string } } };
        setState("error");
        setMessage(
          axiosErr?.response?.data?.detail ||
            "This verification link is invalid or has expired."
        );
      });
  }, [authToken, setUser]);

  const handleResend = async (e: React.FormEvent) => {
    e.preventDefault();
    setResendError("");
    setResendDone("");
    setResending(true);
    try {
      const res = await authApi.resendVerification(
        authToken ? undefined : resendEmail.trim()
      );
      setResendDone(
        res.data?.message ||
          "If that account needs verification, we've sent a new verification link."
      );
    } catch (err: unknown) {
      const axiosErr = err as { response?: { data?: { detail?: string } } };
      setResendError(
        axiosErr?.response?.data?.detail || "Could not send email right now. Please try again."
      );
    } finally {
      setResending(false);
    }
  };

  const title =
    state === "success"
      ? "Email verified"
      : state === "error"
      ? "Verification link expired"
      : state === "verifying"
      ? "Verifying your email"
      : "Check your inbox";

  const subtitle =
    state === "success"
      ? "Your Musique account is confirmed and ready."
      : state === "error"
      ? "Request a fresh link below to finish verifying."
      : state === "verifying"
      ? "One moment while we confirm your link."
      : sentHint
      ? "We sent a verification link to your email address."
      : "Enter your email to receive a fresh verification link.";

  return (
    <AuthShell
      title={title}
      subtitle={subtitle}
      headerActionLabel={authToken ? "Dashboard" : "Sign in"}
      headerActionTo={authToken ? "/" : "/login"}
      maxWidthClass="max-w-[400px]"
      footer={
        <p className="text-center text-[13px] text-text-dim">
          <Link to={authToken ? "/" : "/login"} className="text-accent hover:text-accent-hover transition-colors">
            {authToken ? "Back to dashboard" : "Back to sign in"}
          </Link>
        </p>
      }
    >
      <div className="card !p-6 space-y-4">
        {state === "verifying" && (
          <div className="py-4 text-center space-y-3">
            <div className="w-8 h-8 mx-auto rounded-full border-2 border-[#141414]/20 border-t-[#3F7D52] animate-spin" />
            <p className="text-[13px] text-text-dim">Confirming your verification link…</p>
          </div>
        )}

        {state === "success" && (
          <div className="space-y-4">
            <div
              className="px-3.5 py-3 rounded-2xl text-[13px] text-[#285737] font-medium"
              style={{
                background: "rgba(63, 125, 82, 0.14)",
                border: "1px solid #3F7D52",
              }}
            >
              ✓ {message}
            </div>
            <Link to={authToken ? "/" : "/login"} className="btn-primary w-full !py-2.5 block text-center">
              {authToken ? "Continue to Musique" : "Sign in"}
            </Link>
          </div>
        )}

        {(state === "error" || state === "missing") && (
          <div className="space-y-4">
            {state === "error" && (
              <div
                className="px-3.5 py-2.5 rounded-2xl text-[13px] text-[#B23A0E]"
                style={{
                  background: "rgba(217, 84, 30, 0.16)",
                  border: "1px solid #D9541E",
                }}
              >
                {message}
              </div>
            )}

            {resendDone && (
              <div
                className="px-3.5 py-2.5 rounded-2xl text-[13px] text-[#285737]"
                style={{
                  background: "rgba(63, 125, 82, 0.14)",
                  border: "1px solid #3F7D52",
                }}
              >
                {resendDone}
              </div>
            )}

            {resendError && (
              <div
                className="px-3.5 py-2.5 rounded-2xl text-[13px] text-[#B23A0E]"
                style={{
                  background: "rgba(217, 84, 30, 0.16)",
                  border: "1px solid #D9541E",
                }}
              >
                {resendError}
              </div>
            )}

            <form onSubmit={handleResend} className="space-y-3">
              {!authToken && (
                <div>
                  <label className="input-label">Email</label>
                  <input
                    type="email"
                    value={resendEmail}
                    onChange={(e) => setResendEmail(e.target.value)}
                    placeholder="you@example.com"
                    required
                    className="input-field"
                  />
                </div>
              )}
              <button type="submit" disabled={resending} className="btn-primary w-full !py-2.5">
                {resending ? "Sending…" : "Send verification link"}
              </button>
            </form>
          </div>
        )}
      </div>
    </AuthShell>
  );
}
