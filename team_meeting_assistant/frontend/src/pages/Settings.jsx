import { useEffect, useState } from "react";
import { api } from "../lib/api";
import { Badge, ErrorNote, Field, Loaded, PageHeader, Section, useAsync } from "../components/ui";
import { useToast } from "../components/Toast";

function SettingsForm({ s, reload }) {
  const toast = useToast();
  const [model, setModel] = useState(s.model);
  const [turns, setTurns] = useState(s.default_turns);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => { setModel(s.model); setTurns(s.default_turns); }, [s.model, s.default_turns]);

  const installed = s.ollama.installed_models || [];
  const options = installed.includes(model) ? installed : [model, ...installed];

  const save = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api.put("/settings", { model, default_turns: Number(turns) });
      toast.success("Settings saved");
      reload();
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  };

  return (
    <form onSubmit={save} className="space-y-4 p-4">
      <Field label="Language model" htmlFor="model" hint={installed.length ? "Models installed in your local Ollama. If meetings feel slow, pick a smaller one." : "Ollama is not reachable, so installed models cannot be listed."}>
        <select id="model" className="input max-w-sm" value={model} onChange={(e) => setModel(e.target.value)}>
          {options.map((m) => <option key={m} value={m}>{m}{installed.includes(m) ? "" : " (not installed)"}</option>)}
        </select>
      </Field>
      <Field label="Default number of responses per meeting" htmlFor="turns">
        <input id="turns" type="number" min={1} max={s.max_turns} className="input w-28" value={turns} onChange={(e) => setTurns(e.target.value)} />
      </Field>
      <ErrorNote error={error} />
      <button className="btn-primary" disabled={busy}>{busy ? "Saving…" : "Save settings"}</button>
    </form>
  );
}

export default function SettingsPage() {
  const toast = useToast();
  const res = useAsync(() => api.get("/settings"), []);

  const loadDemo = async () => {
    if (!window.confirm("Add the sample projects, tasks and blockers? Your existing data is kept.")) return;
    try {
      await api.post("/admin/demo-data");
      toast.success("Sample data added");
      res.reload();
    } catch (e) {
      toast.error(e);
    }
  };

  return (
    <>
      <PageHeader title="Settings" subtitle="Choose the local model and check that Ollama is running." />
      <Loaded res={res}>
        {(s) => (
          <div className="max-w-2xl space-y-6">
            <Section title="Ollama connection" right={<Badge tone={s.ollama.ok ? "ok" : "bad"}>{s.ollama.ok ? "Running" : "Not reachable"}</Badge>}>
              <div className="space-y-1 p-4 text-sm">
                <p><span className="text-muted">Address:</span> {s.ollama.base_url}</p>
                <p><span className="text-muted">Selected model:</span> {s.model} {s.ollama.ok && (s.model_installed ? <Badge tone="ok">Installed</Badge> : <Badge tone="bad">Not installed</Badge>)}</p>
                {s.ollama.error && <p className="pt-2"><ErrorNote error={{ message: s.ollama.error }} onRetry={res.reload} /></p>}
                {s.ollama.ok && !s.model_installed && <p className="pt-2 text-bad">Install it with <code className="rounded bg-paper px-1">ollama pull {s.model}</code> or choose another model below.</p>}
              </div>
            </Section>

            <Section title="Meeting defaults"><SettingsForm s={s} reload={res.reload} /></Section>

            <Section title="Sample data">
              <div className="space-y-3 p-4 text-sm">
                <p className="text-muted">Adds a few example projects, tasks and blockers so you can explore the pages. Existing data is not changed.{s.demo_loaded ? " Sample data has already been added." : ""}</p>
                <button className="btn-secondary" onClick={loadDemo}>Add sample data</button>
              </div>
            </Section>

            <p className="text-xs text-muted">Database schema version {s.schema_version}. All data stays on this computer.</p>
          </div>
        )}
      </Loaded>
    </>
  );
}
