import { useEffect, useRef, useState } from "react";
import { fetchAuthenticatedMediaUrl } from "../lib/api";

export interface AudioMarker {
  start: number;
  end?: number;
  label?: string;
  color?: string;
}

interface SecureAudioPlayerProps {
  mediaUrl: string;
  label?: string;
  sublabel?: string;
  seekRequest?: { start: number; end?: number; nonce: number } | null;
  markers?: AudioMarker[];
  selectableRange?: { start: number; end: number };
  onRangeChange?: (start: number, end: number) => void;
  compact?: boolean;
}

export function formatSec(sec: number): string {
  if (!isFinite(sec) || sec < 0) return "0:00";
  const m = Math.floor(sec / 60);
  const s = Math.floor(sec % 60);
  return `${m}:${s.toString().padStart(2, "0")}`;
}

export default function SecureAudioPlayer({
  mediaUrl,
  label,
  sublabel,
  seekRequest,
  markers = [],
  selectableRange,
  onRangeChange,
  compact = false,
}: SecureAudioPlayerProps) {
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const [blobUrl, setBlobUrl] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [playing, setPlaying] = useState(false);
  const [currentTime, setCurrentTime] = useState(0);
  const [duration, setDuration] = useState(0);
  const [rate, setRate] = useState<number>(1);
  const stopAtRef = useRef<number | null>(null);

  useEffect(() => {
    let active = true;
    let createdUrl: string | null = null;
    setLoading(true);
    setError("");
    setPlaying(false);
    setCurrentTime(0);

    fetchAuthenticatedMediaUrl(mediaUrl)
      .then((url) => {
        if (!active) {
          URL.revokeObjectURL(url);
          return;
        }
        createdUrl = url;
        setBlobUrl(url);
        setLoading(false);
      })
      .catch(() => {
        if (active) {
          setError("Unable to load audio");
          setLoading(false);
        }
      });

    return () => {
      active = false;
      if (createdUrl) URL.revokeObjectURL(createdUrl);
    };
  }, [mediaUrl]);

  useEffect(() => {
    if (!seekRequest || !audioRef.current || !blobUrl) return;
    const audio = audioRef.current;
    audio.currentTime = Math.max(0, seekRequest.start);
    stopAtRef.current =
      seekRequest.end != null && seekRequest.end > seekRequest.start
        ? seekRequest.end
        : null;
    audio
      .play()
      .then(() => setPlaying(true))
      .catch(() => {});
  }, [seekRequest, blobUrl]);

  const togglePlay = () => {
    const audio = audioRef.current;
    if (!audio || !blobUrl) return;
    stopAtRef.current = null;
    if (audio.paused) {
      audio.play().then(() => setPlaying(true)).catch(() => {});
    } else {
      audio.pause();
      setPlaying(false);
    }
  };

  const handleSeekBarClick = (e: React.MouseEvent<HTMLDivElement>) => {
    const audio = audioRef.current;
    if (!audio || duration <= 0) return;
    const rect = e.currentTarget.getBoundingClientRect();
    const ratio = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
    const targetTime = ratio * duration;
    audio.currentTime = targetTime;
    setCurrentTime(targetTime);
    stopAtRef.current = null;
  };

  const cycleRate = () => {
    const next = rate === 1 ? 0.75 : rate === 0.75 ? 1.25 : 1;
    setRate(next);
    if (audioRef.current) audioRef.current.playbackRate = next;
  };

  if (error) {
    return (
      <div className="rounded-2xl px-4 py-3 border border-[#D9541E]/40 bg-[#D9541E]/10 text-[12px] text-error">
        {error}
      </div>
    );
  }

  const pct = duration > 0 ? Math.min(100, (currentTime / duration) * 100) : 0;

  return (
    <div className={`rounded-lg border border-border bg-bg-input ${compact ? "p-3" : "p-4"}`}>
      {blobUrl && (
        <audio
          ref={audioRef}
          src={blobUrl}
          preload="metadata"
          onLoadedMetadata={(e) => {
            const d = e.currentTarget.duration;
            if (isFinite(d)) setDuration(d);
            e.currentTarget.playbackRate = rate;
          }}
          onTimeUpdate={(e) => {
            const t = e.currentTarget.currentTime;
            setCurrentTime(t);
            if (stopAtRef.current !== null && t >= stopAtRef.current) {
              e.currentTarget.pause();
              setPlaying(false);
              stopAtRef.current = null;
            }
          }}
          onEnded={() => {
            setPlaying(false);
            stopAtRef.current = null;
          }}
        />
      )}

      {(label || sublabel) && (
        <div className="flex items-center justify-between gap-2 mb-2.5">
          <div className="min-w-0">
            {label && <p className="text-[12px] font-medium text-text-secondary truncate">{label}</p>}
            {sublabel && <p className="text-[11px] text-text-faint truncate">{sublabel}</p>}
          </div>
          <span className="text-[11px] text-text-muted tabular-nums shrink-0">
            {formatSec(currentTime)} / {formatSec(duration)}
          </span>
        </div>
      )}

      <div className="flex items-center gap-3">
        <button
          type="button"
          onClick={togglePlay}
          disabled={loading || !blobUrl}
          aria-label={playing ? "Pause" : "Play"}
          className="w-9 h-9 rounded-full flex items-center justify-center shrink-0 transition-colors cursor-pointer disabled:opacity-40"
          style={{ background: "#141414", color: "#FFFDF7" }}
        >
          {loading ? (
            <svg className="w-4 h-4 animate-spin" viewBox="0 0 24 24" fill="none">
              <circle cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="2.5" opacity="0.25" />
              <path d="M12 2a10 10 0 0 1 10 10" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" />
            </svg>
          ) : playing ? (
            <svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor">
              <rect x="6" y="4" width="4" height="16" rx="1" />
              <rect x="14" y="4" width="4" height="16" rx="1" />
            </svg>
          ) : (
            <svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor" className="ml-0.5">
              <polygon points="5 3 19 12 5 21 5 3" />
            </svg>
          )}
        </button>

        {/* Timeline */}
        <div className="flex-1">
          <div
            role="slider"
            tabIndex={0}
            aria-label={label ? `${label} playback timeline` : "Audio playback timeline"}
            aria-valuemin={0}
            aria-valuemax={Math.round(duration)}
            aria-valuenow={Math.round(currentTime)}
            onClick={handleSeekBarClick}
            onKeyDown={(e) => {
              const audio = audioRef.current;
              if (!audio || duration <= 0) return;
              if (e.key === "ArrowRight") {
                e.preventDefault();
                const t = Math.min(duration, audio.currentTime + 5);
                audio.currentTime = t;
                setCurrentTime(t);
              } else if (e.key === "ArrowLeft") {
                e.preventDefault();
                const t = Math.max(0, audio.currentTime - 5);
                audio.currentTime = t;
                setCurrentTime(t);
              } else if (e.key === " ") {
                e.preventDefault();
                togglePlay();
              }
            }}
            className="relative h-2.5 bg-[#F3EDE1] rounded-full cursor-pointer overflow-hidden border border-border-hover"
          >
            {/* Selected range highlight (for teacher feedback) */}
            {selectableRange && duration > 0 && (
              <div
                className="absolute top-0 bottom-0 opacity-45"
                style={{
                  left: `${(selectableRange.start / duration) * 100}%`,
                  width: `${Math.max(1, ((selectableRange.end - selectableRange.start) / duration) * 100)}%`,
                  background: "#2A2A2A",
                }}
              />
            )}

            {/* Markers */}
            {duration > 0 &&
              markers.map((m, idx) => {
                const left = (m.start / duration) * 100;
                const width = m.end && m.end > m.start ? ((m.end - m.start) / duration) * 100 : 1.2;
                return (
                  <div
                    key={idx}
                    title={m.label}
                    className="absolute top-0 bottom-0 opacity-80"
                    style={{
                      left: `${left}%`,
                      width: `${Math.max(0.8, width)}%`,
                      background: m.color || "#D9541E",
                    }}
                  />
                );
              })}

            {/* Playhead progress */}
            <div
              className="h-full rounded-full transition-[width] duration-75"
              style={{ width: `${pct}%`, background: "#3F7D52" }}
            />
          </div>
          {!label && !sublabel && (
            <div className="flex justify-between mt-1 text-[10px] text-text-faint tabular-nums">
              <span>{formatSec(currentTime)}</span>
              <span>{formatSec(duration)}</span>
            </div>
          )}
        </div>

        <button
          type="button"
          onClick={cycleRate}
          aria-label={`Playback speed ${rate}x, click to change`}
          className="px-2 py-1 rounded text-[11px] border border-border text-text-soft hover:text-accent hover:border-accent transition-colors cursor-pointer shrink-0 tabular-nums"
          title="Playback speed"
        >
          {rate}x
        </button>
      </div>

      {onRangeChange && (
        <div className="flex flex-wrap items-center gap-2 mt-3 pt-2.5 border-t border-border-soft">
          <span className="text-[11px] text-text-dim">Select section while listening:</span>
          <button
            type="button"
            onClick={() =>
              onRangeChange(
                Math.round(currentTime * 10) / 10,
                Math.max(
                  Math.round(currentTime * 10) / 10 + 2,
                  selectableRange?.end ?? Math.round(currentTime * 10) / 10 + 3
                )
              )
            }
            className="btn-secondary !py-1 !px-2.5 !text-[11px]"
          >
            Set Start ({formatSec(currentTime)})
          </button>
          <button
            type="button"
            onClick={() =>
              onRangeChange(
                Math.min(selectableRange?.start ?? 0, Math.round(currentTime * 10) / 10),
                Math.round(currentTime * 10) / 10
              )
            }
            className="btn-secondary !py-1 !px-2.5 !text-[11px]"
          >
            Set End ({formatSec(currentTime)})
          </button>
          {selectableRange && (
            <span className="text-[11px] text-accent font-mono ml-auto">
              Selected: {formatSec(selectableRange.start)}–{formatSec(selectableRange.end)}
            </span>
          )}
        </div>
      )}
    </div>
  );
}
