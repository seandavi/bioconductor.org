// The Workers that hold the site's files (seandavi/bioc-infrastructure#478):
//
//   build        bioconductor.org   dev
//   content      bioc-content       bioc-content-dev
//   package      bioc-packages      bioc-packages-dev
//
// They have no code. Cloudflare Workers Builds deploys each on a push to `astro`,
// and its build variable, PACKAGES_WORKER or CONTENT_WORKER, names it and picks
// the build (cf-build.sh). With neither, it is dev's content build.
export default {
  worker: {
    name: process.env.PACKAGES_WORKER || process.env.CONTENT_WORKER || 'bioc-content-dev',
    compatibilityDate: '2026-12-01',
  },
};
