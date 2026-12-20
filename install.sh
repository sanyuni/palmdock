#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
trap 'echo "安装在第 $LINENO 行中断。请保留上一条错误，在同一目录处理后用相同地址重试。" >&2' ERR
test "$(uname -m)" = aarch64 || { echo "当前仅适配 ARM64"; exit 1; }
: "${1:?用法 bash install.sh 手机WiFi地址 电脑WiFi地址}"
: "${2:?需要填写允许访问的电脑 IPv4 地址}"
export PHONE="$1" PC="$2"
test "$HOME" = /data/data/com.termux/files/home || exit 1
base=$HOME/mini-host
root=$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs
if [[ -f "$HOME/.palmdock-ready" ]]; then echo '已经安装，使用 ~/start-panel，再运行 bash doctor.sh'; exit 1; fi
if [[ ! -f "$HOME/.palmdock-install" ]]; then
 for path in "$base" "$root" "$HOME/start-panel" "$HOME/start-gpu" "$HOME/.termux/boot/20-minipanel"; do
  if [[ -e "$path" ]]; then echo "已有环境，停止以防覆盖 $path"; exit 1; fi
 done
elif [[ -s "$base/private/server.pem" ]] && ! openssl x509 -in "$base/private/server.pem" -noout -checkip "$PHONE" | grep -q 'does match'; then
 echo "现有证书和手机地址不匹配，请检查安装时使用的 IP"; exit 1
fi
echo '[1/5] 检查 Termux 依赖和局域网地址'
pkg install -y proot-distro python python-pip openssl-tool openssh
python - <<'PY'
import os,ipaddress,socket,sys
for key in ['PHONE','PC']:
 try:x=ipaddress.IPv4Address(os.environ[key])
 except ValueError:sys.exit('请填写正确的 IPv4 地址')
 if not any(x in ipaddress.ip_network(n) for n in ['10.0.0.0/8','172.16.0.0/12','192.168.0.0/16']):sys.exit('请填写家庭局域网 IPv4')
if os.environ['PHONE']==os.environ['PC']:sys.exit('手机和电脑的 IP 不能相同')
try:
 with socket.socket() as s:s.bind((os.environ['PHONE'],0))
except OSError:sys.exit('第一个地址不在本机，请检查手机 Wi-Fi 和两个地址的顺序')
PY
echo "fresh" >"$HOME/.palmdock-install"
echo '[2/5] 安装 Ubuntu 24.04 ARM64'
if [[ ! -d "$root" ]]; then proot-distro install --name ubuntu ubuntu:24.04; fi
test -f "$root/etc/os-release" || { echo '需要 proot-distro 5 的目录结构'; exit 1; }
ub(){ proot-distro login ubuntu -- "$@"; }
echo '[3/5] 安装 Ubuntu 工具、Nginx 和数据库组件'
ub bash -ec '
export DEBIAN_FRONTEND=noninteractive
. /etc/os-release
test "$VERSION_ID" = 24.04 && test "$(dpkg --print-architecture)" = arm64 || exit 1
echo "Acquire::Retries \"3\";" >/etc/apt/apt.conf.d/80palmdock
mkdir -p /root/projects /root/.vnc /opt/mini-web /opt/mini-db /opt/mdb
chmod 700 /root/.vnc /opt/mdb
apt-get -o APT::Update::Error-Mode=any update
apt-get install -y --no-install-recommends ca-certificates python3 nodejs curl htop git nano libpcre2-8-0 libssl3t64 zlib1g libatomic1 libbsd0 libcap2 libcrypt1 libedit2 libgcrypt20 liblz4-1 libncurses6 libsystemd0 libzstd1
cd /opt/mini-web
apt-get download nginx nginx-common
for f in *.deb; do dpkg-deb -x "$f" .; done
usr/sbin/nginx -v
cd /opt/mini-db
apt-get download redis-server redis-tools libjemalloc2 liblzf1 libnuma1 liburing2 mariadb-server-core mariadb-client-core mariadb-server
for f in *.deb; do dpkg-deb -x "$f" .; done
cd usr
export LD_LIBRARY_PATH=$PWD/lib/aarch64-linux-gnu
if ! test -s /opt/mdb/my/mysql/global_priv.frm; then bin/mariadb-install-db --no-defaults --basedir=$PWD --datadir=/opt/mdb/my --skip-test-db --auth-root-authentication-method=socket; fi
bin/redis-server --version
'
echo '[4/5] 部署手机面板和 HTTPS 证书'
mkdir -p "$base/static" "$HOME/.termux/boot"
cp mobile/*.py mobile/setup.sh "$base/"
cp mobile/static/* "$base/static/"
cp start-panel stop-panel start-gpu "$HOME/"
chmod 700 "$HOME"/{start-panel,stop-panel,start-gpu}
src="$PWD"
cd "$base"
python - <<'PY'
import os,pathlib
for f in ['host.py','server.py','workloads.py','setup.sh']:
 p=pathlib.Path(f)
 p.write_text(p.read_text().replace('@PHONE@',os.environ['PHONE']).replace('@PC@',os.environ['PC']))
PY
python -m py_compile *.py
bash setup.sh
"$HOME/start-panel"
echo '[5/5] 检查 HTTPS、静态资源和 Ubuntu 服务组件'
bash "$src/doctor.sh"
cp "$src/20-minipanel" "$HOME/.termux/boot/"
chmod 700 "$HOME/.termux/boot/20-minipanel"
touch "$HOME/.palmdock-ready"
echo "https://$PHONE:8765/  admin"
echo '新安装默认密码 PalmDock2026，只能预览。请先在手机浏览器打开 https://127.0.0.1:8765/ 设置个人密码。'

