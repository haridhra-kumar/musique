import { useQuery } from "@tanstack/react-query";
import { Link, useNavigate } from "@/lib/router-compat";
import { motion } from "framer-motion";
import { userApi } from "../lib/api";

interface HistoryItem {
  id: string;
  created_at: string;
  overall_score: number;
  pitch_score: number;
  rhythm_score: number;
  tempo_score: number;
  duration_seconds: number;
  file_name: string;
}

export default function MyRecordings() {
  const navigate = useNavigate();
  const { data: history = [], isLoading } = useQuery<HistoryItem[]>({
    queryKey: ["history"],
    queryFn: async () => (await userApi.history()).data,
  });

  const scored = history.filter((h) => h.overall_score != null);

  return (
    <motion.div initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.35 }}>
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4 mb-7">
        <div>
          <h1 className="page-title">My Recordings</h1>
          <p className="page-sub">
            Your personal Musique practice recordings and automated assessments. These belong permanently to your account.
          </p>
        </div>
        <div className="flex items-center gap-2.5">
          <Link to="/progress">
            <button className="btn-secondary">Progress</button>
          </Link>
          <Link to="/upload">
            <button className="btn-primary">New recording</button>
          </Link>
        </div>
      </div>

      {isLoading ? (
        <div className="space-y-2">
          {[1, 2, 3].map((i) => <div key={i} className="card h-16 animate-pulse" />)}
        </div>
      ) : scored.length === 0 ? (
        <div className="card !p-12 text-center">
          <p className="text-[13px] text-text-dim mb-4">You haven&apos;t recorded or uploaded any personal sessions yet.</p>
          <Link to="/upload">
            <button className="btn-primary">Record or upload now</button>
          </Link>
        </div>
      ) : (
        <div className="card">
          {scored.map((item) => (
            <div
              key={item.id}
              onClick={() => navigate(`/results/${item.id}`)}
              className="history-item !py-3"
            >
              <div className="min-w-0">
                <p className="h-title truncate">{item.file_name}</p>
                <p className="h-meta">
                  {new Date(item.created_at).toLocaleDateString("en-US", {
                    month: "short",
                    day: "numeric",
                    year: "numeric",
                  })}{" "}
                  · Pitch {Math.round(item.pitch_score || 0)}% · Rhythm {Math.round(item.rhythm_score || 0)}% · Tempo{" "}
                  {Math.round(item.tempo_score || 0)}%
                </p>
              </div>
              <span className="h-score great">{Math.round(item.overall_score || 0)}%</span>
              <span className="h-badge">View analysis</span>
            </div>
          ))}
        </div>
      )}
    </motion.div>
  );
}
