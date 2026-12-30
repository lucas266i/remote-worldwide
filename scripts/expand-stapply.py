"""CC0 public Stapply snapshot. Select remote rows and factual metadata only."""
import duckdb, json, pathlib, datetime, re, unicodedata, urllib.parse, concurrent.futures
P=pathlib.Path(".")
def js(path,prefix):
    text=(P/path).read_text(encoding="utf-8")
    return json.loads(text.split(prefix,1)[1].split(";\n",1)[0].rstrip(";"))
base=js("catalog.js","window.CATALOG=")
extra=js("catalog-extra.js","window.CATALOG_EXTRA=")
oldmeta=js("catalog-extra.js","window.CATALOG_META=")
jobs=js("jobs.js","window.JOBS=")
jobmeta=js("jobs.js","window.JOBS_META=")
def norm(x):return re.sub(r"[^a-z0-9]+","",unicodedata.normalize("NFKD",str(x or "")).encode("ascii","ignore").decode().lower())
def region(s):
    s=str(s or "")
    for reg,pattern in [("Worldwide","worldwide|anywhere|global"),("Colombia","colombia"),("Latinoamérica","latam|latin america|south america|latinoam"),("México","mexico|méxico"),("Brasil","brazil|brasil"),("Argentina","argentina"),("Chile","chile"),("Perú","peru|perú"),("Estados Unidos",r"\busa\b|united states|\bus\b"),("Europa",r"europe|europa|\beu\b"),("Asia Pacific","apac|asia pacific")]:
        if re.search(pattern,s,re.I):return reg
    return "Otra región / consultar"
target=len(base)+len(extra)+100
seen={norm(x["name"]) for x in base+extra}
today=datetime.date.today()
min_date=(today-datetime.timedelta(days=30)).isoformat()
source_names=["greenhouse","ashby","lever","getonbrd","infojobs_es","pandape","workable","bamboohr","smartrecruiters","gupy","teamtailor","recruitee","breezy","personio","workday","zoho_recruit","wellfound","weworkremotely","builtin","jazzhr","jobvite","join_com","rippling","welcometothejungle"]
areas=[("contabilidad",r"accountant|accounting|bookkeep|finance|financial|payroll|audit|accounts payable|accounts receivable|contab|contador|finanzas|nomina|impuestos|treasury|billing"),("excel",r"\bexcel\b|spreadsheet|hojas de calculo|power query|power bi|reporting"),("entrada",r"data entry|data input|data annotation|data label|entrada de datos|digitacion|transcription"),("asistente",r"assistant|asistente|secretary|administrative|back office|administrativo"),("chat",r"customer service|customer support|chat support|call center|atencion al cliente|servicio al cliente"),("charlas",r"teacher|instructor|tutor|coach|trainer|profesor|docente"),("datos",r"analyst|data analy|research|investigacion|analista"),("traduccion",r"translator|translation|traductor|traduccion|transcription"),("tecnologia",r"software|engineer|developer|programmer|ingeniero|desarrollador")]
def date_string(x):return str(x or "")[:10]
def query_source(name):
    url="https://storage.stapply.ai/jobs/v1/"+name+"/jobs.parquet"
    con=duckdb.connect()
    con.execute("LOAD httpfs")
    con.execute("SET http_timeout=30")
    con.execute("SET threads=2")
    rel="read_parquet(?)"
    cols={r[0] for r in con.execute("DESCRIBE SELECT * FROM "+rel,[url]).fetchall()}
    if not {"is_remote","company","title","location","url","posted_at"}.issubset(cols):raise ValueError("missing schema columns")
    valid="is_remote=true AND company IS NOT NULL AND length(company)>1"
    if "is_stale" in cols:valid+=" AND coalesce(is_stale,false)=false"
    if "workplace_type" in cols:valid+=" AND lower(coalesce(cast(workplace_type as varchar),'')) NOT LIKE '%hybrid%'"
    orgs=con.execute("SELECT company, any_value(location), any_value(title) FROM "+rel+" WHERE "+valid+" GROUP BY company",[url]).fetchall()
    fields=["global_id","url","title","company","location","country_iso","posted_at","language","employment_type","experience","education_requirements","skill_requirements","job_category","salary_min","salary_max","salary_currency","salary_period"]
    select=", ".join(("cast("+c+" as varchar) AS "+c) if c in cols else "NULL AS "+c for c in fields)
    title_expr="lower(coalesce(title,'')"+(" || ' ' || coalesce(cast(skill_requirements as varchar),'')" if "skill_requirements" in cols else "")+")"
    case="CASE "+" ".join("WHEN regexp_matches("+title_expr+", '"+pat+"') THEN '"+key+"'" for key,pat in areas)+" ELSE 'general' END"
    sql="WITH remote AS (SELECT "+select+", "+case+" AS bucket FROM "+rel+" WHERE "+valid+" AND try_cast(posted_at AS DATE)>=?::DATE AND try_cast(posted_at AS DATE)<=current_date AND url IS NOT NULL) SELECT * FROM remote QUALIFY row_number() OVER (PARTITION BY bucket ORDER BY posted_at DESC NULLS LAST)<=250"
    rows=con.execute(sql,[url,min_date]).fetchall()
    con.close()
    return orgs,[dict(zip(fields+["bucket"],r)) for r in rows]
# Install once before worker connections; published files support direct Parquet SQL scans.
con=duckdb.connect();con.execute("INSTALL httpfs");con.execute("LOAD httpfs");con.close()
new=0;new_jobs=[];errors=[];successful_sources=set()
# Process small source batches to limit network use.
for i in range(0,len(source_names),3):
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        futures={pool.submit(query_source,name):name for name in source_names[i:i+3]}
        for future in concurrent.futures.as_completed(futures):
            name=futures[future]
            try:
                orgs,rows=future.result();count=0;successful_sources.add("Stapply / "+name)
                for company,loc,title in orgs:
                    k=norm(company)
                    if not k or k in seen or len(base)+len(extra)>=target or len(company)>180:continue
                    seen.add(k);count+=1;new+=1
                    extra.append({"name":company,"url":"https://www.google.com/search?q="+urllib.parse.quote(company+" remote careers jobs"),"region":region(loc),"language":"No especificado","category":"General","type":"Empresa / historial remoto","source":"Stapply · CC0 1.0 · registro de empleo remoto; confirmar vigencia","observed":today.isoformat(),"historical":True,"locationText":loc or "","evidence":title or ""})
                for x in rows:
                    if not x["url"].startswith("https://") or not x["title"] or not x["company"]:continue
                    skills=[v for v in [x["skill_requirements"],x["job_category"],{"en":"English","es":"Spanish","pt":"Portuguese","fr":"French","de":"German","it":"Italian"}.get(x["language"])] if v]
                    exp=x["experience"]
                    level=("Junior" if int(exp)<=1 else "Intermedio" if int(exp)<5 else "Senior") if exp and exp.isdigit() else None
                    if exp=="0":skills.append("no experience required")
                    j={"id":x["global_id"] or x["url"],"title":x["title"],"company":x["company"],"date":date_string(x["posted_at"]),"location":x["location"] or x["country_iso"] or "No especificado","url":x["url"],"source":"Stapply / "+name,"tags":skills,"level":level,"education":x["education_requirements"],"type":str(x["employment_type"] or "").replace("_","-"),"salaryMin":float(x["salary_min"]) if x["salary_min"] else None,"salaryMax":float(x["salary_max"]) if x["salary_max"] else None,"salaryCurrency":x["salary_currency"],"salaryPeriod":x["salary_period"],"_bucket":x["bucket"]}
                    new_jobs.append(j)
                print(name, "empresas",len(orgs),"nuevas",count,"ofertas candidatas",len(rows),flush=True)
            except Exception as e:errors.append(name+": "+str(e)[:160]);print("Error",errors[-1],flush=True)
    if len(base)+len(extra)>=target and i>=8:break
# Keep up to 250 per category, not just technology; newest first within each category.
new_jobs.sort(key=lambda x:x["date"],reverse=True)
jobs=[j for j in jobs if j.get("source") not in successful_sources]
seen_jobs={(norm(j["company"]),norm(j["title"]),norm(j["location"])) for j in jobs}
counts={};added_jobs=0
for j in new_jobs:
    bucket=j.pop("_bucket")
    if counts.get(bucket,0)>=350:continue
    key=(norm(j["company"]),norm(j["title"]),norm(j["location"]))
    if key in seen_jobs:continue
    seen_jobs.add(key);jobs.append(j);counts[bucket]=counts.get(bucket,0)+1;added_jobs+=1
oldmeta.update({"total":len(base)+len(extra),"added":len(extra),"updated":today.isoformat(),"stapply_added":new,"stapply_errors":errors})
jobmeta["count"]=len(jobs);jobmeta["status"]+="; Stapply (+"+str(added_jobs)+" publicaciones)"
(P/"catalog-extra.js").write_text("window.CATALOG_EXTRA="+json.dumps(extra,ensure_ascii=False,separators=(",",":"))+";\nwindow.CATALOG_META="+json.dumps(oldmeta,ensure_ascii=False)+";\n",encoding="utf-8")
(P/"jobs.js").write_text("window.JOBS_META="+json.dumps(jobmeta,ensure_ascii=False)+";\nwindow.JOBS="+json.dumps(jobs,ensure_ascii=False,separators=(",",":"))+";\n",encoding="utf-8")
print("RESULTADO",json.dumps({"total":len(base)+len(extra),"stapply_nuevas":new,"ofertas_total":len(jobs),"ofertas_nuevas":added_jobs,"categorias":counts,"errores":errors},ensure_ascii=False),flush=True)
