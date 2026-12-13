import { hunterCommands } from '../../lib/hunter-commands.mjs';
import { browserPath } from '../../lib/browser-path.mjs';
import { HOME_RELEASE_STATUS, PROGRESSION_RELEASE_STATUS, REMORT_RELEASE_STATUS } from '../../lib/client-utils.mjs';
import { ArrowLeft, ArrowRight, BookOpen, Flame, Sword, Users } from 'lucide-react';
import './guides.css';

const repo = 'https://github.com/soulkeeper420420/HollowDeep-MUD';
const guides = [
  { title: 'Your first adventure', file: 'PLAYER_GUIDE.md', icon: Sword, text: 'Learn your class, find its trainer, build your spellbook, and explore the Chronicles.' },
  { title: 'Hunter’s Guild', file: 'HUNTERS_GUILD.md', icon: Sword, text: 'Find a regional hunt, collect seals and track weekly trophies on your way to Master of the Nine.' },
  { title: 'Your next life', file: 'REMORT_RELEASE.md', icon: BookOpen, text: 'Review the level-60 remort requirements, choose another class, and see what you retain.' },
  { title: 'A home of your own', file: 'HOME_OWNERSHIP_RELEASE.md', icon: BookOpen, text: 'Find a home in Kista, keep belongings in private storage, and choose named guests. Review the rules before buying.' },
  { title: 'Parties and player clans', file: 'PLAYER_GUIDE.md#party-bonuses-and-player-clans', icon: Users, text: 'Earn double party XP, buy a Clan Deed for 100,000 gold, and compete for monthly rank perks.' },
  { title: 'The Atlas comparison', file: 'ATLAS_COMPARISON.md', icon: Users, text: 'See how Hollowdeep compares with The Secret of Atlas, and which features remain on the roadmap.' },
];
const commands = [
  ...hunterCommands.map(({ command, description }) => [command, description]),
  ['bounty', 'Find daily boards and the weekly hunt.'],
  ['bounty active', 'Check your current target and progress.'],
  ['bounty rank', 'Compare global reputation and regional standing.'],
  ['bounty merchant', 'See the six rewards and their redemption keys.'],
  ['hclan rankings', 'Check this month’s clan standings.'],
  ['hclan hall upgrades', 'Review guild hall amenities and vault requirements.'],
  ['look', 'Read the room and its exits.'], ['score', 'Check your original character statistics.'],
  ['id <item>', 'See item type, wear slot, stats, value and flags. Type inv for inventory or eq for equipment.'],
  ['report', 'Check HP, MP, armor class, and XP to the next level.'],
  ['hprofile status', 'A compact view of health, magic, experience, gold, and Chronicle progress.'],
  ['hclass progress', 'Read current XP, training fee, readiness, and level-cap requirements.'],
  ['hclass trainer', 'Check listed public class training halls and their entry limits.'],
  ['hprogress', 'Read your current life and verified completed lives.'],
  ['remort status', 'Check next-life requirements without resetting your character.'],
  ['hhome status', 'Review your saved home, storage use and named guest count.'],
  ['hhome storage', 'Inspect your own stored belongings and numbered slots.'],
  ['hhome guests', 'Review the named characters invited to visit your home.'],
  ['spells', 'See your learned spells and available mana.'],
  ['spells scrolls', 'Inspect carried scrolls without learning or consuming them.'],
  ['skills', 'Review native abilities allowed by your class and level.'],
  ['hquest next', 'Find the next step in your Chronicles.'],
  ['hstance guarded', 'Trade physical accuracy for defense.'], ['hcommands mobile', 'Short commands for a small screen.'],
  ['hstaff whoami', 'Check your game staff role.'],
  ['hparty', 'See your party leader and XP bonuses.'], ['hclan rankings', 'See this month’s standings and top-three bonuses.'],
];

export default function Guides() {
  return <div className="guides-shell">
    <header className="guides-header"><a className="brand" href={browserPath('/')}><div className="brand-mark"><Flame size={26} strokeWidth={1.25}/></div><div>HOLLOWDEEP<small>THE FIELD GUIDES</small></div></a><a href={browserPath('/')}><ArrowLeft size={16}/>Return to the dungeon</a></header>
    <main className="guides-main">
      <div className="guides-intro"><span>KNOW THE REALM. MAKE IT YOUR OWN.</span><h1>A companion for<br/>every calling.</h1><p>Practical help for adventurers, from your first room to your next party.</p></div>
      <section className="guides-connect" aria-label="Connection details"><div><span>DIRECT MUD CONNECTION</span><strong>172.233.176.81 <i>:</i> 4040</strong><p>Choose Telnet in your mobile MUD app, Mudlet, or MUSHclient. Log in with your Mordor character.</p></div><a href={browserPath('/')}>Open browser client<ArrowRight size={16}/></a></section>
      <p className="guides-release"><BookOpen size={17}/><span>Use your HollowDeep character to sign in and play in the browser or a native MUD client.</span></p>
      {PROGRESSION_RELEASE_STATUS === 'candidate' && <p className="guides-release" role="note"><BookOpen size={17}/><span>Progression release candidate: the trainer and scroll guidance below has not yet been verified on the live realm.</span></p>}
      {REMORT_RELEASE_STATUS === 'candidate' && <p className="guides-release" role="note"><BookOpen size={17}/><span>Remort release candidate: the next-life commands below are awaiting live deployment verification.</span></p>}
      {HOME_RELEASE_STATUS === 'candidate' && <p className="guides-release" role="note"><BookOpen size={17}/><span>Homes release candidate: purchases, private storage and named guest permissions are awaiting verification on the live realm.</span></p>}
      <p className="guides-release"><span>Choose ANSI or ASCII in the Adventure log. The browser remembers your choice. If ANSI looks plain, type <code>set ansi</code> after signing in.</span></p>
      <div className="guides-grid">{guides.map(({ title, file, icon: Icon, text }, index) => <a className="guides-card" key={file} href={`${repo}/blob/main/docs/${file}`}><div><Icon size={24} strokeWidth={1.3}/><span>0{index + 1}</span></div><h2>{title}</h2><p>{text}</p><strong>Read the guide<ArrowRight size={15}/></strong></a>)}</div>
      <section className="guides-commands"><div><span>WORDS THAT OPEN DOORS</span><h2>Keep these close.</h2><p>Select a command to prepare it in the terminal. Review it before sending.</p><a href={browserPath('/codex')}>Explore the full codex<ArrowRight size={15}/></a></div><dl>{commands.map(([command, text]) => <div key={command}><dt><a href={browserPath(`/?command=${encodeURIComponent(command)}`)}><code>{command}</code></a></dt><dd>{text}</dd></div>)}</dl></section>
      <footer><span>Original Mordor 3.00 by Brett J. Vickers and Brooke Paul.</span><a href={`${repo}/releases`}>Update history<ArrowRight size={13}/></a></footer>
    </main>
  </div>;
}
