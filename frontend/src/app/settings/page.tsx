"use client";

import { useRef, useState } from "react";
import {
  Card,
  ConfirmDialog,
  EmptyState,
  ErrorBox,
  PageHeader,
  SectionTitle,
  Select,
  Spinner,
} from "@/components/ui";
import { useToast } from "@/components/Toast";
import { errorMessage } from "@/lib/api";
import {
  useCategories,
  useCreateCategory,
  useDeleteCategory,
  useResetDatabase,
  useRestoreBackup,
  useSampleData,
  useSettingsStatus,
} from "@/lib/queries";

function Stat({ label, value }: { label: string; value: string | number }) {
  return (
    <div className="rounded-lg border p-3 text-center" style={{ borderColor: "var(--line)", background: "var(--surface-2)" }}>
      <div className="text-xl font-bold">{value}</div>
      <div className="text-[0.68rem]" style={{ color: "var(--muted)" }}>{label}</div>
    </div>
  );
}

type Tab = "status" | "sample" | "restore" | "reset" | "categories";

export default function SettingsPage() {
  const [tab, setTab] = useState<Tab>("status");
  const toast = useToast();

  const { data: status, isLoading, error, refetch } = useSettingsStatus();
  const { data: cats } = useCategories();
  const sample = useSampleData();
  const restore = useRestoreBackup();
  const reset = useResetDatabase();
  const createCategory = useCreateCategory();
  const deleteCategory = useDeleteCategory();

  // Sample-data form
  const [sampleAction, setSampleAction] = useState<"generate" | "clear">("generate");
  const [sampleDays, setSampleDays] = useState(30);

  // Restore form
  const fileRef = useRef<HTMLInputElement | null>(null);
  const [restoreMode, setRestoreMode] = useState<"merge" | "replace">("merge");
  const [pendingFile, setPendingFile] = useState<{
    name: string;
    payload: unknown;
  } | null>(null);

  // Category form
  const [newCat, setNewCat] = useState("");
  const [resetConfirm, setResetConfirm] = useState(false);

  if (isLoading) return <Spinner label="Loading settings…" />;
  if (error) return <ErrorBox error={error} onRetry={() => void refetch()} />;
  if (!status) return null;

  const handleSample = async () => {
    try {
      if (sampleAction === "generate") {
        await sample.mutateAsync({ action: "generate", days: sampleDays });
        toast.success(`Generated ${sampleDays} days of sample data.`);
      } else {
        await sample.mutateAsync({ action: "clear" });
        toast.success("Sample data cleared — your own data was kept.");
      }
    } catch (err) {
      toast.error(errorMessage(err));
    }
  };

  const onFile = async (file: File | undefined) => {
    if (!file) return;
    try {
      const text = await file.text();
      const payload = JSON.parse(text) as unknown;
      setPendingFile({ name: file.name, payload });
    } catch {
      toast.error("That file is not valid JSON.");
    }
  };

  const handleRestore = async () => {
    if (!pendingFile) return;
    try {
      const result = (await restore.mutateAsync({
        backup: pendingFile.payload,
        mode: restoreMode,
      })) as { habits_created?: number; records_created?: number; warnings?: string[] };
      toast.success(
        `Restored ${result.habits_created ?? 0} habit(s) and ` +
          `${result.records_created ?? 0} record(s).`,
      );
      if (result.warnings?.length) {
        toast.error(`${result.warnings.length} warning(s): ${result.warnings[0]}`);
      }
      setPendingFile(null);
      if (fileRef.current) fileRef.current.value = "";
    } catch (err) {
      toast.error(errorMessage(err));
    }
  };

  const handleReset = async () => {
    try {
      await reset.mutateAsync();
      toast.success("Database reset — habits and records deleted.");
      setResetConfirm(false);
      setTab("status");
    } catch (err) {
      toast.error(errorMessage(err));
    }
  };

  const addCategory = async (e: React.FormEvent) => {
    e.preventDefault();
    const name = newCat.trim();
    if (!name) return;
    try {
      await createCategory.mutateAsync({ name });
      toast.success(`Category “${name}” created.`);
      setNewCat("");
    } catch (err) {
      toast.error(errorMessage(err));
    }
  };

  const removeCategory = async (id: number, name: string) => {
    try {
      await deleteCategory.mutateAsync(id);
      toast.success(`Category “${name}” deleted.`);
    } catch (err) {
      toast.error(errorMessage(err));
    }
  };

  const TABS: { id: Tab; label: string }[] = [
    { id: "status", label: "Status" },
    { id: "sample", label: "Sample data" },
    { id: "categories", label: "Categories" },
    { id: "restore", label: "Restore" },
    { id: "reset", label: "Danger zone" },
  ];

  return (
    <div className="space-y-5">
      <PageHeader
        title="Settings"
        subtitle="System status, sample data, categories and backups"
        actions={
          <span className="chip" style={{ background: status.demo ? "var(--warning-soft)" : "var(--surface-2)", color: status.demo ? "var(--warning)" : "var(--muted)" }}>
            {status.demo ? "sample data present" : "clean database"}
          </span>
        }
      />

      <div className="flex flex-wrap gap-1.5">
        {TABS.map((t) => (
          <button
            key={t.id}
            className="btn btn-sm"
            onClick={() => setTab(t.id)}
            style={{
              background: tab === t.id ? "var(--brand)" : "transparent",
              color: tab === t.id ? "var(--brand-fg)" : "var(--muted)",
              border: `1px solid ${tab === t.id ? "var(--brand)" : "var(--line-strong)"}`,
            }}
          >
            {t.label}
          </button>
        ))}
      </div>

      {tab === "status" && (
        <Card>
          <SectionTitle>System status</SectionTitle>
          <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-5">
            <Stat label="Habits" value={status.habits} />
            <Stat label="Records" value={status.records} />
            <Stat label="Categories" value={status.categories} />
            <Stat label="Archived habits" value={status.archived} />
            <Stat label="Sample data" value={status.demo ? "yes" : "no"} />
          </div>
          <p className="mt-3 text-[0.72rem]" style={{ color: "var(--faint)" }}>
            Backups live in the <code>backups/</code> folder of the project root
            and are never modified by the app.
          </p>
        </Card>
      )}

      {tab === "sample" && (
        <Card>
          <SectionTitle>Sample data</SectionTitle>
          <p className="mb-3 text-sm" style={{ color: "var(--muted)" }}>
            Generate a realistic demo dataset to explore the app, or remove only
            the sample rows. Your own habits and records are never touched by
            “clear”.
          </p>
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label className="label" htmlFor="sa-action">Action</label>
              <Select
                id="sa-action"
                value={sampleAction}
                onChange={(e) => setSampleAction(e.target.value as "generate" | "clear")}
              >
                <option value="generate">Generate sample data</option>
                <option value="clear">Clear sample data</option>
              </Select>
            </div>
            {sampleAction === "generate" && (
              <div>
                <label className="label" htmlFor="sa-days">Days of history</label>
                <Select id="sa-days" value={sampleDays} onChange={(e) => setSampleDays(Number(e.target.value))}>
                  <option value={7}>7 days</option>
                  <option value={30}>30 days</option>
                  <option value={90}>90 days</option>
                  <option value={180}>180 days</option>
                </Select>
              </div>
            )}
          </div>
          <button
            className="btn btn-primary mt-4"
            onClick={() => void handleSample()}
            disabled={sample.isPending}
          >
            {sample.isPending ? "Working…" : sampleAction === "generate" ? "Generate sample data" : "Clear sample data"}
          </button>
        </Card>
      )}

      {tab === "categories" && (
        <Card>
          <SectionTitle>Categories</SectionTitle>
          {(cats?.categories.length ?? 0) === 0 ? (
            <EmptyState icon="📁" title="No categories yet" hint="Categories group your habits." />
          ) : (
            <ul className="space-y-1.5">
              {(cats?.categories ?? []).map((c) => (
                <li
                  key={c.id}
                  className="flex items-center gap-2 rounded-lg border px-3 py-2 text-sm"
                  style={{ borderColor: "var(--line)", background: "var(--surface-2)" }}
                >
                  <span className="font-medium">{c.name}</span>
                  <button
                    className="btn btn-ghost btn-sm ml-auto"
                    style={{ color: "var(--danger)" }}
                    onClick={() => void removeCategory(c.id, c.name)}
                    disabled={deleteCategory.isPending}
                  >
                    Delete
                  </button>
                </li>
              ))}
            </ul>
          )}

          <form onSubmit={(e) => void addCategory(e)} className="mt-4 flex gap-2">
            <input
              id="new-category"
              className="input flex-1"
              placeholder="New category name (e.g. Work, Health)"
              value={newCat}
              onChange={(e) => setNewCat(e.target.value)}
              maxLength={60}
            />
            <button className="btn btn-primary" type="submit" disabled={!newCat.trim() || createCategory.isPending}>
              Add
            </button>
          </form>
          <p className="mt-2 text-[0.7rem]" style={{ color: "var(--faint)" }}>
            A category that is in use by a habit cannot be deleted.
          </p>
        </Card>
      )}

      {tab === "restore" && (
        <Card>
          <SectionTitle>Restore from a JSON backup</SectionTitle>
          <p className="mb-3 text-sm" style={{ color: "var(--muted)" }}>
            Pick an <code>actionlog_backup_*.json</code> file (for example from{" "}
            <code>backups/</code>). <b>Merge</b> adds missing data and keeps
            everything you have; <b>Replace</b> deletes current habits and
            records first.
          </p>

          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label className="label" htmlFor="rs-mode">Mode</label>
              <Select
                id="rs-mode"
                value={restoreMode}
                onChange={(e) => setRestoreMode(e.target.value as "merge" | "replace")}
              >
                <option value="merge">Merge (keep existing data)</option>
                <option value="replace">Replace (delete current data first)</option>
              </Select>
            </div>
            <div>
              <label className="label" htmlFor="rs-file">Backup file</label>
              <input
                id="rs-file"
                ref={fileRef}
                type="file"
                accept=".json,application/json"
                className="input"
                onChange={(e) => void onFile(e.target.files?.[0])}
              />
            </div>
          </div>

          {pendingFile && (
            <div
              className="mt-3 rounded-lg border px-3 py-2 text-xs"
              style={{ borderColor: "var(--line-strong)", background: "var(--surface-2)" }}
            >
              Selected: <b>{pendingFile.name}</b> — ready to restore in{" "}
              <b>{restoreMode}</b> mode.
            </div>
          )}

          <div className="mt-4 flex justify-end">
            <button
              className="btn btn-primary"
              onClick={() => void handleRestore()}
              disabled={!pendingFile || restore.isPending}
            >
              {restore.isPending ? "Restoring…" : "Restore backup"}
            </button>
          </div>
        </Card>
      )}

      {tab === "reset" && (
        <Card>
          <SectionTitle>Reset database</SectionTitle>
          <p className="text-sm" style={{ color: "var(--danger)" }}>
            This permanently deletes <b>all habits and records</b> and returns
            the app to a clean state with default categories only. Goals,
            milestones and reminders are removed by cascade. This cannot be
            undone — download a JSON backup first.
          </p>
          <div className="mt-3 flex justify-end gap-2">
            <a href="/api/backup" className="btn btn-ghost" download>
              ⬇ Download backup first
            </a>
            <button className="btn btn-primary" style={{ background: "var(--danger)", borderColor: "var(--danger)" }} onClick={() => setResetConfirm(true)}>
              Reset database…
            </button>
          </div>
        </Card>
      )}

      <ConfirmDialog
        open={resetConfirm}
        title="Reset database"
        message="Delete ALL habits and records permanently? Type-safe confirmation: this cannot be undone."
        confirmLabel="Yes, reset everything"
        onConfirm={() => void handleReset()}
        onCancel={() => setResetConfirm(false)}
        busy={reset.isPending}
      />
    </div>
  );
}
