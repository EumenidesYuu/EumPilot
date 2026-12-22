let draft,raw,file
function start(kind,limit,instruction='',parent=null){
 if(kind==="sku")return skuStart(parent)
 if(isTrade(kind))return tradeStart(kind,limit,instruction,parent)
 const rule=db.schemas[kind]
 draft={kind,limit:limit??rule.limit,instruction,asof:db.today,title:rule.title,parent:parent?.id||'',ai:false}
 raw=null;file=null
 if(parent?.spec){
   draft={...draft,...parent.spec,parent:parent.id,grid:parent.spec.grid.map(x=>x.slice())}
   draft.source=parent.source
   raw={pages:[draft.sheet||'原始表'],source:parent.source,table:[rule.cols,...draft.grid],mapping:rule.cols.map((_,i)=>i)}
   draft.note=parent.note
 }
 sourceForm()
}
function sourceForm(){
 const k=draft.kind,rule=db.schemas[k]
 modal('新建'+rule.title,`<div class="stack"><div class="notice">1　选择数据、核对列名　　→　　2　检查明细、确认执行</div>
 ${draft.note?'<div class="notice warn">退回理由　'+esc(draft.note)+'</div>':''}
 ${draft.instruction?'<div class="notice">你的要求　'+esc(draft.instruction)+'<small>将按下方规则执行，请确认阈值及范围。其他操作不会自动执行。</small></div>':''}
 <div class="two"><label>任务名称<input id="tasktitle" maxlength="60" value="${esc(draft.title)}"></label><label>${rule.rule}（${rule.unit}）<input type="number" min="0" max="${k==='sales'?100:999999999}" step="1" id="limit" value="${draft.limit}"></label></div>
 ${k==='debt'?'<label>余额快照日期<input type="date" id="asof" value="'+esc(draft.asof)+'"><small>请使用该日期对应的已收金额，已结清及到期当日不计逾期。</small></label>':''}
 <label class="drop" id="drop">${icon('upload',26)}<h3>拖入表格，或点击选择文件</h3><small>Excel (.xlsx) / CSV　·　2 MB 以内　·　最多 500 行数据、40 列</small><input id="file" type="file" accept=".xlsx,.csv"></label>
 <div class="row"><a class="link" href="/template/${k}">${icon('down')}下载示例模板</a><button id="demo">使用示例数据</button></div>
 <div id="mapping"></div></div>
 <div class="row foot"><small>金额单位为元，首行须为列名。票号和编号建议以文本保存。</small><button id="next" class="primary" disabled>核对明细 ${icon('go')}</button></div>`,true)
 $('file').onchange=e=>{if(e.target.files[0])importFile(e.target.files[0])}
 $('drop').ondragover=e=>e.preventDefault()
 $('drop').ondrop=e=>{e.preventDefault();if(e.dataTransfer.files[0])importFile(e.dataTransfer.files[0])}
 $('demo').onclick=()=>importFile(null)
 $('next').onclick=next
 if(raw)mapping()
}
async function importFile(f,page=0){
 if(f&&f.size>2000000)throw Error('文件不能超过 2 MB')
 const form=new FormData();form.set('kind',draft.kind);form.set('page',page);if(f)form.set('file',f)
 $('error').textContent='';$('next').disabled=true;$('mapping').textContent='读取中…'
 const ticket=Symbol();draft.ticket=ticket;raw=null
 try{const data=await api('preview',form);if(ticket!==draft.ticket||!pop.open)return;raw=data;raw.page=page;file=f;mapping()}
 catch(e){if($('mapping'))$('mapping').textContent='';warn(e)}
}
function mapping(){
 const [h,...rows]=raw.table
 $('mapping').innerHTML=`<div class="stack"><div class="row"><b class="break">${esc(raw.source)} · ${rows.length} 行</b>${raw.pages.length>1?'<select style="width:180px" onchange="importFile(file,this.selectedIndex)">'+raw.pages.map((n,i)=>'<option '+(raw.page===i?'selected':'')+'>'+esc(n)+'</option>').join('')+'</select>':''}</div>
 <div class="mapping">${db.schemas[draft.kind].cols.map((col,i)=>`<label>${col}<select class="match"><option value="-1">选择对应列</option>${h.map((name,j)=>`<option value="${j}" ${raw.mapping[i]===j?'selected':''}>${j+1} · ${esc(name)}</option>`).join('')}</select></label>`).join('')}</div><small>可更换自动匹配的列。仅选中的列会随任务存入本地数据库。</small></div>`
 $('next').disabled=false
 $('next').scrollIntoView({block:'nearest'})
}
function next(){
 try{
 const m=Array.from(document.querySelectorAll('.match'),x=>+x.value)
 if(m.includes(-1)||new Set(m).size!==m.length)throw Error('每个字段需要对应不同的数据列')
 if(!$('limit').value||!$('limit').checkValidity())throw Error('请填写有效的非负整数阈值')
 if($('asof')&&!$('asof').value)throw Error('请选择余额快照日期')
 Object.assign(draft,{source:raw.source,sheet:raw.pages[raw.page||0],fields:m.map(i=>raw.table[0][i]),title:$('tasktitle').value.trim()||names[draft.kind],limit:Number($('limit').value),asof:$('asof')?.value||db.today,grid:raw.table.slice(1).map(row=>m.map(i=>row[i]??''))})
 draft.original=draft.grid.map(row=>row.slice());editor()
 }catch(e){warn(e)}
}
function editor(){
 const schema=db.schemas[draft.kind],cols=schema.cols
 modal('核对明细',`<div class="stack"><div class="notice break"><b>${esc(draft.title)}</b>　·　${schema.rule} ${draft.limit}${schema.unit}　${draft.kind==='debt'?'截至 '+esc(draft.asof):''}<br>校验 ${draft.grid.length} 行数据 → ${schema.desc} → 生成报告 → 人工审批</div>
 <div class="row"><small>可直接修改单元格，空白整行会跳过。行号对应导入表格。</small><button class="thin" onclick="validateGrid()">检查数据</button></div>
 <div class="scroll gridtable"><table><thead><tr><th>行号</th>${cols.map(x=>'<th>'+x+'</th>').join('')}</tr></thead><tbody>${draft.grid.map((r,i)=>'<tr><td>'+(i+2)+'</td>'+r.map((v,j)=>'<td><input maxlength="160" aria-label="第'+(i+2)+'行'+cols[j]+'" data-i="'+i+'" data-j="'+j+'" value="'+esc(v)+'"></td>').join('')+'</tr>').join('')}</tbody></table></div>
 <div id="validation"></div>
 <label><input id="ai" type="checkbox" ${db.model?'':'disabled'}> 发送报告摘要给模型，补充核查建议 <small>${db.model?'摘要可能含部门名和金额。不会发送原表。':'模型未连接，当前采用本地规则分析。'}</small></label></div>
 <div class="row foot"><button onclick="sourceForm()">返回重新选表</button><button id="run" class="primary">执行任务 ${icon('go')}</button></div>`,true)
 document.querySelector('.gridtable').oninput=e=>{draft.grid[+e.target.dataset.i][+e.target.dataset.j]=e.target.value;$('validation').innerHTML='';$('error').textContent=''}
 $('run').onclick=()=>go($('run'),async()=>{
   draft.ai=$('ai').checked
   if(!await validateGrid(true))return
   const r=await api('run',draft);await openTask(r.id);pop.close()
 })
 validateGrid()
}
async function validateGrid(executing=false){
 const node=$('validation'),slice=JSON.stringify(draft.grid)
 const confirmed=$('duplicate')?.checked
 $('error').textContent=''
 try{
  const r=await api('prepare',draft)
  if(node!==$('validation')||slice!==JSON.stringify(draft.grid))return false
  const duplicate=r.duplicate&&!draft.parent
  node.innerHTML='<div class="notice '+(duplicate?'warn':'')+'">'+r.count+' 行校验通过'+(duplicate?'。发现相同数据的历史任务。<label><input id="duplicate" type="checkbox" '+(confirmed?'checked':'')+'> 我确认要再次分析这份数据</label>':'')+'</div>'
  if(duplicate&&!confirmed){if(executing)throw Error('请确认是否重复分析');return false}
  return true
 }catch(e){if(node===$('validation'))warn(e);return false}
}

