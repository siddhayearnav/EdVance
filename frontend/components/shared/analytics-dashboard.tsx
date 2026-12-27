"use client";
import { Activity, AlertTriangle, CheckCircle2, Clock, FileStack, Hourglass, Inbox, XCircle } from "lucide-react";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis, Area, AreaChart } from "recharts";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { EmptyState, LoadingBlock, StatCard } from "@/components/common";
import { useApi } from "@/hooks/use-api";
import { num, pct } from "@/lib/utils";

/* Chart tokens on the white card surface: green, amber, blue. Single-hue charts use series-1;
 * the one multi-series chart uses categorical slots 1-3 in fixed order. */
const SERIES = ["#0b8060", "#d08128", "#4a74b8"];
const GRID = "#c9d4ce";
const AXIS = "#4c5c57";

export interface Overview {
  total_applications: number;
  by_status: Record<string, number>;
  awaiting_processing: number;
  awaiting_manual_verification: number;
  qc: { PASS: number; REVIEW: number; INCOMPLETE: number; PROCESSING: number };
  avg_qc_processing_seconds: number | null;
  manual_review_rate: number | null;
  qc_runs_total: number;
  trend: { date: string; submitted: number; PASS: number; REVIEW: number; INCOMPLETE: number }[];
  common_errors: { code: string; label: string; count: number; example: string }[];
  document_types: { type: string; label: string; count: number }[];
  ocr_accuracy: { available: boolean; reviewed_fields: number; overall: number | null; by_field: { field: string; confirmed: number; corrected: number; accuracy: number }[]; method: string };
  classification_overrides: number;
  decisions: { SANCTIONED: number; REJECTED: number };
}

function ChartTooltip({ active, payload, label }: { active?: boolean; payload?: { name: string; value: number; color: string }[]; label?: string }) {
  if (!active || !payload?.length) return null;
  return (
    <div className="rounded-md border bg-card px-3 py-2 text-xs shadow-md">
      {label && <p className="mb-1 font-medium text-foreground">{label}</p>}
      {payload.map((p) => (
        <p key={p.name} className="flex items-center gap-2 text-muted-foreground">
          <span className="size-2 rounded-full" style={{ background: p.color }} />
          {p.name}: <span className="font-medium tabular text-foreground">{p.value}</span>
        </p>
      ))}
    </div>
  );
}

function HBar({ data, dataKey, nameKey, name, height }: { data: Record<string, unknown>[]; dataKey: string; nameKey: string; name: string; height?: number }) {
  return (
    <ResponsiveContainer width="100%" height={height || Math.max(160, data.length * 38 + 30)}>
      <BarChart data={data} layout="vertical" margin={{ left: 8, right: 24, top: 4, bottom: 4 }} barCategoryGap={8}>
        <CartesianGrid horizontal={false} stroke={GRID} />
        <XAxis type="number" allowDecimals={false} tick={{ fill: AXIS, fontSize: 12 }} axisLine={false} tickLine={false} />
        <YAxis type="category" dataKey={nameKey} width={170} tick={{ fill: AXIS, fontSize: 12 }} axisLine={false} tickLine={false} />
        <Tooltip content={<ChartTooltip />} cursor={{ fill: "rgba(18,67,58,0.06)" }} />
        <Bar dataKey={dataKey} name={name} fill={SERIES[0]} radius={[0, 4, 4, 0]} maxBarSize={22} label={{ position: "right", fill: AXIS, fontSize: 12 }} />
      </BarChart>
    </ResponsiveContainer>
  );
}

export function AnalyticsDashboard({ compact = false }: { compact?: boolean }) {
  const { data, loading, error } = useApi<Overview>("/analytics/overview?days=60");
  if (loading && !data) return <LoadingBlock rows={6} />;
  if (!data) return <p className="text-sm text-destructive">{error}</p>;
  const qcData = [
    { label: "PASS", count: data.qc.PASS },
    { label: "REVIEW", count: data.qc.REVIEW },
    { label: "INCOMPLETE", count: data.qc.INCOMPLETE },
  ];
  return (
    <div className="space-y-6">
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard label="Total applications" value={num(data.total_applications)} icon={FileStack} hint={`${data.decisions.SANCTIONED} sanctioned · ${data.decisions.REJECTED} rejected`} />
        <StatCard label="Awaiting processing" value={num(data.awaiting_processing)} icon={Hourglass} tone="info" hint="Submitted or in the QC pipeline" />
        <StatCard label="Awaiting manual verification" value={num(data.awaiting_manual_verification)} icon={Inbox} tone="warning" />
        <StatCard label="Avg QC processing time" value={data.avg_qc_processing_seconds === null ? "—" : `${data.avg_qc_processing_seconds.toFixed(1)}s`} icon={Clock} hint={`${data.qc_runs_total} completed QC runs`} />
        <StatCard label="QC PASS" value={num(data.qc.PASS)} icon={CheckCircle2} tone="success" hint="Current reports" />
        <StatCard label="QC REVIEW" value={num(data.qc.REVIEW)} icon={AlertTriangle} tone="warning" />
        <StatCard label="QC INCOMPLETE" value={num(data.qc.INCOMPLETE)} icon={XCircle} tone="danger" />
        <StatCard label="Manual review rate" value={pct(data.manual_review_rate)} icon={Activity} hint="Share of QC runs ending in REVIEW" />
      </div>

      {!compact && (
        <>
          <div className="grid gap-6 xl:grid-cols-2">
            <Card>
              <CardHeader><CardTitle>Applications submitted per day</CardTitle><CardDescription>Last 60 days</CardDescription></CardHeader>
              <CardContent>
                {!data.trend.length ? <EmptyState title="No submissions yet" /> : (
                  <ResponsiveContainer width="100%" height={260}>
                    <AreaChart data={data.trend} margin={{ left: -16, right: 8, top: 8 }}>
                      <CartesianGrid vertical={false} stroke={GRID} />
                      <XAxis dataKey="date" tick={{ fill: AXIS, fontSize: 12 }} axisLine={false} tickLine={false} tickFormatter={(d: string) => d.slice(5)} />
                      <YAxis allowDecimals={false} tick={{ fill: AXIS, fontSize: 12 }} axisLine={false} tickLine={false} />
                      <Tooltip content={<ChartTooltip />} cursor={{ stroke: AXIS, strokeDasharray: "3 3" }} />
                      <Area type="monotone" dataKey="submitted" name="Submitted" stroke={SERIES[0]} strokeWidth={2} fill={SERIES[0]} fillOpacity={0.12} dot={{ r: 4, fill: SERIES[0], stroke: "#ffffff", strokeWidth: 2 }} activeDot={{ r: 5 }} />
                    </AreaChart>
                  </ResponsiveContainer>
                )}
              </CardContent>
            </Card>
            <Card>
              <CardHeader><CardTitle>QC outcomes per day</CardTitle><CardDescription>Completed quality-check runs by result</CardDescription></CardHeader>
              <CardContent>
                {!data.trend.length ? <EmptyState title="No QC runs yet" /> : (
                  <ResponsiveContainer width="100%" height={260}>
                    <BarChart data={data.trend} margin={{ left: -16, right: 8, top: 8 }}>
                      <CartesianGrid vertical={false} stroke={GRID} />
                      <XAxis dataKey="date" tick={{ fill: AXIS, fontSize: 12 }} axisLine={false} tickLine={false} tickFormatter={(d: string) => d.slice(5)} />
                      <YAxis allowDecimals={false} tick={{ fill: AXIS, fontSize: 12 }} axisLine={false} tickLine={false} />
                      <Tooltip content={<ChartTooltip />} cursor={{ fill: "rgba(18,67,58,0.06)" }} />
                      <Legend iconType="circle" iconSize={8} wrapperStyle={{ fontSize: 12 }} formatter={(name: string) => <span style={{ color: AXIS }}>{name}</span>} />
                      <Bar dataKey="PASS" stackId="qc" fill={SERIES[0]} stroke="#ffffff" strokeWidth={2} maxBarSize={28} />
                      <Bar dataKey="REVIEW" stackId="qc" fill={SERIES[1]} stroke="#ffffff" strokeWidth={2} maxBarSize={28} />
                      <Bar dataKey="INCOMPLETE" stackId="qc" fill={SERIES[2]} stroke="#ffffff" strokeWidth={2} maxBarSize={28} radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                )}
              </CardContent>
            </Card>
          </div>
          <div className="grid gap-6 xl:grid-cols-3">
            <Card>
              <CardHeader><CardTitle>Current QC results</CardTitle><CardDescription>Latest report per application</CardDescription></CardHeader>
              <CardContent><HBar data={qcData} dataKey="count" nameKey="label" name="Applications" height={170} /></CardContent>
            </Card>
            <Card className="xl:col-span-2">
              <CardHeader><CardTitle>Most common document errors</CardTitle><CardDescription>Failed, warning and unresolved checks in current reports</CardDescription></CardHeader>
              <CardContent>{!data.common_errors.length ? <EmptyState title="No errors recorded" /> : <HBar data={data.common_errors} dataKey="count" nameKey="label" name="Occurrences" />}</CardContent>
            </Card>
          </div>
          <div className="grid gap-6 xl:grid-cols-2">
            <Card>
              <CardHeader><CardTitle>Documents by identified type</CardTitle></CardHeader>
              <CardContent>{!data.document_types.length ? <EmptyState title="No documents yet" /> : <HBar data={data.document_types} dataKey="count" nameKey="label" name="Documents" />}</CardContent>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle>OCR extraction accuracy</CardTitle>
                <CardDescription>{data.ocr_accuracy.method}</CardDescription>
              </CardHeader>
              <CardContent>
                {!data.ocr_accuracy.available ? (
                  <EmptyState title="No ground-truth data yet" description="Accuracy appears once loan managers confirm or correct extracted fields in the verification screen." />
                ) : (
                  <>
                    <p className="mb-3 text-sm">Overall: <span className="font-semibold tabular">{pct(data.ocr_accuracy.overall, 1)}</span> across {data.ocr_accuracy.reviewed_fields} reviewed fields · {data.classification_overrides} document-type overrides</p>
                    <Table>
                      <TableHeader><TableRow><TableHead>Field</TableHead><TableHead className="text-right">Confirmed</TableHead><TableHead className="text-right">Corrected</TableHead><TableHead className="text-right">Accuracy</TableHead></TableRow></TableHeader>
                      <TableBody>
                        {data.ocr_accuracy.by_field.map((f) => (
                          <TableRow key={f.field}><TableCell>{f.field.replace(/_/g, " ")}</TableCell><TableCell className="text-right tabular">{f.confirmed}</TableCell><TableCell className="text-right tabular">{f.corrected}</TableCell><TableCell className="text-right tabular font-medium">{pct(f.accuracy)}</TableCell></TableRow>
                        ))}
                      </TableBody>
                    </Table>
                  </>
                )}
              </CardContent>
            </Card>
          </div>
        </>
      )}
    </div>
  );
}
