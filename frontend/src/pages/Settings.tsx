import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { motion } from "framer-motion";
import { useAuthStore } from "../stores/auth";
import { authApi, creditsApi } from "../lib/api";
import { useEffect, useState } from "react";
import StatusBadge from "../components/StatusBadge";

interface CreditPack {
  id: string;
  name: string;
  credits: number;
  price_inr: number;
}

const fadeIn = { hidden: { opacity: 0, y: 12 }, show: { opacity: 1, y: 0, transition: { duration: 0.35 } } };
const stagger = { hidden: { opacity: 0 }, show: { opacity: 1, transition: { staggerChildren: 0.06 } } };

export default function Settings() {
  const { user, setUser, setAuth } = useAuthStore();
  const queryClient = useQueryClient();

  const [sendingVerify, setSendingVerify] = useState(false);
  const [verifyMsg, setVerifyMsg] = useState("");
  const [verifyErr, setVerifyErr] = useState("");

  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [pwdLoading, setPwdLoading] = useState(false);
  const [pwdSuccess, setPwdSuccess] = useState("");
  const [pwdError, setPwdError] = useState("");

  useEffect(() => {
    authApi.me().then((res) => setUser(res.data)).catch(() => {});
  }, [setUser]);

  const handleResendVerification = async () => {
    setVerifyErr("");
    setVerifyMsg("");
    setSendingVerify(true);
    try {
      await authApi.resendVerification();
      setVerifyMsg("Verification link sent — check your inbox.");
    } catch (err: unknown) {
      const axiosErr = err as { response?: { data?: { detail?: string } } };
      setVerifyErr(
        axiosErr?.response?.data?.detail || "Could not send verification email right now."
      );
    } finally {
      setSendingVerify(false);
    }
  };

  const handleChangePassword = async (e: React.FormEvent) => {
    e.preventDefault();
    setPwdError("");
    setPwdSuccess("");
    if (newPassword.length < 6) {
      setPwdError("New password must be at least 6 characters");
      return;
    }
    if (newPassword !== confirmPassword) {
      setPwdError("New passwords do not match");
      return;
    }
    setPwdLoading(true);
    try {
      const res = await authApi.changePassword({
        current_password: currentPassword,
        new_password: newPassword,
      });
      setAuth(res.data.access_token, res.data.user);
      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");
      setPwdSuccess("Password updated. Other sessions have been signed out.");
    } catch (err: unknown) {
      const axiosErr = err as { response?: { data?: { detail?: string } } };
      setPwdError(
        axiosErr?.response?.data?.detail || "Could not update password. Please try again."
      );
    } finally {
      setPwdLoading(false);
    }
  };

  const { data: packs = [], isLoading: packsLoading } = useQuery<CreditPack[]>({
    queryKey: ["credit-packs"],
    queryFn: async () => (await creditsApi.packs()).data,
  });

  const purchaseMutation = useMutation({
    mutationFn: (packId: string) => creditsApi.purchase(packId),
    onSuccess: (res) => {
      if (user) setUser({ ...user, credits: res.data.new_balance });
      queryClient.invalidateQueries({ queryKey: ["credit-packs"] });
    },
  });

  return (
    <motion.div variants={stagger} initial="hidden" animate="show" className="max-w-2xl">
      <motion.div variants={fadeIn} className="mb-7">
        <h1 className="page-title">Settings</h1>
        <p className="page-sub">Manage your account, credits and preferences.</p>
      </motion.div>

      {/* Profile */}
      <motion.div variants={fadeIn} className="card mb-4">
        <p className="card-title">Profile</p>
        <div className="flex items-start gap-4">
          <div className="avatar-pill !w-12 !h-12 !text-[16px] shrink-0">
            {user?.name?.charAt(0).toUpperCase() || "U"}
          </div>
          <div className="flex-1 space-y-3.5">
            <div>
              <label className="input-label">Name</label>
              <input type="text" value={user?.name || ""} readOnly className="input-field cursor-default opacity-70" />
            </div>
            <div>
              <div className="flex items-center justify-between gap-2 mb-1.5">
                <label className="input-label !mb-0">Email</label>
                {typeof user?.is_email_verified === "boolean" && (
                  <StatusBadge status={user.is_email_verified ? "verified" : "unverified"} />
                )}
              </div>
              <input type="email" value={user?.email || ""} readOnly className="input-field cursor-default opacity-70" />
              {user?.is_email_verified === false && (
                <div className="mt-2 flex flex-wrap items-center gap-3">
                  <button
                    type="button"
                    onClick={handleResendVerification}
                    disabled={sendingVerify}
                    className="btn-secondary !px-3.5 !py-1 !text-[12px]"
                  >
                    {sendingVerify ? "Sending…" : "Resend verification email"}
                  </button>
                  {verifyMsg && (
                    <span className="text-[12px] text-[#3F7D52] font-medium">{verifyMsg} ✓</span>
                  )}
                  {verifyErr && (
                    <span className="text-[12px] text-[#B23A0E] font-medium">{verifyErr}</span>
                  )}
                </div>
              )}
            </div>
          </div>
        </div>
        <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 mt-5">
          <div className="metric !p-3.5">
            <p className="metric-label">Credits</p>
            <p className="metric-val gold !text-[22px]">{user?.credits ?? 0}</p>
          </div>
          <div className="metric !p-3.5">
            <p className="metric-label">Plan</p>
            <p className="metric-val !text-[22px] capitalize">{user?.plan_type ?? "Free"}</p>
          </div>
          <div className="metric !p-3.5 col-span-2 sm:col-span-1">
            <p className="metric-label">Role</p>
            <p className="metric-val !text-[18px] capitalize">{(user?.role || "student").replace("_", " ")}</p>
            {user?.organisation_name && (
              <p className="metric-delta neutral truncate">{user.organisation_name}</p>
            )}
          </div>
        </div>
      </motion.div>

      {/* Credit Packs */}
      <motion.div variants={fadeIn} className="card mb-4">
        <p className="card-title !mb-1">Buy credits</p>
        <p className="text-[11px] text-text-faint mb-5">Each analysis uses 1 credit.</p>

        {packsLoading ? (
          <div className="grid sm:grid-cols-2 gap-3">
            {[1, 2, 3, 4].map((i) => <div key={i} className="rounded-2xl h-24 animate-pulse bg-[#F3EDE1]" />)}
          </div>
        ) : packs.length === 0 ? (
          <p className="text-[13px] text-text-dim text-center py-6">No packs available</p>
        ) : (
          <div className="grid sm:grid-cols-2 gap-3">
            {packs.map((pack) => (
              <div key={pack.id}
                className="rounded-2xl p-4 border border-border-soft bg-[#FBF8F1] transition-colors hover:border-ink group">
                <div className="flex items-start justify-between mb-3">
                  <div>
                    <p className="text-[13px] text-text-secondary group-hover:text-accent transition-colors">{pack.name}</p>
                    <p className="text-[11px] text-text-faint">{pack.credits} analyses</p>
                  </div>
                  <span className="text-[15px] text-accent font-medium">₹{pack.price_inr}</span>
                </div>
                <div className="flex items-end justify-between">
                  <p className="text-[10px] text-text-faint">₹{(pack.price_inr / pack.credits).toFixed(1)} per analysis</p>
                  <button
                    onClick={() => purchaseMutation.mutate(pack.id)}
                    disabled={purchaseMutation.isPending}
                    className="btn-primary !px-3.5 !py-1.5 !text-[12px]"
                  >
                    {purchaseMutation.isPending ? "…" : "Buy"}
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}

        {purchaseMutation.isSuccess && (
          <motion.p initial={{ opacity: 0 }} animate={{ opacity: 1 }}
            className="mt-4 text-[12px] text-center text-accent">
            Credits purchased — new balance: {user?.credits ?? 0}
          </motion.p>
        )}
      </motion.div>

      {/* Security */}
      <motion.div variants={fadeIn} className="card mb-4">
        <p className="card-title !mb-1">Security</p>
        <p className="text-[11px] text-text-faint mb-5">
          Changing your password keeps this session signed in and signs out other devices.
        </p>

        {pwdError && (
          <div
            className="mb-4 px-3.5 py-2.5 rounded-2xl text-[13px] text-[#B23A0E]"
            style={{
              background: "rgba(217, 84, 30, 0.16)",
              border: "1px solid #D9541E",
            }}
          >
            {pwdError}
          </div>
        )}

        {pwdSuccess && (
          <div
            className="mb-4 px-3.5 py-2.5 rounded-2xl text-[13px] text-[#285737]"
            style={{
              background: "rgba(63, 125, 82, 0.14)",
              border: "1px solid #3F7D52",
            }}
          >
            ✓ {pwdSuccess}
          </div>
        )}

        <form onSubmit={handleChangePassword} className="space-y-3.5">
          <div>
            <label className="input-label">Current Password</label>
            <input
              type="password"
              value={currentPassword}
              onChange={(e) => setCurrentPassword(e.target.value)}
              placeholder="Enter current password"
              required
              className="input-field"
            />
          </div>
          <div className="grid sm:grid-cols-2 gap-3">
            <div>
              <label className="input-label">New Password</label>
              <input
                type="password"
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                placeholder="At least 6 characters"
                required
                className="input-field"
              />
            </div>
            <div>
              <label className="input-label">Confirm New Password</label>
              <input
                type="password"
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                placeholder="Repeat new password"
                required
                className="input-field"
              />
            </div>
          </div>
          <div className="pt-1">
            <button type="submit" disabled={pwdLoading} className="btn-primary !py-2">
              {pwdLoading ? "Updating…" : "Change password"}
            </button>
          </div>
        </form>
      </motion.div>

      {/* Preferences */}
      <motion.div variants={fadeIn} className="card">
        <p className="card-title">Preferences</p>
        <div className="space-y-4">
          <div className="flex items-center justify-between gap-4">
            <div>
              <p className="text-[13px] text-text-secondary">Default feedback level</p>
              <p className="text-[11px] text-text-faint">Beginner or musician-level detail</p>
            </div>
            <select className="input-field !w-auto" defaultValue="beginner">
              <option value="beginner">Beginner</option>
              <option value="musician">Musician</option>
            </select>
          </div>
          <div className="border-t border-border-soft pt-4 flex items-center justify-between gap-4">
            <div>
              <p className="text-[13px] text-text-secondary">Analysis quality</p>
              <p className="text-[11px] text-text-faint">Higher quality takes longer to process</p>
            </div>
            <select className="input-field !w-auto" defaultValue="standard">
              <option value="fast">Fast</option>
              <option value="standard">Standard</option>
              <option value="high">High</option>
            </select>
          </div>
        </div>
      </motion.div>
    </motion.div>
  );
}
