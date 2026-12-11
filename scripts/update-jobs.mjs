import fs from 'node:fs';
import vm from 'node:vm';
await import('../taxonomy.js');
const {classify}=globalThis.RWW;
const old={window:{}};vm.runInNewContext(fs.readFileSync('jobs.js','utf8'),old);
const now=Date.now(),cutoff=now-30*86400000;
const valid=x=>x&&x.title&&x.company&&x.date&&Date.parse(x.date)>=cutoff&&Date.parse(x.date)<=now+86400000&&/^https:\/\//i.test(x.url)&&(!x.expiryDate||Date.parse(x.expiryDate)>now);
const enriched=(j,description)=>({...j,...classify(j,description)});
const merged=new Map((old.window.JOBS||[]).filter(valid).map(x=>[x.source+':'+x.id,x.skills?x:enriched(x)]));
async function json(url){let response=await fetch(url,{headers:{'User-Agent':'RemoteWorldwideDirectory/2.0 (public job discovery; source credited)','Accept':'application/json'},signal:AbortSignal.timeout(45000)});if(!response.ok)throw Error('HTTP '+response.status);return response.json();}
const clean=s=>String(s||'').replace(/\s+/g,' ').trim();
const html=s=>clean(String(s||'').replace(/<[^>]*>/g,' ').replace(/&nbsp;/g,' '));
const ok=[],failed=[];
const put=x=>{if(valid(x)){merged.set(x.source+':'+x.id,x);return 1}return 0;};
try{let count=0;for(const x of await json('https://remoteok.com/api'))if(x.id&&x.position)count+=put(enriched({id:String(x.id),title:clean(x.position),company:clean(x.company),date:x.date,tags:x.tags||[],location:clean(x.location)||'No especificado',url:x.url,source:'Remote OK',salaryMin:x.salary_min||null,salaryMax:x.salary_max||null},html(x.description)));ok.push('Remote OK ('+count+')');}catch(e){failed.push('Remote OK: '+e.message);}
try{let count=0,cursor=null,pages=0;do{let p=new URLSearchParams({count:'100'});if(cursor)p.set('cursor',cursor);let r=await json('https://jobicy.com/api/jobs?'+p);if(r.success===false)throw Error(r.error);for(const x of r.jobs||[])count+=put(enriched({id:String(x.id),title:clean(x.jobTitle),company:clean(x.companyName),date:x.pubDate,tags:x.jobIndustry||[],location:clean(x.jobGeo)||'No especificado',url:x.url,source:'Jobicy',level:x.jobLevel,type:x.jobType,expiryDate:x.expiryDate,salaryMin:x.salaryMin,salaryMax:x.salaryMax,salaryCurrency:x.salaryCurrency,salaryPeriod:x.salaryPeriod},html(x.jobDescription)));cursor=r.nextCursor;pages++;if(cursor)await new Promise(r=>setTimeout(r,1100));}while(cursor&&pages<50);ok.push('Jobicy ('+count+', '+pages+' páginas'+(cursor?', límite de consulta':'')+')');}catch(e){failed.push('Jobicy: '+e.message);}
if(!ok.length)console.error('Sin fuentes nuevas; conservar registros recientes.');
let seen=new Set();const jobs=[...merged.values()].sort((a,b)=>Date.parse(b.date)-Date.parse(a.date)).filter(x=>{let k=(x.company+'|'+x.title+'|'+x.location).toLowerCase();if(seen.has(k))return false;seen.add(k);return true;});
const meta={updated:new Date().toISOString().slice(0,10),count:jobs.length,source:ok.join(', '),status:'Consulta automática: '+ok.join(', ')+(failed.length?'; fallos: '+failed.join(', '):'')+'; confirmar vigencia en origen'};
fs.writeFileSync('jobs.js','window.JOBS_META='+JSON.stringify(meta)+';\nwindow.JOBS='+JSON.stringify(jobs)+';\n');console.log(meta);
