import os,sys
from pathlib import Path
os.umask(0o077)
sys.path.insert(0,str(Path(__file__).resolve().parent/'lib'))
import asyncio,hashlib,socket,ssl,json,time,secrets,collections,struct,termios,fcntl,pty,subprocess,signal,mimetypes,urllib.parse
from tornado import web,websocket,httpserver
import host as h
import workloads as workloads, threading
import logging,logging.handlers
handler=logging.handlers.RotatingFileHandler(h.PRIVATE/'runtime.log',maxBytes=2*1024**2,backupCount=3,encoding='utf-8')
handler.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(message)s'))
logging.basicConfig(level=logging.WARNING,handlers=[handler],force=True)
logging.getLogger('tornado.access').setLevel(logging.ERROR)

PORT=8765
LOCAL='127.0.0.1'
allowed={LOCAL,'@PC@'}
hosts={f'{ip}:{PORT}' for ip in (h.LAN,LOCAL,'localhost')}
sessions={}
failed=collections.defaultdict(collections.deque)
sockets=set()
DEFAULT_PASSWORD='PalmDock2026'
secret=(h.PRIVATE/'password').read_text().strip()
if len(secret)<12: raise RuntimeError('Invalid panel credential')
fingerprint=':'.join(hashlib.sha256(ssl.PEM_cert_to_DER_cert((h.PRIVATE/'server.pem').read_text())).hexdigest()[i:i+2].upper() for i in range(0,64,2))
def attempts(ip):
    q=failed[ip];now=time.monotonic()
    while q and q[0]<now-300:q.popleft()
    if len(q)>=6:raise web.HTTPError(429)
    return q,now
def authorized(handler,touch=False):
    sid=handler.get_cookie('__Host-mini','')
    s=sessions.get(sid)
    if not s or s['ip']!=handler.request.remote_ip or time.monotonic()-s['time']>1800:
        return None
    if touch:s['time']=time.monotonic()
    return s

def origin(r):
    return r.headers.get('Origin')=='https://'+r.host
def permitted(r):
    return r.host in hosts and r.remote_ip in allowed

class Base(web.RequestHandler):
    def set_default_headers(self):
        self.set_header('Cache-Control','no-store')
        self.set_header('Referrer-Policy','no-referrer')
        self.set_header('X-Content-Type-Options','nosniff')
        self.set_header('Content-Security-Policy',"default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; connect-src 'self' wss://"+(self.request.host if self.request.host in hosts else 'localhost:8765')+"; frame-ancestors 'none'; base-uri 'none'; object-src 'none'")
    def prepare(self):
        if not permitted(self.request):raise web.HTTPError(403)
        if self.request.method=='POST' and (not origin(self.request) or self.request.headers.get('X-Mini')!='1'): raise web.HTTPError(403)
    def write_error(self,status_code,**kw):
        self.finish({'error':{401:'请重新登录',403:'访问被拒绝',404:'文件不存在',429:'尝试次数过多，请等待 5 分钟'}.get(status_code,'请求失败，请检查主机日志')})
    def auth(self,touch=True,preview=False):
        s=authorized(self,touch)
        if not s:raise web.HTTPError(401)
        if secret==DEFAULT_PASSWORD and not preview:raise web.HTTPError(403)
        return s

class Page(Base):
    def get(self,path):
        if not path:path='index.html'
        if path.startswith('vnc/'):
            self.auth()
            root=h.ROOT/'usr/share/novnc'
            p=(root/path[4:]).resolve()
            if not p.is_relative_to(root) or p.suffix not in ('.js','.mjs','.css','.svg','.png','.woff','.woff2','.json'):raise web.HTTPError(404)
        else:
            if path not in ('index.html','style.css','app.js','xterm.js','xterm.css','addon-fit.js','viewer.html','viewer.js'):raise web.HTTPError(404)
            p=h.BASE/'static'/path
        if not p.is_file():raise web.HTTPError(404)
        self.set_header('Content-Type',mimetypes.guess_type(str(p))[0] or 'application/octet-stream')
        self.finish(p.read_bytes())

class API(Base):
    async def post(self,op):
        global secret
        try:
            if op=='upload':
                self.auth()
                rel=self.get_query_argument('path')
                f=h.safe(h.PROJECT,rel)
                if not f.parent.is_dir():raise ValueError('目录不存在')
                with f.open('xb') as dest:dest.write(self.request.body)
                h.record('上传 '+f.name)
                return self.finish({'ok':True})
            if len(self.request.body)>(400000 if op=='editor' else 4096):raise ValueError('请求过长')
            data=json.loads(self.request.body)
            if not isinstance(data,dict):raise ValueError('无效参数')
            ip=self.request.remote_ip
            if op=='login':
                q,now=attempts(ip)
                if data.get('user')!='admin' or not secrets.compare_digest(str(data.get('password','')).encode(),secret.encode()):
                    q.append(now);raise ValueError('账号或密码错误')
                q.clear()
                sid=secrets.token_urlsafe(32)
                sessions[sid]=dict(time=now,ip=ip)
                self.set_cookie('__Host-mini',sid,path='/',secure=True,httponly=True,samesite='Strict')
                h.record('登录 '+ip)
                return self.finish({'ok':True})
            initial=secret==DEFAULT_PASSWORD
            s=self.auth(op not in ('state','history') and not (op=='work' and data.get('action')=='list'),
                        preview=op in ('state','history','logout','touch','password'))
            if initial and op=='password' and ip!=LOCAL:raise ValueError('请在手机本机完成首次改密')
            if op in ('work','editor'):
                fn=workloads.manage if op=='work' else workloads.editor
                return self.finish({'data':await asyncio.to_thread(fn,data)})
            name=data.get('name','')
            if not isinstance(name,str):raise ValueError('名称错误')
            if op=='logout':
                sessions.pop(self.get_cookie('__Host-mini'),None)
                self.clear_cookie('__Host-mini',secure=True,path='/')
                expire()
                return self.finish({'ok':True})
            if op=='state':
                info=dict(h.state(),tls=fingerprint,initial=initial,local=ip==LOCAL)
                if initial:
                    info.update(events=[],managed=[],job={'state':'idle','lines':[]},pids={k:bool(v) for k,v in info['pids'].items()})
                return self.finish(info)
            if op=='history':return self.finish({'data':list(h.history)})
            if op=='touch':return self.finish({'ok':True})
            if op=='password':
                new=data.get('new')
                if new==DEFAULT_PASSWORD:raise ValueError('请设置个人密码，不可使用出厂密码')
                if not isinstance(new,str) or not 12<=len(new)<=64 or new!=new.strip():raise ValueError('新密码长度需为 12 到 64 个字符，首尾不能有空白')
                q,now=attempts(ip)
                if not secrets.compare_digest(str(data.get('old','')).encode(),secret.encode()):
                    q.append(now);raise ValueError('当前密码不正确')
                q.clear()
                tmp=h.PRIVATE/'password.tmp'
                tmp.write_text(new+'\n');tmp.replace(h.PRIVATE/'password')
                secret=new
                sessions.clear()
                sessions[self.get_cookie('__Host-mini')]=s
                expire()
                h.record('修改面板密码')
                return self.finish({'ok':True})
            if op=='vnc':
                if name not in h.DESKS or not h.pid(name):raise ValueError('请先启动桌面')
                return self.finish({'password':(h.ROOT/'root/.vnc/mini.secret').read_text().strip()})
            if op=='control':
                result=await asyncio.to_thread(h.control,name,data.get('op'))
            elif op in ('mkdir','rename','delete'):
                result=await asyncio.to_thread(h.edit,op,name,data.get('to',''))
            elif op=='remove':
                result=await asyncio.to_thread(h.remove,name)
            elif op in h.OPS:
                if op in ('manual','update'):name='apt'
                proof='none'
                if op in ('install','uninstall'):
                    plan=s.pop('plan',None)
                    if not plan or plan[0]!=name or time.monotonic()>plan[1] or plan[2]!=data.get('id') or op!=plan[4]:
                        raise ValueError('请重新预览安装计划')
                    proof=plan[3]
                result=await asyncio.to_thread(h.package,op,name,proof)
                if op in ('preview','unplan'):
                    result['id']=secrets.token_hex(16)
                    s['plan']=(name,time.monotonic()+600,result['id'],result.pop('hash'),'install' if op=='preview' else 'uninstall')
            elif op in ('files','backups'):
                result=await asyncio.to_thread(h.listing,h.PROJECT if op=='files' else h.BACKUPS,name if op=='files' else '')
            elif op in ('backup','restore'):
                if op=='restore' and not name:raise ValueError('未选择备份')
                result=await asyncio.to_thread(h.backup,name if op=='restore' else None)
            else:raise web.HTTPError(404)
            self.finish({'data':result})
        except FileExistsError:self.set_status(409);self.finish({'error':'同名文件已经存在，不会覆盖'})
        except FileNotFoundError:self.set_status(404);self.finish({'error':'文件不存在，请刷新列表'})
        except (ValueError,OSError,subprocess.SubprocessError) as e:
            self.set_status(409);self.finish({'error':str(e)[:500]})
    async def get(self,op):
        self.auth()
        if op not in ('file','archive'): raise web.HTTPError(404)
        p=h.safe(h.PROJECT if op=='file' else h.BACKUPS,self.get_query_argument('path'))
        if not p.is_file() or (op=='archive' and p.suffix!='.zip'):raise web.HTTPError(404)
        self.set_header('Content-Type','application/octet-stream')
        self.set_header('Content-Disposition',"attachment; filename*=UTF-8''"+urllib.parse.quote(p.name))
        with p.open('rb') as f:
            while chunk:=f.read(128*1024):
                self.write(chunk)
                await self.flush()

class Stream(websocket.WebSocketHandler):
    def select_subprotocol(self,protocols):return 'binary' if 'binary' in protocols else None
    def check_origin(self,value):return origin(self.request)
    def prepare(self):
        if secret==DEFAULT_PASSWORD or not permitted(self.request) or not origin(self.request) or not authorized(self,True):raise web.HTTPError(403)
    async def open(self,name):
        self.set_nodelay(True)
        self.name=name
        sockets.add(self)
        if name=='term':
            self.master,slave=pty.openpty()
            try:
                fcntl.ioctl(slave,termios.TIOCSWINSZ,struct.pack('HHHH',24,80,0,0))
                self.proc=subprocess.Popen(h.UB+['python3','-c',h.SHELL],stdin=slave,stdout=slave,stderr=slave,
                    start_new_session=True,env={**os.environ,'TERM':'xterm-256color'})
            finally:os.close(slave)
            os.set_blocking(self.master,False)
            asyncio.get_running_loop().add_reader(self.master,self.read_term)
            h.record('终端会话 '+self.request.remote_ip)
        else:
            try:
                self.reader,self.writer=await asyncio.open_connection(LOCAL,h.DESKS[name][1])
                self.task=asyncio.create_task(self.pump())
            except OSError:self.close()
    def read_term(self):
        try:
            data=os.read(self.master,16384)
            if not data:return self.close()
            self.write_message(data,binary=True)
        except BlockingIOError:pass
        except (OSError,websocket.WebSocketClosedError):self.close()
    async def pump(self):
        try:
            while chunk:=await self.reader.read(65536):
                await self.write_message(chunk,binary=True)
        except (OSError,websocket.WebSocketClosedError):pass
        finally:self.close()
    async def on_message(self,msg):
        if not authorized(self,self.name=='term'):return self.close()
        if self.name=='term':
            if not isinstance(msg,str):return
            if msg.startswith('R'):
                rows,cols=map(int,msg[1:].split(','))
                if 1<=rows<=300 and 1<=cols<=500:
                    fcntl.ioctl(self.master,termios.TIOCSWINSZ,struct.pack('HHHH',rows,cols,0,0))
                    self.proc.send_signal(signal.SIGWINCH)
            elif msg.startswith('D'):
                data=msg[1:].encode()
                while data:
                    try:data=data[os.write(self.master,data):]
                    except BlockingIOError:await asyncio.sleep(.01)
        elif isinstance(msg,bytes):
            if len(msg)<1024:authorized(self,True)
            self.writer.write(msg)
            await self.writer.drain()
    def on_close(self):
        sockets.discard(self)
        if hasattr(self,'master'):
            asyncio.get_running_loop().remove_reader(self.master)
            os.close(self.master)
            if hasattr(self,'proc'):
                if self.proc.poll() is None:self.proc.terminate()
                asyncio.create_task(asyncio.to_thread(self.proc.wait))
        if hasattr(self,'writer'):self.writer.close()
        if hasattr(self,'task'):self.task.cancel()

def expire():
    for sid,s in list(sessions.items()):
        if time.monotonic()-s['time']>1800:sessions.pop(sid,None)
    for ws in list(sockets):
        if not authorized(ws):ws.close()

async def main():
    tls=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.minimum_version=ssl.TLSVersion.TLSv1_2
    tls.load_cert_chain(h.PRIVATE/'server.pem',h.PRIVATE/'key.pem')
    app=web.Application([(r'/api/([a-z]+)',API),(r'/ws/(term|gpu|gnome)',Stream),(r'/(.*)',Page)],
                        websocket_max_message_size=1048576,websocket_ping_interval=25)
    make=lambda:httpserver.HTTPServer(app,ssl_options=tls,max_body_size=32*1024**2)
    make().listen(PORT,address=LOCAL)
    # A Wi-Fi reconnect leaves the LAN listener alive but unusable, so it is self-tested and rebound.
    lan=make()
    (h.PRIVATE/'panel.pid').write_text(str(os.getpid()))
    def stop():
        workloads.shutdown()
        (h.PRIVATE/'panel.pid').unlink(missing_ok=True)
        os._exit(0)
    for sig in (signal.SIGTERM,signal.SIGINT):asyncio.get_running_loop().add_signal_handler(sig,stop)
    threading.Thread(target=workloads.loop,daemon=True).start()
    bound=False
    while True:
        if bound:
            try:
                # Detect an address change without making an incomplete TLS handshake.
                with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as probe:
                    probe.bind((h.LAN,0))
            except OSError:
                lan.stop();lan=make();bound=False
        if not bound:
            try:
                lan.listen(PORT,address=h.LAN)
                bound=True
                h.record('面板已启动')
            except OSError:pass
        expire()
        await asyncio.sleep(15)
if __name__=='__main__':asyncio.run(main())
