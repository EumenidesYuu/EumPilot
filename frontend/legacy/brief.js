let lastScan14=null,briefLast7=null,briefReq7=0
async function pollBrief7(){
 try{
   const s=await api('brief/status')
   if(lastScan14!==null&&s.scan.last&&lastScan14!==s.scan.last&&s.scan.pending)toast('平台巡检发现 '+s.scan.pending+' 个异常平台，请刷新经营日报查看')
   lastScan14=s.scan.last
   s.count+=s.scan.total
   const btn=$('briefCount7')
   if(btn){btn.textContent=s.error?'!':s.count;btn.hidden=!s.count&&!s.error}
   if(briefLast7!==null&&s.last&&s.last!==briefLast7&&current!=='brief')toast('新经营日报已生成，请打开经营日报查看')
   if(briefLast7!==null&&s.last&&s.last!==briefLast7&&current==='brief'&&!busy)toast('新日报已生成，刷新查看最新记录')
   briefLast7=s.last
 }catch{}
}
setInterval(pollBrief7,30000)
async function briefingPage(){
 const state=await api('brief')
 if(current!=='brief')return
 const q=state.rule
 root.innerHTML=`<div class="row wrap"><h1>经营日报</h1><div class="flex wrap"><button class="link" onclick="show('brief')">刷新</button><button id="schedule7">定时与预警设置</button></div></div>
 <div class="notice row wrap"><div><b>${q.enabled?'每天 '+esc(q.at)+' · 北京时间':'定时生成未开启'}</b><small>${q.enabled?(state.ran?'今日已自动生成':'应用运行时检查，当天错过后补生成'):'可直接生成本地日报'} · ${esc(label7(q.source))} · 不自动外发</small></div><button class="primary" id="run7">立即生成</button></div>
 ${state.error?'<p class="notice warn">'+esc(state.error)+'</p>':''}
 <div class="row wrap section"><label class="fill">本次数据来源<select id="data7">${options7()}</select></label><label class="fill">最近 60 份报告<select id="history7"></select></label></div>
 <section id="monitor14" class="box stack"></section>
 <div id="report7" class="section stack"></div>`
 function label7(id){return id==='demo'?'模拟店群':id==='latest'?'最近导入的联动批次':state.sources.find(x=>x[0]===id)?.[1]||'原批次不可用'}
 function options7(){return '<option value="demo">模拟店群 · 2026-11-30</option><option value="latest">最近导入的联动批次</option>'+state.sources.map(([id,n,d])=>`<option value="${esc(id)}">${esc(n)} · ${esc(d)}</option>`).join('')}
 function history(){
   $('history7').innerHTML=state.history.map(r=>`<option value="${r.id}">${r.n&&!r.seen?'● ':''}${esc(r.at)} · ${r.auto?'定时':'手动'} · ${esc(r.title)}</option>`).join('')||'<option>暂无记录</option>'
 }
 history()
 $('data7').value=q.source
 mount14($('monitor14'),q).catch(warn)
 const view=async(id)=>{
   const seq=++briefReq7,box=$('report7')
   if(!id){box.innerHTML='<div class="box empty">选择数据来源，点击「立即生成」查看经营指标、销售趋势和库存风险。</div>';return}
   const r=await api('brief/'+id)
   if(!box.isConnected||seq!==briefReq7)return
   $('history7').value=id
   const peak=Math.max(1,...r.trend.map(([,v])=>v?v[1]-v[2]:0))
   box.innerHTML=`<div class="row wrap"><div><h2>${esc(r.day)} · ${esc(r.title)}</h2><small>生成于 ${esc(r.created)} 北京时间 · ${r.orders} 行订单 · ${r.scheduled?'定时':'手动'}</small></div>
   <div class="flex wrap"><button id="probeBrief">单日利润调查</button><a href="/brief/${r.id}.xlsx">导出 Excel</a><button id="push7">${r.sent==='未发送'?'预览飞书摘要':esc(r.sent)}</button></div></div>
   ${cards4([['净销售额',yuan(r.net)],['贡献利润',yuan(r.profit)],['退款额',yuan(r.refund)],['较前七天日均',r.diff==null?'无基准':(r.diff>0?'+':'')+r.diff+'%']])}
   <section id="council8" class="box"></section>
   <section class="box stack"><div class="row wrap"><h2>需关注 · ${r.alerts.length}</h2>${r.alerts.length?(r.seen?'<small>已阅</small>':'<button id="seen7">标记已阅</button>'):''}</div>
   ${r.alerts.map(s=>'<div class="notice warn">'+esc(s)+'</div>').join('')||'未触发所设阈值。'}
   <small>降幅 ≥ ${r.rule.decline}% · 退款金额占比 ≥ ${r.rule.refund}% · 现货不足 ${r.rule.cover} 天。${r.risk===null?'单表导入不检查库存。':''}</small></section>
   <div class="box"><h2>净销售额趋势 · 元</h2><div class="periods4">${r.trend.map(([d,v])=>`<div><strong>${v?fmt4((v[1]-v[2])/100):'无记录'}</strong><div style="height:90px"><i style="opacity:1;height:${v?(v[1]-v[2])*88/peak:0}px"></i></div><b>${esc(d.slice(5))}</b></div>`).join('')}</div></div>
   <h2>各平台表现</h2>${opTable(['平台','订单行','实付','退款','净销售额','贡献利润'],r.platforms.map(([k,n,p,f,x])=>[esc(k),n,yuan(p),yuan(f),yuan(p-f),yuan(x)]))}
   ${r.risk?.length?`<div class="row wrap"><h2>现货预警 · ${r.risk.length} 个 SKU</h2><button id="buy7">用同批次测算补货 →</button></div><small>现货不计在途。展示可售天数最短的前 50 项，全部明细见 Excel。补货测算覆盖批次近期有销量的商品。</small>${opTable(['SKU','商品','可用','在途','预测日销量','可售天数'],r.risk.slice(0,50).map(x=>x.map(esc)))}`:''}
   <details class="box"><summary>计算口径与来源</summary><p class="break">批次 ${esc(r.source)}。以最新付款日为数据日期。净销售额为实付减退款，贡献利润再扣除销货成本、平台费和履约费。缺少前七天中任一天的记录时不计算降幅，当天尚未结束时不触发降幅预警。库存预测取近 7 天和 28 天无退款日均销量的平均值。</p></details>`
   $('probeBrief').onclick=()=>openProbe('',r.source,r.day)
   mountCouncil8(r).catch(warn)
   if($('buy7'))$('buy7').onclick=()=>newOp('buy',{source:r.source})
   if($('seen7'))$('seen7').onclick=()=>go($('seen7'),async()=>{
      await api('brief/'+id+'/seen',{})
      const entry=state.history.find(h=>h.id===id)
      if(entry)entry.seen=true
      if(box.isConnected&&seq===briefReq7){history();await view(id)}
      pollBrief7()
   })
   $('push7').onclick=()=>{
      modal('飞书摘要预览',`<div class="stack"><p class="notice break" style="white-space:pre-wrap">${esc(r.summary)}</p><small>${state.hook?'仅发送以上文字到已配置的飞书群，请核对数据日期和目标群。':'未配置飞书，仍可复制摘要。'} 当前状态 · ${esc(r.sent)}</small><div class="row wrap"><button id="copy7">复制摘要</button>${state.hook&&['未发送','发送失败'].includes(r.sent)?'<button class="primary" id="send7">确认发送到飞书</button>':''}</div></div>`)
      $('copy7').onclick=async()=>{await navigator.clipboard.writeText(r.summary);$('copy7').textContent='已复制'}
      if($('send7'))$('send7').onclick=()=>go($('send7'),async()=>{
         const out=await api('brief/'+id+'/send',{confirm:true})
         pop.close();toast(out.sent==='待核实'?'送达状态未知，请到群内核实，系统不会重发。':out.sent)
         if(box.isConnected)await view(id)
      })
   }
 }
 $('history7').onchange=e=>view(e.target.value)
 $('run7').onclick=()=>go($('run7'),async()=>{
    const r=await api('brief/run',{...q,source:$('data7').value})
    if(!$('history7'))return
    state.history.unshift({id:r.id,title:r.title,at:r.created,n:r.alerts.length})
    state.history.length=Math.min(60,state.history.length)
    history();await view(r.id);pollBrief7()
 })
 $('schedule7').onclick=()=>{
   modal('定时与预警设置',`<form class="stack" id="settings7"><label><input type="checkbox" id="enable7" ${q.enabled?'checked':''}> 每天自动生成本地日报</label>
   <label><input type="checkbox" id="auto14" ${q.monitor?'checked':''}> 自动巡检默认来源的各平台</label>
   <small>独立于定时日报，应用运行时每 20 秒检查一次。新批次、阈值变化或当日结束后生成记录。只在应用内提醒。</small>
   <label>北京时间<input type="time" id="at7" required value="${esc(q.at)}"></label><label>默认来源<select id="source7">${options7()}</select></label>
   <div class="two"><label>净销售额下降（%）<input type="number" required min="1" max="100" id="decline7" value="${q.decline}"></label><label>退款金额占比（%）<input type="number" required min="1" max="100" id="refund7" value="${q.refund}"></label></div>
   <label>现货不足（天）<input type="number" required min="1" max="30" id="cover7" value="${q.cover}"></label>
   <small>应用需运行，可隐藏到托盘。每天仅自动生成一次，当天过点会补生成。固定批次不会自动更新，选择最近导入的联动批次可配合自动收件。发送到飞书需单独确认。</small>
   <button class="primary">保存设置</button></form>`)
   $('source7').value=q.source
   $('settings7').onsubmit=e=>{e.preventDefault();go(e.submitter,async()=>{
     await api('brief/settings',{source:$('source7').value,enabled:$('enable7').checked,monitor:$('auto14').checked,at:$('at7').value,cover:+$('cover7').value,refund:+$('refund7').value,decline:+$('decline7').value})
     pop.close();show('brief')
   })}
 }
 await view(state.history[0]?.id)
}
