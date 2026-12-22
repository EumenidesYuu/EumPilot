let prefs,activeJob='',timer
async function seasonBook(){
 const r=await fetch('/static/season.xlsx')
 if(!r.ok)throw Error('模拟工作簿读取失败，请重新打开应用')
 return new File([await r.blob()],'双十二模拟经营数据.xlsx',{type:'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'})
}
function seasonPlan(){
 previewPlan('双十二复盘 · 销售、库存、对账与商品匹配',{sales:10,stock:3,recon:0,sku:85},'模拟经营复盘')
 $('seasonMode').checked=true
}
const taskExample='查看销售周报，检查库存，对账并匹配 SKU'
const label=k=>prefs.labels[k]+(k==='sku'?' + SKU主档':k==='recon'?' + 平台流水':'')
function applySkin(){document.body.dataset.skin=prefs.theme}
async function switchSkin(){
 const theme=prefs.theme==='pop'?'pine':'pop'
 await api('pilot/pref',{theme});prefs.theme=theme;applySkin();shell();toast(theme==='pop'?'红黑波普 · 午夜快报':'松绿 · 经典工作台')
}
function historyBlock(items){
 return items.length?'<div class="box tablebox scroll"><table><tr><th>需求 / 来源</th><th>开始时间</th><th>流程数</th><th>状态</th><th></th></tr>'+items.map(j=>`<tr class="click" onclick="inspectJob('${j.id}')"><td><b class="break">${esc(j.instruction)}</b><small>${esc(j.source)} · ${esc(j.mode)}</small></td><td>${j.created}</td><td>${j.steps.length}</td><td>${badge(j.status)}</td><td><button class="link">执行详情</button></td></tr>`).join('')+'</table></div>':'<div class="box empty">执行计划后，记录会保存在这里。</div>'
}
function assistantHome(){
 activeJob=''
 root.innerHTML=`<div class="row wrap"><h1>AI 助手</h1><a href="/pilot.xlsx">下载多表模板</a></div>
 <div class="notice row section wrap"><div><b>双十二经营复盘　模拟数据</b><small>12 月 2 日至 15 日 · 5 个平台 · 3 个仓库 · 360 笔订单</small></div><button class="primary" id="seasonPlan" onclick="seasonPlan()">体验四项分析 →</button></div><div class="section box stack"><h2>这次需要我做什么？</h2><textarea id="request" rows="3" maxlength="160" placeholder="${linkedExample}"></textarea>
 <div class="flex wrap">${[probeExample,linkedExample,mixedExample,taskExample,'库存按 5 天备货，对账容差 2 分'].map(t=>'<button class="seg suggest">'+t+'</button>').join('')}</div>
 <div class="row wrap"><small>${db.model?'<label><input type="checkbox" id="useModel"> 只将需求发送给模型规划</label>':'本地规则规划 · 可在服务连接配置大模型'}</small><button class="primary" id="propose">生成执行计划 →</button></div></div>
 <div class="row section"><h2>最近的执行计划</h2><button class="link" onclick="show('pilot')">刷新</button></div>${historyBlock(prefs.recent)}`
 document.querySelectorAll('.suggest').forEach(b=>b.onclick=()=>{$('request').value=b.textContent})
 showPins45().catch(warn)
 $('propose').onclick=()=>go($('propose'),()=>propose($('request').value,$('useModel')?.checked))
}
function skuStart(parent){
 if(!parent)return previewPlan('匹配平台商品和内部 SKU',{sku:85},'本地规划')
 const b={...parent.spec,source:parent.source,parent:parent.id}
 modal('修订商品匹配',`<div class="stack"><p>${esc(parent.note)}</p><label>相似度（%）<input id="pct" type="number" value="${b.limit}"></label>${['grid','master'].map(key=>'<h3>'+ (key==='grid'?'平台商品':'SKU 主档')+'</h3><div class="scroll tradegrid"><table><tr>'+(key==='grid'?db.schemas.sku.cols:['SKU','标准名称','规格']).map(c=>'<th>'+c+'</th>').join('')+'</tr>'+b[key].map((row,i)=>'<tr>'+row.map((v,j)=>'<td><input data-target="'+[key,i,j].join(',')+'" value="'+esc(v)+'"></td>').join('')+'</tr>').join('')+'</table></div>').join('')}<button id="revise" class="primary">重新提交</button></div>`,true)
 b.grid=b.grid.map(row=>row.slice());b.master=b.master.map(row=>row.slice())
 $('revise').onclick=()=>go($('revise'),async()=>{
  for(const el of pop.querySelectorAll('[data-target]')){const [k,i,j]=el.dataset.target.split(',');b[k][i][j]=el.value}
  b.limit=$('pct').value;b.original=parent.spec.grid;b.originalMaster=parent.spec.master
  const result=await api('run',b);pop.close();await openTask(result.id)
 })
}
function previewPlan(text,limits,mode){
 modal('确认执行计划',`<div class="stack"><div class="notice break">${esc(text)}<small>${esc(mode)} · 勾选要执行的流程，独立生成报告后汇总。</small></div>
 <div class="steps">${Object.entries(limits).map(([k,v])=>`<div class="row planrow"><div class="flex"><input type="checkbox" checked class="pick" data-key="${k}" aria-label="${names[k]}"><div><b>${names[k]}</b><small>${label(k)}</small></div></div><label class="flex">${db.schemas[k].rule}<input class="threshold" type="number" id="lim${k}" value="${v}" min="0">${db.schemas[k].unit}</label></div>`).join('')}</div>
 <div class="row wrap"><label><input type="radio" name="data" id="demoMode"> 小样例</label><label><input type="radio" name="data" id="seasonMode"> 双十二模拟数据（360 单）</label><a href="/static/season.xlsx" download="双十二模拟经营数据.xlsx">下载模拟数据</a><a href="/pilot.xlsx">下载多表模板</a></div>
 <label>或选择本地文件<input id="book" type="file" accept=".xlsx,.csv"></label><small>使用模板中的工作表名称。多表任务请上传同一个 Excel 文件，单表任务也支持 CSV。每表最多 500 行，文件不超过 2 MB。计算与报告保存在本机，需另行审批。</small>
 <label class="notice"><input type="checkbox" id="guideSheets60"> 每步确认 · 分步检查各张表的结果</label>
 <div class="row"><button onclick="pop.close()">取消</button><button class="primary" id="launch">执行计划 →</button></div></div>`,true)
 $('demoMode').onchange=()=>{$('book').value=''}
 $('seasonMode').onchange=()=>{$('book').value=''}; $('book').onchange=()=>{$('demoMode').checked=false;$('seasonMode').checked=false}
 $('launch').onclick=()=>go($('launch'),async()=>{
  const chosen={}
  pop.querySelectorAll('.pick:checked').forEach(el=>{const k=el.dataset.key;chosen[k]=$('lim'+k).value})
  const fd=new FormData();fd.set('text',text);fd.set('mode',mode);fd.set('limits',JSON.stringify(chosen))
  if($('book').files[0])fd.set('file',$('book').files[0]);else if($('seasonMode').checked)fd.set('file',await seasonBook());else if($('demoMode').checked)fd.set('example','true');else throw Error('请选择文件或示例数据')
  const guided=$('guideSheets60').checked
  if(guided){
    fd.set('guided','true')
    fd.set('plan',JSON.stringify({items:Object.entries(chosen).map(([kind,n])=>({kind,limit:Number(n)}))}))
  }
  const x=await api(guided?'pilot/combined':'pilot/run',fd);pop.close();await inspectJob(x.id)
 })
}
async function inspectJob(id){
 clearTimeout(timer);activeJob=id;current='pilot';shell();window.scrollTo(0,0)
 const refresh=async()=>{
  const j=await api('pilot/job/'+id)
  if(current!=='pilot'||activeJob!==id)return
  const finished=j.steps.filter(t=>t.state==='已完成')
  const failed=j.steps.filter(t=>t.state==='失败')
  const end=!!j.ended
  root.innerHTML=`<div class="row"><button class="link" onclick="show('pilot')">← 执行记录</button>${badge(j.status)}</div>
  <h1 class="section break">${esc(j.instruction)}</h1><small class="break">${esc(j.mode)} · ${esc(j.source)} · ${j.created} · 追踪号 ${j.id}</small>
  <div class="meter section"><i style="width:${100*(finished.length+failed.length)/j.steps.length}%"></i></div>
  <section class="box section"><div class="row"><h2>工具执行记录</h2><b>${finished.length} / ${j.steps.length} 成功</b></div>
  ${j.steps.map(t=>t.title?extraRow(t):`<article class="runrow"><div>${rowIcon(t.kind)}</div><div class="fill"><div class="row wrap"><b>${names[t.kind]}</b><span>${t.ms!=null?t.ms+' ms · ':''}${badge(t.state)}</span></div>
  <small>MCP · ${esc(t.tool)}　${esc(label(t.kind))}　${esc(db.schemas[t.kind].rule)}${esc(t.limit)}${db.schemas[t.kind].unit}</small>
  ${t.error?'<div class="notice warn">'+esc(t.error)+'</div>':''}
  ${t.summary?`<p class="break">${esc(t.summary)}</p><div class="row"><details><summary>节点日志</summary>${t.logs.map(l=>'<small>'+esc(l)+'</small>').join('')}</details><button class="link" onclick="openTask('${t.id}')">查看报告与凭据 →</button></div>`:''}</div></article>`).join('')}</section>
  ${end?`<div class="box section stack"><h2>跨任务汇总</h2><p>${esc(j.summary)}</p><div class="flex wrap">${finished.filter(t=>!t.title).map(t=>'<span class="pill">'+names[t.kind]+' · '+t.flags+' 条核查项</span>').join('')}</div><div class="flex wrap">${j.recovery?'<button id="repair">重试失败项</button>':''}<button class="primary" onclick="show('board')">经营驾驶舱 →</button><button onclick="show('pilot')">返回助手</button><a href="/api/pilot/report/${id}">导出汇总 Excel</a></div></div>`:j.status==='等待确认'?'':'<p class="section">正在等待工具返回…</p>'}`
  if(end&&finished.some(t=>!t.title)){
   const topics={stock:'安全库存改成 5 天要补多少？',sales:'哪些部门销售下降？',sku:'哪些商品规格冲突？',recon:'哪些订单少收？'}
   root.insertAdjacentHTML('beforeend',`<section class="section box stack"><h2>追问本次结果</h2><div id="chat"></div><div class="flex wrap">${finished.map(t=>topics[t.kind]?'<button class="seg hint">'+topics[t.kind]+'</button>':'').join('')}</div><form id="chatbox" class="flex"><input required id="followup" maxlength="160" placeholder="基于本次报告查询或试算"><button class="primary">提问</button></form><small>本地数据查询 · 明细最多列出前五条，试算不覆盖报告。报销和应收可打开单份报告查问。</small></section>`)
   const draw=rows=>{if($('chat')&&activeJob===id)$('chat').innerHTML=rows.map(x=>`<div class="section"><b>${esc(x.q)}</b><p class="notice break">${esc(x.answer)} <button data-id="${x.ref}" class="link" onclick="openTask(this.dataset.id)">查看来源</button></p></div>`).join('')}
   $('chatbox').onsubmit=e=>{e.preventDefault();go(e.submitter||document.getElementById("chatbox").querySelector('button'),async()=>{const rows=await api('pilot/chat/'+id,{q:$('followup').value});if(activeJob===id&&$('chatbox')){draw(rows);$('followup').value='';$('chatbox').scrollIntoView({block:'end'})}})}
   root.querySelectorAll('.hint').forEach(b=>b.onclick=()=>{$('followup').value=b.textContent;$('chatbox').requestSubmit()})
   draw(await api('pilot/chat/'+id))
  }
  if(j.combined)wireBundle(j,failed)
  else if($('repair'))$('repair').onclick=()=>previewPlan(j.instruction,Object.fromEntries(failed.map(t=>[t.kind,t.limit])),'纠错重跑 · '+id.slice(0,8))
  if(end)review45(j)
  controls60(j)
  if(!end&&j.status!=='等待确认')timer=setTimeout(()=>refresh().catch(warn),300)
  else{db=await api('desk');shell()}
 }
 await refresh()
}
function watchHome(){
 activeJob=''
 root.innerHTML=`<div class="row wrap"><h1>文件监听</h1><button class="primary" id="enable">${prefs.watch?'停止监听':'开启监听'}</button></div>
 <section class="box stack section"><div><h2>${prefs.watch?'正在监听':'当前已关闭'}</h2><small>在应用运行期间每 3 秒检查一次。开启后也会处理已有文件。文件连续两次稳定后按默认规则执行，同一流程按文件内容去重。</small></div>
 <div class="notice break">${esc(prefs.path)}<small>最近扫描　${prefs.scan.at||'尚未扫描'}　${esc(prefs.scan.error)}</small></div><div class="flex wrap"><button onclick="api('pilot/open')">打开收件箱</button><a href="/pilot.xlsx">下载模板</a><button onclick="show('watch')">刷新记录</button></div>
 <div class="scroll"><table><tr><th>子目录</th><th>触发流程</th><th>工作表</th><th>默认规则</th></tr>${Object.keys(names).map(k=>'<tr><td>'+k+'</td><td>'+names[k]+'</td><td>'+label(k)+'</td><td>'+db.schemas[k].rule+db.schemas[k].limit+db.schemas[k].unit+'</td></tr>').join('')}</table></div>
 <small>只读 Excel 或 CSV，不删除原文件。双表任务仅支持 Excel。生成报告后停在审批，不推送、不写入 ERP。</small></section>
 <h2 class="section">最近的自动任务</h2>${historyBlock(prefs.recent.filter(j=>j.mode==='文件监听'))}`
 $('enable').onclick=()=>go($('enable'),async()=>{await api('pilot/pref',{watch:!prefs.watch});await show('watch')})
}
async function dashboard(){
 const d=await api('pilot/board')
 if(current!=='board')return
 const bars=(values,two=false)=>{
  const max=Math.max(1,...values.flatMap(v=>v.slice(1)))
  return values.map(([name,v,w])=>`<div class="chartrow"><span class="ellipsis" title="${esc(name)}">${esc(name)}</span><div><i class="barA" style="width:${v/max*100}%"></i>${two?'<i class="barB" style="width:'+w/max*100+'%"></i>':''}</div><b>${two?w.toLocaleString():v}</b></div>`).join('')
 }
 root.innerHTML=`<div class="row wrap"><h1>经营驾驶舱</h1><button class="primary" id="startOverview">新建经营分析 →</button></div>
 <small>每个流程取最近一份有效报告，包含待审批和示例数据。请核对来源与统计期间。</small>
 <div class="boards section">${Object.entries(d).map(([k,x])=>`<section class="box"><div class="row"><h2>${names[k]}</h2>${badge(x.status)}</div><small class="break">${esc(x.source)} · ${x.created}</small>
 <div class="totals">${x.metrics.map(([n,v])=>'<div><small>'+esc(n)+'</small><b>'+esc(v)+'</b></div>').join('')}</div>
 ${x.sales?'<small>销售额（元） · 浅色上周，深色本周</small>'+bars(x.sales,true):x.stock?'<small>建议补货量（件） · 最多显示八项</small>'+(bars(x.stock)||'无需补货'):'<small>核查分布（项）</small>'+bars(Object.entries(x.flags))}
 <button class="link" onclick="openTask('${x.id}')">查看明细 →</button></section>`).join('')}</div>${Object.keys(d).length?'':'<div class="box empty">暂无报告。点击新建经营分析，选择示例数据或上传工作簿。</div>'}`
 $('startOverview').onclick=()=>propose(taskExample,false)
}
boot15().catch(warn)



