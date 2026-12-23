import { useEffect, useRef, useState } from "react";

export const AI_ACTIVE_POLL_INTERVAL_MS = 1500;
export const AI_POLL_TIMEOUT_MS = 45_000;

export function isAiActiveStatus(status?: string | null): boolean {
  return status === "queued" || status === "processing" || status === "pending";
}

interface UseAiPollingStateOptions {
  targetKey?: string | null;
  status?: string | null;
  isError?: boolean;
  timeoutMs?: number;
  onTimeout?: () => void;
}

/**
 * Controls bounded frontend polling for genuinely active (`queued` / `processing`) AI jobs.
 * Automatically stops on terminal states, network errors, timeouts, or component unmount.
 */
export function useAiPollingState({
  targetKey,
  status,
  isError = false,
  timeoutMs = AI_POLL_TIMEOUT_MS,
  onTimeout,
}: UseAiPollingStateOptions) {
  const [pollTimedOut, setPollTimedOut] = useState(false);
  const activeSinceRef = useRef<number | null>(null);
  const onTimeoutRef = useRef(onTimeout);
  onTimeoutRef.current = onTimeout;

  const isActive = isAiActiveStatus(status);

  useEffect(() => {
    setPollTimedOut(false);
    activeSinceRef.current = null;
  }, [targetKey]);

  useEffect(() => {
    if (!isActive || isError) {
      activeSinceRef.current = null;
      if (!isActive) {
        setPollTimedOut(false);
      }
      return;
    }

    if (activeSinceRef.current == null) {
      activeSinceRef.current = Date.now();
    }

    const elapsed = Date.now() - activeSinceRef.current;
    const remaining = Math.max(0, timeoutMs - elapsed);
    const timer = window.setTimeout(() => {
      setPollTimedOut(true);
      onTimeoutRef.current?.();
    }, remaining);

    return () => {
      window.clearTimeout(timer);
    };
  }, [isActive, isError, timeoutMs]);

  const resetPollingTimeout = () => {
    activeSinceRef.current = Date.now();
    setPollTimedOut(false);
  };

  const shouldPoll = isActive && !pollTimedOut && !isError;

  return {
    isActive,
    pollTimedOut,
    shouldPoll,
    refetchIntervalMs: shouldPoll ? AI_ACTIVE_POLL_INTERVAL_MS : (false as const),
    resetPollingTimeout,
  };
}
