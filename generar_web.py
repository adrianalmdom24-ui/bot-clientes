import csv, html

with open("clientes_sin_web.csv", "r", encoding="utf-8-sig") as f:
    rows = list(csv.DictReader(f, delimiter=";"))

opciones = sorted(set(r["Busqueda"] for r in rows if r.get("Busqueda")))
options_html = "".join(f'<option value="{html.escape(b)}">{html.escape(b)}</option>' for b in opciones)

filas_html = []
for r in rows:
    b = html.escape(r.get("Busqueda", ""))
    n = html.escape(r.get("Negocio", ""))
    v = html.escape(r.get("Valoracion", ""))
    t = html.escape(r.get("Telefono", ""))
    tipo = html.escape(r.get("Tipo", ""))
    wa = r.get("Link_WhatsApp", "").strip()
    maps = r.get("Maps_URL", "").strip()
    btn_wa = f'<a href="{html.escape(wa)}" target="_blank" class="btn wa">WhatsApp</a>' if wa else '<span class="tag">Solo fijo</span>'
    btn_maps = f'<a href="{html.escape(maps)}" target="_blank" class="btn maps">Maps</a>' if maps else ""
    filas_html.append(f'<tr data-busqueda="{b}" data-tipo="{tipo}"><td><span class="badge">{b}</span></td><td><strong>{n}</strong></td><td>{v} ⭐</td><td>{t}</td><td class="actions">{btn_wa} {btn_maps}</td></tr>')

page = f'''<!DOCTYPE html><html lang="es"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Leads Sin Web</title>
<style>body{{font-family:system-ui,sans-serif;background:#0f172a;color:#f8fafc;margin:0;padding:20px}}.wrap{{max-width:1100px;margin:auto}}h1{{margin:0 0 16px;font-size:1.5rem}}.bar{{display:flex;gap:10px;flex-wrap:wrap;margin-bottom:16px}}input,select,label{{padding:10px;border-radius:8px;border:1px solid #334155;background:#1e293b;color:#fff;font-size:14px}}label{{display:flex;align-items:center;gap:6px;cursor:pointer}}table{{width:100%;border-collapse:collapse;background:#1e293b;border-radius:10px;overflow:hidden}}th,td{{padding:12px;text-align:left;border-bottom:1px solid #334155;font-size:14px}}th{{background:#020617;color:#94a3b8}}.badge{{background:#334155;padding:3px 8px;border-radius:6px;font-size:12px}}.btn{{display:inline-block;padding:6px 10px;border-radius:6px;text-decoration:none;font-weight:600;font-size:12px}}.wa{{background:#16a34a;color:#fff}}.maps{{background:#2563eb;color:#fff}}.tag{{color:#94a3b8;font-size:12px}}.actions{{white-space:nowrap}}</style></head>
<body><div class="wrap"><h1>Clientes Potenciales Sin Web (<span id="cnt">{len(rows)}</span>)</h1>
<div class="bar"><input id="q" placeholder="Buscar negocio o telefono..." oninput="filtrar()"><select id="sec" onchange="filtrar()"><option value="">Todos los sectores/ciudades</option>{options_html}</select><label><input type="checkbox" id="onlyWa" onchange="filtrar()"> Solo WhatsApp directo</label></div>
<table><thead><tr><th>Busqueda</th><th>Negocio</th><th>Val.</th><th>Telefono</th><th>Acciones</th></tr></thead><tbody id="tb">{"".join(filas_html)}</tbody></table></div>
<script>function filtrar(){{const q=document.getElementById("q").value.toLowerCase(),s=document.getElementById("sec").value,w=document.getElementById("onlyWa").checked;let c=0;document.querySelectorAll("#tb tr").forEach(tr=>{{const ok=(!q||tr.innerText.toLowerCase().includes(q))&&(!s||tr.dataset.busqueda===s)&&(!w||tr.dataset.tipo==="WhatsApp directo");tr.style.display=ok?"":"none";if(ok)c++}});document.getElementById("cnt").innerText=c}}</script></body></html>'''

with open("index.html", "w", encoding="utf-8") as f:
    f.write(page)
print("Web generada con", len(rows), "leads")
