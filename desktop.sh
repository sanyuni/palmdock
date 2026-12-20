#!/data/data/com.termux/files/usr/bin/bash
set -eu
umask 077
cd "$(dirname "$0")"
test -f "$HOME/.palmdock-ready"
root=$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs
proot-distro login ubuntu -- bash -ec '
export DEBIAN_FRONTEND=noninteractive
apt-get -o APT::Update::Error-Mode=any update
apt-get install -y --no-install-recommends dbus-x11 fonts-noto-cjk fonts-ubuntu gnome-shell gnome-shell-extension-ubuntu-dock gnome-terminal gnome-text-editor mesa-utils novnc tigervnc-standalone-server tigervnc-tools ubuntu-session ubuntu-settings ubuntu-wallpapers-noble websockify yaru-theme-gtk yaru-theme-icon nautilus xauth xkb-data libgl1-mesa-dri gnome-settings-daemon gnome-session-bin
mkdir -p /root/.vnc
test -s /etc/machine-id || dbus-uuidgen --ensure=/etc/machine-id
'
for f in mini-gnome mini-gpu gnome-session-mini gpu-session-mini; do
 cp "$f" "$root/root/$f"
 chmod 700 "$root/root/$f"
done
if ! test -s "$root/root/.vnc/mini.secret"; then
 python -c 'import secrets;print(secrets.token_hex(12))' >"$root/root/.vnc/mini.secret"
fi
bash doctor.sh desktop
echo "请在远程桌面中先启动 GNOME CPU"
if [[ "${1:-}" == gpu ]]; then
 pkg install -y x11-repo
 pkg install -y virglrenderer-android
fi
