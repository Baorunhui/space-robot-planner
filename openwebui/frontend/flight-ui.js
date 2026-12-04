(() => {
  'use strict';
  const API = `${location.protocol}//${location.hostname}:5000/ui`;
  const icons = {
    status:'<svg viewBox="0 0 24 24"><path d="M4 19v-6m5 6V8m5 11V4m5 15v-9"/><path d="M3 19h18"/></svg>',
    knowledge:'<svg viewBox="0 0 24 24"><ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v6c0 1.7 3.6 3 8 3s8-1.3 8-3V5M4 11v6c0 1.7 3.6 3 8 3s8-1.3 8-3v-6"/></svg>',
    constraints:'<svg viewBox="0 0 24 24"><path d="M4 6h10m4 0h2M4 12h3m4 0h9M4 18h8m4 0h4"/><circle cx="16" cy="6" r="2"/><circle cx="9" cy="12" r="2"/><circle cx="14" cy="18" r="2"/></svg>',
    commands:'<svg viewBox="0 0 24 24"><path d="M8 6h12M8 12h12M8 18h12"/><path d="m3 6 1 1 2-2m-3 7 1 1 2-2m-3 7 1 1 2-2"/></svg>',
    results:'<svg viewBox="0 0 24 24"><path d="M6 3h9l4 4v14H6z"/><path d="M14 3v5h5M9 13h7m-7 4h7"/></svg>',
    acceptance:'<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><path d="m8 12 2.5 2.5L16.5 8"/></svg>'
  };
  const meta = {
    status:['系统状态','后端、模型与向量服务状态'], knowledge:['知识库','来源、规模、索引及只读检索'],
    constraints:['约束配置','任务规划采用的资源与窗口参数'], commands:['指令配置','原子事件及其实际指令展开'],
    results:['规划结果','最近生成的实际指令文件'], acceptance:['验收测评','四项指标、题库与逐项测试结果']
  };
  let statusCache=null, current=null;
  const esc = value => String(value ?? '').replace(/[&<>'"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;',"'":'&#39;','"':'&quot;'}[c]));
  const fmt = n => new Intl.NumberFormat('zh-CN').format(Number(n||0));
  const bytes = n => { let x=Number(n||0),u=['B','KB','MB','GB']; let i=0; while(x>=1024&&i<3){x/=1024;i++;} return `${x.toFixed(i?1:0)} ${u[i]}`; };
  const token = () => localStorage.getItem('token');
  async function api(path, options={}) {
    const headers={'Authorization':`Bearer ${token()}`,'Content-Type':'application/json',...(options.headers||{})};
    const response=await fetch(API+path,{...options,headers});
    let data={}; try{data=await response.json();}catch{}
    if(!response.ok) throw new Error(data.error||data.detail||`HTTP ${response.status}`);
    return data;
  }
  function toast(message){const el=document.createElement('div');el.className='fc-toast';el.textContent=message;document.body.append(el);setTimeout(()=>el.remove(),2300);}
  function init(){
    if(document.getElementById('flight-console-rail')) return;
    const rail=document.createElement('aside');rail.id='flight-console-rail';rail.innerHTML=Object.entries(meta).map(([id,v],i)=>`${i===1?'<div class="fc-rail-sep"></div>':''}<button class="fc-rail-btn" data-page="${id}" aria-label="${v[0]}" title="${v[0]}">${icons[id]}</button>`).join('');
    const tip=document.createElement('div');tip.id='flight-console-tip';
    const panel=document.createElement('main');panel.id='flight-console';
    document.body.append(rail,tip,panel);
    rail.addEventListener('click',e=>{const b=e.target.closest('[data-page]');if(b)open(b.dataset.page);});
    rail.addEventListener('mouseover',e=>{const b=e.target.closest('[data-page]');if(b)showTip(b);}); rail.addEventListener('mouseleave',()=>tip.classList.remove('fc-visible'));
    setInterval(visibility,1200);visibility();
    if(location.pathname.startsWith('/flight/')) open(location.pathname.split('/')[2]||'status',false);
  }
  function visibility(){document.getElementById('flight-console-rail')?.classList.toggle('fc-visible',!!token());}
  async function showTip(button){
    const tip=document.getElementById('flight-console-tip'); const p=button.dataset.page; const r=button.getBoundingClientRect();
    tip.style.top=`${Math.max(12,r.top-40)}px`; tip.innerHTML=`<div class="fc-tip-title">${meta[p][0]}</div><div class="fc-note">${meta[p][1]}</div>`;tip.classList.add('fc-visible');
    if(!statusCache){try{statusCache=await api('/status');}catch{return;}}
    if(p==='status') tip.innerHTML+=`<div class="fc-tip-row"><span>任务规划服务</span><b class="fc-ok"><i class="fc-dot"></i>在线</b></div><div class="fc-tip-row"><span>知识向量索引</span><b>${fmt(statusCache.rag.points)} 条</b></div><div class="fc-tip-row"><span>语言模型</span><b>${esc(statusCache.llm.name)}</b></div>`;
    if(p==='knowledge') tip.innerHTML+=`<div class="fc-tip-row"><span>向量服务</span><b class="${statusCache.rag.status==='online'?'fc-ok':'fc-off'}">${statusCache.rag.status==='online'?'可检索':'不可用'}</b></div>`;
  }
  function shell(page,body){const [title,subtitle]=meta[page];return `<div class="fc-shell"><header class="fc-header"><div class="fc-heading"><button class="fc-back" data-close aria-label="返回对话">←</button><div class="fc-title"><h1>${title}</h1><p>${subtitle}</p></div></div><span class="fc-badge">空间机器人智能辅助系统</span></header><div id="fc-body">${body}</div></div>`;}
  async function open(page,push=true){
    if(!meta[page])page='status';current=page;document.querySelectorAll('.fc-rail-btn').forEach(b=>b.classList.toggle('fc-active',b.dataset.page===page));
    const panel=document.getElementById('flight-console');panel.innerHTML=shell(page,'<div class="fc-loading">正在读取系统数据…</div>');panel.classList.add('fc-open');
    panel.querySelector('[data-close]').onclick=close;if(push)history.pushState({flight:page},'',`/flight/${page}`);
    try{await render(page);}catch(e){document.getElementById('fc-body').innerHTML=`<div class="fc-error">${esc(e.message)}</div>`;}
  }
  function close(){document.getElementById('flight-console').classList.remove('fc-open');document.querySelectorAll('.fc-rail-btn').forEach(b=>b.classList.remove('fc-active'));if(location.pathname.startsWith('/flight/'))history.pushState({},'','/');current=null;}
  window.addEventListener('popstate',()=>location.pathname.startsWith('/flight/')?open(location.pathname.split('/')[2],false):close());
  async function render(page){if(page==='status')return statusPage();if(page==='knowledge')return knowledgePage();if(page==='constraints')return constraintsPage();if(page==='commands')return commandsPage();if(page==='acceptance')return acceptancePage();return resultsPage();}
  async function acceptancePage(){
    const d=await api('/acceptance'),pct=x=>`${(100*Number(x||0)).toFixed(1)}%`,mark=x=>x?'<span class="fc-pass">通过</span>':'<span class="fc-fail">未通过</span>';
    const cards=[
      ['规划文档纠错',pct(d.document.accuracy),'≥ 90%',d.document.passed,`${d.document.correct}/${d.document.total_errors} 项`],
      ['知识库检索',pct(d.rag.top3_accuracy),'≥ 70%',d.rag.passed,`Top-3 ${d.rag.top3_correct}/${d.rag.queries}`],
      ['指令生成时延',`${Number(d.latency.seconds_per_command).toFixed(3)} s`,'< 1 s/条',d.latency.passed,`${d.latency.total_commands} 条实际指令`],
      ['多类型约束',`${d.constraints.verified_types.length} 类`,'≥ 3 类',d.constraints.passed,`${d.constraints.passed_cases}/${d.constraints.case_count} 用例`]
    ];
    const failed=d.rag.details.filter(x=>!x.top3);
    document.getElementById('fc-body').innerHTML=`<div class="fc-acceptance-head"><div><span class="fc-kicker">成果验收实测</span><h2>${d.all_passed?'四项指标全部达到验收门槛':'存在未达标指标'}</h2><p>标准答案在测试前固定，纠错采用精确字符串评分，检索采用无来源过滤的全库 Top-3。</p></div><div class="fc-seal ${d.all_passed?'fc-seal-pass':'fc-seal-fail'}">${d.all_passed?'PASS':'CHECK'}</div></div>
      <div class="fc-acceptance-grid">${cards.map(x=>`<section class="fc-metric-card"><div class="fc-card-title">${x[0]}${mark(x[3])}</div><div class="fc-big-number">${x[1]}</div><div class="fc-threshold">验收门槛 ${x[2]} · ${x[4]}</div><div class="fc-meter"><i style="width:${x[3]?'100':'45'}%"></i></div></section>`).join('')}</div>
      <div class="fc-grid"><section class="fc-card fc-wide"><div class="fc-card-title">规划文档纠错分文档结果</div><div class="fc-doc-bars">${d.document.documents.map(x=>`<div><span>样本 ${x.document}</span><i><b style="width:${100*x.accuracy}%"></b></i><strong>${x.correct}/${x.errors}</strong></div>`).join('')}</div></section>
      <section class="fc-card"><div class="fc-card-title">检索题库组成</div>${Object.entries(d.rag.source_counts).map(([k,v])=>`<div class="fc-status"><strong>${esc(k)}</strong><span>${v} 题</span></div>`).join('')}</section>
      <section class="fc-card fc-full"><div class="fc-card-title">检索未命中项（完整保留）</div>${failed.length?`<div class="fc-table-wrap"><table class="fc-table"><thead><tr><th>题号</th><th>检索需求</th><th>预期文档</th><th>Top-3返回</th></tr></thead><tbody>${failed.map(x=>`<tr><td>${x.number}</td><td>${esc(x.query)}</td><td>${esc(x.expected)}</td><td>${esc(x.returned.join('；'))}</td></tr>`).join('')}</tbody></table></div>`:'<div class="fc-empty">全部命中</div>'}</section>
      <section class="fc-card fc-full"><div class="fc-card-title">约束校核覆盖</div><div class="fc-pills">${d.constraints.verified_types.map(x=>`<span class="fc-pill">${esc(x)}</span>`).join('')}</div><div class="fc-case-grid">${d.constraints.details.map(x=>`<div><strong>${esc(x.name)}</strong><span>${esc(x.category)}</span>${mark(x.passed)}</div>`).join('')}</div></section>
      <section class="fc-card fc-full"><div class="fc-card-title">测试文件</div><div class="fc-actions">${d.downloads.map(x=>`<a class="fc-btn fc-download" href="${esc(x.url)}">下载${esc(x.name)}</a>`).join('')}</div></section></div>`;
  }
  async function statusPage(){const d=await api('/status');statusCache=d;document.getElementById('fc-body').innerHTML=`<div class="fc-grid">
    <section class="fc-card"><div class="fc-card-title">任务规划服务<span class="fc-ok">● 运行中</span></div><div class="fc-metric">在线</div><div class="fc-sub">业务逻辑与确定性约束校核</div></section>
    <section class="fc-card"><div class="fc-card-title">知识向量索引<span class="${d.rag.status==='online'?'fc-ok':'fc-off'}">● ${d.rag.status==='online'?'可用':'离线'}</span></div><div class="fc-metric">${fmt(d.rag.points)}</div><div class="fc-sub">${esc(d.rag.collection||'尚未建立集合')}</div></section>
    <section class="fc-card"><div class="fc-card-title">系统配置<span class="fc-ok">● 已持久化</span></div><div class="fc-metric">有效</div><div class="fc-sub">约束默认值与指令配置已加载</div></section>
    <section class="fc-card fc-wide"><div class="fc-card-title">服务组成</div>
      <div class="fc-status"><strong>大语言模型</strong><span>${esc(d.llm.name)} · ${esc(d.llm.endpoint)}</span></div>
      <div class="fc-status"><strong>向量检索与重排模型</strong><span>${d.local_models.status==='available'?'本机模型已加载':'未检测到本机模型'}</span></div>
      <div class="fc-status"><strong>知识检索服务</strong><span class="${d.rag.status==='online'?'fc-ok':'fc-off'}">${d.rag.status==='online'?'运行正常':'服务不可用'}</span></div>
      <div class="fc-status"><strong>更新时间</strong><span>${esc(d.updated_at)}</span></div></section>
    <section class="fc-card"><div class="fc-card-title">工作方式</div><p class="fc-note">自然语言任务首先检索任务知识，再生成候选原子事件；确定性规则引擎完成时间、能源、算力、光照、地形、容量和运动部件校核，最后展开实际指令。</p></section></div>`;}
  async function knowledgePage(){const d=await api('/knowledge/summary');document.getElementById('fc-body').innerHTML=`<div class="fc-grid">
    <section class="fc-card"><div class="fc-card-title">文档总量</div><div class="fc-metric">${fmt(d.totals.documents)}</div><div class="fc-sub">来自 ${d.sources.length} 类知识来源</div></section>
    <section class="fc-card"><div class="fc-card-title">知识切片</div><div class="fc-metric">${fmt(d.totals.chunks)}</div><div class="fc-sub">用于语义召回与重排</div></section>
    <section class="fc-card"><div class="fc-card-title">向量索引</div><div class="fc-metric">${bytes(d.storage.index_bytes)}</div><div class="fc-sub"><span class="fc-badge">只读</span> 网页端不修改生产语料</div></section>
    <section class="fc-card fc-full"><div class="fc-card-title">数据来源与用途</div><div class="fc-table-wrap"><table class="fc-table"><thead><tr><th>来源</th><th>定位</th><th>文档</th><th>切片</th><th>文本规模</th></tr></thead><tbody>${d.sources.map(s=>`<tr><td><span class="fc-source">${esc(s.name)}</span></td><td>${esc(s.purpose)}</td><td>${fmt(s.documents)}</td><td>${fmt(s.chunks)}</td><td>${fmt(s.characters)} 字符</td></tr>`).join('')}</tbody></table></div></section>
    <section class="fc-card fc-full"><div class="fc-card-title">只读语义检索</div><form id="fc-search" class="fc-toolbar"><input class="fc-input fc-grow" name="query" placeholder="例如：月球车机械臂采样前应检查哪些约束？"><button class="fc-btn">检索知识库</button></form><div id="fc-search-results" class="fc-note">检索结果将展示来源、章节、相关性和命中片段。</div></section>
    <section class="fc-card fc-full"><div class="fc-card-title">入库文档示例</div><div class="fc-table-wrap"><table class="fc-table"><thead><tr><th>文档标识</th><th>来源</th><th>标题</th><th>切片</th></tr></thead><tbody>${d.recent_documents.slice(0,12).map(x=>`<tr><td>${esc(x.document_id)}</td><td><span class="fc-source">${esc(x.source)}</span></td><td>${x.url?`<a class="fc-link" href="${esc(x.url)}" target="_blank">${esc(x.title)}</a>`:esc(x.title)}</td><td>${fmt(x.chunks)}</td></tr>`).join('')}</tbody></table></div></section></div>`;
    document.getElementById('fc-search').onsubmit=searchKnowledge;}
  async function searchKnowledge(e){e.preventDefault();const form=e.currentTarget,button=form.querySelector('button'),out=document.getElementById('fc-search-results');button.disabled=true;out.innerHTML='<div class="fc-loading">正在执行语义召回与重排…</div>';try{const d=await api('/knowledge/search',{method:'POST',body:JSON.stringify({query:new FormData(form).get('query'),top_k:5})});out.innerHTML=`<div class="fc-results">${(d.results||[]).map((r,i)=>`<article class="fc-result"><div class="fc-event-head"><h3>${i+1}. ${esc(r.title||r.document_id)}</h3><span class="fc-score">重排 ${Number(r.rerank_score||0).toFixed(3)}</span></div><p>${esc(r.text)}</p><div class="fc-sub">${esc(r.source)} · ${esc(r.section||'正文')}</div></article>`).join('')||'<div class="fc-empty">没有匹配结果</div>'}</div>`;}catch(err){out.innerHTML=`<div class="fc-error">${esc(err.message)}</div>`;}finally{button.disabled=false;}}
  const constraintIcons={
    energy:'<svg viewBox="0 0 24 24"><path d="M13 2 5 14h7l-1 8 8-12h-7z"/></svg>',
    compute:'<svg viewBox="0 0 24 24"><rect x="6" y="6" width="12" height="12" rx="2"/><path d="M9 1v5m6-5v5M9 18v5m6-5v5M1 9h5m12 0h5M1 15h5m12 0h5"/></svg>',
    light:'<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M19 5l-1.5 1.5m-11 11L5 19"/></svg>',
    radio:'<svg viewBox="0 0 24 24"><path d="M5 19 19 5M8 19h8M12 15v4"/><path d="M15 4a5 5 0 0 1 5 5M15 8a1 1 0 0 1 1 1"/></svg>',
    terrain:'<svg viewBox="0 0 24 24"><path d="m3 6 6-3 6 3 6-3v15l-6 3-6-3-6 3zM9 3v15m6-12v15"/></svg>'
  };
  function rangeControl(key,item){const step=Number.isInteger(item.value)?1:.1;return `<div class="fc-range-control"><div class="fc-range-meta"><label for="c-${key}">${esc(item.label)}</label><span class="fc-range-value"><input data-number="${key}" type="number" value="${item.value}" min="${item.min}" max="${item.max}" step="${step}"> ${esc(item.unit)}</span></div><div class="fc-range-row"><input id="c-${key}" class="fc-range" name="${key}" type="range" value="${item.value}" min="${item.min}" max="${item.max}" step="${step}"><small>${item.min}—${item.max}</small></div></div>`;}
  function constraintCard(icon,title,subtitle,keys,items,extra=''){return `<section class="fc-constraint-card"><div class="fc-section-head"><span class="fc-section-icon">${constraintIcons[icon]}</span><div><h2>${title}</h2><p>${subtitle}</p></div></div><div class="fc-control-stack">${keys.map(k=>rangeControl(k,items[k])).join('')}</div>${extra}</section>`;}
  function cellKey(cell){return `${cell[0]},${cell[1]}`;}
  function renderTerrain(){
    const t=window.__flightTerrain,blocked=new Set(t.blocked.map(cellKey)),arm=new Set(t.arm_forbidden.map(cellKey)),start=cellKey(t.start),target=cellKey(t.target);
    const grid=document.getElementById('fc-terrain-grid');if(!grid)return;
    grid.innerHTML=Array.from({length:100},(_,i)=>{const x=i%10,y=Math.floor(i/10),key=`${x},${y}`;let cls=blocked.has(key)?'fc-blocked':arm.has(key)?'fc-arm-zone':key===start?'fc-start':key===target?'fc-target':'';return `<button type="button" class="fc-terrain-cell ${cls}" data-cell="${key}" title="(${x}, ${y})"></button>`;}).join('');
    document.getElementById('fc-blocked-count').textContent=t.blocked.length;document.getElementById('fc-arm-count').textContent=t.arm_forbidden.length;document.getElementById('fc-start-cell').textContent=`(${t.start.join(', ')})`;document.getElementById('fc-target-cell').textContent=`(${t.target.join(', ')})`;
  }
  function paintTerrain(key){
    const t=window.__flightTerrain,cell=key.split(',').map(Number),same=x=>cellKey(x)===key,mode=window.__terrainMode;
    t.blocked=t.blocked.filter(x=>!same(x));t.arm_forbidden=t.arm_forbidden.filter(x=>!same(x));
    if(mode==='blocked'&&(same(t.start)||same(t.target))){toast('起点或目标格不能设为不可通行');return;}
    if(mode==='arm'&&same(t.start)){toast('起点必须允许机械臂工作');return;}
    if(mode==='blocked')t.blocked.push(cell);else if(mode==='arm')t.arm_forbidden.push(cell);else if(mode==='start')t.start=cell;else if(mode==='target')t.target=cell;
    renderTerrain();
  }
  async function constraintsPage(){
    const d=await api('/config/constraints');window.__flightTerrain=JSON.parse(JSON.stringify(d.terrain));window.__terrainMode='blocked';
    const resourceExtra=`<div class="fc-mini-stats"><div class="fc-mini-stat"><span>并行预算</span><strong>${d.items.compute_capacity.value} 点</strong></div><div class="fc-mini-stat"><span>样品仓</span><strong>${d.items.sample_capacity.value} 份</strong></div><div class="fc-mini-stat"><span>数据仓</span><strong>${d.items.data_capacity.value} 单元</strong></div></div>`;
    document.getElementById('fc-body').innerHTML=`<form id="fc-constraints"><div class="fc-constraint-layout">
      ${constraintCard('energy','能源约束','统一查看初始储能、容量上限和安全余量',['initial_energy','energy_capacity','energy_floor'],d.items)}
      ${constraintCard('compute','资源与容量','任务并发计算以及样品、数据存储上限',['compute_capacity','sample_capacity','data_capacity'],d.items,resourceExtra)}
      ${constraintCard('light','光照约束','光照充能能力与光学任务最低太阳高度角',['solar_charge_per_min','min_sun_altitude_deg'],d.items)}
      ${constraintCard('radio','通信窗口','每次任务默认允许上行发报的连续时长',['uplink_window_minutes'],d.items,'<p class="fc-note">实际任务仍可注入多段独立测控窗口。</p>')}
      <section class="fc-constraint-card fc-terrain-card"><div class="fc-section-head"><span class="fc-section-icon">${constraintIcons.terrain}</span><div><h2>地形与作业区域</h2><p>10×10 网格；选择一种画笔后直接点击格子设置属性</p></div></div><div class="fc-terrain-body"><div id="fc-terrain-grid" class="fc-terrain-grid"></div><div class="fc-terrain-tools"><div><div class="fc-card-title">网格画笔</div><div class="fc-tool-group"><button type="button" class="fc-tool" data-terrain-mode="clear"><i class="fc-swatch" style="--swatch:var(--fc-panel)"></i>可通行</button><button type="button" class="fc-tool fc-selected" data-terrain-mode="blocked"><i class="fc-swatch" style="--swatch:#64748b"></i>不可通行</button><button type="button" class="fc-tool" data-terrain-mode="arm"><i class="fc-swatch" style="--swatch:#f59e0b"></i>机械臂禁入</button><button type="button" class="fc-tool" data-terrain-mode="start"><i class="fc-swatch" style="--swatch:#22c55e"></i>巡视器起点</button><button type="button" class="fc-tool" data-terrain-mode="target"><i class="fc-swatch" style="--swatch:#3b82f6"></i>任务目标</button></div></div><div class="fc-terrain-summary"><div><span>不可通行格</span><strong id="fc-blocked-count">0</strong></div><div><span>机械臂禁入格</span><strong id="fc-arm-count">0</strong></div><div><span>巡视器起点</span><strong id="fc-start-cell">—</strong></div><div><span>任务目标</span><strong id="fc-target-cell">—</strong></div></div><p class="fc-note">路径规划绕开不可通行格；机械臂展开和扫掠不得进入禁入格。起点与目标用于网页任务的默认场景。</p></div></div></section>
    </div><div class="fc-actions"><button type="button" id="fc-reset-constraints" class="fc-btn fc-secondary">恢复全部默认值</button><button class="fc-btn">保存约束配置</button></div></form>`;
    renderTerrain();
    document.querySelectorAll('.fc-range').forEach(input=>input.oninput=()=>{const number=document.querySelector(`[data-number="${input.name}"]`);number.value=input.value;});
    document.querySelectorAll('[data-number]').forEach(input=>input.oninput=()=>{const range=document.querySelector(`[name="${input.dataset.number}"]`);range.value=input.value;});
    document.querySelectorAll('[data-terrain-mode]').forEach(button=>button.onclick=()=>{window.__terrainMode=button.dataset.terrainMode;document.querySelectorAll('[data-terrain-mode]').forEach(x=>x.classList.toggle('fc-selected',x===button));});
    document.getElementById('fc-terrain-grid').onclick=e=>{const cell=e.target.closest('[data-cell]');if(cell)paintTerrain(cell.dataset.cell);};
    document.getElementById('fc-constraints').onsubmit=saveConstraints;document.getElementById('fc-reset-constraints').onclick=resetConstraints;
  }
  async function saveConstraints(e){e.preventDefault();const f=new FormData(e.currentTarget),values={};for(const [k,v] of f)values[k]=Number(v);try{await api('/config/constraints',{method:'PUT',body:JSON.stringify({values})});await api('/config/terrain',{method:'PUT',body:JSON.stringify({terrain:window.__flightTerrain})});statusCache=null;toast('约束与地形配置已保存，将用于后续规划');}catch(err){toast(err.message);}}
  async function resetConstraints(){if(!confirm('恢复全部约束和地形默认值？'))return;await Promise.all([api('/config/constraints',{method:'DELETE'}),api('/config/terrain',{method:'DELETE'})]);toast('已恢复全部默认值');constraintsPage();}

  const deviceDefinitions=[
    {id:'station_arm',name:'空间站机械臂',icon:'🦾',subtitle:'构型转换、捕获、转接与释放',test:v=>v.family==='arm'},
    {id:'rover_drive',name:'巡视器移动底盘',icon:'◈',subtitle:'定位、转向、行驶、导航与停车',names:['rv_localize','rv_turn','rv_drive','rv_nav_to','rv_stop']},
    {id:'rover_arm',name:'巡视器机械臂与采样器',icon:'⌁',subtitle:'目标锁定、对准、采样与入仓',names:['rv_arm_deploy','rv_target_lock','rv_arm_align','rv_sample','rv_store_sample','rv_arm_stow']},
    {id:'payload',name:'科学载荷与观测设备',icon:'◎',subtitle:'载荷供电、指向、成像与探测',names:['payload_power_on','payload_point','cam_expose','probe_measure','payload_power_off']},
    {id:'data',name:'数据存储与下传设备',icon:'▤',subtitle:'数据产品保存与测控下传',names:['data_save','data_downlink']}
  ];
  function deviceFor(event){return deviceDefinitions.find(device=>(device.test&&device.test(event))||(device.names||[]).includes(event.name))||deviceDefinitions[3];}
  function compactEvent(v){return `<article class="fc-compact-event" data-event="${v._index}" data-device="${deviceFor(v).id}" data-search="${esc((v.name+' '+v.codes.flat().join(' ')).toLowerCase())}"><span class="fc-event-name">${esc(v.name)}</span><div class="fc-compact-meta"><span>${v.duration}s</span>${v.energy!==undefined?`<i></i><span>能量 ${v.energy}</span><i></i><span>算力 ${v.compute}</span>`:''}<i></i><span>${v.mode} 类</span><i></i><span>${v.codes.length} 条指令</span></div></article>`;}
  async function commandsPage(){
    const d=await api('/config/commands');const rows=Object.entries(d.families).flatMap(([family,events])=>Object.entries(events).map(([name,v])=>({family,name,...v}))).map((v,i)=>({...v,_index:i}));window.__flightEvents=rows;
    const groups=deviceDefinitions.map((device,index)=>{const events=rows.filter(v=>deviceFor(v).id===device.id);return `<section class="fc-device ${index>0?'fc-collapsed':''}" data-device-group="${device.id}"><button type="button" class="fc-device-toggle" data-device-toggle><span class="fc-device-icon">${device.icon}</span><span class="fc-device-title"><strong>${device.name}</strong><span>${device.subtitle}</span></span><span class="fc-device-count">${events.length} 个原子事件</span><span class="fc-chevron">⌄</span></button><div class="fc-device-body">${events.map(compactEvent).join('')}</div></section>`;}).join('');
    document.getElementById('fc-body').innerHTML=`<div class="fc-command-summary"><div><strong>${deviceDefinitions.length}</strong><br><span>设备类别</span></div><div><strong>${rows.length}</strong><br><span>原子事件</span></div><div><strong>${rows.reduce((n,v)=>n+v.codes.length,0)}</strong><br><span>实际指令模板</span></div><div class="fc-note">按设备组织，点击设备展开；点击原子事件进入编辑窗口。</div></div><div class="fc-toolbar"><input id="fc-command-filter" class="fc-input fc-grow" placeholder="筛选原子事件或实际指令"><select id="fc-device-filter" class="fc-select"><option value="">全部设备</option>${deviceDefinitions.map(x=>`<option value="${x.id}">${x.name}</option>`).join('')}</select></div><div id="fc-events" class="fc-device-list">${groups}</div>`;
    document.getElementById('fc-command-filter').oninput=filterEvents;document.getElementById('fc-device-filter').onchange=filterEvents;
    document.getElementById('fc-events').onclick=e=>{const toggle=e.target.closest('[data-device-toggle]');if(toggle){toggle.closest('.fc-device').classList.toggle('fc-collapsed');return;}const card=e.target.closest('[data-event]');if(card)editEvent(rows[Number(card.dataset.event)]);};
  }
  function filterEvents(){const q=document.getElementById('fc-command-filter').value.toLowerCase(),device=document.getElementById('fc-device-filter').value;document.querySelectorAll('.fc-compact-event').forEach(x=>x.style.display=(!device||x.dataset.device===device)&&x.dataset.search.includes(q)?'':'none');document.querySelectorAll('.fc-device').forEach(group=>{const visible=[...group.querySelectorAll('.fc-compact-event')].filter(x=>x.style.display!=='none').length;group.style.display=visible?'':'none';if(q||device)group.classList.remove('fc-collapsed');});}
  function codeRow(offset='',code=''){return `<div class="fc-code-row"><input class="fc-input" data-code-offset type="number" min="0" value="${esc(offset)}" aria-label="相对秒数"><input class="fc-input" data-code-value value="${esc(code)}" aria-label="实际指令码"><button type="button" class="fc-icon-btn" data-remove-code title="删除">×</button></div>`;}
  function editEvent(v){
    const device=deviceFor(v),modal=document.createElement('div');modal.className='fc-modal';modal.innerHTML=`<div class="fc-dialog fc-command-dialog"><div class="fc-event-head"><div><span class="fc-dialog-device">${device.icon} ${device.name}</span><h2>${esc(v.name)}</h2><p class="fc-note">必需参数：${esc(v.required_params.join('、')||'无')}</p></div><button class="fc-back" data-cancel>×</button></div><form id="fc-event-form"><div class="fc-form-grid"><div class="fc-field"><label>持续时间（秒）</label><input class="fc-input" name="duration" type="number" min="1" max="3600" value="${v.duration}"></div>${v.family==='mission'?`<div class="fc-field"><label>能源消耗</label><input class="fc-input" name="energy" type="number" min="0" max="1000" value="${v.energy}"></div><div class="fc-field"><label>算力占用</label><input class="fc-input" name="compute" type="number" min="0" max="1000" value="${v.compute}"></div>`:''}<div class="fc-field"><label>发报方式</label><select class="fc-select" name="mode">${['Q','R','L','D'].map(x=>`<option ${x===v.mode?'selected':''}>${x}</option>`).join('')}</select></div></div><div class="fc-field" style="margin-top:12px"><div class="fc-event-head"><div><label>实际指令序列</label><small>相对时间从原子事件执行起点计算</small></div><button type="button" class="fc-btn fc-secondary" data-add-code>＋ 添加指令</button></div><div id="fc-code-table" class="fc-code-table">${v.codes.map(x=>codeRow(x[0],x[1])).join('')}</div></div><div class="fc-actions"><button type="button" class="fc-btn fc-secondary" data-reset>恢复该事件默认值</button><button class="fc-btn">保存事件配置</button></div></form></div>`;
    document.body.append(modal);modal.querySelector('[data-cancel]').onclick=()=>modal.remove();modal.onclick=e=>{if(e.target===modal)modal.remove();const remove=e.target.closest('[data-remove-code]');if(remove&&modal.querySelectorAll('.fc-code-row').length>1)remove.closest('.fc-code-row').remove();};modal.querySelector('[data-add-code]').onclick=()=>modal.querySelector('#fc-code-table').insertAdjacentHTML('beforeend',codeRow());
    modal.querySelector('[data-reset]').onclick=async()=>{if(!confirm('恢复这个原子事件的默认配置？'))return;await api(`/config/commands/${v.family}/${encodeURIComponent(v.name)}`,{method:'DELETE'});modal.remove();toast('已恢复默认配置');commandsPage();};
    modal.querySelector('form').onsubmit=async e=>{e.preventDefault();const f=new FormData(e.currentTarget),codes=[...modal.querySelectorAll('.fc-code-row')].map(row=>[Number(row.querySelector('[data-code-offset]').value),row.querySelector('[data-code-value]').value.trim()]);const body={duration:Number(f.get('duration')),mode:f.get('mode'),codes};if(v.family==='mission'){body.energy=Number(f.get('energy'));body.compute=Number(f.get('compute'));}try{await api(`/config/commands/${v.family}/${encodeURIComponent(v.name)}`,{method:'PUT',body:JSON.stringify(body)});modal.remove();toast('原子事件配置已保存');commandsPage();}catch(err){toast(err.message);}};
  }
  async function resultsPage(){const d=await api('/results');document.getElementById('fc-body').innerHTML=`<div class="fc-table-wrap"><table class="fc-table"><thead><tr><th>指令文件</th><th>生成时间</th><th>大小</th><th></th></tr></thead><tbody>${d.files.map(f=>`<tr><td>${esc(f.name)}</td><td>${esc(f.created_at)}</td><td>${bytes(f.size)}</td><td><a class="fc-link" href="${location.protocol}//${location.hostname}:5000${esc(f.url)}">下载 Excel</a></td></tr>`).join('')||'<tr><td colspan="4" class="fc-empty">暂无规划结果</td></tr>'}</tbody></table></div>`;}
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',init);else init();
})();
