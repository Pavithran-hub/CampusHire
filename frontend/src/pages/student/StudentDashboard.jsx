import { useAuth } from "../../context/AuthContext.jsx";

export default function StudentDashboard() {
  const { user } = useAuth();
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-bold">Student Dashboard</h1>
      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <p className="text-sm text-slate-700">
          Signed in as <span className="font-semibold">{user.name}</span> ({user.email}) — Role:{" "}
          <span className="rounded bg-blue-100 px-2 py-0.5 text-xs font-medium text-blue-800">
            {user.role}
          </span>
        </p>
        <p className="mt-2 text-sm text-slate-500">
          Student profile, resume upload, eligible drives, and slot booking screens arrive in Phases 4–6.
        </p>
      </div>
    </div>
  );
}
