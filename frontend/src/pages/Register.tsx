import { useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { motion } from "framer-motion";
import { useAuthStore } from "../stores/auth";
import { authApi } from "../lib/api";
import type { UserRole } from "../types/education";

export default function Register() {
  const [searchParams] = useSearchParams();
  const [role, setRole] = useState<UserRole>(() =>
    searchParams.get("role") === "teacher" ? "teacher" : "student"
  );
  const [teacherMode, setTeacherMode] = useState<"independent" | "organisation">("independent");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [organisationName, setOrganisationName] = useState("");
  const [inviteCode, setInviteCode] = useState("");
  const [studioName, setStudioName] = useState("");
  const [teacherCode, setTeacherCode] = useState("");
  const [codeStatus, setCodeStatus] = useState<{
    checking: boolean;
    available?: boolean;
    message?: string;
  }>({ checking: false });
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const { setAuth } = useAuthStore();
  const navigate = useNavigate();

  useEffect(() => {
    if (role !== "teacher" || teacherMode !== "independent") {
      setCodeStatus({ checking: false });
      return;
    }
    const trimmed = teacherCode.trim();
    if (!trimmed) {
      setCodeStatus({ checking: false });
      return;
    }

    setCodeStatus({ checking: true });
    const timer = setTimeout(async () => {
      try {
        const res = await authApi.checkCode(trimmed);
        setCodeStatus({
          checking: false,
          available: res.data.available,
          message: res.data.message,
        });
      } catch {
        setCodeStatus({ checking: false });
      }
    }, 350);

    return () => clearTimeout(timer);
  }, [teacherCode, role, teacherMode]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    if (password !== confirmPassword) { setError("Passwords do not match"); return; }
    if (password.length < 6) { setError("Password must be at least 6 characters"); return; }
    if (role === "org_admin" && !organisationName.trim()) {
      setError("Organisation name is required");
      return;
    }
    if (role === "teacher" && teacherMode === "independent" && codeStatus.available === false) {
      setError(codeStatus.message || "This code already exists. Please choose a different code.");
      return;
    }

    setLoading(true);
    try {
      const useInviteCode =
        role === "student"
          ? inviteCode.trim() || undefined
          : role === "teacher" && teacherMode === "organisation"
          ? inviteCode.trim() || undefined
          : undefined;

      const res = await authApi.register({
        email,
        name,
        password,
        role,
        organisation_name: role === "org_admin" ? organisationName.trim() : undefined,
        invite_code: useInviteCode,
        teacher_code:
          role === "teacher" && teacherMode === "independent" && teacherCode.trim()
            ? teacherCode.trim()
            : undefined,
        studio_name:
          role === "teacher" && teacherMode === "independent" && studioName.trim()
            ? studioName.trim()
            : undefined,
      });
      setAuth(res.data.access_token, res.data.user);
      navigate("/");
    } catch (err: unknown) {
      const axiosErr = err as { response?: { status?: number; data?: { detail?: string } } };
      const detail = axiosErr?.response?.data?.detail;
      const msg = detail
        ? detail
        : !axiosErr?.response || (axiosErr.response.status ?? 0) >= 500
        ? "Cannot reach backend API (expected on http://localhost:8001). Make sure the backend server is running."
        : "Registration failed. Please try again.";
      setError(msg);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen flex flex-col bg-bg-primary">
      {/* Topbar */}
      <header className="h-14 bg-[#FFFDF7] border-b border-border px-6 md:px-8 flex items-center justify-between shrink-0">
        <Link to="/" className="logo-serif text-lg flex items-center gap-2">
          <span className="diamond" aria-hidden="true" />
          musique<span>.</span>
        </Link>
        <Link
          to="/login"
          className="text-[13px] text-text-dim hover:text-[#3F7D52] transition-colors font-medium"
        >
          Sign in
        </Link>
      </header>

      <div className="flex-1 flex items-center justify-center p-4">
        <motion.div
          initial={{ opacity: 0, y: 16 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.5, ease: "easeOut" }}
          className="w-full max-w-[420px]"
        >
          {/* Decorative pitch line */}
          <svg
            width="100%"
            height="40"
            viewBox="0 0 380 40"
            xmlns="http://www.w3.org/2000/svg"
            className="mb-6"
            aria-hidden="true"
          >
            <polyline
              fill="none"
              stroke="#D9541E"
              strokeWidth="1.4"
              strokeDasharray="4 3"
              points="0,20 25,12 50,22 75,10 100,24 125,15 150,20 175,8 200,26 225,16 250,20 275,11 300,25 325,16 350,22 380,14"
            />
            <polyline
              fill="none"
              stroke="#3F7D52"
              strokeWidth="1.8"
              points="0,22 25,14 50,24 75,12 100,26 125,17 150,23 175,10 200,28 225,18 250,22 275,13 300,27 325,18 350,24 380,16"
            />
          </svg>

          <div className="mb-6">
            <h1 className="page-title !text-[24px]">Create your account</h1>
            <p className="page-sub">Practice solo, teach independently, or run a studio.</p>
          </div>

          {/* Account Type Selector */}
          <div className="grid grid-cols-3 gap-2 mb-4">
            {(
              [
                { id: "student", label: "Student / Solo" },
                { id: "teacher", label: "Teacher" },
                { id: "org_admin", label: "Organisation" },
              ] as { id: UserRole; label: string }[]
            ).map((opt) => (
              <button
                key={opt.id}
                type="button"
                onClick={() => {
                  setRole(opt.id);
                  setError("");
                }}
                className={`py-2 px-2 rounded-full text-[12px] border transition-colors cursor-pointer ${
                  role === opt.id
                    ? "bg-[#141414] border-[#141414] text-[#FFFDF7] font-semibold"
                    : "bg-bg-card border-border text-text-dim hover:text-[#141414]"
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>

          {error && (
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              className="mb-4 px-3.5 py-2.5 rounded-2xl text-[13px] text-[#B23A0E]"
              style={{
                background: "rgba(217, 84, 30, 0.16)",
                border: "1px solid #D9541E",
              }}
            >
              {error}
            </motion.div>
          )}

          <form onSubmit={handleSubmit} className="card !p-6 space-y-4">
            <div>
              <label className="input-label">Full Name</label>
              <input
                type="text"
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="Your name"
                required
                className="input-field"
              />
            </div>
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

            {role === "org_admin" && (
              <div>
                <label className="input-label">Organisation / Studio Name</label>
                <input
                  type="text"
                  value={organisationName}
                  onChange={(e) => setOrganisationName(e.target.value)}
                  placeholder="e.g. Harmony Conservatory"
                  required
                  className="input-field"
                />
              </div>
            )}

            {role === "student" && (
              <div>
                <label className="input-label">Teacher / Class Join Code (Optional)</label>
                <input
                  type="text"
                  value={inviteCode}
                  onChange={(e) => setInviteCode(e.target.value)}
                  placeholder="CLS-XXXXXX or teacher code"
                  className="input-field uppercase"
                />
              </div>
            )}

            {role === "teacher" && (
              <div className="space-y-3 pt-1">
                <div className="grid grid-cols-2 gap-2">
                  <button
                    type="button"
                    onClick={() => setTeacherMode("independent")}
                    className={`py-1.5 px-2 rounded-full text-[11px] border transition-colors cursor-pointer ${
                      teacherMode === "independent"
                        ? "bg-[#3F7D52] border-[#3F7D52] text-[#FFFDF7] font-semibold"
                        : "bg-bg-input border-border text-text-dim hover:text-[#141414]"
                    }`}
                  >
                    Independent Teacher
                  </button>
                  <button
                    type="button"
                    onClick={() => setTeacherMode("organisation")}
                    className={`py-1.5 px-2 rounded-full text-[11px] border transition-colors cursor-pointer ${
                      teacherMode === "organisation"
                        ? "bg-[#3F7D52] border-[#3F7D52] text-[#FFFDF7] font-semibold"
                        : "bg-bg-input border-border text-text-dim hover:text-[#141414]"
                    }`}
                  >
                    Have Org Invite Code
                  </button>
                </div>

                {teacherMode === "independent" ? (
                  <div className="space-y-3">
                    <div>
                      <label className="input-label">Studio Name (Optional)</label>
                      <input
                        type="text"
                        value={studioName}
                        onChange={(e) => setStudioName(e.target.value)}
                        placeholder="e.g. Haridhra Vocal Studio"
                        className="input-field"
                      />
                    </div>
                    <div>
                      <label className="input-label">
                        Create Your Teacher Code (Optional — auto-generated if blank)
                      </label>
                      <input
                        type="text"
                        value={teacherCode}
                        onChange={(e) => setTeacherCode(e.target.value.toUpperCase())}
                        placeholder="e.g. HARIDHRA-01"
                        className="input-field uppercase font-mono"
                      />
                      {teacherCode.trim() && (
                        <p
                          className="text-[11px] mt-1.5 font-medium"
                          style={{
                            color: codeStatus.checking
                              ? "#6E6A60"
                              : codeStatus.available === false
                              ? "#B23A0E"
                              : "#3F7D52",
                          }}
                        >
                          {codeStatus.checking
                            ? "Checking code availability…"
                            : codeStatus.message}
                        </p>
                      )}
                    </div>
                  </div>
                ) : (
                  <div>
                    <label className="input-label">Teacher Invite Code (from Org Admin — Optional)</label>
                    <input
                      type="text"
                      value={inviteCode}
                      onChange={(e) => setInviteCode(e.target.value)}
                      placeholder="INV-XXXXXX"
                      className="input-field uppercase font-mono"
                    />
                  </div>
                )}
              </div>
            )}

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="input-label">Password</label>
                <input
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="6+ characters"
                  required
                  className="input-field"
                />
              </div>
              <div>
                <label className="input-label">Confirm</label>
                <input
                  type="password"
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  placeholder="Repeat it"
                  required
                  className="input-field"
                />
              </div>
            </div>
            <button
              type="submit"
              disabled={loading || (role === "teacher" && teacherMode === "independent" && codeStatus.available === false)}
              className="btn-primary w-full !py-2.5"
            >
              {loading ? "Creating account…" : "Create account"}
            </button>
          </form>

          <p className="text-center text-[13px] text-text-dim mt-6">
            Already have an account?{" "}
            <Link to="/login" className="text-accent hover:text-accent-hover transition-colors">
              Sign in
            </Link>
          </p>
        </motion.div>
      </div>
    </div>
  );
}
