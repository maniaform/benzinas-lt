import os
import requests

ENA_API_URL = "".join(["https://", "api-degalukainos.ena", ".lt/api/v1/read/prices/latest"])
ENA_WEB_URL = "".join(["https://", "www.ena", ".lt"])
ENA_APP_URL = "".join(["https://", "degalukainos.ena", ".lt"])

def isvalyti_savivaldybe(sav_pavadinimas, adresas):
    if adresas and "," in adresas:
        pirmas_zodis = adresas.split(",")[0].strip()
        if len(pirmas_zodis) > 2 and not any(c.isdigit() for c in pirmas_zodis):
            return pirmas_zodis
    s = (sav_pavadinimas or "").replace(" m. sav.", "").replace(" r. sav.", " r.").strip()
    return s

def gauti_duomenis_per_narsykle():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("Playwright neįdiegtas – praleidžiama naršyklės paieška.")
        return []

    gauti_irasai = []
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36")
            page = context.new_page()

            def gaudyti_atsaka(response):
                if "prices/latest" in response.url and response.status == 200:
                    try:
                        data = response.json().get("data", [])
                        if data:
                            gauti_irasai.extend(data)
                    except Exception:
                        pass

            page.on("response", gaudyti_atsaka)
            page.goto(ENA_APP_URL, wait_until="networkidle", timeout=35000)
            page.wait_for_timeout(3000)
            browser.close()
    except Exception as e:
        print("Playwright nuskaitymo pastaba:", e)

    return gauti_irasai

def isgauti_kainas(obj, irasas):
    if isinstance(obj, dict):
        # Jei objekte yra pora (fuel_type / name / code) ir (price / value)
        kuro_pav = str(
            obj.get("fuel_type") or obj.get("type") or obj.get("code") or obj.get("name") or obj.get("title") or ""
        ).lower()
        kaina_val = obj.get("price") if obj.get("price") is not None else obj.get("value")
        if kuro_pav and kaina_val is not None and not isinstance(kaina_val, (dict, list)):
            try:
                k = round(float(kaina_val), 3)
                if 0.4 < k < 3.5:
                    if "95" in kuro_pav:
                        irasas["a95"] = k
                    elif "98" in kuro_pav:
                        irasas["a98"] = k
                    elif "dyzel" in kuro_pav or "diesel" in kuro_pav or kuro_pav == "d":
                        irasas["diesel"] = k
                    elif "snd" in kuro_pav or "duj" in kuro_pav or "lpg" in kuro_pav:
                        irasas["lpg"] = k
            except (TypeError, ValueError):
                pass

        for k, v in obj.items():
            kl = str(k).lower()
            if isinstance(v, (dict, list)):
                isgauti_kainas(v, irasas)
            elif v is not None and any(x in kl for x in ["95", "98", "dyzel", "diesel", "lpg", "snd", "duj"]):
                try:
                    kaina = round(float(v), 3)
                    if 0.4 < kaina < 3.5:
                        if "95" in kl:
                            irasas["a95"] = kaina
                        elif "98" in kl:
                            irasas["a98"] = kaina
                        elif "dyzel" in kl or "diesel" in kl:
                            irasas["diesel"] = kaina
                        elif "lpg" in kl or "snd" in kl or "duj" in kl:
                            irasas["lpg"] = kaina
                except (TypeError, ValueError):
                    pass
    elif isinstance(obj, list):
        for el in obj:
            isgauti_kainas(el, irasas)

def surinkti_visas_degalines_tiesiogiai(dabar_str):
    visi_irasai = []
    token = os.environ.get("ENA_API_TOKEN")

    if token:
        headers = {
            "Authorization": token if token.startswith("Bearer ") else f"Bearer {token}",
            "Accept": "application/json",
            "User-Agent": "Mozilla/5.0"
        }
        try:
            res = requests.get(ENA_API_URL, headers=headers, timeout=20)
            if res.ok:
                visi_irasai = res.json().get("data", [])
                print(f"Gauta {len(visi_irasai)} oficialių kainų įrašų per tiesioginį ENA.lt API.")
            else:
                print(f"Tiesioginis API grąžino {res.status_code}. Jungiamasi per naršyklę...")
        except Exception as e:
            print("Klaida jungiantis prie tiesioginio API:", e)

    if not visi_irasai:
        visi_irasai = gauti_duomenis_per_narsykle()
        if visi_irasai:
            print(f"Gauta {len(visi_irasai)} oficialių kainų įrašų per naršyklę iš degalukainos.ena.lt!")

    if not visi_irasai:
        return []

    print("Pilnas 1-ojo įrašo pavyzdys:", str(visi_irasai[0]))

    degalines_map = {}

    for item in visi_irasai:
        tinklas = (
            item.get("gas_station_name")
            or item.get("company_name")
            or item.get("brand")
            or item.get("network")
            or item.get("title")
            or (item.get("company", {}).get("name") if isinstance(item.get("company"), dict) else "")
            or (item.get("gas_station", {}).get("name") if isinstance(item.get("gas_station"), dict) else "")
            or ""
        ).strip()

        adresas = (
            item.get("address")
            or item.get("street")
            or (item.get("gas_station", {}).get("address") if isinstance(item.get("gas_station"), dict) else "")
            or ""
        ).strip()

        savivaldybe = (
            item.get("municipality")
            or item.get("city")
            or (item.get("municipality", {}).get("name") if isinstance(item.get("municipality"), dict) else "")
            or ""
        )

        laikas = item.get("submitted_at") or item.get("updated_at") or item.get("date") or dabar_str

        if not tinklas or not adresas:
            continue

        raktas = f"{tinklas.lower()}_{adresas.lower()}"
        if raktas not in degalines_map:
            degalines_map[raktas] = {
                "network": tinklas,
                "logo_url": item.get("logo_url") or "",
                "city": isvalyti_savivaldybe(savivaldybe, adresas),
                "address": adresas,
                "a95": None,
                "a98": None,
                "diesel": None,
                "lpg": None,
                "time": laikas,
                "source": "Lietuvos energetikos agentūra (ena.lt)",
                "source_url": ENA_WEB_URL
            }

        isgauti_kainas(item, degalines_map[raktas])

        if str(laikas) > str(degalines_map[raktas]["time"]):
            degalines_map[raktas]["time"] = laikas

    rezultatas = list(degalines_map.values())
    su_kainomis = sum(1 for d in rezultatas if d["a95"] or d["diesel"] or d["lpg"])
    print(f"Sugrupuota į {len(rezultatas)} degalinių (iš jų su kainomis: {su_kainomis})!")
    return rezultatas
