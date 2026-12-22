let workspace15
const init15=new URLSearchParams(location.hash.slice(1)).get('setup')
if(init15)history.replaceState(null,'',location.pathname)
const fields15=(create=false)=>`<label>账号<input name="account" required minlength="2" maxlength="32" pattern="[A-Za-z0-9_一-鿿\\-]{2,32}" autocomplete="username" placeholder="2 至 32 位中文、字母、数字、下划线或短横线"></label>
<label>密码<input name="password" type="password" minlength="10" maxlength="128" required autocomplete="${create?'new-password':'current-password'}" placeholder="至少 10 个字符"></label>
${create?'<label>再次输入密码<input name="repeat" required type="password" autocomplete="new-password"></label>':''}`
async function logout15(){
 await api('workspace/logout',{})
 location.reload()
}
function bind15(form,action){
 form.onsubmit=e=>{
   e.preventDefault()
   go(e.submitter,async()=>{
     const b={name:form.elements.account.value,password:form.elements.password.value}
     if(form.elements.repeat&&form.elements.repeat.value!==b.password)throw Error('两次密码不一致')
     if(action==='start'){
       const r=await fetch('/api/workspace/start',{method:'POST',headers:{'X-Office':'1','X-Setup':init15||'','Content-Type':'application/json'},body:JSON.stringify(b)})
       if(!r.ok)throw Error((await r.json()).detail||'无法启用，请重新启动桌面版')
     }else{
       if(action==='member')b.role=form.elements.role.value
       await api('workspace/'+action,b)
     }
     if(action==='member')return admin15Open()
     location.reload()
   })
 }
}
function password15(){
 modal('修改密码',`<form id="rotate15" class="stack">
 <label>当前密码<input name="old" type="password" required autocomplete="current-password"></label>
 <label>新密码<input name="next" type="password" minlength="10" maxlength="128" required autocomplete="new-password"></label>
 <label>确认新密码<input name="again" type="password" required autocomplete="new-password"></label>
 <button class="primary">更新并退出所有登录</button></form>`)
 $('rotate15').onsubmit=e=>{
   e.preventDefault()
   const f=e.target.elements
   go(e.submitter,async()=>{
     if(f.next.value!==f.again.value)throw Error('两次密码不一致')
     await api('workspace/password',{old:f.old.value,new:f.next.value})
     location.reload()
   })
 }
}
async function admin15Open(){
 if(!workspace15.active){
   modal('启用本机协作',`<form id="start15" class="stack">
   <div class="notice">当前为单人模式。启用后，15.0 每次启动都需登录，管理员可创建运营和财务账号。账号仅约束本版本，不限制直接访问本机文件或旧版本。</div>
   ${fields15(true)}
   <label><input type="checkbox" required> 我已妥善保存管理员密码。启用后不能关闭协作，忘记密码无法自助找回。</label>
   <button class="primary">创建管理员并启用</button></form>`)
   bind15($('start15'),'start')
   return
 }
 const d=await api('workspace/admin')
 modal('工作区成员与审计',`<div class="stack">
 <div class="notice">运营可查看巡检并更新跟进状态，财务可查看待审批摘要并审批。21.0 协作中心的经营报告需另一位财务或管理员复核。</div>
 ${opTable(['账号','角色','状态','管理'],d.members.map(([name,role,on],i)=>[esc(name),esc(role),on?'启用':'已停用',role==='管理员'?'—':'<button class="link" data-toggle="'+i+'">'+(on?'停用':'启用')+'</button>']))}
 <button class="link" onclick="password15()">修改我的密码</button><details><summary>新增成员</summary><form class="stack" id="member15">${fields15(true)}<label>角色<select name="role"><option>运营</option><option>财务</option></select></label><button class="primary">创建账号</button></form></details>
 <div class="row wrap"><div><b>经营数据库</b><small>创建本地副本并在内存中试恢复，不含 MySQL 协作库、账号、任务及服务设置。备份文件未加密。</small></div><button id="backup15">备份并校验</button></div><small id="saved15" class="break"></small>
 <details><summary>最近 60 次操作</summary>${opTable(['本机时间','账号','操作','结果'],d.events.map(([t,n,a,c])=>[esc(t),esc(n),esc(a),c<300?'成功':'失败 '+c]))}</details></div>`,true)
 bind15($('member15'),'member')
 pop.querySelectorAll('[data-toggle]').forEach(b=>b.onclick=()=>go(b,async()=>{
   const [name,,on]=d.members[b.dataset.toggle]
   await api('workspace/toggle',{name,enabled:!on})
   await admin15Open()
 }))
 $('backup15').onclick=e=>go(e.target,async()=>{
   const out=await api('workspace/backup',{})
   if($('saved15'))$('saved15').textContent='恢复校验通过 · '+out.tables+' 张表 · '+out.path
 })
}
async function boot15(){
 const s=workspace15=await api('workspace/session')
 if(!s.name)return location.replace('/')
 if(s.role==='管理员'){
   const q=new URLSearchParams(location.search)
   if(q.get('view')==='creative'){
     selected20=q.get('source')||'demo'
     days20=[7,14,30].includes(+q.get('days'))?+q.get('days'):14
     return show('creative')
   }
   return show()
 }
 $('side').style.display='none'
 document.body.style.display='block'
 root.closest('main').style.cssText='margin:0 auto;width:100%;max-width:980px'
 $('bar').innerHTML='<b>OfficePilot · 本机协作</b>'
 if(!s.name){
   root.innerHTML=`<form class="box stack" id="login15" style="max-width:420px;margin:10vh auto"><h1>登录工作区</h1>${fields15()}<button class="primary">登录</button></form>`
   bind15($('login15'),'login')
   return
 }
 $('bar').innerHTML+=`<div class="flex">${esc(s.name)} · ${esc(s.role)}<a class="link" href="/">协作中心</a><button class="link" onclick="location.reload()">刷新</button><button class="link" onclick="password15()">修改密码</button><button onclick="logout15()">退出</button></div>`
 if(s.role==='财务'){
   const tasks=await api('workspace/queue')
   root.innerHTML='<h1>财务审批</h1><small>最近 50 份待审批任务 · 仅变更审批状态，不会外发</small>'+tasks.map((t,i)=>`<form class="box stack section" data-vote="${i}"><b>${esc(t.at)} · ${esc(t.id.slice(0,8))}</b><div style="white-space:pre-wrap">${esc(t.summary)}</div><input required maxlength="200" name="note" placeholder="填写审批意见"><div class="flex"><button value="approve" class="primary">通过</button><button value="reject">驳回</button></div></form>`).join('')+(tasks.length?'':'<p>暂无待审批任务</p>')
   root.querySelectorAll('form').forEach(f=>f.onsubmit=e=>{
     e.preventDefault()
     go(e.submitter,async()=>{
       await api('workspace/vote',{task:tasks[f.dataset.vote].id,note:f.elements.note.value,action:e.submitter.value})
       await boot15()
     })
   })
 }else{
   const list=await api('monitor')
   root.innerHTML='<h1>运营跟进</h1><small>最近 60 次巡检 · 仅可调整跟进状态</small><select id="scans15">'+list.map(t=>`<option value="${t.id}">${esc(t.title)} · ${t.at} · 待跟进 ${t.pending}</option>`).join('')+'</select><div class="stack section" id="issues15"></div>'
   if(!list.length){$('issues15').textContent='暂无巡检记录';return}
   const select=$('scans15')
   select.onchange=async()=>{
     const r=await api('monitor/'+select.value)
     if(r.id!==select.value)return
     $('issues15').innerHTML=r.items.map((x,i)=>`<div class="box row wrap"><div><b>${esc(x.platform)} · ${r.day}</b><p>${esc(x.tags.join(' · '))}</p><small>贡献利润 ${signed9(x.profit)}　退款 ${yuan(x.refund)}</small></div><select data-item="${i}" style="width:auto">${['待核查','跟进中','已处理'].map(y=>'<option '+(x.status===y?'selected':'')+'>'+y+'</option>').join('')}</select></div>`).join('')||'未发现异常'
     root.querySelectorAll('[data-item]').forEach(b=>b.onchange=async()=>{
       b.disabled=true
       try{
         const next=await api('monitor/'+r.id,{index:+b.dataset.item,status:b.value})
         if(select.value===r.id)select.selectedOptions[0].textContent=r.title+' · '+r.at+' · 待跟进 '+next.items.filter(v=>v.status!=='已处理').length
         toast('已保存')
       }catch(e){await select.onchange();warn(e)}finally{b.disabled=false}
     })
   }
   await select.onchange()
 }
}
