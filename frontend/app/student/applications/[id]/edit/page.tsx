"use client";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useMemo, useState } from "react";
import { Check, ChevronLeft, ChevronRight, Plus, Save, Send, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input, NativeSelect, Textarea } from "@/components/ui/input";
import { Field } from "@/components/ui/label";
import { Alert, Progress } from "@/components/ui/misc";
import { KeyValue, LoadingBlock, PageHeader } from "@/components/common";
import { AppStatusBadge } from "@/components/status";
import { DocumentManager } from "@/components/student/document-manager";
import { useApi } from "@/hooks/use-api";
import { ApiError, api, errorMessage } from "@/lib/api";
import { cn, date, money, titleCase } from "@/lib/utils";
import type { AcademicRecord, Application, CoApplicant, Institution, LoanProduct } from "@/types";

const STEPS = ["Personal", "Academic", "College & course", "Financial", "Co-applicant", "Documents", "Review & submit"];

type Str<T> = { [K in keyof T]: string };
const s = (v: unknown) => (v === null || v === undefined ? "" : String(v));
const n = (v: string) => (v.trim() === "" ? null : Number(v));
const t = (v: string) => (v.trim() === "" ? null : v.trim());

function emptyAcademic(): Str<AcademicRecord> {
  return { level: "higher_secondary", examination: "", institution: "", board_or_university: "", marks_obtained: "", max_marks: "", percentage: "", passing_year: "" } as Str<AcademicRecord>;
}
function emptyCo(): Str<CoApplicant> {
  return { full_name: "", relationship_to_student: "father", date_of_birth: "", occupation_type: "salaried", employer_name: "", annual_income: "", existing_monthly_emi: "", phone: "", email: "", pan_number: "" } as Str<CoApplicant>;
}

export default function ApplicationForm() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const { data: app, loading, reload, setData } = useApi<Application>(`/applications/${id}`);
  const institutions = useApi<Institution[]>("/catalog/institutions");
  const products = useApi<LoanProduct[]>("/catalog/loan-products");
  const [step, setStep] = useState(1);
  const [busy, setBusy] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [personal, setPersonal] = useState<Record<string, string>>({});
  const [course, setCourse] = useState<Record<string, string>>({});
  const [loan, setLoan] = useState<Record<string, string>>({});
  const [fin, setFin] = useState<Record<string, string>>({});
  const [finFlags, setFinFlags] = useState({ collateral_offered: false, credit_check_consent: false });
  const [academics, setAcademics] = useState<Str<AcademicRecord>[]>([]);
  const [coapps, setCoapps] = useState<Str<CoApplicant>[]>([]);
  const [initialised, setInitialised] = useState(false);

  // Seed the form once from the loaded application. Done during render (guarded by `initialised`)
  // rather than in an effect, per https://react.dev/learn/you-might-not-need-an-effect.
  if (app && !initialised) {
    setStep(Math.min(Math.max(app.current_step, 1), 7));
    setPersonal({
      applicant_name: s(app.applicant_name), applicant_dob: s(app.applicant_dob), applicant_gender: s(app.applicant_gender), applicant_phone: s(app.applicant_phone),
      applicant_address: s(app.applicant_address), applicant_city: s(app.applicant_city), applicant_state: s(app.applicant_state), applicant_postal_code: s(app.applicant_postal_code),
      applicant_pan: s(app.applicant_pan), applicant_aadhaar_last4: s(app.applicant_aadhaar_last4), applicant_passport: s(app.applicant_passport),
    });
    setCourse({
      institution_id: s(app.institution_id), course_id: s(app.course_id), institution_name: s(app.institution_name), university_name: s(app.university_name),
      course_name: s(app.course_name), course_level: s(app.course_level), course_duration_months: s(app.course_duration_months), course_start_date: s(app.course_start_date),
      study_country: s(app.study_country || "India"), admission_status: s(app.admission_status),
    });
    setLoan({ loan_product_id: s(app.loan_product_id), requested_amount: s(app.requested_amount), tenure_months: s(app.tenure_months), loan_purpose: s(app.loan_purpose) });
    const f = app.financial;
    setFin({
      tuition_fee: s(f?.tuition_fee), living_expenses: s(f?.living_expenses), other_expenses: s(f?.other_expenses), own_contribution: s(f?.own_contribution),
      scholarship_amount: s(f?.scholarship_amount), family_annual_income: s(f?.family_annual_income), existing_liabilities: s(f?.existing_liabilities),
      existing_monthly_emi: s(f?.existing_monthly_emi), collateral_type: s(f?.collateral_type), collateral_value: s(f?.collateral_value),
    });
    setFinFlags({ collateral_offered: !!f?.collateral_offered, credit_check_consent: !!f?.credit_check_consent });
    setAcademics(app.academic_records.length ? app.academic_records.map((r) => Object.fromEntries(Object.entries(emptyAcademic()).map(([k]) => [k, s((r as unknown as Record<string, unknown>)[k])])) as Str<AcademicRecord>) : [emptyAcademic()]);
    setCoapps(app.co_applicants.length ? app.co_applicants.map((c) => Object.fromEntries(Object.entries(emptyCo()).map(([k]) => [k, s((c as unknown as Record<string, unknown>)[k])])) as Str<CoApplicant>) : [emptyCo()]);
    setInitialised(true);
  }

  const editable = app && (app.status === "DRAFT" || app.status === "INCOMPLETE");
  const selectedInst = useMemo(() => institutions.data?.find((i) => i.id === course.institution_id), [institutions.data, course.institution_id]);
  const totalCost = ["tuition_fee", "living_expenses", "other_expenses"].reduce((a, k) => a + (Number(fin[k]) || 0), 0);

  function payloadFor(st: number): Record<string, unknown> {
    switch (st) {
      case 1:
        return { personal: Object.fromEntries(Object.entries(personal).map(([k, v]) => [k, t(v)])) };
      case 2:
        return {
          academic_records: academics.filter((a) => a.level).map((a) => ({
            level: a.level, examination: t(a.examination), institution: t(a.institution), board_or_university: t(a.board_or_university),
            marks_obtained: n(a.marks_obtained), max_marks: n(a.max_marks), percentage: n(a.percentage), passing_year: n(a.passing_year),
          })),
        };
      case 3:
        return {
          course: {
            institution_id: t(course.institution_id), course_id: t(course.course_id), institution_name: t(course.institution_name), university_name: t(course.university_name),
            course_name: t(course.course_name), course_level: t(course.course_level), course_duration_months: n(course.course_duration_months),
            course_start_date: t(course.course_start_date), study_country: t(course.study_country), admission_status: t(course.admission_status),
          },
        };
      case 4:
        return {
          loan: { loan_product_id: t(loan.loan_product_id), requested_amount: n(loan.requested_amount), tenure_months: n(loan.tenure_months), loan_purpose: t(loan.loan_purpose) },
          financial: {
            ...Object.fromEntries(Object.entries(fin).map(([k, v]) => [k, k === "collateral_type" ? t(v) : n(v)])),
            ...finFlags,
          },
        };
      case 5:
        return {
          co_applicants: coapps.filter((c) => c.full_name.trim()).map((c) => ({
            full_name: c.full_name.trim(), relationship_to_student: c.relationship_to_student, date_of_birth: t(c.date_of_birth), occupation_type: t(c.occupation_type),
            employer_name: t(c.employer_name), annual_income: n(c.annual_income), existing_monthly_emi: n(c.existing_monthly_emi), phone: t(c.phone), email: t(c.email), pan_number: t(c.pan_number),
          })),
        };
      default:
        return {};
    }
  }

  async function save(nextStep?: number) {
    if (!app || !editable) return true;
    setBusy(true);
    setErrors({});
    try {
      const updated = await api.patch<Application>(`/applications/${app.id}`, { ...payloadFor(step), current_step: nextStep ?? step });
      setData(updated);
      if (!nextStep) toast.success("Draft saved");
      return true;
    } catch (e) {
      if (e instanceof ApiError && e.fieldErrors.length) {
        setErrors(Object.fromEntries(e.fieldErrors.map((f) => [f.field.split(".").pop() || f.field, f.message])));
      }
      toast.error(errorMessage(e));
      return false;
    } finally {
      setBusy(false);
    }
  }

  async function go(next: number) {
    if (next > step) {
      const ok = await save(next);
      if (!ok) return;
    }
    setStep(next);
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  async function submit() {
    if (!app) return;
    setBusy(true);
    try {
      const res = await api.post<Application>(`/applications/${app.id}/submit`);
      toast.success(`Application ${res.reference_no} submitted.`);
      router.push(`/student/applications/${app.id}`);
    } catch (e) {
      toast.error(errorMessage(e));
      setBusy(false);
    }
  }

  if (loading && !app) return <LoadingBlock rows={8} />;
  if (!app) return <Alert variant="danger">Application not found.</Alert>;
  if (!editable) {
    return (
      <Alert variant="info" title="This application has been submitted">
        It can no longer be edited. <Link href={`/student/applications/${app.id}`} className="font-medium underline">View status</Link>
      </Alert>
    );
  }

  const P = (k: string) => ({ value: personal[k] || "", onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) => setPersonal({ ...personal, [k]: e.target.value }) });
  const C = (k: string) => ({ value: course[k] || "", onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => setCourse({ ...course, [k]: e.target.value }) });
  const F = (k: string) => ({ value: fin[k] || "", onChange: (e: React.ChangeEvent<HTMLInputElement>) => setFin({ ...fin, [k]: e.target.value }) });
  const L = (k: string) => ({ value: loan[k] || "", onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) => setLoan({ ...loan, [k]: e.target.value }) });

  return (
    <>
      <PageHeader title={app.status === "INCOMPLETE" ? "Update your application" : "Education loan application"} description={<span className="inline-flex items-center gap-2">{app.reference_no} <AppStatusBadge status={app.status} /></span>}
        actions={<Button variant="outline" onClick={() => save()} loading={busy} disabled={step >= 6}><Save /> Save draft</Button>} />

      {app.status === "INCOMPLETE" && (
        <Alert variant="warning" title="Your application was returned for corrections" className="mb-4">
          Fix the highlighted information or upload the requested documents, then resubmit from the last step. <Link className="underline" href={`/student/applications/${app.id}`}>See what is missing</Link>
        </Alert>
      )}

      <Card className="mb-6 p-4">
        <div className="mb-3 flex items-center justify-between text-sm">
          <span className="font-medium">Step {step} of 7 · {STEPS[step - 1]}</span>
          <span className="text-muted-foreground">{Math.round(((step - 1) / 6) * 100)}% complete</span>
        </div>
        <Progress value={((step - 1) / 6) * 100} />
        <ol className="mt-4 hidden grid-cols-7 gap-2 md:grid">
          {STEPS.map((label, i) => {
            const num = i + 1;
            const done = num < step;
            return (
              <li key={label}>
                <button type="button" onClick={() => num < step && go(num)} disabled={num >= step}
                  className={cn("flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left text-xs", num === step ? "bg-accent font-medium text-primary" : done ? "text-foreground hover:bg-muted" : "text-muted-foreground")}>
                  <span className={cn("grid size-5 shrink-0 place-items-center rounded-full border text-[10px]", done ? "border-primary bg-primary text-primary-foreground" : num === step ? "border-primary text-primary" : "")}>
                    {done ? <Check className="size-3" /> : num}
                  </span>
                  <span className="truncate">{label}</span>
                </button>
              </li>
            );
          })}
        </ol>
      </Card>

      {step === 1 && (
        <Card>
          <CardHeader><CardTitle>Personal information</CardTitle><CardDescription>Enter details exactly as they appear on your identity documents. They are cross-checked automatically.</CardDescription></CardHeader>
          <CardContent className="grid gap-4 sm:grid-cols-2">
            <Field label="Full name" required error={errors.applicant_name}><Input {...P("applicant_name")} /></Field>
            <Field label="Date of birth" required error={errors.applicant_dob}><Input type="date" {...P("applicant_dob")} /></Field>
            <Field label="Gender"><NativeSelect {...P("applicant_gender")}><option value="">Select</option><option value="female">Female</option><option value="male">Male</option><option value="other">Other</option><option value="undisclosed">Prefer not to say</option></NativeSelect></Field>
            <Field label="Mobile number" error={errors.applicant_phone}><Input {...P("applicant_phone")} /></Field>
            <Field label="Address" required className="sm:col-span-2" error={errors.applicant_address}><Textarea rows={2} {...P("applicant_address")} /></Field>
            <Field label="City"><Input {...P("applicant_city")} /></Field>
            <Field label="State"><Input {...P("applicant_state")} /></Field>
            <Field label="PIN code" error={errors.applicant_postal_code}><Input {...P("applicant_postal_code")} /></Field>
            <Field label="PAN" hint="Format ABCDE1234F" error={errors.applicant_pan}><Input {...P("applicant_pan")} className="uppercase" maxLength={10} /></Field>
            <Field label="Aadhaar (last 4 digits only)" hint="We store only the last four digits" error={errors.applicant_aadhaar_last4}><Input {...P("applicant_aadhaar_last4")} maxLength={4} inputMode="numeric" /></Field>
            <Field label="Passport number" hint="Required for study abroad" error={errors.applicant_passport}><Input {...P("applicant_passport")} className="uppercase" /></Field>
          </CardContent>
        </Card>
      )}

      {step === 2 && (
        <Card>
          <CardHeader><CardTitle>Academic information</CardTitle><CardDescription>Add your qualifying examinations. Scores are compared with your marksheets.</CardDescription></CardHeader>
          <CardContent className="space-y-4">
            {academics.map((a, i) => {
              const set = (k: keyof AcademicRecord) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => setAcademics(academics.map((x, j) => (j === i ? { ...x, [k]: e.target.value } : x)));
              return (
                <div key={i} className="rounded-lg border p-4">
                  <div className="mb-3 flex items-center justify-between">
                    <p className="text-sm font-medium">Record {i + 1}</p>
                    {academics.length > 1 && <Button size="sm" variant="ghost" onClick={() => setAcademics(academics.filter((_, j) => j !== i))}><Trash2 className="text-destructive" /> Remove</Button>}
                  </div>
                  <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                    <Field label="Level"><NativeSelect value={a.level} onChange={set("level")}><option value="secondary">Secondary (Class X)</option><option value="higher_secondary">Higher secondary (Class XII)</option><option value="undergraduate">Undergraduate</option><option value="postgraduate">Postgraduate</option><option value="entrance">Entrance exam</option></NativeSelect></Field>
                    <Field label="Examination" className="lg:col-span-3"><Input value={a.examination} onChange={set("examination")} placeholder="e.g. Higher Secondary (Class XII)" /></Field>
                    <Field label="School / college" className="sm:col-span-2"><Input value={a.institution} onChange={set("institution")} /></Field>
                    <Field label="Board / university" className="sm:col-span-2"><Input value={a.board_or_university} onChange={set("board_or_university")} /></Field>
                    <Field label="Marks obtained"><Input type="number" min={0} value={a.marks_obtained} onChange={set("marks_obtained")} /></Field>
                    <Field label="Maximum marks"><Input type="number" min={1} value={a.max_marks} onChange={set("max_marks")} /></Field>
                    <Field label="Percentage" hint="Calculated if marks are given"><Input type="number" step="0.01" min={0} max={100} value={a.percentage} onChange={set("percentage")} /></Field>
                    <Field label="Passing year"><Input type="number" min={1980} max={2100} value={a.passing_year} onChange={set("passing_year")} /></Field>
                  </div>
                </div>
              );
            })}
            {academics.length < 5 && <Button variant="outline" onClick={() => setAcademics([...academics, emptyAcademic()])}><Plus /> Add record</Button>}
          </CardContent>
        </Card>
      )}

      {step === 3 && (
        <Card>
          <CardHeader><CardTitle>College and course information</CardTitle><CardDescription>Select your institution from the list or enter it manually if it is not listed.</CardDescription></CardHeader>
          <CardContent className="grid gap-4 sm:grid-cols-2">
            <Field label="Institution (from list)" className="sm:col-span-2">
              <NativeSelect value={course.institution_id || ""} onChange={(e) => {
                const inst = institutions.data?.find((i) => i.id === e.target.value);
                setCourse({ ...course, institution_id: e.target.value, course_id: "", institution_name: inst?.name || course.institution_name, university_name: inst?.university || course.university_name, study_country: inst?.country || course.study_country });
              }}>
                <option value="">Not listed / enter manually</option>
                {institutions.data?.map((i) => <option key={i.id} value={i.id}>{i.name} · {i.city}, {i.country}</option>)}
              </NativeSelect>
            </Field>
            {selectedInst && (
              <Field label="Course (from list)" className="sm:col-span-2">
                <NativeSelect value={course.course_id || ""} onChange={(e) => {
                  const c = selectedInst.courses.find((x) => x.id === e.target.value);
                  setCourse({ ...course, course_id: e.target.value, course_name: c?.name || course.course_name, course_level: c?.level || course.course_level, course_duration_months: c ? String(c.duration_months) : course.course_duration_months });
                }}>
                  <option value="">Not listed / enter manually</option>
                  {selectedInst.courses.map((c) => <option key={c.id} value={c.id}>{c.name} ({c.duration_months / 12} years)</option>)}
                </NativeSelect>
              </Field>
            )}
            <Field label="Institution name" required><Input {...C("institution_name")} /></Field>
            <Field label="Affiliated university"><Input {...C("university_name")} /></Field>
            <Field label="Course name" required><Input {...C("course_name")} /></Field>
            <Field label="Course level"><NativeSelect {...C("course_level")}><option value="">Select</option><option value="undergraduate">Undergraduate</option><option value="postgraduate">Postgraduate</option><option value="doctoral">Doctoral</option><option value="diploma">Diploma</option></NativeSelect></Field>
            <Field label="Course duration (months)" required error={errors.course_duration_months}><Input type="number" min={1} max={120} {...C("course_duration_months")} /></Field>
            <Field label="Course start date"><Input type="date" {...C("course_start_date")} /></Field>
            <Field label="Country of study"><Input {...C("study_country")} /></Field>
            <Field label="Admission status"><NativeSelect {...C("admission_status")}><option value="">Select</option><option value="confirmed">Confirmed</option><option value="provisional">Provisional</option><option value="applied">Applied / awaiting</option></NativeSelect></Field>
          </CardContent>
        </Card>
      )}

      {step === 4 && (
        <div className="space-y-6">
          <Card>
            <CardHeader><CardTitle>Loan requirement</CardTitle></CardHeader>
            <CardContent className="grid gap-4 sm:grid-cols-2">
              <Field label="Loan product"><NativeSelect {...L("loan_product_id")}><option value="">Select</option>{products.data?.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</NativeSelect></Field>
              <Field label="Requested loan amount (₹)" required error={errors.requested_amount}><Input type="number" min={1} {...L("requested_amount")} /></Field>
              <Field label="Preferred repayment tenure (months)" error={errors.tenure_months}><Input type="number" min={6} max={240} {...L("tenure_months")} /></Field>
              <Field label="Purpose / notes" className="sm:col-span-2"><Textarea rows={2} {...L("loan_purpose")} /></Field>
            </CardContent>
          </Card>
          <Card>
            <CardHeader><CardTitle>Financial information</CardTitle><CardDescription>Total course expenses for the full duration. These are compared with the official fee structure.</CardDescription></CardHeader>
            <CardContent className="grid gap-4 sm:grid-cols-3">
              <Field label="Tuition fees (₹)" required><Input type="number" min={0} {...F("tuition_fee")} /></Field>
              <Field label="Hostel & living (₹)"><Input type="number" min={0} {...F("living_expenses")} /></Field>
              <Field label="Other expenses (₹)"><Input type="number" min={0} {...F("other_expenses")} /></Field>
              <div className="rounded-lg bg-muted px-4 py-3 text-sm sm:col-span-3">Total course cost: <span className="font-semibold tabular">{money(totalCost)}</span></div>
              <Field label="Own contribution (₹)"><Input type="number" min={0} {...F("own_contribution")} /></Field>
              <Field label="Scholarship (₹)"><Input type="number" min={0} {...F("scholarship_amount")} /></Field>
              <Field label="Family annual income (₹)"><Input type="number" min={0} {...F("family_annual_income")} /></Field>
              <Field label="Existing liabilities (₹)"><Input type="number" min={0} {...F("existing_liabilities")} /></Field>
              <Field label="Existing monthly EMIs (₹)"><Input type="number" min={0} {...F("existing_monthly_emi")} /></Field>
              <div />
              <label className="flex items-center gap-2 text-sm sm:col-span-3"><input type="checkbox" checked={finFlags.collateral_offered} onChange={(e) => setFinFlags({ ...finFlags, collateral_offered: e.target.checked })} className="size-4 accent-[var(--primary)]" /> I can offer collateral</label>
              {finFlags.collateral_offered && (
                <>
                  <Field label="Collateral type"><Input {...F("collateral_type")} placeholder="e.g. residential property, fixed deposit" /></Field>
                  <Field label="Estimated value (₹)"><Input type="number" min={0} {...F("collateral_value")} /></Field>
                </>
              )}
              <label className="flex items-start gap-2 text-sm sm:col-span-3"><input type="checkbox" checked={finFlags.credit_check_consent} onChange={(e) => setFinFlags({ ...finFlags, credit_check_consent: e.target.checked })} className="mt-0.5 size-4" /> I authorise the bank to obtain a credit report for me and my co-applicant for assessing this application.</label>
            </CardContent>
          </Card>
        </div>
      )}

      {step === 5 && (
        <Card>
          <CardHeader><CardTitle>Co-applicant information</CardTitle><CardDescription>Parent or guardian who will co-sign the loan. The first co-applicant is treated as primary.</CardDescription></CardHeader>
          <CardContent className="space-y-4">
            {coapps.map((c, i) => {
              const set = (k: keyof CoApplicant) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => setCoapps(coapps.map((x, j) => (j === i ? { ...x, [k]: e.target.value } : x)));
              return (
                <div key={i} className="rounded-lg border p-4">
                  <div className="mb-3 flex items-center justify-between">
                    <p className="text-sm font-medium">{i === 0 ? "Primary co-applicant" : `Co-applicant ${i + 1}`}</p>
                    {coapps.length > 1 && <Button size="sm" variant="ghost" onClick={() => setCoapps(coapps.filter((_, j) => j !== i))}><Trash2 className="text-destructive" /> Remove</Button>}
                  </div>
                  <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                    <Field label="Full name" required><Input value={c.full_name} onChange={set("full_name")} /></Field>
                    <Field label="Relationship"><NativeSelect value={c.relationship_to_student} onChange={set("relationship_to_student")}><option value="father">Father</option><option value="mother">Mother</option><option value="guardian">Guardian</option><option value="spouse">Spouse</option><option value="sibling">Sibling</option><option value="other">Other</option></NativeSelect></Field>
                    <Field label="Date of birth"><Input type="date" value={c.date_of_birth} onChange={set("date_of_birth")} /></Field>
                    <Field label="Occupation"><NativeSelect value={c.occupation_type} onChange={set("occupation_type")}><option value="salaried">Salaried</option><option value="self_employed">Self-employed</option><option value="retired">Retired</option><option value="other">Other</option></NativeSelect></Field>
                    <Field label="Employer / business"><Input value={c.employer_name} onChange={set("employer_name")} /></Field>
                    <Field label="Annual income (₹)"><Input type="number" min={0} value={c.annual_income} onChange={set("annual_income")} /></Field>
                    <Field label="Existing monthly EMIs (₹)"><Input type="number" min={0} value={c.existing_monthly_emi} onChange={set("existing_monthly_emi")} /></Field>
                    <Field label="Phone"><Input value={c.phone} onChange={set("phone")} /></Field>
                    <Field label="Email"><Input type="email" value={c.email} onChange={set("email")} /></Field>
                    <Field label="PAN"><Input value={c.pan_number} onChange={set("pan_number")} className="uppercase" maxLength={10} /></Field>
                  </div>
                </div>
              );
            })}
            {coapps.length < 3 && <Button variant="outline" onClick={() => setCoapps([...coapps, emptyCo()])}><Plus /> Add co-applicant</Button>}
          </CardContent>
        </Card>
      )}

      {step === 6 && <DocumentManager applicationId={app.id} loanProductId={app.loan_product_id} documents={app.documents} editable onChange={reload} />}

      {step === 7 && (
        <div className="space-y-6">
          <Card>
            <CardHeader><CardTitle>Review your application</CardTitle><CardDescription>Check everything before submitting. After submission, EDVANCE automatically checks your documents.</CardDescription></CardHeader>
            <CardContent className="space-y-6">
              <section><h4 className="mb-2 text-sm font-semibold">Personal</h4><KeyValue cols={3} items={[["Name", app.applicant_name], ["Date of birth", date(app.applicant_dob)], ["PAN", app.applicant_pan], ["Phone", app.applicant_phone], ["Address", [app.applicant_address, app.applicant_city, app.applicant_state].filter(Boolean).join(", ")], ["Aadhaar (last 4)", app.applicant_aadhaar_last4]]} /></section>
              <section><h4 className="mb-2 text-sm font-semibold">Course</h4><KeyValue cols={3} items={[["Institution", app.institution_name], ["Course", app.course_name], ["Duration", app.course_duration_months ? `${app.course_duration_months} months` : null], ["Level", titleCase(app.course_level)], ["Country", app.study_country], ["Admission", titleCase(app.admission_status)]]} /></section>
              <section><h4 className="mb-2 text-sm font-semibold">Loan & finances</h4><KeyValue cols={3} items={[["Product", app.loan_product?.name], ["Requested", money(app.requested_amount)], ["Tenure", app.tenure_months ? `${app.tenure_months} months` : null], ["Total course cost", money(app.financial?.total_course_cost)], ["Family income", money(app.financial?.family_annual_income)], ["Collateral", app.financial?.collateral_offered ? `${app.financial.collateral_type || "Yes"} · ${money(app.financial.collateral_value)}` : "No"]]} /></section>
              <section><h4 className="mb-2 text-sm font-semibold">Academics</h4>{app.academic_records.map((r) => <p key={r.id} className="text-sm">{r.examination || titleCase(r.level)} · {r.percentage ?? "—"}% · {r.passing_year}</p>)}</section>
              <section><h4 className="mb-2 text-sm font-semibold">Co-applicants</h4>{app.co_applicants.map((c) => <p key={c.id} className="text-sm">{c.full_name} ({titleCase(c.relationship_to_student)}) · {titleCase(c.occupation_type)} · {money(c.annual_income)}</p>)}</section>
              <section><h4 className="mb-2 text-sm font-semibold">Documents ({app.documents.length})</h4><ul className="text-sm">{app.documents.map((d) => <li key={d.id}>{d.declared_type_label}: {d.current_version?.original_filename}</li>)}</ul></section>
            </CardContent>
          </Card>
          <Alert variant="info" title="What happens next">
            Your documents are classified and read automatically, checked for completeness and compared with your form. You will be notified if anything is missing. An automated check is not a loan approval; a bank officer makes the final decision.
          </Alert>
        </div>
      )}

      {step === 7 && busy && <p role="status" className="mt-6 text-sm text-muted-foreground">Submitting and checking your documents. This can take a minute, so please keep this page open.</p>}
      <div className="mt-6 flex items-center justify-between gap-3">
        <Button variant="outline" onClick={() => go(step - 1)} disabled={step === 1 || busy}><ChevronLeft /> Back</Button>
        {step < 7 ? (
          <Button onClick={() => go(step + 1)} loading={busy}>Save & continue <ChevronRight /></Button>
        ) : (
          <Button onClick={submit} loading={busy} size="lg"><Send /> {app.status === "INCOMPLETE" ? "Resubmit application" : "Submit application"}</Button>
        )}
      </div>
    </>
  );
}
