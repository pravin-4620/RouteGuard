import { lazy, Suspense, useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Route, ArrowRight } from "lucide-react";
import { api, type User } from "./api/client";
const Planner = lazy(() => import("./App"));
const pending = <div className="mapWait">Opening RouteGuard…</div>;

export default function Session() {
  const client = useQueryClient();
  const account = useQuery({
    queryKey: ["account"],
    queryFn: ({ signal }) => api<User>("account/", undefined, "GET", signal),
    staleTime: 0,
    refetchInterval: 60000,
  });
  const [signup, toggle] = useState(location.pathname === "/signup");
  const [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  useEffect(() => {
    const refresh = () => {
      void client.invalidateQueries({ queryKey: ["account"] });
    };
    const changed = (event: StorageEvent) => {
      if (event.key === "account-change") refresh();
    };
    window.addEventListener("storage", changed);
    window.addEventListener("check-account", refresh);
    return () => {
      window.removeEventListener("storage", changed);
      window.removeEventListener("check-account", refresh);
    };
  }, [client]);
  async function authenticate(data: Record<string, unknown>) {
    await client.cancelQueries({ queryKey: ["account"] });
    const user = await api<User>("account/", data);
    toggle(false);
    setError("");
    history.replaceState(null, "", "/");
    client.removeQueries({ predicate: (q) => q.queryKey[0] !== "account" });
    client.setQueryData(["account"], user);
    localStorage.setItem("account-change", String(Date.now()));
  }
  if (account.isPending) return pending;
  if (!account.data)
    return (
      <div className="mapWait">
        <button onClick={() => account.refetch()}>
          Couldn’t connect · Retry
        </button>
      </div>
    );
  if (account.data.username)
    return (
      <Suspense fallback={pending}>
        <Planner
          key={account.data.username}
          user={account.data}
          signOut={() => authenticate({ action: "logout" })}
        />
      </Suspense>
    );
  return (
    <div className="entry">
      <section className="modal">
        <div className="brand">
          <Route />
          RouteGuard
        </div>
        <form
          key={String(signup)}
          onSubmit={async (e) => {
            e.preventDefault();
            if (busy) return;
            const data = Object.fromEntries(new FormData(e.currentTarget));
            setBusy(true);
            setError("");
            try {
              await authenticate({
                ...data,
                action: signup ? "signup" : "login",
              });
            } catch (e) {
              setError((e as Error).message);
            } finally {
              setBusy(false);
            }
          }}
        >
          <h1>{signup ? "Create your account" : "Welcome back"}</h1>
          <p>
            {signup
              ? "Compare truck routes and forecast weather along the way."
              : "Log in to plan your route and check weather ahead."}
          </p>
          <label>
            Username
            <input
              name="username"
              autoComplete="username"
              required
              maxLength={150}
            />
          </label>
          <label>
            Password
            <input
              type="password"
              name={signup ? "password1" : "password"}
              required
              autoComplete={signup ? "new-password" : "current-password"}
            />
          </label>
          {signup && (
            <label>
              Confirm password
              <input
                type="password"
                name="password2"
                required
                autoComplete="new-password"
              />
            </label>
          )}
          {error && (
            <div className="error" role="alert">
              {error}
            </div>
          )}
          <button disabled={busy} className="primary">
            {busy ? "Please wait…" : signup ? "Create account" : "Log in"}
            <ArrowRight />
          </button>
          <button
            disabled={busy}
            type="button"
            onClick={() => {
              toggle(!signup);
              setError("");
              history.replaceState(null, "", signup ? "/login" : "/signup");
            }}
          >
            {signup ? "Already registered? Log in" : "Create an account"}
          </button>
        </form>
      </section>
    </div>
  );
}
