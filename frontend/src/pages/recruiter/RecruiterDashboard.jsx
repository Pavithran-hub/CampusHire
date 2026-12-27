import { useAuth } from "../../context/AuthContext.jsx";

export default function RecruiterDashboard() {
  const { user } = useAuth();
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-bold">Recruiter Dashboard</h1>
      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <p className="text-sm text-slate-700">
          Signed in as <span className="font-semibold">{user.name}</span> ({user.email}) — Role:{" "}
          <span className="rounded bg-emerald-100 px-2 py-0.5 text-xs font-medium text-emerald-800">
            {user.role}
          </span>
        </p>
        <p className="mt-2 text-sm text-slate-500">
          Drive requirements, rounds, slots, candidates, attendance, and results arrive in Phases 5–7.
        </p>
      </div>
    </div>
  );
}
