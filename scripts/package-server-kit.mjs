import { createHash } from 'node:crypto';
import { mkdtemp, readFile, readdir, mkdir, copyFile, writeFile, rm } from 'node:fs/promises';
import { join, relative, dirname } from 'node:path';
import { tmpdir } from 'node:os';
import { execFileSync } from 'node:child_process';
import { serializeProject } from '../lib/workbench.mjs';

const root = process.cwd();
const archive = process.argv[2];
if (!archive) throw new Error('Usage: node scripts/package-server-kit.mjs /path/to/Mordor_3.00.tar.gz');
const sha = createHash('sha256').update(await readFile(archive)).digest('hex');
if (sha !== '05fa24e9d475636bb77020e00a3c2b77a21516af63eef7baf6779ffc1f75e0c0') throw new Error('Original distribution checksum mismatch.');
const output = join(root, 'private/workshop-files');
const engine = join(root, 'engine');
await mkdir(output, {recursive:true});
const temp = await mkdtemp(join(tmpdir(), 'hollowdeep-kit-'));
const stage = join(temp, 'hollowdeep-server-kit');
await mkdir(stage);
const files = [];
let sourceCount = 0;
async function include(source, path, editable = true) {
  const text = await readFile(source, 'utf8');
  if (editable) files.push({path, content:text, baseContent:text});
  sourceCount++;
  await mkdir(dirname(join(stage, path)), {recursive:true});
  await copyFile(source, join(stage, path));
}
async function walk(path, editable = true) {
  const entries = await readdir(path, {withFileTypes:true});
  entries.sort((left, right) => left.name < right.name ? -1 : left.name > right.name ? 1 : 0);
  for (const item of entries) {
    if (item.name.startsWith('.') || item.name === '__pycache__') continue;
    const full = join(path, item.name);
    if (item.isDirectory()) {
      if (path === engine) {
        if (item.name === 'experiments') continue;
        if (!['extensions', 'tests'].includes(item.name)) throw new Error(`Review the new engine directory before packaging: ${item.name}`);
      }
      await walk(full, editable && !(path === engine && item.name === 'tests'));
    } else if (item.isFile()) await include(full, relative(engine, full), editable);
  }
}
try {
  await walk(engine);
  for (const name of ['index.mjs','protocol.mjs','package.json','package-lock.json']) await include(join(root,'server',name), 'bridge/'+name);
  await copyFile(archive, join(stage, 'Mordor_3.00.tar.gz'));
  await writeFile(join(output, 'index.json'), serializeProject({format:'hollowdeep-workshop',version:1,name:'Hollowdeep server kit',files}));
  // Source contents, not checkout time, user IDs, or the host's umask, define
  // the kit. gzip -n also omits its original filename and timestamp header.
  execFileSync('tar', [
    '--sort=name', '--mtime=@0', '--owner=0', '--group=0', '--numeric-owner',
    '--mode=u=rwX,go=rX', '--use-compress-program=gzip -n',
    '-cf', join(output, 'hollowdeep-server-kit.tar.gz'), '-C', temp, 'hollowdeep-server-kit'
  ], {stdio:'inherit', env:{...process.env, LC_ALL:'C', TZ:'UTC'}});
  const bundle = await readFile(join(output,'hollowdeep-server-kit.tar.gz'));
  await writeFile(join(output,'hollowdeep-server-kit.sha256'), createHash('sha256').update(bundle).digest('hex')+'  hollowdeep-server-kit.tar.gz\n');
  console.log(`Packaged ${sourceCount} maintained source/test files and original distribution (${bundle.length} bytes); editor manifest contains ${files.length} runtime, help, and bridge files.`);
} finally { await rm(temp, {recursive:true,force:true}); }
