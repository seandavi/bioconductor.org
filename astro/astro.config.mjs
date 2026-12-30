import { defineConfig } from 'astro/config';

import react from '@astrojs/react';

import { CONTENT_ONLY } from './src/lib/part.js';

// The routes that need package data, in src/package-pages/ rather than
// src/pages/ so that the content build (src/lib/part.js) can leave them out.
const PACKAGE_ROUTES = {
  '/packages/[...slug]': 'packages/[...slug].astro',
  '/packages/[version]/index.html': 'packages/[version]/index.html.js',
  '/next': 'next/index.astro',
  '/next/[universe]/checkResults': 'next/[universe]/checkResults.astro',
  '/next/[universe]/package/[pkg]': 'next/[universe]/package/[pkg].astro',
  '/help/search/index': 'help/search/index/index.astro',
};
const packageRoutes = {
  name: 'package-routes',
  hooks: {
    'astro:config:setup': ({ injectRoute }) => {
      for (const [pattern, file] of Object.entries(PACKAGE_ROUTES)) {
        injectRoute({ pattern, entrypoint: `./src/package-pages/${file}` });
      }
    },
  },
};

export default defineConfig({
  // 'file' emits <slug>.html rather than <slug>/index.html, so the generated
  // paths match the existing site exactly: /packages/3.23/bioc/html/limma.html
  build: { format: 'file' },

  // The legacy site is served from the domain root; keep URLs identical.
  site: 'https://bioconductor.org',

  // Bind to all interfaces so `npm run dev` is reachable over the tailnet.
  server: { host: true, port: 4321 },

  // Vite rejects any Host header that isn't localhost or a bare IP, which
  // makes the tailnet DNS name 403 while its IP works. Leading dot = suffix.
  // `server` and `preview` are separate Vite servers with separate config, so
  // setting only one leaves `astro preview` 403ing on the same hostname.
  vite: {
    server: { allowedHosts: ['.ts.net'] },
    preview: { allowedHosts: ['.ts.net'] },
  },

  integrations: [react(), ...(CONTENT_ONLY ? [] : [packageRoutes])],
});