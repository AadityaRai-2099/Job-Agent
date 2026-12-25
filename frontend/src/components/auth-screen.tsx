import { useState, type FormEvent } from "react";
import { useMutation } from "@tanstack/react-query";
import { ArrowRight, BriefcaseBusiness, Check } from "lucide-react";
import { api } from "@/lib/api";

type Props = { onAuthenticated: () => void };

export function AuthScreen({ onAuthenticated }: Props) {
  const [registering, setRegistering] = useState(false);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [dateOfBirth, setDateOfBirth] = useState("");
  const auth = useMutation({
    mutationFn: () =>
      registering
        ? api.register({ username, password, date_of_birth: formatDate(dateOfBirth) })
        : api.login({
            username,
            password,
            ...(dateOfBirth ? { date_of_birth: formatDate(dateOfBirth) } : {}),
          }),
    onSuccess: onAuthenticated,
  });

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    auth.mutate();
  }

  return (
    <main className="auth-shell">
      <section className="auth-brand-panel" aria-label="Waypoint introduction">
        <div className="auth-brand"><BrandMark /> <span>Waypoint</span></div>
        <div className="auth-brand-copy">
          <span className="eyebrow">JOB SEARCH WORKSPACE</span>
          <h1>Find your next role.</h1>
          <p>Upload your resume to discover jobs that match your skills and track your applications in one place.</p>
          <div className="auth-feature">
            <span><Check size={14} /></span>
            Personalized job matches
          </div>
        </div>
        <div className="auth-bottom">Alex Morgan <span>Personal workspace</span></div>
      </section>

      <section className="auth-form-panel">
        <div className="auth-mobile-brand"><BrandMark /><span>Waypoint</span></div>
        <div className="auth-form-card">
          <div className="auth-heading">
            <h2>{registering ? "Create account" : "Sign in to Waypoint"}</h2>
            <p>{registering ? "Create your secure job search workspace." : "Enter your details to access your job search workspace."}</p>
          </div>
          <form onSubmit={submit}>
            <label>
              Username
              <input
                autoComplete="username"
                minLength={registering ? 3 : 1}
                maxLength={32}
                onChange={(event) => setUsername(event.target.value)}
                placeholder={registering ? "Choose a username" : "you@example.com"}
                required
                value={username}
              />
            </label>
            <label>
              Password
              <input
                autoComplete={registering ? "new-password" : "current-password"}
                minLength={registering ? 12 : 1}
                maxLength={128}
                onChange={(event) => setPassword(event.target.value)}
                placeholder="Enter your password"
                required
                type="password"
                value={password}
              />
              {registering && <small>Use at least 12 characters.</small>}
            </label>
            <label>
              Date of birth {registering ? "" : <span>(if requested)</span>}
              <input
                autoComplete="bday"
                max={new Date().toISOString().slice(0, 10)}
                onChange={(event) => setDateOfBirth(event.target.value)}
                required={registering}
                type="date"
                value={dateOfBirth}
              />
            </label>
            {auth.error && <p className="auth-error" role="alert">{auth.error.message}</p>}
            <button className="auth-submit" disabled={auth.isPending} type="submit">
              {auth.isPending ? "Please wait…" : registering ? "Create account" : "Sign in"}
              {!auth.isPending && <ArrowRight size={17} />}
            </button>
          </form>
          <p className="auth-switch">
            {registering ? "Already have an account?" : "New to Waypoint?"}
            <button
              onClick={() => {
                auth.reset();
                setRegistering((value) => !value);
                setDateOfBirth("");
              }}
              type="button"
            >
              {registering ? "Sign in" : "Create an account"}
            </button>
          </p>
        </div>
      </section>
    </main>
  );
}

function formatDate(value: string) {
  const [year, month, day] = value.split("-");
  return `${day}/${month}/${year}`;
}

function BrandMark() {
  return (
    <span className="brand-mark" aria-hidden="true">
      <BriefcaseBusiness size={15} />
    </span>
  );
}
