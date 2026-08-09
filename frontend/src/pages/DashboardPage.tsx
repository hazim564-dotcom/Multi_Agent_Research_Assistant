import { useState, type FormEvent } from "react";
import { api } from "../api/client";
import { AgentStatusFeed } from "../components/AgentStatusFeed";
import { ReportView } from "../components/ReportView";
import { useResearchSocket } from "../hooks/useResearchSocket";
import type { ResearchSession } from "../types";

export function DashboardPage() {
  const [topic, setTopic] = useState("");
  const [isStarting, setIsStarting] = useState(false);
  const [startError, setStartError] = useState("");
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [continueConversation, setContinueConversation] = useState(true);
  const [isDownloading, setIsDownloading] = useState(false);
  const [lastTopic, setLastTopic] = useState<string | null>(null);

  const { steps, isRunning, outcome, error, connect } = useResearchSocket();

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!topic.trim() || isRunning) return;

    setStartError("");
    setIsStarting(true);
    try {
      const res = await api.post<ResearchSession>("/research", {
        topic,
        conversation_id: continueConversation ? conversationId : null,
      });
      setSessionId(res.data.id);
      setConversationId(res.data.thread_id);
      setLastTopic(topic);
      connect(res.data.id);
      setTopic("");
    } catch {
      setStartError("Couldn't start research. Please try again.");
    } finally {
      setIsStarting(false);
    }
  };

  const handleDownloadPdf = async () => {
    if (!sessionId) return;
    setIsDownloading(true);
    try {
      const res = await api.get(`/history/${sessionId}/pdf`, { responseType: "blob" });
      const url = window.URL.createObjectURL(new Blob([res.data], { type: "application/pdf" }));
      const link = document.createElement("a");
      link.href = url;
      link.download = `report_${sessionId}.pdf`;
      link.click();
      window.URL.revokeObjectURL(url);
    } finally {
      setIsDownloading(false);
    }
  };

  return (
    <div className="dashboard">
      <div className="panel">
        <h2>Research Topic</h2>
        <form className="topic-form" onSubmit={handleSubmit}>
          <textarea
            placeholder="e.g. Impact of quantum computing on cybersecurity"
            value={topic}
            onChange={(e) => setTopic(e.target.value)}
            disabled={isRunning}
          />

          {conversationId && (
            <label className="conversation-toggle">
              <input
                type="checkbox"
                checked={continueConversation}
                onChange={(e) => setContinueConversation(e.target.checked)}
                disabled={isRunning}
              />
              <span>
                Continue previous conversation{lastTopic ? ` ("${lastTopic}")` : ""} — lets you ask follow-ups like
                "compare it with classical computing" with earlier research remembered.
              </span>
            </label>
          )}

          {startError && <div className="form-error">{startError}</div>}

          <button className="btn btn-primary" type="submit" disabled={isStarting || isRunning} style={{ marginTop: 12 }}>
            {isRunning ? "Agents working..." : isStarting ? "Starting..." : "Start Research"}
          </button>
        </form>
      </div>

      <div className="panel">
        <h2>Live Agent Activity</h2>
        <AgentStatusFeed steps={steps} isRunning={isRunning} />
        {error && <div className="form-error" style={{ marginTop: 12 }}>{error}</div>}
      </div>

      <div className="panel report-panel">
        <h2>Report</h2>
        <ReportView
          draft={outcome?.report ?? ""}
          sources={outcome?.sources ?? []}
          onDownloadPdf={outcome ? handleDownloadPdf : undefined}
          isDownloading={isDownloading}
        />
      </div>
    </div>
  );
}
