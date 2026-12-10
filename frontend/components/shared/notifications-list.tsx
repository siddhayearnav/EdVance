"use client";
import Link from "next/link";
import { Bell, CheckCheck } from "lucide-react";
import { toast } from "sonner";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { EmptyState, LoadingBlock, PageHeader } from "@/components/common";
import { useApi } from "@/hooks/use-api";
import { api, errorMessage } from "@/lib/api";
import { cn, datetime } from "@/lib/utils";
import type { Notification } from "@/types";

const CAT: Record<string, "warning" | "success" | "info" | "danger"> = { action_required: "warning", success: "success", info: "info", warning: "danger" };

export function NotificationsList() {
  const { data, loading, reload } = useApi<{ items: Notification[]; unread: number }>("/notifications?limit=100");
  async function markAll() {
    try {
      await api.post("/notifications/read-all");
      reload();
    } catch (e) {
      toast.error(errorMessage(e));
    }
  }
  async function markOne(n: Notification) {
    if (n.is_read) return;
    await api.post(`/notifications/${n.id}/read`).catch(() => {});
    reload();
  }
  return (
    <>
      <PageHeader title="Notifications" description={data ? `${data.unread} unread` : undefined}
        actions={<Button variant="outline" onClick={markAll} disabled={!data?.unread}><CheckCheck /> Mark all as read</Button>} />
      <Card>
        {loading && !data ? <LoadingBlock /> : !data?.items.length ? <EmptyState icon={Bell} title="No notifications yet" description="Updates about your applications will appear here." /> : (
          <ul className="divide-y">
            {data.items.map((n) => (
              <li key={n.id} className={cn("flex gap-3 px-5 py-4", !n.is_read && "bg-accent/40")} onClick={() => markOne(n)}>
                <span className={cn("mt-1.5 size-2 shrink-0 rounded-full", n.is_read ? "bg-transparent" : "bg-primary")} />
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <p className="font-medium">{n.title}</p>
                    <Badge variant={CAT[n.category] || "info"} className="capitalize">{n.category.replace("_", " ")}</Badge>
                  </div>
                  <p className="mt-0.5 text-sm text-muted-foreground">{n.message}</p>
                  <div className="mt-1 flex items-center gap-3 text-xs text-muted-foreground">
                    <span>{datetime(n.created_at)}</span>
                    {n.link && <Link href={n.link} className="font-medium text-primary hover:underline">Open</Link>}
                  </div>
                </div>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </>
  );
}
