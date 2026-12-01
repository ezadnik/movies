import urllib.request
import gzip
import xml.etree.ElementTree as ET
import json
import os
import re
from datetime import datetime, timedelta

# Javni XMLTV viri (Slovenija + Hrvaška za HRT 2)
EPG_VIRI = [
    "https://epgshare01.online/epgshare01/epg_ripper_SI1.xml.gz",
    "https://epgshare01.online/epgshare01/epg_ripper_HR1.xml.gz"
]

IZHODNA_DATOTEKA = "/volume1/web/filmi/filmi.json"

# Tvoj izbor kanalov: "lepo ime za prikaz" -> [možni zapisi v EPG datotekah]
KANALI_ZEMLJEVID = {
    "TV SLO 1": ["tv slo 1", "slo 1", "slovenija 1"],
    "TV SLO 2": ["tv slo 2", "slo 2", "slovenija 2"],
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

def ocisti_ime_kanala(ime):
    # Odstrani oznake HD, FHD, SLO, SI, HR in odvečne presledke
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

def pretvori_cas(xml_cas):
    cisti_cas = xml_cas.split(" ")[0]
    return datetime.strptime(cisti_cas, "%Y%m%d%H%M%S")

def zajemi():
    filmi = []
    videni_kljuci = set() # Prepreči podvajanje, če je kanal v obeh virih
    zdaj = datetime.now() - timedelta(hours=2)
    meja_prihodnost = zdaj + timedelta(days=4)

    for url in EPG_VIRI:
        print(f"Prenašam: {url}")
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
            with urllib.request.urlopen(req, timeout=30) as response:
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

            je_film = any(b in kategorije_niz for b in ["film", "movie", "kino", "igran", "filmovi"])
            ni_film = any(b in kategorije_niz for b in ["poročila", "vijesti", "news", "šport", "sport", "risank", "serija", "series", "dokumentar", "magazin"])

            if not je_film and (trajanje_min < 80 or ni_film):
                continue

            naslov_el = prog.find("title")
            opis_el = prog.find("desc")
            naslov = naslov_el.text.strip() if (naslov_el is not None and naslov_el.text) else "Neznan naslov"
            opis = opis_el.text.strip() if (opis_el is not None and opis_el.text) else ""

            unikatni_kljuc = f"{ime_kanala}_{zacetek.strftime('%Y%m%d%H%M')}_{naslov}"
            if unikatni_kljuc in videni_kljuci:
                continue
            videni_kljuci.add(unikatni_kljuc)

            filmi.append({
                "kanal": ime_kanala,
                "naslov": naslov,
                "datum": zacetek.strftime("%Y-%m-%d"),
                "ura": zacetek.strftime("%H:%M"),
                "trajanje": trajanje_min,
                "zanri": kategorije if kategorije else ["Film"],
                "opis": opis
            })

    filmi.sort(key=lambda x: (x["datum"], x["ura"], x["kanal"]))

    izhod = {
        "posodobljeno": datetime.now().strftime("%d.%m.%Y ob %H:%M"),
        "stevilo_filmov": len(filmi),
        "filmi": filmi
    }

    os.makedirs(os.path.dirname(IZHODNA_DATOTEKA), exist_ok=True)
    with open(IZHODNA_DATOTEKA, "w", encoding="utf-8") as f:
        json.dump(izhod, f, ensure_ascii=False, indent=2)

    print(f"Končano! Shranjenih {len(filmi)} filmov za tvojih {len(KANALI_ZEMLJEVID)} kanalov.")

if __name__ == "__main__":
    zajemi()