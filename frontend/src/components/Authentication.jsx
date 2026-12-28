import { useEffect, useRef, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import "./authentication.css";

const iconPaths = {
  platform: "M4 21V5a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2v16M2 21h20M9 21v-4h6v4M8 7h2m4 0h2M8 12h2m4 0h2",
  briefcase: "M8 7V5a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2M3 13h18m-11 0v2h4v-2M5 7h14a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V9a2 2 0 0 1 2-2Z",
  users: "M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2m20 0v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75M13 7a4 4 0 1 1-8 0 4 4 0 0 1 8 0Z",
  chart: "M3 3v16a2 2 0 0 0 2 2h16M8 16v-3m5 3V9m5 7V5",
  eye: "M2.06 12.35a1 1 0 0 1 0-.7 10.75 10.75 0 0 1 19.88 0 1 1 0 0 1 0 .7 10.75 10.75 0 0 1-19.88 0ZM15 12a3 3 0 1 1-6 0 3 3 0 0 1 6 0Z",
  eyeOff: "M2 2l20 20M10.73 5.08A10.75 10.75 0 0 1 22 12a10.72 10.72 0 0 1-2.13 3.21M6.61 6.61A10.75 10.75 0 0 0 2 12a10.75 10.75 0 0 0 15.39 5.39M9.88 9.88a3 3 0 0 0 4.24 4.24",
};

const features = [
  ["briefcase", "Industry-inspired projects"],
  ["users", "AI-powered virtual workplace"],
  ["chart", "Personalised performance insights"],
];

function Icon({ name }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75"
      strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false">
      <path d={iconPaths[name]} />
    </svg>
  );
}

export default function Authentication() {
  const { login, register } = useAuth();
  const { key, pathname } = useLocation();
  const registering = pathname.replace(/\/+$/, "").toLowerCase() === "/register";
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [visiblePasswordKey, setVisiblePasswordKey] = useState(null);
  const submitting = useRef(false);
  const heading = useRef(null);
  const previousLocation = useRef(key);
  const passwordVisible = visiblePasswordKey === key;

  useEffect(() => {
    if (previousLocation.current === key) return;
    previousLocation.current = key;
    heading.current.focus();
    setError(null);
    setVisiblePasswordKey(null);
  }, [key]);

  async function submit(event) {
    event.preventDefault();
    if (submitting.current) return;
    const data = new FormData(event.currentTarget);
    const email = data.get("email");
    const password = data.get("password");
    submitting.current = true;
    setBusy(true);
    setError(null);
    try {
      if (registering) await register({ email, password, fullName: data.get("name") });
      else await login(email, password);
    } catch (err) {
      setError({ key, message: err.message, field: err.detail?.field });
    } finally {
      submitting.current = false;
      setBusy(false);
    }
  }

  const preventSwitchWhileBusy = event => {
    if (submitting.current) event.preventDefault();
  };
  const fieldError = field => error?.key === key && error.field === field
    ? { "aria-invalid": true, "aria-describedby": "authentication-error" }
    : {};

  return (
    <main className="authentication">
      <section className="authentication-intro" aria-labelledby="authentication-intro-title">
        <div className="authentication-brand">
          <span className="authentication-brand-icon"><Icon name="platform" /></span>
          <span>AI Internship Simulator</span>
        </div>
        <div className="authentication-story">
          <p className="authentication-eyebrow">AI-powered internship simulation</p>
          <h2 id="authentication-intro-title">Bridge the gap between learning and working.</h2>
          <p className="authentication-description">
            Experience a professional workplace, apply your skills to practical projects and grow through personalised feedback.
          </p>
          <ul className="authentication-features">
            {features.map(([icon, label]) => <li key={icon}><Icon name={icon} />{label}</li>)}
          </ul>
        </div>
        <p className="authentication-tagline">Learn. Experience. Evolve.</p>
      </section>

      <section className="authentication-panel" aria-labelledby="authentication-heading">
        <div className="authentication-content">
          <h1 id="authentication-heading" tabIndex={-1} ref={heading}>
            {registering ? "Create your account" : "Welcome back"}
          </h1>
          <p className="authentication-subtitle">
            {registering ? "Begin your professional learning journey." : "Sign in to continue your internship journey."}
          </p>
          <div className="authentication-switch" role="group" aria-label="Authentication view">
            <Link to="/login" aria-current={!registering ? "page" : undefined} aria-disabled={busy}
              onClick={event => { if (!registering || submitting.current) event.preventDefault(); }}>Log in</Link>
            <Link to="/register" aria-current={registering ? "page" : undefined} aria-disabled={busy}
              onClick={event => { if (registering || submitting.current) event.preventDefault(); }}>Register</Link>
          </div>

          <form key={key} className="authentication-form" onSubmit={submit} aria-busy={busy}>
            {registering && (
              <div className="authentication-field">
                <label htmlFor="authentication-name">Full name</label>
                <input id="authentication-name" name="name" placeholder="Enter your full name" autoComplete="name"
                  maxLength={200} required {...fieldError("full_name")} />
              </div>
            )}
            <div className="authentication-field">
              <label htmlFor="authentication-email">Email address</label>
              <input id="authentication-email" type="email" name="email" placeholder="Enter your email" autoComplete="email"
                minLength={5} maxLength={255} required {...fieldError("email")} />
            </div>
            <div className="authentication-field">
              <label htmlFor="authentication-password">Password</label>
              <div className="authentication-password">
                <input id="authentication-password" type={passwordVisible ? "text" : "password"} name="password"
                  placeholder="Enter your password" autoComplete={registering ? "new-password" : "current-password"}
                  minLength={registering ? 8 : undefined} maxLength={128} required {...fieldError("password")} />
                <button type="button" className="authentication-visibility"
                  aria-label={passwordVisible ? "Hide password" : "Show password"}
                  aria-controls="authentication-password" onClick={() => setVisiblePasswordKey(passwordVisible ? null : key)}>
                  <Icon name={passwordVisible ? "eyeOff" : "eye"} />
                </button>
              </div>
            </div>
            {error?.key === key && <p id="authentication-error" className="authentication-error" role="alert">{error.message}</p>}
            <button type="submit" className="authentication-submit" disabled={busy}>
              {registering ? (busy ? "Creating account…" : "Create account") : (busy ? "Signing in…" : "Sign in")}
            </button>
          </form>
          <p className="authentication-alternate">
            {registering ? "Already have an account?" : "New to the platform?"}{" "}
            <Link to={registering ? "/login" : "/register"} aria-disabled={busy} onClick={preventSwitchWhileBusy}>
              {registering ? "Log in" : "Register"}
            </Link>
          </p>
        </div>
      </section>
    </main>
  );
}
