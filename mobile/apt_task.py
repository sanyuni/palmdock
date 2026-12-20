"""Run inside Ubuntu. Package names are literal and never reach a shell."""
import sys, subprocess as sp, re, os, json, hashlib
os.environ.update(LC_ALL="C", DEBIAN_FRONTEND="noninteractive",TERM="dumb")
op,name,expected=sys.argv[1:]
valid=re.compile(r"[a-z0-9][a-z0-9.+-]{1,99}")
names=name.split(',')
if any(not valid.fullmatch(n) for n in names): sys.exit('无效包名')
def capture(*args):
    result=sp.run(args,stdin=sp.DEVNULL,capture_output=True,text=True)
    if result.returncode: sys.exit(result.stderr.strip()[-500:] or '无法解析软件包')
    return result.stdout
def installed():
    rows=capture('dpkg-query','-W','-f=$'+'{Package} $'+'{db:Status-Status} $'+'{Version}\\n')
    return {r[0]:r[2] for line in rows.splitlines() if len(r:=line.split())==3 and r[1]=='installed'}
def search():
    versions=installed()
    names=set(capture('apt-cache','pkgnames').splitlines())|set(versions)
    hits=sorted((n for n in names if name in n and valid.fullmatch(n)),key=lambda n:(not n.startswith(name),len(n),n))
    return [[n,versions.get(n)] for n in hits[:24]]
flags=['apt-get','--no-install-recommends','--no-remove','--no-upgrade','-y','-o','Dpkg::Use-Pty=0','-o','Acquire::Retries=2','-o','Acquire::http::Timeout=30']
def plan():
    if name in installed(): sys.exit('已安装，请刷新搜索结果')
    info=capture('apt-cache','--no-all-versions','show',name)
    def field(key):
        match=re.search('^'+key+': (.+)$',info,re.M)
        return match[1] if match else ''
    version=field('Version')
    if field('Package')!=name or not version or field('Architecture') not in ('arm64','all'):
        sys.exit('请选择有 ARM64 或通用版本的实际软件包')
    report=capture(*flags,'--print-uris','install',name+'='+version)
    m=re.search(r'^0 upgraded, (\d+) newly installed, 0 to remove and \d+ not upgraded\.$',report,re.M)
    if not m or 'not fully installed or removed' in report: sys.exit('计划涉及升级、卸载或上次安装未完成，请在终端核对')
    deps=report.partition('The following NEW packages will be installed:\n')[2].split('\n0 upgraded,')[0].split()
    if name not in deps or len(deps)!=int(m[1]): sys.exit('无法核对依赖清单，已停止')
    size=re.search(r'Need to get (.+?) of archives',report)
    disk=re.search(r'After this operation, (.+?) of additional disk space',report)
    data=dict(name=name,version=version,description=field('Description'),packages=deps,download=size[1] if size else '—',disk=disk[1] if disk else '—')
    data['hash']=hashlib.sha256(json.dumps(data,sort_keys=True).encode()).hexdigest()
    return data
def removal():
    version=installed().get(name)
    if not version:sys.exit('该软件未安装')
    report=capture('apt-get','--no-auto-remove','-s','remove',name)
    if re.findall(r'^Remv (\S+)',report,re.M)!=[name] or re.search(r'^(Inst|Conf) ',report,re.M):
        sys.exit('卸载将影响其他软件，已拒绝')
    return dict(name=name,version=version,hash=hashlib.sha256((name+':'+version).encode()).hexdigest())
if op=='unplan':print(json.dumps(removal()))
elif op=='uninstall':
    if removal()['hash']!=expected:sys.exit('计划已变更，请重新确认')
    if sp.call(['apt-get','--no-auto-remove','-y','remove',name],stdin=sp.DEVNULL) or name in installed():sys.exit('卸载失败')
    print('卸载已验证 '+name)
elif op=='search': print(json.dumps(search()))
elif op=='preview': print(json.dumps(plan()))
elif op=='installed':
    done=installed();print(json.dumps({n:done[n] for n in names if n in done}))
elif op=='manual':
    chosen=set(capture('apt-mark','showmanual').splitlines())
    print(json.dumps(sorted((n,v) for n,v in installed().items() if n in chosen)))
elif op=='install':
    print('正在核对版本和依赖…')
    target=plan()
    if target['hash']!=expected: sys.exit('计划有变，请重新预览')
    code=sp.call([*flags,'install',name+'='+target['version']],stdin=sp.DEVNULL)
    if code: sys.exit(code)
    if installed().get(name)!=target['version']: sys.exit('dpkg 验证未通过')
    print('安装已验证 '+name+' '+target['version'])
elif op=='update':
    sys.exit(sp.call(['apt-get','-o','APT::Update::Error-Mode=any','update'],stdin=sp.DEVNULL))
else: sys.exit('不支持的操作')
