// node --test src/lib/*.test.mjs
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { mirrorsCsv, probe } from './mirrors.js';

const MIRRORS = [
  { '0-Bioconductor': [{ institution: 'Bioconductor, automatic redirection to servers worldwide', contact: 'Bioconductor Maintainer',
    contact_email: 'maintainer@bioconductor.org', city: 'World-wide', mirror_url: 'http://bioconductor.org/',
    https_mirror_url: 'https://bioconductor.org/', rsync: 'secure_mirror_from_master', country_code: 'us' }] },
  { Germany: [{ institution: 'GWDG', contact: 'Tim "T" Ehlers', contact_email: 'ftpmaster@gwdg.de', city: 'Gottingen',
    mirror_url: 'http://ftp.gwdg.de/b/', https_mirror_url: 'https://ftp.gwdg.de/b/', rsync: null, country_code: 'de' }] },
  { China: [{ institution: 'Same URL twice', contact: 'a@b', contact_email: 'c@d.cn', city: 'Hangzhou',
    mirror_url: 'https://m.cn/b', https_mirror_url: 'https://m.cn/b', rsync: '', country_code: 'cn' },
  { institution: 'http only', contact: 'X', contact_email: 'x@y.org', city: 'Z', mirror_url: 'http://h.org/',
    rsync: 'TUNA', country_code: 'cn' }] },
];

// A fetch that answers per URL: a status, or 'down' to throw. Records each call.
const fakeFetch = (answers) => {
  const calls = [];
  const f = async (url, init) => {
    calls.push([url, init.method]);
    if (answers[url] === 'down') throw new TypeError('fetch failed');
    return new Response(null, { status: answers[url] ?? 200 });
  };
  return { f, calls };
};

test('mirrorsCsv: the Rakefile mirror_csv format, https row first, OK from the probe', async () => {
  const { f, calls } = fakeFetch({ 'http://ftp.gwdg.de/b/': 404, 'https://m.cn/b': 'down' });
  assert.equal(await mirrorsCsv(MIRRORS, { f }), [
    'Name,Country,City,URL,Host,Maintainer,OK,CountryCode,Comment',
    '0-Bioconductor (World-wide) [https],0-Bioconductor,World-wide,https://bioconductor.org/,"Bioconductor, automatic redirection to servers worldwide",Bioconductor Maintainer <maintainer # bioconductor.org>,1,us,secure_mirror_from_master',
    '0-Bioconductor (World-wide) [unsecure],0-Bioconductor,World-wide,http://bioconductor.org/,"Bioconductor, automatic redirection to servers worldwide",Bioconductor Maintainer <maintainer # bioconductor.org>,1,us,secure_mirror_from_master',
    // A quote is doubled and quoted; rsync nil is an empty field.
    'Germany (Gottingen) [https],Germany,Gottingen,https://ftp.gwdg.de/b/,GWDG,"Tim ""T"" Ehlers <ftpmaster # gwdg.de>",1,de,',
    'Germany (Gottingen) [unsecure],Germany,Gottingen,http://ftp.gwdg.de/b/,GWDG,"Tim ""T"" Ehlers <ftpmaster # gwdg.de>",0,de,',
    // Only the first @ becomes " # "; an empty string is "", as Ruby's CSV writes it.
    'China (Hangzhou) [https],China,Hangzhou,https://m.cn/b,Same URL twice,a # b <c@d.cn>,0,cn,""',
    'China (Hangzhou) [unsecure],China,Hangzhou,https://m.cn/b,Same URL twice,a # b <c@d.cn>,0,cn,""',
    // No https URL: an empty URL and OK 0, without a probe.
    'China (Z) [https],China,Z,,http only,X <x # y.org>,0,cn,TUNA',
    'China (Z) [unsecure],China,Z,http://h.org/,http only,X <x # y.org>,1,cn,TUNA',
  ].join('\n') + '\n');
  // Each URL once, by HEAD.
  assert.equal(calls.length, 6);
  assert.ok(calls.every(([, method]) => method === 'HEAD'));
});

test('mirrorsCsv: a mirror that never answers is OK 0 at the deadline; the CSV is still written', async () => {
  const hang = (url, init) => new Promise((_, reject) => init.signal.addEventListener('abort', () => reject(init.signal.reason)));
  // AbortSignal.timeout's timer doesn't hold the event loop open; a real socket would.
  const alive = setTimeout(() => {}, 5000);
  const t0 = Date.now();
  const csv = await mirrorsCsv(MIRRORS.slice(0, 1), { f: hang, timeoutMs: 50 });
  clearTimeout(alive);
  assert.ok(Date.now() - t0 < 5000);
  assert.deepEqual(csv.trim().split('\n').slice(1).map((l) => l.split(',')[7]), ['0', '0']);
});

test('probe: 2xx is 1; any other status, an error or no URL is 0', async () => {
  const { f } = fakeFetch({ 'https://a/': 200, 'https://b/': 503, 'https://c/': 'down' });
  const signal = AbortSignal.timeout(1000);
  assert.deepEqual(await Promise.all(['https://a/', 'https://b/', 'https://c/', undefined].map((u) => probe(u, signal, f))),
    ['1', '0', '0', '0']);
});
