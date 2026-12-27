import { Link, Outlet, useNavigate } from "react-router-dom";
import { roleHomePath, useAuth } from "../context/AuthContext.jsx";

export default function AppLayout() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  async function handleLogout() {
    await logout();
    navigate("/login", { replace: true });
  }

  return (
    <div className="min-h-screen flex flex-col bg-slate-50 text-slate-900">
      <header className="sticky top-0 z-10 border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-4 py-3 sm:px-6">
          <Link to="/" className="text-lg font-bold tracking-tight text-blue-600">
            CampusHire
          </Link>
          <nav className="flex items-center gap-3 text-sm font-medium text-slate-600 sm:gap-4">
            <Link to="/" className="hover:text-slate-900">
              Status
            </Link>
            {user ? (
              <>
                <Link to={roleHomePath(user.role)} className="hover:text-slate-900">
                  Dashboard
                </Link>
                <span className="hidden text-xs text-slate-500 sm:inline">
                  {user.name} ({user.role})
                </span>
                <button
                  type="button"
                  onClick={handleLogout}
                  className="rounded-lg border border-slate-300 px-3 py-1.5 text-slate-700 hover:bg-slate-50"
                >
                  Logout
                </button>
              </>
            ) : (
              <>
                <Link to="/login" className="hover:text-slate-900">
                  Login
                </Link>
                <Link
                  to="/register"
                  className="rounded-lg bg-blue-600 px-3 py-1.5 text-white hover:bg-blue-700"
                >
                  Register
                </Link>
              </>
            )}
          </nav>
        </div>
      </header>

      <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-8 sm:px-6">
        <Outlet />
      </main>

      <footer className="border-t border-slate-200 bg-white py-4 text-center text-xs text-slate-500">
        CampusHire — Clash-Free Campus Placement Interview Scheduler
      </footer>
    </div>
  );
}
