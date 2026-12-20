#!/data/data/com.termux/files/usr/bin/bash
set -eu
umask 077
cd "$HOME/mini-host"
mkdir -p private static lib
export PYTHONPATH="$PWD/lib"
python -c 'import tornado.web' 2>/dev/null || TORNADO_EXTENSION=0 python -m pip install --retries 4 --timeout 45 --target lib tornado==6.6.2
command -v openssl >/dev/null || apt-get -y install openssl-tool
if ! test -f private/server.pem; then
 openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes -days 365 -keyout private/key.pem -out private/server.pem -subj /CN=miniUbuntu -addext "subjectAltName=IP:@PHONE@,IP:127.0.0.1,DNS:localhost" -addext "basicConstraints=critical,CA:FALSE" -addext "extendedKeyUsage=serverAuth"
fi
openssl x509 -noout -fingerprint -sha256 -in private/server.pem
python - <<'PY'
import hashlib,base64,json,urllib.request as req,tarfile,io,pathlib,time
p=pathlib.Path('private/password')
if not p.exists():
 with p.open('x') as f:f.write('PalmDock2026\n')
def fetch(url):
 for n in range(3):
  try:
   with req.urlopen(url,timeout=45) as r:return r.read()
  except OSError:
   if n==2:raise
   time.sleep(2**n)
for name,ver,files in [('xterm','5.5.0',['lib/xterm.js','css/xterm.css','LICENSE']),('addon-fit','0.10.0',['lib/addon-fit.js','LICENSE'])]:
 dist=json.loads(fetch('https://registry.npmjs.org/@xterm/'+name+'/'+ver))['dist']
 b=fetch(dist['tarball'])
 if dist['integrity']!='sha512-'+base64.b64encode(hashlib.sha512(b).digest()).decode():raise ValueError('integrity')
 with tarfile.open(fileobj=io.BytesIO(b)) as t:
  for f in files:
   out=name+'-LICENSE' if f=='LICENSE' else f.split('/')[-1]
   pathlib.Path('static',out).write_bytes(t.extractfile('package/'+f).read())
 print(name,ver)
PY
