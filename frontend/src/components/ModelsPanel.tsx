import { useCallback, useEffect, useMemo, useState } from 'react';
import { Check, ChevronDown, ChevronRight, KeyRound, RefreshCw, Trash2 } from 'lucide-react';
import { authHeaders } from '../lib/api';
import { hub } from '../lib/phone';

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

type Provider = {
  id: string;
  label: string;
  kind: 'local' | 'direct';
  key_var: string;
  key_set: boolean;
  signed_in: boolean;
  available?: boolean;
  base_url: string;
  base_url_set?: boolean;
  default_model: string;
  active: boolean;
  active_model: string;
  model_count?: number;
  models?: string[];
};

type Overview = {
  active: { provider: string | null; label: string; model: string };
  providers: Provider[];
};

type ModelsState = { loading: boolean; models: string[]; error: string };

export function ModelsPanel() {
  const [data, setData] = useState<Overview | null>(null);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState('');
  const [expanded, setExpanded] = useState<string | null>(null);
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [keyDrafts, setKeyDrafts] = useState<Record<string, string>>({});
  const [baseDrafts, setBaseDrafts] = useState<Record<string, string>>({});
  const [models, setModels] = useState<Record<string, ModelsState>>({});
  const [addId, setAddId] = useState('');
  const [addKey, setAddKey] = useState('');
  const [addBase, setAddBase] = useState('');
  const [openMenu, setOpenMenu] = useState<string | null>(null);
  const [menuFilter, setMenuFilter] = useState('');

  const loadModels = useCallback(async (id: string) => {
    setModels((m) => ({
      ...m,
      [id]: { loading: true, models: m[id]?.models || [], error: '' },
    }));
    try {
      const r = await api<{ provider: string; models: string[]; default_model: string; error: string }>(
        `/v1/igris/providers/${encodeURIComponent(id)}/models`,
      );
      setModels((m) => ({
        ...m,
        [id]: { loading: false, models: r.models || [], error: r.error || '' },
      }));
    } catch (e: any) {
      setModels((m) => ({
        ...m,
        [id]: { loading: false, models: m[id]?.models || [], error: String(e?.message || e) },
      }));
    }
  }, []);

  const load = useCallback(async (silent = false) => {
    if (!silent) setBusy('refresh');
    try {
      const d = await api<Overview>('/v1/igris/providers');
      setData(d);
      setError('');
      setModels((prev) => {
        const next = { ...prev };
        for (const p of d.providers) {
          if (p.id === 'ollama' && Array.isArray(p.models) && !next.ollama) {
            next.ollama = { loading: false, models: p.models, error: '' };
          }
        }
        return next;
      });
      setDrafts((prev) => {
        const next = { ...prev };
        for (const p of d.providers) {
          if (next[p.id] === undefined) {
            next[p.id] = p.active ? p.active_model || p.default_model || '' : p.default_model || '';
          }
        }
        return next;
      });
      setBaseDrafts((prev) => {
        const next = { ...prev };
        for (const p of d.providers) {
          if (p.id === 'custom' && next[p.id] === undefined) next[p.id] = p.base_url || '';
        }
        return next;
      });
      const signed = d.providers.filter((p) => p.signed_in);
      setExpanded((cur) => {
        if (cur && signed.some((p) => p.id === cur)) return cur;
        if (d.active.provider && signed.some((p) => p.id === d.active.provider)) return d.active.provider;
        return signed[0]?.id ?? null;
      });
      setAddId((cur) => {
        const available = d.providers.filter((p) => !p.signed_in && p.id !== 'ollama');
        if (cur && available.some((p) => p.id === cur)) return cur;
        return available[0]?.id || '';
      });
    } catch (e: any) {
      setError(String(e?.message || e));
    } finally {
      if (!silent) setBusy('');
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  // Close the model dropdown on outside click or Escape.
  useEffect(() => {
    if (!openMenu) return;
    const onDown = (e: MouseEvent) => {
      const el = e.target as Element | null;
      if (!el || !el.closest('.mdl-combo-wrap')) {
        setOpenMenu(null);
        setMenuFilter('');
      }
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setOpenMenu(null);
        setMenuFilter('');
      }
    };
    document.addEventListener('mousedown', onDown);
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('mousedown', onDown);
      document.removeEventListener('keydown', onKey);
    };
  }, [openMenu]);

  // Load the provider's model list the first time a signed-in card is expanded.
  useEffect(() => {
    if (!data || !expanded || expanded in models) return;
    const p = data.providers.find((x) => x.id === expanded);
    if (p?.signed_in) void loadModels(expanded);
  }, [data, expanded, models, loadModels]);

  const signedIn = useMemo(() => (data?.providers || []).filter((p) => p.signed_in), [data]);
  const availableToAdd = useMemo(
    () => (data?.providers || []).filter((p) => !p.signed_in && p.id !== 'ollama'),
    [data],
  );
  const ollama = data?.providers.find((p) => p.id === 'ollama');

  const saveKey = async (id: string, apiKey: string, baseUrl = ''): Promise<boolean> => {
    setBusy(`key-${id}`);
    try {
      const d = await api<Overview>(`/v1/igris/providers/${encodeURIComponent(id)}/key`, {
        method: 'PUT',
        body: JSON.stringify({ api_key: apiKey.trim(), base_url: baseUrl.trim() }),
      });
      setData(d);
      const p = d.providers.find((x) => x.id === id);
      setNotice(`${p?.label || id} connected.`);
      setError('');
      setModels((m) => {
        const next = { ...m };
        delete next[id];
        return next;
      });
      setExpanded(id);
      setDrafts((prev) => ({
        ...prev,
        [id]: prev[id] || p?.default_model || '',
      }));
      return true;
    } catch (e: any) {
      setError(String(e?.message || e));
      setNotice('');
      return false;
    } finally {
      setBusy('');
    }
  };

  const useModel = async (p: Provider, chosen?: string) => {
    if (busy) return;
    const model = (chosen ?? drafts[p.id] ?? '').trim() || p.default_model || '';
    setBusy(`use-${p.id}`);
    try {
      const d = await api<Overview>('/v1/igris/providers/active', {
        method: 'POST',
        body: JSON.stringify({
          provider: p.id,
          model,
          base_url: p.id === 'custom' ? baseDrafts[p.id] || '' : '',
        }),
      });
      setData(d);
      setNotice(
        `Active brain: ${d.active.label}${d.active.model ? ` - ${d.active.model}` : ''}.`,
      );
      setError('');
    } catch (e: any) {
      setError(String(e?.message || e));
      setNotice('');
    } finally {
      setBusy('');
    }
  };

  const removeKey = async (p: Provider) => {
    setBusy(`del-${p.id}`);
    try {
      const d = await api<Overview>(`/v1/igris/providers/${encodeURIComponent(p.id)}/key`, {
        method: 'DELETE',
      });
      setData(d);
      setNotice(`${p.label} key removed.`);
      setError('');
    } catch (e: any) {
      setError(String(e?.message || e));
      setNotice('');
    } finally {
      setBusy('');
    }
  };

  const addProvider = data?.providers.find((p) => p.id === addId);

  const submitAdd = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!addId || !addKey.trim()) return;
    const ok = await saveKey(addId, addKey, addId === 'custom' ? addBase : '');
    if (ok) {
      setAddKey('');
      setAddBase('');
    }
  };

  const modelOptions = (p: Provider) => {
    const state = models[p.id];
    const list = [...(state?.models || [])];
    for (const extra of [p.default_model, p.active_model, drafts[p.id]]) {
      if (extra && !list.includes(extra)) list.push(extra);
    }
    return list;
  };

  return (
    <div className="ig-panel mdl-panel">
      {error && <p className="ig-alert">{error}</p>}
      {notice && <p className="ig-notice">{notice}</p>}

      <section className="ig-section">
        <div className="ig-section-head">
          <h3>Active brain</h3>
          <button
            className="ig-btn ig-btn-ghost"
            type="button"
            onClick={() => void load()}
            disabled={busy === 'refresh'}
            title="Refresh providers"
          >
            <RefreshCw size={12} /> Refresh
          </button>
        </div>
        {!data && <p className="jv-hint">Loading providers.</p>}
        {data && (
          <div className="mdl-active">
            <b>{data.active.label}</b>
            <code>{data.active.model || 'Choose a model below'}</code>
          </div>
        )}
        <p className="jv-hint">
          Providers you sign into are listed below. Pick any model to switch the brain instantly - no restart
          needed.
        </p>
      </section>

      <section className="ig-section">
        <div className="ig-section-head">
          <h3>Signed in</h3>
          <span className="ig-section-note">
            {signedIn.length} provider{signedIn.length === 1 ? '' : 's'}
          </span>
        </div>
        {data && signedIn.length === 0 && (
          <p className="jv-hint">
            No LLM providers connected yet. Add an API key below, or start Ollama to use local models.
          </p>
        )}
        <div className="mdl-cards">
          {signedIn.map((p) => {
            const open = expanded === p.id;
            const st = models[p.id];
            const opts = modelOptions(p);
            const draft = drafts[p.id] ?? '';
            return (
              <div key={p.id} className={`mdl-card ${p.active ? 'is-active' : ''}`}>
                <button
                  type="button"
                  className="mdl-head"
                  onClick={() => setExpanded(open ? null : p.id)}
                  aria-expanded={open}
                >
                  <span className="mdl-name">
                    <span>{p.label}</span>
                    <span className="mdl-sub">
                      {p.kind === 'local'
                        ? `Local${p.model_count ? ` - ${p.model_count} installed model${p.model_count === 1 ? '' : 's'}` : ''}`
                        : p.id === 'custom'
                          ? p.base_url || 'Custom endpoint'
                          : p.default_model}
                    </span>
                  </span>
                  <span className="mdl-badges">
                    {p.active && <span className="mdl-badge on">Active</span>}
                    <span className="mdl-badge on">{p.kind === 'local' ? 'Running' : 'Signed in'}</span>
                    {open ? <ChevronDown size={15} /> : <ChevronRight size={15} />}
                  </span>
                </button>

                {open && (
                  <div className="mdl-body">
                    <div className="mdl-model-row">
                      <div className="mdl-combo-wrap">
                        <button
                          type="button"
                          className="mdl-combo"
                          onClick={() => {
                            setOpenMenu(openMenu === p.id ? null : p.id);
                            setMenuFilter('');
                          }}
                          aria-haspopup="listbox"
                          aria-expanded={openMenu === p.id}
                          aria-label={`Choose a model for ${p.label}`}
                        >
                          <span>{draft || p.default_model || 'Select a model'}</span>
                          <ChevronDown size={15} />
                        </button>
                        {openMenu === p.id && (
                          <div className="mdl-menu" role="listbox" aria-label={`${p.label} models`}>
                            {opts.length > 6 && (
                              <input
                                className="mdl-filter"
                                placeholder="Filter models..."
                                value={menuFilter}
                                onChange={(e) => setMenuFilter(e.target.value)}
                                onClick={(e) => e.stopPropagation()}
                                aria-label={`Filter ${p.label} models`}
                              />
                            )}
                            <div className="mdl-options">
                              {opts
                                .filter((m) => !menuFilter.trim() || m.toLowerCase().includes(menuFilter.trim().toLowerCase()))
                                .map((m) => (
                                  <button
                                    key={m}
                                    type="button"
                                    role="option"
                                    aria-selected={draft === m}
                                    className={`mdl-option ${draft === m ? 'on' : ''}`}
                                    onClick={() => {
                                      setDrafts((d) => ({ ...d, [p.id]: m }));
                                      setOpenMenu(null);
                                      setMenuFilter('');
                                      void useModel(p, m);
                                    }}
                                    title={m}
                                  >
                                    <span>{m}</span>
                                    {draft === m && <Check size={13} />}
                                  </button>
                                ))}
                              {opts.filter((m) => !menuFilter.trim() || m.toLowerCase().includes(menuFilter.trim().toLowerCase())).length === 0 && (
                                <div className="mdl-option-empty">No matching models</div>
                              )}
                            </div>
                          </div>
                        )}
                      </div>
                      <button
                        className="ig-btn"
                        type="button"
                        onClick={() => void useModel(p)}
                        disabled={!!busy || !draft.trim()}
                      >
                        <Check size={12} /> Use model
                      </button>
                      <button
                        className="ig-btn ig-btn-ghost"
                        type="button"
                        onClick={() => void loadModels(p.id)}
                        disabled={!!busy || st?.loading}
                        title="Reload model list from the provider"
                        aria-label={`Refresh models for ${p.label}`}
                      >
                        <RefreshCw size={12} />
                      </button>
                    </div>
                    <p className="mdl-models-note">
                      {st?.loading
                        ? 'Loading models from provider...'
                        : st?.error
                          ? st.error
                          : st && st.models.length > 0
                            ? `${st.models.length} model${st.models.length === 1 ? '' : 's'} available - click the model box to pick one`
                            : 'Enter a model ID using the custom model option below, or refresh to load the list.'}
                    </p>
                    <details className="ig-details mdl-details mdl-custom-model">
                      <summary>Use a custom model ID</summary>
                      <input
                        className="ig-field"
                        placeholder={p.default_model || 'Model ID'}
                        value={draft}
                        onChange={(e) => setDrafts((d) => ({ ...d, [p.id]: e.target.value }))}
                        aria-label={`Custom model ID for ${p.label}`}
                      />
                    </details>

                    {p.kind === 'direct' && (
                      <details className="ig-details mdl-details">
                        <summary>Update or remove API key</summary>
                        <div className="mdl-form">
                          <div className="mdl-row">
                            <input
                              className="ig-field"
                              type="password"
                              autoComplete="off"
                              placeholder={`New ${p.key_var} value`}
                              value={keyDrafts[p.id] || ''}
                              onChange={(e) =>
                                setKeyDrafts((d) => ({ ...d, [p.id]: e.target.value }))
                              }
                              aria-label={`New API key for ${p.label}`}
                            />
                            <button
                              className="ig-btn"
                              type="button"
                              disabled={!!busy || !(keyDrafts[p.id] || '').trim()}
                              onClick={async () => {
                                const ok = await saveKey(
                                  p.id,
                                  keyDrafts[p.id] || '',
                                  p.id === 'custom' ? baseDrafts[p.id] || '' : '',
                                );
                                if (ok) setKeyDrafts((d) => ({ ...d, [p.id]: '' }));
                              }}
                            >
                              Save key
                            </button>
                          </div>
                          {p.id === 'custom' && (
                            <input
                              className="ig-field"
                              placeholder="https://host/v1"
                              value={baseDrafts[p.id] || ''}
                              onChange={(e) =>
                                setBaseDrafts((d) => ({ ...d, [p.id]: e.target.value }))
                              }
                              aria-label="Base URL for custom provider"
                            />
                          )}
                          {!p.active && (
                            <button
                              className="ig-btn ig-btn-ghost"
                              type="button"
                              disabled={!!busy}
                              onClick={() => void removeKey(p)}
                            >
                              <Trash2 size={12} /> Remove key
                            </button>
                          )}
                        </div>
                      </details>
                    )}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </section>

      <section className="ig-section">
        <div className="ig-section-head">
          <h3>Add another provider</h3>
        </div>
        {availableToAdd.length === 0 && ollama?.signed_in ? (
          <p className="jv-hint">All supported providers and local Ollama are connected.</p>
        ) : (
          <>
            {availableToAdd.length > 0 && (
              <form className="mdl-form" onSubmit={submitAdd}>
                <div className="mdl-row">
                  <select
                    className="ig-field"
                    value={addId}
                    onChange={(e) => {
                      setAddId(e.target.value);
                      setAddBase('');
                    }}
                    aria-label="Provider to add"
                  >
                    {availableToAdd.map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.label}
                      </option>
                    ))}
                  </select>
                </div>
                {addId === 'custom' && (
                  <input
                    className="ig-field"
                    placeholder="Base URL, e.g. https://host/v1"
                    value={addBase}
                    onChange={(e) => setAddBase(e.target.value)}
                    aria-label="Custom base URL"
                  />
                )}
                <div className="mdl-row">
                  <input
                    className="ig-field"
                    type="password"
                    autoComplete="off"
                    placeholder={addProvider?.key_var || 'API key'}
                    value={addKey}
                    onChange={(e) => setAddKey(e.target.value)}
                    aria-label="API key"
                  />
                  <button
                    className="ig-btn"
                    type="submit"
                    disabled={!!busy || !addId || !addKey.trim()}
                  >
                    <KeyRound size={12} /> Connect
                  </button>
                </div>
                {addProvider && (
                  <p className="jv-hint">
                    Default model: <code>{addProvider.default_model || 'set in the next step'}</code>
                  </p>
                )}
              </form>
            )}
            {ollama && !ollama.signed_in && (
              <div className="mdl-local">
                <div>
                  <b>Local Ollama</b>
                  <p className="jv-hint">
                    {ollama.label} is not running at {ollama.base_url.replace(/\/v1$/, '')}. Start Ollama
                    (or install it from ollama.com), pull a model, then refresh.
                  </p>
                </div>
                <button
                  className="ig-btn ig-btn-ghost"
                  type="button"
                  onClick={() => void load()}
                  disabled={!!busy}
                >
                  <RefreshCw size={12} /> Check
                </button>
              </div>
            )}
          </>
        )}
      </section>
    </div>
  );
}
