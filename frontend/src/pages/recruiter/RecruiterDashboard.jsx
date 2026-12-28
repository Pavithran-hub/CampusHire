import { Link } from "react-router-dom";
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
        <div className="mt-4 flex flex-wrap gap-3">
          <Link
            to="/recruiter/drives"
            className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700"
          >
            Manage Drives, Rounds & Slots
          </Link>
        </div>
      </div>
    </div>
  );
}
