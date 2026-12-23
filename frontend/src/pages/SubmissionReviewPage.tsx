import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { motion } from "framer-motion";
import { submissionsApi } from "../lib/api";
import { useAuthStore } from "../stores/auth";
import { useAiPollingState } from "../hooks/useAiPollingState";
import AssessmentScoreGrid from "../components/AssessmentScoreGrid";
import AudioRecorder from "../components/AudioRecorder";
import AutomatedAssessmentInsights from "../components/AutomatedAssessmentInsights";
import ComparisonReport from "../components/ComparisonReport";
import ConfirmButton from "../components/ConfirmButton";
import { KeyModeBadge } from "../components/KeyModeSelector";
import PitchWaveformVisualisation from "../components/PitchWaveformVisualisation";
import SecureAudioPlayer, { formatSec } from "../components/SecureAudioPlayer";
import StatusBadge from "../components/StatusBadge";
import type { FeedbackComment, SubmissionDetail, SubmissionSummary } from "../types/education";

const COMMENT_CATEGORIES = [
  { id: "pitch", label: "Pitch" },
  { id: "rhythm", label: "Rhythm" },
  { id: "tempo", label: "Tempo" },
  { id: "technique", label: "Technique" },
  { id: "praise", label: "Praise" },
  { id: "general", label: "General" },
] as const;

export default function SubmissionReviewPage() {
  const { submissionId } = useParams<{ submissionId: string }>();
  const [searchParams] = useSearchParams();
  const user = useAuthStore((s) => s.user);
  const isStaff = user?.role === "teacher" || user?.role === "org_admin";
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const [seekReq, setSeekReq] = useState<{ start: number; end?: number; nonce: number } | null>(null);
  const [activeCommentId, setActiveCommentId] = useState<string | null>(null);
  const initialJumpDone = useRef(false);
  const autoRequestedAiRef = useRef<Set<string>>(new Set());

  // Teacher overall review state
  const [overallFeedback, setOverallFeedback] = useState("");
  const [reviewSavedMsg, setReviewSavedMsg] = useState("");

  // Teacher timestamp comment composer state
  const [startSec, setStartSec] = useState<number>(0);
  const [endSec, setEndSec] = useState<number>(5);
  const [commentText, setCommentText] = useState("");
  const [category, setCategory] = useState<string>("pitch");
  const [showVoiceRecorder, setShowVoiceRecorder] = useState(false);
  const [voiceFile, setVoiceFile] = useState<File | null>(null);
  const [commentError, setCommentError] = useState("");

  // Inline comment editing state
  const [editingCommentId, setEditingCommentId] = useState<string | null>(null);
  const [editCommentText, setEditCommentText] = useState("");

  const [aiStatusHint, setAiStatusHint] = useState<string | null>(null);

  const {
    data: sub,
    isLoading,
    isError: isSubError,
    refetch: refetchSubmission,
  } = useQuery<SubmissionDetail>({
    queryKey: ["submission-detail", submissionId],
    queryFn: async () => (await submissionsApi.detail(submissionId!)).data,
    enabled: !!submissionId,
    retry: 1,
    refetchInterval: (q) => {
      const st = q.state.data?.ai_assessment_status;
      if (q.state.status === "error") return false;
      return st === "queued" || st === "processing" || st === "pending" ? 1500 : false;
    },
  });

  const { pollTimedOut: aiPollTimedOut, resetPollingTimeout } = useAiPollingState({
    targetKey: submissionId,
    status: sub?.ai_assessment_status ?? aiStatusHint,
    isError: isSubError,
    onTimeout: () => {
      void refetchSubmission();
    },
  });

  useEffect(() => {
    setAiStatusHint(sub?.ai_assessment_status ?? null);
  }, [sub?.ai_assessment_status]);

  const { data: pendingQueue = [] } = useQuery<SubmissionSummary[]>({
    queryKey: ["review-queue", "pending_review"],
    queryFn: async () => (await submissionsApi.reviewQueue("pending_review")).data,
    enabled: isStaff,
  });

  useEffect(() => {
    if (sub) {
      setOverallFeedback(sub.teacher_overall_feedback || "");
      const tParam = searchParams.get("t");
      if (tParam && !initialJumpDone.current) {
        const parsed = parseFloat(tParam);
        if (!Number.isNaN(parsed) && parsed >= 0) {
          initialJumpDone.current = true;
          setSeekReq({ start: parsed, nonce: Date.now() });
        }
      }
    }
  }, [sub, searchParams]);

  const triggerPlaySegment = (start: number, end?: number, commentId?: string) => {
    setSeekReq({ start, end, nonce: Date.now() });
    if (commentId) setActiveCommentId(commentId);
  };

  const generateAiMutation = useMutation({
    mutationFn: (force: boolean) => submissionsApi.regenerateAi(submissionId!, force),
    onSuccess: (res) => {
      resetPollingTimeout();
      setAiStatusHint(res.data?.ai_assessment_status ?? "queued");
      queryClient.setQueryData(["submission-detail", submissionId], res.data);
      queryClient.invalidateQueries({ queryKey: ["teacher-dashboard"] });
      queryClient.invalidateQueries({ queryKey: ["student-dashboard"] });
    },
  });

  // Explicit idempotent trigger (at most once per submission view) when an analyzed submission has not_started AI
  useEffect(() => {
    if (!sub || !submissionId) return;
    const ready = sub.status === "analyzed" || sub.status === "reviewed";
    if (ready && sub.ai_assessment_status === "not_started" && !autoRequestedAiRef.current.has(sub.id)) {
      autoRequestedAiRef.current.add(sub.id);
      generateAiMutation.mutate(false);
    }
  }, [sub, submissionId]);

  const saveReviewMutation = useMutation({
    mutationFn: (markReviewed: boolean) =>
      submissionsApi.saveReview(submissionId!, {
        teacher_overall_feedback: overallFeedback,
        mark_reviewed: markReviewed,
      }),
    onSuccess: () => {
      setReviewSavedMsg("Feedback shared with student.");
      queryClient.invalidateQueries({ queryKey: ["submission-detail", submissionId] });
      queryClient.invalidateQueries({ queryKey: ["review-queue"] });
      queryClient.invalidateQueries({ queryKey: ["teacher-dashboard"] });
    },
  });

  const addCommentMutation = useMutation({
    mutationFn: () =>
      submissionsApi.addComment(submissionId!, {
        start_seconds: startSec,
        end_seconds: Math.max(startSec, endSec),
        comment_text: commentText.trim(),
        category,
        voice_file: voiceFile || undefined,
      }),
    onSuccess: () => {
      setCommentText("");
      setVoiceFile(null);
      setShowVoiceRecorder(false);
      setCommentError("");
      queryClient.invalidateQueries({ queryKey: ["submission-detail", submissionId] });
    },
    onError: (err: unknown) => {
      setCommentError(
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
          "Could not save comment"
      );
    },
  });

  const updateCommentMutation = useMutation({
    mutationFn: ({ cid, text }: { cid: string; text: string }) =>
      submissionsApi.updateComment(submissionId!, cid, { comment_text: text }),
    onSuccess: () => {
      setEditingCommentId(null);
      queryClient.invalidateQueries({ queryKey: ["submission-detail", submissionId] });
    },
  });

  const deleteCommentMutation = useMutation({
    mutationFn: (cid: string) => submissionsApi.deleteComment(submissionId!, cid),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["submission-detail", submissionId] }),
  });

  if (isLoading || !sub) {
    return <div className="card h-72 animate-pulse" />;
  }

  const nextPending = pendingQueue.find((item) => item.id !== sub.id);
  const playerMarkers = [
    ...(sub.comments || []).map((c) => ({
      start: c.start_seconds,
      end: c.end_seconds,
      label: `${formatSec(c.start_seconds)}–${formatSec(c.end_seconds)}: ${c.comment_text}`,
      color: "#3F7D52",
    })),
    ...(sub.comparison?.difference_segments || []).map((d) => ({
      start: d.start_time,
      end: d.end_time,
      label: d.description,
      color: "#D9541E",
    })),
  ];

  return (
    <motion.div initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.35 }} className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
        <div>
          <Link
            to={isStaff ? "/reviews" : `/assignments/${sub.assignment_id}`}
            className="text-[11px] text-text-muted hover:text-accent uppercase tracking-wider inline-block mb-2"
          >
            ← {isStaff ? "Back to review queue" : "Back to assignment"}
          </Link>
          <div className="flex items-center gap-2.5 flex-wrap">
            <h1 className="page-title !mb-0">{sub.assignment_title || "Practice Recording"}</h1>
            <StatusBadge
              status={sub.review_status === "reviewed" ? "reviewed" : sub.status}
              audience={isStaff ? "teacher" : "student"}
            />
            <KeyModeBadge keyMode={sub.comparison?.key_mode ?? sub.key_mode} />
          </div>
          <p className="page-sub mt-1">
            {isStaff ? `${sub.student_name} (${sub.student_email}) · ` : ""}
            Attempt #{sub.attempt_number} · Recorded {new Date(sub.submitted_at).toLocaleString()}
          </p>
        </div>

        <div className="flex items-center gap-2 shrink-0 flex-wrap">
          {!isStaff && (
            <Link to={`/assignments/${sub.assignment_id}`}>
              <button type="button" className="btn-secondary">Record improved take</button>
            </Link>
          )}
          {isStaff && nextPending && (
            <button
              type="button"
              onClick={() => navigate(`/reviews/${nextPending.id}`)}
              className="btn-secondary"
            >
              Next awaiting feedback →
            </button>
          )}
        </div>
      </div>

      {/* Audio Players: Student Performance & Teacher Reference */}
      <div className="grid lg:grid-cols-2 gap-4">
        <div className="card space-y-3">
          <p className="card-title !mb-0">{isStaff ? "Student's Practice Recording" : "Your Practice Recording"}</p>
          <SecureAudioPlayer
            mediaUrl={sub.student_media_url}
            label={sub.file_name}
            sublabel={
              isStaff
                ? "Use Set Start / Set End below while listening to pin feedback to an exact moment"
                : "Click any teacher timestamp or automated section below to replay it here"
            }
            seekRequest={seekReq}
            markers={playerMarkers}
            selectableRange={isStaff ? { start: startSec, end: endSec } : undefined}
            onRangeChange={
              isStaff
                ? (s, e) => {
                    setStartSec(s);
                    setEndSec(Math.max(s, e));
                  }
                : undefined
            }
          />
        </div>

        <div className="card space-y-3">
          <p className="card-title !mb-0">Teacher Reference Recording</p>
          {sub.reference_media_url ? (
            <SecureAudioPlayer
              mediaUrl={sub.reference_media_url}
              label={sub.reference_track?.title || "Reference Recording"}
              sublabel={`${sub.reference_track?.key_detected || ""} ${
                sub.reference_track?.tempo_bpm ? `· ${Math.round(sub.reference_track.tempo_bpm)} BPM` : ""
              }`}
            />
          ) : (
            <p className="text-[13px] text-text-dim py-6 text-center">No reference track attached.</p>
          )}
        </div>
      </div>

      {/* SECTION A: Personal Teacher Feedback (Clearly separated from Automated Musique Assessment) */}
      <div
        className="card space-y-5"
        style={{ borderColor: "rgba(63, 125, 82, 0.38)" }}
      >
        <div className="flex items-center justify-between flex-wrap gap-2">
          <div>
            <p className="card-title !mb-1 !text-[#3F7D52]">Teacher&apos;s Personal Feedback</p>
            <p className="text-[12px] text-text-dim">
              {sub.reviewed_at
                ? `Written personally by ${sub.reviewer_name || "your coach"} on ${new Date(sub.reviewed_at).toLocaleString()}`
                : isStaff
                ? "Pin coaching notes to exact timestamps and publish your overall feedback to the student."
                : "Personal notes from your teacher (separate from Musique's automated scores below)."}
            </p>
          </div>
          <span className="px-2.5 py-0.5 rounded-full text-[11px] font-medium bg-[#3F7D52]/15 text-[#3F7D52] border border-[#3F7D52]/35">
            Personal Teacher Review
          </span>
        </div>

        {/* Overall Teacher Feedback */}
        {isStaff ? (
          <div className="space-y-3">
            <label htmlFor="overall-teacher-feedback" className="input-label">Overall Coaching Summary</label>
            <textarea
              id="overall-teacher-feedback"
              rows={3}
              value={overallFeedback}
              onChange={(e) => {
                setOverallFeedback(e.target.value);
                setReviewSavedMsg("");
              }}
              placeholder="Summarize what the student did well and 1–2 priorities for their next practice take..."
              className="input-field"
            />
            <div className="flex items-center justify-between flex-wrap gap-3">
              <div>
                {reviewSavedMsg && <span className="text-[12px] text-accent">{reviewSavedMsg}</span>}
              </div>
              <button
                type="button"
                onClick={() => saveReviewMutation.mutate(true)}
                disabled={saveReviewMutation.isPending}
                className="btn-primary"
              >
                {saveReviewMutation.isPending
                  ? "Publishing…"
                  : sub.review_status === "reviewed"
                  ? "Update published review"
                  : "Publish feedback to student"}
              </button>
            </div>
          </div>
        ) : (
          <div className="rounded-2xl border border-border-soft bg-[#F3EDE1] p-4">
            <p className="text-[11px] uppercase tracking-wider text-text-soft mb-1.5">Coach&apos;s Overall Note</p>
            {sub.teacher_overall_feedback ? (
              <p className="text-[13px] text-text-primary leading-relaxed whitespace-pre-line">
                {sub.teacher_overall_feedback}
              </p>
            ) : (
              <p className="text-[13px] text-text-dim">
                {sub.review_status === "reviewed"
                  ? "See your teacher's timestamped notes below."
                  : "Your teacher hasn't reviewed this recording yet. In the meantime, you can explore your automated assessment below."}
              </p>
            )}
          </div>
        )}

        {/* Teacher Add Timestamp Comment Composer */}
        {isStaff && (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (commentText.trim()) addCommentMutation.mutate();
            }}
            className="rounded-lg border border-border bg-bg-input p-4 space-y-3"
          >
            <div className="flex items-center justify-between flex-wrap gap-2">
              <p className="text-[12px] font-medium text-text-secondary">Pin a Timestamped Note</p>
              <span className="text-[11px] font-mono text-accent">
                Range: {formatSec(startSec)} – {formatSec(endSec)}
              </span>
            </div>
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
              <div>
                <label htmlFor="comment-start-sec" className="input-label">
                  Start ({formatSec(startSec)})
                </label>
                <input
                  id="comment-start-sec"
                  type="number"
                  step="0.5"
                  min={0}
                  value={startSec}
                  onChange={(e) => setStartSec(Math.max(0, Number(e.target.value)))}
                  className="input-field"
                />
              </div>
              <div>
                <label htmlFor="comment-end-sec" className="input-label">
                  End ({formatSec(endSec)})
                </label>
                <input
                  id="comment-end-sec"
                  type="number"
                  step="0.5"
                  min={0}
                  value={endSec}
                  onChange={(e) => setEndSec(Math.max(startSec, Number(e.target.value)))}
                  className="input-field"
                />
              </div>
              <div className="col-span-2 sm:col-span-1">
                <label htmlFor="comment-cat" className="input-label">Focus Area</label>
                <select id="comment-cat" value={category} onChange={(e) => setCategory(e.target.value)} className="input-field">
                  {COMMENT_CATEGORIES.map((c) => (
                    <option key={c.id} value={c.id}>{c.label}</option>
                  ))}
                </select>
              </div>
            </div>

            <div>
              <label htmlFor="comment-body" className="input-label">
                Coaching Note for {formatSec(startSec)}–{formatSec(endSec)}
              </label>
              <textarea
                id="comment-body"
                rows={2}
                value={commentText}
                onChange={(e) => setCommentText(e.target.value)}
                placeholder="e.g. Pitch drops slightly flat on the long note — engage breath support before the phrase."
                required
                className="input-field"
              />
            </div>

            {/* Optional Voice Feedback */}
            <div>
              <div className="flex items-center gap-3 flex-wrap">
                <button
                  type="button"
                  onClick={() => setShowVoiceRecorder((v) => !v)}
                  className="btn-secondary !py-1.5 !px-3 !text-[11px]"
                >
                  {showVoiceRecorder ? "Hide voice recorder" : "+ Record optional voice note"}
                </button>
                {voiceFile && (
                  <span className="text-[11px] text-accent">
                    Voice note ready: {voiceFile.name}{" "}
                    <button type="button" onClick={() => setVoiceFile(null)} className="text-error ml-1 cursor-pointer">
                      Remove
                    </button>
                  </span>
                )}
              </div>
              {showVoiceRecorder && (
                <div className="mt-3">
                  <AudioRecorder onRecordingComplete={(f) => setVoiceFile(f)} />
                </div>
              )}
            </div>

            {commentError && <p className="text-[12px] text-error">{commentError}</p>}

            <div className="flex justify-end">
              <button type="submit" disabled={addCommentMutation.isPending || !commentText.trim()} className="btn-primary !py-2">
                {addCommentMutation.isPending ? "Saving…" : "Add timestamped note"}
              </button>
            </div>
          </form>
        )}

        {/* Timestamped Comments List */}
        <div>
          <div className="flex items-center justify-between flex-wrap gap-2 mb-3">
            <p className="text-[11px] uppercase tracking-wider text-text-soft">
              Timestamped Notes ({sub.comments.length})
            </p>
            {sub.comments.length > 0 && (
              <span className="text-[11px] text-text-dim">Click a timestamp button to replay that section</span>
            )}
          </div>
          {sub.comments.length === 0 ? (
            <p className="text-[13px] text-text-dim py-4 text-center">
              {isStaff ? "No timestamped notes added yet — play the student's recording and pin notes above." : "No timestamped teacher notes yet."}
            </p>
          ) : (
            <div className="space-y-3">
              {sub.comments.map((c: FeedbackComment) => {
                const isPlayingThis = activeCommentId === c.id;
                return (
                  <div
                    key={c.id}
                    className={`rounded-2xl border p-3.5 space-y-2.5 transition-colors ${
                      isPlayingThis ? "border-accent bg-accent-bg/30" : "border-border-soft bg-[#FBF8F1]"
                    }`}
                  >
                    <div className="flex items-start justify-between gap-3 flex-wrap">
                      <div className="flex items-center gap-2 flex-wrap">
                        <button
                          type="button"
                          onClick={() => triggerPlaySegment(c.start_seconds, c.end_seconds, c.id)}
                          className="px-3 py-1 rounded-full bg-[#3F7D52]/15 border border-[#3F7D52]/40 text-[#3F7D52] font-mono text-[11px] font-medium hover:bg-[#3F7D52] hover:text-[#FFFDF7] transition-colors cursor-pointer"
                        >
                          ▶ Replay {formatSec(c.start_seconds)}–{formatSec(c.end_seconds)}
                        </button>
                        <span className="h-badge capitalize">{c.category}</span>
                        {c.teacher_name && <span className="text-[11px] text-text-faint">{c.teacher_name}</span>}
                      </div>

                      {isStaff && (
                        <div className="flex items-center gap-3 text-[11px]">
                          <button
                            type="button"
                            onClick={() => {
                              setEditingCommentId(c.id);
                              setEditCommentText(c.comment_text);
                            }}
                            className="text-text-soft hover:text-accent cursor-pointer"
                          >
                            Edit
                          </button>
                          <ConfirmButton
                            label="Delete"
                            confirmLabel="Delete?"
                            onConfirm={() => deleteCommentMutation.mutate(c.id)}
                          />
                        </div>
                      )}
                    </div>

                    {editingCommentId === c.id ? (
                      <div className="flex gap-2 flex-wrap">
                        <input
                          type="text"
                          aria-label="Edit comment text"
                          value={editCommentText}
                          onChange={(e) => setEditCommentText(e.target.value)}
                          className="input-field flex-1"
                        />
                        <button
                          type="button"
                          onClick={() => updateCommentMutation.mutate({ cid: c.id, text: editCommentText })}
                          className="btn-primary !py-1.5"
                        >
                          Save
                        </button>
                        <button
                          type="button"
                          onClick={() => setEditingCommentId(null)}
                          className="btn-secondary !py-1.5"
                        >
                          Cancel
                        </button>
                      </div>
                    ) : (
                      <p className="text-[13px] text-text-primary leading-relaxed">{c.comment_text}</p>
                    )}

                    {c.voice_media_url && (
                      <div className="pt-1">
                        <SecureAudioPlayer
                          mediaUrl={c.voice_media_url}
                          label="Teacher voice feedback"
                          compact
                        />
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>

      {/* SECTION B: Automated Reference Comparison (Musique Pipeline) */}
      {sub.prior_attempts && sub.prior_attempts.length > 0 && (
        <div className="card">
          <p className="card-title !mb-2">Previous Attempts on This Assignment</p>
          <div className="flex flex-wrap gap-2">
            {sub.prior_attempts.map((att) => (
              <Link
                key={att.id}
                to={isStaff ? `/reviews/${att.id}` : `/submissions/${att.id}`}
                className="px-3 py-1.5 rounded-full border border-border-soft bg-[#F3EDE1] hover:border-ink text-[12px] text-text-secondary transition-colors"
              >
                Attempt #{att.attempt_number}:{" "}
                <span className="font-semibold text-text-primary">
                  {att.overall_comparison_score != null ? `${att.overall_comparison_score}%` : "--"}
                </span>
              </Link>
            ))}
          </div>
        </div>
      )}

      {sub.status === "analysis_failed" ? (
        <div className="card border-[#D9541E]">
          <p className="card-title !text-error">Automated Analysis Unavailable</p>
          <p className="text-[13px] text-text-secondary">
            {sub.error_message || "Musique couldn't extract automated pitch/rhythm metrics from this file, but you and your teacher can still listen and exchange feedback above."}
          </p>
        </div>
      ) : sub.comparison ? (
        <ComparisonReport
          comparison={sub.comparison}
          comments={sub.comments}
          keyMode={sub.key_mode}
          hasReferenceTrack={Boolean(sub.reference_media_url || sub.reference_track)}
          referenceStatus={sub.reference_track?.analysis_status}
          referenceError={sub.reference_track?.analysis_error}
          onPlaySegment={(start, end) => triggerPlaySegment(start, end)}
          defaultExpandedCharts={true}
          aiAssessment={sub.ai_assessment}
          aiStatus={sub.ai_assessment_status}
          validity={sub.validity}
          attemptDelta={sub.attempt_delta}
          showTeacherInsights={isStaff}
          onGenerateAi={() => generateAiMutation.mutate(false)}
          onRegenerateAi={() => generateAiMutation.mutate(true)}
          onCheckAiStatus={() => {
            resetPollingTimeout();
            void refetchSubmission();
          }}
          isRegeneratingAi={generateAiMutation.isPending}
          pollTimedOutAi={aiPollTimedOut}
          networkErrorAi={isSubError || generateAiMutation.isError}
        />
      ) : sub.analysis_result ? (
        <div className="space-y-5">
          <div className="card space-y-5">
            <div className="flex items-center justify-between flex-wrap gap-2">
              <p className="card-title !mb-0">Automated Musique Assessment</p>
              <span className="h-badge">Automated Analysis</span>
            </div>
            <AssessmentScoreGrid
              overallScore={sub.analysis_result.overall_score}
              pitchScore={sub.analysis_result.pitch_score}
              rhythmScore={sub.analysis_result.rhythm_score}
              tempoScore={sub.analysis_result.tempo_score}
              size={115}
            />
            <AutomatedAssessmentInsights
              aiAssessment={sub.ai_assessment}
              aiStatus={sub.ai_assessment_status}
              validity={sub.validity}
              attemptDelta={sub.attempt_delta}
              showTeacherInsights={isStaff}
              onPlaySegment={(start, end) => triggerPlaySegment(start, end)}
              onGenerate={() => generateAiMutation.mutate(false)}
              onRegenerate={() => generateAiMutation.mutate(true)}
              onCheckStatus={() => {
                resetPollingTimeout();
                void refetchSubmission();
              }}
              isRegenerating={generateAiMutation.isPending}
              pollTimedOut={aiPollTimedOut}
              networkError={isSubError || generateAiMutation.isError}
            />
            {!sub.ai_assessment?.performance_explanation && (
              <p className="text-[13px] text-text-dim">{sub.analysis_result.feedback_beginner}</p>
            )}
          </div>
          <PitchWaveformVisualisation
            mode="solo"
            defaultExpanded={true}
            hasReferenceTrack={Boolean(sub.reference_media_url || sub.reference_track)}
            referenceStatus={sub.reference_track?.analysis_status}
            referenceError={sub.reference_track?.analysis_error}
            pitchData={sub.analysis_result.pitch_data}
            waveformData={sub.analysis_result.waveform_data}
            mistakes={sub.analysis_result.mistakes}
            observations={sub.ai_assessment?.timestamp_observations || []}
            onSeekStudent={(sec) => triggerPlaySegment(sec)}
            duration={sub.analysis_result.duration_seconds || 0}
          />
        </div>
      ) : null}
    </motion.div>
  );
}
