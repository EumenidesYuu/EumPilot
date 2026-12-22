async function mountCouncil8(r){
 const host=$('council8')
 if(!host)return
 host.innerHTML=`<div class="row wrap"><div><h2>联合分析</h2><small>核对利润与退款 · 仅对预警商品测算采购 · 不下单</small></div><div class="flex wrap"><select aria-label="研判历史" id="records8" hidden></select><button id="ask8" class="primary">制定分析计划</button></div></div><div id="review8"></div>`
 const choose=host.querySelector('select'),out=host.querySelector('#review8')
 let seq=0
 const read=async id=>{
   const key=++seq
   const report=await api('council/'+r.id+'/'+id)
   if(key===seq&&host.isConnected)renderCouncil8(r,report,out)
 }
 choose.onchange=()=>read(choose.value)
 const refresh=async (result)=>{
   const key=++seq
   const jobs=await api('council/'+r.id)
   if(!host.isConnected||key!==seq)return
   choose.hidden=!jobs.length
   choose.innerHTML=jobs.map(j=>`<option value="${j.id}">${esc(j.at)}</option>`).join('')
   if(result){choose.value=result.id;renderCouncil8(r,result,out)}
   else if(jobs.length)await read(jobs[0].id)
 }
 $('ask8').onclick=()=>{
   const risk=r.risk?.length||0
   modal('制定联合分析计划',`<form id="goal8" class="stack">
   <div class="notice break">${esc(r.title)} · ${esc(r.day)}<small>财务先核对日报。若利润下降，继续按商品或仓库核对变化。${risk?'将对 '+risk+' 个现货预警商品比价。':'没有预警商品，跳过采购。'}</small></div>
   <label>优先分析<select id="focus8"><option value="auto">根据日报判断</option><option value="profit">利润变化</option><option value="refund" ${r.refund?'':'disabled'}>退款分布</option><option value="stock" ${risk?'':'disabled'}>库存与补货</option></select></label>
   ${risk?`<label>采购预算（元）<input id="cash8" type="number" min="0" max="10000000" required value="20000"></label><div class="two"><label>最长交期（天）<input type="number" id="lead8" value="7" min="1" max="30" required></label><label>安全库存（天）<input type="number" id="safety8" value="5" min="0" max="60" required></label></div>`:''}
   ${db.model?'<label><input type="checkbox" id="smart8"> 使用已连接模型规划和复核</label><small>仅发送工具列表、偏好和异常标记。模型不可用时切回本地规则。</small>':'<small>使用本地规则。可在服务连接配置模型，辅助选择分析工具和下钻维度。</small>'}
   <button class="primary" id="go8">开始分析</button></form>`)
   const form=$('goal8')
   form.onsubmit=e=>{e.preventDefault();go($('go8'),async()=>{
     const goal={focus:$('focus8').value,smart:!!$('smart8')?.checked}
     if(risk)Object.assign(goal,{budget:+$('cash8').value,deadline:+$('lead8').value,safety:+$('safety8').value})
     const result=await api('council/'+r.id,goal)
     if(form.isConnected)pop.close()
     if(host.isConnected){await refresh(result);host.scrollIntoView({block:'start'})}
   })}
 }
 await refresh()
}
function renderCouncil8(r,v,out){
 const {margin:m,drill,refund,stock,compare}=v.results
 const dim=v.dimension==='wh'?'仓库':'商品 SKU'
 const names=['实付','退款','销货成本','平台费','履约费']
 const values=m.factors||m.values.map((x,i)=>i?-x:x)
 const fmt=n=>yuan(Math.abs(n)/7)
 const signed=n=>(n<0?'−':n>0?'+':'')+fmt(n)
 const direction=m.delta<0?'减少':m.delta>0?'增加':'持平'
 const biggest=values.map((v,i)=>[v,i]).sort((a,b)=>m.delta>0?b[0]-a[0]:a[0]-b[0])[0]
 const title=m.delta==null?'前七天数据不完整，仅核对本日贡献利润':`贡献利润较前七天日均${direction}${m.delta?' '+fmt(m.delta):''}`
 const impact=m.delta?`其中${names[biggest[1]]}的变化贡献 ${signed(biggest[0])}。${drill?.length?'按'+dim+'看，'+esc(drill[0][0])+' 的变化贡献为 '+signed(drill[0][1])+'。':''}`:''
 let html=`<div class="notice section"><b>${title}</b><p>${impact}</p><small>${esc(v.at)} · ${v.model_calls_used?'模型参与 '+v.model_calls_used+' 次决策':v.goal.smart?'本地规则接管':'本地规则'} · ${v.plan.length} 项初始任务，追加 ${v.extra.length} 项</small></div>
 <div class="stack section"><details><summary>财务核对 · 查看五项金额${drill?.length?'与'+dim+'变化':''}</summary>
 ${opTable(m.factors?['项目','当日金额','较前七天日均的利润贡献']:['项目','当日金额'],names.map((x,i)=>[x,yuan(m.values[i]),...(m.factors?[signed(values[i])]:[])]))}
 ${drill?.length?opTable([dim,'变化贡献 · 最多五项'],drill.map(x=>[esc(x[0]),signed(x[1])])):''}
 <small>两种拆分各自解释同一笔变化，不能相加。金额展示四舍五入到分。变化贡献不代表经营原因。</small></details>`
 if(refund)html+=`<details><summary>退款最高的${dim} · ${esc(refund[0]?.[0])}　${yuan(refund[0]?.[1]||0)}</summary>${opTable([dim,'当日退款金额'],refund.map(x=>[esc(x[0]),yuan(x[1])]))}</details>`
 if(stock){
   const plans=compare?[stock,compare]:[stock]
   const label=x=>x.policy==='cost'?'成本优先':'交期优先'
   html+=`<h3>补货试算 · 限 ${stock.count} 个预警 SKU</h3><small>预算 ${yuan(v.goal.budget*100)} · 最长交期 ${v.goal.deadline} 天 · 安全库存 ${v.goal.safety} 天 · 扣除在途后 ${stock.covered} 项无需采购</small>
   ${opTable(['方案','初选金额','预算内支出','建议','暂缓','最长交期'],plans.map(x=>[label(x),yuan(x.initial),yuan(x.total),x.chosen,x.held,x.lead?x.lead+' 天':'—']))}`
   if(compare){
     const same=x=>x.rows.filter(t=>t[3]).map(t=>t[0]).sort().join('\n')
     const d=compare.total-stock.total,days=stock.lead-compare.lead
     html+=`<div class="notice">${same(stock)!==same(compare)?'两种方案采购的商品范围不同，请先核对暂缓明细，再比较金额。':`交期优先方案${d?'支出'+(d>0?'增加':'减少')+' '+yuan(Math.abs(d)):'支出相同'}，最长交期${days?(days>0?'缩短':'延长')+Math.abs(days)+' 天':'相同'}。`}</div>`
   }
   for(const x of plans)html+=`<details><summary>${label(x)} · 供应商与暂缓原因</summary>${opTable(['SKU','商品','供应商或原因','数量','天数','含运费'],x.rows.slice(0,100).map(([id,n,v,q,l,t])=>[esc(id),esc(n),esc(v),q||'—',l??'—',q?yuan(t):'—']))}<small>最多展示前 100 项。仅生成内部建议。</small></details>`
 }
 html+=`<details open><summary>决策记录 · ${v.log.length} 步</summary>${v.log.map(([role,msg],i)=>`<div class="trace4"><small>第 ${i+1} 步</small><b>${esc(role)}</b><span>${esc(msg)}</span></div>`).join('')}</details></div>`
 out.innerHTML=html
}
