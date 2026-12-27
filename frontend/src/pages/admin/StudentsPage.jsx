import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api, getErrorMessage } from "../../services/api.js";

export default function StudentsPage() {
  const queryClient = useQueryClient();
  const [error, setError] = useState("");

  const { data, isLoading, isError, error: loadError } = useQuery({
    queryKey: ["admin-students"],
    queryFn: async () => {
      const { data } = await api.get("/admin/students?page=1&page_size=50");
      return data;
    },
  });

  const verifyMutation = useMutation({
    mutationFn: async ({ studentId, verified }) => {
      const { data } = await api.patch(`/admin/students/${studentId}/verify`, {
        verified,
      });
      return data;
    },
    onSuccess: () => {
      setError("");
      queryClient.invalidateQueries({ queryKey: ["admin-students"] });
    },
    onError: (err) => setError(getErrorMessage(err)),
  });

  const students = data?.items || [];

  return (
    <div className="space-y-5">
      <h1 className="text-2xl font-bold">Student Verification</h1>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">
          {error}
        </div>
      )}

      {isLoading && <p className="text-sm text-slate-500">Loading students...</p>}
      {isError && (
        <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">
          {getErrorMessage(loadError)}
        </div>
      )}
      {!isLoading && !isError && students.length === 0 && (
        <div className="rounded-xl border border-slate-200 bg-white p-6 text-center text-sm text-slate-500">
          No students have registered yet.
        </div>
      )}

      {students.length > 0 && (
        <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm">
          <table className="min-w-full divide-y divide-slate-200 text-sm">
            <thead className="bg-slate-50 text-left text-xs font-semibold uppercase text-slate-500">
              <tr>
                <th className="px-4 py-3">Student</th>
                <th className="px-4 py-3">Register No</th>
                <th className="px-4 py-3">Branch</th>
                <th className="px-4 py-3">CGPA</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {students.map((s) => {
                const p = s.profile;
                return (
                  <tr key={s.id}>
                    <td className="px-4 py-3">
                      <div className="font-medium text-slate-900">{s.name}</div>
                      <div className="text-xs text-slate-500">{s.email}</div>
                    </td>
                    <td className="px-4 py-3">{p ? p.register_no : "—"}</td>
                    <td className="px-4 py-3">{p ? p.branch : "—"}</td>
                    <td className="px-4 py-3">{p ? p.cgpa.toFixed(2) : "—"}</td>
                    <td className="px-4 py-3">
                      {!p ? (
                        <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs text-slate-600">
                          Incomplete
                        </span>
                      ) : p.verified ? (
                        <span className="rounded-full bg-emerald-100 px-2.5 py-0.5 text-xs font-medium text-emerald-800">
                          Verified
                        </span>
                      ) : (
                        <span className="rounded-full bg-amber-100 px-2.5 py-0.5 text-xs font-medium text-amber-800">
                          Pending
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      {p && (
                        <button
                          type="button"
                          disabled={verifyMutation.isPending}
                          onClick={() =>
                            verifyMutation.mutate({
                              studentId: s.id,
                              verified: !p.verified,
                            })
                          }
                          className={`rounded-lg px-3 py-1 text-xs font-medium ${
                            p.verified
                              ? "border border-slate-300 text-slate-700 hover:bg-slate-50"
                              : "bg-emerald-600 text-white hover:bg-emerald-700"
                          }`}
                        >
                          {p.verified ? "Unverify" : "Verify"}
                        </button>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
