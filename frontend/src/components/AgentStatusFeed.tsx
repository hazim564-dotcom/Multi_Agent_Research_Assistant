import type { AgentStepEvent } from "../types";

const AGENT_ICON: Record<string, string> = {
  supervisor: "S",
  researcher: "R",
  writer: "W",
  fact_checker: "F",
  critiquer: "C",
};

function StepCard({ step, index }: { step: AgentStepEvent; index: number }) {
  const isLoopBack = step.node === "fact_checker" && step.detail.fact_check_verdict === "NEEDS_RESEARCH";

  return (
    <div className="agent-step">
      <div className="agent-step-head">
        <span className={`agent-badge badge-${step.node}`}>{AGENT_ICON[step.node] ?? "•"}</span>
        <span>{step.label}</span>
        {isLoopBack && <span className="pill pill-loop">unsupported claim → re-researching</span>}
      </div>
      {step.detail.task && <div className="agent-step-detail">→ {step.detail.task}</div>}
      {step.node === "critiquer" && step.detail.critique_notes && (
        <div className="agent-step-detail">{step.detail.critique_notes}</div>
      )}
      <div className="agent-step-detail" style={{ opacity: 0.5, marginTop: 4 }}>
        step {index + 1}
      </div>
    </div>
  );
}

export function AgentStatusFeed({ steps, isRunning }: { steps: AgentStepEvent[]; isRunning: boolean }) {
  if (steps.length === 0 && !isRunning) {
    return <div className="empty-state">Start a research topic to see the agent team work in real time.</div>;
  }

  return (
    <div className="agent-feed">
      {steps.map((step, i) => (
        <StepCard key={i} step={step} index={i} />
      ))}
      {isRunning && (
        <div className="agent-step" style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <span className="spinner" />
          <span style={{ fontSize: 13, color: "var(--text-muted)" }}>Working...</span>
        </div>
      )}
    </div>
  );
}
