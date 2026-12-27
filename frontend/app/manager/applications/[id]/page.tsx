"use client";
import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import { useCallback, useState } from "react";
import { FileSearch, FileText, Mail, UserPlus } from "lucide-react";
import { toast } from "sonner";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Alert } from "@/components/ui/misc";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { KeyValue, LoadingBlock, PageHeader } from "@/components/common";
import { AppStatusBadge, ConfidencePill, QCBadge } from "@/components/status";
import { QCReportPanel } from "@/components/manager/qc-report-panel";
import { DecisionPanel, EligibilityPanel } from "@/components/manager/eligibility-panel";
import { ReasonDialog } from "@/components/manager/reason-dialog";
import { useApi, usePolling } from "@/hooks/use-api";
import { api, errorMessage } from "@/lib/api";
import { applicationsHref, useAuth } from "@/lib/auth";
import { bytes, date, datetime, money, titleCase } from "@/lib/utils";
import type { Application, QCReport } from "@/types";

interface HistoryRow { id: string; from_status: string | null; to_status: string; reason: string | null; changed_by: string | null; created_at: string }
const TABS = ["overview", "documents", "qc", "eligibility", "decision", "history"];

export default function ManagerApplicationDetail() {
  const { id } = useParams<{ id: string }>();
  const { user } = useAuth();
  const searchParams = useSearchParams();
  const [tab, setTab] = useState(() => {
    const t = searchParams.get("tab");
    return t && TABS.includes(t) ? t : "overview";
  });
  const app = useApi<Application>(`/applications/${id}`);
  const report = useApi<QCReport>(app.data && !["SUBMITTED"].includes(app.data.status) ? `/applications/${id}/qc/report` : null, [app.data?.status, app.data?.updated_at]);
  const history = useApi<HistoryRow[]>(`/applications/${id}/history`, [app.data?.status]);
  const types = useApi<{ value: string; label: string }[]>("/catalog/document-types");
  const [requestOpen, setRequestOpen] = useState(false);
  const [reqTypes, setReqTypes] = useState<string[]>([]);

  const processing = !!app.data && ["SUBMITTED", "PROCESSING"].includes(app.data.status);
  const refreshAll = useCallback(() => { app.reload(); report.reload(); history.reload(); }, [app, report, history]);
  usePolling(processing, refreshAll);

  if (app.loading && !app.data) return <LoadingBlock rows={8} />;
  if (!app.data) return <Alert variant="danger">{app.error || "Application not found"}</Alert>;
  const a = app.data;
  const assignedToMe = a.assigned_manager?.user_id === user?.id;
  const canAct = assignedToMe;
  const isAdmin = user?.role === "admin";

  async function claim() {
    try {
      await api.post(`/applications/${a.id}/assign`, {});
      toast.success("Assigned to you");
      app.reload();
    } catch (e) {
      toast.error(errorMessage(e));
    }
  }

  return (
    <>
      <PageHeader
        title={a.applicant_name || a.reference_no}
        description={<span className="inline-flex flex-wrap items-center gap-2">{a.reference_no} <AppStatusBadge status={a.status} /> <QCBadge status={a.qc_status} /> {a.assigned_manager ? <span className="text-xs">Assigned to {a.assigned_manager.name}</span> : <Badge variant="warning">Unassigned</Badge>}</span>}
        actions={
          <>
            {!isAdmin && !a.assigned_manager && !["SANCTIONED", "REJECTED", "WITHDRAWN"].includes(a.status) && <Button variant="outline" onClick={claim}><UserPlus /> Assign to me</Button>}
            {canAct && ["MANUAL_REVIEW", "QC_CLEARED", "ELIGIBILITY_ASSESSED"].includes(a.status) && <Button variant="outline" onClick={() => setRequestOpen(true)}><Mail /> Request documents</Button>}
          </>
        }
      />
      {isAdmin && <Alert variant="info" className="mb-4">Read-only view. Loan managers review and decide applications; you can change who handles this one under <Link href="/admin/assignments" className="font-medium underline">Assignments</Link>.</Alert>}
      {!isAdmin && !canAct && a.assigned_manager && <Alert variant="info" className="mb-4">You can view this application. Actions are limited to the assigned officer ({a.assigned_manager.name}).</Alert>}
      {processing && <Alert variant="info" title="Quality check running" className="mb-4">Documents are being processed by the background workers. This page refreshes automatically.</Alert>}

      <Tabs value={tab} onValueChange={setTab}>
        <TabsList>
          <TabsTrigger value="overview">Overview</TabsTrigger>
          <TabsTrigger value="documents">Documents ({a.documents.length})</TabsTrigger>
          <TabsTrigger value="qc">QC report</TabsTrigger>
          <TabsTrigger value="eligibility">Eligibility</TabsTrigger>
          <TabsTrigger value="decision">Decision</TabsTrigger>
          <TabsTrigger value="history">History</TabsTrigger>
        </TabsList>

        <TabsContent value="overview">
          <div className="grid gap-6 xl:grid-cols-2">
            <Card><CardHeader><CardTitle>Applicant</CardTitle></CardHeader><CardContent>
              <KeyValue items={[["Name", a.applicant_name], ["Date of birth", date(a.applicant_dob)], ["Gender", titleCase(a.applicant_gender)], ["Phone", a.applicant_phone], ["Email", a.student.email], ["PAN", a.applicant_pan], ["Aadhaar (last 4)", a.applicant_aadhaar_last4], ["Passport", a.applicant_passport], ["Address", [a.applicant_address, a.applicant_city, a.applicant_state, a.applicant_postal_code].filter(Boolean).join(", ")]]} />
            </CardContent></Card>
            <Card><CardHeader><CardTitle>College & course</CardTitle></CardHeader><CardContent>
              <KeyValue items={[["Institution", a.institution_name], ["University", a.university_name], ["Course", a.course_name], ["Level", titleCase(a.course_level)], ["Duration", a.course_duration_months ? `${a.course_duration_months} months` : null], ["Start date", date(a.course_start_date)], ["Country", a.study_country], ["Admission status", titleCase(a.admission_status)]]} />
            </CardContent></Card>
            <Card><CardHeader><CardTitle>Loan & finances</CardTitle></CardHeader><CardContent>
              <KeyValue items={[["Loan product", a.loan_product?.name], ["Requested amount", money(a.requested_amount)], ["Tenure", a.tenure_months ? `${a.tenure_months} months` : null], ["Tuition", money(a.financial?.tuition_fee)], ["Living", money(a.financial?.living_expenses)], ["Other", money(a.financial?.other_expenses)], ["Total course cost", money(a.financial?.total_course_cost)], ["Own contribution", money(a.financial?.own_contribution)], ["Scholarship", money(a.financial?.scholarship_amount)], ["Family income", money(a.financial?.family_annual_income)], ["Existing EMIs", money(a.financial?.existing_monthly_emi)], ["Collateral", a.financial?.collateral_offered ? `${a.financial.collateral_type || "Yes"} · ${money(a.financial.collateral_value)}` : "None"], ["Credit check consent", a.financial?.credit_check_consent ? "Given" : "Not given"]]} />
            </CardContent></Card>
            <div className="min-w-0 space-y-6">
              <Card><CardHeader><CardTitle>Academic records</CardTitle></CardHeader><CardContent className="p-0">
                <Table><TableHeader><TableRow><TableHead>Examination</TableHead><TableHead>Board</TableHead><TableHead className="text-right">Marks</TableHead><TableHead className="text-right">%</TableHead><TableHead>Year</TableHead></TableRow></TableHeader>
                  <TableBody>{a.academic_records.map((r) => <TableRow key={r.id}><TableCell>{r.examination || titleCase(r.level)}</TableCell><TableCell className="text-sm text-muted-foreground">{r.board_or_university}</TableCell><TableCell className="text-right tabular">{r.marks_obtained ?? "—"}/{r.max_marks ?? "—"}</TableCell><TableCell className="text-right tabular">{r.percentage ?? "—"}</TableCell><TableCell>{r.passing_year}</TableCell></TableRow>)}</TableBody></Table>
              </CardContent></Card>
              <Card><CardHeader><CardTitle>Co-applicants</CardTitle></CardHeader><CardContent className="space-y-3">
                {a.co_applicants.map((c) => <KeyValue key={c.id} cols={3} items={[["Name", c.full_name], ["Relationship", titleCase(c.relationship_to_student)], ["Occupation", titleCase(c.occupation_type)], ["Employer", c.employer_name], ["Annual income", money(c.annual_income)], ["Existing EMI", money(c.existing_monthly_emi)]]} />)}
              </CardContent></Card>
            </div>
          </div>
        </TabsContent>

        <TabsContent value="documents">
          <Card>
            <CardHeader><CardTitle>Uploaded documents</CardTitle></CardHeader>
            <CardContent className="p-0">
              <Table>
                <TableHeader><TableRow><TableHead>File</TableHead><TableHead>Uploaded as</TableHead><TableHead>Identified as</TableHead><TableHead>Classification</TableHead><TableHead>OCR</TableHead><TableHead>Status</TableHead><TableHead /></TableRow></TableHeader>
                <TableBody>
                  {a.documents.map((d) => (
                    <TableRow key={d.id}>
                      <TableCell><p className="font-medium">{d.current_version?.original_filename}</p><p className="text-xs text-muted-foreground">v{d.current_version_no} · {bytes(d.current_version?.size_bytes)} · {d.current_version?.page_count} page(s)</p></TableCell>
                      <TableCell className="text-sm">{d.declared_type_label}</TableCell>
                      <TableCell className="text-sm">{d.effective_type_label}{d.type_mismatch && <Badge variant="warning" className="ml-1.5">Mismatch</Badge>}{d.verified_type && <Badge variant="success" className="ml-1.5">Verified</Badge>}</TableCell>
                      <TableCell><ConfidencePill value={d.classification_confidence} /></TableCell>
                      <TableCell><ConfidencePill value={d.current_version?.ocr_confidence} /></TableCell>
                      <TableCell><Badge variant={d.status === "VERIFIED" ? "success" : d.status === "FAILED" ? "danger" : d.status === "NEEDS_REVIEW" || d.status === "REPLACEMENT_REQUESTED" ? "warning" : "neutral"}>{titleCase(d.status.toLowerCase())}</Badge></TableCell>
                      <TableCell className="text-right"><Button size="sm" asChild><Link href={`${applicationsHref(user?.role)}/${a.id}/documents/${d.id}`}><FileSearch /> {isAdmin ? "View" : "Verify"}</Link></Button></TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="qc"><QCReportPanel app={a} report={report.data} canAct={canAct} onChange={refreshAll} /></TabsContent>
        <TabsContent value="eligibility"><EligibilityPanel app={a} canAct={canAct} onChange={refreshAll} /></TabsContent>
        <TabsContent value="decision"><DecisionPanel app={a} canAct={canAct} onChange={refreshAll} /></TabsContent>
        <TabsContent value="history">
          <Card><CardHeader><CardTitle>Status history</CardTitle></CardHeader><CardContent className="p-0">
            <Table><TableHeader><TableRow><TableHead>When</TableHead><TableHead>From</TableHead><TableHead>To</TableHead><TableHead>By</TableHead><TableHead>Reason</TableHead></TableRow></TableHeader>
              <TableBody>{history.data?.slice().reverse().map((h) => <TableRow key={h.id}><TableCell className="whitespace-nowrap text-sm">{datetime(h.created_at)}</TableCell><TableCell>{h.from_status ? <AppStatusBadge status={h.from_status} /> : "—"}</TableCell><TableCell><AppStatusBadge status={h.to_status} /></TableCell><TableCell className="text-sm">{h.changed_by || "System"}</TableCell><TableCell className="text-sm text-muted-foreground">{h.reason}</TableCell></TableRow>)}</TableBody></Table>
          </CardContent></Card>
        </TabsContent>
      </Tabs>

      <ReasonDialog open={requestOpen} onOpenChange={setRequestOpen} title="Request additional documents" confirmLabel="Return to student"
        description="The application returns to the student as INCOMPLETE and they are notified. Previous documents and reports are retained."
        onSubmit={async (reason) => {
          await api.post(`/applications/${a.id}/request-documents`, { reason, document_types: reqTypes });
          toast.success("Request sent to the student");
          setReqTypes([]);
          refreshAll();
        }}>
        <div>
          <p className="mb-2 text-sm font-medium">Documents needed</p>
          <div className="grid max-h-48 grid-cols-2 gap-1.5 overflow-y-auto text-sm">
            {types.data?.map((t) => (
              <label key={t.value} className="flex items-center gap-2"><input type="checkbox" checked={reqTypes.includes(t.value)} onChange={(e) => setReqTypes(e.target.checked ? [...reqTypes, t.value] : reqTypes.filter((x) => x !== t.value))} />{t.label}</label>
            ))}
          </div>
        </div>
      </ReasonDialog>
      <p className="mt-8 flex items-center gap-1.5 text-xs text-muted-foreground"><FileText className="size-3.5" /> Submitted {datetime(a.submitted_at)} · {a.submission_count} submission(s)</p>
    </>
  );
}
