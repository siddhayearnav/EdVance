"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import {
  Activity, BarChart3, Bell, BookCheck, ClipboardCheck, ClipboardList, FileCheck2, FileText, Gavel, LayoutDashboard, ListChecks, LogOut,
  ChevronDown, ChevronRight, Menu, Package, ScrollText, Settings2, ShieldCheck, UserCog, Users, UserRound, Workflow, Scale, Inbox,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { Logo } from "@/components/logo";
import { Button } from "@/components/ui/button";
import { Sheet } from "@/components/ui/dialog";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuLabel, DropdownMenuSeparator, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { homeFor, useAuth } from "@/lib/auth";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";
import type { Role } from "@/types";

type NavItem = { href: string; label: string; icon: LucideIcon; exact?: boolean };

const NAV: Record<Role, { section?: string; items: NavItem[] }[]> = {
  student: [
    { items: [
      { href: "/student", label: "Overview", icon: LayoutDashboard, exact: true },
      { href: "/student/applications/new", label: "New application", icon: FileText },
      { href: "/student/applications", label: "My applications", icon: ClipboardList, exact: true },
      { href: "/student/notifications", label: "Notifications", icon: Bell },
      { href: "/student/profile", label: "Profile settings", icon: UserRound },
    ] },
  ],
  loan_manager: [
    { items: [
      { href: "/manager", label: "Overview", icon: LayoutDashboard, exact: true },
      { href: "/manager/applications", label: "All applications", icon: ClipboardList },
      { href: "/manager/queue", label: "Manual review queue", icon: Inbox },
    ] },
    { section: "Assessment", items: [
      { href: "/manager/verification", label: "Document verification", icon: FileCheck2 },
      { href: "/manager/qc-reports", label: "Quality-check reports", icon: ClipboardCheck },
      { href: "/manager/eligibility", label: "Eligibility assessments", icon: Scale },
      { href: "/manager/decisions", label: "Decisions", icon: Gavel },
    ] },
    { section: "Insights", items: [{ href: "/manager/analytics", label: "Analytics", icon: BarChart3 }] },
  ],
  admin: [
    { items: [
      { href: "/admin", label: "Overview", icon: LayoutDashboard, exact: true },
      { href: "/admin/applications", label: "Applications", icon: ClipboardList },
      { href: "/admin/users", label: "Users", icon: Users },
      { href: "/admin/managers", label: "Loan managers", icon: UserCog },
      { href: "/admin/assignments", label: "Assignments", icon: Workflow },
    ] },
    { section: "Configuration", items: [
      { href: "/admin/checklist", label: "Document checklist", icon: ListChecks },
      { href: "/admin/rules", label: "Validation rules", icon: BookCheck },
      { href: "/admin/products", label: "Loan products", icon: Package },
    ] },
    { section: "Operations", items: [
      { href: "/admin/analytics", label: "Analytics", icon: BarChart3 },
      { href: "/admin/audit-logs", label: "Audit logs", icon: ScrollText },
      { href: "/admin/monitoring", label: "System monitoring", icon: Activity },
    ] },
  ],
};

const ROLE_LABEL: Record<Role, string> = { student: "Student", loan_manager: "Loan manager", admin: "Administrator" };
const WORKSPACE_LABEL: Record<Role, string> = { student: "My workspace", loan_manager: "Loan desk", admin: "Administration" };

function isActive(path: string, item: NavItem) {
  return item.exact ? path === item.href : path === item.href || path.startsWith(item.href + "/");
}

/** The label of the deepest nav item matching the current path, for the header breadcrumb. */
function currentLabel(role: Role, path: string) {
  const items = NAV[role].flatMap((g) => g.items).filter((i) => isActive(path, i) || path.startsWith(i.href + "/"));
  items.sort((a, b) => b.href.length - a.href.length);
  return items[0]?.label ?? "Overview";
}

function SidebarNav({ role, onNavigate }: { role: Role; onNavigate?: () => void }) {
  const path = usePathname();
  return (
    <nav aria-label={WORKSPACE_LABEL[role]} className="flex flex-1 flex-col gap-6 overflow-y-auto">
      {NAV[role].map((group, i) => (
        <div key={i} className="space-y-1">
          <p className="mb-3 px-3 text-xs font-bold uppercase tracking-[.14em] text-muted-foreground">{group.section ?? "Workspace"}</p>
          {group.items.map((item) => {
            const active = isActive(path, item);
            return (
              <Link
                key={item.href}
                href={item.href}
                onClick={onNavigate}
                aria-current={active ? "page" : undefined}
                className={cn(
                  "flex min-h-11 items-center gap-2.5 rounded-[9px] border px-3 text-left text-sm font-bold transition-colors",
                  active ? "border-line bg-raised text-brass" : "border-transparent text-muted-foreground hover:bg-panel hover:text-foreground",
                )}
              >
                <item.icon className="size-[18px] shrink-0" />
                <span className="truncate">{item.label}</span>
                {active && <span className="ml-auto size-1.5 shrink-0 rounded-full bg-brass" />}
              </Link>
            );
          })}
        </div>
      ))}
    </nav>
  );
}

function Sidebar({ role, onNavigate }: { role: Role; onNavigate?: () => void }) {
  return (
    <div className="flex h-full flex-col bg-rail px-4 py-5 lg:px-5 lg:py-7">
      <div className="mb-10 px-2 lg:px-3">
        <Link href={homeFor(role)} onClick={onNavigate}><Logo /></Link>
      </div>
      <SidebarNav role={role} onNavigate={onNavigate} />
      <div className="mt-6">
        <div className="mb-4 rounded-xl border border-line bg-panel p-4">
          <div className="mb-3 grid size-8 place-items-center rounded-lg bg-raised text-muted-foreground"><ShieldCheck className="size-[18px]" /></div>
          <p className="text-sm font-bold">Human in the loop</p>
          <p className="mt-1 text-sm leading-snug text-muted-foreground">Automated checks assist staff. A QC pass is never a loan approval.</p>
        </div>
        <p className="px-1 text-xs text-muted-foreground">EdVance · {ROLE_LABEL[role]} workspace</p>
      </div>
    </div>
  );
}

export function AppShell({ role, children }: { role: Role; children: React.ReactNode }) {
  const { user, loading, logout } = useAuth();
  const router = useRouter();
  const path = usePathname();
  const [open, setOpen] = useState(false);
  const [unread, setUnread] = useState(0);

  useEffect(() => {
    if (loading) return;
    if (!user) router.replace("/login");
    else if (user.role !== role) router.replace(homeFor(user.role));
  }, [user, loading, role, router]);

  useEffect(() => {
    if (!user) return;
    let alive = true;
    const load = () => api.get<{ unread: number }>("/notifications?limit=1").then((r) => alive && setUnread(r.unread)).catch(() => {});
    load();
    const t = setInterval(load, 30000);
    return () => {
      alive = false;
      clearInterval(t);
    };
  }, [user]);

  if (loading || !user || user.role !== role) {
    return <div className="grid min-h-screen place-items-center text-sm text-muted-foreground">Loading…</div>;
  }
  const notifHref = role === "student" ? "/student/notifications" : `/${role === "admin" ? "admin" : "manager"}/notifications`;
  const initials = user.full_name.split(" ").map((p) => p[0]).slice(0, 2).join("").toUpperCase();

  return (
    <div className="min-h-dvh lg:grid lg:grid-cols-[256px_minmax(0,1fr)]">
      <aside className="hidden border-r border-line bg-rail lg:block">
        <div className="sticky top-0 h-dvh"><Sidebar role={role} /></div>
      </aside>
      <Sheet open={open} onOpenChange={setOpen}>
        <Sidebar role={role} onNavigate={() => setOpen(false)} />
      </Sheet>
      <div className="min-w-0">
        <header className="sticky top-0 z-20 flex min-h-[69px] items-center justify-between gap-2 border-b border-line bg-panel px-4 sm:px-8">
          <div className="flex min-w-0 items-center gap-2 text-sm">
            <Button variant="ghost" size="icon" className="text-muted-foreground lg:hidden" onClick={() => setOpen(true)} aria-label="Open navigation">
              <Menu />
            </Button>
            <span className="hidden text-muted-foreground sm:inline">{WORKSPACE_LABEL[role]}</span>
            <ChevronRight className="hidden size-3.5 text-muted-foreground sm:block" />
            <span className="truncate font-bold">{currentLabel(role, path)}</span>
          </div>
          <div className="flex shrink-0 items-center gap-1.5 sm:gap-3">
            <Link href={notifHref} className="relative grid size-11 place-items-center rounded-lg text-muted-foreground hover:bg-raised" aria-label={unread ? `Notifications, ${unread} unread` : "Notifications"}>
              <Bell className="size-[19px]" />
              {unread > 0 && <span className="absolute right-1.5 top-1.5 grid min-w-4 place-items-center rounded-full border border-panel bg-brass px-1 text-[10px] font-bold text-rail">{unread > 9 ? "9+" : unread}</span>}
            </Link>
            <div className="h-7 border-l border-line" />
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <button className="flex min-h-11 items-center gap-2 rounded-lg px-1.5 text-sm font-bold hover:bg-raised" aria-label={`${user.full_name}, account options`}>
                  <span className="grid size-8 place-items-center rounded-full border border-line bg-raised text-xs font-bold text-brass">{initials}</span>
                  <span className="hidden text-left sm:block">
                    <span className="block max-w-[180px] truncate leading-tight">{user.full_name}</span>
                    <span className="block text-xs font-normal text-muted-foreground">{ROLE_LABEL[role]}</span>
                  </span>
                  <ChevronDown className="size-3.5" />
                </button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end">
                <DropdownMenuLabel>{user.email}</DropdownMenuLabel>
                <DropdownMenuSeparator />
                {role === "student" && (
                  <DropdownMenuItem onSelect={() => router.push("/student/profile")}><Settings2 className="size-4" /> Profile settings</DropdownMenuItem>
                )}
                <DropdownMenuItem onSelect={() => router.push(notifHref)}><Bell className="size-4" /> Notifications</DropdownMenuItem>
                <DropdownMenuSeparator />
                <DropdownMenuItem onSelect={() => logout()}><LogOut className="size-4" /> Sign out</DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          </div>
        </header>
        <main className="mx-auto w-full max-w-[1450px] px-4 pt-6 pb-10 sm:px-8 lg:pt-7">{children}</main>
      </div>
    </div>
  );
}
