"""把纯 Python wheel 直接装到 .pylib（绕开 pip 在沙箱里的临时目录问题）。"""
import urllib.request, re, zipfile, io, os, sys

PKG = sys.argv[1] if len(sys.argv) > 1 else "pypdf"
DEST = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".pylib")

UA = {"User-Agent": "pip/24.0", "Accept": "text/html"}
req = urllib.request.Request(f"https://pypi.org/simple/{PKG}/", headers=UA)
html = urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "replace")
links = re.findall(r'href="([^"]+?\.whl)(?:#[^"]*)?"', html)
links = [l for l in links if "py3-none-any" in l or "py2.py3-none-any" in l]
if not links:
    sys.exit(f"no pure-python wheel for {PKG}")
url = links[-1]
print("picking", url.rsplit("/", 1)[-1])
data = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120).read()
os.makedirs(DEST, exist_ok=True)
with zipfile.ZipFile(io.BytesIO(data)) as z:
    z.extractall(DEST)
print("extracted to", DEST)
