/* ER wait collector: pulls each hospital's own public wait-time feed.
   http = {get(url, headers) -> Promise<string>, post(url, headers, body) -> Promise<string>} */
window.ERCOL = (() => {
  const CL = {
    dd23: 'https://wabi-canada-central-b-primary-api.analysis.windows.net',
    ea73: 'https://wabi-canada-central-c-primary-api.analysis.windows.net',
    '52fb': 'https://wabi-canada-central-b-primary-api.analysis.windows.net',
    '6578': 'https://wabi-canada-central-b-primary-api.analysis.windows.net'
  };
  const TEN = {
    dd23: 'dd23214d-6242-41af-b90e-9f02957ebdb8', ea73: 'ea73f753-6976-419e-952a-d3fd7aae0ba4',
    '52fb': '52fb5057-5b8b-4ae8-9cf7-826e13cc6a0a', '6578': '6578066a-ea1c-4250-a975-aa07b2d1e82f'
  };

  const mins = s => {
    if (s == null) return null;
    if (typeof s === 'number') return s;
    const t = String(s).toLowerCase();
    const h = t.match(/(\d+)\s*h/), m = t.match(/(\d+)\s*m(?!o)/);
    if (!h && !m) return null;
    return (h ? +h[1] * 60 : 0) + (m ? +m[1] : 0);
  };

  const MON = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
  const p2 = n => String(n).padStart(2, '0');
  // Power BI datetimes arrive as local wall-clock time encoded as UTC
  const wall = ms => { if (typeof ms !== 'number') return null; const d = new Date(ms); return MON[d.getUTCMonth()] + ' ' + d.getUTCDate() + ', ' + p2(d.getUTCHours()) + ':' + p2(d.getUTCMinutes()); };
  const local = ms => { const d = new Date(ms); return MON[d.getMonth()] + ' ' + d.getDate() + ', ' + p2(d.getHours()) + ':' + p2(d.getMinutes()); };

  function decode(j) {
    const ds = j && j.results && j.results[0].result.data.dsr.DS[0];
    if (!ds) throw new Error('no data');
    const dicts = ds.ValueDicts || {};
    let S = null, prev = [];
    return (ds.PH[0].DM0 || []).map(row => {
      if (row.S) S = row.S;
      const R = row.R || 0, N = row['Ø'] || 0;
      const C = row.C || S.map(s => row[s.N]).filter(v => v !== undefined);
      let ci = 0;
      const v = S.map((s, i) => {
        if (R >> i & 1) return prev[i];
        if (N >> i & 1) return null;
        let x = C[ci++];
        if (s.DN && typeof x === 'number') x = dicts[s.DN][x];
        return x;
      });
      prev = v;
      return v;
    });
  }

  const nap = ms => new Promise(r => setTimeout(r, ms));
  let last = 0;
  const pace = async () => { const gap = 3000 + Math.random() * 2000, w = last + gap - Date.now(); if (w > 0) await nap(w); last = Date.now(); };
  const paced = http => ({ get: async (u, h) => { await pace(); return http.get(u, h); }, post: async (u, h, b) => { await pace(); return http.post(u, h, b); } });

  async function pbi(http, t, key, model, entity, items) {
    const sel = items.map(([k, p]) => {
      const src = { Expression: { SourceRef: { Source: 'e' } }, Property: p };
      if (k === 'C') return { Column: src, Name: p };
      if (k === 'M') return { Measure: src, Name: p };
      return { Aggregation: { Expression: { Column: src }, Function: 0 }, Name: 'Sum(' + p + ')' };
    });
    const body = JSON.stringify({
      version: '1.0.0', modelId: model,
      queries: [{ Query: { Commands: [{ SemanticQueryDataShapeCommand: {
        Query: { Version: 2, From: [{ Name: 'e', Entity: entity, Type: 0 }], Select: sel },
        Binding: { Primary: { Groupings: [{ Projections: sel.map((_, i) => i) }] },
          DataReduction: { DataVolume: 3, Primary: { Window: { Count: 500 } } }, Version: 1 }
      } }] } }]
    });
    const hdr = { 'X-PowerBI-ResourceKey': key, 'Content-Type': 'application/json' };
    const go = async () => decode(JSON.parse(await http.post(CL[t] + '/public/reports/querydata?synchronous=true', hdr, body)));
    // one gentle retry after a pause; a feed still failing waits for the next cycle
    try { return await go(); } catch (e) { await nap(10000); try { return await go(); } catch (e2) { if (!/HTTP 4\d\d|no data/.test(String(e2 && e2.message))) throw e2; } }
    {
      // cluster moved: ask Power BI's public router, then retry once
      const r = JSON.parse(await http.get('https://api.powerbi.com/public/routing/cluster/' + TEN[t], {}));
      CL[t] = String(r.FixedClusterUri).replace(/\/$/, '').replace('-redirect.', '-api.');
      return await go();
    }
  }

  const MT = [['M', 'Combined TAT Display'], ['M', 'Patients Waiting for PIA'], ['M', 'Patients Waiting for IP Bed'], ['M', 'Patients Currently in ED'], ['M', 'Refresh Time']];
  const mt = (key, model) => async http => {
    const [r] = await pbi(http, 'dd23', key, model, 'Measures Table', MT);
    return { wait: mins(r[0]), label: r[0], waiting: r[1], ipBed: r[2], inED: r[3], updatedText: wall(r[4]) };
  };
  const ovh = (key, model, ent) => async http => {
    const [r] = await pbi(http, '52fb', key, model, ent, [['M', 'Formatted PIA Prediction'], ['M', 'Last Refreshed'], ['S', 'PatientsWaitingCount']]);
    return { wait: mins(r[0]), label: r[0], waiting: r[2], updatedText: String(r[1] || '').replace(/^Last refreshed:\s*/i, '') };
  };

  const SOURCES = [
    { ids: ['prhc'], run: async h => ({ prhc: await mt('bde3ea7c-e948-45e5-a6f0-58acd903376f', 5476081)(h) }) },
    { ids: ['nhh'], run: async h => ({ nhh: await mt('fa735ecf-ec4b-468e-b658-7619ff87ed39', 5476086)(h) }) },
    { ids: ['uxb'], run: async h => ({ uxb: await ovh('3150cd19-7a8a-4e93-a71d-10f734a2e414', 4429714, 'PublicAccess_MLPredictions_PIA_UXB')(h) }) },
    { ids: ['msh'], run: async h => ({ msh: await ovh('485b93c6-6cba-45a1-964f-c1d0a1770c8e', 4429603, 'PublicAccess_MLPredictions_PIA_MSH')(h) }) },
    { ids: ['sl'], run: async h => {
      const [[w, tot, tbs, tr, los]] = await pbi(h, '6578', '26f6551d-2364-4585-8a5f-ad33a0c90d8f', 3722107, 'PBI RP_EDWaittimeClock_Avg30Days',
        [['S', 'CurWaitMinutes'], ['S', 'CurTotalPatients'], ['S', 'CurTobeSeen'], ['S', 'CurBeingTreated'], ['S', 'CurLOSNonAdmitHours']]);
      let up = null;
      try { up = (await pbi(h, '6578', '26f6551d-2364-4585-8a5f-ad33a0c90d8f', 3722107, 'PBI RP_EDWaittimeClock_Avg30Days', [['C', 'LoadDateTime']]))[0][0]; } catch (e) {}
      return { sl: { wait: w, label: w + ' min', waiting: tbs, inED: tot, treated: tr, losHours: los, updatedText: wall(up) } };
    } },
    { ids: ['lho', 'lhb', 'lhpp', 'lhap'], run: async h => {
      const rows = await pbi(h, 'ea73', 'b063407e-4c2e-48b6-b9fa-b9fd16f62d3c', 490536, 'EpicEmailImport',
        [['C', 'Site'], ['M', 'AvgWait'], ['M', 'PercentileWait'], ['M', 'WaitingRoom'], ['M', 'TotalPts'], ['M', 'DataDate'], ['M', 'CombinedTotalWait']]);
      const map = { LHO: 'lho', LHB: 'lhb', LHPP: 'lhpp', LHAP: 'lhap' }, out = {};
      for (const [site, avg, pct, wr, tot, dd, comb] of rows) {
        const id = map[site]; if (!id) continue;
        // the clock shows CombinedTotalWait ("X to Y"); use it, falling back to the raw measures
        const parts = String(comb || '').split(/\bto\b/i);
        const lo = mins(parts[0]) ?? mins(avg), hi = (parts[1] ? mins(parts[1]) : null) ?? mins(pct);
        out[id] = { wait: lo, lo, hi, hiPlus: /more/i.test(comb || ''), label: String(comb || '').replace(/\s+/g, ' '), waiting: wr, inED: tot, updatedText: dd };
      }
      return out;
    } },
    { ids: ['hhgeo', 'hhmil', 'hhoak'], run: async h => {
      // Halton Healthcare: server-rendered page, one clock block per hospital
      const t = await h.get('https://www.haltonhealthcare.on.ca/emergency-department', {});
      const up = (t.match(/Last Updated:\s*([^<]+)/) || [])[1];
      const map = { georgetown: 'hhgeo', milton: 'hhmil', oakville: 'hhoak' }, res = {};
      const fm = w => w < 60 ? w + ' min' : Math.floor(w / 60) + ' h ' + (w % 60) + ' min';
      for (const m of t.matchAll(/<span class="location">[\s\S]*?<strong[^>]*>\s*([^<]+?)\s*<\/strong>[\s\S]*?<span class="wait-time">[\s\S]*?<strong[^>]*>\s*([^<]+?)\s*<\/strong>/g)) {
        const id = map[m[1].trim().toLowerCase()]; if (!id) continue;
        const hh = m[2].match(/(\d+)\s*Hour/i), mm = m[2].match(/(\d+)\s*Minute/i);
        if (!hh && !mm) continue;
        const w = (hh ? +hh[1] * 60 : 0) + (mm ? +mm[1] : 0);
        res[id] = { wait: w, label: fm(w), updatedText: up ? up.trim() : null };
      }
      if (!Object.keys(res).length) throw new Error('Halton page layout changed');
      return res;
    } },
    { ids: ['ab-ach','ab-fmc','ab-plc','ab-rgh','ab-shck','ab-shc','ab-dgh','ab-fsch','ab-gn','ab-leduc','ab-misc','ab-nechc','ab-rah','ab-stollery','ab-strath','ab-sturgeon','ab-uah','ab-westview','ab-rdrh','ab-chinook','ab-mhrh','ab-gprh','ab-nlrhc'], run: async h => {
      // Alberta Health Services: the wait-time page's own JSON, one request for the whole province
      const j = JSON.parse(await h.get('https://www.albertahealthservices.ca/Webapps/WaitTimes/api/waittimes/en', {}));
      const idOf = { "Alberta Children's Hospital": 'ab-ach', 'Foothills Medical Centre': 'ab-fmc', 'Peter Lougheed Centre': 'ab-plc', 'Rockyview General Hospital': 'ab-rgh', 'Children\'s emergency': 'ab-shck', 'Adult emergency': 'ab-shc', 'Devon General Hospital': 'ab-dgh', 'Fort Sask Community Hospital': 'ab-fsch', 'Grey Nuns Community Hospital': 'ab-gn', 'Leduc Community Hospital': 'ab-leduc', 'Misericordia Community Hospital': 'ab-misc', 'Northeast Community Health Centre': 'ab-nechc', 'Royal Alexandra Hospital': 'ab-rah', "Stollery Children's Hospital": 'ab-stollery', 'Strathcona Community Hospital': 'ab-strath', 'Sturgeon Community Hospital': 'ab-sturgeon', 'University of Alberta Hospital': 'ab-uah', 'WestView Health Centre': 'ab-westview', 'Red Deer Regional Hospital': 'ab-rdrh', 'Chinook Regional Hospital': 'ab-chinook', 'Medicine Hat Regional Hospital': 'ab-mhrh', 'Grande Prairie Regional Hospital': 'ab-gprh', 'Northern Lights Regional Health Centre': 'ab-nlrhc' };
      const fm = w => w < 60 ? w + ' min' : Math.floor(w / 60) + ' h ' + (w % 60) + ' min';
      const res = {};
      for (const city of Object.values(j)) for (const e of (city.Emergency || [])) {
        const names = String(e.Name).split('[;]'), waits = String(e.WaitTime).split('[;]'), splits = e.SplitFacility ? String(e.SplitFacility).split('[;]') : [];
        names.forEach((n, i) => {
          const id = idOf[splits[i] || n.trim()]; if (!id) return;
          const m = String(waits[i] || '').match(/(\d+)\s*hr\s*(\d+)\s*min/i); if (!m) return;
          const w = +m[1] * 60 + +m[2];
          res[id] = { wait: w, label: fm(w), updatedText: null };
        });
      }
      if (!Object.keys(res).length) throw new Error('Alberta feed layout changed');
      return res;
    } },
    { ids: ['rmh'], run: async h => {
      const j = JSON.parse(await h.get('https://rmh-predict.oculys.com/api/WaitTimes/?clientId=RMH&siteId=RMH', {}));
      const s = j.sites[0];
      if (s.isDown) throw new Error(s.downtimeMessage || 'clock offline');
      const est = s.estimatedWaitTime, cap = s.maxRoundHours || 6;
      return { rmh: { wait: Math.round(est * 60), label: est >= cap ? cap + '+ hrs' : (Math.round(est * 2) / 2) + ' hrs', waiting: s.patientsWaiting, treated: s.patientsInTreatment, inED: s.totalPatients, updatedText: local(Date.parse(s.lastUpdate)) } };
    } }
  ];

  async function collect(http, onPart, want) {
    const h = {}, errs = {};
    // strictly one request at a time, 3-5 s apart (see pace), in a shuffled order
    const p = paced(http), list = SOURCES.filter(s => !want || s.ids.some(i => want.has(i))).sort(() => Math.random() - 0.5);
    for (const s of list) {
      try { Object.assign(h, await s.run(p)); onPart && onPart(h, errs); }
      catch (e) { for (const id of s.ids) errs[id] = String(e && e.message || e).slice(0, 300); onPart && onPart(h, errs); }
    }
    return { at: Date.now(), h, errs };
  }
  return { collect, mins };
})();

if (typeof module !== 'undefined') module.exports = window.ERCOL;
