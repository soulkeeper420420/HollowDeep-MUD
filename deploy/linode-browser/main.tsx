import { createRoot } from 'react-dom/client';
import '../../app/globals.css';
import Game from '../../app/page';
import Codex from '../../app/codex/page';
import Guides from '../../app/guides/page';
import Workshop from '../../app/workshop/page';
import { browserPath } from '../../lib/browser-path.mjs';

const pages = { codex: Codex, guides: Guides, workshop: Workshop };
const slug = location.pathname.slice(browserPath('/').length).replace(/\/$/, '');
const Page = Object.hasOwn(pages, slug) ? pages[slug as keyof typeof pages] : Game;
createRoot(document.getElementById('root')!).render(<Page />);
