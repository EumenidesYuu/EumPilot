const $=id=>document.getElementById(id),pop=$('pop'),root=$('root')
const esc=x=>String(x??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'","&#39;")
let db,current='home',s,record,busy=false
const paths={bi:'M3 3h18v14H9l-5 4V3M8 12v-2m4 2V6m4 6V8',hub:'M5 5h14v14H5zM9 2v6m6-6v6M9 16v6m6-6v6M2 9h6m8 0h6M2 15h6m8 0h6',warehouse:'M3 5h18v6H3zM3 14h18v6H3zM7 8h1m-1 9h1',usage:'M3 20V9m6 11V3m6 17v-6m6 6V6',pilot:'M3 4h18v13H9l-5 4v-4H3zM8 9h8m-8 4h4',board:'M3 4h8v9H3zM15 4h6v5h-6zM3 17h8v3H3zM15 13h6v7h-6z',watch:'M2 6V4h7l3 3h10v13H2zM7 14h3l2-4 2 7 2-3h2',sku:'M3 4v16M7 4v12m4-12v16m5-16v12m4-12v16',stock:'M3 7l9-5 9 5v10l-9 5-9-5zM3 7l9 5 9-5m-9 5v10M8 5l9 5',recon:'M3 5h14l-3-3M21 19H7l3 3M7 12l3 3 6-6',home:'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',list:'M4 4h16v16H4zM8 9h8M8 13h8M8 17h4',pending:'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18M8 12l3 3 5-6',settings:'M8 4v16M16 4v16M5 9h6v4H5zM13 14h6v4h-6z',sales:'M3 3v18h18M7 15l5-6 3 3 6-8',expense:'M5 3l3 2 4-2 4 2 3-2v18l-3-2-4 2-4-2-3 2zM9 9h6M9 13h5',debt:'M4 6h16v14H4zM8 3v5m8-5v5M4 11h16M9 15h5',go:'M4 12h15m-6-6 6 6-6 6',next:'M9 5l7 7-7 7',plus:'M12 5v14M5 12h14',spark:'M10 3Q10 12 1 12Q10 12 10 22Q10 12 19 12Q10 12 10 3M19 1v6M16 4h6',upload:'M4 15v5h16v-5M12 16V3M6 9l6-6 6 6',down:'M4 15v5h16v-5M12 3v13M7 11l5 5 5-5',back:'M20 12H4m6-6-6 6 6 6',follow:'M5 21V3h14l-3 5 3 5H5'}
function icon(key,size=18){return '<svg width="'+size+'" height="'+size+'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><path d="'+paths[key]+'"/></svg>'}
function art(k){
 const drawing={
 sku:'<path fill="#c8c0fd" d="M7 45 38 13h42v41L49 86z"/><path fill="white" d="M14 53 48 19h42v42L56 95z"/><circle cx="78" cy="31" r="5" fill="#dbd6ff"/><path d="m33 51 25 25m-20-30 14 14m-8-20 25 25m-18-32 14 14" stroke-width="3"/>',
 stock:'<path fill="#f5ca8b" d="M9 37 44 20 81 37 45 57Z"/><path fill="#fff4d9" d="M9 37 45 57V94L9 74Z"/><path fill="#edaf56" d="M45 57 81 37V74L45 94Z"/><path fill="white" d="M23 30 33 25 69 43V59L59 64V49Z"/><path d="m17 64 14 8m-14-2 8 5" stroke-width="3"/><circle fill="#fff" cx="79" cy="29" r="19"/><path stroke-width="4" d="M79 19v12m0 7v1"/>',
 recon:'<rect x="10" y="26" width="53" height="65" rx="6" fill="#92c9cc"/><rect x="33" y="12" width="53" height="65" rx="6" fill="#fff"/><path d="M44 26h29M44 36h12m8 0h9M44 46h12m8 0h9M44 56h12" stroke-width="3"/><circle cx="77" cy="73" r="20" fill="#b5eddf"/><path fill="none" d="m67 73 7 7 13-15" stroke-width="4"/>',
 sales:'<rect x="15" y="25" width="76" height="63" rx="7" fill="#9cd3b8"/><rect x="10" y="20" width="76" height="63" rx="7" fill="#fff"/><path d="M21 34h28M21 40h16" opacity=".36"/><path d="M23 72V58h9v14zm17 0V49h9v23zm17 0V55h9v17z" fill="#a9dfbd"/><path d="M72 72V41h9v31z" fill="currentColor"/><path d="M26 54l18-12 16 5 29-30m-13 0h13v13" stroke-width="3" fill="none"/>',
 expense:'<path d="M24 25l61-9 9 67-61 9z" fill="#9fb4ff"/><path d="M17 15l7 4 7-4 8 4 8-4 8 4 8-4 8 4v69l-7-4-8 4-8-4-8 4-8-4-8 4-7-4z" fill="white"/><path d="M28 30h25m-25 8h33M28 49h24M28 58h14m-14 9h18"/><circle cx="72" cy="65" r="18" fill="#d0dcff"/><path d="M85 78l11 12" stroke-width="6"/><path d="M64 65l6 5 10-12" stroke-width="3" fill="none"/>',
 debt:'<rect x="15" y="26" width="72" height="59" rx="7" fill="#f2c476"/><rect x="10" y="21" width="72" height="59" rx="7" fill="white"/><path d="M10 38h72M26 14v14m39-14v14" stroke-width="3"/><path d="M21 49h8m8 0h8m8 0h8M21 61h8m8 0h8" stroke-width="5" opacity=".55"/><circle cx="74" cy="70" r="21" fill="#ffe7b0"/><path d="M74 57v14l10 5" stroke-width="3" fill="none"/>'}
 return '<svg class="art" style="color:var(--accent)" viewBox="0 0 105 105" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">'+drawing[k]+'</svg>'
}
async function api(url,body){
 const payload=body instanceof FormData?body:JSON.stringify(body)
 const r=await fetch('/api/'+url,body?{method:'POST',body:payload,headers:{'X-Office':'1',...(body instanceof FormData?{}:{'Content-Type':'application/json'})}}:{})
 const data=await r.json().catch(()=>({}))
 if(r.status===401&&workspace15?.name&&url!=='workspace/login')location.reload()
   if(!r.ok)throw Error(typeof data.detail==='string'?data.detail:'请求失败，请检查文件或刷新工作台')
 return data
}
function toast(t){$('toast').hidden=false;$('toast').textContent=t;clearTimeout(window.timer);window.timer=setTimeout(()=>$('toast').hidden=true,4200)}
function warn(e){if(pop.open&&$('error'))$('error').textContent=e.message;else toast(e.message)}
window.onunhandledrejection=e=>warn(e.reason)
async function go(btn,fn){
 if(busy)return
 busy=true;const prev=btn.innerHTML;btn.disabled=true;btn.textContent='处理中…'
 if($('error'))$('error').textContent=''
 try{await fn()}catch(e){warn(e)}finally{busy=false;btn.disabled=false;btn.innerHTML=prev}
}
function modal(title,html,wide=false){
 pop.className=wide?'wide':''
 pop.innerHTML='<div class="row dialoghead"><h2>'+title+'</h2><button class="plain" aria-label="关闭" onclick="pop.close()">×</button></div>'+html+'<div class="error" id="error" role="alert"></div>'
 if(!pop.open)pop.showModal()
 pop.scrollTop=0
}
function badge(st){return '<span class="pill '+(st==='待审批'?'wait':/通过|已发送/.test(st)?'ok':/中断|退回|失败|待核实/.test(st)?'bad':'')+'">'+esc(st)+'</span>'}
const tabs={brief:'经营日报',bi:'智能问数',hub:'协作与回放',warehouse:'数据中心',usage:'模型与用量',pilot:'AI 助手',board:'经营驾驶舱',watch:'文件监听',home:'工作台',list:'全部任务',pending:'待审批',follow:'跟进清单'}
const names={stock:'库存预警',recon:'自动对账',sku:'商品匹配',sales:'销售周报',expense:'报销核查',debt:'应收催办'}
const openCount=t=>Math.max(0,(t.alerts||0)-t.done)
const actionable=t=>['已通过','已发送','发送失败','待核实'].includes(t.status)
const waiting=()=>db.tasks.filter(t=>t.status==='待审批').length
const pendingLines=()=>db.tasks.filter(actionable).reduce((n,t)=>n+openCount(t),0)
const rowIcon=k=>'<span class="ic '+k+'">'+icon(k)+'</span>'
// Keep the same destinations in both sidebar widths.
paths.panel='M3 4h18v16H3zM9 4v16'
paths.more='M5 11a1 1 0 1 0 0 2 1 1 0 1 0 0-2M12 11a1 1 0 1 0 0 2 1 1 0 1 0 0-2M19 11a1 1 0 1 0 0 2 1 1 0 1 0 0-2'
tabs.creative='AI 营销创意中心'
paths.creative='M13 4H5a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-6M3 16l6-6 5 5 2-2 5 5M19 2q0 4-4 4 4 0 4 4 0-4 4-4-4 0-4-4'
const narrowNav=matchMedia('(max-width: 960px)')
let navMode, navSaving=false
function sizeNav(){
 const compact=navMode??prefs?.compact??narrowNav.matches
 document.body.classList.toggle('compactNav',compact)
 const button=$('navSize')
 if(!button)return
 button.title=compact?'展开侧栏':'收起侧栏'
 button.setAttribute('aria-label',button.title)
 button.setAttribute('aria-expanded',String(!compact))
}
async function toggleNav(){
 if(navSaving)return
 navSaving=true
 const previous=navMode
 navMode=!document.body.classList.contains('compactNav')
 sizeNav()
 try{await api('pilot/pref',{compact:navMode})}
 catch(e){navMode=previous;sizeNav();warn(e)}
 finally{navSaving=false}
}
function closeNav(restore=false){
 const trigger=$('side').querySelector('[aria-controls][aria-expanded=true]')
 if(!trigger)return
 $(trigger.getAttribute('aria-controls')).hidden=true
 trigger.setAttribute('aria-expanded','false')
 if(restore)trigger.focus()
}
function openNav(trigger){
 const wasOpen=trigger.getAttribute('aria-expanded')==='true'
 closeNav()
 if(wasOpen)return
 const panel=$(trigger.getAttribute('aria-controls'))
 panel.hidden=false
 trigger.setAttribute('aria-expanded','true')
 const anchor=trigger.getBoundingClientRect()
 panel.style.left=($('side').getBoundingClientRect().right+6)+'px'
 panel.style.top=Math.max(8,Math.min(anchor.top-8,innerHeight-panel.offsetHeight-8))+'px'
 panel.querySelector('button').focus({preventScroll:true})
}
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&!pop.open)closeNav(true)})
for(const name of ['pointerdown','focusin']) document.addEventListener(name,e=>{
 const panel=$('side').querySelector('.navFly:not([hidden])')
 if(panel&&!panel.parentElement.contains(e.target))closeNav()
})
window.addEventListener('resize',()=>{closeNav();sizeNav()})
$('side').addEventListener('scroll',()=>closeNav())
function sidebar(){
 const count=(n,label)=>n?`<em title="${label}" aria-label="${label}">${n}</em>`:''
 const pending=waiting(),follow=pendingLines()
 const nav=k=>{
   const badge=k==='brief'?'<em id="briefCount7" hidden></em>':k==='pending'?count(pending,pending+' 份待审批'):k==='follow'?count(follow,follow+' 条待跟进'):''
   return `<button class="sidebtn ${current===k?'active':''}" data-view="${k}" aria-label="${tabs[k]}" ${current===k?'aria-current="page"':''} title="${tabs[k]}" onclick="closeNav();show('${k}')">${icon(k==='brief'?'sales':k)}<span>${tabs[k]}</span>${badge}</button>`
 }
 function group(id,key,title,keys,extra='',hint=''){
   const active=keys.includes(current)||(id==='tasksNav'&&current==='detail')
   const items=id==='createNav'?keys.map(k=>`<button class="sidebtn" onclick="closeNav(true);start('${k}')">${icon(k)}${names[k]}</button>`):keys.map(nav)
   return `<div class="navCluster"><button class="sidebtn ${active?'active':''}" aria-label="${title}" title="${title}${hint}" aria-expanded="false" aria-controls="${id}" onclick="openNav(this)">${icon(key)}<span>${title}</span>${extra}${id==='createNav'?'':'<i>'+icon('next',14)+'</i>'}</button>
   <div class="navFly" role="group" aria-label="${title}" id="${id}" hidden>${items.join('')}</div></div>`
 }
 const totals=pending+' 份待审批，'+follow+' 条待跟进'
 $('side').innerHTML=`<div class="brand"><svg width="29" height="29" viewBox="0 0 36 36"><path fill="#f5fff9" d="M1 10 35 2 23 34 15 21 29 7 11 18Z"/><path fill="#83d9ae" d="M11 18 29 7 15 21 10 30Z"/></svg><span>OfficePilot</span>
 <button class="sidebtn" id="navSize" onclick="toggleNav()">${icon('panel',17)}</button></div>
 <nav aria-label="主导航">${group('createNav','plus','新建任务',Object.keys(names))}
 ${['home','creative','pilot','brief'].map(nav).join('')}
 <div class="navLine"></div>
 ${group('tasksNav','list','任务管理',['list','pending','follow','hub'],count(pending+follow,totals),' · '+totals)}
 ${nav('warehouse')}
 ${group('toolsNav','more','更多工具',['bi','board','watch','usage'])}</nav>
 <div class="navFoot"><span><i class="lamp"></i>本地工作区</span>
 <button class="sidebtn" title="切换皮肤" aria-label="切换皮肤" id="skin" onclick="switchSkin()">${icon('spark',17)}</button>
 <button class="sidebtn" title="服务连接" aria-label="服务连接" onclick="settings()">${icon('settings',17)}</button></div>`
 sizeNav()
}
function shell(){
 sidebar()
 pollBrief7()
 $('bar').innerHTML=`<div class="flex"><a href="/" class="link">协作中心</a>${icon('next',14)}<b>${tabs[current]||'任务详情'}</b></div><div class="flex"><button class="plain" id="admin15" onclick="admin15Open()">${workspace15.active?esc(workspace15.name)+' · 管理':'成员管理'}</button>${workspace15.active?'<button class="link" onclick="logout15()">退出</button>':''}<button class="plain" onclick="settings()">${icon('spark',16)} ${db.model?'模型已配置':'本地规则模式'}</button></div>`
}
async function show(k='home'){
 [db,prefs]=await Promise.all([api('desk'),api('pilot')]);applySkin();current=k;s=null;shell();window.scrollTo(0,0)
 if(k==='creative')return creativeHome()
 if(k==='brief')return briefingPage()
 if(k==='bi')return biHome()
 if(['hub','warehouse','usage'].includes(k))return opsPage(k)
 if(k==='pilot')assistantHome()
 else if(k==='board')await dashboard()
 else if(k==='watch')watchHome()
 else if(k==='home')home()
 else listing()
}
function home(){
 root.innerHTML=studioHome20()+`
 <details class="flows20"><summary>常用办公流程与模板</summary><button class="link" onclick="seasonPlan()">双十二模拟数据 · 360 单</button><div class="templates">${Object.keys(names).map(k=>`<button data-kind="${k}" class="template ${k}" onclick="start('${k}')">${art(k)}<h2>${names[k]}</h2><small>${db.schemas[k].desc}</small><div class="flex">新建任务 ${icon('go',15)}</div></button>`).join('')}</div></details>
 <div class="row"><h2>最近任务</h2><button class="link" onclick="show('list')">查看全部 ${icon('next',15)}</button></div><div id="rows"></div>`
 table(db.tasks.slice(0,5))
 mount20().catch(warn)
}
function table(rows){
 $('rows').innerHTML=rows.length?`<div class="box tablebox scroll"><table><thead><tr><th>任务名称 / 数据源</th><th>创建时间</th><th>状态</th><th>核查项</th><th></th></tr></thead><tbody>${rows.map(t=>`<tr class="click" onclick="openTask('${t.id}')"><td><div class="flex">${rowIcon(t.kind)}<div><div class="ellipsis"><b>${esc(t.title)}</b> ${t.rev>1?' · V'+t.rev:''}</div><small>${esc(t.source)}</small></div></div></td><td class="muted">${t.created.slice(0,16)}</td><td>${badge(t.status)}</td><td>${t.alerts==null?'—':actionable(t)?t.done+' / '+t.alerts+' 已处理':t.alerts+' 条'}</td><td class="align"><button class="link">${t.status==='待审批'?'去审批':'查看'} ${icon('next',14)}</button></td></tr>`).join('')}</tbody></table></div>`:'<div class="box empty section">这里还没有任务。选择一个流程，导入表格或试用示例数据。</div>'
}
function listing(){
 root.innerHTML=`<div class="row"><h1>${tabs[current]}</h1>${current==='follow'?'<a href="/api/follow.xlsx">导出未跟进清单</a>':''}<button class="primary" onclick="show()">${icon('plus')}新建任务</button></div>${current==='follow'?'<small>这里汇总已审批、还有待跟进明细的任务。打开后可逐条记录处理结果。</small>':''}<div class="flex filters wrap"><input id="query" type="search" placeholder="搜索任务名、文件名或编号" oninput="filterList()"><select id="kindFilter" onchange="filterList()"><option value="">所有流程</option>${Object.keys(names).map(k=>'<option value="'+k+'">'+names[k]+'</option>').join('')}</select>${current==='list'?'<select id="stateFilter" onchange="filterList()"><option value="">全部状态</option>'+[...new Set(db.tasks.map(t=>t.status))].map(q=>'<option>'+q+'</option>').join('')+'</select>':''}<span id="count" class="muted"></span></div><div id="rows"></div>`
 filterList()
}
function filterList(){
 const q=$('query').value.toLowerCase(),k=$('kindFilter').value,st=$('stateFilter')?.value
 const r=db.tasks.filter(t=>(current==='pending'?t.status==='待审批':current==='follow'?actionable(t)&&openCount(t):true)&&(!k||t.kind===k)&&(!st||t.status===st)&&(t.title+t.source+t.id).toLowerCase().includes(q))
 $('count').textContent=r.length+' 份任务';table(r)
}
function settings(){
 modal('服务连接',`<div class="stack"><div class="notice">分析计算始终在本机完成。模型仅在勾选后收到任务描述或报告摘要。此处连接只在当前进程有效。</div>
 <button type="button" id="deepseekPreset">使用 DeepSeek Flash 默认设置</button><h3>语言模型　${db.model?esc(db.modelName):'未配置'}</h3>
 <label>Chat Completions 完整地址<input id="url" placeholder="https://…/v1/chat/completions"></label>
 <div class="two"><label>模型名<input id="modelName"></label><label>API 密钥<input type="password" id="key" autocomplete="off"></label></div>
 <small>密钥仅填 sk- 开头的字符串。连接测试仅发送一条 OK 测试请求，可能产生少量费用。支持本地 localhost 接口。长期配置见 .env.example。</small>
 <div class="flex">${db.model?'<button onclick="connectModel(this,true)">断开连接</button>':''}<button class="primary" onclick="connectModel(this,false)">测试并连接</button></div>
 <div class="notice">飞书机器人 · ${db.feishu?'已配置，审批后手动确认发送摘要':'未配置，可在 .env 填写 FEISHU_WEBHOOK 后重启。仍可下载报告和复制草稿。'}</div></div>`)
 const url=$('url'), name=$('modelName')
 $('deepseekPreset').onclick=()=>{ if(url.value!=='https://api.deepseek.com/chat/completions')$('key').value='';url.value='https://api.deepseek.com/chat/completions';name.value='deepseek-flash';$('key').focus() }
 if(!db.model){url.value='https://api.deepseek.com/chat/completions';name.value='deepseek-flash'}
}
function connectModel(btn,disconnect){
 go(btn,async()=>{await api('model',{disconnect,url:$('url').value,key:$('key').value,name:$('modelName').value});$('key').value='';pop.close();db=await api('desk');shell();if(current==='home')home();if(current==='usage')await usagePage();toast(disconnect?'已断开':'连接测试通过')})
}


