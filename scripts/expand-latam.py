"""Import up to 1,000 additional companies with evidence of Spanish remote roles in LATAM.
Source: Stapply public CC0 snapshots. No full job descriptions are stored."""
import concurrent.futures, datetime, duckdb, json, pathlib, re, unicodedata, urllib.parse
P=pathlib.Path(".")
def js(path,prefix):
    return json.loads((P/path).read_text(encoding="utf-8").split(prefix,1)[1].split(";\n",1)[0].rstrip(";"))
base=js("catalog.js","window.CATALOG="); extra=js("catalog-extra.js","window.CATALOG_EXTRA=")
meta=js("catalog-extra.js","window.CATALOG_META="); jobs=js("jobs.js","window.JOBS="); jm=js("jobs.js","window.JOBS_META=")
def norm(x):return re.sub(r"[^a-z0-9]+","",unicodedata.normalize("NFKD",str(x or "")).encode("ascii","ignore").decode().lower())
countries={"AR":"Argentina","BO":"Bolivia","CL":"Chile","CO":"Colombia","CR":"Costa Rica","CU":"Cuba","DO":"República Dominicana","EC":"Ecuador","SV":"El Salvador","GT":"Guatemala","HN":"Honduras","MX":"México","NI":"Nicaragua","PA":"Panamá","PY":"Paraguay","PE":"Perú","PR":"Puerto Rico","UY":"Uruguay","VE":"Venezuela","BR":"Brasil"}
geo=r"latam|latin america|latinoam[eé]rica|am[eé]rica latina|sudam[eé]rica|south america|central america|centroam[eé]rica|colombia|bogot[aá]|medell[ií]n|m[eé]xico|mexico|argentina|buenos aires|(?:^|[ ,;/])chile(?:$|[ ,;/])|per[uú]|ecuador|uruguay|paraguay|bolivia|venezuela|costa rica|panam[aá]|guatemala|honduras|nicaragua|el salvador|rep[uú]blica dominicana|dominican republic|puerto rico|cuba|brasil|brazil"
# Strong Spanish role-title markers; single ambiguous words such as "analista" do not suffice.
spanish=r"\b(contador[a]?|contable|contabilidad|auxiliar contable|asistente|administrativ[oa]s?|asesor[a]?|ejecutiv[oa]s?|desarrollador[a]?|ingenier[oa]|ingenier[ií]a|atenci[oó]n al cliente|servicio al cliente|gesti[oó]n|coordinador[a]?|gerente|jefe de|ventas|cobranza|facturaci[oó]n|n[oó]mina|tesorer[ií]a|impuestos|digitador[a]?|entrada de datos|grabador[a]?|investigaci[oó]n|practicante|pasant[ií]a|trabajo remoto|teletrabajo|docente|profesor[a]?|soporte t[eé]cnico|diseñador[a]?|programador[a]?|especialista en|analista de|consultor[a]? de|t[eé]cnico de|supervisor[a]? de|representante de|agente de|operador[a]? de|encargad[oa] de|responsable de|director[a]? de|desarrollador[a]? de|arquitect[oa] de|reclutador[a]?|recursos humanos|comercial de|asistente de|enfermer[oa]|m[eé]dico|abogad[oa]|psic[oó]log[oa])\b"
# Prefer explicit Spanish metadata; title-based evidence is labelled as such.
source_names=["greenhouse","pandape","workday","oracle","smartrecruiters","successfactors","workable","ashby","lever","bamboohr","teamtailor","recruitee","manatal","builtin","welcometothejungle","getonbrd","bizneo","infojobs_es","gupy","jibe","paycom","wintalent","talentbrew","gem","phenom","icims","eightfold","zoho_recruit","rippling","wellfound","weworkremotely","yc","manfred","breezy","join_com","pinpoint","recruiterbox","hiringthing","dayforce","paylocity"]
global_geo=r"(?:\bworldwide\b|\banywhere in the world\b|\bremote anywhere in the world\b|\bglobal remote\b|\bremote global\b|\bdesde cualquier pa[ií]s\b|\bcualquier parte del mundo\b|^\s*anywhere\s*$)"
spanish_req=r"(?:\b(?:fluent|fluency|proficiency|proficient|native|advanced|bilingual|professional working proficiency) (?:in )?(?:english and )?spanish\b|\bspanish (?:fluency|proficiency|speaker|speaking|language skills|required|mandatory|is required|is a plus|preferred)\b|\b(?:english and spanish|spanish and english) (?:required|fluency|bilingual|proficient)\b|\b(?:dominio|fluidez|nivel avanzado|conocimiento|manejo) (?:del |de )?espa[nñ]ol\b|\bespa[nñ]ol (?:nativo|fluido|avanzado|requerido|obligatorio)\b)"
today=datetime.date.today(); min_date=(today-datetime.timedelta(days=30)).isoformat()
seen={norm(x["name"]) for x in base+extra}; existing={norm(x["name"]):x for x in extra}
new=0; target=9000; counts={}; errors=[]; newjobs=[]; candidates={}
already=sum(1 for x in extra if x.get("latamSpanish"))
limit=min(1000-already,max(0,target-len(base)-len(extra)))
def field(cols,k):return "cast("+k+" as varchar) as "+k if k in cols else "NULL as "+k
fields=["global_id","url","title","company","location","country_iso","posted_at","language","employment_type","experience","education_requirements","skill_requirements","job_category","salary_min","salary_max","salary_currency","salary_period","company_website","description"]
def query(name):
    path="https://storage.stapply.ai/jobs/v1/"+name+"/jobs.parquet"
    c=duckdb.connect();c.execute("LOAD httpfs");c.execute("SET http_timeout=30");c.execute("SET threads=2")
    cols={x[0] for x in c.execute("DESCRIBE SELECT * FROM read_parquet(?)",[path]).fetchall()}
    if not {"company","title","url","is_remote","location"}.issubset(cols):raise ValueError("columnas insuficientes")
    language="lower(coalesce(cast(language as varchar),''))" if "language" in cols else "''"
    country="upper(coalesce(cast(country_iso as varchar),''))" if "country_iso" in cols else "''"
    loc="lower(coalesce(cast(location as varchar),''))"
    code_list=",".join("'"+x+"'" for x in countries)
    desc="lower(coalesce(cast(description as varchar),''))" if "description" in cols else "''"
    where="is_remote=true AND company IS NOT NULL AND title IS NOT NULL AND length(company)>1 AND url IS NOT NULL AND ("+country+" IN ("+code_list+") OR regexp_matches("+loc+",?) OR regexp_matches("+loc+",?)) AND ("+language+" IN ('es','spa','spanish','español') OR ("+language+" IN ('','und','unknown') AND regexp_matches(lower(title),?)) OR regexp_matches("+desc+",?))"
    if "is_stale" in cols:where+=" AND coalesce(is_stale,false)=false"
    if "workplace_type" in cols:where+=" AND lower(coalesce(cast(workplace_type as varchar),'')) NOT LIKE '%hybrid%'"
    select=", ".join(field(cols,k) for k in fields)
    sql="SELECT "+select+" FROM read_parquet(?) WHERE "+where+" QUALIFY row_number() OVER (PARTITION BY company ORDER BY try_cast(posted_at as timestamp) DESC NULLS LAST)<=4"
    rows=c.execute(sql,[path,geo,global_geo,spanish,spanish_req]).fetchall();c.close()
    return [dict(zip(fields,r)) for r in rows]
con=duckdb.connect();con.execute("INSTALL httpfs");con.execute("LOAD httpfs");con.close()
def region(j):
    code=(j.get("country_iso") or "").upper()
    loc=(j.get("location") or "").lower()
    if re.search(r"latam|latin america|latinoam[eé]rica|am[eé]rica latina",loc):return "Latinoamérica"
    if code in countries:return countries[code]
    if re.search(global_geo,loc):return "Worldwide"
    for country in countries.values():
        if country.lower() in loc:return country
    return "Latinoamérica"
def valid_name(n):return n and len(n)<=180 and norm(n) not in ("unknown","none","na","confidential","nan","null","empresa","confidencial","importanteempresadelsector")
def evidence(j):
    if (j.get("language") or "").lower() in ("es","español","spanish","spa"):return "Español en el anuncio"
    if re.search(spanish_req,(j.get("description") or "").lower()):return "Español requerido o valorado en el anuncio"
    return "Español probable por título"
def number(v):
    try:return float(v)
    except:return None
def add_recent(j,name):
    date=str(j.get("posted_at") or "")[:10]
    if not (min_date<=date<=today.isoformat()) or not str(j["url"]).startswith("https://"):return
    exp=j.get("experience");level=None
    if exp and exp.isdigit():level="Junior" if int(exp)<=1 else "Midweight" if int(exp)<5 else "Senior"
    tags=[x for x in [j.get("skill_requirements"),j.get("job_category"),"Spanish" if evidence(j)!="Español probable por título" else None,"no experience required" if exp=="0" or re.search(r"\b(no prior (?:work )?experience (?:is )?required|sin experiencia laboral|no se requiere experiencia laboral)\b",str(j.get("description") or "").lower()) else None] if x]
    newjobs.append({"id":j.get("global_id") or j["url"],"title":j["title"],"company":j["company"],"date":date,"location":j.get("location") or region(j),"url":j["url"],"source":"Stapply LATAM / "+name,"tags":tags,"level":level,"education":j.get("education_requirements"),"type":str(j.get("employment_type") or "").replace("_","-"),"salaryMin":number(j.get("salary_min")),"salaryMax":number(j.get("salary_max")),"salaryCurrency":j.get("salary_currency"),"salaryPeriod":j.get("salary_period")})
def consume(name,rows):
    global new
    n=0
    for j in rows:
        company=(j.get("company") or "").strip()
        if not valid_name(company):continue
        loc=(j.get("location") or "").lower()
        if re.search(r"\bnew mexico\b",loc) and (j.get("country_iso") or "").upper() not in countries and not re.search(r"latam|latin america|worldwide|anywhere in the world",loc):continue
        if re.search(r"\b(except|excluding|not available in)\s+(?:latam|latin america)\b",loc):continue
        key=norm(company);reg=region(j);ev=evidence(j);date=str(j.get("posted_at") or "")[:10]
        if key not in seen and new<limit:
            url=j.get("company_website") or ("https://www.google.com/search?q="+urllib.parse.quote(company+" trabajos remotos español "+reg))
            if not str(url).startswith(("https://","http://")):url="https://www.google.com/search?q="+urllib.parse.quote(company+" trabajo remoto español "+reg)
            item={"name":company,"url":url,"region":reg,"language":"Español","category":"General","type":"Empresa / historial remoto","source":"Stapply LATAM · CC0 1.0 · "+ev+" · ubicación LATAM o global explícita","observed":date or today.isoformat(),"historical":True,"locationText":j.get("location") or reg,"evidence":j["title"],"latamSpanish":True,"evidenceUrl":j["url"],"languageEvidence":ev}
            extra.append(item);existing[key]=item;seen.add(key);new+=1;n+=1
        add_recent(j,name)
    counts[name]={"rows":len(rows),"new":n};print(name,counts[name],flush=True)
# Keep batches modest. Continue through all major sources if the target has not been reached.
for i in range(0,len(source_names),4):
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        futures={pool.submit(query,name):name for name in source_names[i:i+4]}
        for future in concurrent.futures.as_completed(futures):
            name=futures[future]
            try:consume(name,future.result())
            except Exception as e:errors.append(name+": "+str(e)[:200]);print("Error",errors[-1],flush=True)
    if new>=limit and i>=8:break
# Deduplicate against existing jobs and retain only real dated records.
seen_jobs={(norm(x.get("company")),norm(x.get("title")),norm(x.get("location"))) for x in jobs};added_jobs=0
for j in sorted(newjobs,key=lambda x:x["date"],reverse=True):
    key=(norm(j["company"]),norm(j["title"]),norm(j["location"]))
    if key in seen_jobs:continue
    seen_jobs.add(key);jobs.append(j);added_jobs+=1
meta.update({"target":9000,"total":len(base)+len(extra),"added":len(extra),"updated":today.isoformat(),"latam_spanish":sum(1 for x in extra if x.get("latamSpanish")),"latam_spanish_new":new,"latam_sources":counts,"latam_errors":errors})
jm["count"]=len(jobs);jm["status"]+="; LATAM español (+"+str(added_jobs)+" anuncios)"
(P/"catalog-extra.js").write_text("window.CATALOG_EXTRA="+json.dumps(extra,ensure_ascii=False,separators=(",",":"))+";\nwindow.CATALOG_META="+json.dumps(meta,ensure_ascii=False)+";\n",encoding="utf-8")
(P/"jobs.js").write_text("window.JOBS_META="+json.dumps(jm,ensure_ascii=False)+";\nwindow.JOBS="+json.dumps(jobs,ensure_ascii=False,separators=(",",":"))+";\n",encoding="utf-8")
print("RESULTADO LATAM",json.dumps({"total":len(base)+len(extra),"nuevas":new,"total_latam_nuevas":meta["latam_spanish"],"ofertas":len(jobs),"ofertas_nuevas":added_jobs,"fuentes":counts,"errores":errors},ensure_ascii=False),flush=True)
