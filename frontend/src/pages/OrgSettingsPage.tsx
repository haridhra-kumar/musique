import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { motion } from "framer-motion";
import { authApi, orgApi } from "../lib/api";
import { useAuthStore } from "../stores/auth";
import type { Organisation } from "../types/education";

export default function OrgSettingsPage() {
  const { setUser } = useAuthStore();
  const queryClient = useQueryClient();

  const { data: org, isLoading } = useQuery<Organisation | null>({
    queryKey: ["org-current"],
    queryFn: async () => (await orgApi.current()).data,
  });

  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [savedMsg, setSavedMsg] = useState("");

  useEffect(() => {
    if (org) {
      setName(org.name);
      setDescription(org.description || "");
    }
  }, [org]);

  const updateMutation = useMutation({
    mutationFn: () => orgApi.update({ name: name.trim(), description }),
    onSuccess: async () => {
      setSavedMsg("Organisation settings saved.");
      queryClient.invalidateQueries({ queryKey: ["org-current"] });
      const meRes = await authApi.me();
      setUser(meRes.data);
    },
  });

  const regenMutation = useMutation({
    mutationFn: () => orgApi.regenerateCode(),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["org-current"] }),
  });

  if (isLoading) {
    return <div className="card h-48 animate-pulse" />;
  }

  return (
    <motion.div initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.35 }} className="max-w-2xl">
      <div className="flex items-end justify-between gap-4 mb-7">
        <div>
          <h1 className="page-title">Organisation Settings</h1>
          <p className="page-sub">Configure your music studio or academy profile and join codes.</p>
        </div>
        <Link to="/profile">
          <button className="btn-secondary">Personal profile</button>
        </Link>
      </div>

      {org && (
        <div className="space-y-5">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              setSavedMsg("");
              updateMutation.mutate();
            }}
            className="card space-y-4"
          >
            <p className="card-title">Organisation Details</p>
            <div>
              <label className="input-label">Organisation Name</label>
              <input
                type="text"
                value={name}
                onChange={(e) => setName(e.target.value)}
                required
                className="input-field"
              />
            </div>
            <div>
              <label className="input-label">Description</label>
              <textarea
                rows={3}
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                placeholder="Vocal academy, guitar studio, or conservatory description..."
                className="input-field"
              />
            </div>
            {savedMsg && <p className="text-[12px] text-accent">{savedMsg}</p>}
            <button type="submit" disabled={updateMutation.isPending} className="btn-primary">
              {updateMutation.isPending ? "Saving…" : "Save changes"}
            </button>
          </form>

          <div className="card flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div>
              <p className="card-title !mb-1">Organisation Join Code</p>
              <p className="text-[12px] text-text-dim">Students can use this code to join your organisation.</p>
            </div>
            <div className="flex items-center gap-3 flex-wrap">
              <span className="font-mono text-[15px] font-semibold text-accent px-4 py-1.5 rounded-full bg-[#F3EDE1] border border-border-soft">
                {org.join_code}
              </span>
              <button
                type="button"
                onClick={() => regenMutation.mutate()}
                disabled={regenMutation.isPending}
                className="btn-secondary"
              >
                Regenerate
              </button>
            </div>
          </div>
        </div>
      )}
    </motion.div>
  );
}
