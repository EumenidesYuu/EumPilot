let live4,opsTimer,opMeta
const yuan=n=>'¥'+(n/100).toLocaleString('zh-CN',{minimumFractionDigits:2,maximumFractionDigits:2})
const amount4=n=>'<b class="'+(n<0?'danger':'green')+'">'+(n>0?'+':'')+yuan(n)+'</b>'
const fmt4=n=>Number(n).toLocaleString()
const name4=k=>k==='buy'?'采购比价与预算':'利润变化归因'
const source4=id=>id==='demo'?'模拟 · 2026 年 6–11 月':opMeta?.batches.find(x=>x[0]===id)?.[1]||'导入订单'
const opTable=(head,rows)=>'<div class="scroll tablebox opTable"><table><thead><tr>'+head.map(x=>'<th>'+x+'</th>').join('')+'</tr></thead><tbody>'+rows.map(r=>'<tr>'+r.map(v=>'<td>'+v+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>'
const cards4=items=>'<div class="metrics section">'+items.map(([k,v])=>'<div class="box"><small>'+k+'</small><div class="num">'+v+'</div></div>').join('')+'</div>'
function select4(){return '<option value="demo">模拟 · 2026 年 6–11 月</option>'+opMeta.batches.map(([id,n,count,start,end])=>'<option value="'+id+'">'+esc(n)+' · '+count+' 单 · '+esc(start)+' 至 '+esc(end)+'</option>').join('')}
async function opsPage(k){
 clearTimeout(opsTimer)
 if(k==='usage')return usagePage()
 opMeta=await api('v4')
 if(current!==k)return
 if(k==='warehouse')return warehousePage()
 const pending=opMeta.recent.filter(x=>x.status==='待复核').length
 root.innerHTML=`<div class="row wrap"><h1>协作与回放</h1><button class="link" onclick="show('hub')">刷新记录</button></div><small>主管根据计算结果调度专业角色，金额由本地工具复核。</small>
 <div class="two section"><section class="box stack"><h2>采购比价与预算</h2><p>预测需求，扣除库存与在途，再比较价格、起订量与交期。超出预算时优先保障可售天数短的商品。</p><button class="primary" onclick="newOp('buy')">制定采购方案 →</button></section>
 <section class="box stack"><h2>利润变化归因</h2><p>核实两期贡献利润变化，按平台与费用拆解，继续下钻到商品或仓库。</p><button class="primary" onclick="newOp('profit')">分析利润 →</button></section></div>
 <div class="row section"><h2>决策记录</h2><small>最近 100 次 · ${pending} 份待复核</small></div>${opMeta.recent.length?opTable(['任务','数据来源','创建时间','状态',''],opMeta.recent.map(j=>[name4(j.req.kind),esc(source4(j.req.source)),j.created,badge(j.status),'<button class="link" data-id="'+j.id+'" onclick="openOp(this.dataset.id)">查看与回放 →</button>'])):'<div class="box empty section">执行后可在这里回放每个角色的判断。</div>'}`
}
async function newOp(kind,prior={}){
 opMeta=await api('v4')
 const buy=kind==='buy',text=prior.instruction||''
 const budget=prior.budget??20000
 modal(name4(kind),`<form class="stack" id="opForm"><label>任务说明<input id="goal4" maxlength="160" value="${esc(text)}" placeholder="${buy?'例如，热销优先':'例如，查看各仓库的贡献'}"></label>
 ${buy?`<label>经营数据来源<select required id="buySource5">${sources5()}</select></label><div class="notice" id="hint5"></div>
 <div class="two"><label>采购预算（元）<input type="number" id="budget" min="0" max="10000000" required value="${budget}"></label><label>安全库存（天）<input type="number" id="safety" min="0" max="60" required value="${prior.safety??5}"></label><label>最长交期（天）<input type="number" id="deadline" min="1" max="30" required value="${prior.deadline??7}"></label><label>首选条件<select id="policy"><option value="cost">含运费总价最低</option><option value="speed">最快交付</option></select></label></div>`:`<label>订单批次<select id="src4">${select4()}</select></label><div class="two"><label>基期<input required id="prior4" type="month" value="${prior.prior||'2026-10'}"></label><label>分析月份<input required id="month4" type="month" value="${prior.month||'2026-11'}"></label></div><small>按付款日统计。贡献利润 = 实付 − 退款 − 销货成本 − 平台费 − 履约费。请确认两个月份数据完整。</small>`}
 <small>以表单数值为准。只生成内部建议，需人工复核。</small>
 ${db.model?'<label><input type="checkbox" id="smart4"> 使用已连接模型选择工具顺序、重排策略或下钻方向，仅发送任务说明与策略</label>':'<small>本地策略模式 · 可在服务连接配置模型</small>'}
 <button class="primary" id="go4">确认执行</button></form>`)
 if(buy){$('buySource5').value=prior.source||'demo';$('buySource5').onchange=buyHint5;buyHint5();$('policy').value=prior.policy||(/最快|交期优先/.test(text)?'speed':'cost')}
 else{
 $('src4').value=prior.source||'demo'
 $('src4').onchange=()=>{const m=opMeta.batches.find(b=>b[0]===$('src4').value)?.[4].slice(0,7)||'2026-11';$('month4').value=m;const d=new Date(m+'-01T00:00Z');d.setUTCMonth(d.getUTCMonth()-1);$('prior4').value=d.toISOString().slice(0,7)}
 }
 if($('smart4'))$('smart4').checked=!!prior.smart
 $('opForm').onsubmit=e=>{e.preventDefault();go($('go4'),async()=>{
 const args=buy?{source:$('buySource5').value,budget:+$('budget').value,safety:+$('safety').value,deadline:+$('deadline').value,policy:$('policy').value}:{source:$('src4').value,prior:$('prior4').value,month:$('month4').value}
 const r=await api('v4/start',{kind,...args,instruction:$('goal4').value,smart:!!$('smart4')?.checked})
 pop.close();document.getElementById('opForm')?.remove();await openOp(r.id)
 })}
}
const trace4=logs=>logs.map(([time,role,tool,state,detail,ms])=>`<div class="trace4"><small>${time.slice(-8)}</small><b>${esc(role)}</b><div><strong>${esc(tool)}</strong>　${esc(state)} ${ms?' · '+ms+' ms':''}<small>${esc(detail)}</small></div></div>`).join('')
function replay4(){
 const logs=live4.logs
 modal('执行回放',`<div class="stack"><small>按实际事件顺序回放，每步间隔 0.65 秒。</small><input type="range" id="seek4" min="1" max="${logs.length}" value="1"><div class="row"><b id="position4"></b><button id="play4">暂停</button></div><div class="scroll" id="stream4" style="max-height:350px"></div></div>`,true)
 const seek=$('seek4'),play=$('play4');let playing=true
 function draw(){const i=+seek.value;$('position4').textContent=i+' / '+logs.length;$('stream4').innerHTML=trace4(logs.slice(0,i));$('stream4').scrollTop=$('stream4').scrollHeight;if(i===logs.length){playing=false;play.textContent='重新播放'}}
 seek.oninput=()=>{playing=false;play.textContent='继续';draw()}
 play.onclick=()=>{if(+seek.value===logs.length)seek.value=1;playing=!playing;play.textContent=playing?'暂停':'继续';draw()}
 draw();const h=setInterval(()=>{if(!pop.open||!seek.isConnected)return clearInterval(h);if(playing){seek.stepUp();draw()}},650)
}
async function openOp(id){
 clearTimeout(opsTimer);current='hub';shell();window.scrollTo(0,0)
 async function refresh(){
 const j=await api('v4/run/'+id)
 if(current!=='hub')return
 live4=j;const r=j.result,buy=j.req.kind==='buy'
 root.innerHTML=`<div class="row wrap"><button class="link" onclick="show('hub')">← 决策记录</button><div class="flex wrap">${j.logs.length?'<button onclick="replay4()">执行回放</button>':''}<button onclick="newOp(live4.req.kind,live4.req)" ${j.req.selected_skus?'disabled':''}>调整参数</button>${r?'<a href="/v4/export/'+id+'">导出 CSV</a>':''}</div></div>
 <div class="row wrap section"><h1>${name4(j.req.kind)}　${badge(j.status)}</h1>${j.status==='待复核'?'<button class="primary" onclick="review4()">人工复核</button>':''}</div>
 <small class="break">${esc(source4(j.req.source))}　·　${j.created}　·　${j.req.smart?'模型辅助':'本地策略'}　·　#${id.slice(0,10)}　${esc(j.req.instruction)}</small>
 ${j.note?'<div class="notice section">'+esc(j.note)+'</div>':''}
 ${r?(buy?buyResult(r,j.req):profitResult(r,j.req)):'<div class="section"></div>'}
 <details class="box section" ${r?'':'open'}><summary>执行轨迹 · ${j.logs.length} 条事件</summary>${trace4(j.logs)}</details>`
 if(r&&buy)purchaseLines()
 if(j.status==='运行中')opsTimer=setTimeout(()=>refresh().catch(warn),220)
 }
 await refresh()
}
function review4(){
 modal('人工复核',`<div class="stack"><p>仅记录内部复核结果，不会向供应商下单或付款。</p><textarea id="remark4" rows="3" maxlength="200" placeholder="退回时请填写原因"></textarea><div class="row"><button class="danger" onclick="sendReview(this,false)">退回</button><button class="primary" onclick="sendReview(this,true)">确认通过</button></div></div>`)
}
function sendReview(btn,approve){go(btn,async()=>{const id=live4.id;await api('v4/review/'+id,{approve,note:$('remark4').value});pop.close();await openOp(id)})}
function buyResult(r,q){
 return (q.selected_skus?`<div class="notice section">仅评估问数结果中的 ${q.selected_skus.length} 个 SKU。重新调整参数将重新选择范围，请在 AI 助手中修改关联计划。</div>`:"")+cards4([['预算',yuan(q.budget*100)],['建议采购 · 含运费',yuan(r.total)],['剩余预算',yuan(q.budget*100-r.total)]])+`
 <div class="notice section">${r.original?'初选 '+yuan(r.original)+' 超出预算，'+(r.priority==='volume'?'按预测日销量从高到低重排。':'按当前可售天数从短到长重排。'):'满足交期的报价按首选条件筛选。'} 已选 ${r.chosen.length} 项，暂缓 ${r.held.length} 项。<small>安全库存 ${q.safety} 天 · 最长交期 ${q.deadline} 天 · ${q.policy==='cost'?'总价优先':'交期优先'} · 按优先级分配，不保证全局最低价。</small></div>
 <div class="row wrap section"><h2>采购申请明细</h2><div class="flex"><select id="pScope" onchange="purchaseLines()"><option value="chosen">建议采购 (${r.chosen.length})</option><option value="held" ${r.chosen.length?'':'selected'}>暂缓 (${r.held.length})</option></select><input id="pFind" oninput="purchaseLines()" placeholder="搜索商品或供应商"></div></div><div id="pRows"></div>`
}
function purchaseLines(){
 const arr=live4.result[$('pScope').value],q=$('pFind').value.trim().toLowerCase()
 $('pRows').innerHTML=opTable(['商品','可售天数','缺口','供应商 / 原因','采购量','金额',''],arr.flatMap((x,i)=>[x.sku,x.name,x.vendor,x.why].join(' ').toLowerCase().includes(q)?[[esc(x.sku)+'<small>'+esc(x.name)+'</small>',x.cover,x.gap,esc(x.why||x.vendor),x.why?'—':x.qty,x.why?'—':yuan(x.total),'<button class="link" onclick="quote4('+i+')">比价依据</button>']]:[]))
}
function quote4(i){
 const x=live4.result[$('pScope').value][i],q=live4.req
 modal('报价明细 · '+esc(x.sku),`<div class="stack"><b>${esc(x.name)}</b><p>近 7 天和 28 天日均销量各占一半，预测每天 ${x.daily} 件。按未舍入日均量 × ${q.deadline+q.safety} 天向上取整，目标 ${x.target} 件。扣除可用 ${x.available} 件、在途 ${x.transit} 件，缺口 ${x.gap} 件。</p>
 ${opTable(['供应商','单价','起订量','运费','交期','准时率','含运费总价','结果'],x.options.map(o=>[esc(o.vendor),yuan(o.unit),o.moq,yuan(o.fee),o.lead+' 天',o.rate==null?'暂无记录':o.rate+'%',yuan(o.total),!o.eligible?'超交期':o.vendor===x.vendor&&!x.why?'建议':'备选']))}
 <small>采购量取起订量与缺口的较大值。仅模拟批次有历史准时率。每个 SKU 单独计运费。</small></div>`,true)
}
function profitResult(r,q){
 const labels=['实付','退款','销货成本','平台费','履约费'],peak=Math.max(1,...r.factors.map(Math.abs))
 const worst=r.rows[0],best=r.rows.at(-1)
 return cards4([[q.prior+' 贡献利润',yuan(r.previous)],[q.month+' 贡献利润',yuan(r.current)],['本期变化',amount4(r.delta)]])+`
 <div class="notice section">基期 ${fmt4(r.a[0])} 单，本期 ${fmt4(r.b[0])} 单。${worst.total<0?'下拉最多的是 '+esc(worst.name)+'，减少 '+yuan(-worst.total)+'。':''}${best.total>0?'增量最大的是 '+esc(best.name)+'，增加 '+yuan(best.total)+'。':''}金额分解只能说明各项贡献，具体经营原因需要进一步核实。</div>
 <section class="box section"><h2>各项对贡献利润的影响</h2><small>实付扣除退款、销货成本、平台费和履约费。费用增加记负贡献，减少记正贡献。</small>
 ${labels.map((l,i)=>`<div class="impact4"><b>${l}</b><div><i style="width:${Math.abs(r.factors[i])/peak*50}%;${r.factors[i]<0?'right:50%;background:#c84635':'left:50%'}"></i></div>${amount4(r.factors[i])}</div>`).join('')}
 <details><summary>查看两期金额</summary>${opTable(['期间',...labels],[[q.prior,...r.a.slice(1).map(yuan)],[q.month,...r.b.slice(1).map(yuan)]])}</details></section>
 <h2 class="section">平台贡献明细</h2>${opTable(['平台',...labels,'合计'],r.rows.map(x=>[esc(x.name),...x.impact.map(amount4),amount4(x.total)]))}
 <h2 class="section">${esc(r.channel)} · ${r.focus==='wh'?'仓库':'商品'}变化明细</h2><small>按总变化方向排序，最多展示 8 项。</small>${opTable([r.focus==='wh'?'仓库':'SKU',q.prior,q.month,'变化'],r.detail.map(([k,a,b])=>[esc(k),yuan(a),yuan(b),amount4(b-a)]))}`
}
async function warehousePage(selected='demo'){
 const meta=opMeta,months=meta.months,peak=Math.max(...months.map(x=>x[2]))
 root.innerHTML=`<div class="row wrap"><h1>数据中心</h1><div class="flex"><a href="/v4/template">订单模板</a><button class="link" id="load4">标准 CSV</button><button class="primary" id="load16">导入与合并订单</button></div></div>
 <section class="box stack section"><div class="row wrap"><div><h2>经营深度研判</h2><small>按退款或利润逐层定位，复核影响因素</small></div><div class="flex wrap"><button id="mysql16">本机 MySQL</button><button class="link" id="reason16">分析已导入批次 →</button></div></div></section>
 <section class="box stack section" id="source16" hidden></section><section class="box stack section" id="sourcePanel5"></section><small>内置模拟数据 · 2026 年 6–11 月 · ${meta.extra[1]} 家供应商 · ${fmt4(meta.extra[0])} 笔全额退款</small>
 <section class="box section"><div class="row wrap"><h2>模拟店群月度经营</h2><small>浅色净销售额 / 深色贡献利润（元）</small></div>
 <div class="periods4">${months.map(([d,p,v])=>`<div><strong>${fmt4(Math.round(v/100))}</strong><div style="height:92px"><i style="height:${v/peak*100}%"></i><i style="height:${p/peak*100}%"></i></div><b>${fmt4(Math.round(p/100))}</b><small>${d}</small></div>`).join('')}</div></section>
 <div class="row wrap section"><h2>原始记录</h2><select style="max-width:65%" id="batch4">${select4()}</select></div>
 <div id="tables4" class="flex wrap section">${meta.tables.map(t=>'<button class="seg" data-k="'+t.key+'">'+t.title+' '+fmt4(t.n)+'</button>').join('')}</div>
 <div class="row wrap section"><form id="find4" class="flex"><input id="term4" placeholder="按编号、SKU 或平台检索"><button>查询</button></form><button class="link" id="use4">用该批次分析利润 →</button></div>
 <div id="data4"></div><div id="pager4" class="row section"></div>`
 dataHome5().catch(warn)
 let k='orders',page=0,req=0
 $('batch4').value=selected
 $('load16').onclick=open16
 $('mysql16').onclick=()=>reason16Open(true)
 $('reason16').onclick=()=>reason16Open(false)
 source16(selected).catch(warn)
 async function read(){
 const id=++req,batch=$('batch4').value
 const linked=batch.startsWith('s5_')
 $('tables4').style.display=batch==='demo'||linked?'flex':'none'
 for(const button of $('tables4').querySelectorAll('[data-k]')){
   const t=meta.tables.find(x=>x.key===button.dataset.k)
   button.hidden=linked&&!['orders','stock','offers'].includes(t.key)
   button.textContent=t.title+(linked?'':' '+fmt4(t.n))
 }
 document.querySelectorAll('[data-k]').forEach(el=>el.classList.toggle('chosen',el.dataset.k===k))
 const result=await api('v4/table?'+new URLSearchParams({source:batch,k,page,q:$('term4').value.trim()}))
 if(!document.getElementById('data4')||id!==req)return
 if(batch.startsWith('u16_')){
   result.cols.splice(0,1,'店铺','订单行号')
   result.rows=result.rows.map(([key,...values])=>{const [shop,,id]=JSON.parse(key);return [shop,id,...values]})
 }
 $('data4').innerHTML=opTable(result.cols,result.rows.map(row=>row.map(esc)))
 $('pager4').innerHTML=`<small>${fmt4(result.n)} 行　·　第 ${page+1} / ${Math.max(1,Math.ceil(result.n/30))} 页</small><div class="flex"><button id="prev4" ${page?'':'disabled'}>上一页</button><button id="next4" ${(page+1)*30<result.n?'':'disabled'}>下一页</button></div>`
 $('prev4').onclick=()=>{page--;read()};$('next4').onclick=()=>{page++;read()}
 }
 function reset(key){page=0;k=key;$('term4').value='';read()}
 $('batch4').onchange=()=>{reset('orders');source16($('batch4').value).catch(warn)}
 document.querySelectorAll('[data-k]').forEach(el=>el.onclick=()=>reset(el.dataset.k))
 $('find4').onsubmit=e=>{e.preventDefault();page=0;read()}
 $('use4').onclick=async()=>{const source=$('batch4').value;await newOp('profit',{source});if(source!=='demo')$('src4').onchange()}
 $('load4').onclick=()=>{
 modal('导入订单批次',`<div class="stack"><small>UTF-8 CSV，最大 15 MB。按模板填列，件数为正整数，金额为非负人民币元。退款不超过实付，销货成本填退货冲回后的金额。同一文件订单号须唯一。仅用于问数和利润分析，保存在本机。</small><input type="file" id="file4" accept=".csv"><button class="primary" id="upload4">导入并检查</button></div>`)
 $('upload4').onclick=()=>go($('upload4'),async()=>{
 const fd=new FormData(),f=$('file4').files[0];if(!f)throw Error('请选择 CSV');fd.set('file',f)
 const x=await api('v4/import',fd);pop.close();opMeta=await api('v4');await warehousePage(x.id)
 })
 }
 await read()
}
async function usagePage(){
 const x=await api('v4/usage'),[n,tokens,fee,priced,known,ok]=x.totals
 if(current!=='usage')return
 root.innerHTML=`<div class="row wrap"><h1>模型与用量</h1><button class="primary" onclick="settings()">管理模型连接</button></div>
 ${cards4([['累计请求',fmt4(n)],['已知 Tokens',fmt4(tokens||0)],['已计价费用',priced?'¥'+fee.toFixed(6):'—']])}
 <section class="box section stack"><h2>${esc(x.model||'尚未配置模型')}</h2><small>从 4.0 开始记录。成功响应 ${ok||0} 次，${n-known} 次用量未知，${n-priced} 次未计价。按接口返回的输入和输出量估算，单价仅影响后续调用，未计缓存折扣。</small>
 ${x.model?`<div class="two"><label>输入单价（元 / 百万 Token）<input id="in4" type="number" min="0" value="${esc(x.prices[0])}"></label><label>输出单价（元 / 百万 Token）<input id="out4" type="number" min="0" value="${esc(x.prices[1])}"></label></div><button id="save4">保存本模型单价</button>`:''}</section>
 <h2 class="section">最近 100 次请求</h2>${x.logs.length?opTable(['时间','场景','模型','输入','输出','总计','预估费用','耗时','响应'],x.logs.map(([at,role,m,a,b,t,f,ms,ok])=>[at,esc(role),esc(m),a??'—',b??'—',t??'—',f==null?'—':'¥'+f.toFixed(6),ms+' ms',ok?'成功':'异常'])):'<div class="box section">暂无模型请求。本地计算不会产生模型用量。</div>'}`
 if($('save4'))$('save4').onclick=()=>go($('save4'),async()=>{await api('v4/prices',{input:$('in4').value,output:$('out4').value});toast('已保存');await usagePage()})
}


