'use strict'
const $=s=>document.querySelector(s), main=$('main'), login=$('#login'), shell=$('#shell')
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>'&#'+c.charCodeAt(0)+';')
const pages={home:'主机总览',store:'应用商店',files:'文件管理',term:'Web 终端',desk:'远程桌面',services:'服务管理',backup:'备份恢复',sites:'网站管理',center:'应用中心',guard:'进程守护',database:'数据库',settings:'系统设置'}
const icons=['M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z','M3 8h18l-2 13H5zM8 8V6a4 4 0 018 0v2','M2 5h8l2 3h10v12H2z','M2 4h20v16H2zM6 9l3 3-3 3m6 0h5','M2 3h20v14H2zM12 17v4m-5 0h10','M3 3h18v7H3zM3 14h18v7H3zM6 6h3M6 17h3','M3 12a9 9 0 119 9M3 6v6h6m3-5v6l4 2','M2 4h20v16H2zM2 9h20M6 6h1','M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM17 14v6m-3-3h6','M12 2L3 6v6q1 6 9 10 8-4 9-10V6zM8 12l3 3 5-6','M3 5a9 3 0 0018 0a9 3 0 00-18 0v14a9 3 0 0018 0V5M3 12a9 3 0 0018 0','M3 7h5m5 0h8M3 17h10m5 0h3M8 4h5v6H8zM13 14h5v6h-5z']
$('nav').innerHTML=Object.keys(pages).map((k,i)=>'<a href="#'+k+'"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round"><path d="'+icons[i]+'"/></svg>'+pages[k]+'</a>').join('')
let state,page,cleanup,dir='',timer,polling=false
function toast(msg){clearTimeout(timer);$('output').hidden=false;$('output').textContent=msg;timer=setTimeout(()=>$('output').hidden=true,5000)}
function run(fn){return (...args)=>Promise.resolve().then(()=>fn(...args)).catch(e=>toast(e.message))}
function ask(title,msg){const d=$('dialog');$('dialog h2').textContent=title;$('dialog p').textContent=msg;d.returnValue='';d.showModal();return new Promise(r=>d.onclose=()=>r(d.returnValue==='ok'))}
async function api(op,p={},file){
 const res=await fetch('/api/'+op,{method:'POST',headers:{'X-Mini':'1','Content-Type':file?'application/octet-stream':'application/json'},body:file||JSON.stringify(p)})
 if(res.status===401){reset();throw Error('请登录')}
 if(res.status===429)throw Error('尝试次数过多，请在 5 分钟后重试')
 const v=await res.json().catch(()=>({error:'请求失败 '+res.status}))
 if(!res.ok||v.error)throw Error(v.error||res.status)
 return 'data' in v?v.data:v
}
function reset(){cleanup?.();cleanup=null;state=null;dir='';shell.hidden=true;login.hidden=false;main.replaceChildren();$('dialog').close()}
login.onsubmit=run(async e=>{await api('login',Object.fromEntries(new FormData(login)));login.reset();await poll()})
document.addEventListener('submit',e=>{if(!e.target.closest('dialog'))e.preventDefault()},true)
$('#logout').onclick=run(async()=>{await api('logout');reset()})
$('#menu').onclick=()=>$('aside').classList.toggle('open')
$('nav').onclick=()=>$('aside').classList.remove('open')
function theme(d){document.documentElement.classList.toggle('dark',d);$('#theme').textContent=d?'浅色':'深色';localStorage.theme=d?'dark':'light'}
theme(localStorage.theme==='dark')
$('#theme').onclick=()=>theme(localStorage.theme!=='dark')
const names={gpu:'GNOME · GPU',gnome:'GNOME · CPU',virgl:'VirGL 图形服务',wifi:'SSH · 无线网络',usb:'SSH · USB'}
function services(short=false){
 return Object.keys(names).filter(k=>page!=='desk'||['gpu','gnome'].includes(k)).map(k=>{
 const pid=state.pids[k],desk=['gpu','gnome'].includes(k)
 return '<div class="row line"><strong>'+names[k]+'</strong><span class="push '+(pid?'good':'')+'">'+(pid?'● '+(short?'运行中':'PID '+pid):'已停止')+'</span>'+(short?'':(pid&&desk?'<a class="btn primary" target="_blank" rel="noopener" href="/viewer.html?desk='+k+'">进入桌面</a>':'')+(pid&&(k==='usb'||k==='virgl'&&state.pids.gpu)?'':'<button data-service="'+k+'">'+(pid?'停止':'启动')+'</button>'))+'</div>'
 }).join('')
}
const gb=n=>(n/1024).toFixed(1)+' GiB',temp=n=>n==null?'不可用':n+' °C'
async function dashboard(){
 const n=state.now;if(!n)return
 const data=await api('history');if(page!=='home'||!state)return
 const alerts=[]
 if(n.free<2048)alerts.push('可用空间不足 2 GiB')
 if(n.mem>=90)alerts.push('整机内存占用超过 90%')
 if(n.soc>=75)alerts.push('芯片温度达到 75°C')
 if(n.bat>=42)alerts.push('电池温度达到 42°C')
 if(state.job.state==='failed')alerts.push('上次软件任务失败')
 const series=(key,color)=>'<polyline fill="none" stroke="'+color+'" stroke-width="2.6" vector-effect="non-scaling-stroke" points="'+data.map((x,i)=>x[key]==null?'':(i*600/Math.max(data.length-1,1))+','+(202-2*x[key])).join(' ')+'"/>'
 const time=x=>new Date(x.t*1000).toLocaleTimeString()
 main.innerHTML=(alerts.length?'<section class="danger">'+alerts.join('　·　')+'</section>':'')+'<div class="hero"><b>PALMDOCK　 /　 ARM64</b><h2>Android ARM64</h2><small>Ubuntu 24.04 LTS　 ·　'+esc(state.address)+'　 ·　已运行 '+Math.floor(state.uptime/3600)+' 小时 '+Math.floor(state.uptime%3600/60)+' 分</small></div><div class="metrics">'+[
 ['CPU · Termux',n.cpu==null?'采样中':n.cpu+'%',state.cores+' 核总算力占比','#f37538'],['内存 · 整机',n.mem+'%',gb(n.used)+' / '+gb(state.ram),'#427aea'],['存储 · 可用',gb(n.free),'共 '+gb(state.disk),'#14ad95'],['芯片温度',temp(n.soc),'电池 '+temp(n.bat),'#c49c46']
 ].map(a=>'<section style="--t:'+a[3]+'">'+a[0]+'<strong>'+a[1]+'</strong><small>'+a[2]+'</small></section>').join('')+'</div><div class="split"><section><h3>资源趋势　<small>每 5 秒采样 · 最近一小时内</small></h3><span style="color:#ec7338">● CPU</span>　<span style="color:#427aea">● 内存</span><div class="row"><small>100%<br><br><br><br><br>50%<br><br><br><br><br>0%</small><svg style="flex:1;min-width:0" height="214" viewBox="0 0 600 204" preserveAspectRatio="none"><path d="M0 2H600M0 52H600M0 102H600M0 152H600M0 202H600" stroke="var(--line)"/>'+series('cpu','#ec7338')+series('mem','#427aea')+'</svg></div><div class="row"><small>'+time(data[0]||n)+'</small><small class="push">'+time(data.at(-1)||n)+'</small></div></section><section><h3>服务状态</h3>'+services(true)+'<a href="#services">管理服务 →</a></section></div><section><h3>最近活动</h3>'+state.events.slice(0,10).map(x=>'<div class="row line"><small>'+esc(x[0])+'</small>'+esc(x[1])+'</div>').join('')+'</section>'
}

const catalog={htop:'交互式进程监控',tree:'目录树浏览',git:'版本控制',tmux:'终端会话管理',ncdu:'磁盘空间分析',ripgrep:'文本搜索',jq:'JSON 处理',neovim:'代码编辑器',btop:'主机资源监控'}
function job(){
 const j=state.job
 $('#job').hidden=j.state==='idle'
 $('#job').textContent=j.title+' · '+({running:'执行中',done:'完成',failed:'失败'})[j.state]+'\n'+j.lines.join('\n')
}
async function apps(mode='featured'){
 const area=$('#apps')
 area.textContent='正在读取 Ubuntu 软件列表…'
 try{
 const list=mode==='featured'?Object.entries(await api('installed',{name:Object.keys(catalog).join(',')})):await api(mode,{name:$('#query').value.trim()})
 const rows=mode==='featured'?Object.keys(catalog).map(k=>[k,Object.fromEntries(list)[k]]):list
 area.innerHTML=rows.map(([k,v])=>'<section><h3>'+esc(k)+'</h3><p>'+esc(catalog[k]||'Ubuntu 软件包')+'</p>'+(v?'<small class="good">已安装 '+esc(v)+'</small> ':'')+(!v||state.managed.includes(k)?'<button data-plan="'+esc(k)+'" class="'+(v?'danger':'primary')+'" data-remove="'+!!v+'">'+(v?'卸载':'安装')+'</button>':'')+'</section>').join('')||'没有匹配的软件包'
 }catch(e){area.textContent=e.message}
}
function store(){
 main.innerHTML='<section><form class="row" id="search"><input id="query" placeholder="输入 Ubuntu 包名" required minlength="2"><button class="primary">搜索</button><button type="button" data-list="featured">精选</button><button type="button" data-list="manual">手动安装列表</button><button type="button" id="update" class="push">刷新软件索引</button></form></section><pre id="job"></pre><div class="grid" id="apps"></div>'
 $('#search').onsubmit=run(()=>apps('search'));job();if(state.job.state!=='running')apps()
}
const path=k=>dir?dir+'/'+k:k
async function files(){
 const archive=page==='backup',parent=dir
 main.innerHTML='<section><div class="row">'+(archive?'<strong>项目 ZIP 快照</strong><button id="save" class="primary push">创建备份</button>':'<button id="up">上一级</button><strong>/root/projects/'+esc(dir)+'</strong><button class="push" id="mkdir">新建目录</button><label class="btn primary">上传文件<input hidden id="upload" type="file"></label>')+'</div><small>'+(archive?'仅备份项目目录，恢复到新子目录，保留原文件。':'单文件最多 32 MiB，同名文件不会覆盖。')+'</small><div id="entries">读取中…</div></section>'
 const el=$('#entries')
 if(archive){
 const info=await work('list')
 el.insertAdjacentHTML('beforebegin','<p>自动备份　<select id="interval"><option value="0">关闭</option><option value="24">每 24 小时</option><option value="168">每 7 天</option></select>　保留全部快照，请定期检查空间。</p>')
 const option=el.parentElement.querySelector('select')
 option.value=info.interval
 option.onchange=run(async()=>{await work('schedule','',{hours:Number(option.value)});toast('计划已保存')})
 }
 if(!archive)$('#upload').onchange=run(async e=>{const f=e.target.files[0];if(!f)return;if(f.size>33554432)throw Error('文件超过 32 MiB');await api('upload?path='+encodeURIComponent(path(f.name)),{},f);await files()})
 const list=await api(archive?'backups':'files',{name:archive?'':parent})
 el.innerHTML=list.map(f=>{
 const k=esc(f.name),link='/api/'+(archive?'archive':'file')+'?path='+encodeURIComponent(archive?f.name:path(f.name))
 return '<div class="row line">'+(f.dir?'<button data-open="'+k+'">▸ '+k+'</button>':'<a href="'+link+'" download>'+k+' ↓</a>')+'<small>'+(f.dir?'':(f.size/1024).toFixed(1)+' KiB · ')+esc(f.mtime)+'</small><span class="push"></span>'+(!archive&&!f.dir?'<button data-text="'+k+'">编辑</button>':'')+'<button data-edit="'+k+'">'+(archive?'恢复':'重命名')+'</button><button class="danger" data-del="'+k+'">删除</button></div>'
 }).join('')||'<p>暂无内容</p>'
}
function terminal(){
 main.innerHTML='<section><div class="row"><strong>Ubuntu · root</strong><span id="connection">连接中</span><button class="push" id="retry">重连</button></div><p>切换页面将结束本次终端连接。长任务建议使用 tmux。</p><div id="terminal"></div></section>'
 const t=new Terminal({cursorBlink:true,fontSize:15,theme:{background:'#111a29'}}),fit=new FitAddon.FitAddon(),s=new WebSocket('wss://'+location.host+'/ws/term'),label=$('#connection')
 t.loadAddon(fit);t.open($('#terminal'));s.binaryType='arraybuffer'
 const send=x=>{if(s.readyState===1)s.send(x)}
 const resize=()=>{fit.fit();send('R'+t.rows+','+t.cols)}
 s.onopen=()=>{label.textContent='已连接';resize();t.focus()}
 t.onData(x=>send('D'+x));s.onmessage=e=>t.write(typeof e.data==='string'?e.data:new Uint8Array(e.data))
 s.onclose=()=>label.textContent='已断开'
 window.addEventListener('resize',resize)
 cleanup=()=>{window.removeEventListener('resize',resize);s.onmessage=null;s.close();t.dispose()}
}
async function render(){
 cleanup?.();cleanup=null;if(!state)return
 const hash=location.hash.slice(1);page=Object.hasOwn(pages,hash)?hash:'home'
 if(state.initial&&!(page==='settings'&&state.local))page='home'
 let notice=$('#welcome')
 if(!notice){
  notice=document.createElement('section');notice.id='welcome'
  main.before(notice)
 }
 notice.hidden=!state.initial
 if(state.initial)notice.innerHTML=state.local?
  '当前为首次预览。设置个人密码后即可使用全部功能。　<a class="btn" href="#settings">设置个人密码</a>':
  '当前为只读预览。请在手机浏览器打开 https://127.0.0.1:8765/ 登录并设置个人密码，然后在电脑重新登录。'
 document.querySelectorAll('nav a').forEach(a=>a.hidden=state.initial&&a.hash!=='#home'&&!(a.hash==='#settings'&&state.local))
 $('#title').textContent=pages[page];document.querySelectorAll('nav a').forEach(a=>a.classList.toggle('active',a.hash==='#'+page))
 main.innerHTML='正在加载…'
 if(page==='home')await dashboard()
 if(page==='store')store()
 if(['sites','center','guard','database'].includes(page))await workPage()
 if(['files','backup'].includes(page))await files()
 if(page==='term')terminal()
 if(['desk','services'].includes(page))main.innerHTML='<section><h3>'+(page==='desk'?'选择 GNOME 会话':'主机服务')+'</h3><p>停止桌面会结束会话，请先保存工作。USB SSH 保留为维护通道。</p><div id="services">'+services()+'</div></section>'
 if(page==='settings'){
 main.innerHTML='<section><h3>连接信息</h3><p>'+esc(location.origin)+'　·　开机脚本 '+(state.boot?'已配置':'未配置')+'</p>充电状态　'+esc(state.now?.charge||'Android 未开放读取权限')+'<p></p>TLS SHA-256<p>'+esc(state.tls)+'</p>账号 admin　·　闲置 30 分钟后退出</section><section><h3>修改面板密码</h3><form id="pw" class="row"><input required type="password" name="old" placeholder="当前密码" autocomplete="current-password"><input required type="password" minlength="12" maxlength="64" name="new" placeholder="新密码 12–64 位" autocomplete="new-password"><button class="primary">保存并退出其他会话</button></form></section>'
 $('#pw').onsubmit=run(async()=>{await api('password',Object.fromEntries(new FormData($('#pw'))));$('#pw').reset();toast('密码已更新');if(state.initial)location.reload()})
 }
}
main.onclick=run(async e=>{
 const b=e.target.closest('button');if(!b)return
 const d=b.dataset,id=b.id,a=page==='backup'
 if(d.db){await work('database',d.db);return workPage()}
 if(d.new)return creator(d.new)
 if(d.folder){dir=d.folder;location.hash='files';return}
 if(d.text)return editText(path(d.text))
 if(d.act){
 if(d.act==='logs')return ask(d.key+' · 日志',(await work('logs',d.key)).text||'暂无日志')
 if(['stop','remove','restart'].includes(d.act)&&!await ask(b.textContent+' '+d.key,'将中断该实例的连接。项目文件会保留。'))return
 await work(d.act,d.key);return workPage()
 }
 if(d.list)return apps(d.list)
 if(id==='retry')return render()
 if(d.plan){
 const name=d.plan,remove=d.remove==='true'
 b.disabled=true;b.textContent='计算中…'
 try{
 const p=await api(remove?'unplan':'preview',{name})
 if(await ask((remove?'卸载 ':'安装 ')+name+' '+p.version,remove?'仅移除该软件包。':p.description+'\n下载 '+p.download+'　新增 '+p.disk+'\n包含 '+p.packages.join(', ')))await api(remove?'uninstall':'install',{name,id:p.id})
 }finally{b.disabled=false;b.textContent=remove?'卸载':'安装'}
 }else if(id==='update')await api('update')
 else if(d.service){
 const name=d.service,stop=!!state.pids[name]
 if(stop&&!await ask('停止 '+names[name],'连接可能断开，未保存的工作可能丢失。'))return
 b.disabled=true;try{await api('control',{name,op:stop?'stop':'start'})}finally{b.disabled=false}
 }else if(['files','backup'].includes(page)){
 let result
 if(id==='up')dir=dir.split('/').slice(0,-1).join('/')
 else if(d.open)dir=path(d.open)
 else if(id==='mkdir'){const n=prompt('目录名称');if(!n)return;await api('mkdir',{name:path(n)})}
 else if(id==='save')result=await api('backup')
 else if(d.del){if(!await ask('永久删除 '+d.del,'包含所有子目录和文件，无法撤销。'))return;await api(a?'remove':'delete',{name:a?d.del:path(d.del)})}
 else if(d.edit&&a){if(!await ask('恢复 '+d.edit,'将创建新的项目子目录。'))return;result=await api('restore',{name:d.edit})}
 else if(d.edit){const to=prompt('新名称',d.edit);if(!to)return;await api('rename',{name:path(d.edit),to})}
 if(result?.message)toast(result.message)
 return files()
 }else return
 await poll()
})
async function poll(){
 if(polling)return
 polling=true
 try{
 const old=state,next=await api('state')
 if(old!==state)return
 state=next
 login.hidden=true;shell.hidden=false;$('#net').innerHTML='<span class="good">● 在线</span>'
 if(!old)await render()
 else if(page==='home')await dashboard()
 else if($('#instances'))await refreshInstances()
 else if($('#services'))$('#services').innerHTML=services()
 else if(page==='store'){job();if((old.job.state!==state.job.state||old.job.title!==state.job.title)&&state.job.state!=='running')await apps()}
 }catch(e){$('#net').textContent='连接异常';if(e.message!=='请登录')toast(e.message)}
 finally{polling=false}
}
window.onhashchange=run(render)
let lastTouch=0
function active(){
 if(state&&Date.now()-lastTouch>60000){lastTouch=Date.now();run(()=>api('touch'))()}
}
window.addEventListener('keydown',active)
window.addEventListener('pointerdown',active)
poll();setInterval(()=>{if(state&&!document.hidden)poll()},5000)
const kinds={cron:'定时任务',maria:'MariaDB',redis:'Redis',postgres:'PostgreSQL',static:'静态网站',proxy:'反向代理',node:'Node.js 接口',python:'Python + SQLite',custom:'自定义进程'}
const hints={cron:'启动时执行一次，然后按间隔运行可信脚本。上次未结束时不重复执行。',static:'Nginx 托管项目目录，留空会生成欢迎页。',proxy:'通过 Nginx 转发到本机已托管的应用。',node:'生成可修改的 JSON 状态接口，监听本机。',python:'部署访问计数器，使用 SQLite 保存访问记录。',custom:'在指定项目目录运行脚本，传入 PORT 环境变量。请仅运行可信代码，并在脚本中设置监听地址。'}
const work=(action,name='',data={})=>api('work',{action,name,...data})
const site=k=>['static','proxy'].includes(k)
async function refreshInstances(){
 const el=$('#instances');if(!el)return
 const {rows,clients}=await work('list')
 if(!el.isConnected)return
 const shown=rows.filter(x=>page==='guard'||(page==='database'?!!clients[x.kind]:page==='sites'?site(x.kind):['python','node','custom'].includes(x.kind)))
 el.innerHTML='<h3>实例列表　<small>'+shown.filter(x=>x.pid).length+' / '+shown.length+' 运行中</small></h3>'+ (shown.map(x=>{
 const addr='http://'+(x.lan?state.address:'127.0.0.1')+':'+x.port+'/'
 const link=x.lan||location.hostname==='127.0.0.1'||location.hostname==='localhost'
 const btn=(a,t)=>'<button data-act="'+a+'" data-key="'+x.name+'">'+t+'</button>'
 return '<div class="line"><div class="row"><strong>'+x.name+'</strong><small>'+kinds[x.kind]+'</small><span class="push '+(x.pid?'good':'')+'">● '+esc(x.status)+'</span></div><p>'+(clients[x.kind]?'Ubuntu 终端连接命令<br><code>'+esc(clients[x.kind])+'</code>':x.kind==='cron'?'每 '+x.minutes+' 分钟':link&&x.kind!=='custom'?'<a target="_blank" rel="noopener noreferrer" href="'+addr+'">'+addr+' ↗</a>':esc(x.kind==='custom'?'PORT='+x.port:'手机本机 '+addr))+(clients[x.kind]?'':'　'+(x.upstream?'→ 127.0.0.1:'+x.upstream:'projects/'+esc(x.folder)+'/'+esc(x.entry)))+'</p><div class="row"><small>守护 PID '+(x.pid||'—')+' · 近期重试 '+x.retries+'</small><span class="push"></span>'+btn('logs','日志')+(x.folder?'<button data-folder="'+esc(x.folder)+'">文件</button>':'')+(x.enabled?btn('restart','重启')+btn('stop','停止'):btn('start','启动'))+btn('remove','移除')+'</div></div>'
 }).join('')||'<p>尚无实例。部署后可在这里查看状态和日志。</p>')
}
async function workPage(){
 if(page==='database'){
 const {rows}=await work('list')
 main.innerHTML='<div class="grid">'+['redis','maria'].map(k=>'<section><h3>'+kinds[k]+'</h3><p>本机 Unix 套接字 · TCP 关闭</p>'+(rows.some(r=>r.kind===k)?'已添加':'<button data-db="'+k+'" class="primary">添加并启动</button>')+'</section>').join('')+'</div><section id="instances"></section><p>移除实例会保留数据。项目备份不包含数据库。仅信任本机 Termux 环境中的程序。</p>'
 return refreshInstances()
 }
 const types=page==='sites'?['static','proxy']:page==='center'?['node','python','static']:['custom','cron']
 main.innerHTML='<div class="grid">'+types.map(k=>'<section><h3>'+kinds[k]+'</h3><p>'+hints[k]+'</p><button class="primary" data-new="'+k+'">＋ '+(page==='guard'?'添加守护':'新建实例')+'</button></section>').join('')+'</div><div id="creator"></div><section id="instances">读取中…</section><small>运行中的实例会随面板启动。异常退出后自动重试，连续失败 5 次暂停。主动停止后保持关闭。</small>'
 await refreshInstances()
}
async function creator(kind){
 const box=$('#creator'),{rows}=await work('list')
 let n=18080;while(rows.some(x=>x.port===n))n++
 const targets=rows.filter(x=>!site(x.kind)&&x.port)
 const script=['custom','cron'].includes(kind)
 box.innerHTML='<section><h3>新建 · '+kinds[kind]+'</h3><form id="deploy"><div class="row"><input name="name" required pattern="[a-z][a-z0-9\\-]{1,30}" placeholder="实例名，如 my-blog"> '+(kind==='cron'?'<label>每隔几分钟 <input name="minutes" type="number" min="1" max="43200" value="60" required></label>':'<label>端口 <input name="port" required type="number" min="10000" max="29999" value="'+n+'"></label>')+
 (kind==='static'||script?'<input name="folder" placeholder="projects 下的目录" '+(script?'required':'')+'>':'')+
 (script?'<input name="entry" required placeholder="入口 app.py / server.js / run.sh">':'')+
 (kind==='proxy'?'<select required name="upstream"><option value="">选择目标应用</option>'+targets.map(x=>'<option value="'+x.port+'">'+x.name+' · '+x.port+'</option>').join('')+'</select>':'')+
 (site(kind)?'<label><input type="checkbox" name="lan"> 通过手机 Wi-Fi 地址供本机和当前电脑访问</label>':'')+'</div><p>'+hints[kind]+(site(kind)?' 站点使用 HTTP，请勿发布敏感文件。':'')+'</p><button class="primary">部署并启动</button> <button type="button" id="cancelNew">取消</button></form></section>'
 $('#cancelNew').onclick=()=>box.replaceChildren()
 const form=$('#deploy')
 form.onsubmit=run(async()=>{
 const data=Object.fromEntries(new FormData(form))
 data.minutes=Number(data.minutes);data.kind=kind;data.port=Number(data.port);data.lan=!!data.lan
 if(data.upstream)data.upstream=Number(data.upstream)
 if(script&&!await ask('运行 Ubuntu 脚本',data.folder+'/'+data.entry+' 将拥有 Ubuntu root 环境权限。'))return
 await work('create',data.name,data)
 if(kind==='static'&&page==='center')location.hash='sites'
 else {box.replaceChildren();await refreshInstances()}
 toast('已提交启动，请查看实例状态')
 })
 form.elements.name.focus()
}
async function editText(name){
 const data=await api('editor',{name})
 main.innerHTML='<section><h3>'+esc(name)+'</h3><textarea spellcheck="false"></textarea><div class="row"><button id="commit" class="primary">保存文件</button><button id="cancelEdit">返回</button><small>UTF-8 · 最多 64 KiB</small></div></section>'
 const input=$('textarea');input.value=data.text
 $('#cancelEdit').onclick=run(files)
 $('#commit').onclick=run(async()=>{await api('editor',{name,version:data.version,text:input.value});toast('已保存');await files()})
}

