import { useState } from "react";
import { Link } from "react-router-dom";
import AuthShell from "../components/AuthShell";
import { authApi } from "../lib/api";

export default function ForgotPassword() {
  const [email, setEmail] = useState("");
  const [loading, setLoading] = useState(false);
  const [submittedMessage, setSubmittedMessage] = useState("");
  const [error, setError] = useState("");

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setSubmittedMessage("");
    setLoading(true);
    try {
      const res = await authApi.forgotPassword(email.trim());
      setSubmittedMessage(
        res.data?.message ||
          "If an account exists for that email, a password reset link has been sent."
      );
    } catch (err: unknown) {
      const axiosErr = err as { response?: { status?: number; data?: { detail?: string } } };
      setError(
        axiosErr?.response?.data?.detail ||
          (!axiosErr?.response || (axiosErr.response.status ?? 0) >= 500
            ? "Cannot reach backend API. Please make sure the server is running."
            : "Could not send reset email. Please try again.")
      );
    } finally {
      setLoading(false);
    }
  };

  return (
    <AuthShell
      title="Reset your password"
      subtitle="Enter your email and we'll send you a single-use reset link."
      headerActionLabel="Sign in"
      headerActionTo="/login"
      footer={
        <p className="text-center text-[13px] text-text-dim">
          Remembered it?{" "}
          <Link to="/login" className="text-accent hover:text-accent-hover transition-colors">
            Back to sign in
          </Link>
        </p>
      }
    >
      {error && (
        <div
          className="mb-4 px-3.5 py-2.5 rounded-2xl text-[13px] text-[#B23A0E]"
          style={{
            background: "rgba(217, 84, 30, 0.16)",
            border: "1px solid #D9541E",
          }}
        >
          {error}
        </div>
      )}

      <div className="card !p-6">
        {submittedMessage ? (
          <div className="space-y-4">
            <div
              className="px-3.5 py-3 rounded-2xl text-[13px] text-[#285737]"
              style={{
                background: "rgba(63, 125, 82, 0.14)",
                border: "1px solid #3F7D52",
              }}
            >
              {submittedMessage}
            </div>
            <p className="text-[12px] text-text-dim">
              Didn&apos;t see it? Check your spam folder or wait a minute before trying again.
            </p>
            <button
              type="button"
              onClick={() => setSubmittedMessage("")}
              className="btn-secondary w-full !py-2.5"
            >
              Send another link
            </button>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="input-label">Email</label>
              <input
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@example.com"
                required
                className="input-field"
              />
            </div>
            <button type="submit" disabled={loading} className="btn-primary w-full !py-2.5">
              {loading ? "Sending link…" : "Send reset link"}
            </button>
          </form>
        )}
      </div>
    </AuthShell>
  );
}
