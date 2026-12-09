import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "@/lib/router-compat";
import { motion } from "framer-motion";
import { authApi, classesApi, orgApi } from "../lib/api";
import { useAuthStore } from "../stores/auth";
import ConfirmButton from "../components/ConfirmButton";
import CopyCodePill from "../components/CopyCodePill";
import type { PracticeClass } from "../types/education";

export default function ClassesPage() {
  const { user, setUser } = useAuthStore();
  const isStaff = user?.role === "teacher" || user?.role === "org_admin";
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const [showCreate, setShowCreate] = useState(false);
  const [name, setName] = useState("");
  const [instrumentFocus, setInstrumentFocus] = useState("Vocals");
  const [description, setDescription] = useState("");
  const [joinCode, setJoinCode] = useState("");
  const [feedbackMsg, setFeedbackMsg] = useState("");
  const [error, setError] = useState("");

  const { data: classes = [], isLoading } = useQuery<PracticeClass[]>({
    queryKey: ["classes"],
    queryFn: async () => (await classesApi.list()).data,
  });

  const createMutation = useMutation({
    mutationFn: () =>
      classesApi.create({
        name: name.trim(),
        instrument_focus: instrumentFocus.trim() || undefined,
        description: description.trim() || undefined,
      }),
    onSuccess: (res) => {
      setName("");
      setDescription("");
      setShowCreate(false);
      setError("");
      setFeedbackMsg(`Class "${res.data.name}" created. Share join code ${res.data.join_code} with your students.`);
      queryClient.invalidateQueries({ queryKey: ["classes"] });
      queryClient.invalidateQueries({ queryKey: ["teacher-dashboard"] });
    },
    onError: (err: unknown) => {
      setError((err as { response?: { data?: { detail?: string } } })?.response?.data?.detail || "Could not create class");
    },
  });

  const joinMutation = useMutation({
    mutationFn: (code: string) => orgApi.join(code),
    onSuccess: async (res) => {
      setJoinCode("");
      setError("");
      setFeedbackMsg(
        res.data.class_name
          ? `Joined ${res.data.class_name} (${res.data.organisation_name}).`
          : `Joined ${res.data.organisation_name}.`
      );
      const me = await authApi.me();
      setUser(me.data);
      queryClient.invalidateQueries({ queryKey: ["classes"] });
      queryClient.invalidateQueries({ queryKey: ["student-dashboard"] });
      queryClient.invalidateQueries({ queryKey: ["assignments"] });
    },
    onError: (err: unknown) => {
      setError((err as { response?: { data?: { detail?: string } } })?.response?.data?.detail || "Invalid join code");
    },
  });

  const leaveOrgMutation = useMutation({
    mutationFn: () => orgApi.leave(),
    onSuccess: async () => {
      const me = await authApi.me();
      setUser(me.data);
      setFeedbackMsg("Left music studio. All of your personal recordings and assessment history remain intact.");
      queryClient.invalidateQueries({ queryKey: ["classes"] });
      queryClient.invalidateQueries({ queryKey: ["student-dashboard"] });
      queryClient.invalidateQueries({ queryKey: ["assignments"] });
    },
  });

  return (
    <motion.div initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.35 }}>
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4 mb-7">
        <div>
          <h1 className="page-title">Classes</h1>
          <p className="page-sub">
            {isStaff
              ? "Organise student batches, share class join codes, and follow each learner's progress."
              : "Your music classes, practice groups, and studio connections."}
          </p>
        </div>
        {isStaff && user?.organisation_id && (
          <button type="button" onClick={() => setShowCreate((v) => !v)} className="btn-primary">
            {showCreate ? "Cancel" : "+ New class"}
          </button>
        )}
      </div>

      {feedbackMsg && (
        <div className="mb-4 px-3.5 py-2.5 rounded-md border border-border bg-accent-bg text-[12px] text-accent">
          {feedbackMsg}
        </div>
      )}
      {error && (
        <div className="mb-4 px-3.5 py-2.5 rounded-md border border-[#D9541E] bg-[#D9541E]/15 text-[12px] text-error">
          {error}
        </div>
      )}

      {/* Teacher / Org Admin Create Class Form */}
      {isStaff && showCreate && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            createMutation.mutate();
          }}
          className="card mb-6 space-y-4"
        >
          <p className="card-title">Create a Music Class</p>
          <div className="grid sm:grid-cols-2 gap-4">
            <div>
              <label htmlFor="class-name-input" className="input-label">Class Name</label>
              <input
                id="class-name-input"
                type="text"
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="e.g. Evening Vocal Technique"
                required
                className="input-field"
              />
            </div>
            <div>
              <label htmlFor="class-focus-input" className="input-label">Musical Focus</label>
              <input
                id="class-focus-input"
                type="text"
                value={instrumentFocus}
                onChange={(e) => setInstrumentFocus(e.target.value)}
                placeholder="Vocals, Hindustani, Acoustic Guitar..."
                className="input-field"
              />
            </div>
          </div>
          <div>
            <label htmlFor="class-desc-input" className="input-label">Description (Optional)</label>
            <textarea
              id="class-desc-input"
              rows={2}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Skill level, weekly schedule, or practice goals for this group"
              className="input-field"
            />
          </div>
          <button type="submit" disabled={createMutation.isPending || !name.trim()} className="btn-primary">
            {createMutation.isPending ? "Creating…" : "Create class & generate join code"}
          </button>
        </form>
      )}

      {/* Student Join Music Class Box */}
      {!isStaff && (
        <div className="card mb-6 flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div>
            <p className="card-title !mb-1">Join a Music Class</p>
            <p className="text-[12px] text-text-dim">
              Enter the class code (e.g. <span className="font-mono text-text-secondary">CLS-XXXXXX</span>) or invitation code given by your teacher.
            </p>
          </div>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (joinCode.trim()) joinMutation.mutate(joinCode.trim());
            }}
            className="flex items-center gap-2 shrink-0"
          >
            <input
              type="text"
              aria-label="Class or invitation code"
              value={joinCode}
              onChange={(e) => setJoinCode(e.target.value)}
              placeholder="CLS-XXXXXX or INV-XXXXXX"
              className="input-field !w-52 uppercase font-mono"
            />
            <button type="submit" disabled={joinMutation.isPending || !joinCode.trim()} className="btn-primary whitespace-nowrap">
              {joinMutation.isPending ? "Joining…" : "Join"}
            </button>
          </form>
        </div>
      )}

      {isLoading ? (
        <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {[1, 2, 3].map((i) => <div key={i} className="card h-36 animate-pulse" />)}
        </div>
      ) : classes.length === 0 ? (
        <div className="card !p-10 text-center">
          <p className="text-[14px] text-text-primary mb-1">
            {isStaff ? "No classes yet" : "No classes joined yet"}
          </p>
          <p className="text-[13px] text-text-dim mb-4 max-w-md mx-auto">
            {isStaff
              ? "Create your first class to organise students and get a shareable join code."
              : "Use a join code from your teacher above, or practise solo anytime from My Recordings."}
          </p>
          {isStaff && user?.organisation_id && !showCreate && (
            <button type="button" onClick={() => setShowCreate(true)} className="btn-primary">
              + Create first class
            </button>
          )}
        </div>
      ) : (
        <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-4 mb-6">
          {classes.map((cls) => (
            <div
              key={cls.id}
              role="button"
              tabIndex={0}
              onClick={() => navigate(`/classes/${cls.id}`)}
              onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); navigate(`/classes/${cls.id}`); } }}
              className="card hover:border-accent transition-colors cursor-pointer flex flex-col justify-between gap-4"
            >
              <div>
                <div className="flex items-start justify-between gap-2 mb-2">
                  <h2 className="text-[15px] font-medium text-text-primary">{cls.name}</h2>
                  {cls.instrument_focus && <span className="h-badge">{cls.instrument_focus}</span>}
                </div>
                {cls.description && (
                  <p className="text-[12px] text-text-dim line-clamp-2 mb-2">{cls.description}</p>
                )}
                <p className="text-[12px] text-text-soft">
                  {cls.student_count} {cls.student_count === 1 ? "student" : "students"} · {cls.assignment_count} practice {cls.assignment_count === 1 ? "assignment" : "assignments"}
                </p>
              </div>
              <div className="pt-3 border-t border-border-soft flex items-center justify-between gap-2">
                {isStaff ? (
                  <CopyCodePill code={cls.join_code} size="sm" />
                ) : (
                  <span className="text-[11px] text-text-faint">Enrolled</span>
                )}
                <span className="text-[11px] text-accent">Open class →</span>
              </div>
            </div>
          ))}
        </div>
      )}

      {!isStaff && user?.organisation_id && (
        <div className="card flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div>
            <p className="text-[13px] text-text-primary font-medium">
              Studio membership: <span className="text-accent">{user.organisation_name}</span>
            </p>
            <p className="text-[12px] text-text-dim mt-1">
              <strong>Leaving a class</strong> removes you from one specific group. <strong>Leaving the organisation</strong> disconnects you from all classes in {user.organisation_name}. Either way, all of your personal Musique recordings and assessment history remain yours.
            </p>
          </div>
          <ConfirmButton
            label="Leave organisation"
            confirmLabel="Confirm leave"
            disabled={leaveOrgMutation.isPending}
            onConfirm={() => leaveOrgMutation.mutate()}
            className="btn-secondary hover:!text-error hover:!border-error shrink-0"
          />
        </div>
      )}
    </motion.div>
  );
}
