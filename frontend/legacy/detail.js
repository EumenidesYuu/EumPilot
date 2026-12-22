let drill=null;let scope='all',back='home'
async function openTask(id){
 if(current!=='detail')back=current
 const [desk,detail]=await Promise.all([api('desk'),api('case/'+id)])
 drill=null;db=desk;s=detail;record=db.tasks.find(t=>t.id===id)
 current='detail';scope=back==='follow'?'todo':'all';shell();render();window.scrollTo(0,0)
}
function actionButton(key,label,style='primary'){return '<button class="'+style+'" onclick="action(\''+key+'\')">'+label+'</button>'}
function controls(){
 if(s.status==='待审批')return actionButton('reject','退回修改','danger')+actionButton('approve','审批通过')
 if(s.status==='已退回')return record.child?'<button class="primary" onclick="openTask(record.child)">查看修订版</button>':'<button class="primary" onclick="start(record.kind,null,\'\',s)">修订并重新提交</button>'
 if(s.status==='已通过')return db.feishu?actionButton('send','发送飞书摘要'):'<button onclick="settings()">配置说明</button>'
 if(s.status==='中断')return actionButton('resume','从检查点恢复')
 if(['待核实','发送失败'].includes(s.status))return actionButton('reset','核对是否送达')
 return ''
}
function salesChart(r){
 const max=Math.max(1,...r.items.flatMap(x=>[x.previous,x.current]))
 return '<div class="row section"><h3>部门销售对比</h3><small>浅色上周 · 深色本周 · 按本周前八</small></div>'+r.items.slice(0,8).map(x=>`<div class="chartrow"><div class="ellipsis">${esc(x.name)}</div><div><i style="background:#b5d8ca;width:${x.previous/max*100}%" title="上周 ${x.previous/100} 元"></i><i style="background:#13836a;width:${x.current/max*100}%" title="本周 ${x.current/100} 元"></i></div><b class="align ${x.delta<0?'danger':'green'}">${x.previous?(x.delta/x.previous*100).toFixed(2)+'%':'无基数'}</b></div>`).join('')
}
function render(){
 const v=s.view,sp=s.spec||{},n=v?v.rows.filter(x=>x.flag).length:0
 root.innerHTML=`<div class="row wrap"><button class="plain" onclick="show(back)">${icon('back')}返回${tabs[back]}</button><div class="flex">${v?`<a href="/download/${record.id}/xlsx">${icon('down')} Excel</a><a href="/download/${record.id}/docx">${icon('down')} Word</a>`:''}</div></div>
 <div class="row section wrap"><div class="fill"><h1 class="break">${esc(record.title)} <span class="muted">V${record.rev}</span> ${badge(s.status)}</h1><small class="break">${esc(record.source)}　·　${record.created}　·　#${record.id.slice(0,8)} ${sp.parent?'<button class="link" onclick="openTask(s.spec.parent)">对照上一版</button>':''}</small></div><div class="flex wrap">${controls()}</div></div>
 ${s.note?'<div class="notice warn section">审批意见　'+esc(s.note)+'</div>':''}`
 if(!v){root.innerHTML+='<div class="box section">当前任务'+esc(s.status)+'。可在任务记录查看进度。</div>';return}
 root.innerHTML+=`<div class="metrics section">${v.metrics.map(([k,val])=>'<div class="box"><small>'+esc(k)+'</small><div class="num">'+esc(val)+'</div></div>').join('')}</div>
 <div class="info section"><div class="box summary"><div class="row"><h2>核查摘要</h2><button class="link" onclick="copyText(s.summary)">复制摘要</button></div><p class="break">${esc(s.summary)}</p>
 ${s.advice?'<div class="notice section"><b>模型建议 · 待核实</b><p class="break">'+esc(s.advice)+'</p></div>':''}
 ${isTrade(record.kind)?tradePanel(v):record.kind==='sales'?salesChart(s.result):'<div class="rule section"><b>'+n+' 条核查项</b><small>'+(record.kind==='expense'?'重复号码仅在本表内比对，忽略首尾空格和英文字母大小写。请对照原始票据核实。':'未收余额按应收减已收计算。未到期或已经结清的账单不会生成催款草稿。')+'</small></div><div class="notice">打开下方明细的「查看凭据」，可复制跟进草稿。审批后可逐条记录处理结果。</div>'}</div>
 <div class="box"><h3>执行记录</h3><div class="rule break">${esc(s.focus)}<small>${esc(sp.sheet)} · ${v.rows.length} 行</small></div>${s.logs.map(l=>'<div class="log">'+esc(l)+'</div>').join('')}
 <small>${s.usage?.total_tokens!=null?s.usage.total_tokens+' Tokens '+(s.usage.cny!=null?' · ¥'+s.usage.cny:''):s.use_ai?'用量未知':'仅本地计算'}</small>
 <details><summary>查看来源与字段映射</summary>${sp.bill?'<small class="break">平台流水 · '+esc(sp.billSource)+' / '+esc(sp.billSheet)+'<br>'+sp.billFields.map((v,i)=>esc(v)+' → '+billCols[i]).join('<br>')+'<br>订单表</small>':''}<small class="break">${esc(sp.instruction||'')}<br>${(sp.fields||[]).map((v,i)=>esc(v)+' → '+db.schemas[record.kind].cols[i]).join('<br>')}<br>${sp.digest?'数据 SHA256<br>'+esc(sp.digest):'旧版任务无原始快照'}</small></details></div></div>
 <section class="box section"><h3>查问这份报告</h3><small>${isTrade(record.kind)?'可按仓库、SKU、订单号或异常类型查询。':'本地按名称、金额排名或核查条件筛选，结果会关联下方明细。'}</small>
 <form id="askform" class="flex" style="margin:12px 0"><input id="question" maxlength="120" required placeholder="输入名称或选择下方问题"><button class="primary">查询</button></form>
 <div id="questions" class="flex wrap"></div><div id="answer"></div>
 ${sp.changes?.length?'<details><summary>查看 '+sp.changes.length+' 处手动修改</summary>'+sp.changes.map(x=>'<div class="log">第 '+x.line+' 行 · '+esc(x.field)+'　'+esc(x.before)+' → '+esc(x.after)+'</div>').join('')+'</details>':''}</section>
 <div class="row section wrap" id="detailHead"><h2>核查明细</h2><div class="flex wrap">${[['all','全部 '+v.rows.length],['flag','需核查 '+n],['todo','未跟进 '+(n-Object.keys(s.done).length)]].map(([v,l])=>'<button class="seg" data-scope="'+v+'" onclick="clearDrill();scope=this.dataset.scope;lines()">'+l+'</button>').join('')}<input type="search" placeholder="搜索明细" style="width:150px;padding:6px" id="lineSearch" oninput="lines()"></div></div><div id="lines"></div>`
 const qs={sku:['规格冲突','多候选','名称待核','无匹配'],stock:['需采购','缺货','在途待核','无动销'],recon:['少收','多收','重复','仅流水','仅订单','核对通过'],sales:['下降最多的部门','本周销售额前三','增长合计'],expense:['重复票号','缺少票号','金额最高的报销'],debt:['逾期未结清','需催办金额合计','未收金额前三']}
 $('questions').innerHTML=qs[record.kind].map(q=>'<button class="seg">'+q+'</button>').join('')
 $('questions').onclick=e=>{if(e.target.tagName==='BUTTON'){$('question').value=e.target.textContent;$('askform').requestSubmit()}}
 $('askform').onsubmit=e=>{e.preventDefault();go($('askform').querySelector('button'),async()=>{
   const r=await api('case/'+record.id+'/ask',{q:$('question').value})
   drill=r.indices;scope='all';$('lineSearch').value=''
   $('answer').innerHTML='<div class="notice section">'+esc(r.criteria)+'<br><b>'+esc(r.answer)+'</b> <button class="link" onclick="clearDrill();lines()">清除筛选</button></div>'
   lines()
 })}
 lines()
}
function clearDrill(){drill=null;$('answer').innerHTML=''}
function lines(){
 document.querySelectorAll('[data-scope]').forEach(x=>x.classList.toggle('chosen',x.dataset.scope===scope))
 const q=$('lineSearch').value.toLowerCase()
 const rows=(drill?drill.map(i=>[s.view.rows[i],i]):s.view.rows.map((r,i)=>[r,i])).filter(([x,i])=>(scope==='all'||x.flag&&(scope!=='todo'||!s.done[i]))&&[...x.values,x.flag].join(' ').toLowerCase().includes(q))
 $('lines').innerHTML=rows.length?`<div class="box scroll tablebox"><table><tr>${s.view.cols.map(k=>'<th>'+esc(k)+'</th>').join('')}<th>核查结果</th><th></th></tr>${rows.map(([x,i])=>'<tr class="click" onclick="evidence('+i+')">'+x.values.map(t=>'<td class="ellipsis">'+esc(t)+'</td>').join('')+'<td><span class="pill '+(s.done[i]?'ok':x.flag?'wait':'')+'">'+(s.done[i]?'已跟进':esc(x.flag||'正常'))+'</span></td><td><button class="link">查看凭据</button></td></tr>').join('')}</table></div>`:'<div class="box empty">没有匹配的记录</div>'
}
async function copyText(t){
 try{await navigator.clipboard.writeText(t)}catch{
 const a=document.createElement('textarea');(pop.open?pop:document.body).append(a);a.value=t;a.select();const ok=document.execCommand('copy');a.remove();if(!ok)throw Error('请选中文字手动复制')
 }
 if(pop.open)$('error').textContent='已复制到剪贴板';else toast('已复制到剪贴板')
}
function evidence(i){
 const x=s.view.rows[i],done=s.done[i]
 modal(record.kind==='recon'?'对账凭据':'核查凭据 · 第 '+x.values[0]+' 行',`<div class="stack">${x.proof?'<div class="notice break">'+esc(x.proof)+'</div>':''}<div class="two">${s.view.cols.map((c,j)=>'<div class="break"><small>'+esc(c)+'</small>'+esc(x.values[j]||x.values[j]===0?x.values[j]:'缺失')+'</div>').join('')}</div>
 <div class="notice">${esc(x.flag||'未触发规则')}</div>${x.draft?`<label>跟进草稿 · 不自动发送<textarea rows="4" id="draft">${esc(x.draft)}</textarea></label><button onclick="copyText($('draft').value)">复制草稿</button>`:''}
 ${x.flag&&actionable(record)?`<label>跟进结果<textarea id="memo" maxlength="160" placeholder="例如，已向经办人核实并补齐原始票据">${esc(done?.note)}</textarea></label><div class="row"><small>${esc(done?.changed||'仅保存在本机')}</small><div class="flex">${done?'<button onclick="follow(this,'+i+',false)">撤销跟进</button>':''}<button class="primary" onclick="follow(this,${i},true)">保存跟进</button></div></div>`:'<small>审批通过后，可记录异常项的跟进结果。</small>'}</div>`)
}
function follow(btn,i,done){
 go(btn,async()=>{s=await api('case/'+record.id+'/follow',{line:i,done,note:$('memo').value});pop.close();db=await api('desk');shell();lines();toast('跟进记录已更新')})
}
function action(key){
 const title={approve:'确认审批通过',reject:'退回修改',send:'确认发送飞书摘要',reset:'确认消息未送达',resume:'恢复执行'}[key]
 modal(title,`<div class="stack"><p class="break">${key==='send'?esc(s.summary):key==='reset'?'请先在飞书核对消息，仅在未送达时重置。':key==='approve'?'通过后可以记录跟进或另行确认发送。审批不会自动推送。':key==='reject'?'退回后可修订数据并重新提交，当前版本保留。':'从最近保存的检查点继续。'}</p>${['approve','reject'].includes(key)?'<textarea id="opinion" maxlength="200" placeholder="审批意见'+(key==='reject'?'（必填）':'（可选）')+'"></textarea>':''}<div class="flex end"><button onclick="pop.close()">取消</button><button class="primary" id="confirm">确认</button></div></div>`)
 $('confirm').onclick=()=>go($('confirm'),async()=>{const note=$('opinion')?.value.trim()||'';if(key==='reject'&&!note)throw Error('请填写退回原因');const form=new FormData();form.set('note',key==='reset'?'未送达':note);await api('tasks/'+record.id+'/'+key,form);pop.close();await openTask(record.id)})
}
