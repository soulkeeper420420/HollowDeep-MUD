'use client';

import { useEffect, useState } from 'react';
import { parseStudioDraft } from '../../lib/area-studio.mjs';
import type { Draft } from './AreaStudio';

type Step = 'draft' | 'previewed' | 'review' | 'approved' | 'published';
type Action = 'save' | 'preview' | 'submit' | 'approve' | 'publish' | 'reopen' | 'start';
type Workflow = {
  sequence: number;
  revision: number;
  step: Step;
  draft: Draft;
  checked: string[];
  changes: string[];
  history: {action: Action; actor: number; time: string; revision: number}[];
  release?: {revision: number; package: object};
};
const endpoint = '/admin/browser-tools.php?workflow=kista';
const labels: Record<Step, string> = {
  draft: 'Draft', previewed: 'Preview verified', review: 'Ready for review',
  approved: 'Approved', published: 'Published to staging',
};
const actions: Record<Action, string> = {
  save: 'Saved draft', preview: 'Verified preview', submit: 'Submitted',
  approve: 'Approved', publish: 'Published to staging', reopen: 'Returned to draft', start: 'Started new revision',
};

function matchesSaved(draft: Draft, saved: Draft) {
  try {
    return JSON.stringify(parseStudioDraft(JSON.stringify(draft))) === JSON.stringify(saved);
  } catch {
    return false;
  }
}

export default function AreaWorkflow({
  draft, editing, trace, onLoad, onDownload,
}: {
  draft: Draft;
  editing: boolean;
  trace: string[];
  onLoad: (draft: Draft) => void;
  onDownload: (value: object, name: string) => void;
}) {
  const [state, setState] = useState<{workflow: Workflow; csrf: string} | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const workflow = state?.workflow;
  const matches = workflow ? matchesSaved(draft, workflow.draft) : false;

  async function refresh(action?: Action) {
    if (action && !state) return;
    setBusy(true);
    setError('');
    setNotice('');
    try {
      const response = await fetch(endpoint, action && state ? {
        method: 'POST',
        headers: {'Content-Type': 'application/json', 'X-HD-CSRF': state.csrf},
        body: JSON.stringify({
          action, sequence: state.workflow.sequence,
          ...(action === 'save' ? {draft} : action === 'preview' ? {commands: trace} : {}),
        }),
      } : {cache: 'no-store'});
      if (!response.headers.get('Content-Type')?.includes('application/json'))
        throw new Error('Sign in to the admin panel to use the shared workflow.');
      const data = await response.json() as {workflow: Workflow; csrf: string; error?: string};
      if (!response.ok) throw new Error(data.error || 'The workflow request failed.');
      setState(data);
      if (action) setNotice(actions[action] + '.');
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'The workflow is unavailable.');
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => { void refresh(); }, []);

  return <section className="area-handoff area-workflow" aria-labelledby="area-workflow-title">
    <div>
      <h2 id="area-workflow-title">Kista Expedition workflow</h2>
      <p>{workflow
        ? `Revision ${workflow.revision} · ${labels[workflow.step]}`
        : 'Shared staff draft and staging release'}</p>
      <p>Publishing here creates a private release package. Live world changes use a separate deployment.</p>
    </div>
    <button disabled={busy} onClick={() => void refresh()}>Refresh workflow</button>
    {workflow && <div className="area-compare">
      <div className="area-tools">
        <button disabled={!editing || busy || matches} onClick={() => {
          onLoad(workflow.draft);
          setNotice('Shared draft loaded into the editor.');
        }}>Load shared draft</button>
        {(workflow.step === 'draft' || workflow.step === 'previewed') && <>
          <button disabled={!editing || busy || matches} onClick={() => void refresh('save')}>Save editor to shared draft</button>
          <button disabled={!matches || busy || !trace.length} onClick={() => void refresh('preview')}>Verify walkthrough</button>
        </>}
        {workflow.step === 'previewed' && <button disabled={!matches || busy} onClick={() => void refresh('submit')}>Submit for review</button>}
        {workflow.step === 'review' && <button className="area-primary" disabled={busy} onClick={() => void refresh('approve')}>Approve revision {workflow.revision}</button>}
        {workflow.step === 'approved' && <button className="area-primary" disabled={busy} onClick={() => void refresh('publish')}>Publish to staging</button>}
        {['previewed', 'review', 'approved'].includes(workflow.step) && <button disabled={busy} onClick={() => void refresh('reopen')}>Return to draft</button>}
        {workflow.step === 'published' && <button disabled={busy} onClick={() => void refresh('start')}>Start next revision</button>}
        {workflow.release && <button disabled={busy} onClick={() => {
          if (workflow.release) onDownload(workflow.release.package, `kista-expedition-r${workflow.release.revision}-staging.json`);
        }}>Download staged release</button>}
      </div>
      {(workflow.step === 'draft' || workflow.step === 'previewed') && <p>
        {matches ? 'Walk through every room with Playtest draft, then verify the walkthrough.' : 'Load the shared draft to preview it, or save editor changes before previewing.'}
      </p>}
      {!!workflow.checked.length && <p>Verified {workflow.checked.length} of {Object.keys(workflow.draft.rooms).length} rooms for this revision.</p>}
      {(workflow.step === 'review' || workflow.step === 'approved' || workflow.step === 'published') && <details open={workflow.step === 'review'}>
        <summary>Review revision {workflow.revision}</summary>
        {workflow.changes.length > 0 ? <ul className="area-review-issues">{workflow.changes.map(change => <li key={change}>{change}</li>)}</ul>
          : <p>This revision matches the comparison baseline.</p>}
        <ul className="area-review-issues">{Object.values(workflow.draft.rooms).map((room, index) => <li key={index}><strong>{room.name}</strong> · {room.description}</li>)}</ul>
      </details>}
      {!!workflow.history.length && <details>
        <summary>Workflow history</summary>
        <ul className="area-review-issues">{workflow.history.toReversed().map((event, i) => <li key={i}>
          {actions[event.action]} · revision {event.revision} · admin {event.actor} · <time dateTime={event.time}>{new Date(event.time).toLocaleString()}</time>
        </li>)}</ul>
      </details>}
    </div>}
    {(error || notice) && <p className={error ? 'area-error' : 'area-feedback'} role={error ? 'alert' : 'status'}>{error || notice}</p>}
  </section>;
}
