import { useCallback, useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useDropzone } from "react-dropzone";
import { Link, useNavigate, useParams } from "react-router-dom";
import { motion } from "framer-motion";
import { assignmentsApi, submissionsApi } from "../lib/api";
import { useAuthStore } from "../stores/auth";
import AudioRecorder from "../components/AudioRecorder";
import ConfirmButton from "../components/ConfirmButton";
import { KeyModeBadge } from "../components/KeyModeSelector";
import SecureAudioPlayer from "../components/SecureAudioPlayer";
import StatusBadge from "../components/StatusBadge";
import { extractAudioFromVideo, isVideoFile } from "../lib/videoToAudio";
import type { AssignmentDetail, SubmissionSummary } from "../types/education";

type PracticeState =
  | "ready"
  | "converting"
  | "uploading"
  | "processing"
  | "completed"
  | "failed";

const ACCEPTED_FORMATS: Record<string, string[]> = {
  "audio/*": [".mp3", ".wav", ".flac", ".ogg", ".aac", ".m4a", ".wma"],
  "video/*": [".mp4", ".mov", ".avi", ".mkv", ".webm"],
};

export default function AssignmentDetailPage() {
  const { assignmentId } = useParams<{ assignmentId: string }>();
  const user = useAuthStore((s) => s.user);
  const isStaff = user?.role === "teacher" || user?.role === "org_admin";
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  // Student recording/upload state
  const [inputMode, setInputMode] = useState<"record" | "upload">("record");
  const [practiceState, setPracticeState] = useState<PracticeState>("ready");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [statusMessage, setStatusMessage] = useState("");
  const [errorMsg, setErrorMsg] = useState("");
  const [activeSubId, setActiveSubId] = useState<string | null>(null);

  // Teacher filter state
  const [subFilter, setSubFilter] = useState<string>("all");

  const { data: assignment, isLoading } = useQuery<AssignmentDetail>({
    queryKey: ["assignment-detail", assignmentId],
    queryFn: async () => (await assignmentsApi.detail(assignmentId!)).data,
    enabled: !!assignmentId,
  });

  const { data: teacherSubmissions = [] } = useQuery<SubmissionSummary[]>({
    queryKey: ["assignment-submissions", assignmentId, subFilter],
    queryFn: async () =>
      (await submissionsApi.listForAssignment(assignmentId!, subFilter === "all" ? undefined : subFilter)).data,
    enabled: !!assignmentId && isStaff,
  });

  useEffect(() => {
    return () => {
      if (previewUrl) URL.revokeObjectURL(previewUrl);
    };
  }, [previewUrl]);

  const setFileWithPreview = useCallback((f: File | null) => {
    setPreviewUrl((prev) => {
      if (prev) URL.revokeObjectURL(prev);
      return f && !isVideoFile(f) ? URL.createObjectURL(f) : null;
    });
    setSelectedFile(f);
    setErrorMsg("");
  }, []);

  const { getRootProps, getInputProps, isDragActive } = useDropzone({
    onDrop: (accepted) => {
      if (accepted[0]) setFileWithPreview(accepted[0]);
    },
    accept: ACCEPTED_FORMATS,
    maxFiles: 1,
    maxSize: 200 * 1024 * 1024,
  });

  const pollSubmission = async (subId: string) => {
    for (let i = 0; i < 200; i++) {
      try {
        const res = await submissionsApi.status(subId);
        const { status, message, error } = res.data;
        if (message) setStatusMessage(message);
        if (status === "analyzed" || status === "reviewed") {
          setPracticeState("completed");
          queryClient.invalidateQueries({ queryKey: ["assignment-detail", assignmentId] });
          queryClient.invalidateQueries({ queryKey: ["student-dashboard"] });
          queryClient.invalidateQueries({ queryKey: ["history"] });
          return;
        }
        if (status === "analysis_failed") {
          setPracticeState("failed");
          setErrorMsg(error || message || "Audio analysis failed.");
          return;
        }
      } catch {
        // continue polling briefly
      }
      await new Promise((r) => setTimeout(r, 1200));
    }
    setPracticeState("failed");
    setErrorMsg("Processing timed out. Please try again.");
  };

  const handleSubmitPerformance = async () => {
    if (!selectedFile || !assignmentId) return;
    setErrorMsg("");
    let fileToUpload = selectedFile;

    if (isVideoFile(selectedFile)) {
      setPracticeState("converting");
      try {
        fileToUpload = await extractAudioFromVideo(selectedFile);
      } catch {
        fileToUpload = selectedFile;
      }
    }

    setPracticeState("uploading");
    try {
      const res = await submissionsApi.submit(assignmentId, fileToUpload);
      const subId = res.data.id;
      setActiveSubId(subId);
      setPracticeState("processing");
      setStatusMessage("Comparing your recording against the teacher's reference track…");
      await pollSubmission(subId);
    } catch (err: unknown) {
      setPracticeState("failed");
      setErrorMsg(
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
          "Submission failed. Please try again."
      );
    }
  };

  const publishMutation = useMutation({
    mutationFn: (newStatus: "published" | "archived") =>
      assignmentsApi.update(assignmentId!, { status: newStatus }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["assignment-detail", assignmentId] });
      queryClient.invalidateQueries({ queryKey: ["assignments"] });
    },
  });

  if (isLoading || !assignment) {
    return <div className="card h-64 animate-pulse" />;
  }

  // Group submissions by status when teacher views "all"
  const awaitingFeedback = teacherSubmissions.filter(
    (s) => s.status === "analyzed" && s.review_status === "pending"
  );
  const processingSubs = teacherSubmissions.filter((s) => s.status === "processing");
  const reviewedSubs = teacherSubmissions.filter((s) => s.review_status === "reviewed");
  const failedOrMissing = teacherSubmissions.filter(
    (s) => s.status === "analysis_failed" || s.status === "missing"
  );

  const renderSubmissionRow = (sub: SubmissionSummary) => (
    <div
      key={`${sub.id}-${sub.student_id}`}
      role={sub.status === "missing" ? undefined : "button"}
      tabIndex={sub.status === "missing" ? undefined : 0}
      onClick={() => {
        if (sub.status !== "missing") navigate(`/reviews/${sub.id}`);
      }}
      onKeyDown={(e) => {
        if (sub.status !== "missing" && (e.key === "Enter" || e.key === " ")) {
          e.preventDefault();
          navigate(`/reviews/${sub.id}`);
        }
      }}
      className={`history-item ${sub.status === "missing" ? "!cursor-default" : ""}`}
    >
      <div className="min-w-0">
        <p className="h-title truncate">
          {sub.student_name} <span className="text-text-faint">({sub.student_email})</span>
        </p>
        <p className="h-meta">
          {sub.status === "missing"
            ? "No practice recording submitted yet"
            : `Attempt #${sub.attempt_number} · ${new Date(sub.submitted_at).toLocaleString()}`}
        </p>
      </div>
      <div className="flex items-center gap-2.5 shrink-0">
        {sub.overall_comparison_score != null && (
          <span className="h-score great">{sub.overall_comparison_score}%</span>
        )}
        <StatusBadge status={sub.status === "missing" ? "missing" : sub.status === "analysis_failed" ? "analysis_failed" : sub.status === "processing" ? "processing" : sub.review_status} audience="teacher" />
        {sub.status !== "missing" && (
          <span className="btn-secondary !py-1 !px-2.5 !text-[11px]">
            {sub.review_status === "reviewed" ? "Open" : "Review"}
          </span>
        )}
      </div>
    </div>
  );

  const progressPct =
    assignment.targeted_count > 0
      ? Math.round((assignment.submitted_count / assignment.targeted_count) * 100)
      : 0;

  return (
    <motion.div initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.35 }} className="space-y-5">
      <Link to="/assignments" className="text-[11px] text-text-muted hover:text-accent uppercase tracking-wider inline-block">
        ← Back to practice assignments
      </Link>

      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-4">
        <div>
          <div className="flex items-center gap-2.5 flex-wrap mb-1">
            <h1 className="page-title !mb-0">{assignment.title}</h1>
            <StatusBadge status={assignment.effective_status} audience={isStaff ? "teacher" : "student"} />
          </div>
          <p className="page-sub">
            {assignment.class_name || "Practice assignment"} · Coach: {assignment.teacher_name}
            {assignment.due_date ? ` · Due ${new Date(assignment.due_date).toLocaleString()}` : " · No deadline"}
          </p>
        </div>

        {isStaff && (
          <div className="flex items-center gap-2 shrink-0 flex-wrap">
            <Link to={`/assignments/${assignment.id}/edit`}>
              <button type="button" className="btn-secondary">Edit</button>
            </Link>
            {assignment.status === "draft" && (
              <button type="button" onClick={() => publishMutation.mutate("published")} className="btn-primary">
                Publish to students
              </button>
            )}
            {assignment.status !== "archived" && (
              <ConfirmButton
                label="Archive"
                confirmLabel="Confirm archive"
                onConfirm={() => publishMutation.mutate("archived")}
                className="btn-secondary hover:!text-error hover:!border-error"
              />
            )}
          </div>
        )}
      </div>

      {/* Step 1: Assignment Brief / Instructions */}
      <div className="card">
        <div className="flex items-center gap-2 mb-2">
          {!isStaff && <span className="h-badge !text-accent">Step 1</span>}
          <p className="card-title !mb-0">Assignment Instructions</p>
        </div>
        {assignment.instructions ? (
          <p className="text-[13px] text-text-secondary leading-relaxed whitespace-pre-line">
            {assignment.instructions}
          </p>
        ) : (
          <p className="text-[13px] text-text-dim">
            Listen closely to the reference recording below and match its pitch, rhythm, and tempo.
          </p>
        )}
      </div>

      {/* Step 2: Teacher's Reference Recording */}
      <div className="card">
        <div className="flex items-center justify-between flex-wrap gap-2 mb-3">
          <div className="flex items-center gap-2">
            {!isStaff && <span className="h-badge !text-accent">Step 2</span>}
            <p className="card-title !mb-0">Teacher&apos;s Reference Recording</p>
          </div>
          {assignment.reference_track && (
            <div className="flex items-center gap-2 flex-wrap text-[11px] text-text-soft">
              {assignment.key_mode && <KeyModeBadge keyMode={assignment.key_mode} />}
              {assignment.reference_track.key_detected && (
                <span className="h-badge">Key: {assignment.reference_track.key_detected}</span>
              )}
              {assignment.reference_track.tempo_bpm && (
                <span className="h-badge">{Math.round(assignment.reference_track.tempo_bpm)} BPM</span>
              )}
            </div>
          )}
        </div>
        {assignment.reference_track ? (
          <SecureAudioPlayer
            mediaUrl={assignment.reference_track.media_url}
            label={assignment.reference_track.title}
            sublabel={assignment.reference_track.file_name}
          />
        ) : (
          <p className="text-[13px] text-text-dim">No reference recording attached to this assignment.</p>
        )}
      </div>

      {/* STUDENT VIEW: Natural Practice Sequence */}
      {!isStaff && (
        <div className="space-y-5">
          {/* Step 3: Record or Upload & Preview */}
          <div className="card">
            <div className="flex items-center justify-between flex-wrap gap-3 mb-4">
              <div>
                <div className="flex items-center gap-2 mb-1">
                  <span className="h-badge !text-accent">Step 3</span>
                  <p className="card-title !mb-0">Record or Upload Your Practice</p>
                </div>
                <p className="text-[12px] text-text-dim">
                  {practiceState === "ready" && "Record live or upload an audio file, preview it, then submit for automated comparison and teacher feedback."}
                  {practiceState === "converting" && "Extracting audio from your file…"}
                  {practiceState === "uploading" && "Uploading your practice recording…"}
                  {practiceState === "processing" && statusMessage}
                  {practiceState === "completed" && "Automated comparison finished! Your teacher can also review this take."}
                  {practiceState === "failed" && "Something went wrong while analysing your recording."}
                </p>
              </div>
              {practiceState === "ready" && (
                <div className="flex gap-2">
                  <button
                    type="button"
                    onClick={() => {
                      setInputMode("record");
                      setFileWithPreview(null);
                    }}
                    className={inputMode === "record" ? "btn-primary !py-1.5 !px-3.5 !text-[12px]" : "btn-secondary !py-1.5 !px-3.5 !text-[12px]"}
                  >
                    Record live
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setInputMode("upload");
                      setFileWithPreview(null);
                    }}
                    className={inputMode === "upload" ? "btn-primary !py-1.5 !px-3.5 !text-[12px]" : "btn-secondary !py-1.5 !px-3.5 !text-[12px]"}
                  >
                    Upload file
                  </button>
                </div>
              )}
            </div>

            {practiceState === "ready" && (
              <div className="space-y-4">
                {inputMode === "record" ? (
                  <AudioRecorder onRecordingComplete={(f) => setFileWithPreview(f)} />
                ) : (
                  <div className="space-y-3">
                    <div {...getRootProps()} className={`upload-zone !p-8 ${isDragActive ? "dragging" : ""}`}>
                      <input {...getInputProps()} />
                      <p className="text-[13px] text-text-secondary mb-1">
                        {isDragActive ? "Drop audio here" : "Drop your practice recording or click to browse"}
                      </p>
                      <p className="text-[11px] text-text-faint">MP3, WAV, M4A, WEBM, FLAC, OGG</p>
                    </div>
                    {selectedFile && (
                      <div className="p-3.5 rounded-2xl border border-border-soft bg-[#F3EDE1] space-y-2.5">
                        <div className="flex items-center justify-between gap-2">
                          <p className="text-[12px] text-text-secondary truncate">
                            Preview before submitting: <span className="text-text-primary font-medium">{selectedFile.name}</span>
                          </p>
                          <button
                            type="button"
                            onClick={() => setFileWithPreview(null)}
                            className="text-[11px] text-text-soft hover:text-error cursor-pointer shrink-0"
                          >
                            Remove file
                          </button>
                        </div>
                        {previewUrl && <audio controls src={previewUrl} className="w-full" />}
                      </div>
                    )}
                  </div>
                )}

                {errorMsg && <p className="text-[12px] text-error">{errorMsg}</p>}

                <div className="space-y-2">
                  <button
                    type="button"
                    disabled={!selectedFile}
                    onClick={handleSubmitPerformance}
                    className="btn-primary w-full !py-2.5"
                  >
                    {selectedFile ? "Submit practice recording" : "Record or choose a file first"}
                  </button>
                  <p className="text-[11px] text-text-faint text-center">
                    After submitting, Musique generates an instant automated comparison, and your teacher is notified to leave personal feedback.
                  </p>
                </div>
              </div>
            )}

            {(practiceState === "converting" || practiceState === "uploading" || practiceState === "processing") && (
              <div className="py-10 text-center">
                <svg className="w-6 h-6 animate-spin mx-auto mb-3 text-accent" viewBox="0 0 24 24" fill="none">
                  <circle cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="2.5" opacity="0.2" />
                  <path d="M12 2a10 10 0 0 1 10 10" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" />
                </svg>
                <p className="text-[13px] text-text-secondary">
                  {statusMessage || "Analysing your recording against the teacher's reference…"}
                </p>
              </div>
            )}

            {practiceState === "completed" && activeSubId && (
              <div className="py-8 text-center space-y-4">
                <p className="text-[14px] text-accent font-medium">
                  Automated comparison ready!
                </p>
                <p className="text-[12px] text-text-dim max-w-md mx-auto">
                  You can inspect your automated pitch &amp; rhythm match right away. Your teacher&apos;s personal feedback will appear on the same page once reviewed.
                </p>
                <div className="flex justify-center gap-3 flex-wrap">
                  <button
                    type="button"
                    onClick={() => navigate(`/submissions/${activeSubId}`)}
                    className="btn-primary"
                  >
                    View assessment &amp; feedback
                  </button>
                  {assignment.allow_resubmission && (
                    <button
                      type="button"
                      onClick={() => {
                        setPracticeState("ready");
                        setFileWithPreview(null);
                      }}
                      className="btn-secondary"
                    >
                      Record another attempt
                    </button>
                  )}
                </div>
              </div>
            )}

            {practiceState === "failed" && (
              <div className="py-8 text-center space-y-3">
                <p className="text-[13px] text-error">{errorMsg}</p>
                <button
                  type="button"
                  onClick={() => {
                    setPracticeState("ready");
                    setErrorMsg("");
                  }}
                  className="btn-secondary"
                >
                  Try again
                </button>
              </div>
            )}
          </div>

          {/* Step 4: Student's Previous Attempts & Feedback */}
          {assignment.my_submissions.length > 0 && (
            <div className="card">
              <div className="flex items-center gap-2 mb-3">
                <span className="h-badge !text-accent">Step 4</span>
                <p className="card-title !mb-0">Your Practice Recordings &amp; Feedback</p>
              </div>
              <div>
                {assignment.my_submissions.map((sub) => (
                  <div
                    key={sub.id}
                    role="button"
                    tabIndex={0}
                    onClick={() => navigate(`/submissions/${sub.id}`)}
                    onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); navigate(`/submissions/${sub.id}`); } }}
                    className="history-item"
                  >
                    <div className="min-w-0">
                      <p className="h-title truncate">
                        Attempt #{sub.attempt_number} — {sub.file_name}
                      </p>
                      <p className="h-meta">
                        {new Date(sub.submitted_at).toLocaleString()}
                        {sub.comments_count > 0 ? ` · ${sub.comments_count} teacher timestamp note(s)` : ""}
                      </p>
                    </div>
                    <span className="h-score great">
                      {sub.overall_comparison_score != null ? `${sub.overall_comparison_score}%` : "--"}
                    </span>
                    <StatusBadge status={sub.review_status === "reviewed" ? "reviewed" : sub.status} audience="student" />
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {/* TEACHER VIEW: Progress & Status-Grouped Submissions */}
      {isStaff && (
        <div className="space-y-5">
          {/* Submission Progress Card */}
          <div className="card">
            <div className="flex items-center justify-between flex-wrap gap-2 mb-2">
              <p className="card-title !mb-0">Class Submission Progress</p>
              <span className="text-[12px] text-text-secondary">
                {assignment.submitted_count} of {assignment.targeted_count} students submitted ({progressPct}%)
              </span>
            </div>
            <div className="bar-track !h-2">
              <div className="bar-fill" style={{ width: `${progressPct}%` }} />
            </div>
            <div className="flex flex-wrap gap-4 mt-3 text-[12px]">
              <span className="text-[#B23A0E]">{assignment.pending_review_count} waiting for feedback</span>
              <span className="text-[#3F7D52]">{assignment.reviewed_count} reviewed</span>
            </div>
          </div>

          <div className="card">
            <div className="flex items-center justify-between flex-wrap gap-3 mb-4">
              <p className="card-title !mb-0">Student Practice Recordings</p>
              <div className="flex flex-wrap gap-2">
                {[
                  { id: "all", label: "Grouped (All)" },
                  { id: "pending_review", label: "Needs feedback" },
                  { id: "reviewed", label: "Feedback shared" },
                  { id: "overdue", label: "Overdue / Missing" },
                ].map((tab) => (
                  <button
                    key={tab.id}
                    type="button"
                    onClick={() => setSubFilter(tab.id)}
                    className={`px-3 py-1 rounded-full text-[11px] font-medium border cursor-pointer transition-colors ${
                      subFilter === tab.id
                        ? "bg-accent-bg border-accent text-accent"
                        : "bg-[#FBF8F1] border-border-soft text-text-dim hover:text-text-secondary"
                    }`}
                  >
                    {tab.label}
                  </button>
                ))}
              </div>
            </div>

            {teacherSubmissions.length === 0 ? (
              <p className="text-[13px] text-text-dim py-8 text-center">
                No student recordings in this view yet.
              </p>
            ) : subFilter === "all" ? (
              <div className="space-y-5">
                {awaitingFeedback.length > 0 && (
                  <div>
                    <p className="text-[11px] uppercase tracking-wider text-[#B23A0E] mb-2">
                      Waiting for your feedback ({awaitingFeedback.length})
                    </p>
                    {awaitingFeedback.map(renderSubmissionRow)}
                  </div>
                )}
                {processingSubs.length > 0 && (
                  <div>
                    <p className="text-[11px] uppercase tracking-wider text-text-soft mb-2">
                      Analysing audio ({processingSubs.length})
                    </p>
                    {processingSubs.map(renderSubmissionRow)}
                  </div>
                )}
                {reviewedSubs.length > 0 && (
                  <div>
                    <p className="text-[11px] uppercase tracking-wider text-[#3F7D52] mb-2">
                      Feedback shared ({reviewedSubs.length})
                    </p>
                    {reviewedSubs.map(renderSubmissionRow)}
                  </div>
                )}
                {failedOrMissing.length > 0 && (
                  <div>
                    <p className="text-[11px] uppercase tracking-wider text-error mb-2">
                      Analysis failed / Not submitted ({failedOrMissing.length})
                    </p>
                    {failedOrMissing.map(renderSubmissionRow)}
                  </div>
                )}
              </div>
            ) : (
              <div>{teacherSubmissions.map(renderSubmissionRow)}</div>
            )}
          </div>
        </div>
      )}
    </motion.div>
  );
}
