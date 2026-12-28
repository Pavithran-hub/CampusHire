import { useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, getErrorMessage } from "../../services/api.js";
import { formatIST, localInputToISTIso } from "../../utils/time.js";

function RoundSlotsManager({ round, driveStatus }) {
  const queryClient = useQueryClient();
  const [slotForm, setSlotForm] = useState({ start: "", end: "", capacity: 10 });
  const [error, setError] = useState("");

  const { data: slots = [], isLoading } = useQuery({
    queryKey: ["round-slots", round.id],
    queryFn: async () => {
      const { data } = await api.get(`/rounds/${round.id}/slots`);
      return data;
    },
  });

  const createSlot = useMutation({
    mutationFn: async (payload) => {
      const { data } = await api.post(`/rounds/${round.id}/slots`, payload);
      return data;
    },
    onSuccess: () => {
      setSlotForm({ start: "", end: "", capacity: 10 });
      setError("");
      queryClient.invalidateQueries({ queryKey: ["round-slots", round.id] });
    },
    onError: (err) => setError(getErrorMessage(err)),
  });

  const publishSlot = useMutation({
    mutationFn: async (slotId) => api.patch(`/slots/${slotId}`, { status: "published" }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["round-slots", round.id] }),
    onError: (err) => setError(getErrorMessage(err)),
  });

  const cancelSlot = useMutation({
    mutationFn: async (slotId) => api.post(`/slots/${slotId}/cancel`),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["round-slots", round.id] }),
    onError: (err) => setError(getErrorMessage(err)),
  });

  const inactive = driveStatus === "cancelled" || driveStatus === "closed";

  return (
    <div className="mt-2 space-y-2">
      {error && <p className="text-xs text-red-600">{error}</p>}
      {isLoading ? (
        <p className="text-xs text-slate-500">Loading slots...</p>
      ) : slots.length === 0 ? (
        <p className="text-xs text-slate-500">No slots yet.</p>
      ) : (
        <ul className="space-y-1.5">
          {slots.map((slot) => (
            <li
              key={slot.id}
              className="flex flex-wrap items-center justify-between gap-2 rounded bg-slate-50 px-3 py-2 text-xs"
            >
              <div>
                <span className="font-medium">
                  {formatIST(slot.start_time)} → {formatIST(slot.end_time)}
                </span>{" "}
                <span className="text-slate-500">(cap {slot.capacity})</span>
              </div>
              <div className="flex items-center gap-2">
                <span className="rounded bg-slate-200 px-2 py-0.5 capitalize">{slot.status}</span>
                <span className="text-slate-500">
                  {slot.seats_left ?? slot.capacity}/{slot.capacity} left
                </span>
                <Link
                  to={`/recruiter/slots/${slot.id}/candidates`}
                  className="rounded border border-blue-300 px-2 py-0.5 text-blue-700 hover:bg-blue-50"
                >
                  Candidates
                </Link>
                {slot.status === "draft" && !inactive && (
                  <button
                    type="button"
                    onClick={() => publishSlot.mutate(slot.id)}
                    className="rounded bg-emerald-600 px-2 py-0.5 text-white hover:bg-emerald-700"
                  >
                    Publish
                  </button>
                )}
                {slot.status !== "cancelled" && (
                  <button
                    type="button"
                    onClick={() => cancelSlot.mutate(slot.id)}
                    className="rounded border border-red-300 px-2 py-0.5 text-red-700 hover:bg-red-50"
                  >
                    Cancel
                  </button>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}

      {!inactive && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            createSlot.mutate({
              start_time: localInputToISTIso(slotForm.start),
              end_time: localInputToISTIso(slotForm.end),
              capacity: Number(slotForm.capacity),
              status: "draft",
            });
          }}
          className="grid gap-2 pt-1 sm:grid-cols-4"
        >
          <input
            type="datetime-local"
            required
            value={slotForm.start}
            onChange={(e) => setSlotForm({ ...slotForm, start: e.target.value })}
            className="rounded border border-slate-300 px-2 py-1 text-xs"
          />
          <input
            type="datetime-local"
            required
            value={slotForm.end}
            onChange={(e) => setSlotForm({ ...slotForm, end: e.target.value })}
            className="rounded border border-slate-300 px-2 py-1 text-xs"
          />
          <input
            type="number"
            min={1}
            required
            value={slotForm.capacity}
            onChange={(e) => setSlotForm({ ...slotForm, capacity: e.target.value })}
            placeholder="Capacity"
            className="rounded border border-slate-300 px-2 py-1 text-xs"
          />
          <button
            type="submit"
            disabled={createSlot.isPending}
            className="rounded bg-slate-900 px-2 py-1 text-xs font-medium text-white hover:bg-slate-800"
          >
            Add Slot (IST)
          </button>
        </form>
      )}
    </div>
  );
}

function DriveRoundsManager({ drive }) {
  const queryClient = useQueryClient();
  const [name, setName] = useState("");
  const [sequence, setSequence] = useState(1);
  const [error, setError] = useState("");

  const { data: rounds = [], isLoading } = useQuery({
    queryKey: ["drive-rounds", drive.id],
    queryFn: async () => {
      const { data } = await api.get(`/drives/${drive.id}/rounds`);
      return data;
    },
  });

  const addRound = useMutation({
    mutationFn: async (payload) => {
      const { data } = await api.post(`/drives/${drive.id}/rounds`, payload);
      return data;
    },
    onSuccess: () => {
      setName("");
      setSequence((s) => s + 1);
      setError("");
      queryClient.invalidateQueries({ queryKey: ["drive-rounds", drive.id] });
    },
    onError: (err) => setError(getErrorMessage(err)),
  });

  const inactive = drive.status === "cancelled" || drive.status === "closed";

  return (
    <div className="mt-4 space-y-3 border-t border-slate-100 pt-4">
      <h3 className="text-sm font-semibold text-slate-700">Rounds & Slots</h3>
      {error && <p className="text-xs text-red-600">{error}</p>}
      {isLoading ? (
        <p className="text-xs text-slate-500">Loading rounds...</p>
      ) : rounds.length === 0 ? (
        <p className="text-xs text-slate-500">No rounds created yet.</p>
      ) : (
        <div className="space-y-3">
          {rounds.map((r) => (
            <div key={r.id} className="rounded-lg border border-slate-200 p-3">
              <div className="text-sm font-medium">
                Round {r.sequence}: {r.name}
              </div>
              <RoundSlotsManager round={r} driveStatus={drive.status} />
            </div>
          ))}
        </div>
      )}

      {!inactive && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            addRound.mutate({ name, sequence: Number(sequence) });
          }}
          className="grid gap-2 sm:grid-cols-3"
        >
          <input
            type="text"
            required
            placeholder="Round name (e.g. Technical 1)"
            value={name}
            onChange={(e) => setName(e.target.value)}
            className="rounded border border-slate-300 px-2.5 py-1.5 text-xs"
          />
          <input
            type="number"
            min={1}
            required
            value={sequence}
            onChange={(e) => setSequence(Number(e.target.value))}
            className="rounded border border-slate-300 px-2.5 py-1.5 text-xs"
          />
          <button
            type="submit"
            disabled={addRound.isPending}
            className="rounded bg-blue-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-blue-700"
          >
            Add Round
          </button>
        </form>
      )}
    </div>
  );
}

export default function RecruiterDrivesPage() {
  const queryClient = useQueryClient();
  const [form, setForm] = useState({
    title: "",
    role_offered: "",
    min_cgpa: "7.00",
    allowed_branches: "CSE, IT",
    graduation_year: 2027,
  });
  const [error, setError] = useState("");

  const { data, isLoading, isError, error: loadError } = useQuery({
    queryKey: ["drives"],
    queryFn: async () => {
      const { data } = await api.get("/drives?page=1&page_size=50");
      return data;
    },
  });

  const createDrive = useMutation({
    mutationFn: async (payload) => {
      const { data } = await api.post("/drives", payload);
      return data;
    },
    onSuccess: () => {
      setForm({
        title: "",
        role_offered: "",
        min_cgpa: "7.00",
        allowed_branches: "CSE, IT",
        graduation_year: 2027,
      });
      setError("");
      queryClient.invalidateQueries({ queryKey: ["drives"] });
    },
    onError: (err) => setError(getErrorMessage(err)),
  });

  const cancelDrive = useMutation({
    mutationFn: async (driveId) => api.post(`/drives/${driveId}/cancel`),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["drives"] }),
    onError: (err) => setError(getErrorMessage(err)),
  });

  const drives = data?.items || [];

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold">Manage Placement Drives</h1>
      <p className="text-sm text-slate-600">
        New drives start in <strong>draft</strong> status. Only a placement admin can publish them.
      </p>

      <form
        onSubmit={(e) => {
          e.preventDefault();
          createDrive.mutate({
            title: form.title,
            role_offered: form.role_offered,
            min_cgpa: Number(form.min_cgpa),
            allowed_branches: form.allowed_branches.split(",").map((b) => b.trim()).filter(Boolean),
            graduation_year: Number(form.graduation_year),
          });
        }}
        className="space-y-3 rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
      >
        <h2 className="text-base font-semibold">Create Draft Drive</h2>
        {error && (
          <div className="rounded-lg border border-red-200 bg-red-50 p-2.5 text-sm text-red-700">
            {error}
          </div>
        )}
        <div className="grid gap-3 sm:grid-cols-2">
          <input
            type="text"
            required
            placeholder="Drive title (e.g. Campus SDE 2027)"
            value={form.title}
            onChange={(e) => setForm({ ...form, title: e.target.value })}
            className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
          <input
            type="text"
            required
            placeholder="Role offered (e.g. Software Engineer)"
            value={form.role_offered}
            onChange={(e) => setForm({ ...form, role_offered: e.target.value })}
            className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
          <input
            type="number"
            step="0.01"
            min="0"
            max="10"
            required
            placeholder="Min CGPA"
            value={form.min_cgpa}
            onChange={(e) => setForm({ ...form, min_cgpa: e.target.value })}
            className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
          <input
            type="text"
            required
            placeholder="Allowed branches (comma-separated, e.g. CSE, IT)"
            value={form.allowed_branches}
            onChange={(e) => setForm({ ...form, allowed_branches: e.target.value })}
            className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
          <input
            type="number"
            min="2000"
            max="2100"
            required
            placeholder="Graduation year"
            value={form.graduation_year}
            onChange={(e) => setForm({ ...form, graduation_year: e.target.value })}
            className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
        </div>
        <button
          type="submit"
          disabled={createDrive.isPending}
          className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700"
        >
          {createDrive.isPending ? "Creating..." : "Create Drive"}
        </button>
      </form>

      {isLoading && <p className="text-sm text-slate-500">Loading drives...</p>}
      {isError && (
        <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">
          {getErrorMessage(loadError)}
        </div>
      )}
      {!isLoading && !isError && drives.length === 0 && (
        <div className="rounded-xl border border-slate-200 bg-white p-6 text-center text-sm text-slate-500">
          No drives for your company yet.
        </div>
      )}

      <div className="space-y-4">
        {drives.map((drive) => (
          <div
            key={drive.id}
            className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
          >
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div>
                <h2 className="text-lg font-semibold">{drive.title}</h2>
                <p className="text-sm text-slate-600">{drive.role_offered}</p>
                <p className="mt-1 text-xs text-slate-500">
                  Min CGPA: {drive.min_cgpa.toFixed(2)} • Branches:{" "}
                  {drive.allowed_branches.join(", ")} • Batch: {drive.graduation_year}
                </p>
              </div>
              <div className="flex items-center gap-2">
                <span className="rounded-full bg-slate-100 px-3 py-1 text-xs font-medium capitalize text-slate-700">
                  {drive.status}
                </span>
                {drive.status !== "cancelled" && (
                  <button
                    type="button"
                    onClick={() => cancelDrive.mutate(drive.id)}
                    className="rounded-lg border border-red-300 px-3 py-1 text-xs font-medium text-red-700 hover:bg-red-50"
                  >
                    Cancel Drive
                  </button>
                )}
              </div>
            </div>
            <DriveRoundsManager drive={drive} />
          </div>
        ))}
      </div>
    </div>
  );
}
