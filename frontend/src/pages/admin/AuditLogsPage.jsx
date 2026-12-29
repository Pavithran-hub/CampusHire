import { useQuery } from "@tanstack/react-query";
import { api, getErrorMessage } from "../../services/api.js";
import { formatIST } from "../../utils/time.js";

function displayMetadata(metadata) {
  if (!metadata || Object.keys(metadata).length === 0) return "—";
  return JSON.stringify(metadata, null, 2);
}

export default function AuditLogsPage() {
  const { data, isLoading, isError, error } = useQuery({
    queryKey: ["admin-audit-logs"],
    queryFn: async () => {
      const { data: result } = await api.get("/admin/audit-logs?page=1&page_size=100");
      return result;
    },
  });

  const logs = data?.items || [];

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-2">
        <div>
          <h1 className="text-2xl font-bold">Audit Logs</h1>
          <p className="mt-1 text-sm text-slate-600">
            Recent security and placement-management activity. {data ? `${data.total} total entries.` : ""}
          </p>
        </div>
      </div>

      {isLoading && <p className="text-sm text-slate-500">Loading audit logs...</p>}
      {isError && (
        <div role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">
          {getErrorMessage(error)}
        </div>
      )}
      {!isLoading && !isError && logs.length === 0 && (
        <div className="rounded-xl border border-slate-200 bg-white p-6 text-center text-sm text-slate-500">
          No audit activity recorded yet.
        </div>
      )}

      {logs.length > 0 && (
        <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm">
          <table className="min-w-full divide-y divide-slate-200 text-sm">
            <thead className="bg-slate-50 text-left text-xs font-semibold uppercase text-slate-500">
              <tr>
                <th className="px-4 py-3">Time</th>
                <th className="px-4 py-3">Actor</th>
                <th className="px-4 py-3">Action</th>
                <th className="px-4 py-3">Entity</th>
                <th className="px-4 py-3">Details</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {logs.map((entry) => (
                <tr key={entry.id} className="align-top">
                  <td className="whitespace-nowrap px-4 py-3 text-xs text-slate-600">
                    {formatIST(entry.created_at)}
                  </td>
                  <td className="px-4 py-3 text-xs">{entry.actor_id ?? "System"}</td>
                  <td className="px-4 py-3 font-medium">{entry.action}</td>
                  <td className="px-4 py-3 text-xs text-slate-600">
                    {entry.entity} #{entry.entity_id}
                  </td>
                  <td className="max-w-md px-4 py-3">
                    <pre className="whitespace-pre-wrap break-words text-xs text-slate-600">
                      {displayMetadata(entry.metadata)}
                    </pre>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {data?.total > logs.length && (
            <p className="border-t border-slate-100 px-4 py-3 text-xs text-slate-500">
              Showing the latest {logs.length} of {data.total} entries.
            </p>
          )}
        </div>
      )}
    </div>
  );
}
