import RFB from '/vnc/core/rfb.js'
const screen=document.querySelector('#screen'), status=document.querySelector('#status')
document.querySelector('#retry').onclick=()=>location.reload()
document.querySelector('#full').onclick=()=>screen.requestFullscreen()
async function connect(){
 const name=new URLSearchParams(location.search).get('desk')
 const res=await fetch('/api/vnc',{method:'POST',headers:{'X-Mini':'1','Content-Type':'application/json'},body:JSON.stringify({name})})
 if(!res.ok)throw Error('请登录并检查桌面状态')
 const r=new RFB(screen,'wss://'+location.host+'/ws/'+name,{shared:true,credentials:await res.json()})
 r.scaleViewport=true
 r.addEventListener('connect',()=>status.textContent='已连接 · '+name)
 r.addEventListener('disconnect',()=>status.textContent='已断开')
}
connect().catch(e=>status.textContent=e.message)
