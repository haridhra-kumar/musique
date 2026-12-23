import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { motion } from "framer-motion";
import { assignmentsApi, classesApi } from "../lib/api";
import KeyModeSelector, { formatKeyModeLabel } from "../components/KeyModeSelector";
import SecureAudioPlayer from "../components/SecureAudioPlayer";
import { extractAudioFromVideo, isVideoFile } from "../lib/videoToAudio";
import type { KeyMode } from "../types/analysis";
import type {
  AssignmentDetail,
  PracticeClass,
  PracticeClassDetail,
  ReferenceTrack,
} from "../types/education";

export default function CreateAssignmentPage() {
  const { assignmentId } = useParams<{ assignmentId?: string }>();
  const isEdit = Boolean(assignmentId);
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const [title, setTitle] = useState("");
  const [instructions, setInstructions] = useState("");
  const [classId, setClassId] = useState(searchParams.get("classId") || "");
  const [targetMode, setTargetMode] = useState<"class" | "selected_students">("class");
  const [selectedStudentIds, setSelectedStudentIds] = useState<string[]>([]);
  const [dueDate, setDueDate] = useState("");
  const [allowResubmission, setAllowResubmission] = useState(true);
  const [keyMode, setKeyMode] = useState<KeyMode>("allow_octave");

  const [referenceTrackId, setReferenceTrackId] = useState("");
  const [refFile, setRefFile] = useState<File | null>(null);
  const [refLocalPreviewUrl, setRefLocalPreviewUrl] = useState<string | null>(null);
  const [refTitle, setRefTitle] = useState("");
  const [error, setError] = useState("");
  const [confirmNoRef, setConfirmNoRef] = useState(false);

  const { data: existing } = useQuery<AssignmentDetail>({
    queryKey: ["assignment-detail", assignmentId],
    queryFn: async () => (await assignmentsApi.detail(assignmentId!)).data,
    enabled: isEdit,
  });

  const { data: classes = [] } = useQuery<PracticeClass[]>({
    queryKey: ["classes"],
    queryFn: async () => (await classesApi.list()).data,
  });

  const { data: classDetail } = useQuery<PracticeClassDetail>({
    queryKey: ["class-detail", classId],
    queryFn: async () => (await classesApi.detail(classId)).data,
    enabled: !!classId,
  });

  const { data: refTracks = [] } = useQuery<ReferenceTrack[]>({
    queryKey: ["reference-tracks"],
    queryFn: async () => (await assignmentsApi.referenceTracks()).data,
  });

  useEffect(() => {
    if (!classId && classes.length > 0 && !isEdit) {
      setClassId(classes[0].id);
    }
  }, [classes, classId, isEdit]);

  useEffect(() => {
    if (existing) {
      setTitle(existing.title);
      setInstructions(existing.instructions || "");
      setClassId(existing.class_id || "");
      setTargetMode(existing.target_mode);
      setSelectedStudentIds(existing.target_student_ids || []);
      setReferenceTrackId(existing.reference_track_id || "");
      setAllowResubmission(existing.allow_resubmission);
      if (existing.key_mode) {
        setKeyMode(existing.key_mode);
      }
      if (existing.due_date) {
        const d = new Date(existing.due_date);
        const local = new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
        setDueDate(local);
      }
    }
  }, [existing]);

  useEffect(() => {
    return () => {
      if (refLocalPreviewUrl) URL.revokeObjectURL(refLocalPreviewUrl);
    };
  }, [refLocalPreviewUrl]);

  const handleSelectRefFile = (f: File | null) => {
    if (refLocalPreviewUrl) URL.revokeObjectURL(refLocalPreviewUrl);
    setRefFile(f);
    setConfirmNoRef(false);
    if (f) {
      setRefLocalPreviewUrl(URL.createObjectURL(f));
      if (!refTitle) setRefTitle(f.name.replace(/\.[^.]+$/, ""));
      setReferenceTrackId("");
    } else {
      setRefLocalPreviewUrl(null);
    }
  };

  const saveMutation = useMutation({
    mutationFn: async (publishStatus: "draft" | "published") => {
      let trackIdToUse = referenceTrackId || undefined;
      if (refFile) {
        let uploadRefFile = refFile;
        if (isVideoFile(refFile)) {
          try {
            uploadRefFile = await extractAudioFromVideo(refFile);
          } catch {
            uploadRefFile = refFile;
          }
        }
        const trackRes = await assignmentsApi.uploadReferenceTrack(
          uploadRefFile,
          refTitle.trim() || title.trim() || refFile.name
        );
        trackIdToUse = trackRes.data.id;
      }

      const payload = {
        title: title.trim(),
        instructions: instructions.trim() || undefined,
        class_id: classId || undefined,
        reference_track_id: trackIdToUse,
        due_date: dueDate ? new Date(dueDate).toISOString() : null,
        target_mode: targetMode,
        target_student_ids: targetMode === "selected_students" ? selectedStudentIds : [],
        status: publishStatus,
        allow_resubmission: allowResubmission,
        key_mode: keyMode,
      };

      if (isEdit && assignmentId) {
        return assignmentsApi.update(assignmentId, payload);
      }
      return assignmentsApi.create(payload);
    },
    onSuccess: (res) => {
      queryClient.invalidateQueries({ queryKey: ["assignments"] });
      queryClient.invalidateQueries({ queryKey: ["reference-tracks"] });
      queryClient.invalidateQueries({ queryKey: ["teacher-dashboard"] });
      navigate(`/assignments/${res.data.id}`);
    },
    onError: (err: unknown) => {
      setError((err as { response?: { data?: { detail?: string } } })?.response?.data?.detail || "Could not save assignment");
    },
  });

  const validateAndSubmit = (publishStatus: "draft" | "published") => {
    setError("");
    if (!title.trim()) {
      setError("Please enter an assignment title before saving.");
      return;
    }
    if (targetMode === "class" && !classId) {
      setError("Please select a class (or create a class first on the Classes page).");
      return;
    }
    if (targetMode === "selected_students" && selectedStudentIds.length === 0) {
      setError("Please select at least one student to assign this piece to.");
      return;
    }
    if (publishStatus === "published" && !refFile && !referenceTrackId && !confirmNoRef) {
      setConfirmNoRef(true);
      return;
    }
    saveMutation.mutate(publishStatus);
  };

  const toggleStudent = (sid: string) => {
    setSelectedStudentIds((prev) =>
      prev.includes(sid) ? prev.filter((id) => id !== sid) : [...prev, sid]
    );
  };

  const selectedTrackObj = refTracks.find((t) => t.id === referenceTrackId);
  const selectedClassObj = classes.find((c) => c.id === classId);
  const hasReference = Boolean(refFile || referenceTrackId);

  return (
    <motion.div initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.35 }} className="max-w-2xl">
      <Link to="/assignments" className="text-[11px] text-text-muted hover:text-accent uppercase tracking-wider inline-block mb-3">
        ← Back to practice assignments
      </Link>

      <div className="mb-7">
        <h1 className="page-title">{isEdit ? "Edit Practice Assignment" : "New Practice Assignment"}</h1>
        <p className="page-sub">
          Guide your students through a piece by adding instructions, a teacher reference recording, and who should practise it.
        </p>
      </div>

      {classes.length === 0 && (
        <div className="card mb-5 border-accent/30 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <p className="text-[13px] text-text-secondary">
            You need at least one class before publishing an assignment to students.
          </p>
          <Link to="/classes">
            <button type="button" className="btn-primary whitespace-nowrap">Create a class first</button>
          </Link>
        </div>
      )}

      {error && (
        <div className="mb-4 px-4 py-3 rounded-2xl border border-[#D9541E] bg-[#D9541E]/15 text-[12px] text-error">
          {error}
        </div>
      )}

      <div className="space-y-5">
        {/* Step 1 & 2: Title & Instructions */}
        <div className="card space-y-4">
          <div className="flex items-center gap-2">
            <span className="h-badge !text-accent">Steps 1–2</span>
            <p className="card-title !mb-0">Title &amp; Practice Instructions</p>
          </div>
          <div>
            <label htmlFor="assign-title" className="input-label">Assignment Title *</label>
            <input
              id="assign-title"
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="e.g. Week 2 — Breath Control on A Minor Scale"
              required
              className="input-field"
            />
          </div>
          <div>
            <label htmlFor="assign-instructions" className="input-label">Instructions for Students</label>
            <textarea
              id="assign-instructions"
              rows={4}
              value={instructions}
              onChange={(e) => setInstructions(e.target.value)}
              placeholder="Share what to focus on — e.g. steady breath support, keeping tempo at 90 BPM, or clean vowel transitions..."
              className="input-field"
            />
          </div>
        </div>

        {/* Step 3: Reference Recording */}
        <div className="card space-y-4">
          <div className="flex items-center gap-2">
            <span className="h-badge !text-accent">Step 3</span>
            <p className="card-title !mb-0">Teacher Reference Recording</p>
          </div>
          <p className="text-[12px] text-text-dim -mt-2">
            Upload your demonstration recording. Musique uses this track to automatically compare your students&apos; pitch, rhythm, and tempo.
          </p>

          {refTracks.length > 0 && (
            <div>
              <label htmlFor="ref-library-select" className="input-label">Reuse a previously uploaded reference</label>
              <select
                id="ref-library-select"
                value={referenceTrackId}
                onChange={(e) => {
                  setReferenceTrackId(e.target.value);
                  setConfirmNoRef(false);
                  if (e.target.value) handleSelectRefFile(null);
                }}
                className="input-field"
              >
                <option value="">— Or upload a new recording below —</option>
                {refTracks.map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.title} ({t.file_name}) {t.tempo_bpm ? `· ${Math.round(t.tempo_bpm)} BPM` : ""}
                  </option>
                ))}
              </select>
            </div>
          )}

          {selectedTrackObj && (
            <SecureAudioPlayer
              mediaUrl={selectedTrackObj.media_url}
              label={selectedTrackObj.title}
              sublabel={`${selectedTrackObj.key_detected || "Analysing key…"} ${selectedTrackObj.tempo_bpm ? `· ${Math.round(selectedTrackObj.tempo_bpm)} BPM` : ""}`}
            />
          )}

          <div className="upload-zone !p-6">
            <input
              type="file"
              id="ref-audio-input"
              accept="audio/*,video/*"
              onChange={(e) => handleSelectRefFile(e.target.files?.[0] || null)}
              className="hidden"
            />
            <label htmlFor="ref-audio-input" className="cursor-pointer block">
              <p className="text-[13px] text-text-secondary mb-1">
                {refFile ? `Selected: ${refFile.name}` : "Click to upload a reference recording"}
              </p>
              <p className="text-[11px] text-text-faint">MP3, WAV, M4A, FLAC, OGG, WEBM</p>
            </label>
          </div>

          {refFile && (
            <div className="space-y-3">
              <div className="flex items-end gap-3">
                <div className="flex-1">
                  <label htmlFor="ref-title-input" className="input-label">Reference Recording Title</label>
                  <input
                    id="ref-title-input"
                    type="text"
                    value={refTitle}
                    onChange={(e) => setRefTitle(e.target.value)}
                    className="input-field"
                  />
                </div>
                <button
                  type="button"
                  onClick={() => handleSelectRefFile(null)}
                  className="btn-secondary !py-2.5 hover:!text-error"
                >
                  Remove file
                </button>
              </div>
              {refLocalPreviewUrl && (
                <div>
                  <p className="text-[11px] text-text-soft mb-1">Preview your recording before publishing</p>
                  <audio controls src={refLocalPreviewUrl} className="w-full" />
                </div>
              )}
            </div>
          )}

          <div className="pt-3 border-t border-border-soft">
            <KeyModeSelector
              value={keyMode}
              onChange={setKeyMode}
              label="Key Comparison Mode"
              helper="Choose whether students must match the exact reference key or are permitted octave / key transposition."
            />
          </div>
        </div>

        {/* Step 4 & 5: Audience & Deadline */}
        <div className="card space-y-4">
          <div className="flex items-center gap-2">
            <span className="h-badge !text-accent">Steps 4–5</span>
            <p className="card-title !mb-0">Class, Students &amp; Optional Deadline</p>
          </div>

          <div className="grid sm:grid-cols-2 gap-4">
            <div>
              <label htmlFor="assign-class-select" className="input-label">Class</label>
              <select
                id="assign-class-select"
                value={classId}
                onChange={(e) => setClassId(e.target.value)}
                className="input-field"
              >
                <option value="">Select a class…</option>
                {classes.map((c) => (
                  <option key={c.id} value={c.id}>{c.name}</option>
                ))}
              </select>
            </div>
            <div>
              <label htmlFor="assign-due-input" className="input-label">Deadline (Optional)</label>
              <input
                id="assign-due-input"
                type="datetime-local"
                value={dueDate}
                onChange={(e) => setDueDate(e.target.value)}
                className="input-field"
              />
            </div>
          </div>

          <div className="pt-2 border-t border-border-soft">
            <label className="input-label">Who Receives This Assignment</label>
            <div className="flex gap-2 mb-3">
              <button
                type="button"
                onClick={() => setTargetMode("class")}
                className={targetMode === "class" ? "btn-primary !py-1.5 !px-3.5 !text-[12px]" : "btn-secondary !py-1.5 !px-3.5 !text-[12px]"}
              >
                Entire class
              </button>
              <button
                type="button"
                onClick={() => setTargetMode("selected_students")}
                className={targetMode === "selected_students" ? "btn-primary !py-1.5 !px-3.5 !text-[12px]" : "btn-secondary !py-1.5 !px-3.5 !text-[12px]"}
              >
                Specific students
              </button>
            </div>

            {targetMode === "selected_students" && (
              <div className="rounded-2xl border border-border-soft bg-[#FBF8F1] p-3.5 max-h-48 overflow-y-auto space-y-2">
                {!classDetail || classDetail.students.length === 0 ? (
                  <p className="text-[12px] text-text-dim">Select a class that has enrolled students first.</p>
                ) : (
                  classDetail.students.map((s) => (
                    <label key={s.id} className="flex items-center gap-2.5 text-[13px] text-text-secondary cursor-pointer">
                      <input
                        type="checkbox"
                        checked={selectedStudentIds.includes(s.id)}
                        onChange={() => toggleStudent(s.id)}
                        className="accent-[#3F7D52]"
                      />
                      <span>{s.name}</span>
                      <span className="text-[11px] text-text-faint">({s.email})</span>
                    </label>
                  ))
                )}
              </div>
            )}
          </div>

          <label className="flex items-center gap-2.5 text-[13px] text-text-secondary cursor-pointer pt-1">
            <input
              type="checkbox"
              checked={allowResubmission}
              onChange={(e) => setAllowResubmission(e.target.checked)}
              className="accent-[#3F7D52]"
            />
            Allow students to record multiple attempts and improve over time
          </label>
        </div>

        {/* Step 6: What Students Will See */}
        <div className="card space-y-2.5" style={{ borderColor: "rgba(63, 125, 82, 0.35)" }}>
          <div className="flex items-center gap-2">
            <span className="h-badge !text-accent">Step 6 · Preview</span>
            <p className="card-title !mb-0">What Students Will See After Publishing</p>
          </div>
          <p className="text-[14px] text-text-primary font-medium">
            {title.trim() || "Untitled practice assignment"}
          </p>
          <p className="text-[12px] text-text-dim">
            {instructions.trim() || "No written instructions added yet."}
          </p>
          <div className="flex flex-wrap gap-2 pt-1 text-[11px] text-text-soft">
            <span className="h-badge">
              Audience:{" "}
              {targetMode === "class"
                ? selectedClassObj?.name || "Select a class"
                : `${selectedStudentIds.length} selected student(s)`}
            </span>
            <span className="h-badge">
              Reference: {refFile ? refFile.name : selectedTrackObj ? selectedTrackObj.title : "None attached"}
            </span>
            <span className="h-badge">
              Key Rule: {formatKeyModeLabel(keyMode)}
            </span>
            <span className="h-badge">
              Deadline: {dueDate ? new Date(dueDate).toLocaleString() : "Open (no deadline)"}
            </span>
          </div>
        </div>

        {confirmNoRef && (
          <div className="card border-accent/40 bg-accent-bg/40 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div>
              <p className="text-[13px] text-accent font-medium">Publish without a teacher reference recording?</p>
              <p className="text-[12px] text-text-dim">
                Students can still submit recordings, but automated reference-vs-student comparison requires a reference recording.
              </p>
            </div>
            <div className="flex items-center gap-2 shrink-0">
              <button type="button" onClick={() => setConfirmNoRef(false)} className="btn-secondary !py-1.5">
                Add reference
              </button>
              <button
                type="button"
                onClick={() => saveMutation.mutate("published")}
                disabled={saveMutation.isPending}
                className="btn-primary !py-1.5"
              >
                Publish anyway
              </button>
            </div>
          </div>
        )}

        {/* Publish Actions */}
        <div className="flex flex-wrap items-center justify-end gap-3">
          <button
            type="button"
            disabled={saveMutation.isPending}
            onClick={() => validateAndSubmit("draft")}
            className="btn-secondary"
          >
            Save as draft
          </button>
          <button
            type="button"
            disabled={saveMutation.isPending}
            onClick={() => validateAndSubmit("published")}
            className="btn-primary"
          >
            {saveMutation.isPending
              ? hasReference && refFile
                ? "Uploading reference & publishing…"
                : "Publishing…"
              : isEdit
              ? "Save & publish changes"
              : "Publish assignment"}
          </button>
        </div>
      </div>
    </motion.div>
  );
}
