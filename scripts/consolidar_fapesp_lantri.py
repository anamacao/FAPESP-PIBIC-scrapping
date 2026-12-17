import urllib.request,re,gzip,base64,json,csv,io,zipfile,collections,hashlib
from urllib.parse import urlsplit,urlunsplit,parse_qsl,urlencode
base='https://raw.githubusercontent.com/anamacao/FAPESP-PIBIC-scrapping/'
a='85be3f2e3b2442b20db2750ba7dca9480eb9811b'; b='5665db70438cf54cb183a0eee4878f8bc621ef4e'
def get(ref,p): return urllib.request.urlopen(base+ref+'/'+p,timeout=45).read()
h=get(a,'index.html'); d=gzip.decompress(base64.b64decode(re.search(rb'id="arquivo"[^>]*>([^<]+)',h)[1]))
v=json.loads(re.search(rb'id="vssh-data"[^>]*>([^<]+)</script>',d)[1])
paths=['data/unified/public_records.csv','data/news.csv']
raw={p:get(b,p) for p in paths}
def canon(u):
 try:
  q=urlsplit(u.strip())
  if q.scheme.lower() not in {'http','https'} or not q.hostname or q.username: return ''
  host=q.hostname.lower().removeprefix('www.')
  if q.port and q.port not in (80,443): host+=f':{q.port}'
  query=urlencode([(k,val) for k,val in parse_qsl(q.query,keep_blank_values=True) if not k.lower().startswith('utm_') and k.lower() not in {'fbclid','gclid','dclid','msclkid'}])
  return urlunsplit(('',host,q.path.rstrip('/') or '/',query,'')).removeprefix('//')
 except ValueError: return ''
out=[]; trace=[]; groups={}
def add(src,line,title,date,url,detail,publisher=''):
 key=canon(url)
 uid=hashlib.sha256(('url:'+key if key else f'linha:{src}:{line}').encode()).hexdigest()[:24]
 trace.append(dict(id=uid,origem=src,linha=line,titulo=title,data=date,url_original=url,url_normalizada=key,detalhes=json.dumps(detail,ensure_ascii=False)))
 if uid not in groups:
  groups[uid]=dict(id=uid,titulo=title,data=date,url=url,url_normalizada=key,fonte=publisher,origens=set(),n_ocorrencias=0,datas=set())
 g=groups[uid];g['origens'].add(src);g['n_ocorrencias']+=1
 if date:g['datas'].add(date)
 for k,value in [('titulo',title),('data',date),('url',url),('fonte',publisher)]:
  if not g[k]:g[k]=value
for i,row in enumerate(v['records'],1): 
 dt,t,u,dom,db,q,r=row
 add('LANTRI',i,t,dt,u,dict(dominio=dom,codigo_base=db,consultas=q,rodada=r),dom)
for p,src in zip(paths,['GitHub_unificado','GitHub_semanal']):
 for i,r in enumerate(csv.DictReader(io.StringIO(raw[p].decode('utf-8-sig'))),2):add(src,i,r['title'],r['published_date'],r['url'],r,r.get('source',r['source_id']))
counts=collections.Counter('+'.join(sorted(g['origens'])) for g in groups.values()); coverage=collections.Counter((g['data'][:4] if g['data'][:4].isdigit() else 'sem data') for g in groups.values())
for g in groups.values():
 g['origens']=';'.join(sorted(g['origens']));g['datas']=';'.join(sorted(g['datas']));out.append(g)
assert len(v['records'])==18710 and len(set(g['id'] for g in out))==len(out)
assert sum(g['n_ocorrencias'] for g in out)==len(trace) and {g['id'] for g in out}=={r['id'] for r in trace}
def csvbytes(rows):
 f=io.StringIO(newline=''); w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows);return f.getvalue().encode('utf-8-sig')
summary=dict(commits={'LANTRI':a,'GitHub':b},linhas_por_origem=dict(collections.Counter(r['origem'] for r in trace)),total_ocorrencias=len(trace),total_consolidado=len(out),ocorrencias_reunidas=len(trace)-len(out),grupos_por_combinacao_de_origens=dict(counts),por_ano=dict(sorted(coverage.items())),sem_url_normalizavel=sum(not g['url_normalizada'] for g in out),grupos_com_datas_divergentes=sum(';' in g['datas'] for g in out))
readme='''# Consolidação FAPESP + LANTRI

A base reúne o acervo LANTRI já publicado na seção Acervo VSSH do painel e as duas tabelas públicas de coleta do GitHub. Não houve novo acesso ao servidor. O painel preserva os registros tabulares e 46 expressões prioritárias, mas não todos os campos das exportações remotas originais. Não use esta união como total de documentos elegíveis em um recorte de pesquisa sem filtrar ano, tema e tipo; a tabela GitHub inclui referências e atualizações e a união não é uma validação temática.

- consolidado.csv: uma linha por URL normalizada; a primeira ocorrência (LANTRI, GitHub unificado, GitHub semanal) fornece o título/data, com lacunas preenchidas por ocorrências seguintes.
- proveniencia.csv: uma linha por ocorrência, com URL original, título, data, detalhes e id da união; datas divergentes aparecem também no consolidado.
- originais/: tabelas GitHub inalteradas e dados extraídos sem alteração do painel, incluindo consultas.
- resumo.json: contagens auditáveis por fonte, ano e interseção.

A comparação ignora esquema HTTP(S), www inicial, fragmento, barras finais e identificadores de rastreamento conhecidos. Preserva o restante do caminho e query, sem aproximação por título. Linhas sem URL utilizável ficam separadas; URLs distintas da mesma notícia podem continuar separadas. Os CSVs preservam texto original; utilize importação como texto em aplicativos de planilha.
'''
with zipfile.ZipFile('FAPESP_LANTRI_consolidado.zip','w',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
 z.writestr('LEIA-ME.md',readme);z.writestr('resumo.json',json.dumps(summary,indent=2,ensure_ascii=False));z.writestr('consolidado.csv',csvbytes(out));z.writestr('proveniencia.csv',csvbytes(trace))
 for p,data in raw.items():z.writestr('originais/'+p.split('/')[-1],data)
 z.writestr('originais/LANTRI_painel.json',json.dumps(v,ensure_ascii=False));z.writestr('consolidar.py',open(__file__).read())
with zipfile.ZipFile('FAPESP_LANTRI_consolidado.zip') as z:
 assert z.testzip() is None
 assert sum(1 for _ in csv.DictReader(io.TextIOWrapper(z.open('consolidado.csv'),encoding='utf-8-sig')))==len(out)
print(json.dumps(summary,ensure_ascii=False))
