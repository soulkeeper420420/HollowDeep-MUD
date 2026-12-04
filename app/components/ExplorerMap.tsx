'use client';

import { useState } from 'react';
import { ArrowDown, ArrowUp, Compass, LocateFixed, Map as MapIcon } from 'lucide-react';
import { isVertical, nearbyRooms } from '../../lib/exploration-map.mjs';
import './ExplorerMap.css';

export type Exploration = {
  character: string;
  current: number | null;
  rooms: { name: string; signature: string }[];
  links: { from: number; to: number; direction: string }[];
  exits: string[];
};

export function ExplorerMap({ map, preview = false }: { map: Exploration | null; preview?: boolean }) {
  const [focus, setFocus] = useState<{ id: number; at: number | null } | null>(null);
  const selected = focus && focus.at === map?.current && map.rooms[focus.id] ? focus.id
    : map?.current ?? (map?.rooms.length ? map.rooms.length - 1 : null);
  const plotted = map && selected !== null ? nearbyRooms(map, selected) : [];
  const room = selected === null ? null : map?.rooms[selected];
  const routes = map && selected !== null ? map.links.filter(link => link.from === selected) : [];
  function choose(id: number) { setFocus({ id, at: map?.current ?? null }); }

  return <details id="explorer-map" className="explorer-map" open>
    <summary><MapIcon size={18}/><strong>Explorer map</strong><span>{map?.rooms.length ?? 0} discovered</span></summary>
    {!room || !map ? <p className="explorer-empty">{map ? 'Use look in a visible room, then explore to reveal your map.' : 'Sign in and enter the realm to map your journey.'}</p> :
    <div className="explorer-layout">
      <div>
        <div className="explorer-orientation"><span><Compass size={14}/> North</span><button type="button" disabled={map.current === null || selected === map.current} onClick={() => setFocus(null)}><LocateFixed size={14}/>Center on me</button></div>
        <div className="explorer-grid" aria-label="Discovered rooms around the map focus">
          {Array.from({length: 49}, (_, index) => {
            const x = index % 7 - 3, y = Math.floor(index / 7) - 3;
            const tile = plotted.find(entry => entry.x === x && entry.y === y);
            if (!tile) return <span key={index} className="explorer-unknown" aria-hidden="true"/>;
            const name = map.rooms[tile.room].name;
            const here = tile.room === map.current;
            return <button type="button" className={here ? 'explorer-here' : ''} key={index}
              title={name} aria-label={name + (here ? ', your location' : '')}
              aria-pressed={tile.room === selected} onClick={() => choose(tile.room)}>
              <span>{here ? 'YOU' : name}</span>
            </button>;
          })}
        </div>
      </div>
      <div className="explorer-inspector">
        <span>{selected === map.current ? 'Current room' : map.current === null ? 'Previously discovered' : 'Map focus'}</span>
        <h3>{room.name}</h3>
        {selected === map.current && map.exits.length > 0 && <p>Visible exits: {map.exits.join(', ')}</p>}
        {routes.length > 0 && <ul aria-label="Routes you have traveled">{routes.map(({ to, direction }) =>
          <li key={direction}><button type="button" onClick={() => choose(to)}>
            {isVertical(direction) && (direction === 'up' ? <ArrowUp size={14}/> : <ArrowDown size={14}/>)}
            <span>{direction}</span><strong>{map.rooms[to].name}</strong>
          </button></li>
        )}</ul>}
        <p className="explorer-scope">{map.current === null ? 'Use look to update your position.' : preview ? 'Discoveries from this playtest.' : 'Exploration saved for this character in this browser.'}</p>
      </div>
    </div>}
  </details>;
}
