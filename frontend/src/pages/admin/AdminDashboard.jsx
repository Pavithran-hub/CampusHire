import { useAuth } from "../../context/AuthContext.jsx";

export default function AdminDashboard() {
  const { user } = useAuth();
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-bold">Admin Dashboard</h1>
      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <p className="text-sm text-slate-700">
          Signed in as <span className="font-semibold">{user.name}</span> ({user.email}) — Role:{" "}
          <span className="rounded bg-purple-100 px-2 py-0.5 text-xs font-medium text-purple-800">
            {user.role}
          </span>
        </p>
        <p className="mt-2 text-sm text-slate-500">
          Companies, recruiters, student verification, drive publishing, reports, and audit logs arrive in Phases 4–11.
        </p>
      </div>
    </div>
  );
}
