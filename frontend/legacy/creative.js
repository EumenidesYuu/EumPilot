// Each visit owns its form, async responses and polling lifetimes.
async function creativeHome(){
 root.innerHTML=`<div id="creative">
   <div class="row wrap cr-head"><h1>AI 营销创意中心</h1><div class="flex">
     <button id="crEdit" aria-pressed="true">创意制作</button>
     <button id="crLibrary" aria-pressed="false">素材库</button>
   </div></div>
   <section id="crDraft">正在读取商品与模型设置…</section>
   <section id="crView" hidden></section>
 </div>`
 const host=$('creative'),draft=$('crDraft'),view=$('crView')
 const edit=$('crEdit'),library=$('crLibrary')
 const request=(path,data)=>api('creative/'+path,data)
 const modes={offline35:'本机 FastWan',ds35:'DeepSeek + 本机 FastWan',director:'DeepSeek + 云端万相',deepseek:'DeepSeek 文案',local:'本机制作',hybrid:'千问识图与文案',cloud:'云端全流程'}
 const labels={queued:'排队中',running:'制作中',cancelling:'取消中',cancelled:'已取消',failed:'失败',done:'已完成'}
 const mediaNames={native:'原生 16 fps',poster:'商品海报',video:'短视频',source:'商品原图',copy:'文案',report:'任务报告'}
 const active=job=>['queued','running','cancelling'].includes(job.status)
 const summary=job=>`<span class="pill ${active(job)?'wait':job.status==='done'?'ok':job.status==='failed'?'bad':''}">${labels[job.status]}</span>`
 const path=id=>'jobs/'+encodeURIComponent(id)
 const op=(job,action,body={})=>request(path(job.id)+'/'+action,body)
 const favoriteText=job=>job.favorite?'★ 已收藏':'☆ 收藏'
 const asset=(job,key)=>esc(job.assets[key])
 const download=(job,key)=>job.assets?.[key]?`<a class="thin" href="${asset(job,key)}?download=1" download>${icon('down',15)}${mediaNames[key]}</a>`:''
 const modeNote='百炼会收到商品图、品名、事实、要求、平台、风格和策略。经营金额和订单明细留在本机。'
 const dsNote='DeepSeek 接收品名、事实、要求、平台、风格与策略，不上传原图或订单。'
 const charge='云端调用可能计费。已发出的请求无法撤回。'
 const noticeFor=m=>['local','offline35'].includes(m)?'':(['deepseek','ds35'].includes(m)?dsNote:m==='director'?dsNote+'万相会收到原图和镜头提示词。':modeNote)+charge
 let page=0,search='',saved=false,offset=0
 function switchPage(tab){
   view.querySelector('video')?.pause()
   view.replaceChildren()
   draft.hidden=tab!=='edit'
   view.hidden=!draft.hidden
   edit.setAttribute('aria-pressed',String(tab==='edit'))
   library.setAttribute('aria-pressed',String(tab==='library'))
   window.scrollTo(0,0)
   return ++page
 }
 function confirmAction(title,message,button,action){
   modal(title,`<div class="stack"><p>${esc(message)}</p><div class="flex end">
     <button id="crBack">返回</button><button id="crContinue" class="primary">${button}</button>
   </div></div>`)
   $('crBack').onclick=()=>pop.close()
   const proceed=$('crContinue'),back=$('crBack')
   proceed.onclick=()=>go(proceed,async()=>{
     back.disabled=true
     try{await action();if(proceed.isConnected)pop.close()}
     finally{back.disabled=false}
   })
 }
 function metrics(p){
   return `<div class="cr-metrics">
     <span>净销售额 <b>${yuan(p.net)}</b></span><span>贡献利润 <b>${signed9(p.margin)}</b></span>
     <span>退款 <b>${yuan(p.refund)}</b></span>
   </div><small>订单 ${esc(p.n)} 行，下单 ${esc(p.qty)} 件${p.available==null?'':'，可用库存 '+esc(p.available)+' 件'}</small>
   <p class="cr-strategy">${esc(p.strategy)}</p>`
 }
 function setupDraft(config,batches){
   const options=rows=>rows.map(x=>`<option>${esc(x)}</option>`).join('')
   draft.innerHTML=`<form id="crForm" class="box">
     <div class="cr-source">
       <select name="source" aria-label="订单来源"><option value="demo">模拟店群</option></select>
       <select name="days" aria-label="经营周期">${[7,14,30].map(n=>`<option value="${n}">近 ${n} 天</option>`).join('')}</select>
       <small id="crDates"></small>
       <button type="button" id="crPick" disabled><b>正在读取商品…</b>切换商品 ${icon('next',14)}</button>
     </div>
     <div class="cr-split">
       <div>
         <button type="button" class="cr-photo" id="crPhoto" aria-label="选择或拖入商品图片"></button>
         <input id="crFile" hidden type="file" accept="image/jpeg,image/png,image/webp">
         <div class="row wrap cr-caption"><small id="crFileName"></small>
           <div class="flex"><button type="button" class="link" id="crReset" hidden>恢复示例图</button>
           <button type="button" class="thin" id="crUpload">${icon('upload',15)}上传商品图</button></div></div>
         <div id="crBusiness" aria-live="polite"></div>
       </div>
       <div class="cr-fields">
         <label>商品名称<input name="name" required maxlength="48" placeholder="输入要展示的商品名"></label>
         <div class="two">
           <label>投放平台<select name="platform">${options(config.platforms)}</select></label>
           <label>文案风格<select name="style">${options(config.styles)}</select></label>
         </div>
         <label>已确认的商品事实（选填）<textarea name="facts" rows="2" maxlength="300" placeholder="如材质、尺寸、包装数量。仅填写可核实的信息。"></textarea></label>
         <label>创意要求（选填）<textarea name="direction" rows="2" maxlength="200" placeholder="例如面向开店新手，突出打包与送礼场景，语气轻松。"></textarea></label>
         <div class="cr-mode"><label>生成方式<select name="mode">
           <option value="local">本机制作，使用模板与商品原图</option>
           ${config.fastwan?'<option value="offline35">免费 AI 视频 · 本机 FastWan，无 API</option>':''}
           ${config.fastwan&&config.deepseek?'<option value="ds35">DeepSeek 导演 + 本机 FastWan，仅文本计费</option>':''}
           ${config.available&&config.deepseek?'<option value="director">DeepSeek 导演 + 万相云端视频，付费</option>':''}
           ${config.deepseek?'<option value="deepseek">DeepSeek 文案，本机识图与合成</option>':''}
           ${config.available?'<option value="hybrid">千问识图与文案，本机合成画面</option><option value="cloud">云端全流程，含 AI 生图与可选视频</option>':''}

         </select></label><label><input type="checkbox" name="video" checked> 生成短视频</label></div>
         <label id="crQuality" hidden>本机视频画质<select name="quality" disabled>
           <option value="smooth">清晰流畅 · 原生 16 fps，运动补帧至 32 fps</option>
           <option value="preview">快速预览 · 10 fps</option>
         </select><small>清晰流畅模式耗时更长，同时保留原生视频。横屏 576×384，方形 448×448，竖屏 384×576。</small></label>
         <small id="crNotice"></small>
         <div class="row wrap">
           <button type="button" class="link" id="crConfig">模型与提示词版本</button>
           <button id="crGenerate" class="primary" disabled>${icon('spark',17)}生成营销素材</button>
         </div>
         <div id="crError" class="error" role="alert"></div>
       </div>
     </div>
   </form><div class="row section"><h2>最近生成</h2><button type="button" class="link" id="crAll">查看素材库 ${icon('next',14)}</button></div>
   <div id="crRecent"></div>`
   const form=$('crForm'),f=form.elements,photo=$('crPhoto'),file=$('crFile')
   const pick=$('crPick'),submit=$('crGenerate'),err=$('crError')
   let product,upload,sample=false,revision=0
   for(const [id,title] of batches)f.source.add(new Option(title,id))
   f.source.value=[...f.source.options].some(o=>o.value===selected20)?selected20:'demo'
   f.days.value=days20
   $('crAll').onclick=()=>library.click()
   $('crConfig').onclick=()=>modal('创意模型设置',`<div class="stack">
     <p>百炼 ${config.available?'已配置，调用结果以任务记录为准':'未配置。在服务器环境变量中设置 DASHSCOPE_API_KEY 后重启'}。DeepSeek 文案 ${config.deepseek?"已配置":"未配置"}，使用商业版连接。</p>
     <div>${[['vision','图片理解'],['text','卖点与文案'],['image','海报底图'],['video','图生视频']].map(([key,text])=>`<div class="row log">${text}<b>${esc(config[key])}</b></div>`).join('')}
       <div class="row log">Prompt 版本<b>${esc(config.version)}</b></div></div>
     <p>导演模式失败时不会自动改用本机模板。普通百炼模式失败时会尝试本机制作。可在任务中查看各步骤实际使用的模型与提示词。</p>
     <small>${modeNote}${charge}</small>
   </div>`)
   f.mode.onchange=()=>{
     $('crQuality').hidden=f.quality.disabled=!['ds35','offline35'].includes(f.mode.value)
     f.video.disabled=['offline35','ds35','director'].includes(f.mode.value)
     if(f.video.disabled)f.video.checked=true
     $('crNotice').textContent=f.mode.value==='offline35'?'本地脚本模板 + 本机 GPU 扩散生成，约 5 秒无声短片，不上传数据。':f.mode.value==='local'
       ?'内置图使用预标注品类，上传图需人工核对。本机模板制作，不外发数据。'+(config.available?'':'未配置百炼密钥。')
       :noticeFor(f.mode.value)
   }
   f.mode.onchange()
   function preview(data){
     upload=data
     file.value=''
     photo.innerHTML=`<div>${icon('upload',26)}<b>拖入或选择商品图</b><small>JPG、PNG 或 WebP，最大 8 MB</small></div>`
     if(data||sample){
       const img=new Image()
       img.alt='商品图预览'
       const url=data&&URL.createObjectURL(data)
       img.onload=()=>{if(url)URL.revokeObjectURL(url)}
       img.onerror=()=>{
         if(url)URL.revokeObjectURL(url)
         if(photo.contains(img)){
           photo.textContent='图片无法加载，请重新上传'
           upload=null
           submit.disabled=true
         }
       }
       img.src=url||'/static/creative-sample.jpg'
       photo.replaceChildren(img)
     }
     $('crFileName').textContent=data?data.name:sample?'示例图 · 原色牛皮纸袋':'等待上传'
     $('crReset').hidden=!(sample&&data)
     submit.disabled=!product||!(data||sample)
     err.textContent=''
   }
   function chooseImage(data){
     if(!data)return
     if(data.size>8*1024*1024||!['image/png','image/jpeg','image/webp'].includes(data.type)){
       file.value=''
       return toast('请上传不超过 8 MB 的 JPG、PNG 或 WebP 图片')
     }
     preview(data)
   }
   $('crReset').onclick=()=>preview()
   $('crUpload').onclick=photo.onclick=()=>file.click()
   file.onchange=()=>chooseImage(file.files[0])
   photo.ondragover=e=>{e.preventDefault();photo.classList.add('chosen')}
   photo.ondragleave=()=>photo.classList.remove('chosen')
   photo.ondrop=e=>{e.preventDefault();photo.classList.remove('chosen');chooseImage(e.dataTransfer.files[0])}
   const products=q=>request('products?'+new URLSearchParams({source:f.source.value,days:f.days.value,q}))
   function select(p,keep=false){
     product=p
     pick.querySelector('b').textContent=p?[p.sku,p.name].filter(Boolean).join('　'):'未找到商品'
     $('crBusiness').innerHTML=p?metrics(p):'<small>请选择有订单的批次和周期。</small>'
     if(!keep){
       f.name.value=(p?.name||'').slice(0,48)
       f.facts.value=f.direction.value=''
     }
     sample=!!p&&f.source.value==='demo'&&p.sku==='OP0014'
     preview(keep?upload:null)
   }
   async function loadProducts(keep=false){
     const id=++revision,previous=keep&&product
     submit.disabled=pick.disabled=true
     pick.querySelector('b').textContent='正在读取商品…'
     $('crDates').textContent=''
     $('crBusiness').textContent=''
     product=null
     try{
       let r=await products(previous?previous.sku:'')
       if(previous&&!r.items.some(p=>p.sku===previous.sku))r=await products('')
       if(!form.isConnected||id!==revision)return
       $('crDates').textContent=r.first+' 至 '+r.last
       const match=previous&&r.items.find(p=>p.sku===previous.sku)
       select(match||r.items[0],!!match)
       pick.disabled=false
     }catch(e){
       if(!form.isConnected||id!==revision)return
       select(null)
       err.textContent=e.message
     }
   }
   f.source.onchange=()=>{selected20=f.source.value;loadProducts()}
   f.days.onchange=()=>{days20=+f.days.value;loadProducts(true)}
   pick.onclick=()=>{
     modal('选择商品',`<input id="crFind" type="search" maxlength="100" aria-label="搜索商品" placeholder="搜索 SKU 或商品名称">
       <small>最多显示 60 件商品。切换商品会清空原图和创意输入。</small><div id="crProducts"></div>`)
     const field=$('crFind'),list=$('crProducts')
     field.focus()
     let tick=0,delay
     async function searchProducts(){
       const id=++tick
       list.textContent='正在查找…'
       try{
         const r=await products(field.value.trim())
         if(!list.isConnected||id!==tick)return
         list.innerHTML=r.items.map(p=>`<button class="row wrap" aria-pressed="${p.sku===product?.sku}"><b>${esc(p.sku)}　${esc(p.name)}</b>
           <small>净销售额 ${yuan(p.net)}　贡献利润 ${signed9(p.margin)}</small></button>`).join('')||'没有匹配商品，请更换关键词'
         list.querySelectorAll('button').forEach((b,i)=>b.onclick=()=>{
           if(product?.sku!==r.items[i].sku)select(r.items[i])
           pop.close()
         })
       }catch(e){if(id===tick)list.textContent=e.message}
     }
     field.oninput=()=>{tick++;list.replaceChildren();clearTimeout(delay);delay=setTimeout(searchProducts,250)}
     searchProducts()
   }
   form.onsubmit=e=>{
     e.preventDefault()
     if(!product||submit.disabled)return
     if(!f.name.value.trim()){err.textContent='请输入商品名';f.name.focus();return}
     const data=new FormData(form)
     data.set('sku',product.sku)
     data.set('video',String(f.video.checked))
     if(upload)data.set('file',upload)
     err.textContent=''
     async function create(){
       const ticket=page
       const job=await request('jobs',data)
       if(host.isConnected&&ticket===page)openJob(job)
       else toast('任务已提交，可在素材库查看')
     }
     if(['ds35','director'].includes(f.mode.value)){
       confirmAction('确认 AI 视频制作',noticeFor(f.mode.value),'确认生成',create)
     }else if(f.mode.value==='deepseek'){
       confirmAction('确认生成文案',dsNote+charge,'确认生成',create)
     }else if(f.mode.value==='cloud'){
       confirmAction('确认云端生成','本次将使用百炼识图、生成文案和海报底图'+(f.video.checked?'，并调用图生视频模型':'')+'。'+modeNote+charge,'确认生成',create)
     }else{
       go(submit,async()=>{
         try{await create()}catch(e){err.textContent=e.message}
       })
     }
   }
   loadProducts()
 }

 function renderRows(list,jobs){
   list.innerHTML=jobs.map(job=>{
     const img=job.assets?.poster||job.assets?.source,q=job.result?.quality,r=job.request
     return `<div class="cr-item">
       <button class="cr-open">
         ${img?`<img loading="lazy" src="${esc(img)}" alt="">`:'<span></span>'}
         <span><b>${esc(job.result?.copy?.title||r.name)}</b>
           <small>${esc(r.sku)}　${esc(r.platform)} · ${modes[r.mode]}${job.assets?.video?' · 视频':''}</small></span>
         <span>${summary(job)}<small>${active(job)?esc(job.stage):q?'质检 '+esc(q.score)+' 分'+(q.passed?'':' · 待复核'):''}</small></span>
         <small>${esc(job.created)}</small>
       </button>
       <button class="link cr-star" aria-pressed="${job.favorite}" aria-label="${job.favorite?'取消收藏':'收藏'}" title="${job.favorite?'取消收藏':'收藏'}">${job.favorite?'★':'☆'}</button>
     </div>`
   }).join('')
   list.querySelectorAll('.cr-item').forEach((item,i)=>{
     const job=jobs[i],open=item.querySelector('.cr-open'),star=item.querySelector('.cr-star')
     open.onclick=()=>openJob(job)
     star.onclick=()=>go(star,async()=>{
       await op(job,'favorite',{favorite:!job.favorite})
       if(view.contains(item))showLibrary()
       else if(item.isConnected&&!draft.hidden)recent()
     })
   })
 }
 async function recent(){
   const list=$('crRecent'),ticket=page
   if(!list)return
   try{
     const data=await request('jobs')
     if(!list.isConnected||ticket!==page)return
     const rows=data.items.slice(0,3)
     renderRows(list,rows)
     if(!rows.length)list.innerHTML='<small>生成后，素材会自动保存在本机。</small>'
   }catch(e){if(list.isConnected&&ticket===page)list.textContent=e.message}
 }
 async function showLibrary(){
   const ticket=switchPage('library')
   view.innerHTML=`<form id="crLookup" class="flex wrap">
     <input class="fill" type="search" name="q" maxlength="80" aria-label="搜索素材" placeholder="搜索商品名或 SKU" value="${esc(search)}">
     <button>搜索</button><label><input name="saved" type="checkbox" ${saved?'checked':''}> 仅看收藏</label>
     <button type="button" class="link" id="crRefresh">刷新</button>
   </form>
   <div id="crItems" class="box" aria-live="polite">正在读取素材…</div>
   <div id="crPages" class="row wrap"></div>`
   const list=$('crItems'),lookup=$('crLookup'),pages=$('crPages')
   lookup.onsubmit=e=>{
     e.preventDefault()
     search=lookup.elements.q.value.trim()
     saved=lookup.elements.saved.checked
     offset=0
     showLibrary()
   }
   lookup.elements.saved.onchange=()=>lookup.requestSubmit()
   $('crRefresh').onclick=showLibrary
   try{
     const {items,total}=await request('jobs?'+new URLSearchParams({q:search,favorite:saved,offset}))
     if(!host.isConnected||ticket!==page)return
     if(!items.length&&offset>0){offset=Math.max(0,offset-20);return showLibrary()}
     renderRows(list,items)
     if(!total)list.textContent=search||saved?'没有匹配素材，试试其他筛选条件。':'完成第一次创作后，在这里查看任务和下载素材。'
     pages.innerHTML=`<small>共 ${esc(total)} 个任务</small><div class="flex">
       <button id="crPrev" ${offset?'':'disabled'}>上一页</button>
       <span>${Math.floor(offset/20)+1} / ${Math.max(1,Math.ceil(total/20))}</span>
       <button id="crNext" ${offset+items.length<total?'':'disabled'}>下一页</button></div>`
     $('crPrev').onclick=()=>{offset-=20;showLibrary()}
     $('crNext').onclick=()=>{offset+=20;showLibrary()}
   }catch(e){if(list.isConnected)list.textContent=e.message}
 }
 async function copyText(text){
   try{
     await navigator.clipboard.writeText(text)
     toast('已复制')
   }catch{
     modal('请手动复制','<textarea rows="6" readonly id="crClipboard" aria-label="复制文本"></textarea>')
     $('crClipboard').value=text
     $('crClipboard').select()
   }
 }
 function qualityBlock(q){
   if(!q)return ''
   return `<details class="cr-quality" ${q.passed?'':'open'}>
     <summary>质量评估　${esc(q.score)} 分 · ${q.passed?'通过':'待人工复核'}</summary>
     ${q.checks.map(c=>`<div class="log"><b class="${c.passed?'green':'danger'}">${c.passed?'通过':'复核'}　${esc(c.name)}</b>　${esc(c.note)}</div>`).join('')}
     <small>评分仅供初筛，发布前请核对商品、文案和画面是否相符。</small>
   </details>`
 }
 function creativeText(job){
   const {vision,points,copy,quality}=job.result||{}
   const target=$('crText')
   target.innerHTML=`${copy?`<div>
     <div class="row wrap"><h3>${esc(job.request.platform)}文案</h3><button class="link" id="crCopy">复制文案</button></div>
     <h2>${esc(copy.title)}</h2><p class="cr-pre">${esc(copy.body)}</p><b>${esc(copy.cta)}</b>
   </div>`:''}
   ${points?.length?`<div><h3>商品卖点</h3><ul>${points.map(p=>`<li>${esc(p)}</li>`).join('')}</ul></div>`:''}
   ${vision?`<div><div class="row wrap"><h3>图片理解</h3>
     <div class="flex">${(vision.colors||[]).map(c=>/^#[0-9a-f]{6}$/i.test(c)?`<span class="cr-swatch" style="background:${c}" title="${c}" aria-label="${c}"></span>`:esc(c)).join('')}</div>
     </div><p>${esc(vision.description)}</p>
     ${vision.features?.length?`<small>${vision.matches?'图中可见':'品名待核对'}　${vision.features.map(esc).join('、')}</small>`:''}</div>`:''}
   ${qualityBlock(quality)}
   ${!copy&&!vision?`<div><h2>${esc(job.request.name)}</h2>${metrics(job.product)}</div>`:''}`
   if(copy)$('crCopy').onclick=()=>copyText([copy.title,copy.body,copy.cta].join('\n\n'))
 }
 function traceBlock(job){
   const {version,prompts=[],trace=[],revisions=[]}=job.result||{},r=job.request,p=job.product
   const target=$('crTrace')
   function promptUsage(stage){
     const attempt=trace.find(t=>t.stage===stage&&!t.model.startsWith('本机'))
     if(!attempt)return '模板预览，未发送'
     return '模型调用 · '+attempt.model
   }
   const board=job.result?.storyboard
   target.innerHTML=`${board?`<div class="notice"><b>导演脚本 · ${esc(job.result.video_model)}</b><p>${esc(job.result.video_profile||"")}</p><p>口播参考 · ${esc(board.script)}</p><p>开场 · ${esc(board.opening)}</p><p>运镜 · ${esc(board.motion)}</p><p>收尾 · ${esc(board.closing)}</p></div>`:''}<details><summary>商品信息与经营依据</summary>
     <p>${esc(r.name)} · ${esc(r.sku)}　${esc(r.platform)}　${esc(r.style)}</p>
     <small>${esc(p.title)}　${esc(p.first)} 至 ${esc(p.last)}</small>${metrics(p)}
     ${r.facts?`<p>已确认事实　${esc(r.facts)}</p>`:''}
     ${r.direction?`<p>创意要求　${esc(r.direction)}</p>`:''}
     ${r.parent?`<small>由任务 ${esc(r.parent.slice(0,8))} 重新生成</small>`:''}
   </details>
   ${revisions.map(v=>`<details><summary>文案修订前 · 质量评估 ${esc(v.quality.score)} 分</summary>
     <p><b>${esc(v.copy.title)}</b></p><p class="cr-pre">${esc(v.copy.body)}</p><p>${esc(v.copy.cta)}</p>
     <small>修订依据　${v.quality.checks.filter(x=>!x.passed).map(x=>esc(x.note)).join(' ')}</small>
   </details>`).join('')}
   ${trace.length?`<details><summary>模型与执行记录 · ${trace.length} 步</summary>
     ${trace.map(t=>`<div class="log"><div class="row wrap"><b>${esc(t.stage)}</b><span>${esc(t.model)}　${esc(t.ms)} ms</span></div>
       <small>${Object.entries(t.usage||{}).map(([k,v])=>esc(k)+' '+esc(v)).join('　')}</small></div>`).join('')}
   </details>`:''}
   ${prompts.length?`<details><summary>Prompt 记录　${esc(version)}</summary>
     <small>这里保留各步骤的提示词。模板预览仅供复用，实际调用和耗时见执行记录。</small>
     ${prompts.map(pr=>`<div class="log"><div class="row wrap"><b>${esc(pr.stage)}</b><small>${esc(promptUsage(pr.stage))}</small><button class="link">复制提示词</button></div>
       ${pr.system?`<p class="cr-pre muted">${esc(pr.system)}</p>`:''}<p class="cr-pre">${esc(pr.prompt)}</p></div>`).join('')}
   </details>`:''}`
   target.querySelectorAll('button').forEach((b,i)=>b.onclick=()=>copyText([prompts[i].system,prompts[i].prompt].filter(Boolean).join('\n\n')))
 }
 function previewAssets(job,selection){
   const keys=['poster','video','native','source'].filter(k=>job.assets?.[k])
   if(!keys.length)return
   if(!keys.includes(selection))selection=keys[0]
   $('crMedia').innerHTML=`<div class="flex wrap cr-tabs">
     ${keys.map(k=>`<button class="thin" aria-pressed="${k===selection}">${mediaNames[k]}</button>`).join('')}
   </div><div class="cr-player">
     ${['video','native'].includes(selection)?`<video controls playsinline preload="metadata" src="${asset(job,selection)}"></video>`:`<button aria-label="放大${mediaNames[selection]}"><img src="${asset(job,selection)}" alt="${mediaNames[selection]}"></button>`}
   </div><div class="flex wrap cr-links">${[...keys,'copy','report'].map(k=>download(job,k)).join('')}</div>`
   $('crMedia').querySelectorAll('.cr-tabs button').forEach((b,i)=>b.onclick=()=>previewAssets(job,keys[i]))
   const enlarge=$('crMedia').querySelector('.cr-player button')
   if(enlarge)enlarge.onclick=()=>modal(mediaNames[selection],`<img class="cr-enlarge" src="${asset(job,selection)}" alt="${mediaNames[selection]}">`,true)
 }

 function openJob(job){
   const ticket=switchPage('job')
   const live=()=>host.isConnected&&ticket===page
   view.innerHTML=`<div class="box cr-detail">
     <div class="row wrap"><div><h2>${esc(job.request.name)}</h2>
       <small>${esc(job.created)}　${esc(job.request.sku)} · ${esc(job.request.style)} · ${modes[job.request.mode]}　任务 ${esc(job.id.slice(0,8))}</small></div>
       <div class="flex wrap" id="crActions"></div></div>
     <div id="crStage" aria-live="polite"></div><div id="crWarnings"></div>
     <div class="cr-split"><div id="crMedia"></div><div id="crText"></div></div>
     <div id="crTrace"></div>
   </div>`
   const stage=$('crStage'),actions=$('crActions')
   let seq=0,lastMedia='',lastText=''
   function render(current){
     const r=current.result||{},pending=active(current)
     const media=JSON.stringify(current.assets),text=JSON.stringify([r.copy,r.vision,r.points,r.quality])
     if(media!==lastMedia){previewAssets(current);lastMedia=media}
     if(text!==lastText){creativeText(current);lastText=text}
     $('crWarnings').innerHTML=(r.warnings||[]).map(w=>`<p class="notice warn">${esc(w)}</p>`).join('')
     stage.innerHTML=`<div class="flex wrap">${summary(current)}
       ${current.status==='done'?(r.quality?.passed?'':'<b class="danger">待人工复核</b>'):current.stage!==labels[current.status]?'<b>'+esc(current.stage)+'</b>':''}
       ${pending?`<progress max="100" value="${Number(current.progress)}"></progress>${esc(current.progress)}%<small>可离开此页，稍后从素材库查看。</small>`:''}</div>
       ${current.error?`<p class="error">${esc(current.error)}</p>`:''}`
     if(pending){
       if(!$('crCancel')){
         actions.innerHTML='<button class="danger" id="crCancel">取消任务</button>'
         $('crCancel').onclick=()=>confirmAction('取消任务',['offline35','local'].includes(job.request.mode)?'将停止本次制作，可稍后重试。':'将停止本机处理。已经提交的云端请求可能继续执行并计费。','确认取消',async()=>{
           const next=await op(job,'cancel')
           if(live())update(next)
         })
       }
       $('crCancel').disabled=current.status==='cancelling'
       return
     }
     actions.innerHTML=`<button id="crFavorite" aria-pressed="${current.favorite}">${favoriteText(current)}</button>
       <button id="crRetry">${current.status==='done'?'重新生成':'重试'}</button>
       <button class="link danger" id="crDelete">删除</button>`
     if(current.request.baseline34)$('crRetry').hidden=true
     if(current.status==='done')lab34(actions,current,request,openJob,confirmAction,noticeFor(current.request.mode))
     const fav=$('crFavorite')
     fav.onclick=()=>go(fav,async()=>{
       const next=await op(current,'favorite',{favorite:!current.favorite})
       if(live())render(next)
     })
     $('crRetry').onclick=()=>confirmAction('重新生成','将沿用原图、原有经营数据和创意要求，新建任务。'+(noticeFor(current.request.mode)),'确认生成',async()=>{
       const next=await op(current,'retry')
       if(live())openJob(next)
     })
     $('crDelete').onclick=()=>confirmAction('删除任务','将永久删除本次任务及其原图、文案、海报和视频，无法撤销。','确认删除',async()=>{
       const video=view.querySelector('video')
       if(video){video.pause();video.removeAttribute('src');video.load()}
       await op(current,'delete')
       if(live())showLibrary()
     })
     traceBlock(current)
   }
   function update(current){
     const id=++seq
     render(current)
     if(!active(current))return
     async function poll(){
       if(id!==seq||!live())return
       try{
         const next=await request(path(current.id))
         if(id===seq&&live())update(next)
       }catch(e){
         if(id!==seq||!live())return
         stage.innerHTML=`<div class="row wrap"><span class="error">读取进度失败。${esc(e.message)}</span><button>重新读取</button></div>`
         stage.querySelector('button').onclick=poll
       }
     }
     setTimeout(poll,current.request.mode==='local'?650:1600)
   }
   update(job)
 }
 edit.onclick=()=>{switchPage('edit');recent()}
 library.onclick=()=>{offset=0;showLibrary()}
 try{
   const [config,meta]=await Promise.all([request('config'),api('bi')])
   if(!host.isConnected)return
   setupDraft(config,meta.batches)
   if(!draft.hidden)recent()
 }catch(e){
   if(!host.isConnected)return
   draft.innerHTML=`<div class="box row wrap"><span class="error">${esc(e.message)}</span><button>重新加载</button></div>`
   draft.querySelector('button').onclick=creativeHome
 }
}
