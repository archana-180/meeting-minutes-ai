import { useState } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";
import { errMsg } from "../api.js";
import { useAuth } from "../AuthContext.jsx";

export default function Login({ mode }) {
  const { user, login, register } = useAuth();
  const nav = useNavigate();
  const [f, setF] = useState({ email: "", full_name: "", password: "" });
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  if (user) return <Navigate to="/" replace />;
  const isReg = mode === "register";

  async function submit(e) {
    e.preventDefault();
    setErr(""); setBusy(true);
    try {
      if (isReg) await register(f.email, f.full_name, f.password);
      else await login(f.email, f.password);
      nav("/");
    } catch (ex) {
      setErr(errMsg(ex));
    } finally {
      setBusy(false);
    }
  }
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });

  return (
    <div className="auth-wrap">
      <form className="auth-card" onSubmit={submit}>
        <h1>{isReg ? "Create your account" : "Sign in"}</h1>
        <p className="muted">Recordings and transcripts stay on this computer.</p>
        {isReg && (
          <label>Full name<input required value={f.full_name} onChange={set("full_name")} autoComplete="name" /></label>
        )}
        <label>Email<input type="email" required value={f.email} onChange={set("email")} autoComplete="email" /></label>
        <label>Password<input type="password" required minLength={6} value={f.password} onChange={set("password")}
          autoComplete={isReg ? "new-password" : "current-password"} /></label>
        {err && <div className="alert alert-error">{err}</div>}
        <button className="btn primary" disabled={busy}>{busy ? "Please wait..." : isReg ? "Create account" : "Sign in"}</button>
        <p className="muted small">
          {isReg ? <>Already have an account? <Link to="/login">Sign in</Link></> : <>New here? <Link to="/register">Create an account</Link></>}
        </p>
      </form>
    </div>
  );
}
