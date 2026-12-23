import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import AuthShell from "../components/AuthShell";
import { authApi } from "../lib/api";

type TokenCheckState = "checking" | "valid" | "invalid";

export default function ResetPassword() {
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const rawTokenRef = useRef(searchParams.get("token")?.trim() || "");

  const [checkState, setCheckState] = useState<TokenCheckState>(
    rawTokenRef.current ? "checking" : "invalid"
  );
  const [invalidMessage, setInvalidMessage] = useState(
    rawTokenRef.current ? "" : "This reset link is missing a token. Request a new one below."
  );
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const checkedRef = useRef(false);

  useEffect(() => {
    const token = rawTokenRef.current;
    if (!token || checkedRef.current) return;
    checkedRef.current = true;

    // Strip sensitive token from address bar immediately
    window.history.replaceState({}, document.title, window.location.pathname);

    authApi
      .validateResetToken(token)
      .then((res) => {
        if (res.data?.valid) {
          setCheckState("valid");
        } else {
          setCheckState("invalid");
          setInvalidMessage(
            res.data?.message || "This reset link is invalid or has expired."
          );
        }
      })
      .catch(() => {
        setCheckState("invalid");
        setInvalidMessage("Could not verify this reset link. Please request a new one.");
      });
  }, []);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    if (password.length < 6) {
      setError("Password must be at least 6 characters");
      return;
    }
    if (password !== confirmPassword) {
      setError("Passwords do not match");
      return;
    }
    setLoading(true);
    try {
      await authApi.resetPassword({
        token: rawTokenRef.current,
        new_password: password,
      });
      navigate("/login", { replace: true, state: { passwordReset: true } });
    } catch (err: unknown) {
      const axiosErr = err as { response?: { data?: { detail?: string } } };
      setError(
        axiosErr?.response?.data?.detail ||
          "Could not reset password. The link may have expired."
      );
    } finally {
      setLoading(false);
    }
  };

  return (
    <AuthShell
      title="Choose a new password"
      subtitle="Pick a strong password you haven't used before."
      headerActionLabel="Sign in"
      headerActionTo="/login"
      footer={
        <p className="text-center text-[13px] text-text-dim">
          <Link to="/forgot-password" className="text-accent hover:text-accent-hover transition-colors">
            Request a new reset link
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
        {checkState === "checking" && (
          <div className="py-4 text-center space-y-3">
            <div className="w-8 h-8 mx-auto rounded-full border-2 border-[#141414]/20 border-t-[#3F7D52] animate-spin" />
            <p className="text-[13px] text-text-dim">Checking your reset link…</p>
          </div>
        )}

        {checkState === "invalid" && (
          <div className="space-y-4">
            <div
              className="px-3.5 py-2.5 rounded-2xl text-[13px] text-[#B23A0E]"
              style={{
                background: "rgba(217, 84, 30, 0.16)",
                border: "1px solid #D9541E",
              }}
            >
              {invalidMessage}
            </div>
            <Link to="/forgot-password" className="btn-primary w-full !py-2.5 block text-center">
              Request a new link
            </Link>
          </div>
        )}

        {checkState === "valid" && (
          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="input-label">New Password</label>
              <input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="At least 6 characters"
                required
                className="input-field"
              />
            </div>
            <div>
              <label className="input-label">Confirm Password</label>
              <input
                type="password"
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                placeholder="Repeat new password"
                required
                className="input-field"
              />
            </div>
            <button type="submit" disabled={loading} className="btn-primary w-full !py-2.5">
              {loading ? "Updating password…" : "Update password"}
            </button>
          </form>
        )}
      </div>
    </AuthShell>
  );
}
