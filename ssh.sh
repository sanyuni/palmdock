#!/data/data/com.termux/files/usr/bin/bash
set -eu
umask 077
test -f "$HOME/.palmdock-ready"
test -s "$HOME/palmdock.pub"
ssh-keygen -lf "$HOME/palmdock.pub"
read -rp "确认是自己电脑的公钥？输入 YES 继续 " confirm
test "$confirm" = YES
mkdir -p "$HOME/.ssh"
ssh-keygen -A
cd "$HOME/.ssh"
for f in mini.conf wifi.conf palmdock.keys "$HOME/start-usb" "$HOME/start-wifi";do test ! -e "$f" || exit 1;done
awk 'NR==1 && $1=="ssh-ed25519" {print $1,$2}' "$HOME/palmdock.pub" >palmdock.keys
ssh-keygen -lf palmdock.keys
for mode in usb wifi;do
 name=mini; addr=127.0.0.1; port=8022
 if [[ "$mode" == wifi ]]; then name=wifi; port=8023; addr=$(sed -n "s/^LAN='\(.*\)'/\1/p" "$HOME/mini-host/host.py");fi
 cat >"$name.conf" <<EOF
ListenAddress $addr
Port $port
PidFile $HOME/.ssh/$name.pid
HostKey $PREFIX/etc/ssh/ssh_host_ed25519_key
AuthorizedKeysFile $HOME/.ssh/palmdock.keys
PasswordAuthentication no
KbdInteractiveAuthentication no
PubkeyAuthentication yes
AllowTcpForwarding local
EOF
 cat >"$HOME/start-$mode" <<EOF
#!/data/data/com.termux/files/usr/bin/bash
exec "$PREFIX/bin/sshd" -f "$HOME/.ssh/$name.conf" -E "$HOME/.ssh/$name.log"
EOF
 chmod 700 "$HOME/start-$mode"
done
"$HOME/start-usb"
whoami
ssh-keygen -lf "$PREFIX/etc/ssh/ssh_host_ed25519_key.pub"
