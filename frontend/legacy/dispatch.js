const extraNames={bi:'智能问数',profit:'利润归因',buy:'采购比价'}
const allTitles={...names,...extraNames}
const linkedExample='查2026年11月销量前10的商品，再只给这些商品做采购建议，预算五千元，交期不超过3天'
const mixedExample='查2026年11月各平台销售额，分析2026年11月利润为什么下降，再核对账单'
async function propose(text,smart){
 if(isProbe(text))return openProbe(text)
 const result=await api('pilot/compose',{text,smart:!!smart})
 if(result.items.every(i=>names[i.kind])&&!result.unknown.length)
   return previewPlan(text,Object.fromEntries(result.items.map(i=>[i.kind,i.limit])),result.mode)
 return bundlePreview(text,result)
}
async function bundlePreview(text,res,batch='demo'){
 const items=res.items,has=k=>items.some(t=>t.kind===k)
 const needsOrders=has('bi')||has('profit')||has('buy'),sheets=items.some(t=>names[t.kind])
 const batches=needsOrders?(await api('bi')).batches:[]
 if(needsOrders&&batch!=='demo'&&!batches.some(x=>x[0]===batch))throw Error('原订单批次已不可用，请新建分析选择数据来源')
 const num=(key,value,title,min,max)=>`<label>${title}<input data-param="${key}" type="number" value="${value}" min="${min}" max="${max}" required></label>`
 function fields(t){
   if(t.kind==='bi')return `<label>问数条件<input data-param="question" maxlength="160" value="${esc(t.question)}" required></label>
   <label>利润口径<select data-param="metric"><option value="">按问题识别</option><option value="profit" ${t.metric==='profit'?'selected':''}>确认使用贡献利润</option></select></label>`
   if(t.kind==='profit')return `<label>对比月<input data-param="prior" type="month" value="${esc(t.prior)}" required></label><label>分析月<input data-param="month" type="month" value="${esc(t.month)}" required></label><small>全部平台 · 贡献利润</small>`
   if(t.kind==='buy')return `${num('budget',t.budget,'预算（元）',0,10000000)}${num('safety',t.safety,'安全库存（天）',0,60)}${num('deadline',t.deadline,'交期（天）',1,30)}
   <label>优先条件<select data-param="policy"><option value="cost">成本优先</option><option value="speed" ${t.policy==='speed'?'selected':''}>交期优先</option></select></label>
   <small class="wide42">${res.defaults?.length?'以下条件初始使用默认值，请核对后再执行 · '+esc(res.defaults.join('、')):'请核对预算和天数。'} 以表单数值为准。</small>
   <label class="wide42"><input type="checkbox" data-param="linked" ${t.linked?'checked':''}> 仅采购上一步问数返回的商品</label><small class="wide42">使用所选批次的库存与报价。取消限定将评估全部商品，只出建议，不会下单。</small>`
   return num('limit',t.limit,db.schemas[t.kind].rule+'（'+db.schemas[t.kind].unit+'）',0,999999999)
 }
 modal('确认执行计划',`<form id="bundle42" class="stack"><div class="notice break">${esc(text)}<small>${esc(res.mode)} · 执行前可修改每项参数</small></div>
 ${res.unknown?.length?`<label class="notice warn"><input type="checkbox" required> 未识别「${esc(res.unknown.join('、'))}」。勾选后仅执行下列任务。</label>`:''}
 ${needsOrders?`<label>经营数据来源（采购需选择联动批次或演示数据）<select id="orders42"><option value="demo">模拟订单 · 2026 年 6–11 月</option>${batches.map(([id,n,f,l])=>`<option value="${esc(id)}" ${id===batch?'selected':''}>${esc(n)} · ${esc(f)} 至 ${esc(l)}</option>`).join('')}</select></label>`:''}
 ${items.map((t,i)=>`<section class="step42" data-i="${i}"><label><input type="checkbox" class="pick" checked> ${allTitles[t.kind]}</label><div class="fields42">${fields(t)}</div></section>`).join('')}
 ${sheets?`<div id="sheet42"><b>表格任务单独使用工作簿</b><div class="flex wrap"><label><input type="radio" name="sheet42" id="demoMode"> 小样例</label><label><input type="radio" name="sheet42" id="seasonMode"> 双十二模拟数据</label><a href="/pilot.xlsx">下载模板</a></div><input type="file" id="book" accept=".xlsx,.csv"></div>`:''}
 <label class="notice"><input id="guided60" type="checkbox"> 每步确认 · 每完成一个任务就暂停，保存进度后由我决定是否继续</label>
 <div class="row"><button type="button" onclick="pop.close()">返回修改</button><button class="primary" id="launch">执行计划 →</button></div></form>`,true)
 const key60=res.repair?crypto.randomUUID().replaceAll('-',''):''
 if(res.repair){
    pop.querySelectorAll('.pick,#orders42,[data-param="linked"]').forEach(el=>el.disabled=true)
    $('launch').textContent='执行修复计划 →'
 }
 if(sheets){
    $('book').onchange=()=>{$('demoMode').checked=$('seasonMode').checked=false}
    $('demoMode').onchange=$('seasonMode').onchange=()=>{$('book').value=''}
 }
 pop.querySelectorAll('.step42').forEach(row=>row.querySelector('.pick').onchange=()=>row.querySelectorAll('[data-param]').forEach(el=>el.disabled=!row.querySelector('.pick').checked))
 $('bundle42').onsubmit=e=>{e.preventDefault();go($('launch'),async()=>{
    const chosen=[]
    for(const row of pop.querySelectorAll('.step42')){
       if(!row.querySelector('.pick').checked)continue
       const item={...items[+row.dataset.i]}
       row.querySelectorAll('[data-param]').forEach(el=>item[el.dataset.param]=el.type==='checkbox'?el.checked:el.type==='number'?+el.value:el.value)
       if(item.kind==='bi'&&/利润/.test(item.question)&&!/贡献利润/.test(item.question)&&!item.metric)throw Error('请在利润口径中确认是否使用贡献利润')
       chosen.push(item)
    }
    if(!chosen.length)throw Error('请选择任务')
    if(chosen.some(t=>t.kind==='buy')&&$('orders42').value!=='demo'&&!$('orders42').value.startsWith('s5_'))throw Error('单独订单不含库存和报价，请先在数据中心导入三张表')
    const fd=new FormData()
    if(res.parent)fd.set('parent',res.parent)
    if($('guided60').checked)fd.set('guided','true')
    if(res.repair){fd.set('repair','true');fd.set('checkpoint_key',key60);if(!$('orders42'))batch=batch||'demo'}
    const updated=chosen.map(t=>t.kind==='bi'?t.question:t.kind==='buy'?[(t.linked?'仅上一步商品':'全部商品')+'采购预算'+t.budget+'元','交期'+t.deadline+'天','安全库存'+t.safety+'天',t.policy==='cost'?'成本优先':'交期优先'].join('，'):t.kind==='profit'?t.prior+' 至 '+t.month+' 贡献利润归因':allTitles[t.kind]+' · '+t.limit+db.schemas[t.kind].unit).join('；')
    fd.set('text',res.parent||chosen.some(t=>t.kind==='buy')?(updated+(/热销优先|销量优先|优先热销|优先保障热销/.test(text)?'；热销优先':'')).slice(0,160):text);fd.set('plan',JSON.stringify({items:chosen,source:$('orders42')?.value||(res.repair?batch:'demo')}))
    if(chosen.some(t=>names[t.kind])){
       if($('book').files[0])fd.set('file',$('book').files[0])
       else if($('seasonMode').checked)fd.set('file',await seasonBook())
       else if($('demoMode').checked)fd.set('example','true')
       else throw Error('请选择表格任务的数据来源')
    }
    const j=await api('pilot/combined',fd)
    pop.close();await inspectJob(j.id)
 })}
}
function extraRow(t){
 const config=t.config
 const info=t.kind==='buy'?`预算 ¥${fmt4(config.budget)} · 安全库存 ${config.safety} 天 · 交期 ${config.deadline} 天`:t.kind==='profit'?`${config.prior} → ${config.month}`:config.question

 const output=t.kind==='bi'?`<button class="link" data-snapshot="${t.id}">查看结果与 SQL →</button>`:`<button class="link" onclick="openOp('${t.id}')">查看决策与回放 →</button>`
 return `<article class="runrow">${rowIcon(t.kind==='bi'?'bi':'hub')}<div class="fill"><div class="row wrap"><b>${extraNames[t.kind]}</b><span>${t.ms!=null?t.ms+' ms · ':''}${badge(t.state)}</span></div>
 <small>${esc(t.tool)} · ${esc(t.source)}${t.depends?' · 使用问数结果':''}</small><small class="break">${esc(info)}</small>
 ${t.error?'<div class="notice warn">'+esc(t.error)+'</div>':''}
 ${t.summary?`<p>${esc(t.summary)}</p><div class="row"><details><summary>节点日志</summary>${t.logs.map(l=>'<small class="break">'+esc(l)+'</small>').join('')}</details>${output}</div>`:''}</div></article>`
}
function wireBundle(j,failed){
 const footer=root.querySelector('a[href*="/api/pilot/report/"]')
 if(footer){
    const revise=document.createElement('button')
    revise.textContent='调整计划再运行'
    revise.onclick=()=>bundlePreview(j.instruction,{parent:j.id,items:j.steps.map(t=>t.config),mode:'复用已确认参数 · 表格文件需重新选择'},j.batch)
    footer.before(revise)
 }

 root.querySelectorAll('[data-snapshot]').forEach(btn=>btn.onclick=()=>{
   const t=j.steps.find(x=>x.id===btn.dataset.snapshot)
   modal('问数结果 · '+esc(t.source),'<div id="snapshot42"></div>',true)
   drawBi(t.snapshot,$('snapshot42'))
 })
 if($('repair'))$('repair').onclick=()=>{
    const include=new Set(failed.flatMap(t=>[t.id,t.depends]))
    const items=j.steps.filter(t=>include.has(t.id)).map(t=>t.config)
    bundlePreview(j.instruction,{items,mode:'重新执行失败项及必要的前置查询'},j.batch)
 }
}



