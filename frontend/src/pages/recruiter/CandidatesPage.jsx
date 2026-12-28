import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, getErrorMessage } from "../../services/api.js";

export default function CandidatesPage() {
  const { slotId } = useParams();
  const queryClient = useQueryClient();
  const [feedback, setFeedback] = useState({ type: "", message: "" });

  const { data: candidates = [], isLoading, isError, error } = useQuery({
    queryKey: ["slot-candidates", slotId],
    queryFn: async () => {
      const { data } = await api.get(`/slots/${slotId}/candidates`);
      return data;
    },
  });

  const attendanceMutation = useMutation({
    mutationFn: async ({ bookingId, status }) =>
      api.patch(`/bookings/${bookingId}/attendance`, { status }),
    onSuccess: () => {
      setFeedback({ type: "success", message: "Attendance updated." });
      queryClient.invalidateQueries({ queryKey: ["slot-candidates", slotId] });
    },
    onError: (err) => setFeedback({ type: "error", message: getErrorMessage(err) }),
  });

  const resultMutation = useMutation({
    mutationFn: async ({ bookingId, result }) =>
      api.patch(`/bookings/${bookingId}/result`, { result }),
    onSuccess: () => {
      setFeedback({ type: "success", message: "Result updated." });
      queryClient.invalidateQueries({ queryKey: ["slot-candidates", slotId] });
    },
    onError: (err) => setFeedback({ type: "error", message: getErrorMessage(err) }),
  });

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="text-2xl font-bold">Slot #{slotId} Candidates</h1>
        <Link
          to="/recruiter/drives"
          className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
        >
          Back to Drives
        </Link>
      </div>

      {feedback.message && (
        <div
          role="alert"
          className={`rounded-lg border p-3 text-sm ${
            feedback.type === "success"
              ? "border-emerald-200 bg-emerald-50 text-emerald-800"
              : "border-red-200 bg-red-50 text-red-700"
          }`}
        >
          {feedback.message}
        </div>
      )}

      {isLoading && <p className="text-sm text-slate-500">Loading candidates...</p>}
      {isError && (
        <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">
          {getErrorMessage(error)}
        </div>
      )}
      {!isLoading && !isError && candidates.length === 0 && (
        <div className="rounded-xl border border-slate-200 bg-white p-6 text-center text-sm text-slate-500">
          No students have booked this slot yet.
        </div>
      )}

      {candidates.length > 0 && (
        <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm">
          <table className="min-w-full divide-y divide-slate-200 text-sm">
            <thead className="bg-slate-50 text-left text-xs font-semibold uppercase text-slate-500">
              <tr>
                <th className="px-4 py-3">Student</th>
                <th className="px-4 py-3">Profile</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Result</th>
                <th className="px-4 py-3">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {candidates.map((c) => (
                <tr key={c.booking_id}>
                  <td className="px-4 py-3">
                    <div className="font-medium text-slate-900">{c.name}</div>
                    <div className="text-xs text-slate-500">{c.email}</div>
                  </td>
                  <td className="px-4 py-3 text-xs text-slate-600">
                    {c.register_no || "—"} • {c.branch || "—"} • CGPA{" "}
                    {c.cgpa != null ? c.cgpa.toFixed(2) : "—"}
                  </td>
                  <td className="px-4 py-3 capitalize">{c.status.replace("_", " ")}</td>
                  <td className="px-4 py-3 capitalize">{c.result}</td>
                  <td className="px-4 py-3">
                    <div className="flex flex-wrap gap-1.5">
                      {c.status === "confirmed" && (
                        <>
                          <button
                            type="button"
                            onClick={() =>
                              attendanceMutation.mutate({ bookingId: c.booking_id, status: "attended" })
                            }
                            className="rounded bg-blue-600 px-2 py-1 text-xs text-white hover:bg-blue-700"
                          >
                            Attended
                          </button>
                          <button
                            type="button"
                            onClick={() =>
                              attendanceMutation.mutate({ bookingId: c.booking_id, status: "no_show" })
                            }
                            className="rounded border border-slate-300 px-2 py-1 text-xs text-slate-700 hover:bg-slate-50"
                          >
                            No-Show
                          </button>
                        </>
                      )}
                      {c.status === "attended" && (
                        <>
                          <button
                            type="button"
                            onClick={() =>
                              resultMutation.mutate({ bookingId: c.booking_id, result: "selected" })
                            }
                            className="rounded bg-emerald-600 px-2 py-1 text-xs text-white hover:bg-emerald-700"
                          >
                            Select
                          </button>
                          <button
                            type="button"
                            onClick={() =>
                              resultMutation.mutate({ bookingId: c.booking_id, result: "rejected" })
                            }
                            className="rounded border border-red-300 px-2 py-1 text-xs text-red-700 hover:bg-red-50"
                          >
                            Reject
                          </button>
                        </>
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
