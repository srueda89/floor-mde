import re,sys
p='arriendos.html'; s=open(p,encoding='utf-8').read()
def rep(old,new,cnt=1):
    global s
    n=s.count(old)
    if n!=cnt: sys.exit(f'FALLA ({n}x): {old[:70]}')
    s=s.replace(old,new)
# 1) slider de precio mínimo en la barra rápida + chips de filtros activos
rep('<label class="qf"><span class="ql">Precio total máx.',
    '<label class="qf"><span class="ql">Precio total mín. <output id="oPrecioMin"></output></span><input type="range" id="qPrecioMin" min="0" max="5000000" step="100000" value="0"></label>\n      <label class="qf"><span class="ql">Precio total máx.')
rep('<section class="panel" id="panel"','<div class="act" id="act" hidden></div>\n  <section class="panel" id="panel"')
# 2) casilla Airbnb
rep('<label class="fld chk"><input type="checkbox" id="cDud"> Ocultar "ubicación dudosa"</label>',
    '<label class="fld chk"><input type="checkbox" id="cDud"> Ocultar "ubicación dudosa"</label>\n      <label class="fld chk"><input type="checkbox" id="cAirbnb"> Incluir Airbnb (mes de prueba)</label>')
# CSS de chips activos
rep('.zones{display:grid','.act{display:flex;flex-wrap:wrap;gap:6px;align-items:center}\n.act button{border:1px solid var(--accent);background:var(--accent-soft);color:var(--accent);border-radius:999px;padding:3px 10px;font-size:12.5px}\n.act .clr{border-color:var(--line);background:var(--panel);color:var(--muted)}\n.zones{display:grid')
# 3) estado: zonas múltiples
rep('const feat=new Set();','const feat=new Set(),ZS=new Set();\nconst FIL_LS=\'arriendos-filtros-v1\';')
# ids: agregar nuevos controles
rep("const ids=['q','orden','sZona',","const ids=['q','orden','sZona','qPrecioMin','cAirbnb',")
# zonas: clic alterna (multi)
old=re.search(r"\$\('zones'\)\.addEventListener\('click',e=>\{const b=e\.target\.closest\('\.zone'\);if\(!b\)return;\$\('sZona'\)\.value=\$\('sZona'\)\.value===b\.dataset\.z\?'':b\.dataset\.z;apply\(\)\}\);",s)
if not old: sys.exit('FALLA zones click')
s=s.replace(old.group(0),"$('zones').addEventListener('click',e=>{const b=e.target.closest('.zone');if(!b)return;const z=b.dataset.z;ZS.has(z)?ZS.delete(z):ZS.add(z);$('sZona').value=ZS.size===1?[...ZS][0]:'';apply()});\n  $('sZona').addEventListener('change',()=>{ZS.clear();if($('sZona').value)ZS.add($('sZona').value)});")
# test: zona multi + precio mín + airbnb
rep("  if(v('sZona')&&(x.z||'')!==v('sZona'))return false;",
    "  if(ZS.size&&!ZS.has(x.z||'Sin zona'))return false;\n  if(x.f==='airbnb'&&!$('cAirbnb').checked)return false;\n  const qpm=+$('qPrecioMin').value;if(qpm>0&&(x.T||0)<qpm)return false;")
rep("document.querySelectorAll('.zone').forEach(b=>b.classList.toggle('on',b.dataset.z===$('sZona').value));",
    "document.querySelectorAll('.zone').forEach(b=>b.classList.toggle('on',ZS.has(b.dataset.z)));\n  if(ZS.size>1)nf++;\n  $('nF').textContent=nf?`(${nf})`:'';renderAct();saveF();")
# sliders rápidos
rep("['qPrecio','qArea','qDist','qMin'].forEach(","['qPrecioMin','qPrecio','qArea','qDist','qMin'].forEach(")
rep("  const pv=+$('qPrecio').value,","  const pmv=+$('qPrecioMin').value;$('oPrecioMin').textContent=pmv>0?mill(pmv):'sin mínimo';\n  const pv=+$('qPrecio').value,")
# reset limpia zonas
rep("function resetF(){setTimeout(quickOut);","function resetF(){setTimeout(quickOut);ZS.clear();")
# restaurar filtros guardados antes del primer apply
rep("  setupMap();legend();apply();","  loadF();\n  setupMap();legend();apply();")
# funciones nuevas (antes de quickOut)
rep("function quickOut(){",r"""function labOf(el){const q=el.closest('.qf');if(q)return q.querySelector('.ql').childNodes[0].textContent.trim();const l=el.closest('label');if(l)return (l.childNodes[0].textContent||l.textContent).trim().replace(/\s+/g,' ');const f=el.closest('.fld');return f?f.firstElementChild.textContent.trim():el.id}
function valOf(el){if(el.type==='checkbox')return '';if(el.tagName==='SELECT')return el.options[el.selectedIndex].text.replace(/\s*\(\d+\)$/,'');const o=el.closest('.qf')?.querySelector('output');return o?o.textContent:fmt.format(+el.value)||el.value}
function renderAct(){const out=[];
  ids.forEach(id=>{if(id==='orden'||id==='sZona')return;const el=$(id);const cur=el.type==='checkbox'?el.checked:el.value;if(cur===DEF[id])return;
    const t=id==='q'?`Busca: “${el.value}”`:(el.type==='checkbox'?labOf(el).replace(/^Incluir avisos sin área o sin minutos$/,'Sin avisos incompletos'):`${labOf(el)}: ${valOf(el)}`);out.push(`<button type="button" data-id="${id}">${esc(t)} ✕</button>`)});
  [...ZS].forEach(z=>out.push(`<button type="button" data-z="${esc(z)}">Zona: ${esc(z)} ✕</button>`));
  [...feat].forEach(f=>out.push(`<button type="button" data-f="${esc(f)}">${esc(f)} ✕</button>`));
  const a=$('act');a.hidden=!out.length;a.innerHTML=out.length?out.join('')+'<button type="button" class="clr" data-all="1">Quitar todo</button>':''}
function saveF(){try{const v={};ids.forEach(id=>{const el=$(id);v[id]=el.type==='checkbox'?el.checked:el.value});localStorage.setItem(FIL_LS,JSON.stringify({v,f:[...feat],z:[...ZS],vista}))}catch(e){}}
function loadF(){let o;try{o=JSON.parse(localStorage.getItem(FIL_LS)||'null')}catch(e){}if(!o)return;
  Object.entries(o.v||{}).forEach(([id,val])=>{const el=$(id);if(!el)return;if(el.type==='checkbox')el.checked=!!val;else if(el.tagName!=='SELECT'||[...el.options].some(op=>op.value===val))el.value=val});
  (o.f||[]).forEach(f=>{const b=document.querySelector(`.fc[data-f="${CSS.escape(f)}"]`);if(b){feat.add(f);b.classList.add('on')}});
  (o.z||[]).forEach(z=>ZS.add(z));quickOut()}
function quickOut(){""")
# clic en chips activos (listener en init, junto a limpiar)
rep("  $('limpiar').addEventListener('click',()=>{resetF();apply()});",
    "  $('limpiar').addEventListener('click',()=>{resetF();apply()});\n  $('act').addEventListener('click',e=>{const b=e.target.closest('button');if(!b)return;\n    if(b.dataset.all){resetF();apply();return}\n    if(b.dataset.z){ZS.delete(b.dataset.z);$('sZona').value=ZS.size===1?[...ZS][0]:''}\n    else if(b.dataset.f){feat.delete(b.dataset.f);document.querySelectorAll('.fc').forEach(x=>x.classList.toggle('on',feat.has(x.dataset.f)))}\n    else{const el=$(b.dataset.id);if(el.type==='checkbox')el.checked=DEF[b.dataset.id];else el.value=DEF[b.dataset.id];quickOut()}\n    document.querySelectorAll('.pre.on').forEach(x=>x.classList.remove('on'));apply()});")
open(p,'w',encoding='utf-8').write(s); print('ok',len(s))
