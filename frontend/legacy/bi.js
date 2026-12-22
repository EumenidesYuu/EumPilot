function drawBi(r,out){
   const m=r.metric,fmt=v=>m.unit==='元'?yuan(v):m.unit==='%'?v.toFixed(2)+'%':fmt4(v)+' '+m.unit
   const max=Math.max(1,...r.rows.map(row=>Math.abs(row.at(-1))))
   const summary=r.rows.map((row,i)=>`<div class="biMeasure"><div>${esc(row.slice(0,-1).join(' · ')||m.name)}</div><span><i style="width:${Math.abs(row.at(-1))/max*100}%;${row.at(-1)<0?'background:#c64439':''}"></i></span><strong>${fmt(row.at(-1))}</strong></div>`).join('')
   out.innerHTML=`<section class="box section" id="biAnswer"><div class="row wrap"><h2>${esc(m.name)}${r.labels.length?' · '+esc(r.labels.join(' / ')):''}</h2><small>${esc(r.scope.join(' · '))}　${r.rows.length} 项</small></div>
   <p>${esc(m.definition)}。${esc(m.version)}</p><div class="biPlot">${summary||(m.unit==='%'?'<p>没有匹配订单或实付合计为零，无法计算占比。</p>':'<p>该范围没有订单，请核对数据来源和月份。</p>')}</div>
   <small>${r.labels.length?'条长表示绝对值，负数标红。最多显示 '+r.limit+' 项。':''} ${esc(r.mode)}</small></section>
   <section class="biTrail section"><h2>查询依据</h2>
   <details><summary>指标检索　${esc(m.name)}</summary><p>BM25 与本地稀疏向量按排名融合，优先采用明确别名或你确认的口径。</p><code>${esc(m.formula)}</code>${r.candidates.length?opTable(['候选指标','BM25','余弦相似度','RRF'],r.candidates.map(t=>[esc(t.name),t.bm25,t.cosine,t.rrf])):''}</details>
   <details><summary>表与字段　${esc(Object.keys(r.tables).join(' + '))}</summary>${Object.entries(r.tables).map(([t,cols])=>`<p><b>${esc(t)}</b>　${esc(cols.join(', '))}</p>`).join('')}<pre>${esc(r.joins.join('\n')||'单表查询，无需关联')}</pre></details>
   <details><summary>查看 SQL　只读校验通过</summary><pre id="biSql">${esc(r.sql)}</pre><p>绑定参数　${esc(JSON.stringify(r.args))}</p><p>SQLGlot 校验单条 SELECT、表字段、关联及过滤条件。SQLite 只读执行，限制 100 行。</p></details></section>`
}
let biCatalog
const biSamples=['2026年11月抖音贡献利润最高的三个商品','2026年11月30日抖音为什么亏钱？','2026年11月哪个平台最赚钱？','按月统计净销售额','各仓库订单数','各地区商品销量前5','2026年11月抖音退款率是多少？']
async function biHome(){
 const data=await api('bi')
 if(current!=='bi')return
 biCatalog=data
 root.innerHTML=`<div class="row"><h1>智能问数</h1><button id="catalogBi">指标目录 · ${data.metrics.length}</button></div>
 <section class="biPad section"><div class="flex wrap"><label>订单来源　<select id="sourceBi"><option value="demo">模拟订单 · 2026 年 6–11 月</option>${data.batches.map(([id,name,f,l])=>`<option value="${esc(id)}">${esc(name)} · ${esc(f)} 至 ${esc(l)}</option>`).join('')}</select></label>
 <button class="link" onclick="show('warehouse')">导入订单</button></div>
 <form id="biForm"><input id="questionBi" required maxlength="200" aria-label="经营问题" value="${biSamples[0]}"><button id="askBi" class="primary">查询 ${icon('go')}</button></form>
 <div class="flex wrap">${biSamples.slice(1).map((t,i)=>`<button type="button" class="biChip" data-question="${i+1}">${t}</button>`).join('')}</div>
 <div class="biCaption">${db.model?'<label><input type="checkbox" id="smartBi"> 模型生成 SQL · 会发送问题和表结构，不发送订单明细</label>':'本地问数 · 无需模型密钥'}　未写时间时统计全部日期，金额按人民币计算。</div></section>
 <div id="biOut" aria-live="polite"></div>`
 $('catalogBi').onclick=()=>modal('指标目录',`<div class="biDocs">${data.metrics.map(m=>`<div><b>${esc(m.name)} · ${esc(m.unit)}</b><p>${esc(m.definition)}</p><code>${esc(m.formula)}</code><br><small>${esc(m.aliases)}</small></div>`).join('')}</div>`,true)
 const input=$('questionBi')
 const reset=()=>{$('biOut').innerHTML='<p class="muted">支持按平台、商品、仓库、月份汇总。模拟订单还可按客户区域、类型拆分。</p>'}
 reset()
 $('sourceBi').onchange=()=>{input.value=$('sourceBi').value==='demo'?biSamples[0]:'各平台贡献利润';reset()}
 input.oninput=reset
 root.querySelectorAll('[data-question]').forEach(btn=>btn.onclick=()=>{input.value=biSamples[+btn.dataset.question];$('biForm').requestSubmit()})
 $('biForm').onsubmit=e=>{e.preventDefault();runBi('')}
}
async function runBi(metric){
 const out=$('biOut'),input=$('questionBi'),source=$('sourceBi'),btn=$('askBi')
 if(btn.disabled)return
 const req={question:input.value,source:source.value,smart:!!$('smartBi')?.checked,metric}
 if(isProbe(req.question))return openProbe(req.question,req.source)
 const controls=[...root.querySelectorAll('#biForm input,#biForm button,.biChip,#sourceBi,#smartBi')]
 controls.forEach(e=>e.disabled=true)
 out.innerHTML='<p>正在核对指标、表结构和查询条件…</p>'
 try{
   const r=await api('bi/ask',req)
   if(!out.isConnected)return
   if(r.clarify){
     out.innerHTML=`<div class="box stack section"><b>${esc(r.clarify)}</b><div class="flex wrap">${r.choices.map(k=>`<button class="biChoose" data-key="${esc(k)}">${esc(biCatalog.metrics.find(m=>m.key===k).name)}</button>`).join('')}</div></div>`
     out.querySelectorAll('.biChoose').forEach(e=>e.onclick=()=>runBi(e.dataset.key));return
   }
   drawBi(r,out)
 }catch(e){out.innerHTML=`<p class="notice section">${esc(e.message)}</p>`}
 finally{controls.forEach(e=>e.disabled=false)}
}
