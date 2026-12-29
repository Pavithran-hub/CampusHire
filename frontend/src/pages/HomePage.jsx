import { useQuery } from "@tanstack/react-query";
import { api, getErrorMessage } from "../services/api.js";

function StatusPill({ status }) {
  const isOk = status === "ok";
  return (
    <span
      className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium ${
        isOk
          ? "bg-emerald-100 text-emerald-800"
          : "bg-amber-100 text-amber-800"
      }`}
    >
      {status}
    </span>
  );
}

export default function HomePage() {
  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: ["health"],
    queryFn: async () => {
      const res = await api.get("/health");
      return res.data;
    },
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight sm:text-3xl">
          Welcome to CampusHire
        </h1>
        <p className="mt-2 max-w-2xl text-sm text-slate-600 sm:text-base">
          Schedule clash-free campus placement interviews with verified student
          profiles, published drives, and concurrency-safe interview bookings.
        </p>
      </div>

      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="flex items-center justify-between">
          <h2 className="text-base font-semibold">System Health</h2>
          <button
            type="button"
            onClick={() => refetch()}
            className="rounded-lg border border-slate-300 px-3 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            Refresh
          </button>
        </div>

        {isLoading && (
          <p className="mt-4 text-sm text-slate-500">Checking services...</p>
        )}

        {isError && (
          <div className="mt-4 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">
            Could not reach the API: {getErrorMessage(error)}
          </div>
        )}

        {data && (
          <div className="mt-4 grid gap-3 sm:grid-cols-3">
            {Object.entries(data.checks || {}).map(([name, value]) => (
              <div
                key={name}
                className="flex items-center justify-between rounded-lg border border-slate-200 px-4 py-3"
              >
                <span className="text-sm font-medium capitalize text-slate-700">
                  {name}
                </span>
                <StatusPill status={value} />
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
