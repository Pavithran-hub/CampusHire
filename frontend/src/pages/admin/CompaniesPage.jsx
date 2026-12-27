import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, getErrorMessage } from "../../services/api.js";

function RecruiterSection({ company }) {
  const queryClient = useQueryClient();
  const [form, setForm] = useState({ name: "", email: "", password: "" });
  const [error, setError] = useState("");

  const { data: recruiters = [], isLoading } = useQuery({
    queryKey: ["company-recruiters", company.id],
    queryFn: async () => {
      const { data } = await api.get(`/admin/companies/${company.id}/recruiters`);
      return data;
    },
  });

  const addRecruiter = useMutation({
    mutationFn: async (payload) => {
      const { data } = await api.post(
        `/admin/companies/${company.id}/recruiters`,
        payload
      );
      return data;
    },
    onSuccess: () => {
      setForm({ name: "", email: "", password: "" });
      setError("");
      queryClient.invalidateQueries({ queryKey: ["company-recruiters", company.id] });
    },
    onError: (err) => setError(getErrorMessage(err)),
  });

  return (
    <div className="mt-4 border-t border-slate-100 pt-4">
      <h3 className="text-sm font-semibold text-slate-700">Recruiters</h3>
      {isLoading ? (
        <p className="mt-1 text-xs text-slate-500">Loading recruiters...</p>
      ) : recruiters.length === 0 ? (
        <p className="mt-1 text-xs text-slate-500">No recruiters added yet.</p>
      ) : (
        <ul className="mt-2 space-y-1 text-sm text-slate-700">
          {recruiters.map((r) => (
            <li key={r.id} className="flex flex-wrap justify-between rounded bg-slate-50 px-3 py-1.5">
              <span className="font-medium">{r.name}</span>
              <span className="text-slate-500">{r.email}</span>
            </li>
          ))}
        </ul>
      )}

      {error && (
        <p className="mt-2 text-xs text-red-600">{error}</p>
      )}

      <form
        onSubmit={(e) => {
          e.preventDefault();
          addRecruiter.mutate(form);
        }}
        className="mt-3 grid gap-2 sm:grid-cols-4"
      >
        <input
          type="text"
          required
          placeholder="Recruiter name"
          value={form.name}
          onChange={(e) => setForm({ ...form, name: e.target.value })}
          className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
        />
        <input
          type="email"
          required
          placeholder="Email"
          value={form.email}
          onChange={(e) => setForm({ ...form, email: e.target.value })}
          className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
        />
        <input
          type="password"
          required
          minLength={8}
          placeholder="Temp password (8+)"
          value={form.password}
          onChange={(e) => setForm({ ...form, password: e.target.value })}
          className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
        />
        <button
          type="submit"
          disabled={addRecruiter.isPending}
          className="rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800 disabled:opacity-60"
        >
          {addRecruiter.isPending ? "Adding..." : "Add Recruiter"}
        </button>
      </form>
    </div>
  );
}

export default function CompaniesPage() {
  const queryClient = useQueryClient();
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [error, setError] = useState("");

  const { data, isLoading, isError, error: loadError } = useQuery({
    queryKey: ["admin-companies"],
    queryFn: async () => {
      const { data } = await api.get("/admin/companies?page=1&page_size=50");
      return data;
    },
  });

  const createCompany = useMutation({
    mutationFn: async (payload) => {
      const { data } = await api.post("/admin/companies", payload);
      return data;
    },
    onSuccess: () => {
      setName("");
      setDescription("");
      setError("");
      queryClient.invalidateQueries({ queryKey: ["admin-companies"] });
    },
    onError: (err) => setError(getErrorMessage(err)),
  });

  const companies = data?.items || [];

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold">Companies & Recruiters</h1>

      <form
        onSubmit={(e) => {
          e.preventDefault();
          createCompany.mutate({ name, description });
        }}
        className="space-y-3 rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
      >
        <h2 className="text-base font-semibold">Add Company</h2>
        {error && (
          <div className="rounded-lg border border-red-200 bg-red-50 p-2.5 text-sm text-red-700">
            {error}
          </div>
        )}
        <div className="grid gap-3 sm:grid-cols-2">
          <input
            type="text"
            required
            placeholder="Company name"
            value={name}
            onChange={(e) => setName(e.target.value)}
            className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
          <input
            type="text"
            placeholder="Short description"
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
        </div>
        <button
          type="submit"
          disabled={createCompany.isPending}
          className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-60"
        >
          {createCompany.isPending ? "Creating..." : "Create Company"}
        </button>
      </form>

      {isLoading && <p className="text-sm text-slate-500">Loading companies...</p>}
      {isError && (
        <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">
          {getErrorMessage(loadError)}
        </div>
      )}
      {!isLoading && !isError && companies.length === 0 && (
        <div className="rounded-xl border border-slate-200 bg-white p-6 text-center text-sm text-slate-500">
          No companies yet. Create your first company above.
        </div>
      )}

      <div className="space-y-4">
        {companies.map((company) => (
          <div
            key={company.id}
            className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
          >
            <h2 className="text-lg font-semibold">{company.name}</h2>
            {company.description && (
              <p className="mt-1 text-sm text-slate-600">{company.description}</p>
            )}
            <RecruiterSection company={company} />
          </div>
        ))}
      </div>
    </div>
  );
}
