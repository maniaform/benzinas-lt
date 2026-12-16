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

    degalines_map = {}

    for item in visi_irasai:
        tinklas = (
            item.get("gas_station_name")
            or (item.get("company", {}).get("name") if isinstance(item.get("company"), dict) else "")
            or ""
        ).strip()

        adresas = (item.get("address") or "").strip()
        savivaldybe = item.get("municipality") or ""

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
                "time": dabar_str,
                "source": "Lietuvos energetikos agentūra (ena.lt)",
                "source_url": ENA_WEB_URL
            }

        prices_obj = item.get("prices")
        if isinstance(prices_obj, dict):
            naujausias_laikas = ""
            for kuro_raktas, info in prices_obj.items():
                if not isinstance(info, dict):
                    continue
                try:
                    kaina = round(float(info.get("price")), 3)
                except (TypeError, ValueError):
                    continue

                if kaina <= 0:
                    continue

                kl = kuro_raktas.lower()
                if "95" in kl:
                    degalines_map[raktas]["a95"] = kaina
                elif "98" in kl:
                    degalines_map[raktas]["a98"] = kaina
                elif "dyzel" in kl or "diesel" in kl:
                    degalines_map[raktas]["diesel"] = kaina
                elif "snd" in kl or "lpg" in kl or "duj" in kl:
                    degalines_map[raktas]["lpg"] = kaina

                sub_at = str(info.get("submitted_at") or "")
                if sub_at > naujausias_laikas:
                    naujausias_laikas = sub_at

            if naujausias_laikas:
                degalines_map[raktas]["time"] = naujausias_laikas[:16]

    rezultatas = list(degalines_map.values())
    su_kainomis = sum(1 for d in rezultatas if d["a95"] or d["diesel"] or d["lpg"])
    print(f"Sugrupuota į {len(rezultatas)} degalinių (iš jų su kainomis: {su_kainomis})!")
    return rezultatas
