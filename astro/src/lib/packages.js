import { readFileSync, existsSync, readdirSync } from 'node:fs';
import { join } from 'node:path';
import yaml from 'js-yaml';

// The contract shared with the Nanoc build: an object keyed by package name,
// one file per version per repo. See docs/views-and-r-universe.qmd.
//
// Versions and repos are discovered from the data directory rather than listed,
// because the set genuinely varies: JSON exists from 2.5 onward, and workflows
// only appear at 3.7. Hardcoding it would silently drop releases.
// 'books' is in registry builds only (pipeline/registry.py); the snapshot lists books under bioc.
export const REPOS = ['bioc', 'data/annotation', 'data/experiment', 'workflows', 'books'];

// Resolve from the project root, not import.meta.url — Vite rewrites module
// URLs during the build, which silently broke path resolution here.
const DATA = join(process.cwd(), 'data');

// Sorted numerically so build output order is stable across runs.
export function versions() {
  return readdirSync(DATA, { withFileTypes: true })
    .filter((d) => d.isDirectory() && /^\d+\.\d+$/.test(d.name))
    .map((d) => d.name)
    .sort((a, b) => {
      const [am, an] = a.split('.').map(Number);
      const [bm, bn] = b.split('.').map(Number);
      return am - bm || an - bn;
    });
}

// Only the repos that actually exist for a given release.
export function reposFor(version) {
  return REPOS.filter((r) => existsSync(join(DATA, version, r, 'packages.json')));
}

/**
 * A package in packages.json: its DESCRIPTION fields plus what the pipeline
 * adds (since, vignettes, …). Only the fields read by name are spelled out.
 * @typedef {{ Title?: string, Description?: string, Version?: string,
 *   since?: { release: string, r?: string, date?: string, orEarlier?: boolean },
 *   [field: string]: any }} PackageRecord
 */

/** @returns {Record<string, PackageRecord>} package name -> record */
export function loadRepo(version, repo) {
  const f = join(DATA, version, repo, 'packages.json');
  // Fail loudly: a missing data file must not silently yield zero pages.
  if (!existsSync(f)) throw new Error(`missing package data: ${f}`);
  return JSON.parse(readFileSync(f, 'utf8'));
}

// Packages the registry has seen in this release but not published, with why
// (pipeline/registry.py). Only registry builds have the file. Kept apart from
// loadRepo so that listings, search and the sitemap show only what installs.
/** @returns {Record<string, PackageRecord>} */
export function loadBlocked(version, repo) {
  const f = join(DATA, version, repo, 'blocked.json');
  return existsSync(f) ? JSON.parse(readFileSync(f, 'utf8')) : {};
}

// A package's build and check results (bioc-infrastructure's packages/checks);
// for a live release, and served on dev only.
export const checksUrl = (version, name) =>
  `/checks/${channelOf(version) === 'devel' ? 'devel' : `RELEASE_${version.replace('.', '_')}`}/package/${name}/`;

const LIST = new Intl.ListFormat('en-US');
const DAY = new Intl.DateTimeFormat('en-US', { dateStyle: 'long', timeZone: 'UTC' });
// "4.0.1, published December 17, 2026. Checks passed on Linux and macOS, and failed on Windows."
// from a record's `registry` field (pipeline/registry.py).
export function statusLine(version, { published_at, passed, failed }) {
  const checks = [passed.length && `passed on ${LIST.format(passed)}`, failed.length && `failed on ${LIST.format(failed)}`].filter(Boolean);
  return `${version}, published ${DAY.format(new Date(published_at))}.${checks.length ? ` Checks ${checks.join(', and ')}.` : ''}`;
}

// Why a blocked package can't be installed, in a sentence.
export function blockedReason({ kind, version, needs, newer }, bioc) {
  const v = version ? `Version ${version}` : 'Its latest version';
  const why = {
    build: `${v} failed to build.`,
    check: `${v} did not pass the checks this release requires.`,
    deps: `${v} was built, but needs ${needs}, which Bioconductor ${bioc} does not have.`,
  }[kind] ?? `${v} has not been published.`;
  return newer ? `${why} A newer commit${newer.version ? `, version ${newer.version},` : ''} failed to build.` : why;
}

// Dependency strings carry version constraints ("R (>= 3.6.0)"); the display
// name is everything before the first space or paren.
export function depName(entry) {
  return String(entry).split(/[ (]/)[0];
}

// The packages shipped with R itself (plus "R" in Depends): no page anywhere.
const BASE_R = new Set([
  'R', 'base', 'compiler', 'datasets', 'graphics', 'grDevices', 'grid', 'methods',
  'parallel', 'splines', 'stats', 'stats4', 'tcltk', 'tools', 'utils',
]);

// version -> Map(package name -> repo) over every repo of that release, so a
// dependency can be told apart as Bioconductor (and which repo) or not.
const biocRepos = new Map();
function biocRepoOf(version, name) {
  if (!biocRepos.has(version)) {
    const m = new Map();
    for (const repo of REPOS) {
      for (const n of Object.keys(loadBlocked(version, repo))) m.set(n, repo);
    }
    for (const repo of reposFor(version)) {
      for (const n of Object.keys(loadRepo(version, repo))) m.set(n, repo);
    }
    biocRepos.set(version, m);
  }
  return biocRepos.get(version).get(name);
}

// Where a dependency entry points: its Bioconductor page in this release,
// CRAN for anything else (reverse dependencies include CRAN packages, which
// pipeline/packages.py folds into the reverse graph), or null for base R.
export function depHref(version, entry) {
  const name = depName(entry);
  if (BASE_R.has(name)) return null;
  const repo = biocRepoOf(version, name);
  if (repo) return `/packages/${version}/${repo}/html/${name}.html`;
  return `https://cran.r-project.org/package=${name}`;
}

export function asArray(v) {
  if (v == null) return [];
  return Array.isArray(v) ? v : [v];
}

// Human label for a repository, as the index page headings and breadcrumbs use.
const LABELS = {
  'bioc': 'Software',
  'data/annotation': 'Annotation',
  'data/experiment': 'Experiment Data',
  'workflows': 'Workflow',
  'books': 'Book',
};
export function repoLabel(repo) {
  return LABELS[repo] ?? repo;
}

// tree.json drives the category browser. Unlike packages.json its absence is
// not an error -- it is generated per release and older releases may not have
// one yet -- so this returns null rather than throwing, and the caller skips
// emitting a BiocViews page for that version.
export function loadTree(version) {
  const f = join(DATA, version, 'tree.json');
  if (!existsSync(f)) return null;
  return JSON.parse(readFileSync(f, 'utf8'));
}

// The live release and devel are config.yaml's release_version and
// devel_version, not the newest data on disk: a snapshot can carry the next
// devel ahead of release day (built, but no release/devel chrome), and
// release day is then just the config.yaml edit. The Worker serves them at
// /packages/release/ and /packages/devel/.
export function liveVersions(config = join(process.cwd(), '..', 'config.yaml')) {
  const { release_version: release, devel_version: devel } = yaml.load(readFileSync(config, 'utf8'));
  return { release, devel };
}

// Built ahead of release day: newer than config.yaml's devel (3.25 while devel is 3.24).
export function aheadOfDevel(version, devel = liveVersions().devel) {
  const [m, n] = version.split('.').map(Number);
  const [dm, dn] = devel.split('.').map(Number);
  return m > dm || (m === dm && n > dn);
}

// 'release', 'devel', or null for any other version on disk.
export function channelOf(version) {
  const { release, devel } = liveVersions();
  return version === devel ? 'devel' : version === release ? 'release' : null;
}

// "BioC 1.6 (R-2.1) or earlier (> 21.5 years)" from a record's `since` field
// (pipeline/since.py), as the legacy years_in_bioc() helper wrote it: years
// since the release date to the nearest half year, counted at build time,
// "< 6 months" up to half a year, and none for a release with no date (devel).
export function sinceLabel({ release, r, date, orEarlier }, now = new Date()) {
  let label = `BioC ${release} (R-${r})${orEarlier ? ' or earlier' : ''}`;
  if (date) {
    const years = Math.floor((now - new Date(date)) / 864e5) / 365.25;
    const half = Math.round(years * 2) / 2;
    label += years <= 0.5 ? ' (< 6 months)'
      : ` (${orEarlier ? '> ' : ''}${half} ${half === 1 ? 'year' : 'years'})`;
  }
  return label;
}

// This package in every release that ships it, as [{ version, repo, channel }]
// newest first, so a package page can link to its siblings and every link
// resolves. `channel` is channelOf(version).
//
// The list comes from the record's `releases` field ([[version, repo], ...],
// written by the pipeline, which sees every release). CI builds from a snapshot
// holding only the two live releases, so walking the disk there would never
// reach the old versions. The walk remains as the fallback for a record without
// the field (a stale snapshot) and for malformed values.
let releasesOf;
export function releasesOfPackage(name, pkg) {
  const live = versions().reverse();
  let list = (Array.isArray(pkg?.releases) ? pkg.releases : [])
    .filter((e) => Array.isArray(e) && /^\d+\.\d+$/.test(e[0]) && typeof e[1] === 'string')
    .map(([version, repo]) => ({ version, repo }));
  if (list.length === 0) {
    if (!releasesOf) {
      releasesOf = new Map();
      for (const version of live) {
        const add = (n, r) => releasesOf.set(n, [...(releasesOf.get(n) ?? []), r]);
        for (const repo of reposFor(version)) {
          for (const n of Object.keys(loadRepo(version, repo))) add(n, { version, repo });
        }
        // Blocked is not removed: the package is still part of the release.
        for (const repo of REPOS) {
          for (const n of Object.keys(loadBlocked(version, repo))) add(n, { version, repo, blocked: true });
        }
      }
    }
    list = releasesOf.get(name) ?? [];
  }
  // One entry per version: a name in two repos of one release lists it once.
  const seen = new Set();
  return list
    .filter((r) => !seen.has(r.version) && seen.add(r.version))
    .map((r) => ({ ...r, channel: channelOf(r.version) }));
}

// The URL field holds one or more URLs separated by commas, whitespace or both
// ("https://a/, https://b"); one link each (bioc-infrastructure#100).
export function splitUrls(field) {
  return String(field ?? '').split(/[\s,]+/).filter(Boolean);
}

// An Author or Maintainer field as [text | { orcid, id }], as the legacy
// filter_emails() helper rendered it: an ORCID annotation, "(ORCID: <url>)" or
// "(<url>)", becomes an icon link, and an email in angle brackets stays text
// with "@" spelled " at ".
export function personParts(field) {
  const s = String(field ?? '');
  const parts = [];
  let last = 0;
  for (const m of s.matchAll(/\((?:ORCID:\s*)?<([^>]+)>\)|<([^>]*)>/g)) {
    const url = m[1] ?? m[2];
    parts.push(s.slice(last, m.index));
    parts.push(/orcid/.test(url) && /^https?:\/\//.test(url)
      ? { orcid: url, id: url.split('/').pop() }
      : m[0].replace(/@/g, ' at '));
    last = m.index + m[0].length;
  }
  parts.push(s.slice(last));
  return parts.filter((p) => p !== '');
}

// The R version a release is built for ("4.6"), from the pipeline's
// provenance.json; null for a release without one (the frozen snapshot).
export function rVersion(version) {
  const f = join(DATA, version, 'provenance.json');
  if (!existsSync(f)) return null;
  return JSON.parse(readFileSync(f, 'utf8')).r_version || null;
}

// The packages warned about large files in their source, as nanoc's
// get_packages_with_large_files() read them: `just data` fetches the core
// team's CSV into data/. Null when that fetch failed or the CSV changed shape,
// so the page links to the CSV instead: a personal repo's raw URL must not be
// able to block a deploy.
export const LARGE_FILES_CSV = 'https://raw.githubusercontent.com/lshep/LargeFileInvestigation/main/run2_Jan_2026/PackageMaintainers_LargeFiles_ForWebsite.csv';

/** @returns {{ package: string, notes: string }[] | null} */
export function loadLargeFiles(file = join(DATA, 'large-files.csv')) {
  if (!existsSync(file)) return null;
  // ponytail: split on commas as nanoc did; the CSV has no quoted fields.
  const [head = '', ...rows] = readFileSync(file, 'utf8').split('\n').map((l) => l.trim()).filter(Boolean);
  const cols = head.split(',').map((c) => c.trim().toLowerCase());
  const [pi, ni] = [cols.indexOf('package'), cols.indexOf('notes')];
  if (pi < 0 || ni < 0) {
    console.warn(`::warning::${file}: no package and notes columns in "${head}"; linking to the CSV instead`);
    return null;
  }
  return rows
    .map((r) => r.split(',').map((c) => c.trim()))
    .filter((c) => c[pi])
    .map((c) => ({ package: c[pi], notes: c[ni] ?? '' }));
}
