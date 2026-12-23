import { useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { motion } from "framer-motion";
import { useAuthStore } from "../stores/auth";
import { authApi } from "../lib/api";
import AuthShell from "../components/AuthShell";

export default function Login() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [needsVerify, setNeedsVerify] = useState(false);
  const [resendMessage, setResendMessage] = useState("");
  const [resending, setResending] = useState(false);
  const [loading, setLoading] = useState(false);
  const { setAuth } = useAuthStore();
  const navigate = useNavigate();
  const location = useLocation();
  const passwordResetSuccess = Boolean(
    (location.state as { passwordReset?: boolean } | null)?.passwordReset
  );

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setNeedsVerify(false);
    setResendMessage("");
    setLoading(true);
    try {
      const res = await authApi.login({ email, password });
      setAuth(res.data.access_token, res.data.user);
      navigate("/");
    } catch (err: unknown) {
      const axiosErr = err as { response?: { status?: number; data?: { detail?: string } } };
      const statusCode = axiosErr?.response?.status;
      const detail = axiosErr?.response?.data?.detail;
      if (statusCode === 403 && detail && detail.toLowerCase().includes("verify")) {
        setNeedsVerify(true);
      }
      const msg = detail
        ? detail
        : !axiosErr?.response || (statusCode ?? 0) >= 500
        ? "Cannot reach backend API (expected on http://localhost:8001). Make sure the backend server is running."
        : "Login failed. Please try again.";
      setError(msg);
    } finally {
      setLoading(false);
    }
  };

  const handleResend = async () => {
    if (!email.trim()) return;
    setResending(true);
    setResendMessage("");
    try {
      const res = await authApi.resendVerification(email.trim());
      setResendMessage(
        res.data?.message ||
          "If that account needs verification, we've sent a new verification link."
      );
    } catch {
      setResendMessage("Could not send verification email right now. Please try again.");
    } finally {
      setResending(false);
    }
  };

  return (
    <AuthShell
      title="Welcome back"
      subtitle="Sign in to keep training your voice."
      headerActionLabel="Create account"
      headerActionTo="/register"
      footer={
        <p className="text-center text-[13px] text-text-dim">
          New to musique?{" "}
          <Link to="/register" className="text-accent hover:text-accent-hover transition-colors">
            Create an account
          </Link>
        </p>
      }
    >
      {passwordResetSuccess && !error && (
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          className="mb-4 px-3.5 py-2.5 rounded-2xl text-[13px] text-[#285737]"
          style={{
            background: "rgba(63, 125, 82, 0.14)",
            border: "1px solid #3F7D52",
          }}
        >
          ✓ Your password has been updated. Sign in with your new password.
        </motion.div>
      )}

      {error && (
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          className="mb-4 px-3.5 py-2.5 rounded-2xl text-[13px] text-[#B23A0E] space-y-2"
          style={{
            background: "rgba(217, 84, 30, 0.16)",
            border: "1px solid #D9541E",
          }}
        >
          <p>{error}</p>
          {needsVerify && (
            <button
              type="button"
              onClick={handleResend}
              disabled={resending}
              className="text-[12px] font-semibold underline hover:opacity-80 cursor-pointer"
            >
              {resending ? "Sending…" : "Resend verification email"}
            </button>
          )}
        </motion.div>
      )}

      {resendMessage && (
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          className="mb-4 px-3.5 py-2.5 rounded-2xl text-[13px] text-[#285737]"
          style={{
            background: "rgba(63, 125, 82, 0.14)",
            border: "1px solid #3F7D52",
          }}
        >
          {resendMessage}
        </motion.div>
      )}

      <form onSubmit={handleSubmit} className="card !p-6 space-y-4">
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
        <div>
          <div className="flex items-center justify-between mb-1.5">
            <label className="input-label !mb-0">Password</label>
            <Link
              to="/forgot-password"
              className="text-[11px] font-medium text-text-dim hover:text-ember transition-colors"
            >
              Forgot password?
            </Link>
          </div>
          <input
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="Your password"
            required
            className="input-field"
          />
        </div>
        <button type="submit" disabled={loading} className="btn-primary w-full !py-2.5">
          {loading ? "Signing in…" : "Sign in"}
        </button>
      </form>
    </AuthShell>
  );
}
