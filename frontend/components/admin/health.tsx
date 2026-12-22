"use client";
import { CheckCircle2, CircleAlert, XCircle } from "lucide-react";
import { Badge } from "@/components/ui/badge";

export interface SystemHealth {
  checked_at: string;
  environment: string;
  qc_execution_mode: string;
  database: { status: string; size?: string; error?: string };
  redis: { status: string; queue_length?: number; error?: string };
  workers: { status: string; count?: number; names?: string[]; error?: string };
  ocr: { status: string; engine: string; tesseract?: string; error?: string };
  qc_last_24h: { runs: number; completed: number; in_progress: number; pipeline_failures: number; avg_seconds: number | null; max_seconds: number | null };
  documents: { versions: number; failed: number; pending: number; stored_bytes: number };
  users: Record<string, number>;
  active_sessions: number;
}

export function HealthBadge({ status }: { status: string }) {
  if (status === "ok") return <Badge variant="success"><CheckCircle2 className="size-3" /> Healthy</Badge>;
  if (status === "none_responding") return <Badge variant="warning"><CircleAlert className="size-3" /> No workers</Badge>;
  if (status === "not_used") return <Badge variant="neutral">Not used</Badge>;
  return <Badge variant="danger"><XCircle className="size-3" /> Error</Badge>;
}
