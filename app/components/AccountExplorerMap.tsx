'use client';

import { useMemo, useState } from 'react';
import { Compass, Map as MapIcon, LocateFixed, Route, Search } from 'lucide-react';
import { nearbyRooms } from '../../lib/exploration-map.mjs';
import { knownRoute } from '../../deploy/account-map/account-map-client.mjs';
import './ExplorerMap.css';

export type AccountExploration = {
  character: string;
  revision: number;
  source: 'account';
  current: number | null;
  rooms: { name: string; signature: string }[];
  links: { from: number; to: number; direction: string }[];
  exits: string[];
};

// Mount only with the currently authenticated native account's verified,
// completed export. The parent must unmount on disconnect or account change.
export function AccountExplorerMap({ map }: { map: AccountExploration }) {
  const [focus, setFocus] = useState<number | null>(null);
  const [query, setQuery] = useState('');
  const selected = focus !== null && map.rooms[focus] ? focus : map.current ?? (map.rooms.length ? 0 : null);
  const tiles = useMemo(() => selected === null ? [] : nearbyRooms(map, selected), [map, selected]);
  const results = useMemo(() => map.rooms.map((room, index) => ({...room, index}))
    .filter(room => room.name.toLowerCase().includes(query.trim().toLowerCase())).slice(0, 50), [map.rooms, query]);
  const path = useMemo(() => map.current === null || selected === null ? null : knownRoute(map, map.current, selected), [map, selected]);
  const outgoing = selected === null ? [] : map.links.filter(link => link.from === selected);
  return <details className="explorer-map" open>
    <summary><MapIcon size={18}/><strong>Your account map</strong><span>{map.rooms.length} discovered</span></summary>
    {!map.rooms.length ? <p className="explorer-empty">Explore visible rooms in any MUD client to begin your map.</p> :
      <div className="explorer-layout">
        <div>
          <div className="explorer-orientation"><span><Compass size={14}/> North</span>
            <button type="button" disabled={map.current === null} onClick={() => setFocus(null)}><LocateFixed size={14}/> Center on me</button></div>
          <div className="explorer-grid" aria-label="Your discovered rooms">
            {Array.from({length:49},(_,i)=>{
              const tile=tiles.find(t=>t.x===i%7-3&&t.y===Math.floor(i/7)-3);
              if(!tile)return <span key={i} className="explorer-unknown" aria-hidden="true"/>;
              const here=tile.room===map.current;
              return <button type="button" key={i} className={here?'explorer-here':''} title={map.rooms[tile.room].name}
                aria-pressed={tile.room===selected} aria-label={map.rooms[tile.room].name+(here?', your location':'')}
                onClick={()=>setFocus(tile.room)}>{here?'YOU':map.rooms[tile.room].name}</button>;
            })}
          </div>
          <label><Search size={14}/> Find discovered rooms
            <input type="search" value={query} onChange={event=>setQuery(event.target.value)} placeholder="Room name" maxLength={80}/>
          </label>
          <ul aria-label="Discovered room search results">{results.map(room=>
            <li key={room.signature}><button type="button" aria-pressed={selected===room.index} onClick={()=>setFocus(room.index)}>{room.name}</button></li>
          )}</ul>
          {results.length===0&&<p>No discovered rooms match.</p>}
          {results.length===50&&<p>Refine your search to see more rooms.</p>}
        </div>
        <div className="explorer-inspector">
          <span>{selected===map.current?'Current room':'Discovered room'}</span>
          {selected!==null&&<h3>{map.rooms[selected].name}</h3>}
          {outgoing.length>0&&<ul aria-label="Traversed exits">{outgoing.map(link=>
            <li key={link.direction+'-'+link.to}><button type="button" onClick={()=>setFocus(link.to)}>
              <span>{link.direction}</span><strong>{map.rooms[link.to].name}</strong></button></li>
          )}</ul>}
          <h4><Route size={14}/> Known route from your location</h4>
          {map.current===null?<p>View a visible room to update your position.</p>:path===null?<p>No confirmed route discovered yet.</p>:path.length===0?<p>You are here.</p>:
            <ol>{path.map((step:{to:number;direction:string},i:number)=><li key={i}>{step.direction} — {map.rooms[step.to].name}</li>)}</ol>}
          <p className="explorer-scope">Your discoveries are saved with your MUD character. Unknown rooms and untraveled routes stay hidden.</p>
        </div>
      </div>}
  </details>;
}
