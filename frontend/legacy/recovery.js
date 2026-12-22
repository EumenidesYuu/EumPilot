function controls60(j){
 const waiting=j.status==='等待确认',plan=j.recovery
 const rows=[...root.querySelectorAll('.runrow')]
 j.steps.forEach((step,i)=>{
    if(step.reused&&rows[i])rows[i].querySelector('.fill').insertAdjacentHTML('beforeend','<small>沿用原任务结果 · 未重复执行</small>')
 })
 if(!waiting&&!plan&&!j.decisions?.length)return
 const panel=document.createElement('section')
 panel.className='section box stack'
 root.querySelector('.meter').after(panel)
 if(waiting){
    const last=j.steps.find(t=>t.id===j.last_step),next=j.steps.find(t=>t.state==='待执行')
    panel.innerHTML=`<div class="row wrap"><h2>等待你确认</h2><small>进度已保存 · ${esc(j.paused_at)}</small></div>
    <div class="notice break"><b>${allTitles[last.kind]} · ${esc(last.state)}</b><p>${esc(last.summary||last.error)}</p>
    下一步 · ${allTitles[next.kind]}${next.depends?'，仅使用问数结果中的商品':''}</div>
    <div class="flex wrap"><button class="primary" id="step60">执行下一步</button><button id="all60">完成剩余步骤</button><button class="link" id="stop60">终止计划</button></div>
    <small>可以先离开此页。回到 AI 助手的执行记录即可继续。只生成内部报告，不会对外下单。</small>`
    const advance=(action,btn)=>go(btn,async()=>{
      await api('pilot/advance/'+j.id,{action,checkpoint:j.checkpoint})
      if(pop.open)pop.close()
      await inspectJob(j.id)
    })
    $('step60').onclick=e=>advance('next',e.currentTarget)
    $('all60').onclick=e=>advance('all',e.currentTarget)
    $('stop60').onclick=()=>{
       modal('终止这份计划？','<p>保留已完成的报告，跳过剩余步骤。本次计划不能再继续。</p><div class="row"><button onclick="pop.close()">返回</button><button class="danger" id="confirm60">确认终止</button></div>')
       $('confirm60').onclick=e=>advance('stop',e.currentTarget)
    }
 }
 if(plan){
   const titles=ks=>ks.map(k=>allTitles[k]).join('、')
   panel.innerHTML=`<div class="row wrap"><h2>失败诊断</h2><button id="fix60" class="primary">查看修复计划</button></div>
   ${plan.diagnostics.map(d=>`<div class="notice warn"><b>${allTitles[d.kind]} · ${esc(d.reason)}</b><small>${esc(d.action)}</small></div>`).join('')}
   <div>需要重跑　${titles(plan.redo)}</div>${plan.keep.length?'<div>保留结果　'+titles(plan.keep)+'</div>':''}`
   const repair=()=>{
      const items=items45(j).filter(t=>plan.redo.includes(t.kind))
      const mode='局部修复 · '+(plan.keep.length?'沿用'+titles(plan.keep)+'。':'')+'请核对下列参数后再执行。'+plan.diagnostics.map(x=>x.action).join(' ')
      return bundlePreview(j.instruction,{items,parent:j.id,mode,repair:true},j.batch||'demo')
   }
   $('fix60').onclick=repair
   if($('repair'))$('repair').onclick=repair
 }
 if(j.decisions?.length){
    const actions={next:'执行下一步',all:'完成剩余步骤',stop:'终止计划'}
    panel.insertAdjacentHTML('beforeend',`<details><summary>确认记录 · ${j.decisions.length} 次</summary>${j.decisions.map(d=>`<p>${esc(d.at)}　${allTitles[j.steps.find(t=>t.id===d.step).kind]} 之后　${actions[d.action]}</p>`).join('')}</details>`)
 }
}
