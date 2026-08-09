import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import type { Source } from "../types";

interface ReportViewProps {
  draft: string;
  sources: Source[];
  factCheckNotes?: string;
  onDownloadPdf?: () => void;
  isDownloading?: boolean;
}

export function ReportView({ draft, sources, factCheckNotes, onDownloadPdf, isDownloading }: ReportViewProps) {
  if (!draft) {
    return <div className="report-empty">The verified report will appear here once the agents finish.</div>;
  }

  return (
    <div>
      <div className="report-actions">
        {onDownloadPdf && (
          <button className="btn btn-secondary" onClick={onDownloadPdf} disabled={isDownloading}>
            {isDownloading ? "Preparing PDF..." : "Export to PDF"}
          </button>
        )}
      </div>

      {factCheckNotes && (
        <div
          className="pill"
          style={{
            marginBottom: 16,
            background: factCheckNotes.startsWith("APPROVED") ? "var(--success-soft)" : "var(--warning-soft)",
            color: factCheckNotes.startsWith("APPROVED") ? "var(--success)" : "var(--warning)",
          }}
        >
          {factCheckNotes.startsWith("APPROVED") ? "Fact-checked" : "Fact-check caveats"}
        </div>
      )}

      <div className="report-body">
        <ReactMarkdown remarkPlugins={[remarkGfm]}>{draft}</ReactMarkdown>
      </div>

      {sources.length > 0 && (
        <div className="citations">
          <h2>Sources</h2>
          <ul>
            {sources.map((s, i) => (
              <li className="citation-item" key={i}>
                <a href={s.url} target="_blank" rel="noreferrer">
                  {s.title || "Untitled"}
                </a>
                <span className="citation-type">{s.source_type}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
