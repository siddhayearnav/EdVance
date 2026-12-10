"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import {
  Activity, BarChart3, Bell, BookCheck, ClipboardCheck, ClipboardList, FileCheck2, FileText, Gavel, LayoutDashboard, ListChecks, LogOut,
  Menu, Package, ScrollText, Settings2, ShieldCheck, UserCog, Users, UserRound, Workflow, Scale, Inbox,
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

function SidebarNav({ role, onNavigate }: { role: Role; onNavigate?: () => void }) {
  const path = usePathname();
  return (
    <nav className="flex flex-1 flex-col gap-5 overflow-y-auto px-3 py-4">
      {NAV[role].map((group, i) => (
        <div key={i} className="space-y-1">
          {group.section && <p className="px-3 pb-1 text-[11px] font-semibold uppercase tracking-wider text-white/45">{group.section}</p>}
          {group.items.map((item) => {
            const active = item.exact ? path === item.href : path === item.href || path.startsWith(item.href + "/");
            return (
              <Link
                key={item.href}
                href={item.href}
                onClick={onNavigate}
                className={cn("flex items-center gap-3 rounded-md px-3 py-2 text-sm transition-colors", active ? "bg-white/12 text-white font-medium" : "text-white/70 hover:bg-white/8 hover:text-white")}
              >
                <item.icon className="size-4" />
                {item.label}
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
    <div className="flex h-full flex-col bg-primary">
      <div className="flex h-16 items-center px-5">
        <Logo light />
      </div>
      <SidebarNav role={role} onNavigate={onNavigate} />
      <div className="m-3 rounded-lg bg-white/8 p-3 text-xs text-white/70">
        <div className="mb-1 flex items-center gap-1.5 font-medium text-white"><ShieldCheck className="size-3.5" /> Human in the loop</div>
        Automated checks assist staff. A QC pass is never a loan approval.
      </div>
    </div>
  );
}

export function AppShell({ role, children }: { role: Role; children: React.ReactNode }) {
  const { user, loading, logout } = useAuth();
  const router = useRouter();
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

  return (
    <div className="min-h-screen">
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-64 lg:block">
        <Sidebar role={role} />
      </aside>
      <Sheet open={open} onOpenChange={setOpen}>
        <Sidebar role={role} onNavigate={() => setOpen(false)} />
      </Sheet>
      <div className="lg:pl-64">
        <header className="sticky top-0 z-20 flex h-16 items-center gap-3 border-b bg-card/95 px-4 backdrop-blur sm:px-6">
          <Button variant="ghost" size="icon" className="lg:hidden" onClick={() => setOpen(true)} aria-label="Open navigation">
            <Menu />
          </Button>
          <div className="lg:hidden"><Logo /></div>
          <div className="flex-1" />
          <Link href={notifHref} className="relative rounded-md p-2 hover:bg-muted" aria-label="Notifications">
            <Bell className="size-5 text-muted-foreground" />
            {unread > 0 && <span className="absolute right-1 top-1 grid min-w-4 place-items-center rounded-full bg-destructive px-1 text-[10px] font-semibold text-white">{unread > 9 ? "9+" : unread}</span>}
          </Link>
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <button className="flex items-center gap-2 rounded-md px-2 py-1.5 hover:bg-muted">
                <span className="grid size-8 place-items-center rounded-full bg-accent text-xs font-semibold text-primary">
                  {user.full_name.split(" ").map((p) => p[0]).slice(0, 2).join("").toUpperCase()}
                </span>
                <span className="hidden text-left sm:block">
                  <span className="block max-w-[180px] truncate text-sm font-medium leading-tight">{user.full_name}</span>
                  <span className="block text-xs text-muted-foreground">{ROLE_LABEL[role]}</span>
                </span>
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
              <DropdownMenuItem onSelect={() => logout()} className="text-destructive"><LogOut className="size-4" /> Sign out</DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>
        </header>
        <main className="mx-auto w-full max-w-[1400px] px-4 py-6 sm:px-6 lg:px-8">{children}</main>
      </div>
    </div>
  );
}
