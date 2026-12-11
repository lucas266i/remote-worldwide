import fs from 'node:fs';
import vm from 'node:vm';
const old={window:{}};vm.runInNewContext(fs.readFileSync('jobs.js','utf8'),old);
const now=Date.now(),cutoff=now-30*86400000;
const valid=x=>x&&x.title&&x.company&&x.date&&Date.parse(x.date)>=cutoff&&Date.parse(x.date)<=now+86400000&&/^https:\/\//i.test(x.url);
const merged=new Map((old.window.JOBS||[]).filter(valid).map(x=>[x.source+':'+x.id,x]));
async function json(url){let response=await fetch(url,{headers:{'User-Agent':'RemoteWorldwideDirectory/1.0 (public job discovery; source credited)','Accept':'application/json'},signal:AbortSignal.timeout(30000)});if(!response.ok)throw Error('HTTP '+response.status);return response.json();}
const clean=s=>String(s||'').replace(/\s+/g,' ').trim();
const sources=[
 ['Remote OK','https://remoteok.com/api',r=>r.filter(x=>x.id&&x.position).map(x=>({id:String(x.id),title:clean(x.position),company:clean(x.company),date:x.date,tags:x.tags||[],location:clean(x.location)||'No especificado',url:x.url,source:'Remote OK',language:'No especificado'}))],
 ['Jobicy','https://jobicy.com/api/v2/remote-jobs?count=100',r=>(r.jobs||[]).map(x=>({id:String(x.id),title:clean(x.jobTitle),company:clean(x.companyName),date:x.pubDate,tags:x.jobIndustry||[],location:clean(x.jobGeo)||'No especificado',url:x.url,source:'Jobicy',language:'No especificado'}))]
];
let ok=[],failed=[];
for(const [name,url,adapt] of sources){try{let count=0;let results=adapt(await json(url));for(const x of results){if(valid(x)){merged.set(x.source+':'+x.id,x);count++;}}ok.push(name+' ('+count+')');console.log(name,count);}catch(e){failed.push(name);console.warn(name,e.message);}}
if(!ok.length){console.error('Ninguna fuente disponible: se conserva el archivo previo.');process.exit(1);}
let seen=new Set();let jobs=[...merged.values()].sort((a,b)=>Date.parse(b.date)-Date.parse(a.date)).filter(x=>{let k=(x.company+'|'+x.title+'|'+x.location).toLowerCase();if(seen.has(k))return false;seen.add(k);return true;});
const meta={updated:new Date().toISOString().slice(0,10),source:ok.join(', '),status:'Consulta automática'+(failed.length?'; no disponible: '+failed.join(', '):'')+'; confirmar vigencia en la fuente'};
fs.writeFileSync('jobs.js','window.JOBS_META='+JSON.stringify(meta)+';\nwindow.JOBS='+JSON.stringify(jobs)+';\n');
