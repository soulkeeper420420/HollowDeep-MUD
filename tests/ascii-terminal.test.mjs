import assert from 'node:assert/strict';
import test from 'node:test';
import { createAnsiParser } from '../lib/ansi-parser.mjs';
import { asciiTerminalText } from '../lib/ascii-terminal.mjs';
import { transcriptText } from '../lib/transcript.mjs';

test('ASCII fallback preserves common terminal punctuation and maps line art', () => {
  const text = 'Café — “open”\n┌─┐\n│✦│\n└─┘\t↑ →';
  assert.equal(asciiTerminalText(text), 'Cafe - "open"\n+-+\n|*|\n+-+\t^ ->');
  assert.equal(asciiTerminalText('plain\ttext\n?'), 'plain\ttext\n?');
});

test('ASCII transcript keeps split native output in order and carries no escape codes', () => {
  const parser = createAnsiParser();
  const entries = ['\u001b[3', '1mCaf', 'é\u001b[0m\n'].map(text => ({kind: 'output', text, tokens: parser.push(text)}));
  assert.equal(transcriptText(entries), 'Café\n');
  assert.equal(asciiTerminalText(transcriptText(entries)), 'Cafe\n');
  assert.ok(entries[1].tokens[0].color);
});
