#!/data/data/com.termux/files/usr/bin/bash
set -eu
umask 077
cd "$HOME/mini-host"
mkdir -p private static lib
export PYTHONPATH="$PWD/lib"
python -c 'import tornado.web' || TORNADO_EXTENSION=0 pip install --target lib tornado==6.6.2
command -v openssl >/dev/null || apt-get -y install openssl-tool
if ! test -f private/server.pem; then
 openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes -days 365 -keyout private/key.pem -out private/server.pem -subj /CN=miniUbuntu -addext "subjectAltName=IP:@PHONE@,IP:127.0.0.1,DNS:localhost" -addext "basicConstraints=critical,CA:FALSE" -addext "extendedKeyUsage=serverAuth"
fi
openssl x509 -noout -fingerprint -sha256 -in private/server.pem
python - <<'PY'
import secrets,hashlib,base64,json,urllib.request as req,tarfile,io,pathlib
p=pathlib.Path('private/password')
if not p.exists(): p.write_text(secrets.token_urlsafe(18)+'\n')
for name,ver,files in [('xterm','5.5.0',['lib/xterm.js','css/xterm.css','LICENSE']),('addon-fit','0.10.0',['lib/addon-fit.js','LICENSE'])]:
 dist=json.load(req.urlopen('https://registry.npmjs.org/@xterm/'+name+'/'+ver,timeout=25))['dist']
 b=req.urlopen(dist['tarball'],timeout=45).read()
 if dist['integrity']!='sha512-'+base64.b64encode(hashlib.sha512(b).digest()).decode():raise ValueError('integrity')
 with tarfile.open(fileobj=io.BytesIO(b)) as t:
  for f in files:
   out=name+'-LICENSE' if f=='LICENSE' else f.split('/')[-1]
   pathlib.Path('static',out).write_bytes(t.extractfile('package/'+f).read())
 print(name,ver)
PY
