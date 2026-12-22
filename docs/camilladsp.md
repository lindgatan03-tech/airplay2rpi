# Equalizer och rumskorrigering med CamillaDSP (gren `camilladsp`)

**I drift sedan 22 december 2026** med profilen Varm. Grenen är ihopslagen med `main`.

Plan för att lägga en equalizer och rumskorrigering mellan Shairport Sync och UCA202, för AirPlay till NAD T737 med Audio Pro Stage 5. Ihopslagen med `main` 22 december 2026 efter lyssningstest.

## Varför

- T737 har bara bas, diskant och tone defeat. Det finns ingen equalizer med flera band, varken på panelen eller via RS232.
- I ett rum på 10–15 m² med golvhögtalare blir basen nästan alltid ojämn, med några toppar som "dånar". Att sänka dem efter en mätning är den största förbättringen som finns kvar i kedjan.
- Gäller bara AirPlay. Apple TV går via extraktorn direkt till NAD Optical 1 och påverkas inte.

## Ljudvägen

```
I dag (bitperfekt):   Shairport Sync → hw:CARD=CODEC (UCA202) → optiskt → NAD Opt 2
Med DSP:              Shairport Sync → hw:Loopback,0 ⇢ hw:Loopback,1 → CamillaDSP → UCA202 → optiskt → NAD Opt 2
```

- **ALSA-loopback** (`snd-aloop`) är ett virtuellt ljudkort som kopplar Shairport Sync till CamillaDSP.
- Allt går i 44,1 kHz/16 bit som i dag, utan omsampling.
- **Neutral** har gain 0 dB och ingen dither, så samplen går oförändrade igenom.
- Förinställningar som ändrar ljudet har 3–6 dB marginal före förstärkningar och dither till 16 bit.
- CamillaDSP lägger till ungefär 50 ms fördröjning, och Shairport Sync kompenserar för den (`audio_backend_latency_offset_in_seconds = -0.05`).
- Volymen styrs som förut på NAD:en. CamillaDSP rör inte volymen.

## Filer i grenen

| Fil | Gör |
| --- | --- |
| `scripts/setup-camilladsp.sh` | Laddar `snd-aloop` och laddar ner CamillaDSP för armv7 (Pi 2). Bygger förinställningarna till `/etc/camilladsp/` och kontrollerar dem med `camilladsp --check`. Installerar tjänsten men startar den inte |
| `scripts/switch-output.sh dsp` | Slår på DSP-läget: Shairport Sync till loopback och CamillaDSP startas |
| `scripts/switch-output.sh optical` | Tillbaka till bitperfekt. CamillaDSP stoppas och släpper UCA202 |
| `scripts/dsp-preset.sh <namn>` | Byter förinställning (länken `active.yml` och omstart, ungefär 1 s tystnad) |
| `config/shairport-sync.dsp.conf` | Som optical-konfigurationen, men ut på `hw:Loopback,0` |
| `config/camilladsp/_devices.yml` | Gemensam enhetsdel (loopback in, UCA202 ut, 44,1 kHz, S16_LE) |
| `config/camilladsp/neutral.yml` | Ingen ändring, för jämförelse |
| `config/camilladsp/kvall.yml` | Låg volym: lowshelf +5 dB vid 100 Hz, highshelf +2 dB vid 8 kHz, −6 dB marginal |
| `config/camilladsp/stram.yml` | Experimentell, utan mätning: −3 dB vid 50 Hz (Q 1,4) och lowshelf −2 dB under 120 Hz. Bara sänkningar |
| `config/camilladsp/klarhet.yml` | Experimentell: −2 dB vid 250 Hz (gröt), +1,5 dB vid 3 kHz (närvaro), −2 dB marginal |
| `config/camilladsp/glas.yml` | Experimentell, bara höger kanal: −0,5 dB och highshelf −2 dB över 4 kHz mot glasväggens reflex |
| `config/camilladsp/mjuk.yml` | Glasvägg plus −1,5 dB vid 3,5 kHz och −1 dB över 8 kHz på båda kanalerna, mot skrän i trummor och hihat |
| `config/camilladsp/piano.yml` | Mjuk och klar: som mjuk, plus −2 dB vid 250 Hz och +1 dB vid 1,2 kHz för klarare piano; skrän-sänkningen −1 dB |
| `config/camilladsp/varm.yml` | Mjukare: −2,5 dB brett vid 3 kHz, −1,5 dB över 8 kHz, +1 dB vid 1 kHz, −1 dB vid 250 Hz, glas på höger |
| `config/camilladsp/kombo.yml` | Stram bas + Klarhet på båda kanalerna och Glasvägg på höger |
| `config/camilladsp/rum.yml` | Rumskorrigering. Fyra sänkningar som fylls i efter mätningen (alla står på 0 dB nu) |
| `web/camilladsp.service` | systemd-tjänst. Websocket på port 1234, bara localhost |

## Experimentella förinställningar utan mätning (22 december 2026)

Utan mätmikrofon går det inte att hitta rummets exakta toppar, så de här är breda och försiktiga (högst 3 dB). Målet är en tydligare ljudbild: mindre basmatta, mindre gröt i nedre mellanregistret och mindre ljus höger sida från glasväggen. Alla är kontrollerade med `camilladsp --check` (CamillaDSP 4.1).

Så jämför du:

1. Samma låt och samma volym. Förinställningar med sänkningar låter tystare, och det som är starkare låter nästan alltid "bättre". Höj NAD:en 1–2 dB för Stram bas.
2. Byt med `./scripts/dsp-preset.sh <namn>` och lyssna 1–2 minuter per läge, med Neutral emellan.
3. Lyssna efter: hörs sången som en punkt i mitten? Hörs enskilda instrument? Är basen fast eller dånig?
4. Prova i ordningen glas, klarhet, stram och sist kombo.

### Lyssningstest 22 december 2026

DSP-läget är igång på Pi:n (CamillaDSP 4.1.3, ca 14 % processor, `throttled=0x0`). Valet blev **varm**:

- **glas:** lite mjukare, men hihat och trummor i Tracy Chapman lät skräniga.
- **mjuk:** inte skränigt, men pianot kunde vara klarare.
- **piano:** Diana Krall godkänd, klockorna i Pink Floyd – Time utspridda i rummet. Elgitarren i Dire Straits (efter 4.30) lät hård.
- **varm:** gitarren bättre, trummor och piano bra. Vald som aktiv förinställning.

Förinställningen ligger kvar efter omstart (länken `/etc/camilladsp/active.yml`).

## Steg

### 1. Installera och prova Neutral (en kväll)

```bash
cd ~/airplay2rpi && git fetch && git checkout camilladsp
./scripts/setup-camilladsp.sh
./scripts/switch-output.sh dsp
```

- Spela via AirPlay. `ljudinfo.sh` ska visa `S16_LE`, `rate: 44100` på UCA202.
- `systemctl status camilladsp` ska visa *active*. `top` ska visa några procent processor för camilladsp.
- Lyssna: Neutral ska låta exakt som i dag.
- Prova `./scripts/dsp-preset.sh kvall` och tillbaka till `neutral`.
- Kontrollera att NAD:en slås på av AirPlay som förut. `nad.py` och sessionskontrollen är oförändrade.

### 2. Mäta rummet (REW)

- **Utrustning:** Yamahas YPAO-mikrofon från landet och MacBook Air. **Boya BY-CIP fungerar inte** (provat 21 december 2026): YPAO-mikrofonen har en 2-polig kontakt (TS), och adaptern kortsluter då mikrofonpolen. Använd i stället ett USB-ljudkort med separat mikrofoningång (rosa uttag), eller en USB-mätmikrofon (UMIK-1/2) med kalibreringsfil. Ingången väljs i REW.
- **REW** (Room EQ Wizard, gratis) på Macen. Ingång: Extern mikrofon. Utgång: AirPlay till airplay2rpi. Ställ in AirPlay-fördröjningen med REW:s timing reference eller acoustic timing.
- **Förinställning:** kör mätningen med **Neutral**, så att rummet mäts som det är.
- **Mikrofonen** står i lyssningsplatsen i öronhöjd och pekar upp i taket. Mät 3–5 punkter runt soffan och ta medelvärdet ("Average the responses").
- **Svep:** 20 Hz–20 kHz, nivå runt 75 dB vid lyssningsplatsen. NAD:en kör Stereo, fronterna står på Large och det finns ingen sub.
- **REW EQ:** equalizer *Generic*, målkurva med lätt basförstärkning ("house curve"). Låt REW bara sänka (max boost 0 dB) och bara under cirka 300 Hz. Det räcker med 3–6 filter.
- **Export:** "Export filter settings as text". Filen skickas till Claude, som för in värdena i `rum.yml`.

Begränsning: YPAO-mikrofonen har ingen kalibreringsfil. Den mäter tillräckligt rakt i basen, där korrigeringen görs, men vi korrigerar inte diskanten efter den.

### 3. Lyssna och justera

- Jämför `neutral` och `rum` med samma låtar och samma volym.
- Mät gärna en gång till med `rum` aktiv för att se att topparna har försvunnit.

### 4. Styra från appen och HA (klart 22 december 2026)

- `GET /api/dsp` listar profilerna och vilken som är aktiv, `POST /api/dsp {"preset": "varm"}` byter (`web/dsp.py`).
- Appen har kortet *Ljudprofil (AirPlay)* med en knapp per profil. HA får `select.airplay_ljudprofil`, YAML i README.
- Byte sker via CamillaDSP:s websocket (localhost:1234, `Reload`) utan omstart och utan avbrott. `setup-camilladsp.sh` ger användaren skrivrätt i `/etc/camilladsp` så att webbappen kan peka om `active.yml`.

### 5. In i `main` (klart 22 december 2026)

Grenen slogs ihop när steg 1 och 3 fungerade och ljudet blev bättre (steg 2, mätningen, är inte gjord). Kravet var att steg 1–3 fungerar, Pi:n mår bra (`throttled=0x0`, ingen hackighet) och det låter bättre. Fram till dess gäller `main`, och Pi:n kan alltid gå tillbaka:

```bash
./scripts/switch-output.sh optical      # bitperfekt igen, CamillaDSP stoppas
git checkout main
```

## Risker och hur de hanteras

| Risk | Hantering |
| --- | --- |
| Överstyrning vid förstärkning | Marginal (−3 till −6 dB) först i varje förinställning. Rumskorrigeringen bara sänker |
| Hack eller avbrott på Pi 2 | `chunksize 1024`, `queuelimit 4` och realtidsprioritet. Kontrollera med `top` och `journalctl -u camilladsp` |
| UCA202 upptagen | CamillaDSP håller UCA202 öppen. `switch-output.sh` stoppar alltid CamillaDSP i optical- och analog-läge |
| Ljud och bild i otakt vid AirPlay-video från Macen | Fördröjningen (cirka 50 ms) kompenseras i Shairport Sync |
| Fel förinställning | `dsp-preset.sh` kontrollerar filen med `camilladsp --check` innan den byter |
