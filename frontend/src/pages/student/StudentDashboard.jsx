import { Link } from "react-router-dom";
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
        <div className="mt-4 flex flex-wrap gap-3">
          <Link
            to="/student/profile"
            className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700"
          >
            Complete / View Profile
          </Link>
          <Link
            to="/student/drives"
            className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
          >
            Browse Placement Drives
          </Link>
          <Link
            to="/student/bookings"
            className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
          >
            My Bookings
          </Link>
        </div>
      </div>
    </div>
  );
}
