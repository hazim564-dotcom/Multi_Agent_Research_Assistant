import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import type { ResearchSessionSummary } from "../types";

const STATUS_LABEL: Record<string, string> = {
  running: "Running",
  completed: "Completed",
  failed: "Failed",
};

export function HistoryPage() {
  const [sessions, setSessions] = useState<ResearchSessionSummary[] | null>(null);

  useEffect(() => {
    api.get<ResearchSessionSummary[]>("/history").then((res) => setSessions(res.data));
  }, []);

  return (
    <div className="history-list">
      <h1>Past Research</h1>

      {sessions === null && <div className="empty-state">Loading...</div>}
      {sessions?.length === 0 && <div className="empty-state">No research sessions yet - start one from the dashboard.</div>}

      {sessions?.map((s) => (
        <Link className="history-row" to={`/history/${s.id}`} key={s.id}>
          <div>
            <div className="history-row-topic">{s.topic}</div>
            <div className="history-row-date">{new Date(s.created_at).toLocaleString()}</div>
          </div>
          <span className={`pill pill-${s.status}`}>{STATUS_LABEL[s.status] ?? s.status}</span>
        </Link>
      ))}
    </div>
  );
}
