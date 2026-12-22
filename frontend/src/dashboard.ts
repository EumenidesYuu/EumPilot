import {ref,reactive,computed} from 'vue'
import './dashboard.css'
type Amounts={net:number;margin:number;refund:number;n:number;delta:number|null}
type Store=Amounts&{shop:string;id:string;changed:string;risk:string;daily:number[]}
type Outcome={proof?:{source?:string;ok:boolean;net:number;gross:number;unitChange?:number;normalized?:number;extraChange:number;at:string;issues:string[];count:number;digest:string};shop:string;goal:number;met:boolean;delta:number;id:string;baseline:string;measure:string}
type Snapshot={periods:string[];period:string;updated:string;age:number;pending:number;overdue:number;
 totals:Amounts;stores:Store[];series:{day:string;margin:number}[];outcomes:Outcome[];
 duplicates:number;omitted:{shop:string;id:string;reason:string}[]}

export function cockpit(fetchSnapshot:(period:string)=>Promise<Snapshot>){
 const visible=ref(false),loading=ref(false),snapshot=ref<Snapshot>(),warning=ref('')
 const period=ref(''),sort=ref<'margin'|'refund'|'net'>('margin'),riskOnly=ref(false)
 const focus=ref(-1),activeShop=ref(''),live=ref(true)
 const stores=computed(()=>snapshot.value?.stores||[])
 const risks=computed(()=>stores.value.filter(s=>s.risk!=='常规'))
 const ranking=computed(()=>[...(riskOnly.value?risks.value:stores.value)].sort((a,b)=>b[sort.value]-a[sort.value]))
 const trend=computed(()=>snapshot.value?.series||[])
 const scale=computed(()=>Math.max(1,...trend.value.map(x=>Math.abs(x.margin))))
 const heat=computed(()=>stores.value.reduce((m,s)=>Math.max(m,...s.daily.map(Math.abs)),1))
 const day=computed(()=>trend.value[focus.value])
 const active=computed(()=>stores.value.find(x=>x.id===activeShop.value))
 const outcomes=computed(()=>snapshot.value?.outcomes||[])
 const achieved=computed(()=>outcomes.value.filter(x=>x.met).length)
 const effect=computed(()=>outcomes.value.reduce((s,x)=>s+x.delta,0))
 function color(v:number){
  if(v===0)return '#e9efee'
  const alpha=.23+.77*Math.sqrt(Math.abs(v)/heat.value)
  return 'rgba('+(v<0?'190,65,35,':'5,121,94,')+alpha+')'
 }
 function inspect(i:number,id=''){focus.value=i;activeShop.value=id}
 async function load(){
  if(loading.value)return
  loading.value=true
  try{
   const next=await fetchSnapshot(period.value)
   if(snapshot.value?.period!==next.period){inspect(-1);riskOnly.value=false}
   snapshot.value=next;warning.value=''
  }catch(e){warning.value='更新失败，当前数据可能已过期。'+(e as Error).message}
  finally{loading.value=false}
 }
 setInterval(()=>{if(visible.value&&live.value&&!document.hidden)void load()},30000)
 return reactive({visible,loading,snapshot,period,sort,riskOnly,focus,activeShop,live,stores,risks,ranking,
  trend,scale,day,active,outcomes,achieved,effect,color,inspect,load,warning})
}
