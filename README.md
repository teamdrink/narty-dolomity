# Narty – Włochy i Austria: ranking noclegów z Booking.com

Program przeszukuje Booking.com (tylko Booking) dla terminu **16.01.2027 – 23.01.2027, 7 dorosłych**:
- 12 rejonów **Dolomiti Superski** (~55 miejscowości, lista w `booking_narty.py`),
- pozostałe ośrodki narciarskie **we Włoszech i w Austrii** z co najmniej 5 wyciągami
  (~180 ośrodków, ~220 miejscowości, lista w `osrodki_osm.json`, wyznaczona z OpenStreetMap),

a następnie tworzy lokalną stronę `ranking.html` z rankingiem ofert i mapą tras.

## Uruchomienie

```
pip install -r requirements.txt
python -m playwright install chromium
python booking_narty.py
```
albo dwuklik na `uruchom.bat`. Pełne wyszukiwanie trwa ok. 1,5–2 godzin (3 miejscowości równocześnie).

Opcje:
- `--widoczna` – pokazuje okno przeglądarki (przydatne, gdy Booking zablokuje tryb ukryty)
- `--tylko-strona` – nie pobiera danych ponownie, tylko przebudowuje `ranking.html` z `dane_booking.json`
- `--miejscowosci Canazei "Selva di Val Gardena"` – przeszukuje tylko wybrane miejscowości
- `--dolacz` – przeszukuje tylko ośrodki spoza Dolomiti Superski i dołącza je do zapisanych danych
- `--nie-otwieraj` – nie otwiera strony automatycznie

Termin, liczbę osób, walutę i liczbę równoległych wyszukiwań (`PARALLEL`) zmienisz na górze pliku `booking_narty.py`.

## Jak uruchomić program

Program działa bez AI: to zwykły skrypt w Pythonie, nie potrzebuje żadnego klucza API.

1. Zmień termin na górze `booking_narty.py` (sekcja `KONFIGURACJA`), np.:

   ```python
   CHECKIN = "2028-01-15"
   CHECKOUT = "2028-01-22"
   ADULTS = 7
   ```

   Termin jest też wpisany na początku tego pliku README, ale tam to tylko opis i nie wpływa na działanie.

2. Na tym samym komputerze wystarczy dwuklik na `uruchom.bat`.

   Na nowym komputerze zainstaluj Pythona z python.org (zaznacz „Add to PATH”), potem:

   ```
   pip install -r requirements.txt
   python -m playwright install chromium
   ```

## Ranking

Każda oferta dostaje 0–100 pkt z trzech składowych (wagi ustawiasz suwakami na stronie):
- **cena** za osobę/noc (całkowita cena pobytu z Bookinga, z opłatami),
- **ocena gości** Booking 1–10 (korygowana liczbą opinii),
- **odległość od wyciągu** – wartość podawana przez Booking („X m from ski lift”); gdy jej brak –
  szacunek w linii prostej do najbliższego wyciągu z OpenStreetMap.

Ceny są też przeliczone na złotówki po średnim kursie NBP z dnia budowania strony.

Na stronie są filtry (kraj, ośrodek, maks. cena, min. ocena, maks. odległość, tylko całe lokale,
tylko jeden lokal dla całej grupy), sortowanie po kolumnach i mapa z noclegami, trasami zjazdowymi
(kolory trudności) i wyciągami (`mapa_narciarska_osm.json`, dane © OpenStreetMap).
