import { useCallback, useRef, useState } from "react";
import { TOKEN_STORAGE_KEY, WS_URL } from "../api/client";
import type { AgentStepEvent, ResearchEvent, Source } from "../types";

export interface ResearchOutcome {
  report: string;
  sources: Source[];
}

export function useResearchSocket() {
  const [steps, setSteps] = useState<AgentStepEvent[]>([]);
  const [isRunning, setIsRunning] = useState(false);
  const [outcome, setOutcome] = useState<ResearchOutcome | null>(null);
  const [error, setError] = useState<string | null>(null);
  const socketRef = useRef<WebSocket | null>(null);

  const reset = useCallback(() => {
    setSteps([]);
    setOutcome(null);
    setError(null);
  }, []);

  const connect = useCallback((sessionId: string) => {
    reset();
    setIsRunning(true);

    const token = localStorage.getItem(TOKEN_STORAGE_KEY);
    const socket = new WebSocket(`${WS_URL}/research/ws/${sessionId}?token=${encodeURIComponent(token || "")}`);
    socketRef.current = socket;

    socket.onmessage = (event) => {
      const data: ResearchEvent = JSON.parse(event.data);

      if (data.type === "agent_step") {
        setSteps((prev) => [...prev, data]);
      } else if (data.type === "done") {
        setOutcome({ report: data.report, sources: data.sources });
        setIsRunning(false);
      } else if (data.type === "error") {
        setError(data.message);
        setIsRunning(false);
      } else if (data.type === "closed") {
        setIsRunning(false);
      }
      // "ping"/"timeout" are keep-alives - nothing to do.
    };

    socket.onerror = () => {
      setError("Connection to the research stream was lost.");
      setIsRunning(false);
    };

    socket.onclose = () => {
      setIsRunning(false);
    };
  }, [reset]);

  const disconnect = useCallback(() => {
    socketRef.current?.close();
    socketRef.current = null;
  }, []);

  return { steps, isRunning, outcome, error, connect, disconnect, reset };
}
