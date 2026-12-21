import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { BookOpen, Check, Clock, FileText, Folder, Globe, Link2, Mail, Mic, Play, Plus, RefreshCw, Search, Server, Square, Target, Trash2, Zap } from 'lucide-react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { authHeaders } from '../lib/api';
import { hub } from '../lib/phone';

/* ------------------------------------------------------------------ helpers */

async function api<T = any>(path: string, init?: RequestInit): Promise<T> {
  const hasBody = typeof init?.body === 'string';
  const headers: Record<string, string> = {
    ...authHeaders(hasBody ? { 'Content-Type': 'application/json' } : {}),
    ...((init?.headers as Record<string, string> | undefined) || {}),
  };
  const r = await fetch(`${hub()}${path}`, { ...init, headers });
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error((data && (data.detail || data.error)) || `HTTP ${r.status}`);
  return data as T;
}

function ago(ts: number): string {
  if (!ts) return 'never';
  const s = Math.max(0, Math.round(Date.now() / 1000 - ts));
  if (s < 60) return 'just now';
  if (s < 3600) return `${Math.round(s / 60)}m ago`;
  if (s < 86400) return `${Math.round(s / 3600)}h ago`;
  return `${Math.round(s / 86400)}d ago`;
}

function size(n: number): string {
  if (!n) return '0 B';
  if (n < 1024 * 1024) return `${Math.round(n / 1024)} KB`;
  return `${(n / (1024 * 1024)).toFixed(1)} MB`;
}

/* ============================================================ Mission Control */

type Task = {
  id: number;
  title: string;
  notes: string;
  status: string;
  priority: string;
  due_date: string;
  project_name?: string | null;
  goal_title?: string | null;
};
type Goal = {
  id: number;
  title: string;
  status: string;
  target_date: string;
  project_name?: string | null;
  task_total: number;
  task_done: number;
};
type Project = { id: number; name: string; open_tasks: number; done_tasks: number };
type Overview = {
  tasks_open: Task[];
  tasks_done: Task[];
  goals: Goal[];
  projects: Project[];
  counts: { open: number; done: number; goals: number; projects: number };
};

export function MissionsPanel() {
  const [ov, setOv] = useState<Overview | null>(null);
  const [error, setError] = useState('');
  const [title, setTitle] = useState('');
  const [priority, setPriority] = useState('normal');
  const [due, setDue] = useState('');
  const [project, setProject] = useState('');
  const [goalTitle, setGoalTitle] = useState('');
  const [projectName, setProjectName] = useState('');
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => {
    api<Overview>('/v1/igris/missions/overview')
      .then((d) => {
        setOv(d);
        setError('');
      })
      .catch((e) => setError(String(e.message || e)));
  }, []);

  useEffect(() => {
    load();
    const id = window.setInterval(load, 20000);
    return () => window.clearInterval(id);
  }, [load]);

  const run = async (fn: () => Promise<any>) => {
    setBusy(true);
    try {
      await fn();
      load();
      setError('');
    } catch (e: any) {
      setError(String(e?.message || e));
    } finally {
      setBusy(false);
    }
  };

  const addTask = (e: React.FormEvent) => {
    e.preventDefault();
    const t = title.trim();
    if (!t) return;
    void run(async () => {
      await api('/v1/igris/missions/tasks', {
        method: 'POST',
        body: JSON.stringify({ title: t, priority, due_date: due, project: project || null }),
      });
      setTitle('');
      setDue('');
      setPriority('normal');
    });
  };

  const addGoal = (e: React.FormEvent) => {
    e.preventDefault();
    const t = goalTitle.trim();
    if (!t) return;
    void run(async () => {
      await api('/v1/igris/missions/goals', {
        method: 'POST',
        body: JSON.stringify({ title: t, project: project || null }),
      });
      setGoalTitle('');
    });
  };

  const addProject = (e: React.FormEvent) => {
    e.preventDefault();
    const n = projectName.trim();
    if (!n) return;
    void run(async () => {
      await api('/v1/igris/missions/projects', {
        method: 'POST',
        body: JSON.stringify({ name: n }),
      });
      setProjectName('');
    });
  };

  const complete = (id: number) =>
    run(() => api(`/v1/igris/missions/tasks/${id}/complete`, { method: 'POST' }));
  const removeTask = (id: number) =>
    run(() => api(`/v1/igris/missions/tasks/${id}`, { method: 'DELETE' }));
  const completeGoal = (id: number) =>
    run(() => api(`/v1/igris/missions/goals/${id}/complete`, { method: 'POST' }));
  const removeGoal = (id: number) =>
    run(() => api(`/v1/igris/missions/goals/${id}`, { method: 'DELETE' }));

  return (
    <div className="ig-panel">
      {error && <p className="ig-alert">{error}</p>}

      <section className="ig-section">
        <div className="ig-section-head">
          <h3>Tasks</h3>
          <span className="ig-section-note">
            {ov ? `${ov.counts.open} open · ${ov.counts.done} done` : 'loading…'}
            <button className="ig-mini-btn" onClick={load} aria-label="Refresh missions" title="Refresh">
              <RefreshCw size={12} />
            </button>
          </span>
        </div>

        <form className="ig-add-row" onSubmit={addTask}>
          <input
            className="ig-field"
            placeholder="Add a task…"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            aria-label="New task title"
          />
          <button className="ig-add-btn" type="submit" disabled={!title.trim() || busy} aria-label="Add task">
            <Plus size={16} />
          </button>
        </form>
        <div className="ig-add-meta">
          <select className="ig-field ig-field-sm" value={priority} onChange={(e) => setPriority(e.target.value)} aria-label="Priority">
            <option value="low">Low</option>
            <option value="normal">Normal</option>
            <option value="high">High</option>
            <option value="urgent">Urgent</option>
          </select>
          <input className="ig-field ig-field-sm" type="date" value={due} onChange={(e) => setDue(e.target.value)} aria-label="Due date" />
          <select className="ig-field ig-field-sm" value={project} onChange={(e) => setProject(e.target.value)} aria-label="Project">
            <option value="">No project</option>
            {(ov?.projects ?? []).map((p) => (
              <option key={p.id} value={p.name}>
                {p.name}
              </option>
            ))}
          </select>
        </div>

        {ov && ov.tasks_open.length === 0 && <p className="jv-hint">Nothing open. Say “Igris, add a task…” or type above.</p>}
        <ul className="ig-task-list">
          {(ov?.tasks_open ?? []).map((t) => (
            <li key={t.id} className="ig-task">
              <button className="ig-check" onClick={() => complete(t.id)} aria-label={`Complete ${t.title}`} title="Mark done">
                <Check size={13} />
              </button>
              <div className="ig-task-main">
                <span className="ig-task-title">{t.title}</span>
                <span className="ig-task-meta">
                  {t.priority !== 'normal' && <em className={`ig-prio ig-prio-${t.priority}`}>{t.priority}</em>}
                  {t.project_name && <span>{t.project_name}</span>}
                  {t.goal_title && <span>{t.goal_title}</span>}
                  {t.due_date && <span>due {t.due_date}</span>}
                </span>
              </div>
              <button className="ig-x" onClick={() => removeTask(t.id)} aria-label={`Delete ${t.title}`} title="Delete">
                <Trash2 size={13} />
              </button>
            </li>
          ))}
        </ul>

        {!!ov?.tasks_done.length && (
          <details className="ig-details">
            <summary>Recently completed ({ov.tasks_done.length})</summary>
            <ul className="ig-task-list">
              {ov.tasks_done.map((t) => (
                <li key={t.id} className="ig-task is-done">
                  <span className="ig-check is-on" aria-hidden>
                    <Check size={13} />
                  </span>
                  <div className="ig-task-main">
                    <span className="ig-task-title">{t.title}</span>
                  </div>
                  <button className="ig-x" onClick={() => removeTask(t.id)} aria-label={`Delete ${t.title}`} title="Delete">
                    <Trash2 size={13} />
                  </button>
                </li>
              ))}
            </ul>
          </details>
        )}
      </section>

      <section className="ig-section">
        <div className="ig-section-head">
          <h3>
            <Target size={13} aria-hidden /> Goals
          </h3>
          <span className="ig-section-note">{ov ? `${ov.counts.goals} active` : ''}</span>
        </div>
        <form className="ig-add-row" onSubmit={addGoal}>
          <input
            className="ig-field"
            placeholder="Add a goal…"
            value={goalTitle}
            onChange={(e) => setGoalTitle(e.target.value)}
            aria-label="New goal title"
          />
          <button className="ig-add-btn" type="submit" disabled={!goalTitle.trim() || busy} aria-label="Add goal">
            <Plus size={16} />
          </button>
        </form>
        <ul className="ig-goal-list">
          {(ov?.goals ?? []).map((g) => {
            const pct = g.task_total ? Math.round((100 * g.task_done) / g.task_total) : 0;
            return (
              <li key={g.id} className="ig-goal">
                <div className="ig-goal-top">
                  <span className="ig-goal-title">{g.title}</span>
                  <span className="ig-goal-meta">
                    {g.project_name ? `${g.project_name} · ` : ''}
                    {g.task_total ? `${g.task_done}/${g.task_total} tasks` : 'no tasks'}
                    {g.target_date ? ` · by ${g.target_date}` : ''}
                  </span>
                  <button className="ig-mini-btn" onClick={() => completeGoal(g.id)} title="Complete goal" aria-label={`Complete goal ${g.title}`}>
                    <Check size={13} />
                  </button>
                  <button className="ig-x" onClick={() => removeGoal(g.id)} title="Delete goal" aria-label={`Delete goal ${g.title}`}>
                    <Trash2 size={13} />
                  </button>
                </div>
                {g.task_total > 0 && (
                  <div className="ig-progress" aria-label={`${pct}% of tasks done`}>
                    <i style={{ width: `${pct}%` }} />
                  </div>
                )}
              </li>
            );
          })}
        </ul>
        {ov && ov.goals.length === 0 && <p className="jv-hint">No active goals yet.</p>}
      </section>

      <section className="ig-section">
        <div className="ig-section-head">
          <h3>
            <Folder size={13} aria-hidden /> Projects
          </h3>
          <span className="ig-section-note">{ov ? `${ov.counts.projects} active` : ''}</span>
        </div>
        <form className="ig-add-row" onSubmit={addProject}>
          <input
            className="ig-field"
            placeholder="Add a project…"
            value={projectName}
            onChange={(e) => setProjectName(e.target.value)}
            aria-label="New project name"
          />
          <button className="ig-add-btn" type="submit" disabled={!projectName.trim() || busy} aria-label="Add project">
            <Plus size={16} />
          </button>
        </form>
        <div className="ig-chip-row">
          {(ov?.projects ?? []).map((p) => (
            <span key={p.id} className="ig-chip" title={`${p.open_tasks} open, ${p.done_tasks} done`}>
              {p.name}
              <b>{p.open_tasks}</b>
            </span>
          ))}
          {ov && ov.projects.length === 0 && <span className="jv-hint">No projects yet.</span>}
        </div>
      </section>
    </div>
  );
}

/* ============================================================ Second Brain */

type KStatus = {
  root: string;
  root_exists: boolean;
  files: number;
  chunks: number;
  errors: number;
  by_ext: Record<string, { files: number; chunks: number }>;
  db_bytes: number;
  last_scan: number;
  indexing: {
    running: boolean;
    phase: string;
    done: number;
    total: number;
    current: string;
    indexed: number;
    skipped: number;
    failed: number;
    error: string;
  };
};
type Hit = { path: string; title: string; line: number; snippet: string };
type Preview = { path: string; title: string; total_lines: number; start_line: number; end_line: number; text: string };

export function KnowledgePanel() {
  const [st, setSt] = useState<KStatus | null>(null);
  const [error, setError] = useState('');
  const [q, setQ] = useState('');
  const [searched, setSearched] = useState('');
  const [hits, setHits] = useState<Hit[] | null>(null);
  const [searching, setSearching] = useState(false);
  const [preview, setPreview] = useState<Preview | null>(null);
  const timer = useRef<number | null>(null);

  const load = useCallback(() => {
    api<KStatus>('/v1/igris/knowledge/status')
      .then((d) => {
        setSt(d);
        setError('');
      })
      .catch((e) => setError(String(e.message || e)));
  }, []);

  useEffect(() => {
    load();
    // Freshen the index when the Knowledge tab opens (incremental, fast).
    api('/v1/igris/knowledge/reindex', { method: 'POST', body: JSON.stringify({ force: false }) })
      .then(() => load())
      .catch(() => undefined);
    return () => {
      if (timer.current) window.clearTimeout(timer.current);
    };
  }, [load]);

  useEffect(() => {
    if (!st?.indexing?.running) return;
    const id = window.setInterval(load, 1500);
    return () => window.clearInterval(id);
  }, [st?.indexing?.running, load]);

  const reindex = async (force = false) => {
    try {
      await api('/v1/igris/knowledge/reindex', { method: 'POST', body: JSON.stringify({ force }) });
      load();
    } catch (e: any) {
      setError(String(e?.message || e));
    }
  };

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    const query = q.trim();
    if (!query) return;
    setSearching(true);
    setPreview(null);
    try {
      const d = await api<{ results: Hit[] }>(`/v1/igris/knowledge/search?q=${encodeURIComponent(query)}&limit=8`);
      setHits(d.results || []);
      setSearched(query);
      setError('');
    } catch (e: any) {
      setError(String(e?.message || e));
      setHits([]);
    } finally {
      setSearching(false);
    }
  };

  const open = async (hit: Hit) => {
    try {
      const start = Math.max(1, hit.line - 2);
      const d = await api<Preview>(
        `/v1/igris/knowledge/file?path=${encodeURIComponent(hit.path)}&start=${start}&lines=70`,
      );
      setPreview(d);
    } catch (e: any) {
      setError(String(e?.message || e));
    }
  };

  const idx = st?.indexing;
  const pct = idx && idx.total > 0 ? Math.round((100 * idx.done) / idx.total) : 0;

  return (
    <div className="ig-panel">
      {error && <p className="ig-alert">{error}</p>}

      <section className="ig-section">
        <div className="ig-section-head">
          <h3>Index</h3>
          <span className="ig-section-note">{st ? `${st.files.toLocaleString()} files · ${st.chunks.toLocaleString()} passages` : 'loading…'}</span>
        </div>
        <div className="ig-status-card">
          <div className="ig-status-row">
            <span>Folder</span>
            <code title={st?.root}>{st?.root || '…'}</code>
          </div>
          <div className="ig-status-row">
            <span>Index</span>
            <span>
              {size(st?.db_bytes ?? 0)} · updated {ago(st?.last_scan ?? 0)}
              {!!st?.errors && <em className="ig-warn"> · {st.errors} skipped</em>}
            </span>
          </div>
          {st && !st.root_exists && <p className="ig-alert">Knowledge folder not found. Set IGRIS_KNOWLEDGE_ROOT or create the folder.</p>}
          {idx?.running && (
            <div className="ig-indexing">
              <div className="ig-progress">
                <i style={{ width: `${pct}%` }} />
              </div>
              <span title={idx.current}>
                Indexing {idx.done.toLocaleString()}
                {idx.total ? ` / ${idx.total.toLocaleString()}` : ''} · {idx.current || idx.phase}
              </span>
            </div>
          )}
          <div className="ig-status-actions">
            <button className="ig-btn" onClick={() => reindex(false)} disabled={!!idx?.running} title="Index new or changed files">
              <RefreshCw size={13} /> Update index
            </button>
            <button className="ig-btn ig-btn-ghost" onClick={() => reindex(true)} disabled={!!idx?.running} title="Re-read every file">
              Rebuild
            </button>
          </div>
        </div>
        {st && st.root_exists && st.files === 0 && !idx?.running && (
          <p className="jv-hint">
            Your Knowledge Base folder is ready and empty. Drop Markdown, text, HTML, PDF, Word, JSON or CSV files
            into <code>{st.root}</code> — Igris indexes them here automatically.
          </p>
        )}
      </section>

      <section className="ig-section">
        <div className="ig-section-head">
          <h3>Search your knowledge</h3>
          <span className="ig-section-note">local · read-only</span>
        </div>
        <form className="ig-add-row" onSubmit={submit}>
          <input
            className="ig-field"
            placeholder="Search notes, PDFs, docs…"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            aria-label="Search the Knowledge Base"
          />
          <button className="ig-add-btn" type="submit" disabled={!q.trim() || searching} aria-label="Search">
            <Search size={15} />
          </button>
        </form>

        {hits !== null && hits.length === 0 && (
          <p className="jv-hint">
            {idx?.running ? 'Indexing in progress — try again shortly.' : `No passages match “${searched}”.`}
          </p>
        )}
        <ul className="ig-result-list">
          {(hits ?? []).map((h, i) => (
            <li key={`${h.path}-${h.line}-${i}`}>
              <button className={`ig-result ${preview?.path === h.path ? 'on' : ''}`} onClick={() => open(h)}>
                <span className="ig-result-title">{h.title}</span>
                <span className="ig-result-path">
                  {h.path} · line {h.line}
                </span>
                <span className="ig-result-snip">{h.snippet}</span>
              </button>
            </li>
          ))}
        </ul>

        {preview && (
          <div className="ig-preview">
            <div className="ig-preview-head">
              <div>
                <b>{preview.title}</b>
                <span>
                  {preview.path} · lines {preview.start_line}–{preview.end_line} of {preview.total_lines}
                </span>
              </div>
              <button className="ig-x" onClick={() => setPreview(null)} aria-label="Close preview" title="Close preview">
                ×
              </button>
            </div>
            <pre>{preview.text || '(empty)'}</pre>
          </div>
        )}
      </section>
    </div>
  );
}

/* ============================================================ Permission Center */

type Policy = 'allow' | 'ask' | 'deny';
type CatalogTool = { name: string; description: string; module: string; policy: Policy };
type PermResp = { default: Policy; tools: Record<string, Policy>; catalog: CatalogTool[] };

const POLICY_LABEL: Record<Policy, string> = { allow: 'Allow', ask: 'Ask', deny: 'Deny' };

export function PermissionsPanel() {
  const [data, setData] = useState<PermResp | null>(null);
  const [error, setError] = useState('');
  const [filter, setFilter] = useState('');
  const [saving, setSaving] = useState('');

  const load = useCallback(() => {
    api<PermResp>('/v1/igris/permissions')
      .then((d) => {
        setData(d);
        setError('');
      })
      .catch((e) => setError(String(e.message || e)));
  }, []);

  useEffect(load, [load]);

  const setPolicy = async (tool: string, policy: Policy) => {
    setSaving(tool);
    try {
      await api('/v1/igris/permissions', {
        method: 'POST',
        body: JSON.stringify({ tool, policy }),
      });
      setData((d) => {
        if (!d) return d;
        if (tool === '*') return { ...d, default: policy, catalog: d.catalog.map((t) => ({ ...t, policy: d.tools[t.name] ?? policy })) };
        return {
          ...d,
          tools: { ...d.tools, [tool]: policy },
          catalog: d.catalog.map((t) => (t.name === tool ? { ...t, policy } : t)),
        };
      });
      setError('');
    } catch (e: any) {
      setError(String(e?.message || e));
      load();
    } finally {
      setSaving('');
    }
  };

  const reset = async () => {
    try {
      await api('/v1/igris/permissions/reset', { method: 'POST' });
      load();
    } catch (e: any) {
      setError(String(e?.message || e));
    }
  };

  const groups = useMemo(() => {
    const needle = filter.trim().toLowerCase();
    const map = new Map<string, CatalogTool[]>();
    for (const t of data?.catalog ?? []) {
      if (needle && !`${t.name} ${t.description} ${t.module}`.toLowerCase().includes(needle)) continue;
      const list = map.get(t.module) ?? [];
      list.push(t);
      map.set(t.module, list);
    }
    return [...map.entries()].sort((a, b) => a[0].localeCompare(b[0]));
  }, [data, filter]);

  return (
    <div className="ig-panel">
      {error && <p className="ig-alert">{error}</p>}

      <section className="ig-section">
        <p className="jv-hint">
          {data ? `${data.catalog.length} tools. ` : ''}
          Choose what Igris may do on its own. <b>Allow</b> runs immediately, <b>Ask</b> waits for your yes
          before a tool runs, <b>Deny</b> blocks it. Built-in confirmations (sending email, risky PC actions) still
          apply.
        </p>
        <div className="ig-add-meta">
          <label className="ig-inline-label">
            Default for unlisted tools
            <select
              className="ig-field ig-field-sm"
              value={data?.default ?? 'allow'}
              onChange={(e) => setPolicy('*', e.target.value as Policy)}
              aria-label="Default policy"
            >
              <option value="allow">Allow</option>
              <option value="ask">Ask</option>
              <option value="deny">Deny</option>
            </select>
          </label>
          <button className="ig-btn ig-btn-ghost" onClick={reset} title="Restore every tool to Allow">
            Reset all
          </button>
        </div>
        <form className="ig-add-row" onSubmit={(e) => e.preventDefault()}>
          <input
            className="ig-field"
            placeholder="Filter tools…"
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
            aria-label="Filter tools"
          />
        </form>
      </section>

      {groups.map(([module, tools]) => (
        <section className="ig-section" key={module}>
          <div className="ig-section-head">
            <h3>{module}</h3>
            <span className="ig-section-note">{tools.length}</span>
          </div>
          <ul className="ig-perm-list">
            {tools.map((t) => (
              <li key={t.name} className="ig-perm-row" title={t.description}>
                <div className="ig-perm-name">
                  <b>{t.name.replace(/_/g, ' ')}</b>
                  <span>{t.description}</span>
                </div>
                <div className="ig-seg" role="group" aria-label={`Policy for ${t.name}`}>
                  {(['allow', 'ask', 'deny'] as Policy[]).map((p) => (
                    <button
                      key={p}
                      type="button"
                      disabled={saving === t.name}
                      className={`${t.policy === p ? 'on' : ''} on-${p}`}
                      onClick={() => t.policy !== p && setPolicy(t.name, p)}
                      aria-pressed={t.policy === p}
                    >
                      {POLICY_LABEL[p]}
                    </button>
                  ))}
                </div>
              </li>
            ))}
          </ul>
        </section>
      ))}
      {data && groups.length === 0 && <p className="jv-hint">No tools match "{filter}".</p>}
    </div>
  );
}

/* ============================================================ Proactive Autopilot */

type AutoRule = {
  id: number;
  name: string;
  kind: 'schedule' | 'interval' | 'email' | 'web_watch';
  config: Record<string, any>;
  action: { type: string; message?: string; title?: string; scope?: string };
  enabled: boolean;
  when: string;
  action_text: string;
  next_run_at: number;
  last_run_at: number;
  last_checked_at: number;
  last_result: string;
  last_error: string;
  run_count: number;
};

type AutoOverview = {
  rules: AutoRule[];
  counts: { total: number; active: number; paused: number };
  runs: { id: number; rule_id: number; rule_name: string; ts: number; trigger: string; ok: boolean; result: string }[];
  now: number;
  tick_seconds: number;
};

function fmtNext(ts: number, now: number): string {
  if (!ts) return '';
  if (ts <= now + 2) return 'due now';
  const d = new Date(ts * 1000);
  const sameDay = new Date().toDateString() === d.toDateString();
  return d.toLocaleString([], sameDay ? { hour: '2-digit', minute: '2-digit' } : { weekday: 'short', hour: '2-digit', minute: '2-digit' });
}

const KIND_ICON = {
  schedule: Clock,
  interval: RefreshCw,
  email: Mail,
  web_watch: Globe,
} as const;

export function AutopilotPanel() {
  const [ov, setOv] = useState<AutoOverview | null>(null);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [brief, setBrief] = useState('');
  const [busy, setBusy] = useState(false);
  const [briefing, setBriefing] = useState(false);
  const [runningId, setRunningId] = useState<number | null>(null);

  const [kind, setKind] = useState<AutoRule['kind']>('schedule');
  const [name, setName] = useState('');
  const [at, setAt] = useState('07:30');
  const [days, setDays] = useState('daily');
  const [minutes, setMinutes] = useState('120');
  const [emailFrom, setEmailFrom] = useState('');
  const [emailSubject, setEmailSubject] = useState('');
  const [url, setUrl] = useState('');
  const [mode, setMode] = useState<'change' | 'keyword'>('change');
  const [keyword, setKeyword] = useState('');
  const [action, setAction] = useState<'briefing' | 'notify' | 'add_task'>('briefing');
  const [message, setMessage] = useState('');

  const load = useCallback(() => {
    api<AutoOverview>('/v1/igris/autopilot/overview')
      .then((d) => {
        setOv(d);
        setError('');
      })
      .catch((e) => setError(String(e?.message || e)));
  }, []);

  useEffect(() => {
    load();
    const id = window.setInterval(load, 15000);
    return () => window.clearInterval(id);
  }, [load]);

  const changeKind = (next: AutoRule['kind']) => {
    setKind(next);
    setAction(next === 'schedule' ? 'briefing' : 'notify');
    setMessage('');
  };

  const add = async (e: React.FormEvent) => {
    e.preventDefault();
    if (kind === 'web_watch') {
      if (!url.trim()) {
        setError('Enter a page URL to watch.');
        return;
      }
      if (mode === 'keyword' && !keyword.trim()) {
        setError('Enter a keyword to watch for.');
        return;
      }
    }
    setBusy(true);
    try {
      const config =
        kind === 'schedule'
          ? { at, days }
          : kind === 'interval'
            ? { every_minutes: Number(minutes) || 60 }
            : kind === 'email'
              ? { from: emailFrom.trim(), subject: emailSubject.trim() }
              : { url: url.trim(), mode, keyword: keyword.trim() };
      const act =
        kind === 'email' || kind === 'web_watch'
          ? { type: 'notify', message: message.trim() }
          : action === 'briefing'
            ? { type: 'briefing', scope: 'daily' }
            : action === 'add_task'
              ? { type: 'add_task', title: message.trim() }
              : { type: 'notify', message: message.trim() };
      await api('/v1/igris/autopilot/rules', {
        method: 'POST',
        body: JSON.stringify({ name: name.trim(), kind, config, action: act }),
      });
      setName('');
      setMessage('');
      setKeyword('');
      setEmailFrom('');
      setEmailSubject('');
      setUrl('');
      setError('');
      setNotice('Trigger added.');
      load();
    } catch (e: any) {
      setError(String(e?.message || e));
    } finally {
      setBusy(false);
    }
  };

  const toggle = async (r: AutoRule) => {
    const next = !r.enabled;
    // Flip immediately so the checkbox feels instant; reload to confirm.
    setOv((cur) =>
      cur
        ? {
            ...cur,
            rules: cur.rules.map((x) => (x.id === r.id ? { ...x, enabled: next } : x)),
            counts: {
              ...cur.counts,
              active: cur.counts.active + (next ? 1 : -1),
              paused: cur.counts.paused + (next ? -1 : 1),
            },
          }
        : cur,
    );
    try {
      await api(`/v1/igris/autopilot/rules/${r.id}`, {
        method: 'PATCH',
        body: JSON.stringify({ enabled: next }),
      });
      load();
    } catch (e: any) {
      setError(String(e?.message || e));
      load();
    }
  };

  const remove = async (r: AutoRule) => {
    try {
      await api(`/v1/igris/autopilot/rules/${r.id}`, { method: 'DELETE' });
      load();
    } catch (e: any) {
      setError(String(e?.message || e));
    }
  };

  const runNow = async (r: AutoRule) => {
    setRunningId(r.id);
    setNotice('');
    try {
      const d = await api(`/v1/igris/autopilot/rules/${r.id}/run`, { method: 'POST' });
      setNotice(d.fired ? d.result || d.error || 'Ran.' : d.note || d.result || d.error || 'Checked.');
      load();
    } catch (e: any) {
      setError(String(e?.message || e));
    } finally {
      setRunningId(null);
    }
  };

  const runBriefing = async () => {
    setBriefing(true);
    try {
      const d = await api('/v1/igris/autopilot/briefing', {
        method: 'POST',
        body: JSON.stringify({ scope: 'daily' }),
      });
      setBrief(d.text || '');
      setError('');
    } catch (e: any) {
      setError(String(e?.message || e));
    } finally {
      setBriefing(false);
    }
  };

  const wantsMessage = kind === 'email' || kind === 'web_watch' || action !== 'briefing';
  const messagePlaceholder =
    kind === 'email' || kind === 'web_watch'
      ? 'Custom alert message (optional)'
      : action === 'add_task'
        ? 'Task title (defaults to trigger name)'
        : 'Reminder message';

  return (
    <div className="ig-panel">
      {error && <p className="ig-alert">{error}</p>}

      <section className="ig-section">
        <div className="ig-section-head">
          <h3>
            <Zap size={13} aria-hidden /> Proactive Autopilot
          </h3>
          <span className="ig-section-note">
            {ov ? `${ov.counts.active} active · ${ov.counts.paused} paused` : 'loading…'}
          </span>
        </div>
        <p className="jv-hint">
          Triggers run on their own in the background: scheduled briefings and reminders, email and web-page
          watches. They can only notify you, add a Mission Control task, or speak a briefing.
        </p>
        <div className="ig-status-actions">
          <button className="ig-btn" onClick={runBriefing} disabled={briefing} title="Build a briefing now">
            <Zap size={13} /> {briefing ? 'Building…' : 'Run briefing now'}
          </button>
          <button className="ig-btn ig-btn-ghost" onClick={load} title="Refresh triggers">
            <RefreshCw size={13} /> Refresh
          </button>
        </div>
      </section>

      {brief && (
        <section className="ig-section">
          <div className="ig-brief">
            <div className="ig-preview-head">
              <div>
                <b>Your briefing</b>
                <span>calendar · inbox · Mission Control</span>
              </div>
              <button className="ig-x" onClick={() => setBrief('')} aria-label="Close briefing" title="Close briefing">
                ×
              </button>
            </div>
            <p>{brief}</p>
          </div>
        </section>
      )}

      {notice && <p className="ig-notice">{notice}</p>}

      <section className="ig-section">
        <div className="ig-section-head">
          <h3>Triggers</h3>
          <span className="ig-section-note">{ov ? `${ov.counts.total} total` : ''}</span>
        </div>
        {ov && ov.rules.length === 0 && (
          <p className="jv-hint">
            No triggers yet. Try saying “Igris, brief me every morning at 7:30” or “watch this page for changes” —
            or add one below.
          </p>
        )}
        <ul className="ig-rule-list">
          {(ov?.rules ?? []).map((r) => {
            const Icon = KIND_ICON[r.kind] ?? Zap;
            return (
              <li key={r.id} className={`ig-rule ${r.enabled ? '' : 'is-paused'}`}>
                <div className="ig-rule-top">
                  <label className="ig-rule-toggle" title={r.enabled ? 'Pause trigger' : 'Resume trigger'}>
                    <input
                      type="checkbox"
                      checked={r.enabled}
                      onChange={() => toggle(r)}
                      aria-label={`Enable ${r.name}`}
                    />
                  </label>
                  <div className="ig-rule-main">
                    <span className="ig-rule-name">
                      <Icon size={12} aria-hidden /> {r.name}
                    </span>
                    <span className="ig-rule-when">
                      {r.when} → {r.action_text}
                    </span>
                  </div>
                  <button
                    className="ig-mini-btn"
                    onClick={() => runNow(r)}
                    disabled={runningId === r.id}
                    title="Run now"
                    aria-label={`Run ${r.name} now`}
                  >
                    <Play size={12} />
                  </button>
                  <button className="ig-x" onClick={() => remove(r)} title="Delete trigger" aria-label={`Delete ${r.name}`}>
                    <Trash2 size={13} />
                  </button>
                </div>
                <div className="ig-rule-meta">
                  {r.enabled ? (
                    r.next_run_at > 0 && <span>next {fmtNext(r.next_run_at, ov?.now ?? 0)}</span>
                  ) : (
                    <span>paused</span>
                  )}
                  {r.last_run_at > 0 && <span>last {ago(r.last_run_at)}</span>}
                  {r.run_count > 0 && (
                    <span>
                      {r.run_count} run{r.run_count === 1 ? '' : 's'}
                    </span>
                  )}
                </div>
                {(r.last_error || r.last_result) && (
                  <p className={`ig-rule-result ${r.last_error ? 'is-error' : ''}`} title={r.last_error || r.last_result}>
                    {r.last_error ? `Error: ${r.last_error}` : r.last_result}
                  </p>
                )}
              </li>
            );
          })}
        </ul>

        {!!ov?.runs.length && (
          <details className="ig-details">
            <summary>Recent runs ({ov.runs.length})</summary>
            <ul className="ig-run-list">
              {ov.runs.slice(0, 8).map((run) => (
                <li key={run.id}>
                  <b>{run.rule_name || `#${run.rule_id}`}</b>
                  <span>
                    {ago(run.ts)} · {run.trigger}
                  </span>
                  <em className={run.ok ? '' : 'is-error'}>{run.result}</em>
                </li>
              ))}
            </ul>
          </details>
        )}
      </section>

      <section className="ig-section">
        <div className="ig-section-head">
          <h3>New trigger</h3>
          <span className="ig-section-note">local · stays on this PC</span>
        </div>
        <form className="ig-form" onSubmit={add}>
          <div className="ig-form-row">
            <select
              className="ig-field"
              value={kind}
              onChange={(e) => changeKind(e.target.value as AutoRule['kind'])}
              aria-label="Trigger type"
            >
              <option value="schedule">Scheduled (time of day)</option>
              <option value="interval">Recurring (every N minutes)</option>
              <option value="email">Email watch (Gmail)</option>
              <option value="web_watch">Web page watch</option>
            </select>
            <input
              className="ig-field"
              placeholder="Name (optional)"
              value={name}
              onChange={(e) => setName(e.target.value)}
              aria-label="Trigger name"
            />
          </div>

          {kind === 'schedule' && (
            <div className="ig-form-row">
              <input
                className="ig-field"
                type="time"
                value={at}
                onChange={(e) => setAt(e.target.value)}
                aria-label="Time"
                required
              />
              <select className="ig-field" value={days} onChange={(e) => setDays(e.target.value)} aria-label="Days">
                <option value="daily">Every day</option>
                <option value="weekdays">Weekdays</option>
                <option value="weekends">Weekends</option>
              </select>
            </div>
          )}

          {kind === 'interval' && (
            <div className="ig-form-row">
              <input
                className="ig-field"
                type="number"
                min={1}
                max={10080}
                value={minutes}
                onChange={(e) => setMinutes(e.target.value)}
                aria-label="Every minutes"
              />
              <span className="ig-unit">minutes</span>
            </div>
          )}

          {kind === 'email' && (
            <div className="ig-form-row">
              <input
                className="ig-field"
                placeholder="From contains (optional)"
                value={emailFrom}
                onChange={(e) => setEmailFrom(e.target.value)}
                aria-label="Email from"
              />
              <input
                className="ig-field"
                placeholder="Subject contains (optional)"
                value={emailSubject}
                onChange={(e) => setEmailSubject(e.target.value)}
                aria-label="Email subject"
              />
            </div>
          )}

          {kind === 'web_watch' && (
            <>
              <input
                className="ig-field"
                placeholder="https://example.com/page"
                value={url}
                onChange={(e) => setUrl(e.target.value)}
                aria-label="Watch URL"
                required
              />
              <div className="ig-form-row">
                <select
                  className="ig-field"
                  value={mode}
                  onChange={(e) => setMode(e.target.value as 'change' | 'keyword')}
                  aria-label="Watch mode"
                >
                  <option value="change">Alert when the page changes</option>
                  <option value="keyword">Alert when a keyword appears</option>
                </select>
                {mode === 'keyword' && (
                  <input
                    className="ig-field"
                    placeholder="Keyword"
                    value={keyword}
                    onChange={(e) => setKeyword(e.target.value)}
                    aria-label="Keyword"
                  />
                )}
              </div>
            </>
          )}

          {(kind === 'schedule' || kind === 'interval') && (
            <div className="ig-form-row">
              <select
                className="ig-field"
                value={action}
                onChange={(e) => setAction(e.target.value as 'briefing' | 'notify' | 'add_task')}
                aria-label="Action"
              >
                <option value="briefing">Speak a daily briefing</option>
                <option value="notify">Speak a reminder</option>
                <option value="add_task">Add a Mission Control task</option>
              </select>
            </div>
          )}

          {wantsMessage && (
            <input
              className="ig-field"
              placeholder={messagePlaceholder}
              value={message}
              onChange={(e) => setMessage(e.target.value)}
              aria-label="Message"
            />
          )}

          <div className="ig-form-actions">
            <button className="ig-btn" type="submit" disabled={busy}>
              <Plus size={13} /> {busy ? 'Adding…' : 'Add trigger'}
            </button>
          </div>
        </form>
      </section>

      <RoutinesSection />
    </div>
  );
}

function RoutinesSection() {
  const [items, setItems] = useState<any[] | null>(null);
  const [notice, setNotice] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState('');
  const load = useCallback(() => {
    api<{ routines: any[] }>('/v1/igris/routines')
      .then((d) => {
        setItems(d.routines);
        setError('');
      })
      .catch((e) => setError(String(e?.message || e)));
  }, []);
  useEffect(() => {
    load();
  }, [load]);
  const runRoutine = async (r: any) => {
    setBusy(`run-${r.id}`);
    try {
      const d = await api(`/v1/igris/routines/${r.id}/run`, { method: 'POST' });
      setNotice(d.text || 'Ran routine.');
      setError('');
      load();
    } catch (e: any) {
      setError(String(e?.message || e));
    } finally {
      setBusy('');
    }
  };
  const del = async (r: any) => {
    try {
      await api(`/v1/igris/routines/${r.id}`, { method: 'DELETE' });
      load();
    } catch (e: any) {
      setError(String(e?.message || e));
    }
  };
  return (
    <section className="ig-section">
      <div className="ig-section-head">
        <h3>Routines</h3>
        <span className="ig-section-note">{items ? `${items.length} taught` : 'loading…'}</span>
      </div>
      <p className="jv-hint">
        Teach Igris a routine by voice: “teach a routine called Work Mode”, do the steps, then “save the routine”.
        Then just say “run Work Mode”.
      </p>
      {error && <p className="ig-alert">{error}</p>}
      {notice && <p className="ig-notice">{notice}</p>}
      {items && items.length === 0 && <p className="jv-hint">No routines yet.</p>}
      <ul className="ig-rule-list">
        {(items ?? []).map((r) => (
          <li key={r.id} className="ig-rule">
            <div className="ig-rule-top">
              <div className="ig-rule-main">
                <span className="ig-rule-name">{r.name}</span>
                <span className="ig-rule-when">
                  {r.steps.length} step{r.steps.length === 1 ? '' : 's'}:{' '}
                  {r.steps.map((s: any) => s.tool.replace(/_/g, ' ')).join(', ')}
                  {r.run_count ? ` · ${r.run_count} run${r.run_count === 1 ? '' : 's'}` : ''}
                </span>
              </div>
              <button
                className="ig-mini-btn"
                onClick={() => runRoutine(r)}
                disabled={busy === `run-${r.id}`}
                aria-label={`Run routine ${r.name}`}
                title="Run routine"
              >
                <Play size={12} />
              </button>
              <button className="ig-x" onClick={() => del(r)} aria-label={`Delete routine ${r.name}`} title="Delete routine">
                <Trash2 size={13} />
              </button>
            </div>
          </li>
        ))}
      </ul>
    </section>
  );
}

/* ============================================================ Deep Research & Artifacts */

type ResearchJob = {
  id: number;
  topic: string;
  compare: string[];
  depth: string;
  status: string;
  detail: string;
  artifact_id: number | null;
  artifact_title?: string;
  error: string;
  created_at: number;
  started_at: number;
  finished_at: number;
  sources_count: number;
  running: boolean;
};

type ArtifactMeta = {
  id: number;
  title: string;
  kind: string;
  topic: string;
  summary: string;
  sources_count: number;
  created_at: number;
  updated_at: number;
  has_file: boolean;
};

type ArtifactSource = { title: string; url: string; kind?: string; excerpt?: string };

type ArtifactFull = ArtifactMeta & {
  content: string;
  sources: ArtifactSource[];
  meta: Record<string, any>;
};

type ResearchOverview = {
  jobs: ResearchJob[];
  artifacts: ArtifactMeta[];
  counts: { jobs_running: number; artifacts: number; jobs_total: number };
  depths: string[];
  now: number;
};

const MD_COMPONENTS = {
  a: ({ node: _node, ...props }: any) => <a {...props} target="_blank" rel="noreferrer" />,
};

function fmtDate(ts: number): string {
  if (!ts) return '';
  return new Date(ts * 1000).toLocaleString([], { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
}

export function ResearchPanel() {
  const [ov, setOv] = useState<ResearchOverview | null>(null);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [topic, setTopic] = useState('');
  const [compare, setCompare] = useState('');
  const [depth, setDepth] = useState('standard');
  const [starting, setStarting] = useState(false);
  const [query, setQuery] = useState('');
  const [selected, setSelected] = useState<ArtifactFull | null>(null);
  const [loadingId, setLoadingId] = useState<number | null>(null);
  const [exporting, setExporting] = useState('');

  const load = useCallback(() => {
    api<ResearchOverview>('/v1/igris/research/overview')
      .then((d) => {
        setOv(d);
        setError('');
      })
      .catch((e) => setError(String(e?.message || e)));
  }, []);

  useEffect(() => {
    load();
    const id = window.setInterval(load, 15000);
    return () => window.clearInterval(id);
  }, [load]);

  const running = ov?.counts.jobs_running ?? 0;
  useEffect(() => {
    if (!running) return;
    const id = window.setInterval(load, 2000);
    return () => window.clearInterval(id);
  }, [running, load]);

  const start = async (e: React.FormEvent) => {
    e.preventDefault();
    const t = topic.trim();
    if (!t) return;
    setStarting(true);
    setNotice('');
    try {
      const job = await api<ResearchJob>('/v1/igris/research/start', {
        method: 'POST',
        body: JSON.stringify({ topic: t, compare: compare.trim() || null, depth }),
      });
      setTopic('');
      setCompare('');
      setError('');
      setNotice(`Research started (#${job.id}). I'll notify you when the report is ready.`);
      load();
    } catch (e: any) {
      setError(String(e?.message || e));
    } finally {
      setStarting(false);
    }
  };

  const dismissJob = async (job: ResearchJob) => {
    try {
      await api(`/v1/igris/research/jobs/${job.id}`, { method: 'DELETE' });
      load();
    } catch (e: any) {
      setError(String(e?.message || e));
    }
  };

  const openArtifact = async (id: number) => {
    setLoadingId(id);
    try {
      const a = await api<ArtifactFull>(`/v1/igris/artifacts/${id}`);
      setSelected(a);
      setError('');
    } catch (e: any) {
      setError(String(e?.message || e));
      setNotice('');
    } finally {
      setLoadingId(null);
    }
  };

  const doExport = async (fmt: string) => {
    if (!selected) return;
    setExporting(fmt);
    try {
      const d = await api<{ path: string }>(`/v1/igris/artifacts/${selected.id}/export`, {
        method: 'POST',
        body: JSON.stringify({ format: fmt }),
      });
      setNotice(`Exported ${fmt.toUpperCase()}: ${d.path}`);
      setError('');
    } catch (e: any) {
      setError(String(e?.message || e));
    } finally {
      setExporting('');
    }
  };

  const deleteSelected = async () => {
    if (!selected) return;
    const id = selected.id;
    try {
      await api(`/v1/igris/artifacts/${id}`, { method: 'DELETE' });
      setSelected(null);
      setNotice('Artifact deleted.');
      load();
    } catch (e: any) {
      setError(String(e?.message || e));
    }
  };

  const filtered = useMemo(() => {
    const needle = query.trim().toLowerCase();
    const arts = ov?.artifacts ?? [];
    if (!needle) return arts;
    return arts.filter((a) =>
      `${a.title} ${a.topic} ${a.summary} ${a.kind}`.toLowerCase().includes(needle),
    );
  }, [ov?.artifacts, query]);

  return (
    <div className="ig-panel">
      {error && <p className="ig-alert">{error}</p>}

      <section className="ig-section">
        <div className="ig-section-head">
          <h3>
            <BookOpen size={13} aria-hidden /> Deep Research & Artifacts
          </h3>
          <span className="ig-section-note">
            {ov
              ? `${ov.counts.artifacts} artifact${ov.counts.artifacts === 1 ? '' : 's'}${ov.counts.jobs_running ? ` · ${ov.counts.jobs_running} researching` : ''}`
              : 'loading…'}
          </span>
        </div>
        <p className="jv-hint">
          Researches the web and your Second Brain in the background, writes a cited Markdown report (with a
          comparison table when comparing), and saves it to your library. Export any report to PDF, DOCX or XLSX.
        </p>
        <form className="ig-form" onSubmit={start}>
          <input
            className="ig-field"
            placeholder="Research topic or question…"
            value={topic}
            onChange={(e) => setTopic(e.target.value)}
            aria-label="Research topic"
            required
          />
          <div className="ig-form-row">
            <input
              className="ig-field"
              placeholder="Compare options (optional, e.g. Obsidian, Notion)"
              value={compare}
              onChange={(e) => setCompare(e.target.value)}
              aria-label="Compare options"
            />
          </div>
          <div className="ig-form-row">
            <select
              className="ig-field"
              value={depth}
              onChange={(e) => setDepth(e.target.value)}
              aria-label="Research depth"
            >
              <option value="quick">Quick · up to 3 sources</option>
              <option value="standard">Standard · up to 6 sources</option>
              <option value="deep">Deep · up to 10 sources</option>
            </select>
          </div>
          <div className="ig-form-actions">
            <button className="ig-btn" type="submit" disabled={starting || !topic.trim()}>
              <Search size={13} /> {starting ? 'Starting…' : 'Start research'}
            </button>
          </div>
        </form>
      </section>

      {notice && <p className="ig-notice">{notice}</p>}

      {!!ov?.jobs.length && (
        <section className="ig-section">
          <div className="ig-section-head">
            <h3>Research jobs</h3>
            <span className="ig-section-note">{ov.jobs.length} recent</span>
          </div>
          <ul className="ig-job-list">
            {ov.jobs.slice(0, 8).map((j) => (
              <li key={j.id} className="ig-job">
                <div className="ig-job-top">
                  <span className="ig-job-topic">{j.topic}</span>
                  <span
                    className={`ig-job-status ${
                      j.running ? 'is-running' : j.status === 'done' ? 'is-done' : 'is-failed'
                    }`}
                  >
                    {j.running ? j.status : j.status}
                  </span>
                  {!j.running && (
                    <button
                      className="ig-x"
                      onClick={() => dismissJob(j)}
                      aria-label={`Dismiss research job ${j.id}`}
                      title="Dismiss job"
                    >
                      ×
                    </button>
                  )}
                </div>
                <span className="ig-job-meta">
                  {j.depth}
                  {j.compare.length ? ` · compare: ${j.compare.join(', ')}` : ''}
                  {j.sources_count ? ` · ${j.sources_count} sources` : ''}
                  {j.finished_at ? ` · ${ago(j.finished_at)}` : ''}
                </span>
                {j.running && <span className="ig-job-meta">{j.detail || 'Working…'}</span>}
                {j.error && <span className="ig-job-err">{j.error}</span>}
                {j.status === 'done' && j.artifact_id && (
                  <div className="ig-art-actions">
                    <button className="ig-btn" onClick={() => openArtifact(j.artifact_id as number)} disabled={loadingId === j.artifact_id}>
                      <FileText size={12} /> {loadingId === j.artifact_id ? 'Opening…' : 'Open report'}
                    </button>
                  </div>
                )}
              </li>
            ))}
          </ul>
        </section>
      )}

      <section className="ig-section">
        <div className="ig-section-head">
          <h3>Artifacts</h3>
          <span className="ig-section-note">{selected ? selected.kind : `${filtered.length} shown`}</span>
        </div>

        {selected ? (
          <div className="ig-art-view">
            <div className="ig-art-head">
              <b>{selected.title}</b>
              <span>
                #{selected.id} · {selected.kind} · {fmtDate(selected.created_at)}
                {selected.sources_count ? ` · ${selected.sources_count} sources` : ''}
              </span>
            </div>
            <div className="ig-art-actions">
              {(['pdf', 'docx', 'xlsx', 'md'] as const).map((fmt) => (
                <button
                  key={fmt}
                  className="ig-btn ig-btn-ghost"
                  onClick={() => doExport(fmt)}
                  disabled={!!exporting}
                  title={`Export ${fmt.toUpperCase()}`}
                >
                  {exporting === fmt ? '…' : fmt.toUpperCase()}
                </button>
              ))}
              <button className="ig-x" onClick={deleteSelected} aria-label="Delete artifact" title="Delete artifact">
                <Trash2 size={13} />
              </button>
              <button className="ig-x" onClick={() => setSelected(null)} aria-label="Close artifact" title="Back to library">
                ×
              </button>
            </div>
            <div className="ig-md">
              <ReactMarkdown components={MD_COMPONENTS} remarkPlugins={[remarkGfm]}>{selected.content}</ReactMarkdown>
            </div>
          </div>
        ) : (
          <>
            <form className="ig-add-row" onSubmit={(e) => e.preventDefault()}>
              <input
                className="ig-field"
                placeholder="Filter artifacts…"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                aria-label="Filter artifacts"
              />
            </form>
            {ov && ov.artifacts.length === 0 && (
              <p className="jv-hint">
                No artifacts yet. Start research above — or say “Igris, research … and save a report.”
              </p>
            )}
            {ov && ov.artifacts.length > 0 && filtered.length === 0 && (
              <p className="jv-hint">No artifacts match “{query}”.</p>
            )}
            <ul className="ig-result-list">
              {filtered.map((a) => (
                <li key={a.id}>
                  <button className="ig-result" onClick={() => openArtifact(a.id)} disabled={loadingId === a.id}>
                    <span className="ig-result-title">{a.title}</span>
                    <span className="ig-result-path">
                      #{a.id} · {a.kind} · {fmtDate(a.created_at)}
                      {a.sources_count ? ` · ${a.sources_count} sources` : ''}
                    </span>
                    {a.summary && <span className="ig-result-snip">{a.summary}</span>}
                  </button>
                </li>
              ))}
            </ul>
          </>
        )}
      </section>
    </div>
  );
}

/* ============================================================ Connector & MCP Hub */

type HubOverview = {
  google: {
    oauth_client: boolean;
    connected: Record<string, boolean>;
    any_connected: boolean;
    setup_url: string;
    redirect_uri?: string;
    oauth_start?: string;
  };
  github: { connected: boolean };
  rss: { feeds: { name: string; url: string }[] };
  mcp: { servers: HubMcp[] };
  now: number;
};

type HubMcp = {
  name: string;
  transport: string;
  command: string;
  args: string[];
  url: string;
  has_token: boolean;
  enabled: boolean;
  tools: { name: string; description: string }[];
  tool_count: number;
  status: string;
  error: string;
  updated_at: number;
};

const GOOGLE_BADGES: [string, string][] = [
  ['gdrive', 'Drive'],
  ['google_tasks', 'Tasks'],
  ['gcontacts', 'Contacts'],
  ['gmail', 'Gmail'],
  ['gcalendar', 'Calendar'],
];

export function ConnectorsPanel() {
  const [ov, setOv] = useState<HubOverview | null>(null);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState('');

  const [gClientId, setGClientId] = useState('');
  const [gSecret, setGSecret] = useState('');
  const [ghToken, setGhToken] = useState('');
  const [rssUrl, setRssUrl] = useState('');
  const [rssName, setRssName] = useState('');
  const [mcpName, setMcpName] = useState('');
  const [mcpTransport, setMcpTransport] = useState<'stdio' | 'http'>('stdio');
  const [mcpCommand, setMcpCommand] = useState('');
  const [mcpArgs, setMcpArgs] = useState('');
  const [mcpUrl, setMcpUrl] = useState('');
  const [mcpToken, setMcpToken] = useState('');

  const load = useCallback(() => {
    api<HubOverview>('/v1/igris/connectors/overview')
      .then((d) => {
        setOv(d);
        setError('');
      })
      .catch((e) => setError(String(e?.message || e)));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const act = async (key: string, fn: () => Promise<any>, done?: string) => {
    setBusy(key);
    try {
      await fn();
      if (done) setNotice(done);
      setError('');
      load();
    } catch (e: any) {
      setNotice('');
      setError(String(e?.message || e));
    } finally {
      setBusy('');
    }
  };

  const saveGoogle = (e: React.FormEvent) => {
    e.preventDefault();
    void act(
      'google',
      () =>
        api('/v1/igris/connectors/google/setup', {
          method: 'POST',
          body: JSON.stringify({ client_id: gClientId.trim(), client_secret: gSecret.trim() }),
        }),
      'Google app saved. Click Connect Google to grant access.',
    ).then(() => {
      setGClientId('');
      setGSecret('');
    });
  };

  const connectGoogle = () => {
    const url = ov?.google.oauth_start || '/v1/connectors/gdrive/oauth/start';
    window.open(url, '_blank', 'width=620,height=780');
    setNotice('Finish Google consent in the new window, then press Refresh status.');
  };

  const saveGithub = (e: React.FormEvent) => {
    e.preventDefault();
    void act(
      'github',
      () =>
        api('/v1/igris/connectors/github', {
          method: 'POST',
          body: JSON.stringify({ token: ghToken.trim() }),
        }),
      'GitHub connected.',
    ).then(() => setGhToken(''));
  };

  const addRss = (e: React.FormEvent) => {
    e.preventDefault();
    const url = rssUrl.trim();
    if (!url) return;
    void act(
      'rss',
      () =>
        api('/v1/igris/connectors/rss/feeds', {
          method: 'POST',
          body: JSON.stringify({ url, name: rssName.trim() }),
        }),
      'RSS feed added.',
    ).then(() => {
      setRssUrl('');
      setRssName('');
    });
  };

  const addMcp = (e: React.FormEvent) => {
    e.preventDefault();
    const name = mcpName.trim();
    if (!name) return;
    const payload =
      mcpTransport === 'stdio'
        ? {
            name,
            transport: 'stdio',
            command: mcpCommand.trim(),
            args: mcpArgs.trim() ? mcpArgs.trim().split(/\s+/) : [],
          }
        : { name, transport: 'http', url: mcpUrl.trim(), token: mcpToken.trim() };
    void act(
      'mcp-add',
      () => api('/v1/igris/connectors/mcp', { method: 'POST', body: JSON.stringify(payload) }),
      'MCP server saved.',
    ).then(() => {
      setMcpName('');
      setMcpArgs('');
      setMcpToken('');
    });
  };

  const google = ov?.google;
  const connectedCount = google ? Object.values(google.connected).filter(Boolean).length : 0;

  return (
    <div className="ig-panel">
      {error && <p className="ig-alert">{error}</p>}
      {notice && <p className="ig-notice">{notice}</p>}

      <section className="ig-section">
        <div className="ig-section-head">
          <h3>
            <Link2 size={13} aria-hidden /> Connectors
          </h3>
          <span className="ig-section-note">
            <button className="ig-mini-btn" onClick={load} aria-label="Refresh connectors" title="Refresh">
              <RefreshCw size={12} />
            </button>
          </span>
        </div>

        {/* Google Workspace */}
        <div className="ig-conn-card">
          <div className="ig-conn-top">
            <span className="ig-conn-title">Google Workspace</span>
            <span className="ig-conn-sub">{google?.any_connected ? 'connected' : google?.oauth_client ? 'app configured' : 'not set up'}</span>
          </div>
          <div className="ig-badges">
            {GOOGLE_BADGES.map(([id, label]) => (
              <span key={id} className={`ig-badge ${google?.connected?.[id] ? 'on' : ''}`}>
                <i aria-hidden /> {label}
              </span>
            ))}
          </div>
          {google && google.oauth_client ? (
            <>
              <div className="ig-status-actions">
                <button className="ig-btn" onClick={connectGoogle}>
                  <Link2 size={12} /> {google.any_connected ? 'Reconnect Google' : 'Connect Google'}
                </button>
                <button className="ig-btn ig-btn-ghost" onClick={load}>
                  Refresh status
                </button>
              </div>
              <span className="ig-conn-sub">
                After consenting, press Refresh status. Drive, Tasks, Contacts, Gmail and Calendar share one sign-in.
                Redirect URI: <code>{google.redirect_uri}</code>
              </span>
            </>
          ) : (
            <>
              <p className="jv-hint">
                In Google Cloud Console create an OAuth Client ID (Desktop app), then paste it here. Redirect URI:{' '}
                <code>{google?.redirect_uri || '…'}</code>
              </p>
              <form className="ig-form" onSubmit={saveGoogle}>
                <div className="ig-form-row">
                  <input
                    className="ig-field"
                    placeholder="Client ID (…apps.googleusercontent.com)"
                    value={gClientId}
                    onChange={(e) => setGClientId(e.target.value)}
                    aria-label="Google client ID"
                  />
                  <input
                    className="ig-field"
                    type="password"
                    placeholder="Client Secret"
                    value={gSecret}
                    onChange={(e) => setGSecret(e.target.value)}
                    aria-label="Google client secret"
                  />
                </div>
                <div className="ig-form-actions">
                  <button className="ig-btn" type="submit" disabled={busy === 'google' || !gClientId.trim() || !gSecret.trim()}>
                    {busy === 'google' ? 'Saving…' : 'Save Google app'}
                  </button>
                </div>
              </form>
            </>
          )}
        </div>

        {/* GitHub */}
        <div className="ig-conn-card">
          <div className="ig-conn-top">
            <span className="ig-conn-title">GitHub Notifications</span>
            <span className="ig-conn-sub">{ov?.github.connected ? 'connected' : 'not connected'}</span>
          </div>
          {ov?.github.connected ? (
            <div className="ig-status-actions">
              <button
                className="ig-btn ig-btn-ghost"
                onClick={() => void act('github-off', () => api('/v1/igris/connectors/github', { method: 'DELETE' }), 'GitHub disconnected.')}
                disabled={busy === 'github-off'}
              >
                Disconnect GitHub
              </button>
            </div>
          ) : (
            <form className="ig-add-row" onSubmit={saveGithub}>
              <input
                className="ig-field"
                type="password"
                placeholder="GitHub personal access token"
                value={ghToken}
                onChange={(e) => setGhToken(e.target.value)}
                aria-label="GitHub token"
              />
              <button className="ig-add-btn" type="submit" disabled={busy === 'github' || !ghToken.trim()} aria-label="Connect GitHub">
                <Check size={15} />
              </button>
            </form>
          )}
          <span className="ig-conn-sub">Lets Igris list your unread GitHub notifications (token is validated and stored locally).</span>
        </div>

        {/* RSS */}
        <div className="ig-conn-card">
          <div className="ig-conn-top">
            <span className="ig-conn-title">RSS / News Feeds</span>
            <span className="ig-conn-sub">{ov ? `${ov.rss.feeds.length} feed${ov.rss.feeds.length === 1 ? '' : 's'}` : 'loading…'}</span>
          </div>
          <ul className="ig-task-list">
            {(ov?.rss.feeds ?? []).map((f) => (
              <li key={f.url} className="ig-task">
                <div className="ig-task-main">
                  <span className="ig-task-title">{f.name}</span>
                  <span className="ig-task-meta">
                    <span>{f.url}</span>
                  </span>
                </div>
                <button
                  className="ig-x"
                  aria-label={`Remove feed ${f.name}`}
                  title="Remove feed"
                  onClick={() =>
                    void act(
                      `rss-${f.url}`,
                      () =>
                        api(`/v1/igris/connectors/rss/feeds?url=${encodeURIComponent(f.url)}`, { method: 'DELETE' }),
                      'Feed removed.',
                    )
                  }
                >
                  <Trash2 size={13} />
                </button>
              </li>
            ))}
          </ul>
          <form className="ig-add-row" onSubmit={addRss}>
            <input
              className="ig-field"
              placeholder="https://example.com/feed.xml"
              value={rssUrl}
              onChange={(e) => setRssUrl(e.target.value)}
              aria-label="RSS feed URL"
            />
            <input
              className="ig-field"
              placeholder="Name (optional)"
              value={rssName}
              onChange={(e) => setRssName(e.target.value)}
              aria-label="RSS feed name"
            />
            <button className="ig-add-btn" type="submit" disabled={busy === 'rss' || !rssUrl.trim()} aria-label="Add RSS feed">
              <Plus size={15} />
            </button>
          </form>
          <span className="ig-conn-sub">Ask Igris “what's new in my feeds?” to read the latest headlines.</span>
        </div>
      </section>

      <section className="ig-section">
        <div className="ig-section-head">
          <h3>
            <Server size={13} aria-hidden /> MCP Servers
          </h3>
          <span className="ig-section-note">{ov ? `${ov.mcp.servers.length} configured` : 'loading…'}</span>
        </div>
        <p className="jv-hint">
          Connect Model Context Protocol servers (stdio command or streamable HTTP). Their tools appear to Igris as{' '}
          <code>mcp_&lt;server&gt;_&lt;tool&gt;</code> and can be gated per-tool in the Access tab.
        </p>

        <ul className="ig-rule-list">
          {(ov?.mcp.servers ?? []).map((s) => (
            <li key={s.name} className="ig-rule">
              <div className="ig-rule-top">
                <div className="ig-rule-main">
                  <span className="ig-rule-name">
                    {s.name}{' '}
                    <span className={`ig-job-status ${s.status === 'connected' ? 'is-done' : s.status === 'error' ? 'is-failed' : ''}`}>
                      {s.status}
                    </span>
                  </span>
                  <span className="ig-rule-when">
                    {s.transport === 'stdio' ? `${s.command} ${s.args.join(' ')}`.trim() : s.url}
                    {s.tool_count ? ` · ${s.tool_count} tool${s.tool_count === 1 ? '' : 's'}` : ''}
                  </span>
                </div>
                <button
                  className="ig-mini-btn"
                  aria-label={`Reconnect MCP server ${s.name}`}
                  title="Reconnect & refresh tools"
                  disabled={busy === `mcp-${s.name}`}
                  onClick={() =>
                    void act(
                      `mcp-${s.name}`,
                      () => api(`/v1/igris/connectors/mcp/${encodeURIComponent(s.name)}/connect`, { method: 'POST' }),
                      `Refreshed ${s.name}.`,
                    )
                  }
                >
                  <RefreshCw size={12} />
                </button>
                <button
                  className="ig-x"
                  aria-label={`Delete MCP server ${s.name}`}
                  title="Remove MCP server"
                  onClick={() =>
                    void act(
                      `mcp-del-${s.name}`,
                      () => api(`/v1/igris/connectors/mcp/${encodeURIComponent(s.name)}`, { method: 'DELETE' }),
                      `Removed ${s.name}.`,
                    )
                  }
                >
                  <Trash2 size={13} />
                </button>
              </div>
              {s.error && <p className="ig-rule-result is-error">Error: {s.error}</p>}
              {!!s.tools.length && (
                <div className="ig-mcp-tools">
                  {s.tools.slice(0, 12).map((t) => (
                    <code key={t.name} title={t.description}>
                      {t.name}
                    </code>
                  ))}
                </div>
              )}
            </li>
          ))}
        </ul>
        {ov && ov.mcp.servers.length === 0 && (
          <p className="jv-hint">No MCP servers yet. Add a stdio command or an HTTP endpoint below.</p>
        )}

        <form className="ig-form" onSubmit={addMcp}>
          <div className="ig-form-row">
            <input
              className="ig-field"
              placeholder="Server name (e.g. filesystem)"
              value={mcpName}
              onChange={(e) => setMcpName(e.target.value)}
              aria-label="MCP server name"
            />
            <select
              className="ig-field"
              value={mcpTransport}
              onChange={(e) => setMcpTransport(e.target.value as 'stdio' | 'http')}
              aria-label="MCP transport"
            >
              <option value="stdio">stdio (command)</option>
              <option value="http">Streamable HTTP (URL)</option>
            </select>
          </div>
          {mcpTransport === 'stdio' ? (
            <div className="ig-form-row">
              <input
                className="ig-field"
                placeholder="Command (e.g. npx or python)"
                value={mcpCommand}
                onChange={(e) => setMcpCommand(e.target.value)}
                aria-label="MCP command"
              />
              <input
                className="ig-field"
                placeholder="Arguments (space-separated)"
                value={mcpArgs}
                onChange={(e) => setMcpArgs(e.target.value)}
                aria-label="MCP arguments"
              />
            </div>
          ) : (
            <div className="ig-form-row">
              <input
                className="ig-field"
                placeholder="https://server.example.com/mcp"
                value={mcpUrl}
                onChange={(e) => setMcpUrl(e.target.value)}
                aria-label="MCP URL"
              />
              <input
                className="ig-field"
                type="password"
                placeholder="Bearer token (optional)"
                value={mcpToken}
                onChange={(e) => setMcpToken(e.target.value)}
                aria-label="MCP token"
              />
            </div>
          )}
          <div className="ig-form-actions">
            <button
              className="ig-btn"
              type="submit"
              disabled={busy === 'mcp-add' || !mcpName.trim() || (mcpTransport === 'stdio' ? !mcpCommand.trim() : !mcpUrl.trim())}
            >
              <Plus size={13} /> {busy === 'mcp-add' ? 'Connecting…' : 'Add & connect'}
            </button>
          </div>
        </form>
      </section>
    </div>
  );
}

/* ============================================================ Voice Coding Cockpit */

type CodingSession = {
  id: number;
  project_name?: string;
  task: string;
  status: string;
  summary: string;
  diff: string;
  error: string;
  created_at: number;
  steps: { step: number; action: string; ok: boolean }[];
};
type CodingOverview = {
  projects: { id: number; name: string; path: string }[];
  sessions: CodingSession[];
  counts: { projects: number; running: number; review: number };
};

export function CodingPanel() {
  const [ov, setOv] = useState<CodingOverview | null>(null);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState('');
  const [projPath, setProjPath] = useState('');
  const [projName, setProjName] = useState('');
  const [project, setProject] = useState('');
  const [task, setTask] = useState('');
  const [openDiff, setOpenDiff] = useState<number | null>(null);

  const load = useCallback(() => {
    api<CodingOverview>('/v1/igris/coding/overview')
      .then((d) => {
        setOv(d);
        setProject((cur) => cur || (d.projects[0] ? String(d.projects[0].id) : ''));
        setError('');
      })
      .catch((e) => setError(String(e?.message || e)));
  }, []);
  useEffect(() => {
    load();
  }, [load]);
  const running = ov?.counts.running ?? 0;
  useEffect(() => {
    const id = window.setInterval(load, running ? 2500 : 12000);
    return () => window.clearInterval(id);
  }, [running, load]);

  const act = async (key: string, fn: () => Promise<any>, done?: string) => {
    setBusy(key);
    try {
      await fn();
      if (done) setNotice(done);
      setError('');
      load();
    } catch (e: any) {
      setNotice('');
      setError(String(e?.message || e));
    } finally {
      setBusy('');
    }
  };

  const addProject = (e: React.FormEvent) => {
    e.preventDefault();
    if (!projPath.trim()) return;
    void act(
      'proj',
      () => api('/v1/igris/coding/projects', { method: 'POST', body: JSON.stringify({ path: projPath.trim(), name: projName.trim() }) }),
      'Project added.',
    ).then(() => {
      setProjPath('');
      setProjName('');
    });
  };
  const startJob = (e: React.FormEvent) => {
    e.preventDefault();
    if (!task.trim() || !project) return;
    void act(
      'start',
      () => api('/v1/igris/coding/start', { method: 'POST', body: JSON.stringify({ project, task: task.trim(), max_steps: 8 }) }),
      'Coding job started. I will notify you when the diff is ready for review.',
    ).then(() => setTask(''));
  };
  const apply = (id: number) => void act(`apply-${id}`, () => api(`/v1/igris/coding/sessions/${id}/apply`, { method: 'POST' }), 'Changes applied to your project working tree.');
  const discard = (id: number) =>
    void act(`discard-${id}`, () => api(`/v1/igris/coding/sessions/${id}/discard`, { method: 'POST' }), 'Coding session discarded.');

  return (
    <div className="ig-panel">
      {error && <p className="ig-alert">{error}</p>}
      {notice && <p className="ig-notice">{notice}</p>}

      <section className="ig-section">
        <div className="ig-section-head">
          <h3>
            <Server size={13} aria-hidden /> Voice Coding Cockpit
          </h3>
          <span className="ig-section-note">
            {ov ? `${ov.counts.projects} project${ov.counts.projects === 1 ? '' : 's'} · ${ov.counts.running} running · ${ov.counts.review} to review` : 'loading…'}
          </span>
        </div>
        <p className="jv-hint">
          Igris edits code in a safe disposable copy (git worktree), runs tests, then shows you the diff. Nothing
          touches your project until you press <b>Apply</b>.
        </p>

        {ov?.projects.length ? (
          <form className="ig-form" onSubmit={startJob}>
            <div className="ig-form-row">
              <select className="ig-field" value={project} onChange={(e) => setProject(e.target.value)} aria-label="Coding project">
                {ov.projects.map((p) => (
                  <option key={p.id} value={String(p.id)}>
                    {p.name}
                  </option>
                ))}
              </select>
            </div>
            <input
              className="ig-field"
              placeholder="Task, e.g. Fix the failing test in test_math.py"
              value={task}
              onChange={(e) => setTask(e.target.value)}
              aria-label="Coding task"
            />
            <div className="ig-form-actions">
              <button className="ig-btn" type="submit" disabled={busy === 'start' || !task.trim() || !project}>
                {busy === 'start' ? 'Starting…' : 'Start coding job'}
              </button>
            </div>
          </form>
        ) : (
          <p className="jv-hint">Add a local git repository below to get started.</p>
        )}

        <form className="ig-add-row" onSubmit={addProject}>
          <input
            className="ig-field"
            placeholder="Path to a git repo (e.g. C:\\Projects\\my-app)"
            value={projPath}
            onChange={(e) => setProjPath(e.target.value)}
            aria-label="Project path"
          />
          <input
            className="ig-field"
            placeholder="Name (optional)"
            value={projName}
            onChange={(e) => setProjName(e.target.value)}
            aria-label="Project name"
          />
          <button className="ig-add-btn" type="submit" disabled={busy === 'proj' || !projPath.trim()} aria-label="Add coding project">
            <Plus size={15} />
          </button>
        </form>
      </section>

      <section className="ig-section">
        <div className="ig-section-head">
          <h3>Coding jobs</h3>
          <span className="ig-section-note">{ov ? `${ov.sessions.length} recent` : ''}</span>
        </div>
        {ov && ov.sessions.length === 0 && <p className="jv-hint">No coding jobs yet.</p>}
        <ul className="ig-rule-list">
          {(ov?.sessions ?? []).map((s) => (
            <li key={s.id} className="ig-rule">
              <div className="ig-rule-top">
                <div className="ig-rule-main">
                  <span className="ig-rule-name">
                    #{s.id} {s.project_name || 'Project'}{' '}
                    <span className={`ig-job-status ${s.status === 'failed' ? 'is-failed' : s.status === 'applied' ? 'is-done' : s.status === 'running' || s.status === 'queued' ? 'is-running' : ''}`}>
                      {s.status.replace('_', ' ')}
                    </span>
                  </span>
                  <span className="ig-rule-when">{s.task}</span>
                </div>
              </div>
              {s.summary && <p className="ig-rule-result">{s.summary}</p>}
              {s.error && <p className="ig-rule-result is-error">Error: {s.error}</p>}
              <div className="ig-art-actions">
                {!!s.diff && (
                  <button className="ig-btn ig-btn-ghost" onClick={() => setOpenDiff(openDiff === s.id ? null : s.id)}>
                    {openDiff === s.id ? 'Hide diff' : 'Review diff'}
                  </button>
                )}
                {s.status === 'awaiting_review' && (
                  <>
                    <button className="ig-btn" onClick={() => apply(s.id)} disabled={busy === `apply-${s.id}`}>
                      <Check size={12} /> Apply
                    </button>
                    <button className="ig-btn ig-btn-ghost" onClick={() => discard(s.id)} disabled={busy === `discard-${s.id}`}>
                      <Trash2 size={12} /> Discard
                    </button>
                  </>
                )}
              </div>
              {openDiff === s.id && s.diff && <pre className="ig-diff">{s.diff.slice(0, 12000)}</pre>}
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}

/* ============================================================ Wake word + profiles */

export function AccessIdentityPanel() {
  const [data, setData] = useState<{ profiles: any[]; wake_word: any } | null>(null);
  const [phrase, setPhrase] = useState('Igris');
  const [name, setName] = useState('');
  const [role, setRole] = useState<'member' | 'guest'>('guest');
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState('');

  const load = useCallback(() => {
    api<{ profiles: any[]; wake_word: any }>('/v1/igris/profiles')
      .then((d) => {
        setData(d);
        setPhrase(d.wake_word?.phrase || 'Igris');
        setError('');
      })
      .catch((e) => setError(String(e?.message || e)));
  }, []);
  useEffect(() => {
    load();
  }, [load]);

  const act = async (key: string, fn: () => Promise<any>, done?: string) => {
    setBusy(key);
    try {
      await fn();
      if (done) setNotice(done);
      setError('');
      load();
    } catch (e: any) {
      setNotice('');
      setError(String(e?.message || e));
    } finally {
      setBusy('');
    }
  };

  const saveWake = (e: React.FormEvent) => {
    e.preventDefault();
    void act('wake', () => api('/v1/igris/wake-word', { method: 'PUT', body: JSON.stringify({ phrase: phrase.trim() }) }), `Wake word saved: “${phrase.trim()}”.`);
  };
  const addProfile = (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim()) return;
    void act('prof-add', () => api('/v1/igris/profiles', { method: 'POST', body: JSON.stringify({ name: name.trim(), role }) }), 'Profile added.').then(() => setName(''));
  };

  return (
    <div className="ig-panel">
      {error && <p className="ig-alert">{error}</p>}
      {notice && <p className="ig-notice">{notice}</p>}
      <section className="ig-section">
        <div className="ig-section-head">
          <h3>Wake word & Voice profiles</h3>
          <span className="ig-section-note">{data ? `${data.profiles.length} profile${data.profiles.length === 1 ? '' : 's'}` : 'loading…'}</span>
        </div>
        <p className="jv-hint">
          Change the phrase that wakes Igris, and give family or guests their own profile. Guests can only use
          weather, web search and briefings.
        </p>
        <form className="ig-add-row" onSubmit={saveWake}>
          <input
            className="ig-field"
            placeholder='Wake word, e.g. "Hey Igris"'
            value={phrase}
            onChange={(e) => setPhrase(e.target.value)}
            aria-label="Wake word"
          />
          <button className="ig-btn" type="submit" disabled={busy === 'wake' || phrase.trim().length < 2}>
            Save
          </button>
        </form>
        <ul className="ig-rule-list">
          {(data?.profiles ?? []).map((p) => (
            <li key={p.id} className="ig-rule">
              <div className="ig-rule-top">
                <div className="ig-rule-main">
                  <span className="ig-rule-name">
                    {p.name}{' '}
                    <span className={`ig-job-status ${p.role === 'owner' ? 'is-done' : ''}`}>{p.role}</span>
                  </span>
                  <span className="ig-rule-when">
                    {p.voice_enrolled ? 'voice learned' : 'no voiceprint yet — use voice setup to learn it'}
                  </span>
                </div>
                {p.role !== 'owner' && (
                  <button
                    className="ig-x"
                    onClick={() => void act(`del-${p.id}`, () => api(`/v1/igris/profiles/${encodeURIComponent(p.id)}`, { method: 'DELETE' }), 'Profile removed.')}
                    aria-label={`Delete profile ${p.name}`}
                    title="Delete profile"
                  >
                    <Trash2 size={13} />
                  </button>
                )}
              </div>
            </li>
          ))}
        </ul>
        <form className="ig-add-row" onSubmit={addProfile}>
          <input className="ig-field" placeholder="New profile name" value={name} onChange={(e) => setName(e.target.value)} aria-label="Profile name" />
          <select className="ig-field" value={role} onChange={(e) => setRole(e.target.value as 'member' | 'guest')} aria-label="Profile role">
            <option value="guest">Guest</option>
            <option value="member">Member</option>
          </select>
          <button className="ig-add-btn" type="submit" disabled={busy === 'prof-add' || !name.trim()} aria-label="Add profile">
            <Plus size={15} />
          </button>
        </form>
      </section>
    </div>
  );
}

/* ============================================================ Meeting Notes & Translation */

export function MeetingPanel() {
  const [ov, setOv] = useState<{ meetings: any[]; counts: any } | null>(null);
  const [current, setCurrent] = useState<any>(null);
  const [title, setTitle] = useState('');
  const [kind, setKind] = useState<'meeting' | 'lecture'>('meeting');
  const [translateTo, setTranslateTo] = useState('');
  const [includeSystem, setIncludeSystem] = useState(true);
  const [recording, setRecording] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const recRef = useRef<any>(null);
  const cleanupRef = useRef<(() => void) | null>(null);

  const load = useCallback(() => {
    api<{ meetings: any[]; counts: any }>('/v1/igris/meetings/overview')
      .then((d) => {
        setOv(d);
        setCurrent((cur: any) => cur || (d.meetings[0] ?? null));
        setError('');
      })
      .catch((e) => setError(String(e?.message || e)));
  }, []);
  useEffect(() => {
    load();
  }, [load]);

  const stopCapture = useCallback(() => {
    try {
      recRef.current?.stop();
    } catch {}
    recRef.current = null;
    try {
      cleanupRef.current?.();
    } catch {}
    cleanupRef.current = null;
    setRecording(false);
  }, []);

  const startCapture = async (id: number) => {
    let ctx: AudioContext | null = null;
    try {
      ctx = new AudioContext();
      const dest = ctx.createMediaStreamDestination();
      const tracks: MediaStreamTrack[] = [];
      const mic = await navigator.mediaDevices.getUserMedia({ audio: true });
      mic.getTracks().forEach((t) => {
        tracks.push(t);
        ctx!.createMediaStreamSource(new MediaStream([t])).connect(dest);
      });
      if (includeSystem) {
        try {
          const disp = await navigator.mediaDevices.getDisplayMedia({ video: true, audio: true } as any);
          const audio = disp.getAudioTracks();
          audio.forEach((t) => {
            tracks.push(t);
            ctx!.createMediaStreamSource(new MediaStream([t])).connect(dest);
          });
          disp.getVideoTracks().forEach((t) => t.stop());
        } catch {
          setNotice('Screen audio was not shared; recording the microphone only.');
        }
      }
      const mime = MediaRecorder.isTypeSupported('audio/webm;codecs=opus') ? 'audio/webm;codecs=opus' : '';
      const rec = new MediaRecorder(dest.stream, mime ? { mimeType: mime } : undefined);
      rec.ondataavailable = async (ev) => {
        if (!ev.data || ev.data.size < 800) return;
        const fd = new FormData();
        fd.append('audio', ev.data, 'chunk.webm');
        try {
          const r = await fetch(`${hub()}/v1/igris/meetings/${id}/chunk`, { method: 'POST', headers: authHeaders(), body: fd });
          if (r.ok) setCurrent(await r.json());
        } catch {}
      };
      rec.start(12000);
      recRef.current = rec;
      cleanupRef.current = () => {
        tracks.forEach((t) => t.stop());
        ctx?.close().catch(() => undefined);
      };
      setRecording(true);
      setError('');
    } catch (e: any) {
      cleanupRef.current?.();
      setRecording(false);
      setError('Microphone unavailable: ' + String(e?.message || e));
    }
  };

  const start = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const m = await api('/v1/igris/meetings', {
        method: 'POST',
        body: JSON.stringify({ title: title.trim(), kind, translate_to: translateTo.trim() }),
      });
      setCurrent(m);
      setTitle('');
      setNotice('Recording started. Keep this tab open; audio is transcribed locally.');
      load();
      await startCapture(m.id);
    } catch (e: any) {
      setError(String(e?.message || e));
    }
  };

  const stop = async () => {
    if (!current) return;
    stopCapture();
    try {
      setNotice('Finishing notes and summary…');
      const m = await api(`/v1/igris/meetings/${current.id}/stop`, { method: 'POST' });
      setCurrent(m);
      setNotice(m.summary ? `Meeting notes ready: ${m.summary}` : 'Meeting stopped.');
      load();
    } catch (e: any) {
      setError(String(e?.message || e));
    }
  };

  return (
    <div className="ig-panel">
      {error && <p className="ig-alert">{error}</p>}
      {notice && <p className="ig-notice">{notice}</p>}
      <section className="ig-section">
        <div className="ig-section-head">
          <h3>
            <Mic size={13} aria-hidden /> Meeting & Lecture Copilot
          </h3>
          <span className="ig-section-note">{recording ? 'recording' : ov ? `${ov.counts.total} saved` : 'loading…'}</span>
        </div>
        <p className="jv-hint">
          Capture your mic and (optionally) the call or lecture audio. Audio is transcribed locally with Whisper and
          never stored; stop to get a summary, an artifact and action items in Mission Control.
        </p>
        {!recording && (
          <form className="ig-form" onSubmit={start}>
            <div className="ig-form-row">
              <input className="ig-field" placeholder="Title (optional)" value={title} onChange={(e) => setTitle(e.target.value)} aria-label="Meeting title" />
              <select className="ig-field" value={kind} onChange={(e) => setKind(e.target.value as 'meeting' | 'lecture')} aria-label="Note type">
                <option value="meeting">Meeting</option>
                <option value="lecture">Lecture</option>
              </select>
            </div>
            <div className="ig-form-row">
              <input className="ig-field" placeholder="Live translate to (optional), e.g. English, Hindi" value={translateTo} onChange={(e) => setTranslateTo(e.target.value)} aria-label="Translate to" />
            </div>
            <label className="ig-inline-label" style={{ gap: 6 }}>
              <input type="checkbox" checked={includeSystem} onChange={(e) => setIncludeSystem(e.target.checked)} aria-label="Include system audio" />
              Include system/call audio
            </label>
            <div className="ig-form-actions">
              <button className="ig-btn" type="submit">
                <Mic size={13} /> Start notes
              </button>
            </div>
          </form>
        )}
        {recording && (
          <div className="ig-status-actions">
            <button className="ig-btn" onClick={stop}>
              <Square size={12} /> Stop & summarize
            </button>
          </div>
        )}
      </section>

      {current && (
        <section className="ig-section">
          <div className="ig-section-head">
            <h3>{current.title}</h3>
            <span className={`ig-job-status ${current.status === 'recording' ? 'is-running' : 'is-done'}`}>{current.status}</span>
          </div>
          {current.summary && <p className="jv-hint">{current.summary}</p>}
          {!!current.action_items?.length && (
            <ul className="ig-rule-list">
              {current.action_items.map((a: string, i: number) => (
                <li key={i} className="ig-chip">
                  <Check size={12} /> {a}
                </li>
              ))}
            </ul>
          )}
          {current.transcript && (
            <pre className="ig-diff" aria-label="Live transcript">
              {current.transcript}
            </pre>
          )}
          {current.translation && (
            <>
              <span className="ig-conn-sub">Live translation → {current.translate_to}</span>
              <pre className="ig-diff" aria-label="Live translation">
                {current.translation}
              </pre>
            </>
          )}
        </section>
      )}

      <section className="ig-section">
        <div className="ig-section-head">
          <h3>Recent notes</h3>
        </div>
        <ul className="ig-rule-list">
          {(ov?.meetings ?? []).map((m) => (
            <li key={m.id} className="ig-rule">
              <div className="ig-rule-top">
                <div className="ig-rule-main">
                  <span className="ig-rule-name">
                    #{m.id} {m.title}
                  </span>
                  <span className="ig-rule-when">
                    {m.kind} · {m.status}
                    {m.summary ? ` · ${m.summary.slice(0, 80)}` : ''}
                  </span>
                </div>
                <button className="ig-mini-btn" onClick={() => setCurrent(m)} title="Open notes" aria-label={`Open meeting ${m.title}`}>
                  <FileText size={12} />
                </button>
              </div>
            </li>
          ))}
        </ul>
        {ov && ov.meetings.length === 0 && <p className="jv-hint">No meeting or lecture notes yet.</p>}
      </section>
    </div>
  );
}

/* ============================================================ Updates */

export function UpdatesPanel() {
  const [st, setSt] = useState<any>(null);
  const [msg, setMsg] = useState('');
  const [busy, setBusy] = useState('');
  const load = useCallback(() => {
    api('/v1/igris/updates/status')
      .then((d) => setSt(d))
      .catch((e) => setMsg(String(e?.message || e)));
  }, []);
  useEffect(() => {
    load();
  }, [load]);
  const call = async (path: string, label: string) => {
    setBusy(label);
    try {
      const d = await api(path, { method: 'POST', body: JSON.stringify({ restart: true }) });
      setMsg(d.updated ? `Updated to ${String(d.after).slice(0, 7)} — restarting Igris…` : d.rolled_back ? 'Rolled back — restarting Igris…' : d.reason || 'Already up to date.');
      load();
    } catch (e: any) {
      setMsg(String(e?.message || e));
    } finally {
      setBusy('');
    }
  };
  const u = st?.update;
  return (
    <section className="ig-section">
      <div className="ig-section-head">
        <h3>Updates</h3>
        <span className="ig-section-note">{st ? (u?.git ? `current ${u.current_short}` : 'not a git install') : 'checking…'}</span>
      </div>
      {msg && <p className="ig-notice">{msg}</p>}
      {st && !st.ok && <p className="jv-hint">Couldn't check updates: {st.error}</p>}
      {u?.available && (
        <p className="jv-hint">
          Update available: <b>{u.current_short} → {u.latest_short}</b>{u.notes ? ` — ${u.notes}` : ''}
        </p>
      )}
      <div className="ig-status-actions">
        <button className="ig-btn ig-btn-ghost" onClick={load} disabled={!!busy}>
          <RefreshCw size={12} /> Check
        </button>
        {u?.available && (
          <button className="ig-btn" onClick={() => call('/v1/igris/updates/apply', 'apply')} disabled={!!busy || u?.dirty}>
            <Check size={12} /> Install update
          </button>
        )}
        {st?.can_rollback && (
          <button className="ig-btn ig-btn-ghost" onClick={() => call('/v1/igris/updates/rollback', 'rollback')} disabled={!!busy}>
            Roll back
          </button>
        )}
      </div>
    </section>
  );
}
