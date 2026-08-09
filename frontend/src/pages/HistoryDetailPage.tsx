import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api } from "../api/client";
import { ReportView } from "../components/ReportView";
import type { ResearchSession } from "../types";

export function HistoryDetailPage() {
  const { id } = useParams<{ id: string }>();
  const [session, setSession] = useState<ResearchSession | null>(null);
  const [isDownloading, setIsDownloading] = useState(false);

  useEffect(() => {
    if (!id) return;
    api.get<ResearchSession>(`/history/${id}`).then((res) => setSession(res.data));
  }, [id]);

  const handleDownloadPdf = async () => {
    if (!id) return;
    setIsDownloading(true);
    try {
      const res = await api.get(`/history/${id}/pdf`, { responseType: "blob" });
      const url = window.URL.createObjectURL(new Blob([res.data], { type: "application/pdf" }));
      const link = document.createElement("a");
      link.href = url;
      link.download = `report_${id}.pdf`;
      link.click();
      window.URL.revokeObjectURL(url);
    } finally {
      setIsDownloading(false);
    }
  };

  if (!session) return <div className="history-detail empty-state">Loading...</div>;

  return (
    <div className="history-detail">
      <div className="history-detail-head">
        <div>
          <h1 style={{ fontSize: 20, margin: 0 }}>{session.topic}</h1>
          <div className="history-row-date">{new Date(session.created_at).toLocaleString()}</div>
        </div>
        <Link className="btn btn-secondary" to="/history">
          Back to history
        </Link>
      </div>

      {session.status !== "completed" ? (
        <div className="empty-state">
          This session is {session.status}
          {session.status === "failed" && session.error ? `: ${session.error}` : "."}
        </div>
      ) : (
        <ReportView
          draft={session.draft}
          sources={session.sources}
          factCheckNotes={session.fact_check_notes}
          onDownloadPdf={handleDownloadPdf}
          isDownloading={isDownloading}
        />
      )}
    </div>
  );
}
