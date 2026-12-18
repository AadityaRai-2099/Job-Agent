import { useQuery } from "@tanstack/react-query";
import { ApiError, api } from "@/lib/api";
import { AuthScreen } from "@/components/auth-screen";
import { Workspace } from "@/components/workspace";

export default function App() {
  const me = useQuery({ queryKey: ["me"], queryFn: api.me, retry: false });

  if (me.isPending) {
    return (
      <main className="grid min-h-screen place-items-center bg-background">
        <div className="flex items-center gap-3 text-sm text-muted-foreground">
          <span className="size-2 animate-pulse rounded-full bg-primary" />
          Connecting to your workspace…
        </div>
      </main>
    );
  }

  if (me.error && !(me.error instanceof ApiError && me.error.status === 401)) {
    return (
      <main className="grid min-h-screen place-items-center bg-background p-6">
        <div className="max-w-md rounded-xl border bg-card p-6 text-center shadow-sm">
          <h1 className="font-semibold">Could not reach Job Agent</h1>
          <p className="mt-2 text-sm text-muted-foreground">
            {me.error.message}. Make sure the backend is running, then try again.
          </p>
          <button
            className="mt-5 text-sm font-medium text-primary underline-offset-4 hover:underline"
            onClick={() => void me.refetch()}
          >
            Try again
          </button>
        </div>
      </main>
    );
  }

  return me.data ? (
    <Workspace user={me.data} />
  ) : (
    <AuthScreen onAuthenticated={() => void me.refetch()} />
  );
}
