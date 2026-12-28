import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api, getErrorMessage } from "../../services/api.js";

export default function AdminDrivesPage() {
  const queryClient = useQueryClient();
  const [error, setError] = useState("");

  const { data, isLoading, isError, error: loadError } = useQuery({
    queryKey: ["drives"],
    queryFn: async () => {
      const { data } = await api.get("/drives?page=1&page_size=50");
      return data;
    },
  });

  const action = useMutation({
    mutationFn: async ({ driveId, kind }) => api.post(`/drives/${driveId}/${kind}`),
    onSuccess: () => {
      setError("");
      queryClient.invalidateQueries({ queryKey: ["drives"] });
    },
    onError: (err) => setError(getErrorMessage(err)),
  });

  const drives = data?.items || [];

  return (
    <div className="space-y-5">
      <h1 className="text-2xl font-bold">All Placement Drives</h1>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">
          {error}
        </div>
      )}
      {isLoading && <p className="text-sm text-slate-500">Loading drives...</p>}
      {isError && (
        <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">
          {getErrorMessage(loadError)}
        </div>
      )}
      {!isLoading && !isError && drives.length === 0 && (
        <div className="rounded-xl border border-slate-200 bg-white p-6 text-center text-sm text-slate-500">
          No drives created yet.
        </div>
      )}

      {drives.length > 0 && (
        <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm">
          <table className="min-w-full divide-y divide-slate-200 text-sm">
            <thead className="bg-slate-50 text-left text-xs font-semibold uppercase text-slate-500">
              <tr>
                <th className="px-4 py-3">Drive</th>
                <th className="px-4 py-3">Company</th>
                <th className="px-4 py-3">Rules</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {drives.map((d) => (
                <tr key={d.id}>
                  <td className="px-4 py-3">
                    <div className="font-medium">{d.title}</div>
                    <div className="text-xs text-slate-500">{d.role_offered}</div>
                  </td>
                  <td className="px-4 py-3">{d.company_name}</td>
                  <td className="px-4 py-3 text-xs text-slate-600">
                    CGPA ≥ {d.min_cgpa.toFixed(2)} • {d.allowed_branches.join(", ")} • {d.graduation_year}
                  </td>
                  <td className="px-4 py-3 capitalize">{d.status}</td>
                  <td className="px-4 py-3">
                    <div className="flex flex-wrap gap-2">
                      {d.status === "draft" && (
                        <button
                          type="button"
                          onClick={() => action.mutate({ driveId: d.id, kind: "publish" })}
                          className="rounded bg-emerald-600 px-2.5 py-1 text-xs font-medium text-white hover:bg-emerald-700"
                        >
                          Publish
                        </button>
                      )}
                      {d.status === "published" && (
                        <button
                          type="button"
                          onClick={() => action.mutate({ driveId: d.id, kind: "close" })}
                          className="rounded border border-slate-300 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                        >
                          Close
                        </button>
                      )}
                      {d.status !== "cancelled" && (
                        <button
                          type="button"
                          onClick={() => action.mutate({ driveId: d.id, kind: "cancel" })}
                          className="rounded border border-red-300 px-2.5 py-1 text-xs font-medium text-red-700 hover:bg-red-50"
                        >
                          Cancel
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
