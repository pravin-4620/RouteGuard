import {
  Route,
  Menu,
  UserRound,
  Bookmark,
  SlidersHorizontal,
  LogOut,
  Shield,
} from "lucide-react";
import { useState } from "react";
import type { User } from "../api/client";
export default function Header({
  user,
  go,
  metric,
  toggle,
  logout,
}: {
  user: User;
  go: (s: string) => void;
  metric: boolean;
  toggle: () => void;
  logout: () => void;
}) {
  const [open, set] = useState(false);
  return (
    <header>
      <button className="brand" onClick={() => go("")}>
        <Route />
        RouteGuard
      </button>
      <nav>
        <button onClick={() => go("")}>Trip planner</button>
        <button onClick={() => go(user.username ? "trips" : "login")}>
          <Bookmark />
          My trips
        </button>
      </nav>
      <button className="units" onClick={toggle}>
        {metric ? "KM / KG" : "MI / LB"}
      </button>
      {!user.username && (
        <>
          <button onClick={() => go("login")}>Log in</button>
          <button className="join" onClick={() => go("signup")}>
            Create account
          </button>
        </>
      )}
      <button aria-label="Account menu" onClick={() => set(!open)}>
        {user.username ? (
          <>
            <UserRound />
            {user.username.slice(0, 12)}
          </>
        ) : (
          <Menu />
        )}
      </button>
      {open && (
        <div className="menu" onClick={() => set(false)}>
          {user.username ? (
            <>
              <button onClick={() => go("trips")}>
                <Bookmark />
                My trips
              </button>
              <button onClick={() => go("settings")}>
                <SlidersHorizontal />
                Settings
              </button>
              {user.staff && (
                <a href="/admin/">
                  <Shield />
                  Admin
                </a>
              )}
              <button onClick={logout}>
                <LogOut />
                Log out
              </button>
            </>
          ) : (
            <>
              <button onClick={() => go("signup")}>Create account</button>
              <button onClick={() => go("login")}>Log in</button>
            </>
          )}
        </div>
      )}
    </header>
  );
}
