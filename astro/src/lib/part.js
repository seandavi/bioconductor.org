// Which part of the site this build makes (bioc-infrastructure#478).
//
// SITE_PART=content builds the pages that come from this repository alone, with
// no package data on disk or fetched. It leaves out /packages/, /next/, search
// and the pages in lib/content.js that list packages. SITE_PART=packages renders
// everything, for search and the sitemap; `just build-packages` then removes
// what that build doesn't own (pipeline/split.py). Unset builds everything, as
// production does.
const part = process.env.SITE_PART || 'all';
if (!['all', 'content', 'packages'].includes(part)) {
  throw new Error(`SITE_PART must be content, packages or unset, not ${part}`);
}

export const CONTENT_ONLY = part === 'content';
