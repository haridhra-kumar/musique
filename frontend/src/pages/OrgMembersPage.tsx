import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { motion } from "framer-motion";
import { classesApi, orgApi } from "../lib/api";
import StatusBadge from "../components/StatusBadge";
import type { Invitation, OrgMember, PracticeClass } from "../types/education";

interface OrgMembersPageProps {
  mode: "teachers" | "students";
}

export default function OrgMembersPage({ mode }: OrgMembersPageProps) {
  const roleFilter = mode === "teachers" ? "teacher" : "student";
  const queryClient = useQueryClient();

  const [email, setEmail] = useState("");
  const [classId, setClassId] = useState("");
  const [inviteMsg, setInviteMsg] = useState("");
  const [error, setError] = useState("");

  const { data: members = [], isLoading } = useQuery<OrgMember[]>({
    queryKey: ["org-members", roleFilter],
    queryFn: async () => (await orgApi.members(roleFilter)).data,
  });

  const { data: invitations = [] } = useQuery<Invitation[]>({
    queryKey: ["org-invitations"],
    queryFn: async () => (await orgApi.invitations()).data,
  });

  const { data: classes = [] } = useQuery<PracticeClass[]>({
    queryKey: ["classes"],
    queryFn: async () => (await classesApi.list()).data,
  });

  const inviteMutation = useMutation({
    mutationFn: () =>
      orgApi.createInvitation({
        email: email.trim() || undefined,
        role: roleFilter,
        class_id: classId || undefined,
      }),
    onSuccess: (res) => {
      setEmail("");
      setError("");
      setInviteMsg(`Invitation created! Share code: ${res.data.code}`);
      queryClient.invalidateQueries({ queryKey: ["org-invitations"] });
    },
    onError: (err: unknown) => {
      const msg = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail || "Failed to create invitation";
      setError(msg);
    },
  });

  const revokeMutation = useMutation({
    mutationFn: (id: string) => orgApi.revokeInvitation(id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["org-invitations"] }),
  });

  const removeMutation = useMutation({
    mutationFn: (userId: string) => orgApi.updateMember(userId, { status: "removed" }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["org-members", roleFilter] }),
  });

  const relevantInvites = invitations.filter((i) => i.role === roleFilter);

  return (
    <motion.div initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.35 }}>
      <div className="mb-7">
        <h1 className="page-title capitalize">{mode}</h1>
        <p className="page-sub">
          {mode === "teachers"
            ? "Invite vocal and instrumental coaches and manage their studio access."
            : "Manage enrolled students and generate class invitations."}
        </p>
      </div>

      {/* Invite box */}
      <div className="card mb-6">
        <p className="card-title">Invite {roleFilter}</p>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            inviteMutation.mutate();
          }}
          className="grid sm:grid-cols-[1fr_200px_auto] gap-3 items-end"
        >
          <div>
            <label className="input-label">Email (optional — leave blank for open code)</label>
            <input
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder={`${roleFilter}@studio.com`}
              className="input-field"
            />
          </div>
          <div>
            <label className="input-label">Pre-assign Class (optional)</label>
            <select value={classId} onChange={(e) => setClassId(e.target.value)} className="input-field">
              <option value="">No specific class</option>
              {classes.map((c) => (
                <option key={c.id} value={c.id}>{c.name}</option>
              ))}
            </select>
          </div>
          <button type="submit" disabled={inviteMutation.isPending} className="btn-primary whitespace-nowrap">
            {inviteMutation.isPending ? "Creating…" : "Create invite"}
          </button>
        </form>
        {inviteMsg && <p className="text-[12px] text-accent mt-3 font-mono">{inviteMsg}</p>}
        {error && <p className="text-[12px] text-error mt-3">{error}</p>}
      </div>

      {/* Active members */}
      <div className="card mb-6">
        <div className="flex items-center justify-between mb-4">
          <p className="card-title !mb-0">Active {mode}</p>
          <span className="text-[11px] text-text-faint">{members.length} total</span>
        </div>
        {isLoading ? (
          <div className="h-24 animate-pulse bg-[#F3EDE1] rounded-2xl" />
        ) : members.length === 0 ? (
          <p className="text-[13px] text-text-dim py-6 text-center">No active {mode} yet.</p>
        ) : (
          <div>
            {members.map((m) => (
              <div key={m.user_id} className="history-item">
                <div className="min-w-0">
                  <p className="h-title truncate">{m.name}</p>
                  <p className="h-meta">
                    {m.email} · {m.class_count} {m.class_count === 1 ? "class" : "classes"}
                  </p>
                </div>
                <span className="h-badge capitalize">{m.role.replace("_", " ")}</span>
                <button
                  onClick={() => removeMutation.mutate(m.user_id)}
                  className="text-[11px] text-text-faint hover:text-error transition-colors cursor-pointer"
                >
                  Remove
                </button>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Invitations */}
      <div className="card">
        <p className="card-title">Invitations</p>
        {relevantInvites.length === 0 ? (
          <p className="text-[13px] text-text-dim py-4 text-center">No invitations sent yet.</p>
        ) : (
          <div>
            {relevantInvites.map((inv) => (
              <div key={inv.id} className="history-item">
                <div className="min-w-0">
                  <p className="h-title font-mono">{inv.code}</p>
                  <p className="h-meta">
                    {inv.email || "Open invite"} {inv.class_name ? `· Class: ${inv.class_name}` : ""}
                  </p>
                </div>
                <StatusBadge status={inv.status === "accepted" ? "completed" : inv.status === "revoked" ? "archived" : "published"} />
                {inv.status === "pending" && (
                  <button
                    onClick={() => revokeMutation.mutate(inv.id)}
                    className="text-[11px] text-text-faint hover:text-error transition-colors cursor-pointer"
                  >
                    Revoke
                  </button>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </motion.div>
  );
}
