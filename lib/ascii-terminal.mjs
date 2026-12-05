const fallback = {
  '‘': "'", '’': "'", '“': '"', '”': '"', '–': '-', '—': '-', '−': '-', '…': '...',
  '•': '*', '·': '.', '✦': '*', '✧': '*', '›': '>', '‹': '<',
  '→': '->', '←': '<-', '↑': '^', '↓': 'v', '↵': 'Enter',
  '│': '|', '┃': '|', '║': '|', '─': '-', '━': '-', '═': '=',
  '█': '#', '▓': '#', '▒': ':', '░': '.',
  'æ': 'ae', 'Æ': 'AE', 'œ': 'oe', 'Œ': 'OE', 'ß': 'ss',
};

/** Convert the visible terminal text without changing command or map data. */
export function asciiTerminalText(text) {
  return text.normalize('NFD')
    .replace(/\p{M}/gu, '')
    .replace(/[^\x09\x0a\x20-\x7e]/gu, character => {
      if (character === '\u00a0') return ' ';
      if (Object.hasOwn(fallback, character)) return fallback[character];
      if (/[\u2500-\u257f]/u.test(character)) return '+';
      if (/[\x00-\x1f\x7f-\x9f]/u.test(character)) return '';
      return '?';
    });
}
