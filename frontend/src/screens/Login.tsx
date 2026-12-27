import { useState, type FormEvent } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { ArrowRight, ShieldCheck } from "lucide-react";
import { useAuth } from "../auth/useAuth";
import { HOME } from "../auth/roles";

export default function Login() {
  const [email, setEmail] = useState("amina@bank-fintech.com");
  const [password, setPassword] = useState("sentinelrisk");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const { login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  // Page demandée avant d'être renvoyé au login (ex. /dashboard?feed=polling)
  const from = (location.state as { from?: string } | null)?.from;

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      const u = await login(email, password);
      navigate(from && from !== "/login" ? from : HOME[u.role], { replace: true });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Connexion impossible.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="login-page">
      <div className="login-card">
        <div className="brand login-brand">
          <div className="brand-mark"><ShieldCheck size={22} /></div>
          <div><b>SentinelRisk</b><small>RISK INTELLIGENCE PLATFORM</small></div>
        </div>
        <div className="login-heading">
          <div className="eyebrow">WELCOME BACK</div>
          <h1>Sign in to your workspace</h1>
          <p>Access your risk monitoring and review console.</p>
        </div>
        <form onSubmit={submit}>
          <label>Email address
            <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
          </label>
          <label>Password
            <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} required />
          </label>
          {error && <p className="form-error">{error}</p>}
          <button className="btn primary full" type="submit" disabled={loading}>
            {loading ? "Signing in…" : <>Sign in <ArrowRight size={16} /></>}
          </button>
        </form>
        <div className="login-foot">
          <ShieldCheck size={14} /> Mock accounts: amina@ · karim@ · sofia@ · mehdi@bank-fintech.com
        </div>
      </div>
      <div className="login-side">
        <div className="login-glow" />
        <div className="login-side-content">
          <div className="eyebrow">INTELLIGENT FRAUD PREVENTION</div>
          <h2>Clarity in every<br /><span>risk decision.</span></h2>
          <p>One workspace to monitor transactions, understand model behavior and keep human oversight at the center.</p>
          <div className="login-stat-row">
            <div><b>24.8k</b><small>Transactions monitored</small></div>
            <div><b>99.9%</b><small>Platform availability*</small></div>
          </div>
          <small className="login-disclaimer">*Illustrative demo figures</small>
        </div>
      </div>
    </div>
  );
}