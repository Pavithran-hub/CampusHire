import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, getErrorMessage } from "../../services/api.js";

const BRANCHES = ["CSE", "IT", "ECE", "EEE", "MECH", "CIVIL", "AI/ML", "DS"];

export default function ProfilePage() {
  const queryClient = useQueryClient();
  const [form, setForm] = useState({
    register_no: "",
    branch: "IT",
    cgpa: "",
    graduation_year: 2027,
  });
  const [feedback, setFeedback] = useState({ type: "", message: "" });

  const { data: profile, isLoading, isError, error } = useQuery({
    queryKey: ["student-profile"],
    queryFn: async () => {
      const { data } = await api.get("/students/me/profile");
      return data;
    },
  });

  useEffect(() => {
    if (profile) {
      setForm({
        register_no: profile.register_no,
        branch: profile.branch,
        cgpa: String(profile.cgpa),
        graduation_year: profile.graduation_year,
      });
    }
  }, [profile]);

  const mutation = useMutation({
    mutationFn: async (payload) => {
      const { data } = await api.put("/students/me/profile", payload);
      return data;
    },
    onSuccess: (updated) => {
      queryClient.setQueryData(["student-profile"], updated);
      setFeedback({ type: "success", message: "Profile saved successfully." });
    },
    onError: (err) => {
      setFeedback({ type: "error", message: getErrorMessage(err) });
    },
  });

  function handleSubmit(e) {
    e.preventDefault();
    setFeedback({ type: "", message: "" });
    mutation.mutate({
      register_no: form.register_no,
      branch: form.branch,
      cgpa: Number(form.cgpa),
      graduation_year: Number(form.graduation_year),
    });
  }

  if (isLoading) {
    return <p className="text-sm text-slate-500">Loading profile...</p>;
  }

  if (isError) {
    return (
      <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700">
        {getErrorMessage(error)}
      </div>
    );
  }

  const isVerified = Boolean(profile?.verified);

  return (
    <div className="mx-auto max-w-xl space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="text-2xl font-bold">My Student Profile</h1>
        <span
          className={`rounded-full px-3 py-1 text-xs font-medium ${
            isVerified
              ? "bg-emerald-100 text-emerald-800"
              : "bg-amber-100 text-amber-800"
          }`}
        >
          {isVerified ? "Verified (Profile locked)" : "Pending Verification"}
        </span>
      </div>

      {!profile && (
        <div className="rounded-lg border border-blue-200 bg-blue-50 p-3 text-sm text-blue-800">
          Complete your academic details below so placement admins can verify
          your account.
        </div>
      )}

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

      <form
        onSubmit={handleSubmit}
        className="space-y-4 rounded-xl border border-slate-200 bg-white p-6 shadow-sm"
      >
        <div>
          <label htmlFor="register_no" className="block text-sm font-medium text-slate-700">
            Register Number
          </label>
          <input
            id="register_no"
            type="text"
            required
            disabled={isVerified}
            value={form.register_no}
            onChange={(e) => setForm({ ...form, register_no: e.target.value })}
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500 disabled:bg-slate-100 disabled:text-slate-500"
          />
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label htmlFor="branch" className="block text-sm font-medium text-slate-700">
              Branch
            </label>
            <select
              id="branch"
              disabled={isVerified}
              value={form.branch}
              onChange={(e) => setForm({ ...form, branch: e.target.value })}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500 disabled:bg-slate-100 disabled:text-slate-500"
            >
              {BRANCHES.map((b) => (
                <option key={b} value={b}>
                  {b}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label htmlFor="graduation_year" className="block text-sm font-medium text-slate-700">
              Graduation Year
            </label>
            <input
              id="graduation_year"
              type="number"
              required
              disabled={isVerified}
              min={2000}
              max={2100}
              value={form.graduation_year}
              onChange={(e) => setForm({ ...form, graduation_year: e.target.value })}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500 disabled:bg-slate-100 disabled:text-slate-500"
            />
          </div>
        </div>

        <div>
          <label htmlFor="cgpa" className="block text-sm font-medium text-slate-700">
            CGPA (0.00 – 10.00)
          </label>
          <input
            id="cgpa"
            type="number"
            step="0.01"
            min="0"
            max="10"
            required
            disabled={isVerified}
            value={form.cgpa}
            onChange={(e) => setForm({ ...form, cgpa: e.target.value })}
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500 disabled:bg-slate-100 disabled:text-slate-500"
          />
          {isVerified && (
            <p className="mt-1 text-xs text-slate-500">
              Locked after admin verification. Contact the placement office for corrections.
            </p>
          )}
        </div>

        <button
          type="submit"
          disabled={mutation.isPending || isVerified}
          className="w-full rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-60"
        >
          {isVerified
            ? "Profile Locked (Verified)"
            : mutation.isPending
            ? "Saving..."
            : "Save Profile"}
        </button>
      </form>
    </div>
  );
}
