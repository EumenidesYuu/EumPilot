function lab34(host,job,request,openJob,confirmAction,notice){
 const btn=document.createElement('button')
 btn.id='crLab'
 btn.className='primary'
 const variant=job.request.baseline34
 btn.textContent=variant?'查看 A/B 对照':'创意实验 · 生成或查看 B 版'
 const url='jobs/'+job.id
 host.append(btn)
 const run=async()=>openJob(await request(url+'/challenge',{}))
 if(!variant){
   btn.onclick=()=>confirmAction('选购指南对照实验','保留原图、商品快照和模型模式，只调整文案与构图提示。本机模式使用选购模板。已有 B 版时直接打开。'+notice,'继续',run)
   return
 }
 const box=document.createElement('section')
 box.className='lab34'
 host.closest('.cr-detail').prepend(box)
 function show(data){
   const column=(key,x)=>`<div><h3>${key} · ${key==='A'?'原版':'选购指南'}</h3>
    <img loading="lazy" alt="${key} 版海报" src="${esc(x.assets.poster)}">
    <b>${esc(x.copy.title)}</b><p>${esc(x.copy.body)}</p>
    <p>质检 ${x.quality.score} / 100　修订 ${x.revisions} 次</p>
    <small>步骤耗时 ${(x.ms/1000).toFixed(2)} 秒 · 已上报 ${x.tokens} tokens<br>提示词 ${esc(x.version)} · ${esc(x.models.join(' / '))}</small>
    ${x.assets.video?'<p><a href="'+esc(x.assets.video)+'" target="_blank" rel="noopener">播放短视频</a></p>':''}
    ${x.warnings.map(w=>'<p class="notice">'+esc(w)+'</p>').join('')}
    <details><summary>检查结果与提示词</summary>${x.quality.checks.map(c=>'<p>'+esc(c.name)+' · '+esc(c.note)+'</p>').join('')}
    <pre>${esc(JSON.stringify(x.prompts,null,2))}</pre></details></div>`
   const v=data.vote
   box.innerHTML=`<h2>创意对照实验</h2><small>同一商品快照 · ${esc(data.sku)} · 规则质检分不能预测点击率或成交率。本机模式仅比较模板。</small>
   <div class="lab34cols">${column('A',data.A)}${column('B',data.B)}</div>`+
   (v?`<p class="notice">评审完成 · ${v.winner==='neither'?'均不采用':v.winner+' 版'} · ${esc(v.actor)} · ${esc(v.note)}</p>`:
   `<form class="flex wrap"><select aria-label="评审选择"><option value="neither">均不采用</option><option value="A">选 A 版</option><option value="B">选 B 版</option></select>
     <input required minlength="2" maxlength="200" placeholder="记录评审理由，仅可提交一次"><button>提交评审</button></form>`)
   if(!v){
    const form=box.querySelector('form')
    form.onsubmit=e=>{e.preventDefault();go(form.querySelector('button'),async()=>show(await request(url+'/vote',{winner:form.querySelector('select').value,note:form.querySelector('input').value})))}
   }
 }
 btn.onclick=()=>go(btn,async()=>{show(await request(url+'/comparison'));box.scrollIntoView()})
}
