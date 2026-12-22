"use client";
import Link from "next/link";
import { useState } from "react";
import { KeyRound, MailCheck } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Field } from "@/components/ui/label";
import { ErrorText } from "@/components/common";
import { api, errorMessage } from "@/lib/api";

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [sentTo, setSentTo] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api.post("/auth/forgot-password", { email });
      setSentTo(email);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  const Icon = sentTo ? MailCheck : KeyRound;
  return (
    <div>
      <div className="mb-5 grid size-12 place-items-center rounded-xl border border-line bg-raised text-brass"><Icon className="size-5" /></div>
      {sentTo ? (
        <div role="status">
          <h2 className="font-display text-4xl font-extrabold tracking-[-.06em]">Check your email</h2>
          <p className="mt-2 text-muted-foreground">
            If a student account uses <strong className="break-words text-foreground">{sentTo}</strong>, a reset link is on its way. It can take a few minutes, so check your spam folder too.
          </p>
          <Button type="button" variant="outline" size="lg" className="mt-7 w-full" onClick={() => setSentTo(null)}>Use a different email</Button>
        </div>
      ) : (
        <>
          <h2 className="font-display text-4xl font-extrabold tracking-[-.06em]">Forgot your password?</h2>
          <p className="mt-2 text-muted-foreground">Enter the email you signed up with and we will send you a link to choose a new one.</p>
          <form onSubmit={submit} className="mt-7 space-y-4">
            <ErrorText>{error}</ErrorText>
            <Field label="Email address">
              <Input type="email" autoComplete="username" value={email} onChange={(e) => setEmail(e.target.value)} required className="h-12" />
            </Field>
            <Button type="submit" size="lg" className="mt-2 w-full" loading={busy}>Send reset link</Button>
          </form>
        </>
      )}
      <p className="mt-5 text-center text-sm text-muted-foreground">
        <Link href="/login" className="font-bold text-brass hover:underline">Back to sign in</Link>
      </p>
      <p className="mt-5 rounded-lg border border-line bg-raised p-3.5 text-sm leading-relaxed text-muted-foreground"><strong className="text-foreground">Loan managers and administrators:</strong> ask an administrator to reset your password.</p>
    </div>
  );
}
