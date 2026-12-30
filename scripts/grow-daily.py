"""Daily, append-only employer discovery from public CC0 Stapply source files."""
import concurrent.futures, datetime as dt, html, json, math, pathlib, re, unicodedata
import urllib.parse, urllib.request
from html.parser import HTMLParser

P = pathlib.Path(".")
DAILY_LIMIT = 100
SOURCE_LIMIT = 6
JOB_LIMIT_PER_SOURCE = 180
INDEX = "https://data.stapply.ai/sources"
STORAGE = "https://storage.stapply.ai/jobs/v1/"
FALLBACK = ["greenhouse","ashby","lever","getonbrd","pandape","workable","bamboohr","smartrecruiters","gupy","teamtailor","recruitee","workday","zoho_recruit","wellfound","weworkremotely","bizneo","oracle","successfactors","manatal","phenom","icims","jazzhr","paycom","factorial","manfred"]
PRIORITY = ["pandape","getonbrd","bizneo","factorial","manfred","greenhouse","smartrecruiters","workable","oracle","manatal"]
LANG = {"en":"Inglés","es":"Español","pt":"Portugués","fr":"Francés","de":"Alemán","it":"Italiano"}
TAG = {"en":"English","es":"Spanish","pt":"Portuguese","fr":"French","de":"German","it":"Italian"}
TODAY = dt.date.today().isoformat()
CUTOFF = (dt.date.today()-dt.timedelta(days=30)).isoformat()

countries={"AR":"Argentina","BO":"Bolivia","CL":"Chile","CO":"Colombia","CR":"Costa Rica","CU":"Cuba","DO":"República Dominicana","EC":"Ecuador","SV":"El Salvador","GT":"Guatemala","HN":"Honduras","MX":"México","NI":"Nicaragua","PA":"Panamá","PY":"Paraguay","PE":"Perú","PR":"Puerto Rico","UY":"Uruguay","VE":"Venezuela","BR":"Brasil"}
geo=r"latam|latin america|latinoam[eé]rica|am[eé]rica latina|sudam[eé]rica|south america|central america|centroam[eé]rica|colombia|bogot[aá]|medell[ií]n|m[eé]xico|mexico|argentina|buenos aires|(?:^|[ ,;/])chile(?:$|[ ,;/])|per[uú]|ecuador|uruguay|paraguay|bolivia|venezuela|costa rica|panam[aá]|guatemala|honduras|nicaragua|el salvador|rep[uú]blica dominicana|dominican republic|puerto rico|cuba|brasil|brazil"
# Strong Spanish role-title markers; single ambiguous words such as "analista" do not suffice.
spanish=r"\b(contador[a]?|contable|contabilidad|auxiliar contable|asistente|administrativ[oa]s?|asesor[a]?|ejecutiv[oa]s?|desarrollador[a]?|ingenier[oa]|ingenier[ií]a|atenci[oó]n al cliente|servicio al cliente|gesti[oó]n|coordinador[a]?|gerente|jefe de|ventas|cobranza|facturaci[oó]n|n[oó]mina|tesorer[ií]a|impuestos|digitador[a]?|entrada de datos|grabador[a]?|investigaci[oó]n|practicante|pasant[ií]a|trabajo remoto|teletrabajo|docente|profesor[a]?|soporte t[eé]cnico|diseñador[a]?|programador[a]?|especialista en|analista de|consultor[a]? de|t[eé]cnico de|supervisor[a]? de|representante de|agente de|operador[a]? de|encargad[oa] de|responsable de|director[a]? de|desarrollador[a]? de|arquitect[oa] de|reclutador[a]?|recursos humanos|comercial de|asistente de|enfermer[oa]|m[eé]dico|abogad[oa]|psic[oó]log[oa])\b"
# Prefer explicit Spanish metadata; title-based evidence is labelled as such.
global_geo=r"(?:\bworldwide\b|\banywhere in the world\b|\bremote anywhere in the world\b|\bglobal remote\b|\bremote global\b|\bdesde cualquier pa[ií]s\b|\bcualquier parte del mundo\b|^\s*anywhere\s*$)"
spanish_req=r"(?:\b(?:fluent|fluency|proficiency|proficient|native|advanced|bilingual|professional working proficiency) (?:in )?(?:english and )?spanish\b|\bspanish (?:fluency|proficiency|speaker|speaking|language skills|required|mandatory|is required|is a plus|preferred)\b|\b(?:english and spanish|spanish and english) (?:required|fluency|bilingual|proficient)\b|\b(?:dominio|fluidez|nivel avanzado|conocimiento|manejo) (?:del |de )?espa[nñ]ol\b|\bespa[nñ]ol (?:nativo|fluido|avanzado|requerido|obligatorio)\b)"

def norm(s):
    return re.sub(r"[^a-z0-9]+","",unicodedata.normalize("NFKD",str(s or "")).encode("ascii","ignore").decode().lower())

def readjs(path, prefix):
    return json.loads((P/path).read_text(encoding="utf-8").split(prefix,1)[1].split(";\n",1)[0].rstrip(";"))

def safe_json(v):
    if isinstance(v,float) and not math.isfinite(v):return None
    if isinstance(v,dict):return {k:safe_json(x) for k,x in v.items()}
    if isinstance(v,list):return [safe_json(x) for x in v]
    return v

def writejs(path, pairs):
    tmp=(P/path).with_suffix(".tmp")
    tmp.write_text("".join(prefix+json.dumps(safe_json(value),ensure_ascii=False,separators=(",",":"),allow_nan=False)+";\n" for prefix,value in pairs),encoding="utf-8")
    tmp.replace(P/path)

def valid_name(name):
    k=norm(name)
    return bool(k and len(name)<=180 and k not in {"unknown","none","na","confidential","nan","null","empresa","confidencial","importanteempresadelsector","anonymous","undisclosed"})

def valid_link(url):
    try:
        u=urllib.parse.urlsplit(str(url or ""))
        return u.scheme=="https" and bool(u.netloc) and not u.username and not u.password
    except ValueError:
        return False

class Sources(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids=set();self.parquet=set()
    def handle_starttag(self,tag,attrs):
        if tag!="a": return
        href=html.unescape(dict(attrs).get("href") or "")
        u=urllib.parse.urlsplit(urllib.parse.urljoin(INDEX,href))
        m=re.fullmatch(r"/jobs/v1/([a-z0-9_]+)/jobs\.parquet",u.path)
        if u.scheme=="https" and u.netloc=="storage.stapply.ai" and m:
            self.ids.add(m.group(1));self.parquet.add(m.group(1))
        m=re.fullmatch(r"/sources/([a-z0-9_]+)/?",u.path)
        if u.scheme=="https" and u.netloc=="data.stapply.ai" and m:
            self.ids.add(m.group(1))

def discover():
    req=urllib.request.Request(INDEX,headers={"User-Agent":"RemoteWorldwideDirectory/3.0 (public CC0 source index)"})
    with urllib.request.urlopen(req,timeout=35) as res:
        parser=Sources();parser.feed(res.read(3_000_000).decode("utf-8","replace"))
    if not parser.ids: raise RuntimeError("No se encontraron fuentes en el índice")
    return parser.ids

def pick_sources(available, registry, limit=SOURCE_LIMIT):
    # Guarantee a rotating priority source (LATAM and Spanish-language recruiting), then oldest/untried sources.
    rank=lambda name:(registry.get(name,{}).get("lastAttempt",""),name)
    priority=sorted(set(PRIORITY)&available,key=lambda n:(registry.get(n,{}).get("lastAttempt",""),PRIORITY.index(n)))
    picked=priority[:1]
    picked+=sorted(available-set(picked),key=rank)[:max(0,limit-len(picked))]
    return picked

def is_latam(j):
    loc=str(j.get("location") or "").lower()
    code=str(j.get("country_iso") or "").upper()
    if re.search(r"\b(except|excluding|not available in)\s+(?:latam|latin america)\b",loc):return False
    if re.search(r"\bnew mexico\b",loc) and code not in countries and not re.search(r"latam|latin america|worldwide|anywhere in the world",loc):return False
    return bool(code in countries or re.search(geo,loc) or re.search(global_geo,loc))

def region(j):
    loc=str(j.get("location") or "").lower()
    code=str(j.get("country_iso") or "").upper()
    if re.search(global_geo,loc):return "Worldwide"
    if re.search(r"latam|latin america|latinoam[eé]rica|am[eé]rica latina|south america|central america",loc):return "Latinoamérica"
    if code in countries:return countries[code]
    if is_latam(j):
        for country in countries.values():
            if country.lower() in loc:return country
        return "Latinoamérica"
    if code=="US" or re.search(r"\busa\b|united states",loc):return "Estados Unidos"
    if re.search(r"europe|europa",loc):return "Europa"
    if re.search(r"apac|asia pacific",loc):return "Asia Pacific"
    return "Otra región / consultar"

def query_source(name):
    import duckdb
    if not re.fullmatch(r"[a-z0-9_]+",name):raise ValueError("Nombre de fuente inválido")
    c=duckdb.connect()
    try:
        c.execute("LOAD httpfs");c.execute("SET http_timeout=30");c.execute("SET threads=2")
        url=STORAGE+name+"/jobs.parquet"
        cols={r[0] for r in c.execute("DESCRIBE SELECT * FROM read_parquet(?)",[url]).fetchall()}
        if not {"company","title","url","is_remote","location","posted_at"}.issubset(cols):raise ValueError("Faltan campos de verificación")
        fields=["global_id","title","company","location","country_iso","url","company_website","posted_at","language","employment_type","experience","education_requirements","skill_requirements","job_category","salary_min","salary_max","salary_currency","salary_period"]
        select=", ".join("cast("+x+" as varchar) AS "+x if x in cols else "NULL AS "+x for x in fields)
        def q(x):return "'"+x.replace("'","''")+"'"
        expr=lambda x:"lower(coalesce(cast("+x+" as varchar),''))" if x in cols else "''"
        loc=expr("location"); lang=expr("language")
        country="upper(coalesce(cast(country_iso as varchar),''))" if "country_iso" in cols else "''"
        latin="("+country+" IN ("+",".join(q(x) for x in countries)+") OR regexp_matches("+loc+","+q(geo)+") OR regexp_matches("+loc+","+q(global_geo)+"))"
        required="regexp_matches("+expr("description")+","+q(spanish_req)+")"
        langmatch="CASE WHEN "+lang+" IN ('es','spa','spanish','español') THEN 3 WHEN "+required+" THEN 2 WHEN "+lang+" IN ('','und','unknown') AND regexp_matches(lower(title),"+q(spanish)+") THEN 1 ELSE 0 END"
        validity="is_remote=true AND company IS NOT NULL AND title IS NOT NULL AND length(company)>1 AND url IS NOT NULL"
        if "is_stale" in cols:validity+=" AND coalesce(is_stale,false)=false"
        if "workplace_type" in cols:validity+=" AND NOT regexp_matches(lower(coalesce(cast(workplace_type as varchar),'')),'hybrid|híbrido|hibrido')"
        sql=("WITH rem AS (SELECT "+select+", CASE WHEN "+latin+" THEN "+langmatch+" ELSE 0 END AS spanish_score FROM read_parquet(?) WHERE "+validity+") "
             "SELECT * FROM rem QUALIFY row_number() OVER (PARTITION BY company ORDER BY spanish_score DESC, try_cast(posted_at AS TIMESTAMP) DESC NULLS LAST, url)<=3")
        return [dict(zip(fields+["spanish_score"],r)) for r in c.execute(sql,[url]).fetchall()]
    finally:c.close()

def language_evidence(j):
    score=int(j.get("spanish_score") or 0) if is_latam(j) else 0
    return {3:"Español en el anuncio",2:"Español requerido o valorado en el anuncio",1:"Español probable por título"}.get(score)

def number(v):
    try:
        x=float(v);return x if math.isfinite(x) else None
    except (TypeError,ValueError):return None

def candidate(j,source):
    company=str(j.get("company") or "").strip()
    if not valid_name(company) or not valid_link(j.get("url")) or not j.get("title"):return None
    ev=language_evidence(j)
    lang=str(j.get("language") or "").lower()
    web=j.get("company_website")
    url=web if valid_link(web) else "https://www.google.com/search?q="+urllib.parse.quote(company+" remote careers jobs")
    out={"name":company,"url":url,"region":region(j),"language":("Español" if ev else LANG.get(lang,"No especificado")),"category":"General","type":"Empresa / historial remoto","source":"Stapply / "+source+" · CC0 1.0 · comprobar vigencia","observed":str(j.get("posted_at") or TODAY)[:10],"historical":True,"locationText":j.get("location") or "","evidence":j["title"],"evidenceUrl":j["url"],"addedOn":TODAY}
    if ev:out.update({"latamSpanish":True,"languageEvidence":ev})
    return out

def job_record(j,source):
    date=str(j.get("posted_at") or "")[:10]
    if not (CUTOFF<=date<=TODAY) or not valid_link(j.get("url")) or not valid_name(str(j.get("company") or "").strip()) or not j.get("title"):return None
    exp=str(j.get("experience") or "");ev=language_evidence(j); lang=TAG.get(str(j.get("language") or "").lower())
    tags=[x for x in [j.get("skill_requirements"),j.get("job_category"),lang,"Spanish" if ev and ev!="Español probable por título" else None,"no experience required" if exp=="0" else None] if x]
    level=("Junior" if int(exp)<=1 else "Intermedio" if int(exp)<5 else "Senior") if exp.isdigit() else None
    return {"id":j.get("global_id") or j["url"],"title":j["title"],"company":j["company"],"date":date,"location":j.get("location") or j.get("country_iso") or "No especificado","url":j["url"],"source":"Stapply / "+source,"tags":list(dict.fromkeys(tags)),"level":level,"education":j.get("education_requirements"),"type":str(j.get("employment_type") or "").replace("_","-"),"salaryMin":number(j.get("salary_min")),"salaryMax":number(j.get("salary_max")),"salaryCurrency":j.get("salary_currency"),"salaryPeriod":j.get("salary_period")}

def main():
    import duckdb
    base=readjs("catalog.js","window.CATALOG=")
    extra=readjs("catalog-extra.js","window.CATALOG_EXTRA=")
    meta=readjs("catalog-extra.js","window.CATALOG_META=")
    jobs=readjs("jobs.js","window.JOBS=");jm=readjs("jobs.js","window.JOBS_META=")
    registry=meta.get("dailySourceRegistry",{})
    try:
        found=discover(); discovery_error=None
    except Exception as e:
        found=set(registry) | set(FALLBACK);discovery_error=str(e)[:200]
    known_before=set(registry)
    for name in sorted(found):registry.setdefault(name,{"firstSeen":TODAY})
    available=set(found)
    chosen=pick_sources(available,registry)
    con=duckdb.connect();con.execute("INSTALL httpfs");con.close()
    records=[];errors=[];offer_candidates=[]
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        futures={pool.submit(query_source,name):name for name in chosen}
        for future in concurrent.futures.as_completed(futures):
            name=futures[future];entry=registry[name];entry["lastAttempt"]=TODAY
            try:
                rows=future.result();entry.update({"lastSuccess":TODAY,"remoteRows":len(rows),"error":None})
                for j in rows:
                    item=candidate(j,name)
                    if item:records.append(item)
                recent=[job_record(j,name) for j in rows]
                recent=[j for j in recent if j]
                recent.sort(key=lambda j:j["date"],reverse=True)
                # Preserve capacity for accounting/administration and Spanish-language roles.
                focus=lambda j:bool(re.search(r"account|bookkeep|finance|contab|contador|excel|data entry|asistente|assistant|customer support|atenci[oó]n|n[oó]mina|payroll|billing|factura|spanish|espa[nñ]ol|no experience", " ".join([j["title"],*j["tags"]]),re.I))
                selected=[j for j in recent if focus(j)][:JOB_LIMIT_PER_SOURCE//2]
                ids={j["id"] for j in selected}
                selected.extend([j for j in recent if j["id"] not in ids][:JOB_LIMIT_PER_SOURCE-len(selected)])
                offer_candidates.extend(selected)
                print(name,len(rows),"filas verificadas;",len(selected),"ofertas candidatas",flush=True)
            except Exception as e:
                entry["error"]=str(e)[:200];errors.append(name+": "+entry["error"]);print("Error",errors[-1],flush=True)
    # Prefer LATAM with Spanish evidence and newest dated postings. Existing employer records are never deleted.
    records.sort(key=lambda x:(bool(x.get("latamSpanish")),x.get("observed","")),reverse=True)
    seen={norm(x["name"]) for x in base+extra};by_name={norm(x["name"]):x for x in extra}
    new=0;new_latam=0;upgraded=0
    for item in records:
        key=norm(item["name"])
        if key in seen:
            old=by_name.get(key)
            if old and item.get("latamSpanish") and not old.get("latamSpanish"):
                old.update({k:v for k,v in item.items() if k in {"latamSpanish","languageEvidence","language","region","evidence","evidenceUrl","locationText","observed"}});upgraded+=1
            continue
        if new>=DAILY_LIMIT:continue
        extra.append(item);seen.add(key);by_name[key]=item;new+=1;new_latam+=int(bool(item.get("latamSpanish")))
    key_job=lambda j:(norm(j.get("company")),norm(j.get("title")),norm(j.get("location")))
    seen_jobs={key_job(j) for j in jobs};added_jobs=0
    for j in sorted(offer_candidates,key=lambda x:x["date"],reverse=True):
        key=key_job(j)
        if key in seen_jobs:continue
        seen_jobs.add(key);jobs.append(j);added_jobs+=1
    general=sum(meta.get("new",{}).values()) if meta.get("updated")==TODAY else 0
    history=meta.get("growthHistory",[])
    previous=next((x for x in history if x.get("date")==TODAY),{})
    row={"date":TODAY,"added":int(previous.get("added",0))+general+new,"latamAdded":int(previous.get("latamAdded",0))+new_latam,"newSources":int(previous.get("newSources",0))+len(found-known_before),"sourcesConsulted":len(chosen)-len(errors),"sourcesFailed":len(errors),"total":len(base)+len(extra)}
    history=[x for x in history if x.get("date")!=TODAY]+[row]
    meta.update({"total":len(base)+len(extra),"added":len(extra),"updated":TODAY,"latam_spanish":sum(bool(x.get("latamSpanish")) for x in base+extra),"dailySourceRegistry":registry,"dailySourcesAvailable":len(found),"dailySourcesConsulted":chosen,"dailyErrors":errors,"dailyDiscoveryError":discovery_error,"growthHistory":history[-90:],"dailyGrowth":row,"growthMode":"daily","dailyLimit":DAILY_LIMIT})
    meta.pop("target",None)
    jm["count"]=len(jobs);jm["status"]=str(jm.get("status",""))+"; descubrimiento diario (+"+str(added_jobs)+" ofertas)"
    writejs("catalog-extra.js",[("window.CATALOG_EXTRA=",extra),("window.CATALOG_META=",meta)])
    writejs("jobs.js",[("window.JOBS_META=",jm),("window.JOBS=",jobs)])
    print("RESULTADO DIARIO",json.dumps({"empresas_nuevas":general+new,"total":row["total"],"latam_nuevas":new_latam,"latam_reclasificadas":upgraded,"ofertas_nuevas":added_jobs,"fuentes_disponibles":len(found),"fuentes_consultadas":chosen,"errores":errors,"error_indice":discovery_error},ensure_ascii=False),flush=True)

if __name__=="__main__":main()
