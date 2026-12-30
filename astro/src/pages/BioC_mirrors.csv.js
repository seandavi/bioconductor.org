// /BioC_mirrors.csv, which R's chooseBioCmirror() reads. nanoc's Rakefile
// wrote it hourly on master (mirror_csv), so until this the edge served the
// legacy mirror's copy. Here every build renders it from config.yaml's mirrors
// and probes each one for the OK column (lib/mirrors.js).
import { getEntry } from 'astro:content';
import { mirrorsCsv } from '../lib/mirrors.js';

export const GET = async () =>
  new Response(await mirrorsCsv((await getEntry('config', 'site')).data.mirrors), {
    headers: { 'Content-Type': 'text/csv' },
  });
