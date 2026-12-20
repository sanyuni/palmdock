#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
test "$(uname -m)" = aarch64 || { echo "当前仅适配 ARM64"; exit 1; }
: "${1:?用法 bash install.sh 手机WiFi地址 电脑WiFi地址}"
: "${2:?需要填写允许访问的电脑 IPv4 地址}"
export PHONE="$1" PC="$2"
test "$HOME" = /data/data/com.termux/files/home || exit 1
base=$HOME/mini-host
root=$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs
if [[ ! -f "$HOME/.palmdock-install" ]]; then
 for path in "$base" "$root" "$HOME/start-panel" "$HOME/start-gpu" "$HOME/.termux/boot/20-minipanel"; do
  if [[ -e "$path" ]]; then echo "已有环境，停止以防覆盖 $path"; exit 1; fi
 done
 echo "fresh" >"$HOME/.palmdock-install"
fi
if [[ -f "$HOME/.palmdock-ready" ]]; then echo '已经安装，使用 ~/start-panel'; exit 1; fi
pkg install -y proot-distro python python-pip openssl-tool openssh
python - <<'PY'
import os,ipaddress
for key in ['PHONE','PC']:
 x=ipaddress.IPv4Address(os.environ[key])
 assert any(x in ipaddress.ip_network(n) for n in ['10.0.0.0/8','172.16.0.0/12','192.168.0.0/16']), '请填写家庭局域网 IPv4'
assert os.environ['PHONE']!=os.environ['PC']
PY
if [[ ! -d "$root" ]]; then proot-distro install --name ubuntu ubuntu:24.04; fi
test -f "$root/etc/os-release" || { echo '需要 proot-distro 5 的目录结构'; exit 1; }
ub(){ proot-distro login ubuntu -- "$@"; }
ub bash -ec '
export DEBIAN_FRONTEND=noninteractive
mkdir -p /root/projects /root/.vnc /opt/mini-web /opt/mini-db /opt/mdb
chmod 700 /root/.vnc /opt/mdb
apt-get update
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
if ! test -d /opt/mdb/my/mysql; then bin/mariadb-install-db --no-defaults --basedir=$PWD --datadir=/opt/mdb/my --skip-test-db --auth-root-authentication-method=socket; fi
bin/redis-server --version
'
mkdir -p "$base/static" "$HOME/.termux/boot"
cp mobile/*.py mobile/setup.sh "$base/"
cp mobile/static/* "$base/static/"
cp start-panel stop-panel start-gpu "$HOME/"
cp 20-minipanel "$HOME/.termux/boot/"
chmod 700 "$HOME"/{start-panel,stop-panel,start-gpu,.termux/boot/20-minipanel}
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
touch "$HOME/.palmdock-ready"
echo "https://$PHONE:8765/  admin"
echo '只在手机上执行以下命令查看密码，请勿截图分享'
echo 'cat ~/mini-host/private/password'

