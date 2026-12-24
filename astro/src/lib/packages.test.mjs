// node --test src/lib/*.test.mjs
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { splitUrls, personParts, sinceLabel, loadLargeFiles, liveVersions, aheadOfDevel, blockedReason, statusLine } from './packages.js';

test('liveVersions: config.yaml decides, not the newest data on disk', () => {
  const f = join(mkdtempSync(join(tmpdir(), 'cfg-')), 'config.yaml');
  writeFileSync(f, 'release_version: "3.23"\ndevel_version: "3.24"\nversions:\n- "3.23"\n- "3.24"\n');
  assert.deepEqual(liveVersions(f), { release: '3.23', devel: '3.24' });
});

test('aheadOfDevel: numeric, not string, order', () => {
  assert.equal(aheadOfDevel('3.25', '3.24'), true);
  assert.equal(aheadOfDevel('3.24', '3.24'), false);
  assert.equal(aheadOfDevel('3.3', '3.24'), false);
  assert.equal(aheadOfDevel('4.0', '3.24'), true);
});

test('statusLine: date in UTC, and only the platforms with a result', () => {
  const at = '2026-12-17T23:46:59.306059+00:00';
  assert.equal(statusLine('4.0.1', { published_at: at, passed: ['Linux', 'Windows', 'macOS'], failed: [] }),
    '4.0.1, published December 17, 2026. Checks passed on Linux, Windows, and macOS.');
  assert.equal(statusLine('1.0', { published_at: at, passed: ['Linux', 'macOS'], failed: ['Windows'] }),
    '1.0, published December 17, 2026. Checks passed on Linux and macOS, and failed on Windows.');
  assert.equal(statusLine('1.0', { published_at: at, passed: [], failed: [] }), '1.0, published December 17, 2026.');
});

test('blockedReason: says what stopped it, with or without a version', () => {
  assert.equal(blockedReason({ kind: 'check', version: '1.30.0' }, '3.24'), 'Version 1.30.0 did not pass the checks this release requires.');
  assert.equal(blockedReason({ kind: 'deps', version: '1.9.0', needs: 'phyloseq' }, '3.25'),
    'Version 1.9.0 was built, but needs phyloseq, which Bioconductor 3.25 does not have.');
  assert.equal(blockedReason({ kind: 'build', version: null }, '3.24'), 'Its latest version failed to build.');
  assert.equal(blockedReason({ kind: 'other', version: '1.0' }, '3.24'), 'Version 1.0 has not been published.');
  assert.equal(blockedReason({ kind: 'build', version: '1.0', newer: { version: '1.1' } }, '3.24'),
    'Version 1.0 failed to build. A newer commit, version 1.1, failed to build.');
});

test('splitUrls: one URL per comma, space or newline (bioc-infrastructure#100)', () => {
  assert.deepEqual(splitUrls('https://bioinf.wehi.edu.au/edgeR/, https://bioconductor.org/packages/edgeR'),
    ['https://bioinf.wehi.edu.au/edgeR/', 'https://bioconductor.org/packages/edgeR']);
  assert.deepEqual(splitUrls('https://a.org\nhttps://b.org https://c.org,https://d.org'),
    ['https://a.org', 'https://b.org', 'https://c.org', 'https://d.org']);
  assert.deepEqual(splitUrls('https://a.org'), ['https://a.org']);
  assert.deepEqual(splitUrls(undefined), []);
});

test('personParts: ORCID annotations become links, emails are obfuscated', () => {
  assert.deepEqual(
    personParts('Mukai Wang [aut, cre] (ORCID: <https://orcid.org/0000-0002-1413-1904>), Gen Li [aut]'),
    ['Mukai Wang [aut, cre] ', { orcid: 'https://orcid.org/0000-0002-1413-1904', id: '0000-0002-1413-1904' }, ', Gen Li [aut]']);
  assert.deepEqual(personParts('A B (<https://orcid.org/0000-0001>)'),
    ['A B ', { orcid: 'https://orcid.org/0000-0001', id: '0000-0001' }]);
  assert.deepEqual(personParts('Yunshun Chen <yuchen@wehi.edu.au>, Gordon Smyth <smyth@wehi.edu.au>'),
    ['Yunshun Chen ', '<yuchen at wehi.edu.au>', ', Gordon Smyth ', '<smyth at wehi.edu.au>']);
  assert.deepEqual(personParts('Marc Carlson'), ['Marc Carlson']);
});

test('sinceLabel: the legacy format, half years, "or earlier" and "> " together (bioc-infrastructure#107)', () => {
  const now = new Date('2026-10-08T12:00:00Z');
  assert.equal(sinceLabel({ release: '1.6', r: '2.1', date: '2005-05-18', orEarlier: true }, now),
    'BioC 1.6 (R-2.1) or earlier (> 21.5 years)');
  assert.equal(sinceLabel({ release: '2.3', r: '2.8', date: '2008-10-22' }, now), 'BioC 2.3 (R-2.8) (18 years)');
  assert.equal(sinceLabel({ release: '2.12', r: '3.0', date: '2013-04-04' }, now), 'BioC 2.12 (R-3.0) (13.5 years)');
  assert.equal(sinceLabel({ release: '3.21', r: '4.5', date: '2025-04-16' }, now), 'BioC 3.21 (R-4.5) (1.5 years)');
  assert.equal(sinceLabel({ release: '3.22', r: '4.5', date: '2025-10-30' }, now), 'BioC 3.22 (R-4.5) (1 year)');
  assert.equal(sinceLabel({ release: '3.23', r: '4.6', date: '2026-04-29' }, now), 'BioC 3.23 (R-4.6) (< 6 months)');
  assert.equal(sinceLabel({ release: '3.24', r: '4.6' }, now), 'BioC 3.24 (R-4.6)');
});

test('loadLargeFiles: package and notes by header, null (link fallback) when the fetch failed', () => {
  const dir = mkdtempSync(join(tmpdir(), 'large-files-'));
  const csv = join(dir, 'large-files.csv');
  writeFileSync(csv, 'Package,email,notes\nccdata,a@b.org,\nConnectivityMap,c@d.org,Bounced\n\n');
  assert.deepEqual(loadLargeFiles(csv),
    [{ package: 'ccdata', notes: '' }, { package: 'ConnectivityMap', notes: 'Bounced' }]);
  assert.equal(loadLargeFiles(join(dir, 'absent.csv')), null);
  writeFileSync(csv, '');
  assert.equal(loadLargeFiles(csv), null);
});
