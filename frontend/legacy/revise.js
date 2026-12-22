async function showPins45(){
 const target=$('propose').parentElement.parentElement
 const pins=await api('pilot/pins')
 if(!target.isConnected)return
 const box=document.createElement('div')
 box.className='section box stack'
 box.innerHTML='<h2>常用计划</h2><small>在已结束的执行记录中保存。复用时先核对参数，上传的文件需重新选择。</small>'
 for(const p of pins){
   const line=document.createElement('div')
   line.className='row wrap'
   line.innerHTML=`<b class="break">${esc(p.name)}</b><div class="flex wrap"><button class="use45">复用计划</button><button class="link">原记录</button><button class="link">移除</button></div>`
   const [use,view,del]=line.querySelectorAll('button')
   use.onclick=()=>go(use,async()=>{const j=await api('pilot/job/'+p.id);await preview45(j,items45(j),'复用 · '+p.name)})
   view.onclick=()=>inspectJob(p.id)
   del.onclick=()=>go(del,async()=>{await api('pilot/pins/'+p.id,{name:p.name,remove:true});line.remove();toast('已移除常用计划，原记录仍保留')})
   box.append(line)
 }
 target.after(box)
}
function items45(j){return j.steps.map(t=>({...t.config||{kind:t.kind,limit:Number(t.limit)}}))}
function preview45(j,items,mode){
 return bundlePreview(j.instruction,{items,mode:mode+' · 请以表单中的最新参数为准',parent:j.id},j.batch||'demo')
}
function revise45(items,q){
 const buy=items.find(x=>x.kind==='buy'),bi=items.find(x=>x.kind==='bi')
 const used=new Set(),changes=[]
 for(const raw of q.replace(/\s/g,'').split(/[,，、；;]|然后|并且|以及/).filter(Boolean)){
   const s=raw.replace(/^(把|将|再)/,'').replace(/(调整为|改成|改为|改到|调到|设为|设置为|改|调成)/,'')
   const m=s.match(/^(预算|安全库存|交期|到货)(\d+(?:\.\d+)?)(万|千)?(元|天)?$/)
   let key
   if(m&&buy){
     key=({预算:'budget',安全库存:'safety',交期:'deadline',到货:'deadline'})[m[1]]
     const money=key==='budget',v=Number(m[2])*(m[3]==='万'?10000:m[3]==='千'?1000:1)
     if(!Number.isSafeInteger(v)||(money?m[4]==='天'||v>1e7:m[3]||m[4]==='元'||v>(key==='deadline'?30:60)||key==='deadline'&&!v))throw Error('预算限整数元，交期 1–30 天，安全库存 0–60 天')
     changes.push(m[1]+' '+buy[key]+' → '+v+(money?' 元':' 天'))
     buy[key]=v
   }else if(buy&&/^(成本|交期)优先$/.test(s)){
     key='policy';buy.policy=s==='成本优先'?'cost':'speed';changes.push(s)
   }else if(bi&&/^(?:销量)?前([1-9]|[1-4]\d|50)名?$/.test(s)&&bi.question.match(/前\s*\d+/g)?.length===1){
     key='rank';const n=s.match(/\d+/)[0]
     changes.push(bi.question.match(/前\s*\d+/)[0]+' → 前'+n)
     bi.question=bi.question.replace(/前\s*\d+/,'前'+n)
   }else throw Error('无法应用「'+raw+'」，请分项填写，或手动调整计划')
   if(used.has(key))throw Error('同一项给出了多个值，请只保留一个')
   used.add(key)
 }
 if(!changes.length)throw Error('请填写调整内容')
 return changes.join(' · ')
}
function review45(j){
 const box=document.createElement('section')
 box.className='box section stack'
 const buy=j.steps.some(t=>t.kind==='buy')
 box.innerHTML=`<div class="row wrap"><h2>复用与试算</h2><button id="pin45">保存为常用计划</button></div>
 ${buy?`<form class="flex wrap" id="revision45"><input maxlength="120" class="fill" required id="edits45" placeholder="预算改成3000元，交期改成5天"><button class="primary">预览调整 →</button></form>
 <small>本地解析预算、交期、安全库存、成本优先或交期优先。已有前 N 排名时可写“改成前5”。用逗号分隔，确认后生成新记录。</small><div id="issue45" role="alert"></div>`:''}
 <div id="diff45"></div>`
 root.querySelector('.meter').after(box)
 $('pin45').onclick=()=>{
   modal('保存常用计划',`<form id="save45" class="stack"><label>计划名称<input required maxlength="40" id="label45" value="${esc(j.instruction.slice(0,40))}"></label><small>只收藏原执行记录，重复保存可改名。不会定时运行。</small><button class="primary">保存</button></form>`)
   $('save45').onsubmit=e=>{e.preventDefault();go(e.submitter,async()=>{await api('pilot/pins/'+j.id,{name:$('label45').value});pop.close();toast('已保存到 AI 助手的常用计划')})}
 }
 if(buy)$('revision45').onsubmit=e=>{
    e.preventDefault()
    const items=items45(j)
    try{const desc=revise45(items,$('edits45').value);$('issue45').textContent='';preview45(j,items,desc).catch(warn)}
    catch(err){$('issue45').textContent=err.message}
 }
 if(j.parent)compare45(j,$('diff45')).catch(()=>box.querySelector('#diff45').textContent='原记录不可用，无法比较')
}
async function compare45(j,box){
 const prev=await api('pilot/job/'+j.parent)
 box.innerHTML='<div class="row wrap"><b>与原计划对比</b><button class="link">查看原记录 →</button></div>'
 box.querySelector('button').onclick=()=>inspectJob(prev.id)
 const rows=[]
 for(const k of new Set([...prev.steps,...j.steps].map(t=>t.kind))){
   const a=prev.steps.find(t=>t.kind===k),b=j.steps.find(t=>t.kind===k)
   const name=allTitles[k]
   if(!a||!b||a.state!=='已完成'||b.state!=='已完成'){rows.push(name+' · 缺少两次成功记录，跳过');continue}
   if((prev.batch||'demo')!==(j.batch||'demo')||a.source!==b.source){rows.push(name+' · 来源不同，跳过');continue}
   if(names[k]){rows.push(name+' · 请分别核对表格报告');continue}
   if(k==='bi'){
      rows.push(name+' · '+a.config.question+' → '+b.config.question+'（'+a.snapshot.rows.length+' → '+b.snapshot.rows.length+' 行）');continue
   }
   if(k==='buy')rows.push('预算 ¥'+a.config.budget+' → ¥'+b.config.budget+'，交期 '+a.config.deadline+' → '+b.config.deadline+' 天，安全库存 '+a.config.safety+' → '+b.config.safety+' 天')
   if(!a.stats||!b.stats){rows.push('原记录缺少统计，请查看报告');continue}
   for(const [key,title] of Object.entries({total:'含运费采购额',chosen:'建议项',held:'暂缓项',delta:'贡献利润变化额'})){
     const x=a.stats[key],y=b.stats[key]
     if(!Number.isFinite(x)||!Number.isFinite(y))continue
     const f=v=>['total','delta'].includes(key)?'¥'+(v/100).toFixed(2):String(v)
     rows.push(`${title}　${f(x)} → ${f(y)}　${y===x?'持平':(y>x?'增加 ':'减少 ')+f(Math.abs(y-x))}`)
   }
 }
 const summary=document.createElement('div')
 summary.className='notice break'
 summary.innerText=rows.join('\n')+'\n按两次运行快照展示，范围或参数变化时请结合原记录解读。'
 box.append(summary)
 await showSku46(prev,j,box)
}

function skuRows46(before,after){
 function index(job){
  const map=new Map()
  for(const key of ['chosen','held']){
   for(const x of job.result[key]){
    if(map.has(x.sku))throw Error('商品编号重复，请核查原始报告')
    const chosen=key==='chosen'
    map.set(x.sku,{name:x.name,state:chosen?'建议采购':'暂缓',detail:chosen?x.vendor:x.why,qty:chosen?x.qty:0,total:chosen?x.total:0})
   }
  }
  if([...map.values()].reduce((n,x)=>n+x.total,0)!==job.result.total)throw Error('明细与汇总不一致，请核查原始报告')
  return map
 }
 const left=index(before),right=index(after)
 const empty=(job,sku)=>({state:job.req.selected_skus&&!job.req.selected_skus.includes(sku)?'范围外':'未列入',detail:'',qty:0,total:0})
 return [...new Set([...left.keys(),...right.keys()])].map(sku=>{
  const a=left.get(sku)||empty(before,sku), b=right.get(sku)||empty(after,sku)
  const delta=b.total-a.total
  const changes=[]
  if(a.state!==b.state)changes.push(a.state+' → '+b.state)
  if(a.state===b.state&&a.detail!==b.detail)changes.push(b.state==='暂缓'?'暂缓原因变化':'更换供应商')
  if(a.qty!==b.qty)changes.push((b.qty>a.qty?'增加':'减少')+Math.abs(b.qty-a.qty)+' 件')
  if(!changes.length&&delta)changes.push('金额变化')
  return {sku,name:b.name||a.name,a,b,delta,change:changes.join(' · ')||'未变化'}
 }).sort((x,y)=>Math.abs(y.delta)-Math.abs(x.delta)||x.sku.localeCompare(y.sku))
}
function csv46(rows,id){
 const cells=x=>[x.state,x.detail,x.qty,x.total/100]
 const header=['SKU','商品','变化','原状态','原供应商或原因','原数量','原金额（元）','新状态','新供应商或原因','新数量','新金额（元）','差额（元）']
 const safe=v=>typeof v==='number'?String(v):'"'+String(v).replace(/^(?=\s*[=+\-@])/,"'").replaceAll('"','""')+'"'
 const data=[header,...rows.map(r=>[r.sku,r.name,r.change,...cells(r.a),...cells(r.b),r.delta/100])]
 const blob=new Blob(['\uFEFF',data.map(r=>r.map(safe).join(',')).join('\r\n')],{type:'text/csv;charset=utf-8'})
 const link=document.createElement('a')
 link.href=URL.createObjectURL(blob)
 link.download='采购方案对比-'+id.slice(0,8)+'.csv'
 link.click()
 setTimeout(()=>URL.revokeObjectURL(link.href),30000)
}
async function showSku46(prev,j,box){
 const buy=x=>x.steps.find(t=>t.kind==='buy'&&t.state==='已完成')
 const a=buy(prev),b=buy(j)
 if(!a||!b||a.source!==b.source||prev.batch!==j.batch)return
 const panel=document.createElement('section')
 panel.className='section stack'
 box.append(panel)
 let rows
 try{rows=skuRows46(...await Promise.all([a,b].map(t=>api('v4/run/'+t.id))))}
 catch(err){panel.textContent='无法对比商品明细。'+err.message;return}
 if(!rows.length){panel.textContent='两次计划均无采购或暂缓的商品。';return}
 panel.innerHTML=`<div class="row wrap"><h2>商品变化</h2><button id="csv46">导出筛选结果</button></div>
 <div class="flex wrap"><input class="fill" id="find46" aria-label="搜索商品" placeholder="商品名、SKU、供应商或暂缓原因">
 <select id="scope46" aria-label="对比范围"><option value="all">全部商品</option><option value="changed">仅看变化</option><option value="held">本次暂缓</option><option value="up">金额增加</option><option value="down">金额减少</option></select></div>
 <b id="count46" aria-live="polite"></b><div id="grid46"></div><small>按差额绝对值排序，含运费。暂缓、范围外和未列入的商品按本次建议支出 0 元计算。仅比较采购建议，未实际下单。</small>`
 const el=id=>panel.querySelector('#'+id)
 const desc=x=>`${x.state}${x.qty?' '+x.qty+' 件':''}<small>${esc(x.detail)}${x.qty?' · '+yuan(x.total):''}</small>`
 function render(){
  const q=el('find46').value.trim().toLowerCase(),mode=el('scope46').value
  const list=rows.filter(r=>[r.sku,r.name,r.a.detail,r.b.detail].join(' ').toLowerCase().includes(q)&&
   ({all:true,changed:r.change!=='未变化',held:r.b.state==='暂缓',up:r.delta>0,down:r.delta<0})[mode])
  const diff=list.reduce((sum,r)=>sum+r.delta,0)
  el('count46').textContent=`${list.length} / ${rows.length} 件商品 · 筛选内建议支出`+(diff===0?'持平':(diff>0?'增加 ':'减少 ')+yuan(Math.abs(diff)))
  el('grid46').innerHTML=list.length?opTable(['商品','原计划','本次计划','变化','支出差额'],list.map(r=>[esc(r.name)+'<small>'+esc(r.sku)+'</small>',desc(r.a),desc(r.b),esc(r.change),diffText(r.delta)])):'没有符合条件的商品'
  el('csv46').disabled=!list.length
  el('csv46').onclick=()=>csv46(list,j.id)
 }
 function diffText(n){return (n>0?'+':n<0?'−':'')+yuan(Math.abs(n))}
 el('find46').oninput=el('scope46').onchange=render
 render()
}
