const isTrade=k=>k==='stock'||k==='recon'||k==='sku'
const billCols=['平台','店铺','订单号','流水号','入账净额']
function tradePanel(v){
 const groups=[...new Set(v.rows.map(r=>r.flag||'正常'))]
 return '<div class="rule section"><b>异常分布</b><small>点击类别筛选明细，打开凭据查看计算过程。</small></div><div class="flex wrap">'+groups.map((g,i)=>{
 const ids=v.rows.flatMap((r,j)=>(r.flag||'正常')===g?[j]:[])
 return '<button class="seg" onclick="tradeDrill(['+ids+'],this)">'+esc(g)+' · '+ids.length+'</button>'
 }).join('')+'</div>'
}
function tradeDrill(ids,btn){
 scope='all';drill=ids;$('lineSearch').value=''
 $('answer').innerHTML='<div class="notice">'+esc(btn.textContent)+' <button class="link" onclick="clearDrill();lines()">清除筛选</button></div>';lines();$('answer').scrollIntoView({block:'center'})
}
function tradeStart(kind,limit,instruction,parent){
 const rule=db.schemas[kind],sp=parent?.spec, stock=kind==='stock'
 const inputs=(stock?[kind]:[kind,'bill']).map((key,i)=>{
   const cols=i?billCols:rule.cols
   return {key,cols,name:stock?'库存表':i?'平台流水':'ERP 订单',page:0,
    raw:sp?{pages:[(i?sp.billSheet:sp.sheet)||'原始表'],source:i?sp.billSource:parent.source,table:[cols,...(i?sp.bill:sp.grid)],mapping:cols.map((_,j)=>j)}:null}
 })
 const data={kind,limit:sp?.limit??limit??rule.limit,title:sp?.title||rule.title,parent:parent?.id||'',instruction:sp?.instruction||instruction}
 const help=stock?'每个仓库、SKU 一行。按近 7 天销量估算交期和安全期需求，只填交期内能到货的在途量。':'请用同一结算范围的人民币账单。订单按平台、店铺、订单号唯一。流水允许拆账，退款填负数，平台费用填正数。'
 function form(){
 modal(rule.title+'　·　导入数据',`<div class="stack"><div class="notice">${help}</div>
 <div class="two"><label>任务名称<input id="taskname" value="${esc(data.title)}" maxlength="60"></label><label>${stock?'安全库存天数':'允许差额（分）'}<input id="threshold" type="number" min="0" value="${data.limit}"></label></div>
 <div class="${stock?'':'two'}">${inputs.map((f,i)=>`<div class="box tradefile"><div class="row"><b>${f.name}</b><a href="/template/${f.key}">下载模板</a></div><input type="file" id="upload${i}" accept=".csv,.xlsx"><div id="loaded${i}"></div></div>`).join('')}</div>
 <small>Excel 或 CSV，每表最多 500 行，首行为列名。编号请设为文本，公式请粘贴为值。明细仅在本机计算。</small>
 <div class="row"><button id="demo">小样例</button><button id="season">双十二模拟数据</button><button class="primary" id="next">核对明细 →</button></div></div>`,true)
 $('taskname').oninput=e=>data.title=e.target.value
 $('threshold').oninput=e=>data.limit=e.target.value
 function draw(f,i){
   const r=f.raw,el=$('loaded'+i)
   if(!r){el.innerHTML='';return}
   el.innerHTML=`<div class="notice break">${esc(r.source)} · ${r.table.length-1} 行</div>`+(r.pages.length>1?'<select aria-label="工作表">'+r.pages.map((v,j)=>'<option value="'+j+'" '+(j===f.page?'selected':'')+'>'+esc(v)+'</option>').join('')+'</select>':'')+'<div class="mapping">'+f.cols.map((col,j)=>'<label>'+esc(col)+'<select data-col="'+j+'"><option value="-1">选择列</option>'+r.table[0].map((h,k)=>'<option value="'+k+'" '+(r.mapping[j]===k?'selected':'')+'>'+esc(h)+'</option>').join('')+'</select></label>').join('')+'</div>'
   el.querySelectorAll('[data-col]').forEach(c=>c.onchange=()=>{r.mapping[c.dataset.col]=Number(c.value);f.edited=null})
   const sel=el.querySelector('[aria-label]')
   if(sel)sel.onchange=()=>load(f,i,f.file,+sel.value)
 }
 let pending=0
 async function load(f,i,file,page=0){
  const fd=new FormData();fd.append('kind',f.key);fd.append('page',page);if(file)fd.append('file',file)
  $('error').textContent='';$('next').disabled=true;$('demo').disabled=true;$('upload'+i).disabled=true;pending++
  f.raw=null;f.edited=null;draw(f,i)
  try{f.raw=await api('preview',fd);f.file=file;f.page=page;draw(f,i)}catch(e){warn(e)}
  finally{pending--;$('next').disabled=$('demo').disabled=!!pending;$('upload'+i).disabled=false}
 }
 inputs.forEach((f,i)=>{draw(f,i);$('upload'+i).onchange=e=>{if(e.target.files[0])load(f,i,e.target.files[0])}})
 $('season').onclick=()=>go($('season'),async()=>{
   const file=await seasonBook()
   await Promise.all(inputs.map((f,i)=>{ $('upload'+i).value='';return load(f,i,file,stock?2:3+i) }))
 })
 $('demo').onclick=()=>inputs.forEach((f,i)=>{$('upload'+i).value='';load(f,i,null)})
 $('next').onclick=()=>go($('next'),async()=>{
  inputs.forEach((f,i)=>{
   const r=f.raw
   if(!r)throw Error('请导入'+f.name+'或载入示例数据')
   if(r.mapping.includes(-1)||new Set(r.mapping).size!==f.cols.length)throw Error('请逐一匹配'+f.name+'的列，不能重复选择')
   const grid=r.table.slice(1).map(row=>r.mapping.map(j=>row[j]??''))
   f.edited??=grid.map(row=>row.slice())
   const fields=r.mapping.map(j=>r.table[0][j])
   Object.assign(data,i?{bill:f.edited,originalBill:grid,billSheet:r.pages[f.page],billSource:r.source,billFields:fields}:{grid:f.edited,original:grid,sheet:r.pages[f.page],source:r.source,fields})
  })
  review()
 })
 }
 function review(){
 modal(rule.title+'　·　核对明细',`<div class="stack"><div class="notice">${stock?'目标库存 = 日均销量 ×（采购交期 + 安全天数），向上取整。补货量 = 目标 − 可用 − 在途，最低为 0。':'应收 = 实付 − 退款 − 平台费用。差额 = 同单流水合计 − 应收。重复记录与单边记录独立复核。'}<br>${rule.rule}${esc(data.limit)}${rule.unit} · 可直接修改下表</div>
 ${inputs.map((f,i)=>`<h3>${f.name} · ${f.edited.length} 行</h3><div class="scroll tradegrid"><table><thead><tr><th>行</th>${f.cols.map(col=>'<th>'+col+'</th>').join('')}</tr></thead><tbody>${f.edited.map((row,j)=>'<tr><td>'+(j+2)+'</td>'+row.map((v,k)=>'<td><input data-at="'+[i,j,k].join(',')+'" value="'+esc(v)+'" maxlength="160"></td>').join('')+'</tr>').join('')}</tbody></table></div>`).join('')}
 ${db.model?'<label><input id="aiTrade" type="checkbox"> 将汇总摘要发给已配置的模型，生成复核建议（不含订单号或原表）</label>':''}<div id="check"></div><div class="row"><button id="back">修改设置</button><button class="primary" id="run">开始${rule.title}</button></div></div>`,true)
 $('back').onclick=form
 pop.querySelectorAll('[data-at]').forEach(el=>el.oninput=()=>{
 const [i,j,k]=el.dataset.at.split(',');inputs[i].edited[j][k]=el.value;$('check').innerHTML='';el.classList.add('changed')
 })
 $('run').onclick=()=>go($('run'),async()=>{
   const body=JSON.parse(JSON.stringify(data));body.ai=!!$("aiTrade")?.checked
   const res=await api('prepare',body)
   if(res.duplicate&&!data.parent&&!$('duplicate')?.checked){
     $('check').innerHTML='<label class="notice warn"><input type="checkbox" id="duplicate"> 已有相同数据，确认再次分析</label>';return
   }
   const r=await api('run',body);await openTask(r.id);pop.close()
 })
 }
 form()
}

