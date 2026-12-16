// /BioC_mirrors.csv, which R's chooseBioCmirror() reads. nanoc's Rakefile
// wrote it hourly on master (mirror_csv), so until this the edge served the
// legacy mirror's copy. Here every build renders it from config.yaml's mirrors
// and probes each one for the OK column (lib/mirrors.js).
import { setDefaultAutoSelectFamilyAttemptTimeout } from 'node:net';
import { getEntry } from 'astro:content';
import { mirrorsCsv } from '../lib/mirrors.js';

// Node gives each address 250 ms to connect before trying the next, and gives
// up after the last: the mirrors in China, 250 ms or more away, failed that
// way though curl reached them. Process-wide, so the build's other fetches
// get the longer attempt too, which only matters for a host that is far away.
setDefaultAutoSelectFamilyAttemptTimeout(2500);

export const GET = async () =>
  new Response(await mirrorsCsv((await getEntry('config', 'site')).data.mirrors), {
    headers: { 'Content-Type': 'text/csv' },
  });
