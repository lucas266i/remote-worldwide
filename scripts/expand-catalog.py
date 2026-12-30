"""Add distinct organizations only where a source marks at least one job remote."""
import csv, gzip, io, json, re, urllib.request, urllib.parse, unicodedata, datetime, pathlib
P=pathlib.Path(".")
def readjs(path):
    return json.loads(path.read_text(encoding="utf-8").split("=",1)[1].strip().rstrip(";"))
def norm(s):
    return re.sub(r"[^a-z0-9]+","", unicodedata.normalize("NFKD",str(s)).encode("ascii","ignore").decode().lower())
def get(url):
    req=urllib.request.Request(url,headers={"User-Agent":"RemoteWorldwideDirectory/2.0 (open data attribution)"})
    with urllib.request.urlopen(req,timeout=120) as r:return r.read()
base=readjs(P/"catalog.js")
old=json.loads((P/"catalog-extra.js").read_text(encoding="utf-8").splitlines()[0].split("=",1)[1].rstrip(";"))
seen={norm(x["name"]) for x in base}
extra={norm(x["name"]):x for x in old if norm(x["name"]) not in seen}
oldmeta=json.loads((P/"catalog-extra.js").read_text(encoding="utf-8").split("window.CATALOG_META=",1)[1].strip().rstrip(";"))
stats={}; errors=[]; initial_count=len(extra)
DAILY_LIMIT=50
def add(name,location,source,url=None,category="General",date=None,title=None):
    name=str(name or "").strip()
    k=norm(name)
    if k in extra and title:
        item=extra[k]; evidence=item.get("evidence",""); title=str(title)[:120]
        if title not in evidence and len(evidence)<600:item["evidence"]=(evidence+" | "+title).strip(" |")
    if not k or k in seen or k in extra or len(name)>180 or name.lower() in ("unknown","none","n/a","confidential","nan","null"):return
    if len(extra)-initial_count>=DAILY_LIMIT:return
    loc=str(location or "")
    region="Worldwide" if re.search(r"worldwide|anywhere|global",loc,re.I) else "Otra región / consultar"
    if region!="Worldwide":
        for reg,pattern in [("Colombia",r"colombia"),("Latinoamérica",r"latam|latin america|south america|latinoam"),("México",r"mexico|méxico"),("Brasil",r"brazil|brasil"),("Argentina",r"argentina"),("Chile",r"chile"),("Perú",r"peru|perú"),("Estados Unidos",r"\busa\b|united states|u\.s\."),("Europa",r"europe|europa"),("Asia Pacific",r"apac|asia pacific")]:
            if re.search(pattern,loc,re.I):region=reg;break
    link=url if isinstance(url,str) and re.match(r"https?://",url) else "https://www.google.com/search?q="+urllib.parse.quote(name+" remote careers jobs")
    extra[k]={"name":name,"url":link,"region":region,"language":"No especificado","category":category or "General","type":"Empresa / historial remoto","source":source+" · evidencia de empleo remoto; confirmar vigencia", "observed":date or "", "evidence":str(title or "")[:120], "historical":True,"locationText":loc,"addedOn":datetime.date.today().isoformat()}
    stats[source]=stats.get(source,0)+1
try:
    raw=get("https://huggingface.co/datasets/Lynceus/jobs/resolve/main/jobs.csv").decode("utf-8-sig")
    for x in csv.DictReader(io.StringIO(raw)):
        if str(x.get("remote")).lower() in ("true","1","yes"):add(x.get("company"),x.get("location"),"Lynceus · CC BY 4.0",date="2026-10-05",title=x.get("title"))
except Exception as e:errors.append("Lynceus: "+str(e))
try:
    data=json.loads(get("https://cloudjobs.io/datasets/files/companies.json"))
    rows=data.get("data",[]) if isinstance(data,dict) else data
    for x in rows:
        if int(x.get("remote_jobs") or 0)>0:add(x.get("company"),None,"CloudJobs · CC BY 4.0",x.get("url"),date=x.get("latest_posted_at"))
except Exception as e:errors.append("CloudJobs: "+str(e))
rocket_jobs=[]
rocket_success=False
try:
    rows=gzip.decompress(get("https://github.com/rocketlist-ai/startup-jobs/releases/latest/download/jobs.jsonl.gz")).decode("utf-8").splitlines()
    for line in rows:
        if not line:continue
        x=json.loads(line)
        if x.get("remote") is True and x.get("active") is True:
            add(x.get("company_name"),x.get("location") or x.get("country"),"RocketList · ODC-By 1.0",date=x.get("last_seen") or x.get("date_posted"),title=x.get("title"))
            date=str(x.get("date_posted") or "")[:10]
            if date and (datetime.date.today()-datetime.timedelta(days=30)).isoformat()<=date<=datetime.date.today().isoformat() and x.get("title") and x.get("company_name") and str(x.get("url") or "").startswith("https://"):
                rocket_jobs.append({"id":str(x["id"]),"title":x["title"],"company":x["company_name"],"date":date,"tags":list(x.get("required_skills") or [])+list(x.get("tech_stack") or [])+[x.get("category") or ""],"location":x.get("location") or x.get("country") or "No especificado","url":x["url"],"source":"RocketList","level":x.get("seniority"),"education":x.get("education"),"salaryMin":x.get("salary_min"),"salaryMax":x.get("salary_max"),"salaryCurrency":x.get("salary_currency")})
    rocket_success=True
except Exception as e:errors.append("RocketList: "+str(e))
try:
    jobs=json.loads((P/"jobs.js").read_text(encoding="utf-8").split("window.JOBS=",1)[1].strip().rstrip(";"))
    for j in jobs:add(j.get("company"),j.get("location"),"Anuncios "+j.get("source",""),date=j.get("date"),title=j.get("title"))
    if rocket_success:
        jobs=[j for j in jobs if j.get("source")!="RocketList"]
        seen_jobs={(norm(j["company"]),norm(j["title"]),norm(j["location"])) for j in jobs}
        for j in rocket_jobs:
            key=(norm(j["company"]),norm(j["title"]),norm(j["location"]))
            if key not in seen_jobs:jobs.append(j);seen_jobs.add(key)
        metadata=json.loads((P/"jobs.js").read_text(encoding="utf-8").splitlines()[0].split("=",1)[1].rstrip(";"))
        metadata["count"]=len(jobs)
        metadata["status"]+="; RocketList ("+str(len(rocket_jobs))+" anuncios remotos fechados)"
        (P/"jobs.js").write_text("window.JOBS_META="+json.dumps(metadata,ensure_ascii=False)+";\nwindow.JOBS="+json.dumps(jobs,ensure_ascii=False,separators=(",",":"))+";\n",encoding="utf-8")
        print("Total ofertas:",len(jobs))
except Exception as e:errors.append("Ofertas: "+str(e))
meta=dict(oldmeta)
meta.pop("target",None)
meta.update({"total":len(base)+len(extra),"added":len(extra),"updated":datetime.date.today().isoformat(),"new":stats,"errors":errors})
(P/"catalog-extra.js").write_text("window.CATALOG_EXTRA="+json.dumps(list(extra.values()),ensure_ascii=False,separators=(",",":"))+";\nwindow.CATALOG_META="+json.dumps(meta,ensure_ascii=False)+";\n",encoding="utf-8")
print(json.dumps(meta,ensure_ascii=False))
