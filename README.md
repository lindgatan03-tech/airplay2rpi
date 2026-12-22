# airplay2rpi

AirPlay 2-mottagare på en Raspberry Pi 2 Model B V1.1 för NAD T737 (optiskt via Behringer UCA202) eller Geneva (analog 3,5 mm).

## Status

- Raspberry Pi OS Lite 32-bit (Trixie), kärna 6.18
- NQPTP och Shairport Sync 5.6.3 med AirPlay 2, byggda från källkod
- Syns som **airplay2rpi** i AirPlay. Volymen styrs på receivern/högtalaren.
- Ljudet går **bitperfekt** (16 bit/44,1 kHz) via Behringer UCA202 och optisk kabel till NAD:ens Optical 2. Pi:ns inbyggda ljud är avstängt (`dtparam=audio=off`).
- RS232-styrning via UGREEN USB-RS232-kabel (PL2303, DB9-hane rakt i T737). Receivern svarar som `T747`.
- Webbstyrning för mobilen på port 8080 (power, volym, mute, källa, lyssningsläge, display).
- NAD slås på/av i takt med TV:n via HDMI-CEC (Pi:n sitter direkt i Samsung-TV:ns HDMI 3).
- Återstår: Home Assistant.

## Installation

1. Skriv Raspberry Pi OS Lite (32-bit) med Raspberry Pi Imager, enhet Raspberry Pi 2, med användare och SSH.
   I macOS måste Imager ha behörighet till flyttbara volymer (Integritet och säkerhet).
2. Logga in, klona repot och kör:

   ```bash
   git clone https://github.com/<konto>/airplay2rpi.git
   cd airplay2rpi
   ./scripts/install.sh           # optiskt till NAD via UCA202 (standard), eller: analog
   sudo reboot
   ljudinfo.sh                    # kontroll, kör medan musik spelas
   ```

## RS232-styrning av NAD T737

UGREEN-kabelns DB9-hane går rakt i T737:ans DB9-hona (ingen adapter, ingen nollmodem) och dyker upp som `/dev/ttyUSB0`. Protokollet är NAD:s ASCII-kommandon, 115200 8N1, t.ex. `Main.Power=On` och `Main.Source=2`. T737 svarar inte på `Main.Volume=<värde>`, så volymen stegas med `Main.Volume+` och `Main.Volume-` (läses med `Main.Volume?`).

```bash
./scripts/setup-nad-control.sh   # installerar nad.py och aktiverar optiska läget med automatik
nad.py status                    # visa Power, Source, Volume, Mute
```

När AirPlay börjar spela slår `nad.py on` på receivern (med Mute), väljer källa 2, sätter volymen −25 dB och släpper Mute. Fem minuter efter sista uppspelningen stänger `nad.py off` av receivern, men bara om källa 2 fortfarande är vald. Källa och startvolym ändras högst upp i `scripts/nad.py`.

## Webbstyrning i mobilen

<img src="docs/webbstyrning.png" width="280" align="right">

```bash
./scripts/setup-nad-web.sh
```

Öppna sedan `http://airplay2streamer.local:8080` i mobilen och välj *Lägg till på hemskärmen* i Safari, så fungerar den som en app.

Med Tailscale på Pi:n (`curl -fsSL https://tailscale.com/install.sh | sh && sudo tailscale up`) nås sidan även borta och med exit node på `http://airplay2streamer:8080` (MagicDNS). Stäng av key expiry för enheten i Tailscales adminkonsol.

- Volym med ratt, reglage och ± (spärrad vid `max_volume`, standard −10 dB)
- Ström, ljud av, källa, lyssningsläge och dämpad display
- Källnamn och volymgränser ändras i `/opt/nad-web/config.json`, följt av `sudo systemctl restart nad-web`
- Webbservern och `nad.py` delar ett lås på serieporten, så AirPlay-automatiken och mobilen krockar inte
- Ingen inloggning: sidan är bara tänkt för hemnätet, eller via Tailscale utifrån

<br clear="right">

## Låtinformation (metadata) till appen och Home Assistant

```bash
./scripts/enable-metadata.sh
```

Bygger om Shairport Sync med `--with-metadata` (20–30 minuter på Pi 2, AirPlay är nere under tiden) och uppdaterar webbappen. Telefonen eller datorn skickar titel, artist, album och omslag via AirPlay. Shairport Sync skriver dem till pipen `/tmp/shairport-sync-metadata`, och `web/metadata.py` läser pipen i bakgrunden.

- `GET /api/nowplaying`: `state` (playing, paused, stopped), `title`, `artist`, `album`, `genre`, `client` (enheten som spelar), `position` och `duration` i sekunder, `cover_url`
- `GET /api/cover`: omslaget som bild (404 om inget finns)
- `GET /api/metadata-codes`: felsökning, vilka metadatakoder som kommit och när
- Med AirPlay 2 från iPhone skickas låtlängden (`core/astm`) men oftast inte förloppet (`ssnc/prgr`). Då räknas `position` från låtbytet (nytt `core/mper`), pausar räknas bort, och `position_estimated` är `true`. Spolning inne i en låt syns inte
- Appen visar en ruta *Spelas nu* överst medan något spelas: omslag, titel (två rader), artist, album, förloppsstapel med tid som räknas lokalt varje sekund och vilken enhet som spelar
- Läget sparas i `/tmp/nad-web-nowplaying.json` (+ `.cover`), så en omstart av nad-web mitt i en låt tappar inte *Spelas nu*. `/tmp` töms vid omstart av Pi:n
- Enhetsnamnet (`ssnc/snam`) skickas bara när AirPlay-anslutningen startar

Home Assistant (Lindgatan) hämtar `/api/nowplaying` varje sekund med en REST-sensor och visar låten i rutan *Spelas nu* på Media-sidan. Sensorn undantas från historiken så att databasen inte växer:

```yaml
rest:
  - resource: http://<pi-ip>:8080/api/nowplaying
    scan_interval: 1
    timeout: 2
    sensor:
      - name: "AirPlay spelas nu"
        unique_id: airplay2rpi_nowplaying
        value_template: >-
          {% if value_json.state != 'stopped' and value_json.title %}{{ value_json.title[:250] }}{% else %}{{ value_json.state }}{% endif %}
        json_attributes: [state, title, artist, album, genre, client, position, duration, cover, cover_url]

recorder:
  exclude:
    entities:
      - sensor.airplay_spelas_nu
```

Omslaget i HA hämtas av webbläsaren direkt från Pi:n via Tailscale-adressen (`http://<tailscale-ip>:8080/api/cover?v=…`), så det fungerar även borta. Fjärrkontrollen visas i HA som en iframe mot samma adress.

Ingen MQTT behövs. Metadata från Apple TV går inte den här vägen; den kommer direkt till Home Assistant via Apple TV-integrationen.

## Equalizer och ljudprofiler (CamillaDSP)

DSP-läge för AirPlay: Shairport Sync → ALSA-loopback → CamillaDSP → UCA202. I drift sedan 22 december 2026 med profilen **Varm**, vald efter lyssningstest. Apple TV går direkt till NAD:en och påverkas inte. Plan, profiler, lyssningstest och risker: [docs/camilladsp.md](docs/camilladsp.md).

```bash
./scripts/setup-camilladsp.sh        # installerar, ändrar inget i ljudvägen
./scripts/switch-output.sh dsp       # DSP på
./scripts/dsp-preset.sh varm         # byt profil från skalet
./scripts/switch-output.sh optical   # tillbaka till bitperfekt
```

Profilerna: Varm, Neutral (ingen ändring), Kväll (loudness), Mjuk och klar, Mjuk diskant, Glasvägg, Klarhet, Stram bas och Kombination. Rumskorrigering är tom tills en mätning är gjord och visas därför inte i appen och HA (`HIDDEN` i `web/dsp.py`).

### Byta profil från appen och Home Assistant

Appen har kortet *Ljudprofil (AirPlay)* med en knapp per profil. Byte sker utan avbrott: webbappen pekar om `/etc/camilladsp/active.yml` och ber CamillaDSP läsa om filen via websocket (`localhost:1234`, kommandot `Reload`). Valet ligger kvar efter omstart.

- `GET /api/dsp`: `running` (DSP på), `preset` (t.ex. `varm`), `title` (`Varm`) och `presets` (namn och titel)
- `POST /api/dsp {"preset": "varm"}` byter. Både namn och titel fungerar

Home Assistant (lägg i `configuration.yaml`, starta om HA). Ger `select.airplay_ljudprofil` att lägga på Media-sidan:

```yaml
rest:
  - resource: http://<pi-ip>:8080/api/dsp
    scan_interval: 60
    sensor:
      - name: "AirPlay ljudprofil"
        unique_id: airplay2rpi_dsp
        value_template: "{{ value_json.title }}"
        json_attributes: [running, preset, presets]

rest_command:
  airplay_ljudprofil:
    url: http://<pi-ip>:8080/api/dsp
    method: POST
    content_type: application/json
    payload: '{"preset": "{{ preset }}"}'

template:
  - select:
      - name: "AirPlay ljudprofil"
        unique_id: airplay2rpi_dsp_select
        state: "{{ states('sensor.airplay_ljudprofil') }}"
        options: "{{ (state_attr('sensor.airplay_ljudprofil', 'presets') or []) | map(attribute='title') | list }}"
        select_option:
          - action: rest_command.airplay_ljudprofil
            data:
              preset: "{{ option }}"
          - action: homeassistant.update_entity
            target:
              entity_id: sensor.airplay_ljudprofil
```

Lägg den sedan som ett kort, t.ex. `type: tile`, `entity: select.airplay_ljudprofil`, med `features: [{type: select-options}]`.

## TV-automatik via HDMI-CEC

```bash
./scripts/setup-nad-cec.sh
```

Pi:n frågar TV:n om strömläget var femte sekund via CEC. När TV:n slås på, oavsett om det sker med Apple TV-fjärren eller TV:ns egen, slås NAD:en på och `tv_source` (standard källa 1) väljs. När TV:n stängs av stängs NAD:en av, men bara om `tv_source` fortfarande är vald. Logg: `journalctl -u nad-cec -f`.

Kräver att Pi:n sitter **direkt** i TV:n (inte via T737, som varken skickar EDID eller CEC vidare), att Anynet+ är påslaget på Samsung-TV:n och att `cmdline.txt` inte har `video=…D` eller `drm.edid_firmware`, så att Pi:n läser TV:ns riktiga EDID och får rätt CEC-adress.

**TV:n ska inte gå på när Pi:n startar om.** Pi:ns firmware skickar annars "slå på TV:n" via CEC vid varje uppstart. `setup-nad-cec.sh` lägger därför till `hdmi_ignore_cec_init=1` i `config.txt`. Raden stänger bara av startpåslaget: Apple TV väcker fortfarande TV:n och NAD:en följer med som vanligt. Verifierat 17 december 2026.

Samsungen svarar ofta inte alls i djup standby, så två uteblivna svar i rad räknas som avstängd. Efter påslag skickas `Main.Source` om och om igen tills NAD:en bekräftar, eftersom T737 ibland ignorerar källbytet direkt efter uppstart.

**Källan måste vara aktiverad i NAD:en.** En avstängd källa hoppas över: `Main.Source=1` landar då på nästa aktiva källa. Källorna ställs in i NAD:ens Source Setup, som bara syns via NAD:ens HDMI-monitorutgång. RS232 kan inte läsa eller ändra dem.

| Källa | Analog | Digital | Används till |
| --- | --- | --- | --- |
| 1 (ATV) | Av | Optical 1 | Apple TV → ljudextraktor (2CH, ARC på) → optiskt |
| 2 | Audio 2 | Optical 2 | AirPlay från Pi:n via Behringer UCA202 (optiskt) |

En källa med Digital Audio inställd lyssnar bara på den digitala ingången och blir tyst utan optisk signal. Källa 2 står på Opt 2 sedan UCA202 kopplades in (`output_device = "hw:CARD=CODEC"`, PCM 100 %).

## Ljudkedjan (bitperfekt)

```
iPhone/Mac ─AirPlay 2─▶ Pi 2 (shairport-sync) ─USB─▶ Behringer UCA202 ─optiskt─▶ NAD T737 Optical 2 (NAD:ens DAC)
```

- `output_rate = 44100` och `output_format = "S16_LE"` i `alsa`-avsnittet. Utan dem väljer shairport-sync 48 kHz och samplar om allt.
- `ignore_volume_control = "yes"`: Pi:n skickar alltid full nivå, volymen tas på NAD:en (mjukvaruvolym kastar bort upplösning).
- `hw:CARD=CODEC`: direkt mot hårdvaran, ingen ALSA-omsampling. Kortet hittas på namn, så kortnumret spelar ingen roll.
- UCA202:ns PCM-mixer på 100 % (0 dB), sparad med `alsactl store`.
- UCA202 (TI PCM2902) klarar 16 bit vid 32/44,1/48 kHz, vilket räcker för AirPlay.

Kontroll medan musik spelas:

```bash
cat /proc/asound/CODEC/pcm0p/sub0/hw_params   # ska visa format: S16_LE och rate: 44100
ljudinfo.sh                                   # hela rapporten: system, ström, ljudkort, DAC, mixer, konfiguration
```

**Strömförsörjning:** Pi 2 med UCA202 och USB-RS232-kabeln behöver ett ordentligt nätaggregat (5,1 V, minst 2,5 A, kort kabel). `vcgencmd get_throttled` ska visa `0x0`; `0x50000` betyder att spänningen har varit för låg sedan senaste start, vilket kan ge avbrott i USB-ljudet. Här används IKEA-laddaren ICPSW5-40-1 med USB-C-utgången ensam (3 A): `0x0` även under uppspelning (17 december 2026). Den tidigare inkopplingen på samma laddare gav `0x50000`.

## Byta ljudutgång

```bash
./scripts/switch-output.sh optical   # NAD T737 via UCA202 (stänger av Pi:ns inbyggda ljud)
./scripts/switch-output.sh analog    # Geneva via 3,5 mm (slår på Pi:ns inbyggda ljud)
```

Skriptet ändrar `dtparam=audio` i `/boot/firmware/config.txt` och säger till när det krävs en omstart. `hdmi` fungerar fortfarande som gammalt namn för `optical`.

## Historik: HDMI-ljud och EDID

Före UCA202 gick ljudet via HDMI till T737. NAD T737 (2008) skickar ingen EDID, så Pi:n behandlade utgången som DVI och vägrade HDMI-ljud
(`Playback open error: -524`). `firmware/edid-nad.bin` är en egen EDID (720p, HDMI, LPCM stereo 32/44,1/48 kHz) som lades i
`/lib/firmware/` tillsammans med `video=HDMI-A-1:1280x720@60D drm.edid_firmware=HDMI-A-1:edid-nad.bin` i `cmdline.txt`.

Används inte längre: Pi:n sitter nu direkt i TV:n för CEC, och de raderna måste då **inte** finnas i `cmdline.txt` (se TV-automatiken ovan). Installationsskriptet lägger inte längre till dem.

## Filer

| Fil | Innehåll |
| --- | --- |
| `docs/overlamning.md` | Överlämning: hårdvara, kopplingar, beteende, fallgropar och kommandon |
| `config/shairport-sync.optical.conf` | Konfiguration för NAD T737 via UCA202 (optiskt, bitperfekt) |
| `config/shairport-sync.analog.conf` | Konfiguration för Geneva via 3,5 mm |
| `firmware/edid-nad.bin` | Egen EDID från HDMI-tiden (används inte längre) |
| `scripts/install.sh` | Installerar allt från ett nytt kort |
| `scripts/switch-output.sh` | Byter mellan optisk och analog utgång, inkl. `dtparam=audio` |
| `scripts/ljudinfo.sh` | Diagnos av ljudkedjan (installeras som `/usr/local/bin/ljudinfo.sh`) |
| `scripts/nad.py` | Styr T737 via RS232: on, off, status |
| `scripts/setup-nad-control.sh` | Installerar RS232-styrningen och automatiken |
| `scripts/setup-nad-web.sh` | Installerar webbstyrningen (port 8080) |
| `scripts/setup-camilladsp.sh` | Installerar CamillaDSP och ALSA-loopback (DSP-läget) |
| `scripts/dsp-preset.sh` | Byter CamillaDSP-förinställning |
| `config/camilladsp/` | Förinställningar för CamillaDSP |
| `scripts/enable-metadata.sh` | Bygger om Shairport Sync med metadata och slår på låtinformationen |
| `scripts/setup-nad-cec.sh` | Installerar TV-automatiken via HDMI-CEC |
| `web/` | Webbserver (Flask), sida, `metadata.py` (låtinformation), `dsp.py` (ljudprofiler) och `config.json` |
