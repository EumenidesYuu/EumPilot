import {createApp,ref,computed} from 'vue'
import './console.css'
import {cockpit} from './dashboard'
type Session={name:string;role:string;active:boolean}
type RecordRow={id:string;title:string;owner:string;created:string;status:string;risk?:string;reviewer?:string;note?:string;changed?:string}
type Amounts={n:number;net:number;margin:number;refund:number}
type Finding={risk:string;delta:number|null;withoutRefund:number;model:boolean;drivers:{label:string;impact:number}[];check:string}
type Board={files:{filename:string;shop:string;created:string;message:string;job?:string;status?:string}[];records:{id:string;shop:string;measure:string;first:string;last:string;goal:number;result?:{delta:number;met:boolean;orders:number}}[]}
type Joint={summary:string;model:boolean;operations:{platform:string;refund:number;channels:number};
 finance:{skus:number;losses:number;worst:{sku:string;margin:number}[]};inventory?:{days:number;count:number;unmatched:number};
 purchase?:{count:number;held:number;spent:number;budget:number|null;lines:{sku:string;cover:number;gap:number;hold:string;vendor?:string;choices:number;qty:number;price:number;fee:number;amount:number;lead:number;late:boolean}[]}}
type LocalRun={trace?:string[];status:string;model:string;priority?:string;calls:number;tokens:number;elapsed:number;steps:{role?:string;label:string;flag:boolean;description:string;value:number}[]}
type Report=RecordRow&{trackable?:boolean;payload:{source:string;days:number;deepseek?:LocalRun;localInvestigation?:LocalRun;joint?:Joint;decision?:Finding;first:string;last:string;total:Amounts;platform:string;day:string;metric:string;missing:string[];partial:boolean;deep?:{challenge:{note:string;n:number;level:string};calls:number;fallback:boolean};stock?:{count:number};series:{day:string;values?:Amounts}[]}}
type Queue={deepseek:boolean;sources:[string,string][];items:RecordRow[]}
const token=new URLSearchParams(location.hash.slice(1)).get('setup')||''
history.replaceState(null,'','/')
async function request<T>(path:string,body?:object):Promise<T>{
 const headers:Record<string,string>={'X-Office':'1','Content-Type':'application/json'}
 if(path==='workspace/start')headers['X-Setup']=token
 const r=await fetch('/api/'+path,{method:body?'POST':'GET',headers,body:JSON.stringify(body)})
 const data=await r.json()
 if(!r.ok){
   if(r.status===401 && path!=='workspace/login')location.reload()
   throw Error(typeof data.detail==='string'?data.detail:'请核对输入内容')
 }
 return data
}
createApp({
 setup(){
 const user=ref<Session>(),name=ref(''),pwd=ref(''),again=ref(''),error=ref(''),busy=ref(false)
 const items=ref<RecordRow[]>([]),detail=ref<Report>(),note=ref(''),filter=ref('全部')
 const sources=ref<[string,string][]>([]),source=ref('demo'),focus=ref('auto'),days=ref(14),smart=ref(false)
 type Person={name:string;role:string;department:string;stores:string[]}
 type Team={people:Person[];stores:[string,string][];counts:Record<string,number>;online:boolean}
 const team=ref<Team>(),person=ref<Person>(),saved=ref(false)
 async function manage(){
  team.value=await request<Team>('company/team')
  person.value=team.value.people.find(x=>x.name===person.value?.name)||team.value.people[0]
  saved.value=false
 }
 async function save(){
  if(!person.value)return
  const {name,department,stores}=person.value
  await request('company/team',{name,department,stores})
  await manage();await loadCases();saved.value=true
 }
 const board=ref<Board>(),measure=ref(''),goal=ref(0),panel=ref<HTMLDetailsElement>()
 async function reviewBoard(){board.value=await request<Board>('company/track')}
 async function track(){
  const key=detail.value!.id
  await request('company/track/'+key,{measure:measure.value,goal:Math.round(goal.value*100)})
  await pick(key);await reviewBoard();await loadCases()
  if(panel.value){panel.value.open=true;panel.value.scrollIntoView({block:'start'})}
 }
 type Case={version:number;id:string;shop:string;state:string;risk:string;owner?:string;due:string;late:boolean;people?:string[];
   details:{batch:string;start:string;end:string;check:string;goal:number;lines?:{sku:string;n:number;margin:number;refund:number}[];
   events:{actor:string;op:string;note:string;at:string}[]}}
 const cases=ref<Case[]>([]),current=ref<Case>(),comment=ref(''),assignee=ref(''),goalYuan=ref(0)
 const openCases=computed(()=>cases.value.filter(t=>!['已取消','已跟踪'].includes(t.state)))
 const late=computed(()=>openCases.value.filter(t=>t.late).length)
 const batchLabel=computed(()=>current.value?.details.batch)
 const memory=ref<Board['records']>([])
 async function choose(t?:Case){
   current.value=t;comment.value='';memory.value=[]
   assignee.value=t?.people?.includes(t.owner||'')?t.owner!:(t?.people?.[0]||'')
   goalYuan.value=(t?.details.goal||0)/100
   if(t&&user.value?.role==='管理员')memory.value=(await request<Board>('company/cases/'+t.id+'/memory')).records
 }
 async function loadCases(){
   cases.value=(await request<{items:Case[]}>('company/cases')).items
   await choose(cases.value.find(t=>t.id===current.value?.id)||cases.value[0])
 }
 async function act(op:string){
   const t=current.value!
   await request('company/cases/'+t.id,{op,version:t.version,owner:assignee.value,note:comment.value,goal:Math.round(goalYuan.value*100)})
   await loadCases()
   if(detail.value?.id===t.id)await pick(t.id)
   if(board.value)await reviewBoard()
 }
 const statuses=['全部','待复核','通过','退回']
 const visible=computed(()=>items.value.filter(x=>filter.value==='全部'||x.status===filter.value))
 const report=computed(()=>detail.value?.payload.total?detail.value.payload:undefined)
 const joint=computed(()=>report.value?.joint)
 const linked=computed(()=>source.value==='demo'||source.value.startsWith('s5_'))
 const budget=ref<number|string>('')
 const max=computed(()=>Math.max(1,...(report.value?.series||[]).map(x=>Math.abs(x.values?.margin||0))))
 const money=(v:number)=>'¥'+(v/100).toLocaleString('zh-CN',{minimumFractionDigits:2,maximumFractionDigits:2})
 const votes=computed(()=>user.value?.role!=='运营'&&detail.value?.status==='待复核'&&detail.value?.owner!==user.value?.name)
 async function openPanel(task:()=>Promise<void>){
  try{await task()}catch(e){error.value=(e as Error).message}
 }
 async function go(task:()=>Promise<void>){
  if(busy.value)return
  busy.value=true;error.value=''
  try{await task()}catch(e){error.value=(e as Error).message}finally{busy.value=false}
 }
 async function pick(id:string){
  note.value='';measure.value='';goal.value=0
  detail.value=undefined
  detail.value=await request<Report>('company/reviews/'+id)
 }
 async function refresh(id?:string){
  const q=await request<Queue>('company/reviews')
  dsReady.value=q.deepseek;if(ds.value===undefined)ds.value=q.deepseek
  items.value=q.items;sources.value=q.sources
  const chosen=visible.value.find(x=>x.id===id)||visible.value[0]
  if(chosen)await pick(chosen.id);else detail.value=undefined
 }
 async function reloadAll(){await refresh(detail.value?.id);await loadCases()}
 const ds=ref<boolean>(),dsReady=ref(false),connection=ref<{connected:boolean;model:boolean;shops:{shop:string;last:string;count:number}[]}>()
 const depot=ref(''),cutoff=ref(''),sample=ref<{lines:number;shops:number;groups:number;mismatch:number}>()
 const preview=ref<{lines:number;days:number;first:string;last:string;digest:string;margin:number}>()
 const mission=ref(''),syncs=ref<{shop:string;enabled:boolean;receipt?:{at:string;message:string}}[]>([])
 async function schedule(shop:string,enabled:boolean){
  await request('company/sync30',{shop,enabled})
  syncs.value=await request('company/sync30')
 }
 async function discover(){
  syncs.value=await request('company/sync30')
  connection.value=await request('company/source27')
  depot.value=connection.value!.shops[0]?.shop||''
  selectShop()
 }
 function selectShop(){
  cutoff.value=connection.value?.shops.find(x=>x.shop===depot.value)?.last||''
  preview.value=undefined
 }
 async function checkDemo(){sample.value=await request('company/source27/demo',{})}
 async function fetchShop(confirm=false){
  const input={shop:depot.value,last:cutoff.value}
  if(!confirm){preview.value=await request('company/source27',input);return}
  const receipt=await request<{id:string}>('company/source27',{...input,confirm:preview.value!.digest})
  preview.value=undefined;filter.value='全部'
  await refresh(receipt.id);await pick(receipt.id)
 }
 async function verifyLedger(baseline:string,id:string,file?:File){
  if(file&&file.size>100000)throw Error('账单不能超过 100 KB')
  await request('company/proof27/'+baseline+'/'+id,file?{csv:await file.text()}:{})
  await dash.load()
 }
 const dash=cockpit(period=>request('company/dashboard?period='+encodeURIComponent(period)))
 async function switchView(id?:string){
  if(dash.visible){
   dash.visible=false
   if(id){filter.value='全部';await pick(id)}
  }else if(user.value?.role==='管理员'){
   dash.visible=true;await dash.load()
  }
  window.scrollTo(0,0)
 }
 async function init(){
  user.value=await request<Session>('workspace/session')
  if(user.value.name){await refresh();await loadCases();if(user.value.role==='管理员')await switchView()}
 }
 async function login(){
  const active=user.value?.active
  if(!active&&pwd.value!==again.value)throw Error('两次密码不一致')
  if(!active&&!token)throw Error('请通过本机启动程序或管理员初始化链接创建首个账号。')
  await request('workspace/'+(active?'login':'start'),{name:name.value,password:pwd.value})
  pwd.value=again.value=''
  await init()
 }
 async function submit(){
  const r=await request<{id:string}>('company/reviews',{source:source.value,days:days.value,focus:focus.value,goal:user.value?.role==="管理员"&&ds.value?mission.value.trim():"",smart:false,deepseek:user.value?.role==='管理员'?ds.value:undefined,budget:linked.value&&budget.value!==''?Math.round(Number(budget.value)*100):null})
  filter.value='全部'
  await refresh(r.id)
 }
 async function decide(decision:string){
  if(!note.value.trim())throw Error('请填写复核意见')
  const id=detail.value!.id
  await request('company/reviews/'+id,{note:note.value,decision})
  filter.value='全部';await refresh(id);await loadCases()
 }
 async function logout(){await request('workspace/logout',{});location.reload()}
 function change(s:string){filter.value=s;go(()=>refresh())}
 go(init)
 setInterval(()=>{
  if(!dash.visible&&detail.value&&['分析中','排队中'].includes(detail.value.status))go(()=>refresh(detail.value?.id))
 },1500)
 return {mission,syncs,schedule,connection,ds,dsReady,depot,cutoff,preview,sample,discover,selectShop,fetchShop,checkDemo,verifyLedger,dash,switchView,joint,linked,budget,openPanel,reloadAll,cases,current,comment,assignee,goalYuan,openCases,late,memory,batchLabel,choose,act,loadCases,board,measure,goal,panel,reviewBoard,track,team,person,manage,save,saved,user,name,pwd,again,busy,error,items,sources,source,focus,days,smart,filter,statuses,visible,report,detail,money,max,go,login,submit,decide,note,votes,logout,refresh,pick,change}
 }
}).mount('#app')
