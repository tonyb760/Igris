import { useState } from 'react';
import { authHeaders } from '../lib/api';

type Fact = { id: string; fact: string; days: number; expires: number };

export function ProjectFacts({ insert }: { insert: (fact: string) => void }) {
  const [project, setProject] = useState('');
  const [rows, setRows] = useState<Fact[]>([]);
  const [fact, setFact] = useState('');
  const [ident, setIdent] = useState('');
  const [days, setDays] = useState(30);
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState('');
  const reset = () => { setIdent(''); setFact(''); setDays(30); };
  async function request(action: 'list' | 'save' | 'forget', id = '') {
    setBusy(true);
    setStatus('');
    try {
      const response = await fetch('/v1/igris/project-facts', {
        method: 'POST', headers: authHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify({ project, action, ident: id, days, fact: action === 'save' ? fact : '' }),
        cache: 'no-store',
      });
      const result = await response.json();
      if (!response.ok) throw new Error(typeof result.detail === 'string' ? result.detail : 'Check the project and fact.');
      setRows(result);
      if (action !== 'list') reset();
      setStatus(action === 'forget' ? 'Fact removed.' : action === 'save' ? 'Saved on this PC.' : result.length + ' saved facts.');
    } catch (error) {
      setRows([]);
      setStatus(error instanceof Error ? error.message : 'Project unavailable.');
    } finally { setBusy(false); }
  }
  return <details>
    <summary>Local project facts</summary>
    <fieldset disabled={busy}>
      <small>Separate from Second Brain documents. Save only non-sensitive facts. Inserting adds text to your draft. Sending shares it with the configured provider and chat history.</small>
      <label>Project name<input maxLength={64} value={project} onChange={e => {
        setProject(e.target.value); setRows([]); setStatus(''); reset();
      }} /></label>
      <button type="button" className="jv-reset" disabled={!project.trim()} onClick={() => request('list')}>Review facts</button>
      <label>{ident ? 'Edit fact' : 'New fact'}<input maxLength={300} value={fact} onChange={e => setFact(e.target.value)} /></label>
      <label>Keep from save date<select value={days} onChange={e => setDays(Number(e.target.value))}>
        {[7, 30, 90, 0].map(n => <option key={n} value={n}>{n ? n + ' days' : 'Until forgotten'}</option>)}
      </select></label>
      <button type="button" className="jv-reset" disabled={!project.trim() || !fact.trim()} onClick={() => request('save', ident)}>{ident ? 'Save edit' : 'Save fact'}</button>
      {ident && <button type="button" onClick={reset}>Cancel edit</button>}
      <span role="status">{status}</span>
      {rows.map(row => <div key={row.id} style={{ overflowWrap: 'anywhere' }}>
        <p>{row.fact}</p>
        <small>{row.expires ? 'Expires ' + new Date(row.expires * 1000).toLocaleDateString() : 'Until forgotten'}</small>
        <div>
          <button type="button" className="jv-reset" onClick={() => {
            if (row.expires && Date.now() >= row.expires * 1000) return void request('list');
            insert(row.fact);
          }}>Insert in draft</button>
          <button type="button" className="jv-reset" onClick={() => { setFact(row.fact); setIdent(row.id); setDays(row.days); }}>Edit</button>
          <button type="button" className="jv-reset" onClick={() => {
            if (window.confirm('Forget this project fact on this PC?')) void request('forget', row.id);
          }}>Forget</button>
        </div>
      </div>)}
    </fieldset>
  </details>;
}
