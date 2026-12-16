// /BioC_mirrors.csv, in the format nanoc's Rakefile wrote (mirror_csv). R's
// chooseBioCmirror() reads it and offers only the rows whose OK is 1.

const HEADER = ['Name', 'Country', 'City', 'URL', 'Host', 'Maintainer', 'OK', 'CountryCode', 'Comment'];

// Ruby's CSV: quoted only when it has to be, an empty string as "", nil as nothing.
const field = (v) => {
  if (v == null) return '';
  const s = String(v);
  return s === '' || /[",\r\n]/.test(s) ? `"${s.replaceAll('"', '""')}"` : s;
};
const line = (fields) => fields.map(field).join(',') + '\n';

// Each mirror's two rows, in config.yaml's order: https first (CRAN asked for
// that), then http. `[url, fields]`, with OK still to fill in.
export function mirrorRows(mirrors) {
  const rows = [];
  for (const entry of mirrors) {
    const [country, list] = Object.entries(entry)[0];
    for (const m of list) {
      // .sub("@", " # "): the first @ only.
      const maintainer = `${m.contact} <${m.contact_email}>`.replace('@', ' # ');
      const row = (kind, url) => [url, [`${country} (${m.city}) [${kind}]`, country, m.city, url, m.institution,
        maintainer, null, m.country_code, m.rsync]];
      rows.push(row('https', m.https_mirror_url), row('unsecure', m.mirror_url));
    }
  }
  return rows;
}

// '1' when a HEAD on `url` ends in a 2xx after redirects, else '0'. The
// Rakefile's probe, except that TLS is verified, as R's libcurl does.
export async function probe(url, signal, f = fetch) {
  if (!url) return '0';
  try {
    const res = await f(url, { method: 'HEAD', redirect: 'follow', signal });
    return res.ok ? '1' : '0';
  } catch {
    return '0';
  }
}

// The CSV, every URL probed at once under one deadline. A mirror that is down
// or slow is OK=0; nothing here fails the build.
export async function mirrorsCsv(mirrors, { timeoutMs = 20000, f = fetch } = {}) {
  const rows = mirrorRows(mirrors);
  const signal = AbortSignal.timeout(timeoutMs);
  const ok = new Map();
  for (const [url] of rows) if (!ok.has(url)) ok.set(url, probe(url, signal, f));
  let out = line(HEADER);
  for (const [url, fields] of rows) {
    fields[6] = await ok.get(url);
    out += line(fields);
  }
  return out;
}
