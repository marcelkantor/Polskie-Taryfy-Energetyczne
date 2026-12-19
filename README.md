# Polskie Taryfy Energetyczne

Integracja Home Assistant do prostego monitorowania polskich taryf energetycznych na potrzeby automatyzacji EMS.

## Instalacja przez HACS

1. Dodaj to repozytorium jako custom repository typu `Integration`.
2. Zainstaluj integrację `Polskie Taryfy Energetyczne`.
3. Uruchom ponownie Home Assistant.
4. Dodaj integrację z poziomu `Ustawienia -> Urządzenia i usługi`.

## Obsługiwane taryfy

- **G11** — według operatora: ENEA, ENERGA, PGE, E.ON, TAURON (jeden preset cenowy na operatora).
- **G12 i G12w** — średnie ceny dla Polski (jeden preset `average`).
- **G13** — TAURON (trzy strefy: `medium` = szczyt przedpołudniowy, `high` = szczyt popołudniowy, `low` = pozostałe godziny doby).
- **G14dynamic** — TAURON (stawki dystrybucji S1–S4 + harmonogram PSE Energetyczny Kompas, opcjonalny sensor ceny energii/RCE).
- **Własne ceny brutto** — niezależnie od taryfy; dla G13 podaje się cenę wysoką, średnią i niską.

## Ceny i presety

- Ceny są wyrażone w **PLN/kWh brutto**. Presety G11/G12/G12w/G13 obejmują zmienne składniki rachunku: energię, zmienną dystrybucję, opłaty jakościową/OZE/kogeneracyjną, akcyzę i VAT. Preset G14dynamic obejmuje wyłącznie zmienną stawkę dystrybucji. **Nie obejmują** opłat stałych: składnika stałego sieci, abonamentów, opłaty mocowej ani opłaty przejściowej.
- Presety są zapisane lokalnie w katalogu `custom_components/polskie_taryfy_energetyczne/data/` w plikach `presets_RRRR.json`. Integracja nie pobiera cen z sieci przy starcie (poza harmonogramem PSE dla G14dynamic).
- Każdy plik presetów ma okres ważności `valid_from` / `valid_to`. Dla bieżącej daty wybierany jest preset z aktywnym okresem; jeśli dla danej taryfy nie ma jeszcze presetu na nowy rok, używany jest ostatni dostępny zestaw, a atrybuty encji pokazują, że dane są nieaktualne.
- **Dane na 2026 r.**: wszystkie obsługiwane taryfy.
- **Dane na 2027 r.**: wszystkie obsługiwane taryfy:
  - G11: ENEA 0.97, ENERGA 1.09, PGE 1.09, E.ON 0.96, TAURON 0.96 zł/kWh,
  - G12: `high = 1.18`, `low = 0.63`; G12w: `high = 1.27`, `low = 0.66` (średnie dla Polski),
  - G13 TAURON: `high = 1.48`, `medium = 0.89`, `low = 0.63`,
  - G14dynamic TAURON: `s1 = 0.0274`, `s2 = 0.1121`, `s3 = 0.5032`, `s4 = 3.0798`.
- Ceny G11/G12/G12w/G13 są zaokrąglone do dwóch miejsc po przecinku, a G14dynamic do czterech. Wartości G13 w 2026 r.: `high = 1.50`, `medium = 0.90`, `low = 0.63`; w 2027 r.: `high = 1.48`, `medium = 0.89`, `low = 0.63` (z zaokrąglenia zmiennych składników brutto; może się różnić o maks. 0,005 zł/kWh od wartości niezaokrąglonej).
- **Dane G11/G12/G12w na 2027 r. pochodzą z cena-pradu.pl.** Wartości G11 ENEA/ENERGA oraz średnie G12/G12w warto ponownie sprawdzić po zakończeniu postępowań URE dla Enei Sprzedaż i Energi-Obrót (na 19.12.2026 nadal w toku).
- **G13 dotyczy sprzedawcy TAURON Sprzedaż sp. z o.o. (Kraków)**. TAURON Sprzedaż GZE sp. z o.o. (Gliwice) ma odrębną taryfę sprzedawcy z innymi cenami energii G13 — wtedy należy użyć własnych cen brutto.

Atrybuty encji związane z ważnością presetu: `preset_year`, `preset_valid_from`, `preset_valid_to`, `preset_valid` (dla własnych cen: `preset_year = null`, `preset_valid = null`).

## Strefy cenowe

Integracja opisuje ceny przez strefy cenowe, a nie wyłącznie przez porę dnia.

Dla **G13** (TAURON Dystrybucja, 2026 i 2027) w dni robocze od poniedziałku do piątku:

| Strefa w integracji | Znaczenie | Zima (1.10–31.03) | Lato (1.04–30.09) |
|---|---|---|---|
| `medium` | szczyt przedpołudniowy | 07:00–13:00 | 07:00–13:00 |
| `high` | szczyt popołudniowy | 16:00–21:00 | 19:00–22:00 |
| `low` | pozostałe godziny doby | 00:00–07:00, 13:00–16:00, 21:00–24:00 | 00:00–07:00, 13:00–19:00, 22:00–24:00 |

Cała doba w soboty, niedziele i inne dni ustawowo wolne od pracy jest w strefie `low`. Granice przedziałów są półotwarte, np. 21:00 zimą należy już do `low`.

Dla G12/G12w i pozostałych taryf używany jest dotychczasowy harmonogram integracji. Dla G11 używana jest strefa `single`.

## Zmiana taryfy i cen

Po instalacji przejdź do `Ustawienia -> Urządzenia i usługi -> Polskie Taryfy Energetyczne -> Konfiguruj`.

W opcjach integracji można zmienić źródło cen, taryfę, operatora dla presetów G11/G13/G14dynamic, sensor zużycia energii oraz własne ceny brutto. Po zapisaniu Home Assistant przeładuje wpis integracji i sensory zaczną używać nowych wartości. Dla presetu G13 operator jest ustawiany na `tauron`.

Dla własnych cen G13: `high_rate` = szczyt popołudniowy, `medium_rate` = szczyt przedpołudniowy, `low_rate` = pozostałe godziny doby. Dla G11 używana jest tylko cena wysoka (jednostrefowa); dla G12/G12w — wysoka i niska.

## Encje EMS

- `current_energy_price`, `current_purchase_price` — bieżąca cena brutto (dla G14dynamic odpowiednio cena dystrybucji i pełna cena zakupu z opcjonalnym sensorem energii/RCE),
- `current_price_zone` — `single` / `low` / `medium` / `high` / `s1`–`s4`,
- `next_price_zone_change` — znacznik czasu następnej zmiany strefy (wyszukiwanie obejmuje też weekendy, święta i dłuższe okresy niż 48 h),
- `minutes_to_price_zone_change` — czas do zmiany strefy; odświeżany co 30 sekund (nie tylko przy pollingu koordynatora),
- `forecast_min_price`, `forecast_max_price`, `forecast_average_price` — statystyki harmonogramu na najbliższe 24 h,
- `current_hour_cost` — szacunek kosztu na podstawie wartości sensora energii/mocy i bieżącej ceny (bez rozliczania okien godzinowych),
- sensory binarne: `low_price_zone`, `price_below_forecast_average`.

## Testy

Testy jednostkowe nie wymagają zainstalowanego Home Assistant. Wymagają pakietu `voluptuous` (Home Assistant ma go w swoich zależnościach):

```powershell
python -m pip install voluptuous
python -m unittest discover -s tests -t . -v
```

CI (GitHub Actions) uruchamia je obok walidacji hassfest i HACS.

## Źródła

- G11 (2026 i 2027): http://cena-pradu.pl/tabela.html
- G12 i G12w (2026 i 2027): http://cena-pradu.pl/taryfy.html
- G13/TAURON 2026:
  - URE — decyzja dla TAURON Sprzedaż z 17.12.2025: https://bip.ure.gov.pl/download/3/20340/TauronSprzedaz.pdf
  - TAURON Dystrybucja — wyciąg z taryfy 2026 dla grup G: https://www.tauron-dystrybucja.pl/-/media/offer-documents/dystrybucja/aktualna-taryfa/wyciag-z-taryfy-td-sa-na-rok-2026-dla-odbiorcow-grup-g.ashx
- G13/TAURON 2027:
  - URE — taryfa TAURON Sprzedaż z 17.12.2026: https://bip.ure.gov.pl/download/3/21400/TauronSprzedaz.pdf
  - URE — taryfa TAURON Dystrybucja z 17.12.2026: https://bip.ure.gov.pl/download/3/21397/TauronDystrybucja.pdf
- G14dynamic: https://www.tauron-dystrybucja.pl/grupa-taryfowa-g14dynamic oraz https://api.raporty.pse.pl/api/pdgsz; stawki dystrybucji 2027: https://bip.ure.gov.pl/download/3/21397/TauronDystrybucja.pdf

Presety są zapisane lokalnie w integracji; integracja nie scrapuje stron przy starcie Home Assistant.
