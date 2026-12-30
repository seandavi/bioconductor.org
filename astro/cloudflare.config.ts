// The Worker that holds the content build's files on dev
// (seandavi/bioc-infrastructure#478). It has no code. Cloudflare Workers Builds
// deploys it: a push to `astro` updates it, and any other branch gets a preview.
export default {
  worker: { name: 'bioc-content-dev', compatibilityDate: '2026-12-01' },
};
