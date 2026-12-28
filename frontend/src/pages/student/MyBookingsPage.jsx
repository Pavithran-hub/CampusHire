import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import HoldCountdown from "../../components/HoldCountdown.jsx";
import { api, getErrorMessage } from "../../services/api.js";
import { formatIST } from "../../utils/time.js";

const STATUS_BADGES = {
  held: "bg-amber-100 text-amber-800",
  confirmed: "bg-emerald-100 text-emerald-800",
  expired: "bg-slate-200 text-slate-600",
  cancelled: "bg-red-100 text-red-800",
  attended: "bg-blue-100 text-blue-800",
  no_show: "bg-slate-300 text-slate-800",
};

export default function MyBookingsPage() {
  const queryClient = useQueryClient();
  const [feedback, setFeedback] = useState({ type: "", message: "" });

  const { data: bookings = [], isLoading, isError, error } = useQuery({
    queryKey: ["my-bookings"],
    queryFn: async () => {
      const { data } = await api.get("/students/me/bookings");
      return data;
    },
  });

  const confirmMutation = useMutation({
    mutationFn: async (bookingId) => api.post(`/bookings/${bookingId}/confirm`),
    onSuccess: () => {
      setFeedback({ type: "success", message: "Booking confirmed!" });
      queryClient.invalidateQueries({ queryKey: ["my-bookings"] });
    },
    onError: (err) => setFeedback({ type: "error", message: getErrorMessage(err) }),
  });

  const cancelMutation = useMutation({
    mutationFn: async (bookingId) => api.post(`/bookings/${bookingId}/cancel`),
    onSuccess: () => {
      setFeedback({ type: "success", message: "Booking cancelled." });
      queryClient.invalidateQueries({ queryKey: ["my-bookings"] });
    },
    onError: (err) => setFeedback({ type: "error", message: getErrorMessage(err) }),
  });

  return (
    <div className="space-y-5">
      <h1 className="text-2xl font-bold">My Interview Bookings</h1>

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

      {isLoading && <p className="text-sm text-slate-500">Loading bookings...</p>}
      {isError && (
        <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">
          {getErrorMessage(error)}
        </div>
      )}
      {!isLoading && !isError && bookings.length === 0 && (
        <div className="rounded-xl border border-slate-200 bg-white p-6 text-center text-sm text-slate-500">
          You have not booked any interview slots yet.
        </div>
      )}

      <div className="space-y-3">
        {bookings.map((b) => (
          <div
            key={b.id}
            className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-slate-200 bg-white p-4 shadow-sm"
          >
            <div className="space-y-1">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-semibold text-slate-900">
                  {b.company_name} — {b.drive_title}
                </span>
                <span
                  className={`rounded-full px-2.5 py-0.5 text-xs font-medium capitalize ${
                    STATUS_BADGES[b.status] || "bg-slate-100 text-slate-700"
                  }`}
                >
                  {b.status.replace("_", " ")}
                </span>
              </div>
              <p className="text-xs text-slate-600">
                Round {b.round_sequence}: {b.round_name}
              </p>
              <p className="text-xs text-slate-500">
                {formatIST(b.start_time)} → {formatIST(b.end_time)}
              </p>
              {b.status === "held" && (
                <p className="text-xs">
                  <HoldCountdown
                    expiresAt={b.hold_expires_at}
                    onExpire={() => queryClient.invalidateQueries({ queryKey: ["my-bookings"] })}
                  />
                </p>
              )}
            </div>

            <div className="flex items-center gap-2">
              {b.status === "held" && (
                <button
                  type="button"
                  disabled={confirmMutation.isPending}
                  onClick={() => confirmMutation.mutate(b.id)}
                  className="rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-emerald-700 disabled:opacity-60"
                >
                  Confirm
                </button>
              )}
              {(b.status === "held" || b.status === "confirmed") && (
                <button
                  type="button"
                  disabled={cancelMutation.isPending}
                  onClick={() => cancelMutation.mutate(b.id)}
                  className="rounded-lg border border-red-300 px-3 py-1.5 text-xs font-medium text-red-700 hover:bg-red-50 disabled:opacity-60"
                >
                  Cancel
                </button>
              )}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
