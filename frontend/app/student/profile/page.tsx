"use client";
import { useState } from "react";
import { toast } from "sonner";
import { Card, CardContent, CardDescription, CardHeader, CardTitle, CardFooter } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input, NativeSelect, Textarea } from "@/components/ui/input";
import { Field } from "@/components/ui/label";
import { LoadingBlock, PageHeader } from "@/components/common";
import { useApi } from "@/hooks/use-api";
import { api, errorMessage } from "@/lib/api";
import { useAuth } from "@/lib/auth";

type Profile = Record<string, string | null>;
const FIELDS = ["full_name", "phone", "date_of_birth", "gender", "nationality", "address_line", "city", "state", "postal_code", "pan_number", "aadhaar_last4", "passport_number"];

export default function ProfilePage() {
  const { refresh } = useAuth();
  const { data, loading } = useApi<Profile>("/students/me");
  const [form, setForm] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [pw, setPw] = useState({ current_password: "", new_password: "" });
  const [pwBusy, setPwBusy] = useState(false);

  // Reset the form whenever a new profile is loaded (state adjusted during render, not in an effect)
  const [formFor, setFormFor] = useState<Profile | null>(null);
  if (data && data !== formFor) {
    setFormFor(data);
    setForm(Object.fromEntries(FIELDS.map((k) => [k, data[k] ?? ""])));
  }
  const F = (k: string) => ({ value: form[k] || "", onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) => setForm({ ...form, [k]: e.target.value }) });

  async function save() {
    setBusy(true);
    try {
      await api.put("/students/me", Object.fromEntries(Object.entries(form).map(([k, v]) => [k, v.trim() === "" ? null : v.trim()])));
      await refresh();
      toast.success("Profile updated. New applications will be pre-filled with these details.");
    } catch (e) {
      toast.error(errorMessage(e));
    } finally {
      setBusy(false);
    }
  }
  async function changePassword() {
    setPwBusy(true);
    try {
      await api.post("/auth/change-password", pw);
      setPw({ current_password: "", new_password: "" });
      toast.success("Password changed. Other sessions were signed out.");
    } catch (e) {
      toast.error(errorMessage(e));
    } finally {
      setPwBusy(false);
    }
  }

  if (loading && !data) return <LoadingBlock rows={6} />;
  return (
    <>
      <PageHeader title="Profile settings" description={data?.email || undefined} />
      <div className="grid gap-6 lg:grid-cols-[2fr_1fr]">
        <Card>
          <CardHeader><CardTitle>Personal details</CardTitle><CardDescription>Used to pre-fill new applications.</CardDescription></CardHeader>
          <CardContent className="grid gap-4 sm:grid-cols-2">
            <Field label="Full name"><Input {...F("full_name")} /></Field>
            <Field label="Mobile"><Input {...F("phone")} /></Field>
            <Field label="Date of birth"><Input type="date" {...F("date_of_birth")} /></Field>
            <Field label="Gender"><NativeSelect {...F("gender")}><option value="">Select</option><option value="female">Female</option><option value="male">Male</option><option value="other">Other</option><option value="undisclosed">Prefer not to say</option></NativeSelect></Field>
            <Field label="Nationality"><Input {...F("nationality")} /></Field>
            <Field label="PIN code"><Input {...F("postal_code")} /></Field>
            <Field label="Address" className="sm:col-span-2"><Textarea rows={2} {...F("address_line")} /></Field>
            <Field label="City"><Input {...F("city")} /></Field>
            <Field label="State"><Input {...F("state")} /></Field>
            <Field label="PAN"><Input {...F("pan_number")} className="uppercase" maxLength={10} /></Field>
            <Field label="Aadhaar (last 4 digits)"><Input {...F("aadhaar_last4")} maxLength={4} /></Field>
            <Field label="Passport number"><Input {...F("passport_number")} className="uppercase" /></Field>
          </CardContent>
          <CardFooter className="justify-end"><Button onClick={save} loading={busy}>Save profile</Button></CardFooter>
        </Card>
        <Card className="h-fit">
          <CardHeader><CardTitle>Change password</CardTitle></CardHeader>
          <CardContent className="space-y-3">
            <Field label="Current password"><Input type="password" value={pw.current_password} onChange={(e) => setPw({ ...pw, current_password: e.target.value })} /></Field>
            <Field label="New password" hint="At least 8 characters with letters and numbers"><Input type="password" value={pw.new_password} onChange={(e) => setPw({ ...pw, new_password: e.target.value })} /></Field>
          </CardContent>
          <CardFooter className="justify-end"><Button variant="outline" onClick={changePassword} loading={pwBusy} disabled={!pw.current_password || !pw.new_password}>Update password</Button></CardFooter>
        </Card>
      </div>
    </>
  );
}
