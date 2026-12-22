function quality16(x){
 const stores=Object.entries(x.shops)
 return `<div class="notice"><b>${x.n} 行订单 · ${stores.length} 家店</b>　${x.first} 至 ${x.last}<br>新增 ${x.added} 行 · 跳过重复 ${x.repeated} 行 · 更新差异 ${x.changed} 行
 <small>期间 ${x.missing} 天未见订单 · ${x.zero} 行成本为零，请核对完整性。金额为人民币元。</small></div>
 ${opTable(['店铺','行数','实付','退款','贡献利润'],stores.map(([n,[count,p,f,v]])=>[esc(n),count,yuan(p),yuan(f),signed9(v)]))}`
}
async function source16(batch){
 const panel=$('source16')
 if(!panel)return
 panel.innerHTML=''
 panel.hidden=!batch.startsWith('u16_')
 if(panel.hidden)return
 const x=await api('data16/'+batch)
 if(!panel.isConnected||$('batch4').value!==batch)return
 panel.innerHTML=`<div class="row wrap"><h2>店铺经营概览</h2><button id="probe16">调查最新付款日 →</button></div>
 ${quality16(x)}
 <details><summary>导入来源与字段</summary><p>${esc(x.shop)} · ${esc(x.file)} · ${esc(x.tab)} · 表头第 ${x.line} 行 · ${x.at}</p>
 ${x.parent?'<button class="link" id="parent16">查看原批次 '+esc(x.parent.slice(-6))+' →</button>':'独立批次'}
 <small>${x.fields.map((f,i)=>esc(f)+' ← '+esc(x.header[i])).join('　')}</small></details>`
 $('probe16').onclick=()=>openProbe('',batch,x.last).catch(warn)
 if($('parent16'))$('parent16').onclick=()=>warehousePage(x.parent)
}
function open16(){
 const prior=opMeta.batches.filter(b=>b[0].startsWith('u16_'))
 modal('导入与合并订单',`<form class="stack" id="intake16">
 <small>每次选一家店的订单表，支持 XLSX 和 CSV，最多 15 MB、5 万行。请使用唯一订单行号，金额按行分摊，成本填退货冲回后的总额。</small>
 <div class="two"><label>店铺名称<input name="shop" required maxlength="48" placeholder="合并时请沿用原店名"></label>
 <label>订单文件<input required name="file" type="file" accept=".xlsx,.csv"></label></div>
 <label>合并到<select name="base"><option value="">独立创建新批次</option>${prior.map(([k,n,c])=>'<option value="'+k+'">'+esc(n)+' · '+c+' 行</option>').join('')}</select></label>
 <div class="two"><label>工作表<select name="tab"><option value="">自动选第一张</option></select></label>
 <label>表头所在行<input name="line" type="number" min="1" max="50" placeholder="自动识别前十行"></label></div>
 <div id="map16"></div><button id="preview16">识别并预检</button>
 <div id="result16" class="stack"></div></form>`,true)
 const f=$('intake16'),el=f.elements,view=$('result16'),map=$('map16')
 if($('batch4').value.startsWith('u16_'))el.base.value=$('batch4').value
 const clear=()=>{map.innerHTML='';view.innerHTML=''}
 f.onchange=e=>{
   if(e.target.name==='file'){el.tab.innerHTML='<option value="">自动选第一张</option>';el.line.value='';clear()}
   else if(e.target.name==='tab'){el.line.value='';clear()}
   else if(e.target.name==='line')clear()
 }
 f.oninput=e=>{if(e.target.id!=='replace16')view.innerHTML=''}
 function body(){
   const fd=new FormData(f)
   if(!el.line.value)fd.delete('line')
   const cols=[...map.querySelectorAll('select')].map(x=>+x.value)
   if(cols.length)fd.set('mapping',JSON.stringify(cols))
   return fd
 }
 f.onsubmit=e=>{
   e.preventDefault()
   go($('preview16'),async()=>{
     view.innerHTML=''
     const fd=body()
     const x=await api('data16',fd)
     if(!f.isConnected||el.file.files[0]!==fd.get('file')||el.shop.value!==fd.get('shop')||el.base.value!==fd.get('base'))return
     el.tab.innerHTML=x.tabs.map(t=>'<option>'+esc(t)+'</option>').join('')
     el.tab.value=x.tab
     el.line.value=x.line
     map.innerHTML='<details '+(x.warning?'open':'')+'><summary>核对 11 个字段映射</summary><div class="two">'+x.fields.map((key,i)=>'<label>'+esc(key)+'<select><option value="-1">选择来源列</option>'+x.header.map((v,j)=>'<option value="'+j+'" '+(x.mapping[i]===j?'selected':'')+'>'+(j+1)+' · '+esc(v)+'</option>').join('')+'</select></label>').join('')+'</div></details>'
     if(x.warning||x.errors){
       view.innerHTML='<div class="notice warn">'+(x.warning?esc(x.warning):x.invalid+' 行未通过，尚未导入。<br>'+x.errors.map(esc).join('<br>'))+'</div>'
     }else{
       view.innerHTML=quality16(x)+(x.changed?'<b>同一店铺、平台和订单行号的差异 · 前 10 条</b>'+opTable(['订单行号','变更字段','原值 → 新值'],x.diff.map(d=>[esc(d.platform)+' · '+esc(d.order),esc(d.fields.join('、')),d.before.map((v,i)=>v===d.after[i]?'':x.fields[i+1]+' '+(i<5?esc(v):yuan(v))+' → '+(i<5?esc(d.after[i]):yuan(d.after[i]))).filter(Boolean).join('<br>')]))+'<label><input type="checkbox" id="replace16"> 确认全部 '+x.changed+' 行以新文件为准。旧批次保留。</label>':'')+'<button type="button" class="primary" id="commit16">确认并生成批次</button>'
       $('commit16').onclick=e=>go(e.target,async()=>{
         if(x.changed&&!$('replace16').checked)throw Error('请先确认更新差异')
         const next=body()
         next.set('confirm',x.token)
         next.set('replace',String(!!x.changed))
         const r=await api('data16',next)
         if(!f.isConnected)return
         pop.close()
         opMeta=await api('v4')
         await warehousePage(r.id)
         toast(r.reused?'数据相同，已打开原批次':'新批次已保存')
       })
     }
     view.scrollIntoView({block:'nearest'})
   })
 }
}
