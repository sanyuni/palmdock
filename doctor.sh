#!/data/data/com.termux/files/usr/bin/bash
# Run in Termux. No credentials or private addresses are printed.
set -euo pipefail
cd "$HOME/mini-host" || { echo '找不到面板目录，请先完成基础安装'; exit 1; }
export PYTHONPATH="$PWD/lib"
python - <<'PY'
import http.client, re, ssl, time, sys
from pathlib import Path
import tornado.web
for f in ('private/password','private/server.pem','private/key.pem','static/index.html','static/style.css','static/app.js','static/xterm.js','static/addon-fit.js','static/xterm.css'):
 if not Path(f).is_file() or not Path(f).stat().st_size:
  sys.exit('缺少文件 '+f)
host=re.search(r"^LAN='([0-9.]+)'",Path('host.py').read_text(),re.M)
if not host:sys.exit('手机地址未配置')
ctx=ssl.create_default_context(cafile='private/server.pem')
for address,label in [('127.0.0.1','手机本机'),(host[1],'手机 Wi-Fi 监听')]:
 for attempt in range(6):
  conn=http.client.HTTPSConnection(address,8765,timeout=3,context=ctx)
  try:
   conn.request('GET','/')
   r=conn.getresponse()
   if address=='127.0.0.1':
    if r.status!=200 or b'PalmDock' not in r.read(8192):raise ValueError('首页异常')
   elif r.status not in (200,403):raise ValueError('监听异常')
   print('通过 · '+label)
   break
  except (OSError,ValueError,http.client.HTTPException) as e:
   if attempt==5:sys.exit(label+' 检查失败 '+str(e)+'，请核对 Wi-Fi、证书及 ~/mini-host/private/panel.log')
   time.sleep(1)
  finally:conn.close()
PY
proot-distro login ubuntu -- bash -ec '
. /etc/os-release
test "$VERSION_ID" = 24.04
test "$(dpkg --print-architecture)" = arm64
test -d /root/projects
python3 -c "import sqlite3, http.server"
node --version
htop --version
/opt/mini-web/usr/sbin/nginx -v
cd /opt/mini-db/usr
export LD_LIBRARY_PATH=$PWD/lib/aarch64-linux-gnu
bin/redis-server --version
sbin/mariadbd --no-defaults --version
test -d /opt/mdb/my/mysql
'
if [[ "${1:-}" == desktop ]]; then
 proot-distro login ubuntu -- bash -ec '
 for x in Xtigervnc tigervncpasswd mcookie xauth flock dbus-daemon dbus-run-session dbus-update-activation-environment gsettings gnome-shell websockify; do
  command -v "$x" >/dev/null || { echo "缺少 $x"; exit 1; }
 done
 for f in /root/.vnc/mini.secret /root/mini-gnome /root/gnome-session-mini /usr/share/gnome-session/sessions/ubuntu.session /usr/libexec/gnome-session-binary /usr/share/novnc/core/rfb.js;do
  test -s "$f" || { echo "缺少 $f"; exit 1; }
 done'
 echo '通过 · 桌面文件和命令。请从面板启动 CPU 会话验证画面。'
fi
echo '通过 · 基础组件。请在白名单电脑打开面板验证跨设备登录。'
