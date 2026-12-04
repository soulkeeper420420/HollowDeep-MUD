'use client';

import { useEffect, useRef, useState } from 'react';
import { ArrowDown, ArrowLeft, ArrowRight, ArrowUp, Compass, Download, Flag, Layers, Map, Plus, RotateCcw, Upload } from 'lucide-react';
import { browserPath } from '../../lib/browser-path.mjs';
import {
  directions, floorLimit, linkedRooms, neighbor, newDraft, parseStudioDraft, placeRoom, position,
  radius, reachableRooms, removeRoom, roomKey, roomLimit, roomsConnected, storageKey, terrains,
  toggleExit, withinMap, worldBuilderDraft,
} from '../../lib/area-studio.mjs';
import './area-studio.css';

type Direction = keyof typeof directions;
type Room = { name: string; terrain: string; description: string; notes: string };
type Draft = { format: string; version: number; name: string; rooms: Record<string, Room>; edges: string[]; start: string };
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
  const [walk, setWalk] = useState<string | null>(null);
  const [history, setHistory] = useState<Draft[]>([]);
  const [firstId, setFirstId] = useState('8900');
  const [openExport, setOpenExport] = useState(false);
  const [showRooms, setShowRooms] = useState(false);
  const importer = useRef<HTMLInputElement>(null);
  const editGroup = useRef('');
  const canAutosave = useRef(true);
  const selectedRoom = draft.rooms[selected];
  const activeKey = walk ?? selected;
  const activeRoom = draft.rooms[activeKey];
  const [x, y, z] = position(activeKey);
  const reached = reachableRooms(draft);
  const entries = Object.entries(draft.rooms);
  const unreachable = entries.filter(([key]) => !reached.has(key));
  const exitCount = draft.edges.length;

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

  function edit(field: keyof Room, value: string) {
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

  function exportWorld() {
    try {
      download(worldBuilderDraft(draft, Number(firstId)), 'hollowdeep-world-builder-draft.json');
      setError('');
      setMessage('World Builder draft downloaded. Staff validate the room IDs against the live world.');
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : 'Could not export the area.');
    }
  }

  return <div className="area-studio">
    <header className="area-masthead">
      <a href={browserPath('/')} className="area-brand"><Compass size={23}/>HollowDeep</a>
      <nav aria-label="Workshop navigation"><a href={browserPath('/')}>Play</a><a href={browserPath('/workshop?view=code')}>Code workshop</a></nav>
    </header>
    <main className="area-page">
      <div className="area-intro">
        <div><h1>Area Studio</h1><p>Sketch rooms on the map, link floors, and walk your draft before handing it to a builder.</p></div>
        <button className={walk ? '' : 'area-primary'} disabled={!ready} onClick={() => {
          setWalk(walk ? null : draft.start);
          setFloor(position(walk ? selected : draft.start)[2]);
        }}><Compass size={17}/>{walk ? 'Back to editing' : 'Walk the draft'}</button>
      </div>
      <div className="area-toolbar">
        <label>Area name<input disabled={!ready || !!walk} value={draft.name} maxLength={80} onChange={event => {
          const name = event.target.value;
          if (!/[\u0000-\u001f\u007f-\u009f]/u.test(name)) commit({...draft, name}, 'area-name');
        }}/></label>
        <span className="area-save" role="status">{!ready ? 'Opening draft…' : saved ? 'Saved in this browser' : 'Download a copy to keep your work'}</span>
        <div className="area-tools">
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

      <div className="area-workspace">
        <section className="area-board" aria-label="Area map">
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
        </section>

        <aside className="area-inspector" aria-label={walk ? 'Walk the draft' : 'Room editor'}>
          <div className="area-room-heading"><div><small>{walk ? 'Walking preview' : 'Selected room'}</small><h2>{activeRoom.name || 'Unnamed room'}</h2></div><span>{x}, {y}<br/>{floorLabel(z)}</span></div>
          {walk ? <>
            <p className="area-description">{activeRoom.description || 'This room has no description yet.'}</p>
            <div className="area-exits">{linkedRooms(draft, walk).map(({direction, target}) => {
              const Icon = arrows[direction as Direction];
              return <button key={target} onClick={() => { setWalk(target); setFloor(position(target)[2]); }}>
                <Icon size={15}/>{labels[direction as Direction]} <small>{draft.rooms[target].name}</small>
              </button>;
            })}</div>
            {!linkedRooms(draft, walk).length && <p>No exits from this room.</p>}
            <button onClick={() => { setWalk(draft.start); setFloor(position(draft.start)[2]); }}>Return to entrance</button>
          </> : <>
            <div className="area-fields">
              <label>Room name<input disabled={!ready} maxLength={79} value={selectedRoom.name} onChange={event => edit('name', event.target.value)}/></label>
              <label>Terrain marker<select disabled={!ready} value={selectedRoom.terrain} onChange={event => edit('terrain', event.target.value)}>{terrains.map(terrain => <option key={terrain}>{terrain}</option>)}</select></label>
              <label>Player description<textarea disabled={!ready} maxLength={1800} value={selectedRoom.description} onChange={event => edit('description', event.target.value)} placeholder="What does a player see here?"/></label>
              <label>Builder notes<textarea disabled={!ready} maxLength={1200} value={selectedRoom.notes} onChange={event => edit('notes', event.target.value)} placeholder="Encounters, objects, or quest ideas"/></label>
            </div>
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

      <section className="area-handoff" aria-label="Review and export">
        <div><h2>Review & export</h2><p>{unreachable.length ? `${unreachable.length} ${unreachable.length === 1 ? 'room is' : 'rooms are'} unreachable from the start.` : 'Every room is reachable from the start.'}</p></div>
        <button disabled={!ready} onClick={() => setOpenExport(!openExport)} aria-expanded={openExport}><Download size={16}/>World Builder export</button>
        {unreachable.length > 0 && <div className="area-problems">{unreachable.map(([key, room]) => <button key={key} disabled={!!walk} onClick={() => select(key)}>{room.name || 'Unnamed room'}</button>)}</div>}
        {openExport && <div className="area-export-fields"><label>First room ID<input type="number" value={firstId} onChange={event => setFirstId(event.target.value)}/></label>
          <button className="area-primary" onClick={exportWorld}>Download World Builder JSON</button>
          <p>Use an ID range assigned by staff. Room names, descriptions, and exits transfer to World Builder. Terrain markers and notes stay in the Studio draft.</p>
        </div>}
        {(error || message) && <p className={error ? 'area-error' : 'area-feedback'} role={error ? 'alert' : 'status'}>{error || message}</p>}
      </section>
    </main>
  </div>;
}
