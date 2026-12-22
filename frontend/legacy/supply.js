function sources5(){
 return '<option value="demo">演示库存与报价</option>'+opMeta.batches.filter(b=>b[0].startsWith('s5_')).map(([id,n,count,start,end])=>`<option value="${esc(id)}">${esc(n)} · 截至 ${esc(end)}</option>`).join('')
}
function buyHint5(){
 const batch=opMeta.batches.find(b=>b[0]===$('buySource5').value)
 $('hint5').textContent=batch?`库存与报价来自本批次。按 ${batch[4]} 往前 28 天无退款销量估算，各仓合计，按商品单独计运费。`+(Date.parse(batch[4])-Date.parse(batch[3])<27*86400000?' 数据不足 28 天，缺失日期按零销量计算。':''):'使用内置模拟订单、库存与报价。'
}
async function dataHome5(){
 const panel=$('sourcePanel5')
 const state=await api('v5/status')
 if(!panel?.isConnected)return
 panel.innerHTML=`<div class="row wrap"><h2>经营数据接入</h2><div class="flex wrap"><a href="/v5/template">空白模板</a><a href="/v5/template?sample=true">示例工作簿</a><button class="primary" id="import5">导入三张表</button></div></div>
 <div class="row wrap"><span>订单、库存与供应商报价按 SKU 关联，支持问数、利润分析和采购比价。</span><button id="watch5">自动收件 · ${state.enabled?'已开启':'未开启'}</button></div>
 ${state.batches.length?'<small>最近导入 · 全部历史可在下方原始记录中切换</small>'+opTable(['联动批次','订单日期','订单行','库存 SKU','报价',''],state.batches.slice(0,5).map(b=>[esc(b.name)+'<small>'+b.id.slice(-6)+' · '+esc(b.created)+'</small>',esc(b.first)+' 至 '+esc(b.last),b.orders,b.stock,b.offers,`<button class="link" data-buy5="${b.id}">算补货</button><button class="link" data-plan5="${b.id}">热销品采购</button>`])):'<small>首次体验可下载示例工作簿，再选择导入三张表。</small>'}`
 panel.querySelectorAll('[data-buy5]').forEach(el=>el.onclick=()=>newOp('buy',{source:el.dataset.buy5}))
 panel.querySelectorAll('[data-plan5]').forEach(el=>el.onclick=async()=>{
   const id=el.dataset.plan5
   const q='查各商品销量前10，再只给这些商品做采购建议，预算2万元'
   await bundlePreview(q,await api('pilot/compose',{text:q,smart:false}),id)
 })
 $('import5').onclick=()=>import5(state)
 $('watch5').onclick=()=>{
   modal('自动收件',`<div class="stack"><p>开启后，应用运行期间每 20 秒检查下方专用目录。仅处理已稳定 10 秒的 XLSX，每份文件生成独立快照。不会自动采购或对外发送。</p><div class="notice break">${esc(state.folder)}</div>
   ${state.logs.map(([file,note])=>`<small>${esc(file)} · ${esc(note)}</small>`).join('')}
   <button id="switch5" class="primary">${state.enabled?'停止自动收件':'创建收件夹并开启'}</button></div>`)
   $('switch5').onclick=()=>go($('switch5'),async()=>{await api('v5/watch',{enabled:!state.enabled});pop.close();show('warehouse')})
 }
}
function import5(state){
 modal('接入经营数据',`<div class="stack"><div class="row wrap"><span>一份三表 XLSX 或三份 CSV，合计不超过 15 MB</span><a href="/v5/template">下载模板</a></div>
 <label>来源<select id="mode5"><option value="files">本地文件</option><option value="mysql" ${state.mysql?'':'disabled'}>MySQL 只读视图${state.mysql?'':' · 未配置'}</option></select></label>
 <input id="files5" type="file" multiple accept=".xlsx,.csv">
 <label>订单更新方式<select id="parent5"><option value="">新建独立批次</option>${state.batches.map(b=>`<option value="${b.id}">增量合并至新版本 · ${esc(b.name)} · ${b.id.slice(-6)}</option>`).join('')}</select></label>
 <small>每行订单须有唯一编号。增量合并按编号更新或追加，不删除旧单。库存和报价始终提交完整快照。各仓库存请先按 SKU 汇总，金额用人民币元，公式请粘贴为值。</small>
 <button id="preview5" class="primary">检查数据和字段</button><div id="previewBox5" class="stack"></div></div>`,true)
 let seq5=0;const clear=()=>{seq5++;$('previewBox5').innerHTML='';$('error').textContent='';$('files5').hidden=$('mode5').value==='mysql'}
 for(const k of ['mode5','parent5','files5'])$(k).onchange=clear
 $('preview5').onclick=()=>go($('preview5'),async()=>{
   clear()
   const fd=new FormData()
   if($('mode5').value==='mysql')fd.set('mysql','true')
   else{
     const files=[...$('files5').files]
     if(!files.length||files.reduce((s,f)=>s+f.size,0)>15000000)throw Error('请选择合计 15 MB 以内的数据文件')
     for(const f of files)fd.append('files',f)
   }
   fd.set('parent',$('parent5').value)
   const seq=seq5,holder=$('previewBox5'),b=await api('v5/import',fd)
   if(seq!==seq5||!holder.isConnected)return
   holder.innerHTML=`<div class="notice">${esc(b.first)} 至 ${esc(b.last)} · ${b.orders} 行订单 · ${b.stock} 个 SKU · ${b.offers} 条报价
   <small>${b.duplicate?'数据已存在，直接打开原批次':`新增 ${b.added} · 更新 ${b.changed} · 相同 ${b.same}`}</small></div>
   ${b.warning?`<b class="danger">${esc(b.warning)}</b>`:''}
   <details open><summary>核对字段映射</summary>${Object.values(b.mapping).map(v=>`<p class="break">${esc(v.join('　'))}</p>`).join('')}</details>
   <button class="primary" id="commit5">${b.duplicate?'打开已有批次':'确认导入'}</button>`
   $('commit5').onclick=()=>go($('commit5'),async()=>{
     fd.set('confirm',b.id)
     const r=await api('v5/import',fd)
     opMeta=await api('v4');await warehousePage(r.id);pop.close();toast(r.duplicate?'已打开原批次':'三表导入成功')
   })
   $('commit5').scrollIntoView({block:'nearest'})
 })
}



