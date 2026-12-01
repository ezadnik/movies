import urllib.request
import gzip
import xml.etree.ElementTree as ET
import json
import os
import re
from datetime import datetime, timedelta

EPG_VIRI = [
    "https://epgshare01.online/epgshare01/epg_ripper_SI1.xml.gz",
    "https://epgshare01.online/epgshare01/epg_ripper_HR1.xml.gz"
]

IZHODNA_DATOTEKA = "/volume1/web/filmi/filmi.json"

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

# Slovar najpogostejših hrvaških izrazov -> slovenščina
HR_V_SL = {
    r"\btijekom\b": "med",
    r"\bpriču\b": "zgodbo",
    r"\bpriča\b": "zgodba",
    r"\bobitelj\b": "družina",
    r"\bobitelji\b": "družini",
    r"\bobiteljski\b": "družinski",
    r"\bodvjetnik\b": "odvetnik",
    r"\bodvjetnica\b": "odvetnica",
    r"\bmladog\b": "mladega",
    r"\bmlada\b": "mlada",
    r"\bpokušava\b": "poskuša",
    r"\bpokušavaju\b": "poskušajo",
    r"\bživot\b": "življenje",
    r"\bživota\b": "življenja",
    r"\bživotu\b": "življenju",
    r"\bgradu\b": "mestu",
    r"\bgrad\b": "mesto",
    r"\bubojica\b": "morilec",
    r"\bubojstvo\b": "umor",
    r"\bzatvorenik\b": "zapornik",
    r"\bzatvorenika\b": "zapornika",
    r"\bzatvoru\b": "zaporu",
    r"\bsvijet\b": "svet",
    r"\bsvijeta\b": "sveta",
    r"\bvremena\b": "časa",
    r"\bvrijeme\b": "čas",
    r"\bženu\b": "žensko",
    r"\bžena\b": "ženska",
    r"\bkuću\b": "hišo",
    r"\bkuća\b": "hiša",
    r"\bljubav\b": "ljubezen",
    r"\bljubavi\b": "ljubezni",
    r"\brat\b": "vojna",
    r"\brata\b": "vojne",
    r"\bzločin\b": "zločin",
    r"\bpolicija\b": "policija",
    r"\bpolicije\b": "policije",
    r"\bistragu\b": "preiskavo",
    r"\btajnu\b": "skrivnost",
    r"\btajna\b": "skrivnost",
    r"\bpronalazi\b": "najde",
    r"\botkriva\b": "odkrije",
    r"\bpostaje\b": "postane",
    r"\bčovjek\b": "človek",
    r"\bdjevojka\b": "dekle",
    r"\bdjevojku\b": "dekle",
    r"\bdječak\b": "deček",
    r"\bdijete\b": "otrok",
    r"\bdjeca\b": "otroci",
    r"\bprijatelja\b": "prijatelja",
    r"\bprijatelji\b": "prijatelji",
    r"\bbožić\b": "božič",
    r"\bbožića\b": "božiča",
    r"\bprošlosti\b": "preteklosti",
    r"\bbudućnosti\b": "prihodnosti",
    r"\bnesreće\b": "nesreče",
    r"\bnesreći\b": "nesreči",
    r"\bopasnosti\b": "nevarnosti",
    r"\bborbu\b": "boj",
    r"\bborbi\b": "boju",
    r"\bnapada\b": "napade",
    r"\bnapad\b": "napad"
}

PRAVILA_ZVRSTI = {
    "Komedija": ["komedij", "humor", "romantična komedij", "parodij", "satir", "duhovito", "šaljiv", "smešn"],
    "Akcija": ["akcij", "boriln", "eksplozij", "napad", "boj", "plačanec", "agent", "vohun", "lov na", "zasledov"],
    "Triler": ["triler", "napetost", "psihološk", "ugrabitev", "maščevanj", "sledenje", "nevarnost"],
    "Kriminalka": ["kriminal", "detektiv", "policij", "preiskav", "umor", "morilec", "rop", "mafij", "zapornik", "zločin", "sodišč"],
    "Drama": ["dram", "čustven", "družinsk", "odnos", "preizkušnj", "tragedij", "življenj"],
    "ZF & Fantazija": ["znanstven", "fantazij", "vesolj", "čarovnic", "magij", "mutant", "robot", "prihodnost", "vesoljsk"],
    "Grozljivka": ["grozljiv", "duhovi", "pošast", "demon", "krvav", "vampir", "zombi", "nočna mora"],
    "Romantika": ["romant", "ljubezen", "ljubezens", "porok", "zaljub"],
    "Pustolovščina": ["pustolov", "odprav", "potovanj", "otok", "zaklad", "džungl"],
    "Družinski": ["družinsk", "otrošk", "božič", "mladinsk", "kuža", "pes"]
}

def sloveni_besedilo(besedilo):
    if not besedilo:
        return ""
    rezultat = besedilo
    for vzorec, zamenjava in HR_V_SL.items():
        rezultat = re.sub(vzorec, zamenjava, rezultat, flags=re.IGNORECASE)
    return rezultat

def doloci_zvrsti(kategorije, naslov, opis):
    najdene = []
    besedilo_za_analizo = f"{' '.join(kategorije)} {naslov} {opis}".lower()

    for zvrst, kljucne_besede in PRAVILA_ZVRSTI.items():
        if any(kb in besedilo_za_analizo for kb in kljucne_besede):
            najdene.append(zvrst)

    # Če nobeno pravilo ne ujame, vrni vsaj eno splošno zvrst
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

def zajemi():
    filmi = []
    videni_kljuci = set()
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

            je_film = any(b in kategorije_niz for b in ["film", "movie", "kino", "igran", "filmovi", "komedija", "akcija", "triler", "kriminalka", "drama"])
            ni_film = any(b in kategorije_niz for b in ["poročila", "vijesti", "news", "šport", "sport", "risank", "serija", "series", "dokumentar", "magazin", "zabavni"])

            if not je_film and (trajanje_min < 80 or ni_film):
                continue

            naslov = preberi_besedilo(prog, "title", "Neznan naslov")
            opis_surov = preberi_besedilo(prog, "desc", "")
            opis = sloveni_besedilo(opis_surov)
            zanri = doloci_zvrsti(kategorije, naslov, opis_surov)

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

    izhod = {
        "posodobljeno": datetime.now().strftime("%d.%m.%Y ob %H:%M"),
        "stevilo_filmov": len(filmi),
        "filmi": filmi
    }

    d = os.path.dirname(IZHODNA_DATOTEKA)
    if d:
        os.makedirs(d, exist_ok=True)
    with open(IZHODNA_DATOTEKA, "w", encoding="utf-8") as f:
        json.dump(izhod, f, ensure_ascii=False, indent=2)

    print(f"Končano! Shranjenih {len(filmi)} filmov.")

if __name__ == "__main__":
    zajemi()
