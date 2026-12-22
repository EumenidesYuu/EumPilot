function studioHome20(){
 return `<div id="studio20">
 <div class="row wrap s20title"><div><h1>经营工作台</h1><small>OfficePilot 36.0</small></div><div class="flex wrap">
 <button class="link" onclick="show('pending')">待审批 ${waiting()}</button><button class="link" onclick="show('follow')">待跟进 ${pendingLines()}</button>
 <button id="catalog20">MySQL 数据字典</button><button onclick="show('creative')">营销创意中心</button></div></div>
 <form id="command"><div class="flex">${icon('spark',22)}<input id="prompt" maxlength="160" aria-label="描述任务" placeholder="试试「全面检查最近 14 天的经营情况」或输入其他任务"><button class="primary">开始分析 ${icon('go')}</button></div>
 <div class="flex wrap s20quick"><button type="button" data-focus="auto">全面检查</button><button type="button" data-focus="margin">排查低利润</button><button type="button" data-focus="refund">追踪退款</button><button type="button" data-focus="stock">检查缺货</button>
 ${db.model?'<label><input type="checkbox" id="smart"> 模型辅助</label><small>经营检查仅发分类标记，最多三轮。其他任务会发送输入文字。</small>':'<small>本机核算</small>'}</div></form>
 <div class="row wrap s20filter"><div class="flex wrap"><select id="src20" aria-label="订单来源"><option value="demo">模拟店群</option></select><span id="range20"></span></div>
 <div class="flex wrap"><small>截至最新付款日</small><div id="span20">${[7,14,30].map(n=>'<button data-days="'+n+'" aria-pressed="'+(n===14)+'">'+n+' 天</button>').join('')}</div></div></div>
 <div id="summary20" aria-live="polite">正在核对订单…</div>
 <div class="flex wrap s20links"><button id="probeHome">单日利润调查</button><button onclick="show('bi')">智能问数</button><button id="buy20">采购比价与预算</button><button id="profit20">月度利润归因</button><button onclick="show('hub')">查看回放</button></div></div>`
}
const metrics20={margin:'贡献利润',net:'净销售额',refund:'退款金额',n:'订单行'}
const money20=(k,v)=>k==='n'?fmt4(v):yuan(v)
function chart20(root,r,key){
 const all=r.series.map(x=>x.values?.[key]??null)
 const vals=all.filter(x=>x!=null),lo=Math.min(0,...vals),hi=Math.max(0,...vals),span=hi-lo||1
 const y=n=>130-(n-lo)*112/span
 const baseline=y(0),w=640/all.length
 const columns=all.map((v,i)=>{
   const day=r.series[i].day,label=day.slice(5).replace('-','/')
   const title=label+'　'+(v==null?'无订单记录':money20(key,v))
   return `<g ${v==null?'':`role="button" tabindex="0" data-date="${day}"`} aria-label="${title}">
    <title>${title}</title><rect x="${i*w}" width="${w}" height="155" fill="transparent"/>
    ${v==null?`<text x="${w*(i+.5)}" y="${baseline-5}">—</text>`:`<rect class="bar20" x="${w*(i+.19)}" width="${w*.62}" y="${Math.min(y(v),baseline)}" height="${Math.max(1,Math.abs(y(v)-baseline))}" rx="2" fill="${v<0?'#c74c35':i===all.length-1?'#145340':'#53ad91'}"/>`}
    ${i%Math.ceil(all.length/7)===0||i===all.length-1?`<text x="${w*(i+.5)}" y="151">${label}</text>`:''}</g>`
 }).join('')
 root.innerHTML=`<div class="row"><b>${metrics20[key]}趋势</b><small id="hover20">点击柱形查看当日调查</small></div>
 <svg viewBox="0 0 640 160" width="100%" aria-label="${metrics20[key]}趋势图"><path stroke="var(--line)" d="M0 ${baseline}H640"/>${columns}</svg>`
 root.querySelectorAll('[data-date]').forEach(g=>{
   g.onmouseenter=g.onfocus=()=>root.querySelector('small').textContent=g.getAttribute('aria-label')
   g.onclick=()=>openProbe('',r.source,g.dataset.date).catch(warn)
   g.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();g.onclick()}}
 })
}
function analysis20(r){
 if(!r.deep)return ''
 const d=r.deep,why={shop:'店铺',wh:'仓库',sku:'商品'},v=d.review,t=v.total
 const z=d.challenge
 const check=v.pick==='mix_test'?'分组退款占实付 '+(100*t.refund/t.paid).toFixed(2)+'%，'+(v.higher?'高于':'未超过')+'所选渠道整体水平。':v.pick==='cost_test'?'计入退款前，实付减成本及费用为 '+signed9(v.before)+'。':'其他条件不变，假设没有退款，贡献利润为 '+signed9(v.before)+'。'
 return `<div class="s20deep"><b>${esc(r.platform)} · 深入核查</b>
 ${d.steps.map(s=>'<p>'+why[s.pick]+' '+esc(s.name)+'　'+s.total.n+' 行 · 退款 '+yuan(s.total.refund)+' · 贡献利润 '+signed9(s.total.margin)+' <small>'+(s.reason?'模型选择':'本机选择')+'</small></p>').join('')}
 <p>${check}${t.n<5?' 样本不足五行，需核对原始记录。':''}</p><p><b>独立复算</b>　${z.broadened?'样本偏少，已回到更大的分组。':''}${z.level}范围 ${z.n} 行，贡献利润 ${signed9(z.margin)}。${z.note}</p><small>逐层查看同一组订单，金额不能相加。模型请求 ${d.calls} 次。${d.fallback?'模型结果不可用，已用本机规则完成。':''}</small></div>`
}
function paint20(box,r){
 const t=r.total,a=r.channel,refund=r.metric==='refund',names={paid:'实付',refund:'退款',goods:'销货成本',fee:'平台费',ship:'履约费'}
 const worst=r.drivers[0],stock=r.stock
 const signals=r.partial?'最新付款日未结束，暂停环比。':r.missing.length?'两期内 '+r.missing.length+' 天没有订单记录，暂停环比。':'对比 '+r.priorStart+' 至 '+r.priorEnd
 const prompt=refund?'退款最多':a.margin<0?'贡献利润为负':'贡献利润最低'
 const action=refund?'单日最高退款 '+yuan(r.worstDay.refund)+'。':r.lossDays?'其中 '+r.lossDays+' 天亏损，最低单日 '+signed9(r.worstDay.margin)+'。':'有记录的付款日均未亏损。'
 const delta=(k)=>r.prior?'较上期 '+(k==='n'?(t.n>r.prior.n?'+':'')+fmt4(t.n-r.prior.n):signed9(t[k]-r.prior[k])):'暂无可比数据'
 box.innerHTML=`<div class="s20canvas"><section class="s20left"><div class="s20metrics">${Object.keys(metrics20).map(k=>`<button data-metric="${k}" aria-pressed="false"><span>${metrics20[k]}</span><b>${money20(k,t[k])}</b><small>${delta(k)}</small></button>`).join('')}</div>
 <div class="s20chart"></div><small>${signals}　缺失日期留空，金额按付款日计算。</small></section>
 <aside class="s20find"><small>优先核查渠道</small><h2>${esc(r.platform)} · ${prompt}</h2><p>${a.n} 行订单，退款 ${yuan(a.refund)}，贡献利润 ${signed9(a.margin)}。${action}</p>
 <button class="primary" id="investigate20">调查 ${r.day.slice(5)} 的订单 ${icon('next',14)}</button>
 <p>${worst?worst.impact<0?'整体利润的最大负向因素是'+names[worst.field]+'，影响 '+signed9(worst.impact)+'。':'整体利润各项均无负向变化。':'缺少完整对照期，暂不判断利润变化原因。'}</p></aside></div>
 ${analysis20(r)}
 <details class="s20audit" ${r.focus==='stock'?'open':''}><summary>财务、运营与库存复核　·　金额核对通过　·　${stock?stock.count+' 个 SKU 现货不足 3 天':'未接入库存'}</summary>
 <div class="s20checks"><div><b>财务核算</b><p>实付 ${yuan(t.paid)}，扣除退款 ${yuan(t.refund)}、销货成本 ${yuan(t.goods)}、平台费 ${yuan(t.fee)}、履约费 ${yuan(t.ship)}。未扣固定开支。</p>
 ${r.prior?opTable(['项目','对利润变化的影响'],r.drivers.map(x=>[names[x.field],signed9(x.impact)])):''}</div>
 <div><b>运营复核</b><p>按日、按渠道汇总与明细一致。独立核算了订单行数和贡献利润。仅检查本批已有记录，不保证源表完整。</p><small>${r.missing.length?'缺记录日期 '+r.missing.join('、'):''}</small>
 <b>库存核查</b><p>${stock?'用近 7 天与 28 天未退款销量估算，未计在途。未匹配 '+stock.unmatched+' 个 SKU。':'此来源无联动库存，未推断库存风险。'}</p>
 ${stock?.top.length?opTable(['风险商品','可用','在途','可售天数'],stock.top.map(x=>[esc(x.sku),x.available,x.transit,x.cover])):''}</div></div></details>`
 const draw=k=>{
   box.querySelectorAll('[data-metric]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.metric===k)))
   chart20(box.querySelector('.s20chart'),r,k)
 }
 box.querySelectorAll('[data-metric]').forEach(b=>b.onclick=()=>draw(b.dataset.metric))
 draw(refund?'refund':'margin')
 box.querySelector('#investigate20').onclick=()=>openProbe('',r.source,r.day,r.platform).catch(warn)
}
let selected20='demo',days20=14
async function mount20(){
 const host=$('studio20'),form=$('command'),source=$('src20'),box=$('summary20'),range=$('range20')
 let ticket=0
 async function update(focus='auto',deep=false){
   const id=++ticket
   range.textContent=''
   box.textContent=deep?'核对订单、渠道和库存，完成后复核分组结果…':'正在核对订单…'
   host.querySelectorAll('[data-days]').forEach(b=>b.setAttribute('aria-pressed',String(+b.dataset.days===days20)))
   host.querySelectorAll('[data-focus]').forEach(b=>b.setAttribute('aria-pressed',String(deep&&b.dataset.focus===focus)))
   try{
     const r=await api('studio20',{source:source.value,days:days20,focus,deep,smart:deep&&!!$('smart')?.checked})
     if(!host.isConnected||id!==ticket)return
     range.textContent=r.first+' 至 '+r.last+(r.last<r.today?' · 历史数据':'')
     paint20(box,r)
     if(deep)box.querySelector(focus==='stock'?'.s20audit':'.s20deep')?.scrollIntoView({block:'nearest'})
   }catch(e){if(host.isConnected&&id===ticket)box.textContent=e.message}
 }
 form.onsubmit=e=>{
   e.preventDefault()
   const q=$('prompt').value.trim()
   const match=q.match(/^(?:请|帮我|请帮我)?(?:全面)?(?:检查|排查|分析|查看|追踪)?(?:最近|近)?(?:(7|14|30)天的?)?(经营情况|经营状况|全面检查|低利润|利润|退款|缺货|库存)[？?。]?$/)
   const full=/^(请|帮我|请帮我)?全面检查(一下)?(公司)?(最近)?的?经营情况([，,]有什么问题[，,]应该怎么解决)?[?？。]?$/.test(q)
   if(!q||match||full){
     if(match?.[1])days20=+match[1]
     return update(/退款/.test(q)?'refund':/利润/.test(q)?'margin':/库存|缺货/.test(q)?'stock':'auto',true)
   }
   if(isProbe(q))return openProbe(q,source.value).catch(warn)
   go(e.submitter,()=>propose(q,!!$('smart')?.checked))
 }
 host.querySelectorAll('[data-focus]').forEach(b=>b.onclick=()=>{$('prompt').value='';update(b.dataset.focus,true)})
 host.querySelectorAll('[data-days]').forEach(b=>b.onclick=()=>{days20=+b.dataset.days;update()})
 source.onchange=()=>{selected20=source.value;update()}
 $('probeHome').onclick=()=>openProbe('',source.value).catch(warn)
 $('buy20').onclick=()=>source.value==='demo'||source.value.startsWith('s5_')?newOp('buy',{source:source.value}):toast('请选择含库存和报价的联动批次')
 $('profit20').onclick=()=>newOp('profit',{source:source.value})
 $('catalog20').onclick=catalog20
 const meta=await api('bi')
 if(!host.isConnected)return
 for(const [id,name] of meta.batches)source.add(new Option(name,id))
 source.value=[...source.options].some(o=>o.value===selected20)?selected20:'demo'
 if(!ticket)await update()
}
function catalog20(){
 modal('MySQL 数据字典',`<form id="schema20" class="stack" autocomplete="off"><small>只读取本机 127.0.0.1:3306 所选库的表、字段和外键。请使用只读账号。不会向模型发送库结构或凭据。</small>
 <label>数据库<input name="database" value="chatbi_demo" required></label>
 <div class="two"><label>账号<input name="user" required></label><label>密码<input name="password" required autocomplete="off" type="password"></label></div>
 <div class="flex wrap"><button class="primary" value="schema">读取结构</button><button value="report">关联订单与明细，按渠道核算</button></div>
 <small>跨表核算仅支持 orders 与 order_items 标准字段。按 completed 状态统计，先检查主键、孤立明细和空金额。</small></form><div id="map20" class="stack section"></div>`,true)
 const f=$('schema20'),out=$('map20')
 f.oninput=()=>out.replaceChildren()
 f.onsubmit=e=>{
   e.preventDefault()
   const report=e.submitter.value==='report'
   go(e.submitter,async()=>{
     const data=Object.fromEntries(new FormData(f))
     f.elements.password.value=''
     out.replaceChildren()
     const r=await api('studio20/catalog',{...data,report})
     if(!f.isConnected||data.database!==f.elements.database.value)return
     const tables=Object.entries(r.tables)
     out.innerHTML=`<div class="notice">${esc(data.database)}　${tables.length} 张表或视图，${r.links.length} 个外键字段。${r.ready?'标准订单字段齐全，可核对订单与明细。':'未匹配标准订单字段，仅展示结构。'}</div>
     ${r.report?'<b>已完成订单 · 明细行金额与成本</b>'+opTable(['渠道','明细行','商品金额','商品成本','未扣退款及费用差额'],r.report.map(x=>[esc(x.channel),x.n,yuan(x.amount),yuan(x.cost),signed9(x.amount-x.cost)]))+'<small>按元展示，须核对币种。按 order_items.order_id 与 orders.id 关联，不含退款、平台费和履约费。</small>':''}
     ${r.links.length?opTable(['外键','关联目标'],r.links.map(([a,b,c,d])=>[esc(a+'.'+b),esc(c+'.'+d)])):''}
     ${tables.map(([name,cols])=>'<details><summary>'+esc(name)+' · '+cols.length+' 个字段</summary>'+opTable(['字段','类型','索引'],cols.map(row=>row.map(esc)))+'</details>').join('')}`
   })
 }
}
