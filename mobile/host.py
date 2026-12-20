import hashlib, json, os, re, secrets, shutil, signal, subprocess as sp, sys, threading, time, zipfile
from collections import deque
from contextlib import contextmanager
from pathlib import Path

HOME=Path.home()
BASE=Path(__file__).resolve().parent
PRIVATE=BASE/'private'
ROOT=Path(os.environ['PREFIX'])/'var/lib/proot-distro/containers/ubuntu/rootfs'
PROJECT=ROOT/'root/projects'
BACKUPS=HOME/'mini-backups'
BACKUPS.mkdir(mode=0o700,exist_ok=True)
UB=['proot-distro','login','ubuntu','--']
# PRoot forks the traced process, so the shell must become a session leader before it can own the terminal.
SHELL="import os;os.login_tty(os.open(os.ttyname(0),os.O_RDWR));os.execvp('bash',['bash','-i'])"
DESKS={'gnome':(3,5903,'mini-gnome'),'gpu':(4,5904,'mini-gpu')}
SERVICES={'usb':('.ssh/mini.pid',b'/.ssh/mini.conf'),'wifi':('.ssh/wifi.pid',b'/.ssh/wifi.conf'),
          'virgl':('mini-virgl-service.pid',b'virgl_test_server_android --socket-path')}
OPS=('search','preview','installed','manual','install','update','unplan','uninstall')
PKG='[a-z0-9][a-z0-9.+-]{1,99}'
LAN='@PHONE@'
events=deque(maxlen=50)
job={'state':'idle','lines':[]}
lock=threading.Lock()
def record(name):
    events.appendleft([time.strftime('%m-%d %H:%M:%S'),name])
    log=PRIVATE/'events.jsonl'
    if log.exists() and log.stat().st_size>256000: log.replace(PRIVATE/'events.old')
    with log.open('a') as f: f.write(json.dumps(events[0],ensure_ascii=False)+'\n')
if (PRIVATE/'events.jsonl').exists():
    with (PRIVATE/'events.jsonl').open() as f:
        for line in deque(f,maxlen=50):
            try: events.appendleft(json.loads(line))
            except ValueError: pass
@contextmanager
def exclusive():
    if not lock.acquire(False): raise ValueError('另一个管理任务正在进行')
    try: yield
    finally: lock.release()

# Android hides /proc/stat and the battery directory from apps. These are the readings an app can still take:
# CPU time of every process of this account, thermal zones and per-core frequency.
HZ=os.sysconf('SC_CLK_TCK');CORES=os.cpu_count()
history=deque(maxlen=720)
_ticks=[0,{}]
_zone={}
def read(path):
    try:return Path(path).read_text().strip()
    except OSError:return ''
def number(text):
    try:return int(text)
    except ValueError:return None
def meminfo():
    out={}
    for line in read('/proc/meminfo').splitlines():
        if line.startswith(('MemTotal:','MemAvailable:')):out[line.split(':')[0]]=int(line.split()[1])
    return out
def temperature(kind):
    value=read(_zone[kind]/'temp') if kind in _zone else ''
    if not value:
        for z in Path('/sys/class/thermal').glob('thermal_zone*'):
            if read(z/'type')==kind:_zone[kind]=z;value=read(z/'temp');break
    try:v=float(value)
    except ValueError:return None
    return round(v/1000,1) if abs(v)>1000 else round(v,1)
def charge():
    for key in ('Battery','battery','BAT0'):
        status=read('/sys/class/power_supply/'+key+'/status')
        if status:return status
    return None
def sample():
    boot=time.clock_gettime(time.CLOCK_BOOTTIME);ticks={}
    for e in os.scandir('/proc'):
        if not e.name.isdigit():continue
        try:
            with open(e.path+'/stat','rb') as f:rows=f.read().rpartition(b')')[2].split()
            if e.stat().st_uid==os.getuid():ticks[(e.name,rows[19])]=int(rows[11])+int(rows[12])
        except (OSError,IndexError,ValueError):pass
    shared=ticks.keys()&_ticks[1].keys()
    spent=sum(max(0,ticks[p]-_ticks[1][p]) for p in shared)
    cpu=round(min(100,100*spent/HZ/CORES/(boot-_ticks[0])),1) if shared else None
    _ticks[0],_ticks[1]=boot,ticks
    mem=meminfo()
    return dict(t=int(time.time()),cpu=cpu,mem=round(100*(1-mem['MemAvailable']/mem['MemTotal']),1),
        used=(mem['MemTotal']-mem['MemAvailable'])//1024,free=shutil.disk_usage(HOME).free//1048576,
        soc=temperature('soc_thermal'),bat=temperature('Battery') or temperature('bat_raw_temp'),charge=charge(),
        hz=[n//1000 if n else None for n in (number(read(f'/sys/devices/system/cpu/cpu{i}/cpufreq/scaling_cur_freq')) for i in range(CORES))])
def monitor():
    while True:
        try:history.append(sample())
        except Exception:
            import logging
            logging.exception('sample failed')
        time.sleep(5)
threading.Thread(target=monitor,daemon=True).start()

def pid(name):
    if name in DESKS:
        n,port,_=DESKS[name]
        path=ROOT/f'tmp/.X{n}-lock'
        needle=f'Xtigervnc :{n} '.encode()
    else:
        f,needle=SERVICES[name];path=HOME/f
    try:
        p=int(path.read_text().strip())
        if p>1 and needle in Path(f'/proc/{p}/cmdline').read_bytes().replace(b'\0',b' '): return p
    except (OSError,ValueError): pass
    return None

def state():
    return dict(ram=meminfo()['MemTotal']//1024,disk=shutil.disk_usage(HOME).total//1048576,
        uptime=int(time.clock_gettime(time.CLOCK_BOOTTIME)),pids={k:pid(k) for k in [*DESKS,*SERVICES]},
        events=list(events),job=job,busy=lock.locked(),address=LAN,now=history[-1] if history else None,
        managed=managed(),cores=CORES,
        boot=(HOME/'.termux/boot/20-minipanel').is_file())
def control(name,op):
    if name not in DESKS and name not in SERVICES or op not in ('start','stop'):raise ValueError('服务无效')
    with exclusive():
        p=pid(name)
        if op=='stop':
            if name=='usb': raise ValueError('保留 USB 恢复入口')
            if name=='virgl' and pid('gpu'): raise ValueError('请先退出 GPU 桌面')
            if name=='virgl' and p:sp.run([str(HOME/'start-gpu'),'stop'],check=True,timeout=10)
            elif p and pid(name)==p: os.kill(p,signal.SIGTERM)
        elif not p:
            def start(k):
                script=HOME/('start-gpu' if k=='virgl' else 'start-'+k)
                sp.run([str(script)],stdin=sp.DEVNULL,stdout=sp.DEVNULL,stderr=sp.DEVNULL,timeout=15,check=True)
            if name in DESKS:
                if name=='gpu' and not pid('virgl'): start('virgl')
                with (PRIVATE/(name+'.log')).open('w') as f:
                    child=sp.Popen(UB+['/root/'+DESKS[name][2]],stdin=sp.DEVNULL,stdout=f,stderr=f,start_new_session=True)
                threading.Thread(target=child.wait,daemon=True).start()
            else: start(name)
        for _ in range(30):
            time.sleep(.4)
            if bool(pid(name))==(op=='start'):
                record(('启动 ' if op=='start' else '停止 ')+name)
                return {}
        raise ValueError('服务未达到目标状态，请查看 Termux 日志')

def managed():
    return read(PRIVATE/'managed.txt').split()
def package(op,name,proof='none'):
    names=name.split(',') if op=='installed' else [name]
    if op not in OPS or not isinstance(name,str) or len(names)>48 or not all(re.fullmatch(PKG,p) for p in names):
        raise ValueError('请输入有效的 Ubuntu 包名，至少两个字符')
    argv=UB+['python3','-u','-',op,name,proof]
    with (BASE/'apt_task.py').open('rb') as script:
        if op in ('unplan','uninstall') and name not in managed():raise ValueError('仅允许卸载由面板安装的软件')
        if op in ('search','preview','installed','manual','unplan'):
            with exclusive():
                r=sp.run(argv,stdin=script,capture_output=True,timeout=150,text=True)
                if r.returncode:raise ValueError(r.stderr[-400:] or '无法取得包信息')
                return json.loads(r.stdout)
        if not lock.acquire(False): raise ValueError('已有管理任务在运行')
        try:
            child=sp.Popen(argv,stdin=script,stdout=sp.PIPE,stderr=sp.STDOUT,text=True,errors='replace')
        except Exception:
            lock.release();raise
    title={'install':'安装 '+name,'uninstall':'卸载 '+name,'update':'更新软件索引'}[op]
    job.update(state='running',title=title,lines=['任务已开始'])
    def follow():
        try:
            for line in child.stdout:
                if line.strip(): job['lines']=(job['lines']+[line.strip()[:350]])[-18:]
            job['state']='failed' if child.wait() else 'done'
            if not child.returncode and op!='update':
                pkgs=set(managed())
                if op=='install':pkgs.add(name)
                else:pkgs.discard(name)
                (PRIVATE/'managed.txt').write_text('\n'.join(sorted(pkgs)))
            record(title+(' 失败' if child.returncode else ' 完成'))
        finally:lock.release()
    threading.Thread(target=follow,daemon=True).start()
    return dict(job)

def leaf(name):
    return isinstance(name,str) and name not in ('','.','..') and len(name.encode())<=255 and not set('/\0')&set(name)
def edit(op,name,to=''):
    with exclusive():
        if op=='mkdir':
            head,_,tail=name.rpartition('/')
            if not leaf(tail):raise ValueError('名称不能为空，也不能包含 /')
            p=safe(PROJECT,head)/tail
            if p.exists() or p.is_symlink():raise FileExistsError
            p.mkdir();record('新建目录 '+name);return
        p=safe(PROJECT,name)
        if p==PROJECT:raise ValueError('禁止删除或重命名项目根目录')
        if op=='delete':
            if not p.exists():raise FileNotFoundError
            shutil.rmtree(p) if p.is_dir() else p.unlink()
            record('删除 '+name);return
        if not leaf(to):raise ValueError('名称不能为空，也不能包含 /')
        q=p.parent/to
        if p==q or q.exists() or q.is_symlink():raise FileExistsError
        p.rename(q);record('重命名 '+name+' → '+to)
def remove(name):
    with exclusive():
        if not re.fullmatch(r'projects-[0-9a-f-]+\.zip',name):raise ValueError('请选择面板生成的备份')
        safe(BACKUPS,name).unlink();record('删除备份 '+name)

def safe(base,rel):
    if not isinstance(rel,str) or len(rel)>1024 or '\0' in rel or rel.startswith('/') or '..' in rel.split('/'):
        raise ValueError('无效路径')
    p=base
    for item in Path(rel).parts:
        p=p/item
        if p.is_symlink():raise ValueError('不跟随符号链接')
    if not p.resolve().is_relative_to(base.resolve()):raise ValueError('路径越界')
    return p

def listing(base,rel):
    d=safe(base,rel)
    rows=[]
    for f in d.iterdir():
        if f.is_symlink() or not (f.is_dir() or f.is_file()):continue
        if base==BACKUPS and f.suffix!='.zip':continue
        rows.append(dict(name=f.name,dir=f.is_dir(),size=f.stat().st_size,mtime=time.strftime('%Y-%m-%d %H:%M',time.localtime(f.stat().st_mtime))))
        if len(rows)>2000:raise ValueError('目录超过 2000 项，请使用终端')
    return sorted(rows,key=lambda r:not r['dir'] if base==PROJECT else r['name'],reverse=base==BACKUPS)

def backup(name=None):
    with exclusive():
        tag=time.strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(2)
        if name:
            if not re.fullmatch(r'projects-[0-9a-f-]+\.zip',name):raise ValueError('请选择面板生成的备份')
            src=safe(BACKUPS,name)
            dest=PROJECT/('restored-'+tag)
            with zipfile.ZipFile(src) as z:
                if sum(i.file_size for i in z.infolist())>2*1024**3 or z.testzip():raise ValueError('备份校验失败或超过 2 GiB')
                dest.mkdir()
                for i in z.infolist():
                    target=safe(dest,i.filename)
                    if i.is_dir(): target.mkdir(parents=True,exist_ok=True);continue
                    target.parent.mkdir(parents=True,exist_ok=True)
                    with z.open(i) as f,target.open('xb') as out:shutil.copyfileobj(f,out)
                    target.chmod(0o600 | ((i.external_attr>>16)&0o100))
            record('已还原到 '+dest.name)
            return {'message':'还原到项目目录下的 '+dest.name}
        tmp=BACKUPS/('projects-'+tag+'.part')
        total=0
        try:
            with zipfile.ZipFile(tmp,'x',zipfile.ZIP_DEFLATED,compresslevel=1) as z:
                for p in PROJECT.rglob('*'):
                    if p.is_symlink() or not (p.is_file() or p.is_dir()):continue
                    if p.is_file():total+=p.stat().st_size
                    if total>2*1024**3:raise ValueError('项目超过 2 GiB，请改用终端备份')
                    z.write(p,p.relative_to(PROJECT))
            with zipfile.ZipFile(tmp) as z:
                if z.testzip():raise ValueError('备份校验失败')
            tmp.rename(tmp.with_suffix('.zip'))
        finally:tmp.unlink(missing_ok=True)
        record('项目备份校验通过')
        return {'message':'项目已备份并校验'}
