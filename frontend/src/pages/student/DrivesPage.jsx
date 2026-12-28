import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, getErrorMessage } from "../../services/api.js";
import { formatIST } from "../../utils/time.js";

function DriveSlots({ round }) {
  const { data: slots = [], isLoading } = useQuery({
    queryKey: ["round-slots", round.id],
    queryFn: async () => {
      const { data } = await api.get(`/rounds/${round.id}/slots`);
      return data;
    },
  });

  if (isLoading) return <p className="text-xs text-slate-500">Loading slots...</p>;
  if (slots.length === 0) return <p className="text-xs text-slate-500">No published slots yet.</p>;

  return (
    <ul className="mt-2 space-y-1.5">
      {slots.map((slot) => (
        <li
          key={slot.id}
          className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs"
        >
          <span>
            {formatIST(slot.start_time)} → {formatIST(slot.end_time)}
          </span>
          <span className="font-medium text-slate-700">Capacity: {slot.capacity}</span>
        </li>
      ))}
    </ul>
  );
}

function DriveDetails({ drive }) {
  const { data: eligibility, isLoading: eligLoading } = useQuery({
    queryKey: ["drive-eligibility", drive.id],
    queryFn: async () => {
      const { data } = await api.get(`/drives/${drive.id}/eligibility`);
      return data;
    },
  });

  const { data: rounds = [], isLoading: roundsLoading } = useQuery({
    queryKey: ["drive-rounds", drive.id],
    queryFn: async () => {
      const { data } = await api.get(`/drives/${drive.id}/rounds`);
      return data;
    },
  });

  return (
    <div className="mt-4 space-y-3 border-t border-slate-100 pt-4">
      {eligLoading ? (
        <p className="text-xs text-slate-500">Checking eligibility...</p>
      ) : eligibility?.eligible ? (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs font-medium text-emerald-800">
          Eligible for this drive. (Slot booking arrives in Phase 6.)
        </div>
      ) : (
        <div className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900">
          <div className="font-semibold">Not eligible:</div>
          <ul className="mt-1 list-disc pl-4">
            {(eligibility?.reasons || []).map((r, i) => (
              <li key={i}>{r}</li>
            ))}
          </ul>
        </div>
      )}

      <div>
        <h3 className="text-sm font-semibold text-slate-700">Interview Rounds</h3>
        {roundsLoading ? (
          <p className="text-xs text-slate-500">Loading rounds...</p>
        ) : rounds.length === 0 ? (
          <p className="text-xs text-slate-500">No rounds announced yet.</p>
        ) : (
          <div className="mt-2 space-y-3">
            {rounds.map((rnd) => (
              <div key={rnd.id} className="rounded-lg border border-slate-200 p-3">
                <div className="text-sm font-medium">
                  Round {rnd.sequence}: {rnd.name}
                </div>
                <DriveSlots round={rnd} />
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

export default function StudentDrivesPage() {
  const [expandedId, setExpandedId] = useState(null);

  const { data, isLoading, isError, error } = useQuery({
    queryKey: ["drives"],
    queryFn: async () => {
      const { data } = await api.get("/drives?page=1&page_size=50");
      return data;
    },
  });

  const drives = data?.items || [];

  return (
    <div className="space-y-5">
      <h1 className="text-2xl font-bold">Placement Drives</h1>

      {isLoading && <p className="text-sm text-slate-500">Loading drives...</p>}
      {isError && (
        <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">
          {getErrorMessage(error)}
        </div>
      )}
      {!isLoading && !isError && drives.length === 0 && (
        <div className="rounded-xl border border-slate-200 bg-white p-6 text-center text-sm text-slate-500">
          No published placement drives right now.
        </div>
      )}

      <div className="space-y-4">
        {drives.map((drive) => (
          <div
            key={drive.id}
            className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
          >
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <h2 className="text-lg font-semibold">{drive.title}</h2>
                <p className="text-sm text-slate-600">
                  {drive.company_name} — {drive.role_offered}
                </p>
                <p className="mt-1 text-xs text-slate-500">
                  Min CGPA: {drive.min_cgpa.toFixed(2)} • Branches:{" "}
                  {drive.allowed_branches.join(", ")} • Batch: {drive.graduation_year}
                </p>
              </div>
              <button
                type="button"
                onClick={() => setExpandedId(expandedId === drive.id ? null : drive.id)}
                className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
              >
                {expandedId === drive.id ? "Hide Details" : "Check Eligibility & Slots"}
              </button>
            </div>
            {expandedId === drive.id && <DriveDetails drive={drive} />}
          </div>
        ))}
      </div>
    </div>
  );
}
