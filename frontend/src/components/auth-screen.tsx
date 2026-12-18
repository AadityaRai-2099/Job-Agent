import { useState, type FormEvent } from "react";
import { useMutation } from "@tanstack/react-query";
import { ArrowRight, BriefcaseBusiness, CheckCircle2 } from "lucide-react";
import { api } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";

type Props = { onAuthenticated: () => void };

export function AuthScreen({ onAuthenticated }: Props) {
  const [registering, setRegistering] = useState(false);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [dateOfBirth, setDateOfBirth] = useState("");
  const auth = useMutation({
    mutationFn: () =>
      registering
        ? api.register({
            username,
            password,
            date_of_birth: formatDateOfBirth(dateOfBirth),
          })
        : api.login({
            username,
            password,
            ...(dateOfBirth
              ? { date_of_birth: formatDateOfBirth(dateOfBirth) }
              : {}),
          }),
    onSuccess: onAuthenticated,
  });

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    auth.mutate();
  }

  return (
    <main className="grid min-h-screen bg-background lg:grid-cols-[1fr_0.92fr]">
      <section className="relative hidden overflow-hidden bg-[#101b35] px-12 py-10 text-white lg:flex lg:flex-col lg:justify-between xl:px-20">
        <div className="absolute -right-32 -top-32 size-[34rem] rounded-full border border-white/10" />
        <div className="absolute -right-16 -top-16 size-[22rem] rounded-full border border-white/10" />
        <Brand light />
        <div className="relative max-w-xl pb-16">
          <span className="mb-5 inline-flex items-center gap-2 rounded-full border border-white/15 bg-white/5 px-3 py-1.5 text-xs text-blue-100">
            <span className="size-1.5 rounded-full bg-emerald-400" />
            A clearer way to find your next role
          </span>
          <h1 className="text-5xl font-semibold leading-[1.12] tracking-tight xl:text-6xl">
            Make your next move{" "}
            <span className="text-blue-300">with confidence.</span>
          </h1>
          <p className="mt-6 max-w-md text-base leading-7 text-slate-300">
            Bring your job search into one calm, focused workspace. Find
            opportunities and keep the details in view.
          </p>
          <div className="mt-10 flex flex-col gap-3 text-sm text-slate-200">
            {[
              "Opportunities gathered around your goals",
              "Trust signals surfaced beside every listing",
              "Your account stays protected by a secure session",
            ].map((line) => (
              <p className="flex items-center gap-3" key={line}>
                <CheckCircle2 className="size-4 text-blue-300" />
                {line}
              </p>
            ))}
          </div>
        </div>
        <p className="text-xs text-slate-400">Your search. Your pace.</p>
      </section>

      <section className="flex items-center justify-center px-6 py-10">
        <div className="w-full max-w-[410px]">
          <div className="mb-10 lg:hidden">
            <Brand />
          </div>
          <div className="mb-8">
            <p className="text-sm font-medium text-primary">
              {registering ? "Create your account" : "Welcome back"}
            </p>
            <h2 className="mt-2 text-3xl font-semibold tracking-tight">
              {registering ? "Start your search" : "Sign in to your workspace"}
            </h2>
            <p className="mt-2 text-sm text-muted-foreground">
              {registering
                ? "Set up your secure Job Agent account."
                : "Pick up where you left off."}
            </p>
          </div>

          <Card className="border-border/80">
            <CardContent className="p-6">
              <form className="space-y-4" onSubmit={submit}>
                <label className="block space-y-1.5 text-sm font-medium">
                  Username
                  <Input
                    autoComplete="username"
                    minLength={registering ? 3 : 1}
                    maxLength={32}
                    onChange={(event) => setUsername(event.target.value)}
                    required
                    value={username}
                  />
                </label>
                <label className="block space-y-1.5 text-sm font-medium">
                  Password
                  <Input
                    autoComplete={registering ? "new-password" : "current-password"}
                    minLength={registering ? 12 : 1}
                    maxLength={128}
                    onChange={(event) => setPassword(event.target.value)}
                    required
                    type="password"
                    value={password}
                  />
                  {registering && (
                    <span className="block text-xs font-normal text-muted-foreground">
                      Use at least 12 characters.
                    </span>
                  )}
                </label>
                <label className="block space-y-1.5 text-sm font-medium">
                  Date of birth{" "}
                  <span className="font-normal text-muted-foreground">
                    {registering ? "" : "(if requested)"}
                  </span>
                  <Input
                    autoComplete="bday"
                    max={new Date().toISOString().slice(0, 10)}
                    onChange={(event) => setDateOfBirth(event.target.value)}
                    required={registering}
                    type="date"
                    value={dateOfBirth}
                  />
                  {registering && (
                    <span className="block text-xs font-normal text-muted-foreground">
                      You must be 18 or older to register.
                    </span>
                  )}
                </label>
                {auth.error && (
                  <p
                    aria-live="polite"
                    className="rounded-lg border border-destructive/20 bg-destructive/5 px-3 py-2 text-sm text-destructive"
                    role="alert"
                  >
                    {auth.error.message}
                  </p>
                )}
                <Button className="w-full" disabled={auth.isPending} type="submit">
                  {auth.isPending
                    ? "Please wait…"
                    : registering
                      ? "Create account"
                      : "Sign in"}
                  {!auth.isPending && <ArrowRight className="size-4" />}
                </Button>
              </form>
            </CardContent>
          </Card>
          <p className="mt-6 text-center text-sm text-muted-foreground">
            {registering ? "Already have an account?" : "New to Job Agent?"}{" "}
            <button
              className="font-medium text-primary underline-offset-4 hover:underline"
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

function formatDateOfBirth(value: string) {
  const [year, month, day] = value.split("-");
  return `${day}/${month}/${year}`;
}

function Brand({ light = false }: { light?: boolean }) {
  return (
    <div className={`flex items-center gap-3 ${light ? "text-white" : "text-foreground"}`}>
      <span className="grid size-10 place-items-center rounded-xl bg-primary text-primary-foreground">
        <BriefcaseBusiness className="size-5" />
      </span>
      <span className="text-base font-semibold tracking-tight">jobagent</span>
    </div>
  );
}