// The Workers that hold the content build's files: bioc-content for bioconductor.org,
// where the build variable CONTENT_WORKER names it, and bioc-content-dev for dev
// (seandavi/bioc-infrastructure#478). It has no code. Cloudflare Workers Builds
// deploys it: a push to `astro` updates it, and any other branch gets a preview.
export default {
  worker: { name: process.env.CONTENT_WORKER || 'bioc-content-dev', compatibilityDate: '2026-12-01' },
};
