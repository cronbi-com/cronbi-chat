// Modülün özet dosyası ve depodaki kopyası güncel mi?
// Çalıştırma: node --test frontend/testler/modul-ozeti.test.mjs
import assert from 'node:assert/strict';
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';
import { denetle, farklar, ozetCikar } from '../araclar/modul-ozeti.mjs';

test('özet ve Raven kopyası modülle aynıdır', () => {
  assert.deepEqual(denetle(), [], 'Komut: node frontend/araclar/modul-ozeti.mjs');
});

test('değişen, eksik ve fazla dosya bulunur', (t) => {
  const klasor = mkdtempSync(join(tmpdir(), 'modul-'));
  t.after(() => rmSync(klasor, { recursive: true }));
  for (const ad of ['a.js', 'b.js', 'c.js']) writeFileSync(join(klasor, ad), ad);
  const ozet = ozetCikar(klasor);
  assert.deepEqual(farklar(klasor, ozet), []);
  writeFileSync(join(klasor, 'a.js'), 'başka');
  rmSync(join(klasor, 'b.js'));
  writeFileSync(join(klasor, 'd.js'), 'd');
  assert.deepEqual(farklar(klasor, ozet), ['a.js', 'b.js', 'd.js']);
});
