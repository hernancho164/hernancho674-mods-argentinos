#!/usr/bin/env python3
"""Actualiza descargas.json con las descargas de GameBanana, ModDB y Steam Workshop.
Lee los enlaces directamente de index.html, así que al agregar un mod nuevo no hay que tocar nada acá.
Si una fuente falla (por ejemplo ModDB bloqueando), se conserva el último valor guardado."""
import json, re, sys, urllib.request, urllib.parse, datetime, html as htmllib
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
INDEX = RAIZ / "index.html"
SALIDA = RAIZ / "descargas.json"
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
TIPOS_GB = {"sounds": "Sound", "mods": "Mod", "maps": "Map", "skins": "Skin", "sprays": "Spray",
            "tools": "Tool", "wips": "Wip", "guis": "Gui", "scripts": "Script"}


def pedir(url, datos=None, extra=None):
    cab = {"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"}
    cab.update(extra or {})
    req = urllib.request.Request(url, data=datos, headers=cab)
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", "replace")


def entero(txt):
    return int(re.sub(r"[^\d]", "", txt))


def parsear_moddb(pagina):
    """Devuelve (descargas, hoy) a partir del HTML de una página de ModDB."""
    m = re.search(r">\s*Downloads\s*</h5>\s*<span[^>]*>(.*?)</span>", pagina, re.S | re.I)
    bloque = re.sub(r"<[^>]+>", " ", m.group(1)) if m else None
    if bloque is None:
        m = re.search(r"Downloads\s*</?[^>]*>\s*(?:<[^>]+>\s*)*([\d,\.]+)(?:[^<]{0,20}\(([\d,]+)\s*today\))?", pagina, re.S | re.I)
        if not m:
            raise ValueError("no encontré 'Downloads' en la página de ModDB")
        return entero(m.group(1)), (entero(m.group(2)) if m.group(2) else 0)
    bloque = htmllib.unescape(bloque)
    n = re.search(r"[\d][\d,\.]*", bloque)
    if not n:
        raise ValueError("no encontré el número de descargas")
    hoy = re.search(r"\(\s*([\d,]+)\s*today", bloque, re.I)
    return entero(n.group(0)), (entero(hoy.group(1)) if hoy else 0)


def main():
    codigo = INDEX.read_text(encoding="utf-8", errors="replace")
    enlaces = set(re.findall(r'href="(https?://[^"]+)"', codigo))
    previo = {}
    if SALIDA.exists():
        try:
            previo = json.loads(SALIDA.read_text(encoding="utf-8")).get("items", {})
        except Exception:
            pass
    items = dict(previo)
    errores = []

    gb, moddb, steam = {}, {}, {}
    for u in enlaces:
        m = re.match(r"https://gamebanana\.com/(\w+)/(\d+)", u)
        if m and m.group(1) in TIPOS_GB:
            gb[f"gb:{TIPOS_GB[m.group(1)]}/{m.group(2)}"] = (TIPOS_GB[m.group(1)], m.group(2))
        m = re.match(r"https?://(?:www\.)?moddb\.com/\S+", u)
        if m:
            moddb["moddb:" + u.split("#")[0].split("?")[0].rstrip("/").lower().replace("http://", "https://").replace("://moddb.com", "://www.moddb.com")] = u
        m = re.match(r"https://steamcommunity\.com/sharedfiles/filedetails/\?id=(\d+)", u)
        if m:
            steam[f"steam:{m.group(1)}"] = m.group(1)

    for clave, (tipo, id_) in sorted(gb.items()):
        try:
            j = json.loads(pedir(f"https://gamebanana.com/apiv11/{tipo}/{id_}/ProfilePage"))
            n = j.get("_nDownloadCount", j.get("_nDownloads"))
            if n is None:
                raise ValueError("la API no devolvió _nDownloadCount")
            items[clave] = {"d": int(n)}
        except Exception as e:
            errores.append(f"{clave}: {e}")

    for clave, url in sorted(moddb.items()):
        try:
            d, hoy = parsear_moddb(pedir(url))
            items[clave] = {"d": d, "hoy": hoy}
        except Exception as e:
            errores.append(f"{clave}: {e}")

    if steam:
        try:
            ids = sorted(steam.values())
            cuerpo = {"itemcount": len(ids)}
            for i, id_ in enumerate(ids):
                cuerpo[f"publishedfileids[{i}]"] = id_
            j = json.loads(pedir("https://api.steampowered.com/ISteamRemoteStorage/GetPublishedFileDetails/v1/",
                                 urllib.parse.urlencode(cuerpo).encode(),
                                 {"Content-Type": "application/x-www-form-urlencoded"}))
            for d in j["response"]["publishedfiledetails"]:
                if d.get("result") == 1:
                    items[f"steam:{d['publishedfileid']}"] = {"d": int(d.get("lifetime_subscriptions", d.get("subscriptions", 0)))}
        except Exception as e:
            errores.append(f"steam: {e}")

    actual = {}
    if SALIDA.exists():
        try:
            actual = json.loads(SALIDA.read_text(encoding="utf-8"))
        except Exception:
            pass
    if actual.get("items") != items:
        salida = {"actualizado": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"), "items": items}
        SALIDA.write_text(json.dumps(salida, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print("descargas.json actualizado")
    else:
        print("sin cambios")
    for e in errores:
        print("AVISO:", e, file=sys.stderr)


if __name__ == "__main__":
    main()
