"""Phone-side desired state, process lifecycle and per-site Nginx configs."""
import os, re, json, time, signal, threading, subprocess, socket, hashlib
import host as h

db=h.PRIVATE/'workloads.json'
cfg=json.loads(db.read_text()) if db.exists() else {'apps':{},'interval':0,'last':0}
apps=cfg['apps']
guard=threading.RLock()
live={}
closing=False
web='/opt/mini-web'
base='/opt/mini-db/usr'
env=['env','LD_LIBRARY_PATH='+base+'/lib/aarch64-linux-gnu']
engines={
 'redis':(h.UB+env+[base+'/bin/redis-server','--port','0','--unixsocket','/opt/mdb/r.sock','--unixsocketperm','700','--dir','/opt/mdb','--appendonly','yes'],[base+'/bin/redis-cli','-s','/opt/mdb/r.sock']),
 'maria':(h.UB+env+[base+'/sbin/mariadbd','--no-defaults','--user=root','--basedir='+base,'--datadir=/opt/mdb/my','--socket=/opt/mdb/m.sock','--pid-file=/opt/mdb/mysql.pid','--skip-networking','--innodb-buffer-pool-size=32M'],[base+'/bin/mariadb','--no-defaults','-uroot','-S','/opt/mdb/m.sock']),
}
templates={
 'static':('index.html','''<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>PalmDock</title><style>body{background:#14253a;color:white;font:18px system-ui;padding:12vw}b{color:#ff925b}h1{font-size:8vw}</style><b>PalmDock / NGINX</b><h1>站点已上线</h1>在文件管理中编辑 index.html 即可更新此页。'''),
 'node':('server.js',"""const http=require('http')
http.createServer((req,res)=>{
 res.setHeader('Content-Type','application/json')
 res.end(JSON.stringify({service:'PalmDock',uptime:process.uptime(),time:new Date()}))
}).listen(+process.env.PORT,'127.0.0.1',()=>console.log('JSON API ready'))
"""),
 'python':('app.py',"""from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
import os,sqlite3
class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path!='/': return self.send_error(404)
        with sqlite3.connect('counter.sqlite') as db:
            db.execute('create table if not exists visits(t default current_timestamp)')
            db.execute('insert into visits default values')
            n=db.execute('select count(*) from visits').fetchone()[0]
        self.send_response(200)
        self.send_header('Content-Type','text/plain; charset=utf-8')
        self.end_headers()
        self.wfile.write(('PalmDock | SQLite | 访问次数 %d'%n).encode())
ThreadingHTTPServer(('127.0.0.1',int(os.environ['PORT'])),Handler).serve_forever()
""")}
def save():
    tmp=db.with_suffix('.tmp')
    tmp.write_text(json.dumps(cfg));tmp.replace(db)
def log(k,msg):
    f=h.PRIVATE/(k+'.out')
    if f.exists() and f.stat().st_size>262144:f.replace(f.with_suffix('.old'))
    with f.open('ab') as out:out.write(msg)
def drain(k,p):
    with p.stdout:
        while buf:=p.stdout.read1(4096):
            with guard:log(k,buf)
    p.wait()
def stop(k):
    r=live.pop(k,{})
    p=r.get('p')
    if not p or p.poll()!=None:return
    try:
        os.killpg(p.pid,signal.SIGTERM)
        try:p.wait(timeout=8 if k.startswith('db-') else 1)
        except subprocess.TimeoutExpired:
            if k.startswith('db-'):
                live[k]=r
                raise ValueError('数据库正在关闭，请稍后重试')
            os.killpg(p.pid,signal.SIGKILL)
    except ProcessLookupError:pass
def shutdown():
    global closing
    with guard:
        closing=True
        for k in list(live):stop(k)
def port(n):
    if type(n)!=int or not 10000<=n<=29999:raise ValueError('端口范围 10000–29999')
    return n
def directory(name):
    if not isinstance(name,str) or not re.fullmatch('[a-zA-Z0-9_-][a-zA-Z0-9_/-]{0,95}',name):
        raise ValueError('项目路径只支持英文、数字、下划线、短横线及目录分隔符')
    path=h.safe(h.PROJECT,name)
    if not path.is_dir():raise ValueError('请先在文件管理中新建项目目录')
    return path
def command(k,a):
    kind=a['kind'];n=a['port']
    if kind!='proxy':
        path=directory(a['folder'])
        cwd='/root/projects/'+a['folder']
    if kind in ('static','proxy'):
        target=('root '+cwd+'; disable_symlinks on; index index.html;') if kind=='static' else (
            'proxy_pass http://127.0.0.1:'+str(a['upstream'])+'; proxy_set_header Host $host;')
        bind=h.LAN if a['lan'] else '127.0.0.1'
        prefix=web+'/'+k
        root=h.ROOT/prefix.lstrip('/')
        root.mkdir(exist_ok=True)
        (root/'nginx.conf').write_text(f"""daemon off;
master_process off;
pid {prefix}/nginx.pid;
error_log stderr notice;
events {{ worker_connections 128; }}
http {{
 include {web}/etc/nginx/mime.types;
 access_log /dev/stdout;
 client_body_temp_path {prefix}/body;
 proxy_temp_path {prefix}/proxy;
 fastcgi_temp_path {prefix}/fastcgi;
 uwsgi_temp_path {prefix}/uwsgi;
 scgi_temp_path {prefix}/scgi;
 server {{
 listen {bind}:{n};
 allow 127.0.0.1; allow {h.LAN}; allow @PC@; deny all;
 location ~ /\\. {{ deny all; }}
 location / {{ {target} }}
 }}
}}""")
        return [web+'/usr/sbin/nginx','-e','stderr','-p',prefix+'/', '-c','nginx.conf']
    entry=a['entry']
    if not re.fullmatch(r'[A-Za-z0-9_][\w.-]*\.(py|js|sh)',entry) or not h.safe(path,entry).is_file():
        raise ValueError('入口必须是项目内已有的 .py、.js 或 .sh 文件')
    binary={'py':'python3','js':'node','sh':'bash'}[entry.split('.')[-1]]
    return ['python3','-c','import os,sys;os.chdir(sys.argv[1]);os.execvp(sys.argv[2],sys.argv[2:])',cwd,binary,entry]
def tick():
    if closing:return
    for k,a in apps.items():
        if not a['enabled']:continue
        r=live.setdefault(k,dict(count=0,due=0,status='待启动'))
        now=time.monotonic()
        p=r.get('p')
        if p:
            if p.poll() is None:
                if now-r['since']>90:r['count']=0
                continue
            r.pop('p')
            if a['kind']=='cron':
                r['status']='上次退出码 '+str(p.returncode)+' · 等待下次执行'
                h.record(k+' 执行结束 '+str(p.returncode))
                continue
            r['count']+=1
            r['due']=now+min(60,2**r['count'])
            r['status']='退出码 '+str(p.returncode)+' · 等待重试'
            log(k,(r['status']+'\n').encode())
        if a['kind']=='cron' and a.get('next',0)>time.time():
            r['status']='下次 '+time.strftime('%m-%d %H:%M',time.localtime(a['next']))
            continue
        if r['count']>=5:
            if r['status']!='连续失败，已暂停':h.record('守护暂停 '+k)
            r['status']='连续失败，已暂停';continue
        if now<r['due']:continue
        try:
            if a['kind']=='cron':
                a['next']=int(time.time())+a['minutes']*60
                save()
            cmd=engines[a['kind']][0] if a['kind'] in engines else h.UB+['env','PYTHONUNBUFFERED=1','PORT='+str(a['port']),*command(k,a)]
            p=subprocess.Popen(cmd,
                start_new_session=True,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
            r.update(p=p,since=now,status='运行中')
            threading.Thread(target=drain,args=(k,p),daemon=True).start()
            if r['count']:h.record('自动重启 '+k)
        except (OSError,ValueError) as e:
            r.update(status=str(e),due=now+10,count=r['count']+1);log(k,(str(e)+'\n').encode())
def loop():
    while not closing:
        try:
            with guard:
                tick()
                due=cfg['interval'] and time.time()-cfg['last']>=cfg['interval']*3600
            if due and not h.lock.locked():
                try:h.backup()
                except Exception as e:h.record('定时备份失败 '+str(e)[:100])
                with guard:cfg['last']=int(time.time());save()
        except Exception as e:h.record('守护异常 '+str(e)[:120])
        time.sleep(2)

def editor(d):
    with h.exclusive():
        f=h.safe(h.PROJECT,d.get('name'))
        if not f.is_file() or f.stat().st_size>65536:raise ValueError('仅支持 64 KiB 以内的 UTF-8 文本')
        raw=f.read_bytes()
        if b'\0' in raw:raise ValueError('不支持二进制文件')
        version=hashlib.sha256(raw).hexdigest()
        if 'text' not in d:return dict(text=raw.decode(),version=version)
        if d.get('version')!=version:raise ValueError('文件已变化，请重新打开')
        if not isinstance(d['text'],str) or len(d['text'].encode())>65536:raise ValueError('文件过大')
        tmp=f.with_name('.mini-'+h.secrets.token_hex(8))
        with tmp.open('x') as out:out.write(d['text'])
        tmp.chmod(f.stat().st_mode&0o777);tmp.replace(f)
        h.record('编辑 '+f.name)
        return {}
def manage(d):
    k=d.get('name','');act=d.get('action','list')
    with guard:
        if act=='list':
            rows=[]
            for name,a in apps.items():
                r=live.get(name,{})
                p=r.get('p')
                rows.append(dict(a,name=name,status=r.get('status','待启动' if a['enabled'] else '已停止'),
                    pid=p.pid if p and p.poll() is None else None,retries=r.get('count',0)))
            return dict(rows=rows,interval=cfg['interval'],clients={key:' '.join(env+client) for key,(_,client) in engines.items()})
        if act=='schedule':
            n=d.get('hours')
            if type(n)!=int or n not in (0,24,168):raise ValueError('无效周期')
            cfg.update(interval=n,last=int(time.time()));save();h.record('备份周期调整为 '+str(n)+' 小时');return {}
        if not isinstance(k,str) or not re.fullmatch('[a-z][a-z0-9-]{1,30}',k):raise ValueError('名称用 2–31 个小写字母、数字或短横线，字母开头')
        if act=='database':
            if k not in engines:raise ValueError('数据库类型无效')
            kind=k;k='db-'+kind
            if k in apps:raise ValueError('该实例已存在')
            apps[k]=dict(kind=kind,port=0,folder='',entry='',lan=False,enabled=True)
        elif act=='create':
            if k.startswith('db-'):raise ValueError('db- 为保留前缀')
            if k in apps or len(apps)>=16:raise ValueError('名称已使用或已达 16 个实例上限')
            kind=d.get('kind');n=0 if kind=='cron' else port(d.get('port'))
            if kind not in ('proxy','static','python','node','custom','cron'):raise ValueError('类型错误')
            if n and any(a['port']==n for a in apps.values()):raise ValueError('端口已分配')
            lan=kind in ('static','proxy') and d.get('lan') is True
            with socket.socket() as s:s.bind((h.LAN if lan else '127.0.0.1',n))
            a=dict(kind=kind,port=n,enabled=True,lan=lan,folder=d.get('folder',''),entry=d.get('entry',''))
            if kind=='cron':
                m=d.get('minutes')
                if type(m)!=int or not 1<=m<=43200:raise ValueError('间隔应为 1–43200 分钟')
                a['minutes']=m
            if kind=='proxy':
                up=port(d.get('upstream'))
                if not any(x['port']==up and x['kind'] in ('custom','python','node') for x in apps.values()):
                    raise ValueError('请选择已托管的本机应用端口')
                a.update(upstream=up,folder='')
            elif kind in templates and (kind!='static' or not a['folder']):
                file,body=templates[kind]
                with h.exclusive():
                    path=h.PROJECT/k;path.mkdir()
                    (path/file).write_text(body)
                a.update(folder=k,entry=file)
            if not isinstance(a['entry'],str):raise ValueError('入口错误')
            command(k,a)
            apps[k]=a
        elif k not in apps:raise ValueError('找不到实例')
        elif act=='logs':
            f=h.PRIVATE/(k+'.out')
            return {'text':f.read_bytes()[-12000:].decode(errors='replace') if f.exists() else ''}
        elif act in ('start','restart','stop','remove'):
            if act=='remove' and any(x.get('upstream')==apps[k]['port'] for x in apps.values()):
                raise ValueError('请先移除对应反向代理')
            stop(k)
            if act=='remove':del apps[k]
            else:
                apps[k]['enabled']=act!='stop'
                apps[k].pop('next',None)
        else:raise ValueError('不支持的操作')
        save();h.record('实例 '+k+' · '+act);tick()
        return {}

