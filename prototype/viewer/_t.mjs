import { summarize, rmsDisplay } from './summary.mjs';
import fs from 'node:fs';
const rd = p => JSON.parse(fs.readFileSync(p, 'utf8'));
const out = {};
const smoke = summarize(rd('../outputs/smoke_787/run_log.json'), rd('../outputs/smoke_787/score.json'));
const full = summarize(rd('../outputs/small_full_stop/run_log.json'), rd('../outputs/small_full_stop/score.json'));
const synth = summarize(rd('./_synth_partial/run_log.json'));
const nodone = summarize([{event:'start',args:{}}]);
const ok = (n, c) => { out[n] = !!c; if (!c) process.exitCode = 1; };
ok('smoke_787 flagged partial (40/59 captured)', smoke.partial && smoke.captured === 40 && smoke.planned === 59);
ok('smoke_787 crane/ground 2/3', smoke.crane === 2 && smoke.ground === 3);
ok('smoke_787 coverage+rms', Math.abs(smoke.coverage3 - 0.00248922) < 1e-7 && Math.abs(smoke.rmsMm - 1.04508) < 1e-4);
ok('small_full_stop flagged partial (58/59 captured)', full.captured === 58 && full.planned === 59 && full.partial === true);
ok('synthetic partial: capped + path 3 pts', synth.partial && synth.warnings.some(w => /Capped/.test(w)) && synth.path.length === 3 && synth.coverage3 === 0.0025);
ok('no done event -> partial', nodone.partial && nodone.warnings[0].includes('did not finish'));
const done = score => [{event:'start',args:{}},{event:'done',result:{n_captures:1,score}}];
const both = summarize(done({coverage_3mm:0.25,coverage_100mm:0.33,rms_sample_to_cloud_mm:20.8225,rms_point_to_mesh_mm:7.1178,rms_mm:99}));
const bd = rmsDisplay(both);
ok('both RMS fixture: separate values', both.rmsPointToMeshMm === 7.1178 && both.rmsSampleToCloudMm === 20.8225 && bd.pointToMesh === '7.118 mm' && bd.sampleToCloud === '20.823 mm');
ok('both RMS fixture: legacy not shown as fallback', bd.legacy === '-' && both.coverage3 === 0.25 && both.coverage100 === 0.33);
const leg = summarize(done({coverage_3mm:0.1,rms_mm:1.5}));
const ld = rmsDisplay(leg);
ok('legacy-only fixture: labeled fallback, new cells empty', ld.pointToMesh === '-' && ld.sampleToCloud === '-' && ld.legacy === '1.500 mm (legacy rms_mm fallback)');
ok('legacy: new RMS not inferred from rms_mm', leg.rmsPointToMeshMm === undefined && leg.rmsSampleToCloudMm === undefined);
ok('partial warnings unchanged with both RMS', nodone.partial && !both.warnings.some(w => /did not finish/.test(w)));console.log(JSON.stringify({ out, smoke: { ...smoke, path: smoke.path.length }, full: { warnings: full.warnings }, synth: { warnings: synth.warnings, path: synth.path.length } }, null, 1));


