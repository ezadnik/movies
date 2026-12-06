import urllib.request
import urllib.error
import gzip
import xml.etree.ElementTree as ET
import json
import os
import re
import time
import hashlib
from datetime import datetime, timedelta

EPG_VIRI = [
    "https://epgshare01.online/epgshare01/epg_ripper_SI1.xml.gz",
    "https://epgshare01.online/epgshare01/epg_ripper_HR1.xml.gz"
]

IZHODNA_DATOTEKA = "./filmi.json"
CACHE_DATOTEKA = "./prevodi_cache.json"

VELIKOST_PAKETA = 1
PREMOR_MED_PAKETI = 8
MAX_NOVIH_NA_ZAGON = 12
MAX_ZAPOREDNIH_NAPAK = 2

KANALI_ZEMLJEVID = {
    "TV SLO 1": ["tv slo 1", "slo 1", "slovenija 1", "tv slovenija 1"],
    "TV SLO 2": ["tv slo 2", "slo 2", "slovenija 2", "tv slovenija 2"],
    "Kanal A": ["kanal a"],
    "POP TV": ["pop tv", "poptv"],
    "HBO": ["hbo"],
    "HBO 2": ["hbo 2", "hbo2"],
    "HBO 3": ["hbo 3", "hbo3"],
    "Discovery": ["discovery", "discovery channel"],
    "National Geographic": ["national geographic", "ng", "nat geo"],
    "Planet TV": ["planet tv", "planet"],
    "Planet 2": ["planet 2", "planet tv 2"],
    "Planet Eva": ["planet eva"],
    "Kino": ["kino", "pop kino"],
    "Brio": ["brio", "pop brio"],
    "STAR Channel": ["star channel", "star", "fox"],
    "STAR Life": ["star life", "fox life"],
    "STAR Movies": ["star movies", "fox movies"],
    "STAR Crime": ["star crime", "fox crime"],
    "Cinemax": ["cinemax"],
    "Cinemax 2": ["cinemax 2", "cinemax2"],
    "CineStar Fantasy": ["cinestar fantasy", "cinestar action", "cinestar action and thriller"],
    "CineStar Comedy": ["cinestar comedy", "cinestar comedy and family"],
    "CineStar 2": ["cinestar 2", "cinestar tv 2"],
    "Viasat Kino": ["viasat kino", "tv1000", "tv 1000"],
    "HRT 2": ["hrt 2", "hrt2", "htv 2", "htv2"],
    "Diva": ["diva", "diva universal"]
}

PRAVILA_ZVRSTI = {
    "Komedija": ["komedij", "humor", "romantična komedij", "parodij", "satir", "duhovito", "šaljiv", "smešn", "comedy"],
    "Akcija": ["akcij", "boriln", "eksplozij", "napad", "boj", "plačanec", "agent", "vohun", "lov na", "zasledov", "action"],
    "Triler": ["triler", "napetost", "psihološk", "ugrabitev", "maščevanj", "sledenje", "nevarnost", "thriller"],
    "Kriminalka": ["kriminal", "detektiv", "policij", "preiskav", "umor", "morilec", "rop", "mafij", "zapornik", "zločin", "sodišč", "crime"],
    "Drama": ["dram", "čustven", "družinsk", "odnos", "preizkušnj", "tragedij", "življenj"],
    "ZF & Fantazija": ["znanstven", "fantazij", "vesolj", "čarovnic", "magij", "mutant", "robot", "prihodnost", "vesoljsk", "sci-fi", "fantasy"],
    "Grozljivka": ["grozljiv", "duhovi", "pošast", "demon", "krvav", "vampir", "zombi", "nočna mora", "horror"],
    "Romantika": ["romant", "ljubezen", "ljubezens", "porok", "zaljub", "romance"],
    "Pustolovščina": ["pustolov", "odprav", "potovanj", "otok", "zaklad", "džungl", "adventure"],
    "Družinski": ["družinsk", "otrošk", "božič", "mladinsk", "kuža", "pes", "family"]
}

def doloci_zvrsti(kategorije, naslov, opis):
    najdene = []
    besedilo_za_analizo = f"{' '.join(kategorije)} {naslov} {opis}".lower()

    for zvrst, kljucne_besede in PRAVILA_ZVRSTI.items():
        if any(kb in besedilo_za_analizo for kb in kljucne_besede):
            najdene.append(zvrst)

    if not najdene:
        najdene.append("Drama" if len(opis) > 120 else "Pustolovščina")

    return najdene

def ocisti_ime_kanala(ime):
    ime = ime.lower().strip()
    ime = re.sub(r'\b(hd|fhd|uhd|4k|slo|si|hr|slovenija|hrvatska)\b', '', ime)
    ime = re.sub(r'[^a-z0-9čšžćđ\s]', ' ', ime)
    return " ".join(ime.split())

def poisci_tvoj_kanal(epg_ime):
    cisto = ocisti_ime_kanala(epg_ime)
    for prikazno_ime, vzdevki in KANALI_ZEMLJEVID.items():
        if cisto in vzdevki:
            return prikazno_ime
    return None

def preberi_besedilo(element, tag_ime, privzeto=""):
    najdeni = element.findall(tag_ime)
    if not najdeni:
        return privzeto
    for el in najdeni:
        if el.get("lang", "").lower() in ["sl", "slv", "slo"] and el.text:
            return el.text.strip()
    for el in najdeni:
        if el.text:
            return el.text.strip()
    return privzeto

def pretvori_cas(xml_cas):
    cisti_cas = xml_cas.split(" ")[0]
    return datetime.strptime(cisti_cas, "%Y%m%d%H%M%S")

def kljuc_prevoda(naslov, opis):
    surovo = f"{naslov}||{opis}".strip()
    return hashlib.sha256(surovo.encode("utf-8")).hexdigest()

def kljuc_naslova(naslov):
    cisto = " ".join((naslov or "").lower().strip().split())
    return hashlib.sha256(cisto.encode("utf-8")).hexdigest()

def nalozi_cache():
    if os.path.exists(CACHE_DATOTEKA):
        try:
            with open(CACHE_DATOTEKA, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict):
                    return data
        except Exception:
            pass
    return {}

def shrani_cache(cache):
    with open(CACHE_DATOTEKA, "w", encoding="utf-8") as f:
        json.dump(cache, f, ensure_ascii=False, indent=2)

def nalozi_obstojece_filme():
    if os.path.exists(IZHODNA_DATOTEKA):
        try:
            with open(IZHODNA_DATOTEKA, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict) and isinstance(data.get("filmi"), list):
                    return data
        except Exception:
            pass
    return None

def shrani_filme(filmi, posodobljeno_niz):
    izhod = {
        "posodobljeno": posodobljeno_niz,
        "stevilo_filmov": len(filmi),
        "filmi": filmi
    }
    d = os.path.dirname(IZHODNA_DATOTEKA)
    if d:
        os.makedirs(d, exist_ok=True)
    with open(IZHODNA_DATOTEKA, "w", encoding="utf-8") as f:
        json.dump(izhod, f, ensure_ascii=False, indent=2)

def najdi_razpolozljivi_model(api_key):
    url = f"https://generativelanguage.googleapis.com/v1beta/models?key={api_key}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=25) as resp:
            podatki = json.loads(resp.read().decode("utf-8"))
        imena = []
        for m in podatki.get("models", []):
            metode = m.get("supportedGenerationMethods", [])
            ime = m.get("name", "").replace("models/", "")
            if "generateContent" in metode:
                imena.append(ime)
        for prednost in ["gemini-2.5-flash-lite", "gemini-flash-latest", "gemini-2.5-flash"]:
            if prednost in imena:
                return prednost
        for ime in imena:
            if "flash" in ime and "lite" in ime:
                return ime
        for ime in imena:
            if "flash" in ime and "image" not in ime and "tts" not in ime:
                return ime
        return imena[0] if imena else None
    except Exception as e:
        print(f"Napaka pri preverjanju modelov Gemini: {e}")
        return None

def poklici_gemini_model(model, data_bytes, api_key):
    for api_ver in ["v1beta", "v1"]:
        url = f"https://generativelanguage.googleapis.com/{api_ver}/models/{model}:generateContent?key={api_key}"
        for poskus in range(2):
            req = urllib.request.Request(
                url,
                data=data_bytes,
                headers={"Content-Type": "application/json"},
                method="POST"
            )
            try:
                with urllib.request.urlopen(req, timeout=25) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                besedilo = data["candidates"][0]["content"]["parts"][0]["text"]
                prevedeno_seznam = json.loads(besedilo)
                rezultat = {}
                for item in prevedeno_seznam:
                    if isinstance(item, dict) and "id" in item:
                        rezultat[item["id"]] = {
                            "naslov": (item.get("naslov") or "").strip(),
                            "opis": (item.get("opis") or "").strip()
                        }
                return rezultat
            except urllib.error.HTTPError as e:
                if e.code == 404 and api_ver == "v1beta":
                    break
                if e.code in (429, 503) and poskus < 1:
                    cakalni_cas = 6
                    print(f"Čakam {cakalni_cas}s zaradi {e.code} pri {model}...")
                    time.sleep(cakalni_cas)
                    continue
                raise

def prevedi_paket_z_gemini(postavke, api_key, izbrani_model=None):
    if not api_key or not postavke:
        return {}, izbrani_model

    navodilo = (
        "Ti si natančen prevajalec za televizijski filmski spored. "
        "Prevedi naslove in opise filmov v naravno, tekočo slovenščino. "
        "Pri naslovih ohrani uveljavljena lastna imena, franšize ali že znane slovenske/izvirne naslove, sicer jih prevedi v slovenščino, kjer je smiselno. "
        "Vrni IZKLJUČNO veljaven JSON seznam objektov s ključi 'id', 'naslov' in 'opis' brez dodatnega besedila ali markdown oznak."
    )

    payload = {
        "contents": [
            {
                "parts": [
                    {"text": navodilo + "\n\n" + json.dumps(postavke, ensure_ascii=False)}
                ]
            }
        ],
        "generationConfig": {
            "temperature": 0.2,
            "responseMimeType": "application/json"
        }
    }

    data_bytes = json.dumps(payload).encode("utf-8")

    if izbrani_model:
        try:
            rez = poklici_gemini_model(izbrani_model, data_bytes, api_key)
            return rez, izbrani_model
        except Exception as e:
            print(f"Opozorilo pri prevajanju ({izbrani_model}): {e}")
            return {}, izbrani_model

    modeli = [
        "gemini-flash-lite-latest",
        "gemini-flash-latest"
    ]

    for model in modeli:
        try:
            rez = poklici_gemini_model(model, data_bytes, api_key)
            if rez:
                print(f"Uspešno povezan z modelom: {model}")
                return rez, model
        except urllib.error.HTTPError as e:
            if e.code == 404:
                continue
            print(f"Opozorilo pri prevajanju ({model}): {e}")
            return {}, None
        except Exception as e:
            print(f"Opozorilo pri prevajanju ({model}): {e}")
            return {}, None

    nadomestni_model = najdi_razpolozljivi_model(api_key)
    if nadomestni_model:
        try:
            rez = poklici_gemini_model(nadomestni_model, data_bytes, api_key)
            if rez:
                print(f"Uspešno povezan z modelom: {nadomestni_model}")
                return rez, nadomestni_model
        except Exception as e:
            print(f"Opozorilo pri prevajanju ({nadomestni_model}): {e}")
            return {}, nadomestni_model

    print("Opozorilo: prevajanje trenutno ni uspelo.")
    return {}, None

def najdi_v_cache(cache, film):
    k1 = kljuc_prevoda(film["naslov"], film["opis"])
    if k1 in cache and isinstance(cache[k1], dict):
        return cache[k1]
    k2 = kljuc_naslova(film["naslov"])
    if k2 in cache and isinstance(cache[k2], dict):
        return cache[k2]
    return None

def uporabi_prevode(filmi, cache):
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    za_prevod = []
    videni_id = set()

    for f in filmi:
        if najdi_v_cache(cache, f) is not None:
            continue
        k = kljuc_prevoda(f["naslov"], f["opis"])
        if k not in videni_id and (f["naslov"] or f["opis"]):
            videni_id.add(k)
            za_prevod.append({
                "id": k,
                "naslov_kljuc": kljuc_naslova(f["naslov"]),
                "naslov": f["naslov"],
                "opis": f["opis"]
            })

    prevedenih_stevec = 0

    if api_key and za_prevod:
        omejeni_seznam = za_prevod[:MAX_NOVIH_NA_ZAGON]
        print(f"Neprevedenih filmov: {len(za_prevod)}. V tem zagonu prevajam največ {len(omejeni_seznam)}...")
        izbrani_model = None
        zaporedne_napake = 0

        for i in range(0, len(omejeni_seznam), VELIKOST_PAKETA):
            paket = omejeni_seznam[i:i + VELIKOST_PAKETA]
            vhod_za_model = [
                {"id": x["id"], "naslov": x["naslov"], "opis": x["opis"]}
                for x in paket
            ]
            prevedeno, izbrani_model = prevedi_paket_z_gemini(vhod_za_model, api_key, izbrani_model)

            if prevedeno:
                zaporedne_napake = 0
                for item in paket:
                    pid = item["id"]
                    if pid in prevedeno:
                        vnos = {
                            "naslov": prevedeno[pid]["naslov"] or item["naslov"],
                            "opis": prevedeno[pid]["opis"] or item["opis"]
                        }
                        cache[pid] = vnos
                        cache[item["naslov_kljuc"]] = vnos
                        prevedenih_stevec += 1
                shrani_cache(cache)
            else:
                zaporedne_napake += 1
                if zaporedne_napake >= MAX_ZAPOREDNIH_NAPAK:
                    print(f"Prekinjam prevajanje po {zaporedne_napake} zaporednih napakah (omejitve/preobremenitev API-ja).")
                    break

            if i + VELIKOST_PAKETA < len(omejeni_seznam):
                time.sleep(PREMOR_MED_PAKETI)

        print(f"V tem zagonu uspešno prevedenih novih filmov: {prevedenih_stevec}.")
    elif not api_key and za_prevod:
        print("GEMINI_API_KEY ni nastavljen – prevajanje je preskočeno.")
    else:
        print("Vsi filmi imajo že prevod v predpomnilniku.")

    for f in filmi:
        prevod = najdi_v_cache(cache, f)
        if prevod:
            if prevod.get("naslov"):
                f["naslov"] = prevod["naslov"]
            if prevod.get("opis"):
                f["opis"] = prevod["opis"]
        f["zanri"] = doloci_zvrsti([], f["naslov"], f["opis"])

    return prevedenih_stevec

def zajemi_epg():
    filmi = []
    videni_kljuci = set()
    zdaj = datetime.now() - timedelta(hours=2)
    meja_prihodnost = zdaj + timedelta(days=4)

    for url in EPG_VIRI:
        print(f"Prenašam: {url}")
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
            with urllib.request.urlopen(req, timeout=45) as response:
                stisnjeni_podatki = response.read()
            xml_vsebina = gzip.decompress(stisnjeni_podatki)
            root = ET.fromstring(xml_vsebina)
        except Exception as e:
            print(f"Opozorilo: Vir {url} ni dosegljiv ({e})")
            continue

        kanali_map = {}
        for channel in root.findall("channel"):
            ch_id = channel.get("id")
            display_name = channel.find("display-name")
            if ch_id and display_name is not None and display_name.text:
                ujeti_kanal = poisci_tvoj_kanal(display_name.text)
                if ujeti_kanal:
                    kanali_map[ch_id] = ujeti_kanal

        for prog in root.findall("programme"):
            ch_id = prog.get("channel")
            if ch_id not in kanali_map:
                continue

            ime_kanala = kanali_map[ch_id]
            start_str = prog.get("start")
            stop_str = prog.get("stop")
            if not start_str or not stop_str:
                continue

            zacetek = pretvori_cas(start_str)
            konec = pretvori_cas(stop_str)

            if zacetek < zdaj or zacetek > meja_prihodnost:
                continue

            trajanje_min = int((konec - zacetek).total_seconds() / 60)

            kategorije = [c.text.strip() for c in prog.findall("category") if c.text]
            kategorije_niz = " ".join(kategorije).lower()

            je_film = any(b in kategorije_niz for b in ["film", "movie", "kino", "igran", "filmovi", "komedija", "akcija", "triler", "kriminalka", "drama"])
            ni_film = any(b in kategorije_niz for b in ["poročila", "vijesti", "news", "šport", "sport", "risank", "serija", "series", "dokumentar", "magazin", "zabavni"])

            if not je_film and (trajanje_min < 80 or ni_film):
                continue

            naslov = preberi_besedilo(prog, "title", "Neznan naslov")
            opis = preberi_besedilo(prog, "desc", "")
            zanri = doloci_zvrsti(kategorije, naslov, opis)

            unikatni_kljuc = f"{ime_kanala}_{zacetek.strftime('%Y%m%d%H%M')}"
            if unikatni_kljuc in videni_kljuci:
                continue
            videni_kljuci.add(unikatni_kljuc)

            filmi.append({
                "kanal": ime_kanala,
                "naslov": naslov,
                "datum": zacetek.strftime("%Y-%m-%d"),
                "ura": zacetek.strftime("%H:%M"),
                "trajanje": trajanje_min,
                "zanri": zanri,
                "opis": opis
            })

    filmi.sort(key=lambda x: (x["datum"], x["ura"], x["kanal"]))
    return filmi

def zajemi():
    cron_urnik = os.environ.get("CRON_URNIK", "").strip()
    samo_prevodi = cron_urnik == "*/30 * * * *"
    cache = nalozi_cache()

    if samo_prevodi:
        print("Polurni način: preverjam samo še neprevedene filme...")
        obstojece = nalozi_obstojece_filme()
        if not obstojece:
            print("Ni obstoječega filmi.json – prekinjam polurni zagon.")
            return
        filmi = obstojece["filmi"]
        prevedenih = uporabi_prevode(filmi, cache)
        if prevedenih > 0:
            shrani_filme(filmi, obstojece.get("posodobljeno") or datetime.now().strftime("%d.%m.%Y ob %H:%M"))
            print(f"Končano! Posodobljenih {prevedenih} novih prevodov.")
        else:
            print("Ni novih prevodov za shranjevanje.")
        return

    filmi = zajemi_epg()
    uporabi_prevode(filmi, cache)
    shrani_filme(filmi, datetime.now().strftime("%d.%m.%Y ob %H:%M"))
    print(f"Končano! Shranjenih {len(filmi)} filmov.")

if __name__ == "__main__":
    zajemi()
