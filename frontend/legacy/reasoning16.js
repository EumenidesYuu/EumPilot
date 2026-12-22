function reason16Open(mysql){
 const batches=opMeta.batches
 if(!mysql&&!batches.length)return toast('请先导入订单，或选择本机 MySQL')
 modal(mysql?'本机 MySQL · 示例库研判':'经营深度研判',`<form id="analysis16" autocomplete="off" class="stack">
 ${mysql?`<small>本机 127.0.0.1:3306 · chatbi_demo.chatbi_fact_order_items · 仅已完成订单行，最多 5 万行。请使用只读账号。凭据仅用于本次连接。</small>
 <div class="two"><label>MySQL 账号<input name="user" required maxlength="64" autocomplete="off"></label><label>连接密码<input type="password" name="password" autocomplete="off" required></label>
 <label>订单起始日（可选）<input name="start" type="date"></label><label>订单截止日（可选）<input name="end" type="date"></label></div>
 <small>按订单日统计，金额差额＝商品行金额－退款－商品成本，未扣平台费和履约费。金额按元展示，请核对源表币种。</small>`:
 '<label>订单批次<select name="batch">'+batches.map(([k,n,c])=>'<option value="'+esc(k)+'">'+esc(n)+' · '+c+' 行</option>').join('')+'</select></label><small>按付款日统计，贡献利润＝实付－退款－销货成本－平台费－履约费。</small>'}
 <label>调查目标<select name="focus"><option value="auto">自动选择</option><option value="refund">退款金额集中在哪</option><option value="margin">哪些分组利润最低</option></select></label>
 ${db.model?'<label><input type="checkbox" name="smart"> 允许已配置模型选择核查方向和复核方法</label><small>最多 3 次调用，仅发送目标、可选工具、维度类型及亏损、集中度等分类标记。账号、名称、金额和明细不发送。</small>':'<small>本机规则研判，可在服务连接中配置模型辅助选择核查方向。</small>'}
 <button class="primary">开始研判</button></form><div id="answer16" class="stack section" aria-live="polite"></div>`,true)
 const f=$('analysis16'),el=f.elements,out=$('answer16')
 if(!mysql&&$('batch4').value!=='demo')el.batch.value=$('batch4').value
 f.oninput=()=>out.replaceChildren()
 f.onsubmit=e=>{
   e.preventDefault()
   go(e.submitter,async()=>{
     const payload={smart:!!el.smart?.checked,focus:el.focus.value}
     if(mysql){
       Object.assign(payload,{user:el.user.value,password:el.password.value,start:el.start.value||null,end:el.end.value||null})
       el.password.value=''
     }
     const url=mysql?'mysql':'batch/'+el.batch.value
     out.textContent='正在检查数据和逐层核对…'
     const controls=[...f.elements].filter(x=>x!==e.submitter)
     controls.forEach(x=>x.disabled=true)
     try{
       const r=await api('reason16/'+url,payload)
       if(!out.isConnected)return
       const metric=mysql?'金额差额':'贡献利润'
       const labels={shop:'店铺',platform:'渠道',sku:'商品编号',category:'品类',wh:'仓库'}
       const reasons={loss:'关注亏损',contrast:'对照整体',limited:'样本有限',cost:'核对成本',refund:'核对退款',concentration:'检查集中度'}
       const how=o=>o.reason?'模型选择 · '+reasons[o.reason]:'本机选择'
       const row=(title,t)=>[title,t.n,yuan(t.paid),yuan(t.refund),yuan(t.cost),signed9(t.margin)]
       const v=r.review,t=v.total
       const rate=x=>(100*x.refund/x.paid).toFixed(2)+'%'
       let conclusion
       if(v.pick==='mix_test')conclusion='当前分组退款占比 '+rate(t)+'，'+(v.higher?'高于':'未超过')+'整体的 '+rate(r.total)+'。请核对商品结构与售后原因。'
       if(v.pick==='cost_test')conclusion='扣退款前的差额为 '+signed9(v.before)+'，'+(v.before<0?'成本已超过收入，请复核成本口径与成交价。':'成本未超过收入，请继续核对退款和实际费用。')
       if(v.pick==='refund_test')conclusion='假设退款为零且其他条件不变，'+metric+'为 '+signed9(v.before)+'。'+(v.before<0?'即使没有退款仍为负，请优先核对成本。':t.margin<0?'退款金额覆盖当前亏损缺口，需核实退款原因。':'当前分组未亏损，请核查退款集中原因。')
       out.innerHTML=`<b>${r.first} 至 ${r.last} · ${r.focus==='refund'?'逐层选退款金额最高组':'逐层选'+metric+'最低组'}</b>
       <small>${r.fallback?'模型不可用或选择无效，已回退本机规则。':''}模型请求 ${r.calls} 次 · 每一步仅在上一组内继续核查，各层金额不可相加。</small>
       ${opTable(['范围','行数',mysql?'行金额':'实付','退款',mysql?'商品成本':'成本及费用',metric],[row('全部',r.total),...r.steps.map((s,i)=>row((i+1)+' · '+labels[s.pick]+' '+esc(s.name)+'<small>'+how(s)+'</small>',s.total))])}
       <div class="notice"><b>复核 · ${how(v)}</b><br>${conclusion}</div><small>${t.n<5?'该分组不足 5 行，结论仅供排查。':''}分组与试算不能证明因果。${mysql?'示例库差额未扣平台和履约费用。':''}</small>`
       out.scrollIntoView({block:'nearest'})
     }catch(e){out.replaceChildren();throw e}
     finally{controls.forEach(x=>x.disabled=false)}
   })
 }
}
