import { FormEvent, useState } from "react";
import { api, ApiError, session } from "../api";

export default function Login({ onSignedIn }: { onSignedIn: () => void }) {
  const [tenant, setTenant] = useState("brightpath");
  const [email, setEmail] = useState("cro@brightpath.example");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true); setError(null);
    try {
      const res = await api.login(tenant, email, password);
      session.set(res.access_token);
      onSignedIn();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Sign-in failed");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="login">
      <form onSubmit={submit} className="login-card">
        <div className="brand dark"><span className="logo" aria-hidden>V</span>VendorIQ</div>
        <p className="muted">Third-party vendor risk assessments and executive risk scoring.</p>
        <label>Organization<input value={tenant} onChange={(e) => setTenant(e.target.value)} autoComplete="organization" required /></label>
        <label>Email<input type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="username" required /></label>
        <label>Password<input type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" required /></label>
        {error && <p className="error">{error}</p>}
        <button disabled={busy}>{busy ? "Signing in…" : "Sign in"}</button>
        <p className="hint">Demo: run <code>vendoriq load-sample</code> to create the fictional Brightpath Cloud (sample) tenant, then sign in with a <code>@brightpath.example</code> account. The sample password is in the README.</p>
      </form>
    </div>
  );
}
