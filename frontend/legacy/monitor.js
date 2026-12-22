async function mount14(box,rule){
 box.innerHTML=`<div class="row wrap"><div><h2>平台巡检</h2><small>${rule.monitor?'自动巡检已开启 · 使用默认来源':'手动巡检 · 使用上方本次数据来源'}　退款占比 ≥ ${rule.refund}% · 净销售额降幅 ≥ ${rule.decline}% · 贡献利润为负</small></div>
 <button id="run14">立即巡检</button></div>
 <details id="records14" hidden><summary style="cursor:pointer;color:var(--green)">巡检记录</summary>
 <label>最近 60 次巡检<select style="max-width:100%" id="list14"></select></label><div class="stack" id="items14"></div></details>`
 const run=box.querySelector('#run14'),panel=box.querySelector('details'),list=panel.querySelector('select'),items=panel.querySelector('#items14'),head=panel.querySelector('summary')
 let seq=0
 function paint(r){
   const open=r.items.filter(x=>x.status!=='已处理').length
   head.textContent=r.title+' · '+r.day+'　'+r.platforms+' 个平台 · '+open+' 个待跟进'
   const age=Math.floor((Date.now()+28800000)/86400000)-Date.parse(r.day)/86400000
   const notes=[r.partial?'当日未结束，结果为初步值。':'',age>1?'数据距今 '+age+' 天，请核对是否已同步。':'',
     r.skipped?r.skipped+' 个平台因当日未结束、七日记录不全或基准非正，未判断降幅。':'',
     r.absent?r.absent+' 个此前有记录的平台当天未见订单，未按零销售计算。':''].join('')
   items.innerHTML=`<small>${r.auto?'自动':'手动'} · ${r.at} 北京时间 · 退款线 ${r.refund}% · 降幅线 ${r.decline}%　${r.reused?'已沿用原巡检和处理进度。':''}</small>
   ${notes?'<div class="notice warn">'+notes+'</div>':''}
   ${r.items.length?r.items.map((x,i)=>`<section class="row wrap" style="border-top:1px solid var(--line);padding-top:12px">
   <div><b>${esc(x.platform)}　${esc(x.tags.join(' · '))}</b>
   <small>贡献利润 ${signed9(x.profit)}　退款 ${yuan(x.refund)}　占实付 ${x.paid?(100*x.refund/x.paid).toFixed(2)+'%':'无基准'}${x.updated?'　更新于 '+x.updated:''}</small></div>
   <div class="flex" style="min-width:210px"><select style="width:auto" aria-label="${esc(x.platform)}跟进状态" data-index="${i}">${['待核查','跟进中','已处理'].map(s=>'<option '+(s===x.status?'selected':'')+'>'+s+'</option>').join('')}</select>
   <button class="link" data-investigate="${i}">调查原因 →</button></div></section>`).join(''):'<small>可核查的指标均未触发预警。</small>'}`
   for(const b of items.querySelectorAll('button'))b.onclick=()=>openProbe('',r.source,r.day,r.items[b.dataset.investigate].platform).catch(warn)
   for(const s of items.querySelectorAll('select'))s.onchange=()=>update(async()=>api('monitor/'+r.id,{index:+s.dataset.index,status:s.value}))
 }
 async function update(fn,expand=true){
   const id=++seq
   run.disabled=list.disabled=true
   items.querySelectorAll('select').forEach(s=>s.disabled=true)
   try{
     const chosen=fn?await fn():null
     const records=await api('monitor')
     if(!box.isConnected||id!==seq)return
     if(chosen&&!records.some(x=>x.id===chosen.id))records.unshift({...chosen,pending:chosen.items.filter(x=>x.status!=='已处理').length})
     list.innerHTML=records.map(x=>`<option value="${x.id}">${x.at} · ${esc(x.title)} · 待跟进 ${x.pending}</option>`).join('')
     panel.hidden=!records.length
     if(records.length){
       const r=chosen||await api('monitor/'+records[0].id)
       if(!box.isConnected||id!==seq)return
       list.value=r.id
       paint(r)
       panel.open=expand||r.items.some(x=>x.status!=='已处理')
     }
     if(fn)pollBrief7()
   }catch(e){warn(e);items.textContent=e.message;head.textContent='巡检未完成，请重试';panel.hidden=false;panel.open=true}
   finally{if(id===seq)run.disabled=list.disabled=false}
 }
 run.onclick=()=>update(()=>api('monitor',{source:$('data7').value}))
 list.onchange=()=>update(()=>api('monitor/'+list.value))
 await update(null,false)
}
