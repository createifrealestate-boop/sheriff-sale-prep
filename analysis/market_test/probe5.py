"""Market test: St. Joseph County real property files (parcel + dwelling: size, beds, baths) from Indiana Gateway's public download form."""
import html, json, re, subprocess, zipfile, gzip
from pathlib import Path
H = Path(__file__).parent; o = open(H / "probe5.txt", "w"); W = Path("/tmp/mt"); W.mkdir(exist_ok=True)
def p(*a): print(*a); print(*a, file=o, flush=True)
U = "https://gateway.ifionline.org/public/download.aspx"
C = ["curl", "-sSL", "-A", "Mozilla/5.0", "-b", str(W / "c"), "-c", str(W / "c")]
r = subprocess.run(C + ["-m", "90", U], capture_output=True, text=True).stdout
hid = {}
for t in re.findall(r"<input[^>]*type=\"hidden\"[^>]*>", r):
    n = re.search(r'name="([^"]*)"', t); v = re.search(r'value="([^"]*)"', t)
    if n: hid[n[1]] = html.unescape(v[1]) if v else ""
A = "ctl00$ContentPlaceHolder1$"
f = {**hid, A + "RadComboBox1": "Annual Financial Reports", A + "RadComboBox2": "Capital Assets", A + "DropDownListUnitType": "All", A + "DropDownListYear": "2025",
     A + "DropDownList1": "5", A + "DropDownList2": "2025", A + "DropDownList3": "71", A + "button2": "Download"}
a = []
for i, (k, v) in enumerate(f.items()):
    (W / f"f{i}").write_text(v); a += ["--data-urlencode", f"{k}@{W / f'f{i}'}".replace(k, re.sub(r"\$", "%24", k))]
q = subprocess.run(C + ["-m", "900", "-D", str(W / "h"), "-o", str(W / "sj.bin")] + a + [U], capture_output=True, text=True)
p(q.stderr[:300]); p((W / "h").read_text()[-900:]); b = W / "sj.bin"; p("size", b.stat().st_size, b.read_bytes()[:4])
if zipfile.is_zipfile(b):
    z = zipfile.ZipFile(b)
    for i in z.infolist():
        with z.open(i) as fh: L = [fh.readline()[:900] for _ in range(4)]
        p("==", i.filename, i.file_size); [p("  ", x) for x in L]
        if re.search(r"parcel|dwell|improve", i.filename, re.I):
            with z.open(i) as fh, gzip.open(H / ("sjc_" + re.sub(r"\W", "_", Path(i.filename).stem.lower())[:40] + ".txt.gz"), "wb") as g: g.write(fh.read())
else: p(b.read_bytes()[:1500])
o.close()
