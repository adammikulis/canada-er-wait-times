import json, re, sys

src = open('orig.html', encoding='utf-8').read()
existing = json.load(open('existing.json', encoding='utf-8'))

# ---------- registry ----------
EXCLUDE_NAMES = {  # fetched by the geocoder but not hospital EDs
    'Passport Health St. Catharines Travel Clinic', 'Arnprior Chiropractic Health Centre',
}
rows = []
for line in open('photon_rows.txt', encoding='utf-8'):
    line = line.strip()
    if not line:
        continue
    n, c, la, lo = line.split('|')
    rows.append((n, c, float(la), float(lo)))

RENAME = {
    'Windsor Regional H.': 'Windsor Regional Hospital - Ouellette Campus',
    'Victoria Hospital & Children\'s H.': 'Victoria Hospital (LHSC)',
    'University H.': 'University Hospital (LHSC)',
    "St. Joseph's H.": "St. Joseph's Hospital (London)",
    'Hôpital Glengarry Memorial H.': 'Glengarry Memorial Hospital',
    'Welland H.': 'Welland Hospital (Niagara Health)',
    'Notre Dame H.': 'Notre-Dame Hospital',
    'Montfort H.': 'Montfort Hospital',
}
def clean(n):
    if n in RENAME:
        return RENAME[n]
    if n.endswith(' H.'):
        return n[:-3] + ' Hospital'
    return n

HALTON = {  # id, wait page
    'Oakville Trafalgar Memorial H.': 'hhoak',
    'Milton District H.': 'hhmil',
    'Georgetown H.': 'hhgeo',
}
HALTON_URL = 'https://www.haltonhealthcare.on.ca/emergency-department'

def slug(s):
    return re.sub(r'[^a-z0-9]+', '-', s.lower()).strip('-')

reg = []
used = {h['id'] for h in existing}
for h in existing:
    e = {'id': h['id'], 'n': h['n'], 't': h['t'], 'a': h['a'], 'la': h['la'], 'lo': h['lo'], 'u': h['u']}
    if h.get('beds'): e['beds'] = h['beds']
    if h.get('bs'): e['bs'] = h['bs']
    if h.get('none'): e['none'] = 1
    reg.append(e)

for n, c, la, lo in rows:
    if n in EXCLUDE_NAMES:
        continue
    name = clean(n)
    if n in HALTON:
        rid = HALTON[n]
        reg.append({'id': rid, 'n': name, 't': c, 'a': c, 'la': la, 'lo': lo, 'u': HALTON_URL})
        continue
    rid = slug(name + ' ' + c)[:40]
    k = 2
    base = rid
    while rid in used:
        rid = base + str(k); k += 1
    used.add(rid)
    reg.append({'id': rid, 'n': name, 't': c, 'a': c, 'la': la, 'lo': lo, 'unk': 1})


# ---------- street addresses (Ontario general hospital locations dataset, data.ontario.ca) + newly placed hospitals ----------
ADDR = {}
for _l in open('addr.txt', encoding='utf-8'):
    _i, _a = _l.rstrip('\n').split('|', 1); ADDR[int(_i)] = _a
for _i, _r in enumerate(reg):
    if _i in ADDR: _r['a'] = ADDR[_i]
NEWPLACED = [
 ('Humber River Health - Hennick Humber Hospital', 'Toronto', '1235 Wilson Avenue, Toronto M3M 0B2', 43.72317, -79.48942),
 ('Niagara Health - Marotta Family Hospital', 'St. Catharines', '1200 Fourth Avenue, St. Catharines L2S 0A9', 43.15330, -79.27891),
 ('Walkerton Hospital (South Bruce Grey Health Centre)', 'Walkerton', '21 McGivern Street West, Walkerton N0G 2V0', 44.12217, -81.15314),
 ('Four Counties Health Services', 'Newbury', '1824 Concession Drive, Newbury N0L 1Z0', 42.68330, -81.78909),
 ('Chatham-Kent Health Alliance - Wallaceburg Site', 'Wallaceburg', '25 Margaret Avenue, Wallaceburg N8A 2A7', 42.59858, -82.36689),
 ('North Shore Health Network - Thessalon Site', 'Thessalon', '135 Dawson Street, Thessalon P0R 1L0', 46.26293, -83.56243),
]
for _n, _c, _a, _la, _lo in NEWPLACED:
    _rid = slug(_n + ' ' + _c)[:40]
    assert _rid not in {r['id'] for r in reg}
    reg.append({'id': _rid, 'n': _n, 't': _c, 'a': _a, 'la': _la, 'lo': _lo, 'unk': 1})

# ---------- Alberta (AHS publishes one JSON for the province; emergency departments only, no urgent care) ----------
AB_NONE = {'ab-innis', 'ab-lacombe'}   # AHS lists these but says "Wait times unavailable"
for _l in open('alberta.txt', encoding='utf-8'):
    _id, _n, _c, _la, _lo, _a, _fid, _kids = _l.rstrip('\n').split('|')
    _r = {'id': _id, 'n': _n, 't': _c, 'a': _a, 'la': float(_la), 'lo': float(_lo), 'p': 'Alberta',
          'u': 'https://www.albertahealthservices.ca/findhealth/facility.aspx?id=' + _fid + '&locale=en'}
    if _kids == '1': _r['kids'] = 1
    if _id in AB_NONE: _r['none'] = 1
    reg.append(_r)

ids = [r['id'] for r in reg]
assert len(ids) == len(set(ids)), 'duplicate ids'
# guard against near-duplicate coordinates (same site listed twice)
for i, a in enumerate(reg):
    for b in reg[i + 1:]:
        if abs(a['la'] - b['la']) < 0.002 and abs(a['lo'] - b['lo']) < 0.002:
            print('NEAR-DUP', a['n'], '|', b['n'])
json.dump(reg, open('registry.json', 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
print('registry', len(reg), 'bytes', len(json.dumps(reg, ensure_ascii=False, separators=(',', ':'))))

# ---------- page edits ----------
out = src
def rep(old, new, count=1):
    global out
    assert out.count(old) == count, ('expected %d got %d for: %s' % (count, out.count(old), old[:80]))
    out = out.replace(old, new)

# title / header
rep('<title>ER Waits near Peterborough</title>', '<title>Ontario ER wait board</title>')
rep('<span class="tab">ER wait board · Peterborough region</span>', '<span class="tab">ER wait board · Ontario</span>')
rep("Loading the region's emergency departments…", "Loading Ontario's emergency departments…")

# radius options
rep('<option value="90">Within 1 h 30</option><option value="120">Within 2 h</option><option value="999">Show all</option>',
    '<option value="60">Within 1 h</option><option value="90" selected>Within 1 h 30</option><option value="120">Within 2 h</option><option value="180">Within 3 h</option><option value="240">Within 4 h</option>')

# notes
rep('<ul class="notes">\n      <li>Waits are each hospital',
    '<ul class="notes">\n      <li><b>Before you rely on a number here, open the hospital\'s own page from the row\'s link and confirm the time there.</b> This board copies what each hospital posts; it can be out of date or wrong.</li>\n      <li>Waits are each hospital')
rep('Ross Memorial posts a model estimate that it caps at "6+ hrs" and describes as the longest wait to expect.',
    'Ross Memorial posts a model estimate that it caps at "6+ hrs" and describes as the longest wait to expect. Halton Healthcare (Georgetown, Milton, Oakville) posts an estimated time to see a physician.')
rep('<li>Campbellford, Trenton, Belleville, Picton, Bancroft, Haliburton, Orillia and the Scarborough sites publish no live clock, so they are listed by drive time only.</li>',
    '<li>“No live clock” means the hospital\'s page was checked and shows none (Campbellford, Trenton, Belleville, Picton, Bancroft, Haliburton, Orillia and the Scarborough sites). “Not yet checked” means nobody has looked for a clock yet, so that hospital may or may not publish one. Both kinds are listed by drive time only.</li>\n      <li>The hospital list comes from the ERstat hospital index (names only) with coordinates from OpenStreetMap. It can include emergency departments that are closed or on reduced hours, and it may miss some; check with the hospital before driving.</li>')

# registry replaces H + LL
a = out.index('const H=[')
b = out.index('const $=s=>')
newblock = ('const RV=1; // registry version: saved drive times are recomputed when this changes\n'
            'const H=' + json.dumps(reg, ensure_ascii=False, separators=(',', ':')) + ';\n'
            'const LL=Object.fromEntries(H.map(h=>[h.id,[h.la,h.lo]]));\n'
            'const hav=(a,b,c,d)=>{const r=Math.PI/180,x=Math.sin((c-a)*r/2)**2+Math.cos(a*r)*Math.cos(c*r)*Math.sin((d-b)*r/2)**2;return 12742*Math.asin(Math.sqrt(x))};\n'
            'const hu=r=>r.u||("https://www.google.com/search?q="+encodeURIComponent(r.n+" "+r.t+" emergency wait times"));\n')
out = out[:a] + newblock + out[b:]

# links & labels
rep('const lnk=r=>` · <a class="live" href="${esc(r.u)}" target="_blank" rel="noopener">${r.none?\'Hospital site\':\'Live wait page\'} ↗</a>`;',
    'const lnk=r=>` · <a class="live" href="${esc(hu(r))}" target="_blank" rel="noopener">${!r.u?\'Find its wait page\':(r.none?\'Hospital site\':\'Live wait page\')} ↗</a>`;')
rep("<div class=\"tot\">—<small>${r.none?'no live clock':'feed unavailable'}</small></div>",
    "<div class=\"tot\">—<small>${r.none?'no live clock':r.unk?'not yet checked':'feed unavailable'}</small></div>")
rep("${esc(L.label||(r.none?'No live clock':'—'))}", "${esc(L.label||(r.none?'No live clock':r.unk?'Not yet checked':'—'))}")
rep('<td><a href="${esc(r.u)}">Hospital page</a></td>', '<td><a href="${esc(hu(r))}">${r.u?\'Hospital page\':\'Find its wait page\'}</a></td>')
rep('<a href="${esc(h.u)}">Hospital\'s wait page</a>', '<a href="${esc(hu(h))}">${h.u?"Hospital\'s wait page":"Find its wait page"}</a>')

# radius filter: only hospitals that have a drive time within the radius (or live data when no location yet)
rep("}).filter(r=>r.dr==null||r.dr<=R);",
    "}).filter(r=>st.home?(r.dr!=null&&r.dr<=R):!!r.L);")
# stale-routing notice
rep("const orow=st.open&&document.getElementById('h-'+st.open);",
    "if(st.home&&((st.home.maxMin||0)<R||st.home.rv!==RV))$('#board').insertAdjacentHTML('afterbegin','<li class=\"empty\">Drive times for this radius have not been calculated yet. They refresh when the desktop app is running (press “Start live updates”).</li>');\n  const orow=st.open&&document.getElementById('h-'+st.open);")

# collector: Halton source and 'want' filter
rep("    { ids: ['rmh'], run: async h => {",
    """    { ids: ['hhgeo', 'hhmil', 'hhoak'], run: async h => {
      // Halton Healthcare: server-rendered page, one clock block per hospital
      const t = await h.get('https://www.haltonhealthcare.on.ca/emergency-department', {});
      const up = (t.match(/Last Updated:\\s*([^<]+)/) || [])[1];
      const map = { georgetown: 'hhgeo', milton: 'hhmil', oakville: 'hhoak' }, res = {};
      const fm = w => w < 60 ? w + ' min' : Math.floor(w / 60) + ' h ' + (w % 60) + ' min';
      for (const m of t.matchAll(/<span class="location">[\\s\\S]*?<strong[^>]*>\\s*([^<]+?)\\s*<\\/strong>[\\s\\S]*?<span class="wait-time">[\\s\\S]*?<strong[^>]*>\\s*([^<]+?)\\s*<\\/strong>/g)) {
        const id = map[m[1].trim().toLowerCase()]; if (!id) continue;
        const hh = m[2].match(/(\\d+)\\s*Hour/i), mm = m[2].match(/(\\d+)\\s*Minute/i);
        if (!hh && !mm) continue;
        const w = (hh ? +hh[1] * 60 : 0) + (mm ? +mm[1] : 0);
        res[id] = { wait: w, label: fm(w), updatedText: up ? up.trim() : null };
      }
      if (!Object.keys(res).length) throw new Error('Halton page layout changed');
      return res;
    } },
    { ids: ['rmh'], run: async h => {""")
rep("    { ids: ['rmh'], run: async h => {",
    """    { ids: ['ab-ach','ab-fmc','ab-plc','ab-rgh','ab-shck','ab-shc','ab-dgh','ab-fsch','ab-gn','ab-leduc','ab-misc','ab-nechc','ab-rah','ab-stollery','ab-strath','ab-sturgeon','ab-uah','ab-westview','ab-rdrh','ab-chinook','ab-mhrh','ab-gprh','ab-nlrhc'], run: async h => {
      // Alberta Health Services: the wait-time page's own JSON, one request for the whole province
      const j = JSON.parse(await h.get('https://www.albertahealthservices.ca/Webapps/WaitTimes/api/waittimes/en', {}));
      const idOf = { "Alberta Children's Hospital": 'ab-ach', 'Foothills Medical Centre': 'ab-fmc', 'Peter Lougheed Centre': 'ab-plc', 'Rockyview General Hospital': 'ab-rgh', 'Children\\'s emergency': 'ab-shck', 'Adult emergency': 'ab-shc', 'Devon General Hospital': 'ab-dgh', 'Fort Sask Community Hospital': 'ab-fsch', 'Grey Nuns Community Hospital': 'ab-gn', 'Leduc Community Hospital': 'ab-leduc', 'Misericordia Community Hospital': 'ab-misc', 'Northeast Community Health Centre': 'ab-nechc', 'Royal Alexandra Hospital': 'ab-rah', "Stollery Children's Hospital": 'ab-stollery', 'Strathcona Community Hospital': 'ab-strath', 'Sturgeon Community Hospital': 'ab-sturgeon', 'University of Alberta Hospital': 'ab-uah', 'WestView Health Centre': 'ab-westview', 'Red Deer Regional Hospital': 'ab-rdrh', 'Chinook Regional Hospital': 'ab-chinook', 'Medicine Hat Regional Hospital': 'ab-mhrh', 'Grande Prairie Regional Hospital': 'ab-gprh', 'Northern Lights Regional Health Centre': 'ab-nlrhc' };
      const fm = w => w < 60 ? w + ' min' : Math.floor(w / 60) + ' h ' + (w % 60) + ' min';
      const res = {};
      for (const city of Object.values(j)) for (const e of (city.Emergency || [])) {
        const names = String(e.Name).split('[;]'), waits = String(e.WaitTime).split('[;]'), splits = e.SplitFacility ? String(e.SplitFacility).split('[;]') : [];
        names.forEach((n, i) => {
          const id = idOf[splits[i] || n.trim()]; if (!id) return;
          const m = String(waits[i] || '').match(/(\\d+)\\s*hr\\s*(\\d+)\\s*min/i); if (!m) return;
          const w = +m[1] * 60 + +m[2];
          res[id] = { wait: w, label: fm(w), updatedText: null };
        });
      }
      if (!Object.keys(res).length) throw new Error('Alberta feed layout changed');
      return res;
    } },
    { ids: ['rmh'], run: async h => {""")
rep("async function collect(http, onPart) {", "async function collect(http, onPart, want) {")
rep("list = SOURCES.slice().sort(() => Math.random() - 0.5);",
    "list = SOURCES.filter(s => !want || s.ids.some(i => want.has(i))).sort(() => Math.random() - 0.5);")

# home loading: keep a promise so start() can wait for it
rep("if(homeRef)homeRef.get().then(d=>{if(d.exists)setHome(d.data())}).catch(()=>{});",
    "const homeP=homeRef?homeRef.get().then(d=>{if(d.exists)setHome(d.data())}).catch(()=>{}):Promise.resolve();")

# tick: fetch only hospitals inside the radius
rep("const prev=st.snap;const s=await ERCOL.collect(http,(h,errs)=>{st.snap={at:Date.now(),h:{...(prev&&prev.h||{}),...h},errs};render()},want);".replace(',want)', ')'),
    "const R=+$('#radius').value,want=new Set(H.filter(h=>!h.none&&!h.unk&&drive(h)!=null&&drive(h)<=R).map(h=>h.id));\n      if(!want.size){$('#status').lastChild.textContent=st.home?'No hospital with a live clock is inside this radius.':'Set your location to start fetching nearby hospitals.';return}\n      const prev=st.snap;const s=await ERCOL.collect(http,(h,errs)=>{st.snap={at:Date.now(),h:{...(prev&&prev.h||{}),...h},errs};render()},want);")

# routing: chunked OSRM table over nearby hospitals only
a = out.index("const saveHome=async f=>{")
b = out.index("$('#addrSave').onclick=()=>saveHome();")
newsave = r"""const table=async(f,R)=>{
      // straight line can never beat the road, so 120 km/h bounds which hospitals could be inside R minutes
      const c=H.filter(h=>hav(f.lat,f.lon,h.la,h.lo)<=R/60*120);
      const v={label:f.label,lat:f.lat,lon:f.lon,drive:{},km:{},at:Date.now(),rv:RV,maxMin:R};
      for(let i=0;i<c.length;i+=90){const ch=c.slice(i,i+90);
        const pts=[[f.lon,f.lat],...ch.map(h=>[h.lo,h.la])].map(p=>p.join(',')).join(';');
        const r=JSON.parse(await http.get('https://router.project-osrm.org/table/v1/driving/'+pts+'?sources=0&annotations=duration,distance',{}));
        if(r.code!=='Ok')throw new Error('Routing failed: '+r.code+(r.message?' ('+r.message+')':''));
        ch.forEach((h,k)=>{const d=r.durations[0][k+1],km=r.distances[0][k+1];if(d!=null)v.drive[h.id]=Math.round(d/60);if(km!=null)v.km[h.id]=Math.round(km/100)/10});
        if(i+90<c.length)await new Promise(z=>setTimeout(z,2000))}
      if(!Object.keys(v.drive).length)throw new Error('No road route found from that address');
      return v};
    const keepHome=v=>{setHome(v);try{localStorage.setItem('erhome',JSON.stringify(v))}catch(e){}if(homeRef)return homeRef.set(v).catch(()=>{})};
    const saveHome=async f=>{const btn=$('#addrSave');if(!f){if(!sugg.length)await lookup($('#addr').value.trim());f=sugg[Math.max(sel,0)]}
      if(!f){$('#status').lastChild.textContent='No match. Keep typing and pick a suggestion.';return}
      sugg=[];showS();$('#addr').value=f.label;btn.disabled=true;btn.textContent='Routing…';
      try{const v=await table(f,+$('#radius').value);
        await keepHome(v);
        $('#status').lastChild.textContent=`Location set: ${f.label}. Road distances to ${Object.keys(v.km).length} hospitals.`;
        tick();
      }catch(e){$('#status').lastChild.textContent=e.message||String(e)}finally{btn.disabled=false;btn.textContent='Set'}};
    const reroute=async()=>{const R=+$('#radius').value;if(!st.home||!st.started)return;if((st.home.maxMin||0)>=R&&st.home.rv===RV)return;
      try{await keepHome(await table({label:st.home.label,lat:st.home.lat,lon:st.home.lon},R))}catch(e){$('#status').lastChild.textContent=e.message||String(e)}};
    $('#radius').addEventListener('change',async()=>{await reroute();tick()});
    """
out = out[:a] + newsave + out[b:]

# start(): wait for the saved location, refresh routing if needed, then fetch
rep("const start=()=>{if(st.started)return;st.started=1;",
    "const start=async()=>{if(st.started)return;st.started=1;")
rep("$('#install').textContent='';tick();const loop=",
    "$('#install').textContent='';await Promise.race([homeP,new Promise(z=>setTimeout(z,8000))]);await reroute();tick();const loop=")

# ---------- header declutter + corner refresh ----------
rep('<span class="tab">ER wait board · Ontario</span>\n  <h1 id="title">',
    '<div class="topbar"><span class="tab">ER wait board · Ontario</span><span class="upd"><span id="updAge"></span><button id="refresh" type="button" class="ico" title="Refresh now" aria-label="Refresh now" hidden><svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 12a9 9 0 1 1-2.64-6.36"/><path d="M21 3v6h-6"/></svg></button></span></div>\n  <h1 id="title">')
rep('  <p class="lede" id="lede">Each hospital\'s own published wait-time feed plus driving time from your location, ranked by how soon you would see a doctor.</p>\n', '<p class="lede" id="lede"></p>\n')
rep('    <button id="refresh" hidden>Refresh now</button>\n', '')
rep('.status{font-size:13px;color:var(--mute);margin-top:10px;',
    '.topbar{display:flex;justify-content:space-between;align-items:center;gap:12px;margin-bottom:14px}.topbar .tab{margin-bottom:0}.upd{display:flex;align-items:center;gap:8px;font-size:13px;color:var(--mute)}button.ico{display:inline-flex;align-items:center;justify-content:center;width:44px;padding:0;border-radius:50%}button.ico:disabled{opacity:.5;cursor:default}button.ico.spin svg{animation:rot 1s linear infinite}@keyframes rot{to{transform:rotate(360deg)}}.legend{margin:6px 0 0!important}.lede:empty{display:none}.lede{font-size:15px!important}.status{font-size:13px;color:var(--mute);margin-top:6px;')
# status line: short; age goes top right
old_start = s_idx = None
rep("el.innerHTML=`<span class=\"dot ${cls}\"></span><span>${st.mode==='app'?'Live from the hospitals':'Snapshot saved by the desktop app'} · ${n} feeds · fetched ${age<1?'just now':age+' min ago'} (${esc(new Date(s.at).toLocaleTimeString([], {hour:'numeric',minute:'2-digit'}))})${st.mode==='app'?' · checks every 15 min, one hospital at a time':''}${st.saveErr?' · could not save the shared copy ('+esc(st.saveErr)+')':''}</span>`;",
    "el.innerHTML=`<span class=\"dot ${cls}\"></span><span>${st.mode==='app'?'Live from the hospitals':'Saved snapshot'} · ${n} feeds${st.saveErr?' · could not save the shared copy ('+esc(st.saveErr)+')':''}</span>`;\n  const ua=$('#updAge');if(ua){ua.textContent='Updated '+(age<1?'just now':age+' min ago');ua.title=new Date(s.at).toLocaleTimeString([], {hour:'numeric',minute:'2-digit'})+' · checks every 15 min, one hospital at a time'}")
rep("b.disabled=true;b.textContent='Refreshing…';tick().finally(()=>{b.textContent='Refresh now';setTimeout(()=>b.disabled=false,3*60000)})",
    "b.disabled=true;b.classList.add('spin');tick().finally(()=>{b.classList.remove('spin');setTimeout(()=>b.disabled=false,3*60000)})")

# ---------- per-user snapshots (everyone can save their own; the shared copy stays owner-only) ----------
rep("const homeRef=db&&uid?db.doc('data/users/'+uid+'/home'):null;",
    "const homeRef=db&&uid?db.doc('data/users/'+uid+'/home'):null;const mine=db&&uid?db.doc('data/users/'+uid+'/snap'):null;")
rep("  if(ref){const to=setTimeout(",
    "  if(mine)mine.onSnapshot(d=>{if(st.started||!d.exists)return;const v=d.data();if(v&&v.h){st.mineLoaded=1;st.snap=v;if(st.mode!=='app-wait')st.mode='db';render();status()}},()=>{});\n  if(ref){const to=setTimeout(")
rep("ref.onSnapshot(d=>{if(!d.metadata.fromCache)clearTimeout(to);if(st.started)return;",
    "ref.onSnapshot(d=>{if(!d.metadata.fromCache)clearTimeout(to);if(st.started||st.mineLoaded)return;")
rep("if(ref&&Object.keys(s.h).length&&(j!==lastSaved||Date.now()-lastAt>15*60000)){await ref.set(s).then(()=>{lastSaved=j;lastAt=Date.now()}).catch(e=>{st.saveErr=(e&&e.code)||'error'})}",
    "if((mine||ref)&&Object.keys(s.h).length&&(j!==lastSaved||Date.now()-lastAt>15*60000)){let ok=false;if(mine)ok=await mine.set(s).then(()=>true).catch(e=>{st.saveErr=(e&&e.code)||'error';return false});if(ok)st.saveErr='';if(ref)await ref.set(s).then(()=>{ok=true}).catch(()=>{});if(ok){lastSaved=j;lastAt=Date.now()}}")
rep("${st.saveErr?' · could not save the shared copy ('+esc(st.saveErr)+')':''}","${st.saveErr?' · could not save your copy ('+esc(st.saveErr)+')':''}")

# ---------- location search: Ontario-wide, and town-only automatically when no street address is typed ----------
rep("const photon=async t=>{const j=JSON.parse(await http.get('https://photon.komoot.io/api/?q='+encodeURIComponent(t)+'&limit=6&lat=44.3&lon=-78.3&bbox=-81,43.2,-76,45.8',{}));\n      return (j.features||[]).filter(f=>f.properties.countrycode==='CA')",
    "const STREET=/\\d|\\S\\s+(street|st|avenue|ave|road|rd|drive|dr|crescent|cres|boulevard|blvd|lane|ln|line|court|ct|way|highway|hwy|trail|trl|concession|circle|cir|place|pl|terrace|parkway|pkwy)\\b\\.?/i;\n"
    "    const townOnly=t=>!STREET.test(t);\n"
    "    const photon=async t=>{const tw=townOnly(t);const j=JSON.parse(await http.get('https://photon.komoot.io/api/?q='+encodeURIComponent(t)+'&limit='+(tw?10:6)+(tw?'&osm_tag=place':'')+'&bbox=-95.2,41.6,-74.3,56.9',{}));\n"
    "      return (j.features||[]).filter(f=>f.properties.countrycode==='CA'&&f.properties.state==='Ontario'&&(!tw||['city','town','village','hamlet','suburb','neighbourhood','municipality'].includes(f.properties.osm_value)))")
rep("city:'Town (routes to its centre)',town:'Town (routes to its centre)',village:'Village (routes to its centre)'",
    "city:'Town only: drives from the town centre, no street saved',town:'Town only: drives from the town centre, no street saved',village:'Village only: drives from the village centre, no street saved'")
rep("$('#addr').placeholder='Address, a street and town, or a town'","$('#addr').placeholder='Your town (or a street address)'")
rep('placeholder="Address, a street and town, or a town"','placeholder="Your town (or a street address)"')

# ---------- shorter headline, quiet status line ----------
rep("$('#title').textContent=sort==='total'?`Shortest ${ret?'round trip':'travel + wait'} right now: ${best.t}`:`Seen by a doctor soonest: ${best.t}`;\n    $('#lede').textContent=`${best.n}: ${fmt(best.dr)} drive plus a posted wait of ${best.L.label}${sort==='total'?tail(best):''}, about ${fmt(key(best))}${sort==='total'?' in total':' until you are seen'+(ret?` (${fmt(best.total)} including the drive home)`:'')}. ${n?`Next: ${n.t}, about ${fmt(key(n))}.`:''}`;}",
    "$('#title').textContent=(sort==='total'?(ret?'Shortest round trip: ':'Shortest travel + wait: '):'Seen soonest: ')+best.t+' · about '+fmt(key(best));\n    $('#lede').textContent=`${fmt(best.dr)} drive + ${best.L.label} wait${sort==='total'?tail(best):''}`;}")
rep("el.innerHTML=`<span class=\"dot ${cls}\"></span><span>${st.mode==='app'?'Live from the hospitals':'Saved snapshot'} · ${n} feeds${st.saveErr?' · could not save your copy ('+esc(st.saveErr)+')':''}</span>`;",
    "el.innerHTML=`<span class=\"dot ${cls}\"></span><span>${st.mode==='app'?'Live from the hospitals':'Saved snapshot'} · ${n} feeds${st.saveErr?' · could not save your copy ('+esc(st.saveErr)+')':''}</span>`;el.classList.toggle('ok',!st.saveErr&&cls!=='stale');")
rep(".legend{margin:6px 0 0!important}", ".legend{margin:6px 0 0!important}.status.ok{display:none}")
rep("['radius','sort','ret'].forEach(k=>$('#'+k).addEventListener('change'",
    "new MutationObserver(()=>{const e=$('#status');if(!/^(Live from|Saved snapshot)/.test(e.textContent))e.classList.remove('ok')}).observe($('#status'),{childList:true,characterData:true,subtree:true});\n['radius','sort','ret'].forEach(k=>$('#'+k).addEventListener('change'")

# ---------- Canada-wide search + first-use disclaimer ----------
rep("&bbox=-95.2,41.6,-74.3,56.9',{}));", "&bbox=-141.1,41.6,-52.5,83.2',{}));")
rep("f.properties.countrycode==='CA'&&f.properties.state==='Ontario'&&(!tw", "f.properties.countrycode==='CA'&&(!tw")
rep("<option value=\"240\">Within 4 h</option>", "<option value=\"240\">Within 4 h</option><option value=\"300\">Within 5 h</option><option value=\"360\">Within 6 h</option>")
rep("h.n+', '+h.a+', Ontario')", "h.n+', '+h.a+', '+(h.p||'Ontario'))")
rep("<title>Ontario ER wait board</title>", "<title>Canada ER Wait Times</title>")
rep('<span class="tab">ER wait board · Ontario</span>', '<span class="tab">Canada ER Wait Times</span>')
rep("Loading Ontario's emergency departments…", "Loading emergency departments…")
rep("|| '<li class=\"empty\">No hospitals inside this radius.</li>'" if False else "||'<li class=\"empty\">No hospitals inside this radius.</li>'",
    "||'<li class=\"empty\">No hospitals in this list inside this radius. Coverage so far: Ontario. Try a larger radius.</li>'")
rep(".legend{margin:6px 0 0!important}",
    ".legend{margin:6px 0 0!important}.gate{position:fixed;inset:0;z-index:50;background:rgba(20,20,20,.72);display:flex;align-items:center;justify-content:center;padding:16px}.gate[hidden]{display:none}.gate .box{background:var(--bg);color:var(--ink);max-width:520px;width:100%;padding:24px;border-top:6px solid var(--red);max-height:90vh;overflow:auto}.gate h2{margin:0 0 10px}.gate p{margin:0 0 12px;line-height:1.45}.gate button{width:100%;background:var(--red);color:#fff;border-color:var(--red)}")
rep("<body>\n",
    "<body>\n"
    "<div class=\"gate\" id=\"gate\" role=\"dialog\" aria-modal=\"true\" aria-labelledby=\"gateT\" hidden><div class=\"box\"><h2 id=\"gateT\">Before you use this board</h2>"
    "<p>Wait times and drive times shown here may be inaccurate or out of date. Wait times are copied from each hospital's own posting; drive times are estimates without traffic.</p>"
    "<p><b>Before you leave, check the hospital's own page for its current wait, and check the drive time and route yourself.</b></p>"
    "<p>Posted waits do not apply to an emergency. If it is an emergency, call 911.</p>"
    "<button id=\"gateOk\" type=\"button\">I understand</button></div></div>\n")
# gate logic: show unless accepted (localStorage now; private per-user db doc when available)
rep("render();status();setInterval(status,30000);",
    "render();status();setInterval(status,30000);\n"
    "const ACK='erack1';let ackDone=false;const gate=$('#gate');\n"
    "try{ackDone=localStorage.getItem(ACK)==='1'}catch(e){}\n"
    "gate.hidden=ackDone;if(!ackDone)setTimeout(()=>$('#gateOk').focus(),0);\n"
    "window.__ackSave=null;\n"
    "$('#gateOk').onclick=()=>{ackDone=true;gate.hidden=true;try{localStorage.setItem(ACK,'1')}catch(e){}if(window.__ackSave)window.__ackSave()};")
rep("const mine=db&&uid?db.doc('data/users/'+uid+'/snap'):null;",
    "const mine=db&&uid?db.doc('data/users/'+uid+'/snap'):null;const ackRef=db&&uid?db.doc('data/users/'+uid+'/ack'):null;\n"
    "  if(ackRef){window.__ackSave=()=>ackRef.set({v:1,at:Date.now()}).catch(()=>{});ackRef.get().then(d=>{if(d.exists&&d.data().v>=1&&!gate.hidden){gate.hidden=true;try{localStorage.setItem(ACK,'1')}catch(e){}}}).catch(()=>{})}")

# ---------- Alberta notes ----------
rep("Halton Healthcare (Georgetown, Milton, Oakville) posts an estimated time to see a physician.",
    "Halton Healthcare (Georgetown, Milton, Oakville) posts an estimated time to see a physician. Alberta Health Services (Calgary and area, Edmonton and area, Red Deer, Lethbridge, Medicine Hat, Grande Prairie, Fort McMurray) posts an estimate of the time from triage to seeing a physician for the average patient; it says the figure is for information only and can change at once. The Alberta feed has no per-hospital update time, so those rows show \\u2014 under the hospital's update.")
rep("(Campbellford, Trenton, Belleville, Picton, Bancroft, Haliburton, Orillia and the Scarborough sites)",
    "(Campbellford, Trenton, Belleville, Picton, Bancroft, Haliburton, Orillia and the Scarborough sites in Ontario; Innisfail and Lacombe in Alberta, which Alberta Health Services lists as \\u201cWait times unavailable\\u201d)")
rep("Coverage so far: Ontario.","Coverage so far: Ontario and Alberta.")

# ---------- one-line small print ----------
rep("</main>", "</main>\n<footer class=\"fine\">Waits and drive times may be inaccurate. Check the hospital's own page and your route before you leave. Emergency: call 911.</footer>")
rep(".legend{margin:6px 0 0!important}", ".legend{margin:6px 0 0!important}.fine{text-align:center;color:var(--mute);font-size:clamp(7px,2.05vw,12px);white-space:nowrap;overflow:hidden;padding:4px 8px 18px}")

open('index.html', 'w', encoding='utf-8').write(out)
print('index.html', len(out))
