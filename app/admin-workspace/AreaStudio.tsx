'use client';

import { useEffect, useRef, useState } from 'react';
import { ArrowDown, ArrowLeft, ArrowRight, ArrowUp, Compass, Download, Flag, Layers, Map, Plus, RotateCcw, Upload } from 'lucide-react';
import {
  directions, edgeKey, linkedRooms, neighbor, newDraft, npcSlotLimit, parseStudioDraft, placeRoom, position,
  radius, reachableRooms, removeRoom, roomKey, roomLimit, roomsConnected, storageKey, terrains,
  toggleExit, withinMap, worldBuilderDraft,
} from '../../lib/area-studio.mjs';
import { ExplorerMap } from '../components/ExplorerMap';
import AreaWorkflow from './AreaWorkflow';
import { maxWalkCommands } from '../../lib/area-workflow.mjs';
import { compareRoomDrafts, kistaDraft, playtestCommand, playtestDoor, playtestMap, reviewIssues, staffReviewPackage, startPlaytest } from '../../lib/studio-playtest.mjs';
import './area-studio.css';

type Direction = keyof typeof directions;
type Npc = { name: string; id: number; count: number; respawn: number };
type Door = 'open' | 'closed';
type Room = { name: string; terrain: string; description: string; notes: string; npcs?: Npc[] };
export type Draft = { format: string; version: number; name: string; rooms: Record<string, Room>; edges: string[]; start: string; doors?: Record<string, Door> };
const labels = {north: 'North', east: 'East', south: 'South', west: 'West', up: 'Up', down: 'Down'};
const arrows = {north: ArrowUp, east: ArrowRight, south: ArrowDown, west: ArrowLeft, up: Layers, down: Layers};
const steps = Object.keys(directions) as Direction[];
const floorLabel = (floor: number) => floor === 0 ? 'Ground' : floor > 0 ? `Upper ${floor}` : `Below ${-floor}`;
const coords = Array.from({length: radius * 2 + 1}, (_, i) => i - radius);

function download(value: object, name: string) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(value, null, 2)], {type: 'application/json'}));
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = name;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export default function AreaStudio() {
  const [draft, setDraft] = useState<Draft>(() => newDraft());
  const [selected, setSelected] = useState('0,0,0');
  const [floor, setFloor] = useState(0);
  const [ready, setReady] = useState(false);
  const [saved, setSaved] = useState(true);
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');
  const [session, setSession] = useState<ReturnType<typeof startPlaytest> | null>(null);
  const [tested, setTested] = useState<{draft: Draft; visited: string[]} | null>(null);
  const [command, setCommand] = useState('');
  const [trace, setTrace] = useState<{draft: Draft; commands: string[]} | null>(null);
  const [showSample, setShowSample] = useState(false);
  const [baseline, setBaseline] = useState<Draft | null>(null);
  const [reviewMode, setReviewMode] = useState<'staff' | 'native'>('staff');
  const [history, setHistory] = useState<Draft[]>([]);
  const [firstId, setFirstId] = useState('8900');
  const [openExport, setOpenExport] = useState(false);
  const [showRooms, setShowRooms] = useState(false);
  const baselineImporter = useRef<HTMLInputElement>(null);
  const importer = useRef<HTMLInputElement>(null);
  const editGroup = useRef('');
  const canAutosave = useRef(true);
  const selectedRoom = draft.rooms[selected];
  const walk = session?.current ?? null;
  const activeKey = walk ?? selected;
  const activeRoom = draft.rooms[activeKey];
  const [x, y, z] = position(activeKey);
  const reached = reachableRooms(draft);
  const entries = Object.entries(draft.rooms);
  const exitCount = draft.edges.length;
  const issues: {key?: string; message: string}[] = reviewIssues(draft);
  const visited = tested?.draft === draft ? tested.visited : [];
  const reviewChanges = baseline ? compareRoomDrafts(baseline, draft) : [];
  const hasDoors = Object.keys(draft.doors ?? {}).length > 0;

  useEffect(() => {
    try {
      const savedDraft = localStorage.getItem(storageKey);
      if (savedDraft) {
        const restored: Draft = parseStudioDraft(savedDraft);
        setDraft(restored);
        setSelected(restored.start);
        setFloor(position(restored.start)[2]);
      }
    } catch {
      setError('The saved draft could not be opened. You can import a backup.');
      canAutosave.current = false;
      setSaved(false);
    } finally {
      setReady(true);
    }
  }, []);

  useEffect(() => {
    if (!ready || !canAutosave.current) return;
    try {
      localStorage.setItem(storageKey, JSON.stringify(draft));
      setSaved(true);
    } catch {
      setSaved(false);
    }
  }, [draft, ready]);

  function select(key: string) {
    editGroup.current = '';
    setSelected(key);
    setFloor(position(key)[2]);
  }

  function commit(next: Draft, group = '') {
    if (next === draft) return;
    canAutosave.current = true;
    if (!group || editGroup.current !== group) setHistory(items => [...items.slice(-39), draft]);
    editGroup.current = group;
    setDraft(next);
    setError('');
  }

  function undo() {
    const previous = history.at(-1);
    if (!previous) return;
    setDraft(previous);
    setHistory(items => items.slice(0, -1));
    select(previous.rooms[selected] ? selected : previous.start);
    setError('');
    setMessage('Previous draft restored.');
  }

  function add(key: string, connectFrom?: string) {
    const next: Draft = placeRoom(draft, key, connectFrom);
    if (next === draft) return;
    commit(next);
    select(key);
    setMessage(connectFrom ? 'Room and return exit added.' : 'Room added. Add an exit to connect it.');
  }

  function selectCell(key: string) {
    if (!ready || walk) return;
    if (draft.rooms[key]) { select(key); return; }
    const adjacent = steps.some(direction => neighbor(selected, direction) === key);
    add(key, adjacent ? selected : undefined);
  }

  function edit(field: 'name' | 'terrain' | 'description' | 'notes', value: string) {
    if (typeof value !== 'string' || !value.isWellFormed() || /[\u0000-\u0009\u000b-\u001f\u007f-\u009f]/u.test(value)) return;
    commit({ ...draft, rooms: { ...draft.rooms, [selected]: {...selectedRoom, [field]: value} } }, selected + field);
  }

  async function importDraft(file?: File) {
    if (!file) return;
    try {
      if (file.size > 1_000_000) throw new Error('The file is too large for an area draft.');
      const next: Draft = parseStudioDraft(await file.text());
      commit(next);
      select(next.start);
      setMessage('Draft imported. Use Undo to restore the previous area.');
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : 'Could not import the draft.');
    }
  }

  async function loadBaseline(file?: File) {
    if (!file) return;
    try {
      if (file.size > 1_000_000) throw new Error('The review file is too large.');
      const raw = await file.text();
      const candidate = JSON.parse(raw);
      setBaseline(parseStudioDraft(candidate?.format === 'hollowdeep-area-staff-review' ? JSON.stringify(candidate.draft) : raw));
      setError('');
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : 'Could not open the review baseline.');
    }
  }

  function addNpc(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const fields = new FormData(form);
    const npc = {name: String(fields.get('name')).trim(), id: Number(fields.get('id')),
      count: Number(fields.get('count')), respawn: Number(fields.get('respawn'))};
    const next = {...draft, rooms: {...draft.rooms, [selected]: {...selectedRoom, npcs: [...(selectedRoom.npcs ?? []), npc]}}};
    try {
      commit(parseStudioDraft(JSON.stringify(next)));
      form.reset();
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : 'Could not add the NPC.');
    }
  }

  function play(input: string) {
    if (!session || !input.trim()) return;
    const next = playtestCommand(draft, session, input);
    setTrace(previous => previous?.draft === draft &&
      previous.commands.length < maxWalkCommands && /^[ -~]{1,80}$/.test(input)
      ? {draft, commands: [...previous.commands, input]} : null);
    setSession(next);
    setFloor(position(next.current)[2]);
    setTested({draft, visited: [...new Set([...visited, ...next.visited])]});
    setCommand('');
  }

  function exportWorld() {
    try {
      if (reviewMode === 'staff') {
        download(staffReviewPackage(draft, visited, Number(firstId)), 'hollowdeep-area-staff-review.json');
        setError('');
        setMessage('Review package downloaded. Give it to staff for native validation and approval.');
        return;
      }
      download(worldBuilderDraft(draft, Number(firstId)), 'hollowdeep-world-builder-draft.json');
      setError('');
      setMessage('World Builder draft downloaded. Staff validate the room IDs against the live world.');
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : 'Could not export the area.');
    }
  }

  return <div className="area-studio">
    <header className="area-masthead">
      <a href="/admin/dashboard.php" className="area-brand"><Compass size={23}/>HollowDeep</a>
      <nav aria-label="Workshop navigation"><a href="/admin/dashboard.php">Admin dashboard</a><a href="/admin/browser-tools.php?view=code">Code workshop</a></nav>
    </header>
    <main className="area-page">
      <div className="area-intro">
        <div><h1>Area Studio</h1><p>Sketch rooms on the map, link floors, and walk your draft before handing it to a builder.</p></div>
        <button className={walk ? '' : 'area-primary'} disabled={!ready} onClick={() => {
          setCommand('');
          setSession(walk ? null : startPlaytest(draft));
          if (!walk) setTrace({draft, commands: []});
          if (!walk && tested?.draft !== draft) setTested({draft, visited: [draft.start]});
          setFloor(position(walk ? selected : draft.start)[2]);
        }}><Compass size={17}/>{walk ? 'Back to editing' : 'Playtest draft'}</button>
      </div>
      <div className="area-toolbar">
        <label>Area name<input disabled={!ready || !!walk} value={draft.name} maxLength={80} onChange={event => {
          const name = event.target.value;
          if (!/[\u0000-\u001f\u007f-\u009f]/u.test(name)) commit({...draft, name}, 'area-name');
        }}/></label>
        <span className="area-save" role="status">{!ready ? 'Opening draft…' : saved ? 'Saved in this browser' : 'Download a copy to keep your work'}</span>
        <div className="area-tools">
          <button disabled={!ready || !!walk} onClick={() => setShowSample(!showSample)} aria-expanded={showSample}>Kista example</button>
          <button disabled={!ready || !!walk || !history.length} onClick={undo}><RotateCcw size={15}/>Undo</button>
          <button disabled={!ready || !!walk} onClick={() => importer.current?.click()}><Upload size={15}/>Import</button>
          <input ref={importer} type="file" accept=".json,application/json" hidden onChange={event => {
            const file = event.target.files?.[0];
            event.target.value = '';
            void importDraft(file);
          }}/>
          <button disabled={!ready} onClick={() => download(draft, 'hollowdeep-area-studio.json')}><Download size={15}/>Download draft</button>
        </div>
      </div>

      {showSample && !walk && <div className="area-handoff area-sample">
        <div><h2>Try Kista Stables</h2><p>The example opens in this editor. Use Undo to return to your current draft.</p></div>
        <button onClick={() => {
          const next = kistaDraft();
          commit(next);
          select(next.start);
          setShowSample(false);
        }}>Load Kista draft</button>
        <button onClick={() => setShowSample(false)}>Cancel</button>
      </div>}

      <div className="area-workspace">
        {session ? <section className="area-playtest-map" aria-label="Playtest discoveries"><ExplorerMap map={playtestMap(draft, session)} preview/></section>
        : <section className="area-board" aria-label="Area map">
          <div className="area-map-header">
            <div><h2><Map size={18}/> Floor map</h2><span>{entries.length} {entries.length === 1 ? 'room' : 'rooms'} · {exitCount} {exitCount === 1 ? 'link' : 'links'}</span></div>
            <div className="area-floors" aria-label="Choose floor">{[-2,-1,0,1,2].map(level =>
              <button key={level} disabled={!!walk} onClick={() => setFloor(level)} aria-label={floorLabel(level)} aria-pressed={floor === level}>{level > 0 ? '+' + level : level}</button>
            )}</div>
          </div>
          <div className="area-map-meta"><span>{floorLabel(floor)} floor</span><span>{walk ? 'Walking preview' : 'Click a square to add a room'}</span></div>
          <div className="area-grid-scroll">
            <div className="area-grid">{coords.flatMap(row => coords.map(column => {
              const key = roomKey(column, row, floor);
              const room = draft.rooms[key];
              const current = activeKey === key;
              const links = room ? linkedRooms(draft, key) : [];
              return <button type="button" className={`area-cell ${room ? 'area-occupied' : ''} ${current ? 'area-active' : ''}`}
                key={key} style={room ? {'--terrain': `var(--terrain-${room.terrain.toLowerCase()})`} as React.CSSProperties : undefined}
                onClick={() => selectCell(key)} disabled={!ready || !!walk || (!room && entries.length >= roomLimit)}
                aria-label={room ? `${room.name || 'Unnamed room'} (${column}, ${row})` : `Add room at ${column}, ${row}`}
                aria-pressed={room ? current : undefined}>
                {links.filter(({direction}) => direction !== 'up' && direction !== 'down').map(({direction}) =>
                  <span key={direction} className={`area-edge area-edge-${direction}`} aria-hidden="true"/>)}
                {room ? <><small>{key === draft.start ? 'START' : room.terrain}</small><span>{room.name || 'Unnamed room'}</span>
                  {links.some(({direction}) => direction === 'up' || direction === 'down') && <Layers size={12} aria-label="Has stairs"/>}</>
                  : <Plus size={14} aria-hidden="true"/>}
              </button>;
            }))}</div>
          </div>
          <div className="area-map-footer">
            <span><Compass size={15}/> North at top</span>
            <button onClick={() => setShowRooms(!showRooms)} aria-expanded={showRooms}>{showRooms ? 'Hide room list' : 'Show room list'}</button>
          </div>
          {showRooms && <div className="area-room-list" aria-label="Rooms on all floors">{entries.map(([key, room]) => <button key={key} disabled={!!walk} onClick={() => select(key)}>{room.name || 'Unnamed room'} <small>{floorLabel(position(key)[2])}{reached.has(key) ? '' : ' · Unreachable'}</small></button>)}</div>}
        </section>}

        <aside className="area-inspector" aria-label={walk ? 'Walk the draft' : 'Room editor'}>
          <div className="area-room-heading"><div><small>{walk ? 'Walking preview' : 'Selected room'}</small><h2>{activeRoom.name || 'Unnamed room'}</h2></div><span>{x}, {y}<br/>{floorLabel(z)}</span></div>
          {session ? <>
            <p className="area-description">{activeRoom.description || 'This room has no description yet.'}</p>
            {activeRoom.npcs?.length ? <p>You see {activeRoom.npcs.map(npc => npc.count > 1 ? `${npc.name} ×${npc.count}` : npc.name).join(', ')}.</p> : null}
            <div className="area-exits">{linkedRooms(draft, session.current).map(({direction, target}) => {
              const Icon = arrows[direction as Direction];
              const door = playtestDoor(draft, session, target);
              return <button key={target} onClick={() => play(direction)}>
                <Icon size={15}/>{labels[direction as Direction]} {door === 'closed' && <small>Closed door</small>}
              </button>;
            })}</div>
            {!linkedRooms(draft, session.current).length && <p>No exits from this room.</p>}
            <form className="area-command" onSubmit={event => { event.preventDefault(); play(command); }}>
              <label>Playtest command<input value={command} onChange={event => setCommand(event.target.value)} maxLength={80} placeholder="look, north, open east"/></label>
              <button type="submit" disabled={!command.trim()}>Send</button>
            </form>
            <p aria-live="polite">{session.message}</p>
            <p className="area-muted">Browser preview. Walk the draft and check doors and the Explorer map.</p>
          </> : <>
            <div className="area-fields">
              <label>Room name<input disabled={!ready} maxLength={79} value={selectedRoom.name} onChange={event => edit('name', event.target.value)}/></label>
              <label>Terrain marker<select disabled={!ready} value={selectedRoom.terrain} onChange={event => edit('terrain', event.target.value)}>{terrains.map(terrain => <option key={terrain}>{terrain}</option>)}</select></label>
              <label>Player description<textarea disabled={!ready} maxLength={1800} value={selectedRoom.description} onChange={event => edit('description', event.target.value)} placeholder="What does a player see here?"/></label>
              <label>Builder notes<textarea disabled={!ready} maxLength={1200} value={selectedRoom.notes} onChange={event => edit('notes', event.target.value)} placeholder="Encounters, objects, or quest ideas"/></label>
            </div>
            <details className="area-placement">
              <summary>NPC placements ({selectedRoom.npcs?.reduce((total, npc) => total + npc.count, 0) ?? 0}/{npcSlotLimit})</summary>
              <ul>{selectedRoom.npcs?.map((npc, index) => <li key={npc.id}>
                <span>{npc.name} · ID {npc.id} · ×{npc.count} · {npc.respawn}s</span>
                <button type="button" aria-label={`Remove ${npc.name}`} onClick={() => {
                  const next = (selectedRoom.npcs ?? []).filter((_, i) => i !== index);
                  commit({...draft, rooms: {...draft.rooms, [selected]: {...selectedRoom, npcs: next}}});
                }}>Remove</button>
              </li>)}</ul>
              <form className="area-npc-form" onSubmit={addNpc} key={selected}>
                <label>Preview name<input name="name" maxLength={79} required/></label>
                <label>Native template ID<input name="id" type="number" min="1" max="999" required/></label>
                <label>Count<input name="count" type="number" min="1" max={npcSlotLimit} defaultValue="1" required/></label>
                <label>Respawn seconds<input name="respawn" type="number" min="1" max="86400" defaultValue="60" required/></label>
                <button disabled={!ready}>Add NPC</button>
              </form>
              <p className="area-muted">Use an ID from the staff World Builder catalog.</p>
            </details>
            <h3>Exits</h3>
            <div className="area-exits">{steps.map(direction => {
              const target = neighbor(selected, direction);
              const linked = roomsConnected(draft, selected, target);
              const exists = !!draft.rooms[target];
              const Icon = arrows[direction];
              return <button key={direction} disabled={!ready || !withinMap(position(target)) || (!exists && entries.length >= roomLimit)}
                aria-label={`${labels[direction]}: ${linked ? 'unlink' : exists ? 'link room' : 'add room'}`}
                onClick={() => exists ? commit(toggleExit(draft, selected, target)) : add(target, selected)}>
                <Icon size={15}/>{labels[direction]}<small>{linked ? 'Unlink' : exists ? 'Link' : 'Add room'}</small>
              </button>;
            })}</div>
            {linkedRooms(draft, selected).length > 0 && <details className="area-placement">
              <summary>Doors</summary>
              <div className="area-fields">{linkedRooms(draft, selected).map(({direction, target}) => {
                const link = edgeKey(selected, target);
                return <label key={link}>{labels[direction as Direction]} door
                  <select value={draft.doors?.[link] ?? ''} onChange={event => {
                    const doors = {...draft.doors};
                    const value = event.target.value;
                    if (value === 'open' || value === 'closed') doors[link] = value;
                    else delete doors[link];
                    commit({...draft, doors});
                  }}><option value="">Open passage</option><option value="open">Door starts open</option><option value="closed">Door starts closed</option></select>
                </label>;
              })}</div>
            </details>}
            <div className="area-room-actions">
              <button disabled={!ready || draft.start === selected} onClick={() => commit({...draft, start: selected})}><Flag size={15}/>Set start</button>
              <button disabled={!ready || draft.start === selected} onClick={() => {
                commit(removeRoom(draft, selected));
                select(draft.start);
                setMessage('Room and its exits removed. Undo to restore them.');
              }}>Remove room</button>
            </div>
          </>}
        </aside>
      </div>

      <AreaWorkflow draft={draft} editing={ready && !walk}
        trace={trace?.draft === draft ? trace.commands : []}
        onLoad={next => {commit(next); select(next.start);}}
        onDownload={download}/>

      <section className="area-handoff" aria-label="Review and export">
        <div><h2>Review & export</h2><p>{visited.length} of {entries.length} rooms visited in the current draft.{issues.length === 0 ? ' Area checks passed.' : ''}</p></div>
        <button disabled={!ready} onClick={() => setOpenExport(!openExport)} aria-expanded={openExport}><Download size={16}/>Review downloads</button>
        {issues.length > 0 && <ul className="area-review-issues" aria-label="Area checks">{issues.map(({key, message: issue}) => <li key={issue}>
          {key && !walk ? <button onClick={() => select(key)}>{issue}</button> : issue}
        </li>)}</ul>}
        {openExport && <div className="area-export-fields">
          <label>Download type<select value={reviewMode} onChange={event => setReviewMode(event.target.value === 'native' ? 'native' : 'staff')}>
            <option value="staff">Staff review package</option><option value="native">World Builder JSON</option>
          </select></label>
          <label>First room ID<input type="number" value={firstId} onChange={event => setFirstId(event.target.value)}/></label>
          <button className="area-primary" onClick={exportWorld}>Download</button>
          <p>Use an ID range assigned by staff. {reviewMode === 'staff' && 'The package includes the draft, playtest coverage, and a native room plan for staff validation.'}</p>
          {hasDoors && <p>Staff must configure and verify draft doors in the native game. Door instructions travel with the staff review package.</p>}
        </div>}
        {openExport && <div className="area-export-fields area-compare">
          <button onClick={() => baselineImporter.current?.click()}>Compare with earlier draft</button>
          {baseline && <button onClick={() => setBaseline(null)}>Clear comparison</button>}
          <input ref={baselineImporter} type="file" accept=".json,application/json" hidden onChange={event => {
            const file = event.target.files?.[0];
            event.target.value = '';
            void loadBaseline(file);
          }}/>
          {baseline && <p>Compared with {baseline.name}. {reviewChanges.length === 0 && 'No draft changes.'}</p>}
          {reviewChanges.length > 0 && <ul className="area-review-issues">{reviewChanges.map((change, index) => <li key={index}>{change}</li>)}</ul>}
        </div>}
        {(error || message) && <p className={error ? 'area-error' : 'area-feedback'} role={error ? 'alert' : 'status'}>{error || message}</p>}
      </section>
    </main>
  </div>;
}
