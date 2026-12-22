function case13Init(box,r){
 const panel=box.querySelector('#case13'), root=panel.querySelector('div')
 const url='probe/'+r.id
 let loaded=false
 function evidence(p){
   const fmt=n=>yuan(n/(p.mode==='drag'?7:1))
   const what={drag:'较前七天日均的拖累',loss:'亏损',refund:'退款'}[p.mode]
   const pct=r.values[0]?(100*r.values[1]/r.values[0]).toFixed(2)+'%':'无实付'
   return '<div class="notice"><b>'+p.label+'</b>　退款占实付 '+pct+' · 关注线 '+p.limit+'%'+
    (p.sku?'<p>① 商品 '+esc(p.sku)+'　'+what+' '+fmt(p.amount)+'</p><p>② 其中 '+esc(p.wh)+'　'+what+' '+fmt(p.part)+' · 当日 '+p.lines+' 行 · 贡献利润 '+signed9(p.profit)+'</p>':'')+
    '<b>建议</b>　'+p.action+'</div><small>按商品再按仓库逐层核对，金额不相加。其他分组可能抵消影响，数据无法直接证明责任归属。</small>'
 }
 function render(v,msg=''){
   const cur=v.current
   root.innerHTML=`<small>${esc(r.title)} · ${esc(r.platform||'全部平台')} · ${r.day}　${v.inherited?'沿用 '+v.inherited+' 的关注线':'默认退款关注线 10%'}</small>
   <div class="finding13">${evidence(v.plan)}</div>
   <div class="history13">${v.previous.length?'<b>同批次、同平台的过往决策</b>'+v.previous.map(x=>'<p>'+x.day+' · '+esc(x.plan.sku||'无异常商品')+' · '+esc(x.plan.label)+' · '+esc(x.status)+'　'+esc(x.note)+'</p>').join(''):'<small>尚无更早的决策。保存后，同批次、同平台的后续调查会优先显示相似记录。</small>'}</div>
   <form><div class="flex wrap"><label>退款关注线 (%)<input name="limit" type="number" min="0" max="100" required value="${v.plan.limit}"></label>
   <button type="button" class="link" data-preview>重新分析</button>
   <label>我的决定<select name="status" required><option value="">请选择</option><option>采纳</option><option>暂缓</option><option>拒绝</option></select></label></div>
   <input name="note" aria-label="决策备注" maxlength="240" placeholder="记录原因或后续行动，最多 240 字">
   <div class="flex wrap"><button class="primary" type="submit">${cur?'更新决策':'保存决策'}</button>
   ${cur?'<button class="link" type="button" data-forget>删除记录</button>':''}
   <small>仅保存在本机，独立于最近 20 份调查。每个批次、平台、付款日保留一条。</small></div>
   <span role="status">${msg}</span></form>`
   const form=root.querySelector('form'), {limit,status,note}=form.elements
   const info=form.querySelector('span')
   note.value=cur?.note||''
   status.value=cur?.status||''
   let shown=v.plan.limit
   limit.oninput=()=>{info.textContent='请重新分析，再确认决定。'}
   async function act(fn){
     const fields=[...form.elements]
     fields.forEach(e=>e.disabled=true)
     try{await fn()}catch(e){info.textContent=e.message}
     finally{fields.forEach(e=>e.disabled=false)}
   }
   form.querySelector('[data-preview]').onclick=()=>{
     if(!limit.reportValidity())return
     act(async()=>{
       const next=await api(url+'/cases?limit='+Number(limit.value))
       shown=next.plan.limit
       root.querySelector('.finding13').innerHTML=evidence(next.plan)
       status.value=''
       info.textContent='已重新分析，请确认决定。'
     })
   }
   form.onsubmit=e=>{
     e.preventDefault()
     if(Number(limit.value)!==shown){info.textContent='关注线有变化，请先重新分析。';return}
     act(async()=>render(await api(url+'/cases',{limit:shown,status:status.value,note:note.value}),'已保存到本机'))
   }
   if(cur)form.querySelector('[data-forget]').onclick=e=>{
     if(e.target.textContent==='删除记录'){e.target.textContent='确认删除当天记录';return}
     act(async()=>render(await api(url+'/forget',{}),'已删除当天记录'))
   }
 }
 panel.ontoggle=async()=>{
   if(!panel.open)return
   panel.scrollIntoView({block:'start'})
   if(loaded)return
   loaded=true
   root.textContent='正在核对原始订单…'
   try{render(await api(url+'/cases'))}
   catch(e){loaded=false;root.textContent=e.message}
 }
}
