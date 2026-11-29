# Builds the public static page (GitHub Pages) from the generated artifact index.html:
# same board, but data comes from waits.json on the same site and everything runs in the browser.
import re, sys
s = open('index.html', encoding='utf-8').read()

def sub(old, new, count=1):
    global s
    assert s.count(old) == count, (s.count(old), old[:90])
    s = s.replace(old, new)

# 1. take the reusable search/routing block out of the desktop-only branch
a = s.index("    let sugg=[],sel=-1,seq=0,tmr;")
b = s.index("    const start=async()=>{")
block = s[a:b]
block = block.replace("if(!st.started){msg('Press “Start live updates” first: address search runs through the desktop app.');return}", "")
assert 'Start live updates' not in block

# 2. replace the whole async block with a browser-only one
i = s.index("(async()=>{\n  const desktop=await claude.use('desktop')")
j = s.index("})();\n}\n</script>")
web = """(async()=>{
  st.started=1;st.mode='web';
  $('#addr').disabled=false;$('#addrSave').disabled=false;$('#addr').placeholder='Your town (or a street address)';
  const http={get:async u=>{const r=await fetch(u);if(!r.ok)throw new Error('HTTP '+r.status);return r.text()}};
  st.http=http;
  st.tile=(z,x,y)=>{const n=2**z;if(y<0||y>=n)return Promise.resolve(null);x=((x%n)+n)%n;return Promise.resolve('https://tile.openstreetmap.org/'+z+'/'+x+'/'+y+'.png')};
  const homeRef=null;
  let busy=false;
  const tick=async()=>{if(busy)return;busy=true;try{
    const r=await fetch('waits.json',{cache:'no-store'});if(!r.ok)throw new Error('HTTP '+r.status);
    const d=await r.json();if(!d||!d.h)throw new Error('unexpected file');st.snap=d;render();status();
  }catch(e){$('#status').classList.remove('ok');$('#status').lastChild.textContent='Could not load the latest waits: '+(e.message||e)}finally{busy=false}};
""" + block + """
  $('#refresh').hidden=false;$('#refresh').onclick=()=>{const b=$('#refresh');b.disabled=true;b.classList.add('spin');tick().finally(()=>{b.classList.remove('spin');setTimeout(()=>b.disabled=false,60000)})};
  await reroute();tick();setInterval(tick,5*60000);
"""
s = s[:i] + web + s[j:]

# 3. wording for a page that reads one collected file
sub("${st.mode==='app'?'Live from the hospitals':'Saved snapshot'}", "Collected from the hospitals' own pages")
sub("'No snapshot yet. Live data comes from the desktop app version of this page.'", "'Loading the latest waits…'")
s = s.replace("${st.mode==='app'?'Fetching hospital feeds…':st.mode==='app-wait'?'Press “Start live updates” to let the app fetch the hospital feeds.':", "${")
# 4. drop the artifact manifest, add source link in the notes
s = re.sub(r'<script type="application/json" id="claude-artifacts-manifest">[^<]*</script>\n', '', s)
sub("/^(Live from|Saved snapshot)/", "/^(Collected from|Could not load)/") if False else None
s = s.replace("^(Live from|Saved snapshot)", "^(Collected from)")
sub("</ul>\n  </section>", "<li>Data is collected every 9 to 15 minutes from each hospital's own public page and published as one file. Code and sources: <a href=\"https://github.com/adammikulis/canada-er-wait-times\">github.com/adammikulis/canada-er-wait-times</a>.</li>\n    </ul>\n  </section>") if s.count("</ul>\n  </section>")==1 else None

# 5. "use my current location" button next to Set (browser asks for permission; coordinates are rounded to about 1 km before use)
sub('<button id="addrSave" type="button">Set</button>',
    '<button id="addrSave" type="button">Set</button><button id="locate" type="button" class="ico sq" title="Use my current location" aria-label="Use my current location"><svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="7"/><circle cx="12" cy="12" r="2.5" fill="currentColor"/><path d="M12 1v4M12 19v4M1 12h4M19 12h4"/></svg></button>')
sub(".status.ok{display:none}", ".status.ok{display:none}button.ico.sq{border-radius:0}")
sub("  $('#refresh').hidden=false;$('#refresh').onclick=",
    """  const locBtn=$('#locate');
  if(!navigator.geolocation)locBtn.hidden=true;
  locBtn.onclick=()=>{locBtn.disabled=true;$('#status').classList.remove('ok');$('#status').lastChild.textContent='Waiting for your browser to share your location…';
    navigator.geolocation.getCurrentPosition(p=>{locBtn.disabled=false;
      const r=x=>Math.round(x*100)/100;  // about 1 km: only this rounded point is used for routing and saved on this device
      saveHome({label:'My current location (approx.)',lat:r(p.coords.latitude),lon:r(p.coords.longitude)})},
    e=>{locBtn.disabled=false;$('#status').lastChild.textContent=e.code===1?'Location permission was declined. Type your town instead.':e.code===3?'Finding your location timed out. Type your town instead.':'Your browser could not find your location. Type your town instead.'},
    {enableHighAccuracy:false,timeout:15000,maximumAge:300000})};
  $('#refresh').hidden=false;$('#refresh').onclick=""")

s=s.replace('Drive times for this radius have not been calculated yet. They refresh when the desktop app is running (press “Start live updates”).','Calculating drive times for this radius…')
open('web.html', 'w', encoding='utf-8').write(s)
print('web.html', len(s))
