const probeExample='2026年11月30日抖音为什么亏钱？'
function isProbe(q){
 return /昨天|昨日|今天|今日|前天|\d+月\d+[日号]|\d{4}[-/]\d+[-/]\d+/.test(q)&&/利润|赚钱|赚了|亏钱|亏损|亏了|盈亏/.test(q)
}
function signed9(n){
 return (n<0?'−':n>0?'+':'')+yuan(Math.abs(n))
}
function change9(n){
 return n==null?'无基准':signed9(n/7)
}
function probeView(r){
 const labels=['实付','退款','销货成本','平台费','履约费']
 const checks=['核对销量、成交价和折扣','核对退款订单与售后记录','核对进货单价与商品结构','核对扣点和平台服务费','核对运费和履约账单']
 const low=r.groups.sku.lowest[0]
 const negative=r.groups.platform.lowest.filter(t=>t.profit<0)
 const drag=r.factors7?Math.min(...r.factors7):0
 const i=r.factors7?.indexOf(drag)
 const refundLeader=r.groups.sku.refunds[0]
 const refundTip=i===1&&refundLeader?' 退款最高的商品 '+esc(refundLeader.name)+' 当日退款 '+yuan(refundLeader.refund)+'。':''
 const bridge=drag<0?'相对前七天日均，'+labels[i]+'变化拖累利润 '+yuan(-drag/7)+'，建议先'+checks[i]+'。'+refundTip:''
 const message=low?.profit<0?'商品中贡献利润最低的是 '+esc(low.name)+'（'+signed9(low.profit)+'）。':'当日没有贡献利润为负的商品。'
 const net=r.values[0]-r.values[1]
 const factors=labels.map((name,i)=>[name,yuan(r.values[i]),change9(r.factors7?.[i])])
 return `<div class="probeHeader"><div><h2>${esc(r.title)} · ${esc(r.platform||'全部平台')}</h2><small>付款日 ${r.day}　${r.orders} 行订单　生成于 ${r.at} 北京时间</small></div>
 <div class="flex"><button id="reviseScope9" class="link">调整条件</button><button id="copyProbe" class="link">复制摘要</button><button class="plain" aria-label="关闭调查" onclick="pop.close()">×</button></div></div>
 <div class="probeKpi">${[['贡献利润',signed9(r.profit)],['较前七天日均',change9(r.change7)],['净销售额',yuan(net)],['退款金额',yuan(r.values[1])]].map(([label,v])=>`<div><small>${label}</small><b class="${v.startsWith('−')?'drop9':''}">${v}</b></div>`).join('')}</div>
 ${r.partial?'<p class="notice warn">今天尚未结束，仅核对已入账金额。</p>':r.missing.length?'<p class="notice warn">此前七天缺少订单记录（'+r.missing.join('、')+'），未计算日均差额。</p>':''}
 <div class="notice" id="finding9"><b>${r.profit<0?'当日贡献利润为负':r.profit===0?'当日贡献利润为零':'当日贡献利润为正'}</b>　${!r.platform&&negative.length?'其中 '+esc(negative[0].name)+' 贡献利润为 '+signed9(negative[0].profit)+'。':''}${message}${bridge}</div>
 <details id="case13"><summary>深入调查与决策记忆</summary><div class="stack"></div></details>
 <details id="review10"><summary>经营复查 · 用后续订单验证目标</summary>
 <small>原付款日 ${r.day} · ${esc(r.platform||'全部平台')}。请确认前后店铺和订单口径一致。每份调查保留最近一次成功复查。</small>
 <form><label>后续订单批次<select name="source" required></select></label>
 <label>对比时间<select name="period"><option value="next">次日</option><option value="week">后七天日均</option><option value="weekday">下周同一天</option></select></label>
 <label>每行履约费降幅 (%)<input name="target" type="number" min="0" max="100" value="10" required></label>
 <button class="primary">复查并保存</button></form><article aria-live="polite"></article></details>
 <details><summary>核对实付与四项扣减</summary>${opTable(['项目','当日金额','对利润变化的贡献'],factors)}
 <small>贡献利润＝实付－退款－销货成本－平台费－履约费，未扣固定开支。按原订单付款日统计。各维度解释同一变化，请勿相加。金额四舍五入到分。</small></details>
 <div class="flex wrap" id="choices9">${['哪些商品影响最大','哪些商品亏损','按仓库看','退款最多的商品',...(!r.platform?['按平台看']:[]),'履约费降10%',...(r.profit<0?['如何保本']:[])].map(t=>`<button type="button" class="seg">${t}</button>`).join('')}</div>

 <div class="flex wrap"><button id="guide91" class="link" type="button">下一步查什么</button><small>${db.model?'<label><input type="checkbox" id="smart91"> 允许模型选方向 · 仅发送分类标记和核查选项，最多两次</label>':'本地核查 · 可接着问“换成仓库呢”'}</small></div>
 <span id="feedback9" role="alert" class="error"></span><form id="follow9" class="flex"><input aria-label="继续追问" maxlength="90" placeholder="继续追问，例如：换成按仓库看、履约费降20%" required><button class="primary">追问</button></form>
 <div id="answers9" aria-live="polite"></div>
 <small>追问沿用本次数据快照。金额变化只能定位核查方向，业务原因需要进一步核实。</small>`
}
function answer9(r,q){
 const t=q.replace(/[，。？?！!\s]/g,'').replace(/^(帮我|请|再|换成|那|看看)/,'').replace(/呢$/,'')
   .replace(/^退款最多的是哪个商品$/,'退款最多的商品')
   .replace(/^哪些商品对利润影响最大$/,'哪些商品影响最大')
   .replace(/^哪个商品亏得最多$/,'哪个商品亏损最多')
   .replace(/^哪个仓库亏得最多$/,'哪个仓库亏损最多')
 if(/^(如何保本|怎么保本|保本|怎么扭亏|如何扭亏|履约费降多少能保本)$/.test(t)){
   if(r.profit>=0)return '当日贡献利润已不低于零，仍需核对固定开支。'
   const gap=-r.profit,shipping=r.values[4]
   if(shipping<gap)return '即使履约费降至零，贡献利润仍差 '+yuan(gap-shipping)+' 才能保本。需另查成交价和其他成本。'
   const pct=Math.ceil(gap*10000/shipping)/100
   return '其他条件不变，履约费从 '+yuan(shipping)+' 降到 '+yuan(shipping-gap)+' 即可使贡献利润达到零。需节省 '+yuan(gap)+'，降幅约 '+pct.toFixed(2)+'%（向上取整至小数点后两位）。未计固定开支。'
 }
 const saving=t.match(/^(?:如果)?(?:履约费|运费)(?:下降|减少|降低|降)(\d{1,3})[%％](?:会怎样|怎么样|能省多少|利润是多少)?$/)
 if(saving&&+saving[1]<=100){
   const diff=Math.round(r.values[4]*Number(saving[1])/100)
   return '仅改变当日履约费，其他条件不变。预计节省 '+yuan(diff)+'，试算贡献利润为 <b>'+signed9(r.profit+diff)+'</b>。未修改原始数据。'
 }
 if(!/^(?:按|看|哪些|哪个|哪几个|当日|当天|退款最多的|退款最高的|查看|分析|亏损的|最亏的)*(?:商品|sku|仓库|平台|退款)(?:看|亏损|亏钱|影响最大|拖累最大|变化最大|最低|退款最多|退款最高|最亏钱|亏损最多|排名|分布|情况|如何|有哪些|的商品)*$/i.test(t))
   throw Error('请在当前范围内追问商品、仓库、平台、退款，或输入“履约费降10%”。更换日期或平台请重新调查。')
 const dim=t.includes('仓库')?'wh':t.includes('平台')?'platform':'sku'
 if(dim==='platform'&&r.platform)throw Error('当前只分析了一个平台。若要比较平台，请选择全部平台并重新调查。')
 const mode=t.includes('退款')?'refunds':/影响|变化|拖累/.test(t)?'changes':'lowest'
 let rows=r.groups[dim][mode]
 if(mode==='changes'&&r.change7==null)throw Error('没有完整的七日基准，暂时无法比较变化。可查看当日亏损商品。')
 if(mode==='lowest'&&t.includes('亏'))rows=rows.filter(x=>x.profit<0)
 if(mode==='changes'&&t.includes('拖累'))rows=r.groups[dim].drag
 const title=mode==='changes'?(t.includes('拖累')?'按利润拖累金额排序':'按利润变化绝对值排序'):mode==='lowest'?'按当日贡献利润从低到高排列':'按当日退款金额从高到低排列'
 if(!rows.length)return mode==='refunds'?'当日没有退款。':mode==='changes'?'没有符合条件的变化。':'当日没有符合条件的亏损项。'
 return '<small>'+title+'，最多展示 5 项</small>'+opTable([{sku:'商品 SKU',wh:'仓库',platform:'平台'}[dim],'当日订单行','退款金额','贡献利润','较前七天日均'],rows.map(x=>[esc(x.name),x.orders,yuan(x.refund),signed9(x.profit),change9(x.change7)]))
}
function resolve91(q,ctx){
 const t=q.replace(/[，。？?！!\s]/g,'').replace(/^(再|那|换成|换到|改成|看看|看)+/,'').replace(/呢$/,'')
 const switched=t.match(/^按?(商品|sku|仓库|平台)看?$/i)
 if(switched&&/换成|换到|改成/.test(q))return resolve91(switched[1],ctx)
 const name={wh:'仓库',sku:'商品',platform:'平台'}[ctx.focus]
 if(ctx.shipping&&/^(?:降|降低)?\d{1,3}[%％]$/.test(t))return '履约费降'+t.replace(/^降低?/,'')
 if(/^(商品|sku|仓库|平台)$/i.test(t))return {refunds:'退款最多的'+t,changes:t+'影响最大',drag:t+'拖累最大',lowest:t+(ctx.loss?'亏损':'最低')}[ctx.metric]
 if(/^(退款|退款最多|亏损|影响最大|拖累最大|哪个影响最大|哪个亏得最多)$/.test(t))return t.includes('退款')?'退款最多的'+name:name+(t.includes('亏')?'亏损':t.replace('哪个',''))
 return q
}
function guidance91(r,data){
 const labels={sku:'商品',wh:'仓库',platform:'平台'}
 const lines=data.steps.map(({pick,model},i)=>{
   const [dim,m]=pick.split('.'),row=r.groups[dim][m][0]
   const share=r.values[1]>0?(100*row.refund/r.values[1]).toFixed(1):0
   const reason={
     refunds:'退款最高，金额 '+yuan(row.refund)+'，占当日退款 '+share+'%。核对售后原因和退款流水。',
     lowest:'贡献利润最低，为 '+signed9(row.profit)+'。核对实付、进货成本和履约账单。',
     drag:'较前七天日均少赚 '+yuan(-row.change7/7)+'。核对订单量与单笔利润。',
     changes:'贡献利润变化最大，较前七天日均 '+change9(row.change7)+'。核对成交价和订单量。'
   }[m]
   return '<p style="margin:10px 0"><b>'+(i?'再查':'先查')+labels[dim]+' · '+esc(row.name)+'</b>　'+(model?'模型选择 · ':'本地选择 · ')+reason+'</p>'
 })
 const status=data.fallback?'模型不可用或结果无效，余下步骤已用本地规则。':''
 const driver=data.driver?'最大负向因素为'+data.driver+'。':r.change7==null?'缺少完整基准，仅查当日。':'各项均无负向变化。'
 return '<small>'+status+driver+' 以下金额来自同一快照，不可叠加。</small>'+lines.join('')+(r.profit<0?'<div><b>保本试算</b>　'+answer9(r,'保本')+'</div>':'')
}
function review10(box,r){
 const panel=box.querySelector('#review10'), form=panel.querySelector('form'),result=panel.querySelector('article')
 const source=form.elements.source,period=form.elements.period,target=form.elements.target,btn=form.querySelector('button')
 const url='probe/'+r.id+'/review'
 for(const option of $('source9').options){
   if((option.value==='demo')===(r.source==='demo'))source.append(option.cloneNode(true))
 }
 source.value=r.source
 const ratio=(a,b)=>b?(100*a/b).toFixed(2)+'%':'无实付'
 function paint(v){
   const d=v.daily.length,n=v.orders,b=r.orders
   const status=v.met==null?'原履约费为零，无法判断降幅':v.met?'履约降幅达标':'履约降幅未达标'
   const key=Math.abs(v.unit)>=Math.abs(v.volume)?'每行利润':'订单行数'
   const advice=v.delta===0?'日均利润持平':(v.delta>0?'日均利润增加':'日均利润减少')+'，主要看'+key
   const rows=[
     ['日均贡献利润',signed9(r.profit),signed9(r.profit+v.delta)],
     ['日均订单行',b,+(n/d).toFixed(2)],
     ['每行贡献利润',signed9(r.profit/b),signed9(v.profit/n)],
     ['每行履约费',yuan(r.values[4]/b),yuan(v.ship/n)],
     ['退款金额 / 实付',ratio(r.values[1],r.values[0]),ratio(v.refund,v.paid)]
   ]
   result.innerHTML=`<small>已保存 · ${esc(v.title)} · ${esc(r.platform||'全部平台')} · ${v.daily[0].day}${d>1?' 至 '+v.daily[d-1].day:''} · ${v.at}</small>
   <div class="notice"><b>${advice}　${signed9(v.delta)}</b><br>订单行数影响 ${signed9(v.volume)}　每行利润影响 ${signed9(v.unit)}<br>每行履约费降低 ${v.target}% 的目标 · ${status}</div>
   ${opTable(['经营指标',r.day,d>1?'后七天':v.daily[0].day],rows)}
   <small>订单行数影响按原每行利润估算，余差计入每行利润影响。达标按未舍入金额判断。商品组合、促销等也可能影响结果，不能据此认定措施有效。</small>
   ${d>1?'<details><summary>查看七天明细</summary>'+opTable(['付款日','订单行','贡献利润'],v.daily.map(x=>[x.day,x.orders,signed9(x.profit)]))+'</details>':''}`
 }
 form.oninput=()=>{result.replaceChildren()}
 form.onsubmit=async e=>{
   e.preventDefault()
   if(btn.disabled)return
   btn.disabled=true
   const body={source:source.value,period:period.value,target:Number(target.value)}
   source.disabled=period.disabled=target.disabled=true
   try{paint(await api(url,body))}
   catch(e){result.textContent=e.message}
   finally{btn.disabled=source.disabled=period.disabled=target.disabled=false}
 }
 btn.disabled=true
 form.hidden=true
 api(url).then(v=>{
   if(v.daily){
     period.value=v.period
     target.value=v.target
     if([...source.options].some(o=>o.value===v.source))source.value=v.source
     paint(v)
     panel.querySelector('summary').textContent='经营复查 · 已保存上次结果'
   }
 }).catch(e=>result.textContent=e.message).finally(()=>{btn.disabled=form.hidden=false})
 panel.ontoggle=()=>{if(panel.open)panel.scrollIntoView({block:'start'})}
}

function render9(box,r){
 box.innerHTML=probeView(r)
 review10(box,r)
 case13Init(box,r)
 const form=box.querySelector('#follow9'),input=form.querySelector('input'),guide=box.querySelector('#guide91')
 const ctx={focus:'sku',metric:'lowest'}
 let turn=0
 function showAnswer(q,html){
   const answers=box.querySelector('#answers9')
   answers.insertAdjacentHTML('afterbegin','<section><b>'+esc(q)+'</b><div>'+html+'</div></section>')
   if(answers.children.length>6)answers.lastElementChild.remove()
   box.querySelector('#feedback9').textContent=''
   if(answers.children.length>1)box.querySelector('#choices9').scrollIntoView({block:'start'})
 }
 async function investigate(){
   if(guide.disabled)return
   const id=++turn
   guide.disabled=true
   guide.textContent='核查中…'
   try{
     const data=await api('probe/'+r.id+'/advice',{smart:!!box.querySelector('#smart91')?.checked,focus:ctx.focus,metric:ctx.metric})
     if(!guide.isConnected||id!==turn)return
     showAnswer('下一步查什么',guidance91(r,data))
     ;[ctx.focus,ctx.metric]=data.steps[0].pick.split('.')
     ctx.loss=ctx.shipping=false
   }catch(e){if(guide.isConnected&&id===turn)box.querySelector('#feedback9').textContent=e.message}
   finally{guide.disabled=false;guide.textContent='下一步查什么'}
 }
 guide.onclick=investigate
 const ask=q=>{
   if(/^(下一步查什么|先查什么|怎么办|怎么改善)[？?]?$/.test(q.trim())){input.value='';return investigate()}
   try{
     const actual=resolve91(q,ctx)
     const html=answer9(r,actual)
     turn++
     ctx.shipping=/[%％]/.test(actual)
     if(!ctx.shipping&&!/保本|扭亏/.test(actual)){
       ctx.focus=actual.includes('仓库')?'wh':actual.includes('平台')?'platform':'sku'
       ctx.metric=actual.includes('退款')?'refunds':actual.includes('拖累')?'drag':/影响|变化/.test(actual)?'changes':'lowest'
       ctx.loss=actual.includes('亏')
     }
     showAnswer(q+(actual!==q?' · '+actual:''),html)
     input.value=''
   }catch(e){box.querySelector('#feedback9').textContent=e.message}
 }
 box.querySelectorAll('#choices9 button').forEach(btn=>btn.onclick=()=>ask(btn.textContent))
 form.onsubmit=e=>{e.preventDefault();ask(input.value)}
 const initial=r.profit<0?'哪些商品亏损':r.change7<0?'哪些商品拖累最大':!r.platform?'按平台看':r.change7?'哪些商品影响最大':'按商品看'
 ask(initial)
 box.querySelector('#reviseScope9').onclick=()=>{pop.scrollTop=0;$('source9').focus({preventScroll:true})}
 box.scrollIntoView({block:'start'})
 box.querySelector('#copyProbe').onclick=async e=>{
   const lines=[r.day+' '+r.title+' · '+(r.platform||'全部平台'),'贡献利润 '+signed9(r.profit)+'，较前七天日均 '+change9(r.change7)+'，退款 '+yuan(r.values[1]),box.querySelector('#finding9').textContent,'本地试算，业务原因待核实。']
   await navigator.clipboard.writeText(lines.join('\n'))
   e.target.textContent='已复制'
 }
}


async function openProbe(question='',source='demo',day='',platform=''){
 const [catalog,recent]=await Promise.all([api('bi'),api('probe')])
 const sources=[['demo','模拟店群','2026-06-01','2026-11-30'],...catalog.batches]
 if(!sources.some(x=>x[0]===source))throw Error('原数据批次不可用，请重新选择。')
 modal('单日利润调查',`<div class="stack" id="probe9">
 <div class="probeHeader"><small>本地核算 · 按付款日与此前七天日均比较 · 最近 20 份调查保存在本机</small>
 <select id="history9" aria-label="调查历史"></select></div>
 ${question?'<div class="notice break" id="original9">'+esc(question)+'<small>请核对下方条件，以表单为准。</small></div>':''}
 <form id="run9"><label>订单来源<select id="source9">${sources.map(([id,title,f,l])=>`<option value="${esc(id)}">${esc(title)} · ${esc(f)} 至 ${esc(l)}</option>`).join('')}</select></label>
 <label>付款日<input type="date" id="day9" required></label>
 <label>平台<select id="platform9"></select></label>
 <button class="primary" id="go9">开始调查</button></form>
 <div id="hint9" role="status"></div><div id="report9" class="stack"></div></div>`,true)
 const form=$('run9'),src=$('source9'),date=$('day9'),channel=$('platform9'),history=$('history9'),btn=$('go9'),box=$('report9'),hint=$('hint9')
 let seq=0
 function list(rows){
   history.innerHTML='<option value="">最近调查</option>'+rows.map(r=>`<option value="${r.id}">${esc(r.day)} · ${esc(r.platform||'全部平台')} · ${esc(r.title)} · ${esc(r.at.slice(-8))}</option>`).join('')
   history.disabled=!rows.length
 }
 function clear(){
   seq++
   box.replaceChildren()
   history.value=''
   hint.textContent=''
   $('error').textContent=''
   if($('original9'))$('original9').hidden=true
 }
 async function load(q='',selected='',target=''){
   const id=++seq
   date.disabled=channel.disabled=btn.disabled=true
   date.value=''
   channel.replaceChildren()
   try{
     let m
     try{m=await api('probe/scope',{source:src.value,question:q})}
     catch(e){
       if(!q)throw e
       if(id!==seq||!form.isConnected)return
       hint.textContent=e.message+' 请手动确认查询条件。'
       m=await api('probe/scope',{source:src.value})
       target='manual'
     }
     if(id!==seq||!form.isConnected)return
     date.value=target==='manual'?'':target||m.day
     channel.innerHTML='<option value="">全部平台</option>'+m.platforms.map(v=>`<option value="${esc(v)}">${esc(v)}</option>`).join('')
     channel.value=selected||m.platform
     if(channel.selectedIndex<0)throw Error('原平台已不可用。')
     date.disabled=channel.disabled=btn.disabled=false
   }catch(e){if(id===seq)hint.textContent=e.message}
 }
 function reset(){
   clear()
   btn.disabled=!channel.options.length
 }
 src.onchange=()=>{clear();if($('original9'))$('original9').hidden=false;load(question)}
 date.onchange=channel.onchange=reset
 history.onchange=async()=>{
   const key=history.value
   clear()
   if(!key){await load();return}
   history.value=key
   const id=seq
   btn.disabled=true
   date.disabled=channel.disabled=true
   try{
     const r=await api('probe/'+key)
     if(id!==seq||!form.isConnected)return
     src.value=r.source
     const version=seq+1
     await load('',r.platform,r.day)
     if(seq===version&&form.isConnected)render9(box,r)
   }catch(e){if(id===seq&&form.isConnected){hint.textContent=e.message;date.disabled=channel.disabled=false;btn.disabled=!channel.options.length}}
 }
 form.onsubmit=async e=>{
   e.preventDefault()
   if(btn.disabled)return
   clear()
   const id=seq
   btn.disabled=true
   history.disabled=src.disabled=date.disabled=channel.disabled=true
   btn.textContent='核对中…'
   try{
     const r=await api('probe',{source:src.value,platform:channel.value,day:date.value})
     if(id!==seq||!form.isConnected)return
     render9(box,r)
     recent.unshift(r)
     recent.length=Math.min(20,recent.length)
     list(recent)
     history.value=r.id
   }catch(e){
     if(id===seq&&form.isConnected){
       hint.textContent=e.message
       const last=sources.find(x=>x[0]===src.value)?.[3]
       if(e.message.includes('没有订单')&&last&&last!==date.value){
         const use=document.createElement('button')
         use.className='link'
         use.textContent='选择最新付款日 '+last
         use.onclick=()=>{date.value=last;reset()}
         hint.append(use)
       }
     }
   }
   finally{if(id===seq){src.disabled=date.disabled=channel.disabled=btn.disabled=false;history.disabled=!recent.length;btn.textContent='开始调查'}}
 }
 src.value=source
 list(recent)
 await load(question,platform,day)
}

