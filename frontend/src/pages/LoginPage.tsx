import { SchoolBrand } from "@/components/SchoolBrand";
import { useState, type FormEvent } from "react";
import { useAuth } from "@/lib/auth";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Field, Input } from "@/components/ui/input";

export default function LoginPage() {
  const { login } = useAuth();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await login(username, password);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-gradient-to-br from-blue-50 to-pink-50 p-4">
      <Card className="w-full max-w-sm">
        <CardHeader>
          <SchoolBrand className="justify-center" imgClassName="h-16 max-w-[10rem]" textClassName="text-xl" />
          <CardTitle className="text-center text-base">Check-in system</CardTitle>
          <p className="text-center text-sm text-muted-foreground">เข้าสู่ระบบสำหรับเจ้าหน้าที่</p>
        </CardHeader>
        <CardContent>
          <form onSubmit={submit} className="space-y-4">
            <Field label="Username" required><Input value={username} onChange={(e) => setUsername(e.target.value)} autoFocus required /></Field>
            <Field label="Password" required><Input type="password" value={password} onChange={(e) => setPassword(e.target.value)} required /></Field>
            {error && <p className="text-sm text-destructive">{error}</p>}
            <Button type="submit" className="w-full" disabled={busy}>{busy ? "กำลังเข้าสู่ระบบ…" : "เข้าสู่ระบบ"}</Button>
          </form>
        </CardContent>
      </Card>
    </div>
  );
}
