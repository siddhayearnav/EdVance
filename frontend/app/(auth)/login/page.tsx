"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { ArrowRight, Eye, EyeOff, LockKeyhole } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Field } from "@/components/ui/label";
import { ErrorText } from "@/components/common";
import { api, errorMessage } from "@/lib/api";
import { homeFor, useAuth } from "@/lib/auth";
import type { User } from "@/types";

export default function LoginPage() {
  const { user, setUser } = useAuth();
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [visible, setVisible] = useState(false);

  useEffect(() => {
    if (user) router.replace(homeFor(user.role));
  }, [user, router]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const u = await api.post<User>("/auth/login", { email, password });
      setUser(u);
      router.replace(homeFor(u.role));
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <div className="mb-5 grid size-12 place-items-center rounded-xl border border-line bg-raised text-primary"><LockKeyhole className="size-5" /></div>
      <h2 className="text-4xl font-semibold tracking-[-.03em]">Welcome back</h2>
      <p className="mt-2 text-muted-foreground">Students, loan managers and administrators sign in here.</p>
      <form onSubmit={submit} className="mt-7 space-y-4">
        <ErrorText>{error}</ErrorText>
        <Field label="Email address">
          <Input type="email" autoComplete="username" value={email} onChange={(e) => setEmail(e.target.value)} required className="h-12" />
        </Field>
        <Field label="Password">
          <span className="relative block">
            <Input type={visible ? "text" : "password"} autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required className="h-12 pr-12" />
            <button type="button" onClick={() => setVisible((v) => !v)} aria-label={visible ? "Hide password" : "Show password"} aria-pressed={visible} className="absolute inset-y-0 right-0 grid w-12 place-items-center text-muted-foreground hover:text-foreground">
              {visible ? <EyeOff className="size-[19px]" /> : <Eye className="size-[19px]" />}
            </button>
          </span>
        </Field>
        <p className="text-right text-sm"><Link href="/forgot-password" className="font-semibold text-primary hover:underline">Forgot password?</Link></p>
        <Button type="submit" size="lg" className="mt-2 w-full" loading={busy}>Sign in <ArrowRight /></Button>
      </form>
      <p className="mt-5 text-center text-sm text-muted-foreground">
        New applicant? <Link href="/register" className="font-semibold text-primary hover:underline">Create an account</Link>
      </p>
      <p className="mt-5 rounded-lg border border-line bg-raised p-3.5 text-sm leading-relaxed text-muted-foreground"><strong className="text-foreground">Demonstration environment.</strong> Use synthetic data only.</p>
    </div>
  );
}
