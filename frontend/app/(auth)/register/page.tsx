"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Field } from "@/components/ui/label";
import { ErrorText } from "@/components/common";
import { ApiError, api, errorMessage } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { User } from "@/types";

export default function RegisterPage() {
  const { setUser } = useAuth();
  const router = useRouter();
  const [form, setForm] = useState({ full_name: "", email: "", phone: "", password: "", confirm: "" });
  const [error, setError] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement>) => setForm({ ...form, [k]: e.target.value });

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setFieldErrors({});
    if (form.password !== form.confirm) {
      setFieldErrors({ confirm: "Passwords do not match" });
      return;
    }
    setBusy(true);
    try {
      const u = await api.post<User>("/auth/register", { full_name: form.full_name, email: form.email, phone: form.phone || null, password: form.password });
      setUser(u);
      router.replace("/student");
    } catch (err) {
      if (err instanceof ApiError && err.fieldErrors.length) {
        setFieldErrors(Object.fromEntries(err.fieldErrors.map((f) => [f.field, f.message])));
      }
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="space-y-4">
      <div className="mb-2">
        <h2 className="font-display text-4xl font-extrabold tracking-[-.06em]">Create your account</h2>
        <p className="mt-2 text-muted-foreground">Apply for an education loan and track it online.</p>
      </div>
      <ErrorText>{error}</ErrorText>
      <Field label="Full name (as on your ID)" error={fieldErrors.full_name} required>
        <Input value={form.full_name} onChange={set("full_name")} autoComplete="name" required />
      </Field>
      <Field label="Email" error={fieldErrors.email} required>
        <Input type="email" value={form.email} onChange={set("email")} autoComplete="email" required />
      </Field>
      <Field label="Mobile number" error={fieldErrors.phone}>
        <Input value={form.phone} onChange={set("phone")} autoComplete="tel" placeholder="+91 98765 43210" />
      </Field>
      <Field label="Password" error={fieldErrors.password} hint="At least 8 characters with letters and numbers" required>
        <Input type="password" value={form.password} onChange={set("password")} autoComplete="new-password" required />
      </Field>
      <Field label="Confirm password" error={fieldErrors.confirm} required>
        <Input type="password" value={form.confirm} onChange={set("confirm")} autoComplete="new-password" required />
      </Field>
      <Button type="submit" size="lg" className="mt-2 w-full" loading={busy}>Create account</Button>
      <p className="text-center text-sm text-muted-foreground">
        Already registered? <Link href="/login" className="font-bold text-brass hover:underline">Sign in</Link>
      </p>
    </form>
  );
}
