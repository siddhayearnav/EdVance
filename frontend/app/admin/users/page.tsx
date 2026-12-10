"use client";
import { useState } from "react";
import { KeyRound, MoreHorizontal, Plus, Search, UserCheck, UserX } from "lucide-react";
import { toast } from "sonner";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Input, NativeSelect } from "@/components/ui/input";
import { Field } from "@/components/ui/label";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { EmptyState, LoadingBlock, PageHeader, Pagination } from "@/components/common";
import { Checkbox, FormDialog } from "@/components/admin/form-dialog";
import { useApi } from "@/hooks/use-api";
import { useAuth } from "@/lib/auth";
import { api, errorMessage, qs } from "@/lib/api";
import { datetime } from "@/lib/utils";
import type { Paged } from "@/types";

interface AdminUser {
  id: string; email: string; full_name: string; phone: string | null; is_active: boolean; last_login_at: string | null; created_at: string; role: string;
  manager?: { id: string; employee_code: string; branch: string | null; max_active_assignments: number; can_record_decisions: boolean; is_available: boolean };
}

const ROLE_LABEL: Record<string, string> = { student: "Student", loan_manager: "Loan manager", admin: "Administrator" };
const EMPTY = { email: "", full_name: "", phone: "", password: "", role: "loan_manager", employee_code: "", branch: "", can_record_decisions: false, max_active_assignments: 25 };

export default function UsersPage() {
  const { user: me } = useAuth();
  const [role, setRole] = useState("");
  const [q, setQ] = useState("");
  const [query, setQuery] = useState("");
  const [page, setPage] = useState(1);
  const { data, loading, reload } = useApi<Paged<AdminUser>>(`/admin/users${qs({ role, q: query, page, page_size: 25 })}`);
  const [createOpen, setCreateOpen] = useState(false);
  const [form, setForm] = useState(EMPTY);
  const [pwUser, setPwUser] = useState<AdminUser | null>(null);
  const [newPw, setNewPw] = useState("");

  const set = <K extends keyof typeof EMPTY>(k: K, v: (typeof EMPTY)[K]) => setForm((f) => ({ ...f, [k]: v }));

  async function create() {
    await api.post("/admin/users", {
      ...form,
      phone: form.phone || null,
      employee_code: form.role === "loan_manager" ? form.employee_code : null,
      branch: form.role === "loan_manager" ? form.branch || null : null,
    });
    toast.success(`${ROLE_LABEL[form.role]} account created`);
    setForm(EMPTY);
    reload();
  }

  async function toggleActive(u: AdminUser) {
    try {
      await api.patch(`/admin/users/${u.id}`, { is_active: !u.is_active });
      toast.success(u.is_active ? `${u.full_name} deactivated and signed out` : `${u.full_name} reactivated`);
      reload();
    } catch (e) {
      toast.error(errorMessage(e));
    }
  }

  async function resetPassword() {
    await api.patch(`/admin/users/${pwUser!.id}`, { new_password: newPw });
    toast.success("Password reset. Existing sessions were signed out.");
    setNewPw("");
  }

  return (
    <>
      <PageHeader title="Users" description="Create staff accounts, deactivate access and reset passwords. Every change is audited."
        actions={<Button onClick={() => setCreateOpen(true)}><Plus /> New user</Button>} />
      <Card>
        <form className="flex flex-wrap gap-2 border-b p-4" onSubmit={(e) => { e.preventDefault(); setQuery(q); setPage(1); }}>
          <div className="relative min-w-56 flex-1">
            <Search className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
            <Input className="pl-9" placeholder="Search name or email" value={q} onChange={(e) => setQ(e.target.value)} />
          </div>
          <NativeSelect className="w-48" value={role} onChange={(e) => { setRole(e.target.value); setPage(1); }} aria-label="Role">
            <option value="">All roles</option>
            {Object.entries(ROLE_LABEL).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          </NativeSelect>
          <Button type="submit" variant="outline">Search</Button>
        </form>
        {loading && !data ? <div className="p-4"><LoadingBlock /></div> : !data?.items.length ? <EmptyState title="No users found" /> : (
          <>
            <Table>
              <TableHeader><TableRow><TableHead>Name</TableHead><TableHead>Role</TableHead><TableHead>Status</TableHead><TableHead>Last sign-in</TableHead><TableHead>Created</TableHead><TableHead className="w-10" /></TableRow></TableHeader>
              <TableBody>
                {data.items.map((u) => (
                  <TableRow key={u.id}>
                    <TableCell><div className="font-medium">{u.full_name}</div><div className="text-xs text-muted-foreground">{u.email}</div></TableCell>
                    <TableCell>
                      <Badge variant={u.role === "admin" ? "purple" : u.role === "loan_manager" ? "info" : "neutral"}>{ROLE_LABEL[u.role] ?? u.role}</Badge>
                      {u.manager && <div className="mt-1 text-xs text-muted-foreground">{u.manager.employee_code}{u.manager.can_record_decisions ? " · decision authority" : ""}</div>}
                    </TableCell>
                    <TableCell>{u.is_active ? <Badge variant="success">Active</Badge> : <Badge variant="danger">Deactivated</Badge>}</TableCell>
                    <TableCell className="text-sm">{u.last_login_at ? datetime(u.last_login_at) : "Never"}</TableCell>
                    <TableCell className="text-sm">{datetime(u.created_at)}</TableCell>
                    <TableCell>
                      <DropdownMenu>
                        <DropdownMenuTrigger asChild><Button variant="ghost" size="icon" aria-label={`Actions for ${u.full_name}`}><MoreHorizontal /></Button></DropdownMenuTrigger>
                        <DropdownMenuContent align="end">
                          <DropdownMenuItem onSelect={() => { setNewPw(""); setPwUser(u); }}><KeyRound /> Reset password</DropdownMenuItem>
                          {u.id !== me?.id && (
                            <DropdownMenuItem onSelect={() => toggleActive(u)}>{u.is_active ? <><UserX /> Deactivate</> : <><UserCheck /> Reactivate</>}</DropdownMenuItem>
                          )}
                        </DropdownMenuContent>
                      </DropdownMenu>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
            <Pagination page={page} pageSize={25} total={data.total} onPage={setPage} />
          </>
        )}
      </Card>

      <FormDialog open={createOpen} onOpenChange={setCreateOpen} title="Create user" description="Students normally self-register. Use this for staff accounts." submitLabel="Create account" onSubmit={create}>
        <Field label="Role" required>
          <NativeSelect value={form.role} onChange={(e) => set("role", e.target.value)}>
            {Object.entries(ROLE_LABEL).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          </NativeSelect>
        </Field>
        <Field label="Full name" required><Input value={form.full_name} onChange={(e) => set("full_name", e.target.value)} required /></Field>
        <Field label="Email" required><Input type="email" value={form.email} onChange={(e) => set("email", e.target.value)} required /></Field>
        <Field label="Phone"><Input value={form.phone} onChange={(e) => set("phone", e.target.value)} /></Field>
        <Field label="Initial password" hint="At least 8 characters with letters and digits. Share it securely and ask the user to change it." required>
          <Input type="password" autoComplete="new-password" value={form.password} onChange={(e) => set("password", e.target.value)} required />
        </Field>
        {form.role === "loan_manager" && (
          <>
            <div className="grid gap-3 sm:grid-cols-2">
              <Field label="Employee code" required><Input value={form.employee_code} onChange={(e) => set("employee_code", e.target.value)} required /></Field>
              <Field label="Branch"><Input value={form.branch} onChange={(e) => set("branch", e.target.value)} /></Field>
            </div>
            <Field label="Maximum active assignments"><Input type="number" min={1} max={500} value={form.max_active_assignments} onChange={(e) => set("max_active_assignments", Number(e.target.value))} /></Field>
            <Checkbox label="Authorised to record final lending decisions" hint="Only authorised bank personnel may sanction or reject loans." checked={form.can_record_decisions} onChange={(v) => set("can_record_decisions", v)} />
          </>
        )}
      </FormDialog>

      <FormDialog open={!!pwUser} onOpenChange={(o) => !o && setPwUser(null)} title={`Reset password for ${pwUser?.full_name ?? ""}`} description="All of this user's sessions will be signed out." submitLabel="Reset password" onSubmit={resetPassword}>
        <Field label="New password" hint="At least 8 characters with letters and digits." required>
          <Input type="password" autoComplete="new-password" value={newPw} onChange={(e) => setNewPw(e.target.value)} required />
        </Field>
      </FormDialog>
    </>
  );
}
