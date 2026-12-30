// Which part of the site this build makes (bioc-infrastructure#478).
//
// SITE_PART=content builds the pages that come from this repository alone, with
// no package data on disk or fetched. It leaves out /packages/, /next/, search
// and the pages in lib/content.js that list packages. Unset builds everything,
// as production does.
const part = process.env.SITE_PART || 'all';
if (!['all', 'content'].includes(part)) throw new Error(`SITE_PART must be content or unset, not ${part}`);

export const CONTENT_ONLY = part === 'content';
