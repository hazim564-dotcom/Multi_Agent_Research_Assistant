export interface Source {
  title: string;
  url: string;
  content: string;
  source_type: "web" | "arxiv" | "wikipedia" | string;
}

export interface ResearchSession {
  id: string;
  thread_id: string;
  topic: string;
  status: "running" | "completed" | "failed";
  draft: string;
  sources: Source[];
  fact_check_notes: string;
  critique_notes: string;
  revision_number: number;
  error?: string | null;
  created_at: string;
  completed_at?: string | null;
}

export interface ResearchSessionSummary {
  id: string;
  thread_id: string;
  topic: string;
  status: "running" | "completed" | "failed";
  created_at: string;
}

export type AgentNode = "supervisor" | "researcher" | "writer" | "fact_checker" | "critiquer";

export interface AgentStepEvent {
  type: "agent_step";
  node: AgentNode;
  label: string;
  detail: {
    next_step?: string | null;
    task?: string | null;
    fact_check_verdict?: string | null;
    critique_notes?: string | null;
  };
}

export interface DoneEvent {
  type: "done";
  report: string;
  sources: Source[];
}

export interface ErrorEvent {
  type: "error";
  message: string;
}

export type PingEvent = { type: "ping" | "closed" | "timeout" };

export type ResearchEvent = AgentStepEvent | DoneEvent | ErrorEvent | PingEvent;
