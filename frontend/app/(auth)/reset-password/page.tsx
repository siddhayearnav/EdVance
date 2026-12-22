"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, useSyncExternalStore } from "react";
import { LockKeyhole } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Field } from "@/components/ui/label";
import { ErrorText } from "@/components/common";
import { ApiError, api, errorMessage } from "@/lib/api";
import { useAuth } from "@/lib/auth";

// The token is in the part of the address after "#", which browsers never send to a server.
function subscribe(onChange: () => void) {
  window.addEventListener("hashchange", onChange);
  return () => window.removeEventListener("hashchange", onChange);
}
const readToken = () => new URLSearchParams(window.location.hash.slice(1)).get("token");

export default function ResetPasswordPage() {
  const { setUser } = useAuth();
  const router = useRouter();
  const token = useSyncExternalStore<string | null | undefined>(subscribe, readToken, () => undefined);
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<{ password?: string; confirm?: string }>({});
  const [refused, setRefused] = useState(false);
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setFieldErrors({});
    if (password !== confirm) {
      setFieldErrors({ confirm: "Passwords do not match" });
      return;
    }
    setBusy(true);
    try {
      await api.post("/auth/reset-password", { token, new_password: password });
      setUser(null); // every session was signed out, including one in this browser
      toast.success("Password changed. Sign in with your new password.");
      router.replace("/login");
    } catch (err) {
      const weak = err instanceof ApiError && err.fieldErrors.find((f) => f.field === "new_password");
      if (weak) setFieldErrors({ password: weak.message.replace(/^Value error, /, "") });
      else if (err instanceof ApiError && err.status === 400) setRefused(true);
      else setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  if (token === undefined) return null; // the address is only readable in the browser
  return (
    <div>
      <div className="mb-5 grid size-12 place-items-center rounded-xl border border-line bg-raised text-brass"><LockKeyhole className="size-5" /></div>
      {!token || refused ? (
        <div role="alert">
          <h2 className="font-display text-4xl font-extrabold tracking-[-.06em]">This link no longer works</h2>
          <p className="mt-2 text-muted-foreground">Reset links work once and expire after a while. Request a new one to continue.</p>
          <Button asChild size="lg" className="mt-7 w-full"><Link href="/forgot-password">Request a new link</Link></Button>
        </div>
      ) : (
        <>
          <h2 className="font-display text-4xl font-extrabold tracking-[-.06em]">Choose a new password</h2>
          <p className="mt-2 text-muted-foreground">You will be signed out on every device.</p>
          <form onSubmit={submit} className="mt-7 space-y-4">
            <ErrorText>{error}</ErrorText>
            <Field label="New password" error={fieldErrors.password} hint="At least 8 characters with letters and numbers" required>
              <Input type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="new-password" required className="h-12" />
            </Field>
            <Field label="Confirm new password" error={fieldErrors.confirm} required>
              <Input type="password" value={confirm} onChange={(e) => setConfirm(e.target.value)} autoComplete="new-password" required className="h-12" />
            </Field>
            <Button type="submit" size="lg" className="mt-2 w-full" loading={busy}>Change password</Button>
          </form>
        </>
      )}
      <p className="mt-5 text-center text-sm text-muted-foreground">
        <Link href="/login" className="font-bold text-brass hover:underline">Back to sign in</Link>
      </p>
    </div>
  );
}
