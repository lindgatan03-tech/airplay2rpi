# Överlämning: airplay2rpi och NAD T737

**Status 22 december 2026:** allt i drift fungerar. AirPlay går via CamillaDSP med ljudprofilen **Varm**, vald efter lyssningstest, och profilen kan bytas i appen och HA. Kvar är rummets akustik, en eventuell mätning, `airplay_volume` och grammofonen, se Öppna punkter.

En Raspberry Pi 2 gör NAD T737-receivern till en AirPlay 2-mottagare med RS232-styrning, mobilapp och automatisk start från Apple TV via HDMI-CEC. Allt fungerar per 17 december. Dokumentet sammanfattar hur allt hänger ihop, så att arbetet kan fortsätta utan att läsa hela historiken.

## Hårdvara och kopplingar

| Del | Kopplas | Anmärkning |
| --- | --- | --- |
| Raspberry Pi 2 Model B V1.1 | Ethernet, micro-USB-ström | Värdnamn airplay2streamer, fast IP på hemnätet, Tailscale |
| Strömförsörjning | IKEA-laddare ICPSW5-40-1, USB-C-utgången ensam (3 A) | Gav `throttled=0x50000` efter att UCA202 kopplades in. På USB-C-utgången ensam: 0x0, även under uppspelning (17 december) |
| UGREEN CR104 USB–RS232 (PL2303) | Pi USB → T737 RS232 | /dev/ttyUSB0, 115200 8N1 |
| Behringer UCA202 | Pi USB → optiskt → NAD Optical 2 | `hw:CARD=CODEC`, PCM 100 %. Inkopplad 15 december |
| HDMI | Pi → Samsung HDMI 3 | Bara för CEC, ingen bild eller ljud |
| Ljudextraktor | Apple TV → extraktor → Samsung HDMI 1 | Omkopplare 2CH, ARC på, optiskt ut → NAD Optical 1 |
| NAD analog monitorutgång 1 | Via analog-HDMI-omvandlare → Samsung HDMI 2 | Bara för NAD:ens OSD-meny, behövs sällan |
| Högtalare | NAD fronter | Audio Pro Stage 5 (golvhögtalare, körsbär), inkopplade 16 december 2026. Ersätter de små Grundig-högtalarna från 90-talet. Ingen sub |

| NAD-källa | Namn | Analog | Digital | Användning |
| --- | --- | --- | --- | --- |
| 1 | ATV | Av | Opt 1 | Apple TV via extraktorn |
| 2 | Airplay | Audio 2 | Opt 2 | Pi:n via UCA202 |
| 3–5 | Lediga |  |  | Grammofon planeras, kräver phono-steg |
| 6 | Avstängd |  |  |  |

## Mjukvara, filer och inställningar

Raspberry Pi OS Lite 32-bit (Trixie), kernel 6.18. All egen kod finns i repot och installeras med `scripts/setup-nad-*.sh`. Efter en ändring i repot: `git pull` i `~/airplay2rpi`, kopiera filen till rätt plats och starta om tjänsten.

| Tjänst eller fil | Plats på Pi:n | Gör |
| --- | --- | --- |
| shairport-sync 5.6.3 + nqptp | byggda från källkod | AirPlay 2. Byggs med `--with-metadata` för låtinformation (`scripts/enable-metadata.sh`) |
| `/etc/shairport-sync.conf` |  | DSP-läge (sedan 22 dec): ut på `hw:Loopback,0`. Bitperfekt läge: ut på `hw:CARD=CODEC`. Kör `nad.py on` före aktivt läge och vid varje uppspelningsstart, `nad.py off` efter 300 s. `wait_for_completion = "no"` |
| `nad.py` | `/usr/local/bin/` | `on`, `off`, `status`. Läser config.json varje gång |
| nad-web (`app.py`, `nadlib.py`, `metadata.py`) | `/opt/nad-web/` | Mobilapp och REST-API på port 8080. Läser av NAD:en varannan sekund i bakgrunden och svarar från minnet. Läser låtinformation från `/tmp/shairport-sync-metadata` och visar den på `/api/nowplaying` och `/api/cover` |
| camilladsp 4.1.3 | `/usr/local/bin/`, profiler i `/etc/camilladsp/` | Läser loopback, filtrerar och spelar ut på UCA202. Aktiv profil = länken `active.yml` (Varm). Websocket på `localhost:1234` |
| nad-web: `dsp.py` | `/opt/nad-web/` | `GET/POST /api/dsp`: lista och byt ljudprofil utan avbrott |
| nad-cec (`cec_watch.py`) | `/opt/nad-web/` | Läser TV:ns ström via CEC var 3:e sekund och skriver `/run/nad-tv-state.json` |
| `config.json` | `/opt/nad-web/` | Alla inställningar, se nedan |
| Lås | `/run/lock/nad-serial.lock` | Delas av alla program som pratar med serieporten |
| tailscaled |  | Åtkomst borta, MagicDNS-namn airplay2streamer |

Viktiga värden i `config.json`:

```json
"max_volume": -10, "min_volume": -80,
"airplay_source": 2, "airplay_volume": -24, "airplay_listening_mode": "Stereo",
"tv_source": 1, "tv_volume": -33, "tv_listening_mode": "Stereo",
"tv_poll_seconds": 3, "tv_priority": true
```

`nad.py` läser filen vid varje körning, så AirPlay-ändringar gäller direkt. Ändringar för TV kräver `sudo systemctl restart nad-cec`, och källnamn kräver omstart av nad-web.

## Så beter sig systemet

**AirPlay (källa 2)**

- Uppspelning startar: om TV:n är av slår `nad.py on` på NAD:en, väljer källa 2 (med upprepning tills NAD:en bekräftar), sätter Stereo och stegar till −24 dB med ljudet avstängt. Spelar källa 2 redan rörs inget.
- iPhonen väntar inte på skriptet, så låten fortsätter medan NAD:en startar.
- 5 minuter efter sista låten stängs NAD:en av, men bara om källa 2 fortfarande är vald.
- Volymreglaget i telefonen eller Mac:en påverkar inget (`ignore_volume_control = "yes"`). Volymen styrs på NAD:en, i mobilappen eller med Apple-fjärren.

**Apple TV och TV (källa 1)**

- Apple TV-fjärren väcker TV:n via CEC. nad-cec ser “TV på” och slår på NAD:en på källa 1, i Stereo och på −33 dB.
- TV av, efter två avläsningar i rad: NAD:en stängs av om källa 1 är vald.
- **TV:n har företräde:** när TV:n är på lämnar AirPlay NAD:en ifred.
- Siri Remote styr NAD:ens volym via inlärd IR, under Inställningar → Fjärrkontroller och enheter → Volymkontroll. Vid TV-tittande behövs bara Apple-fjärren.

**Mobilappen och HA**

- Appen nås på `http://airplay2streamer:8080`, som fungerar med Tailscale även borta, eller `http://<pi-ip>:8080` hemma.
- Home Assistant hämtar `GET /api/status` och skickar `POST /api/cmd`.
- Låtinformation: Home Assistant hämtar `GET /api/nowplaying` varje sekund. Appen visar samma sak överst med förloppsstapel.
- Tiden i en låt: iPhonen skickar låtlängd (`core/astm`) men inte förlopp (`ssnc/prgr`) via AirPlay 2. Positionen räknas därför från låtbytet med pauser bortdragna. Spolar man inne i en låt blir tiden fel tills nästa låt.
- Webbappens läge sparas i `/tmp/nad-web-nowplaying.*`, så en omstart av nad-web mitt i en låt tappar inte *Spelas nu*. Enhetsnamnet kommer först när AirPlay kopplas upp på nytt.

## Lärdomar och fallgropar

| Symptom | Orsak | Lösning |
| --- | --- | --- |
| `Main.Volume=<värde>` gör inget | T737 ignorerar absolut volym | Stega med `Main.Volume+` och `-` |
| `Main.Source=1` landar på 2 | Avstängd källa hoppas över | Aktivera källan i NAD:ens Source Setup |
| Källa tyst trots analogt ljud | Digital Audio satt men ingen optisk signal | Digital Audio Off, eller koppla in optiskt |
| Dolby DRC går inte att stänga av | T737 har bara 25–100 %, där 100 % är full dynamik | 100 % = ingen kompression, visas som Av i appen |
| `Source1.*`-frågor svarar Unknown | RS232 når inte källinställningarna | Ändra i OSD-menyn |
| NAD startar inte med TV efter natten | CEC-adressen fastnar på f.f.f.f efter djup standby | nad-cec gör `echo detect` till DRM och registrerar om sig automatiskt |
| Samsung svarar inte i standby | Djup standby | Två missade svar räknas som av |
| TV:n går på när Pi:n startar om | Pi:ns firmware skickar CEC One Touch Play vid uppstart | hdmi\_ignore\_cec\_init=1 i /boot/firmware/config.txt (läggs in av setup-nad-cec.sh). Apple TV väcker fortfarande TV:n och NAD:en följer med. Verifierat 17 december |
| iPhonen pausar vid kallstart | Shairport väntade på `nad.py on` | `wait_for_completion = "no"` |
| AirPlay tyst efter TV-test | `nad.py on` kördes bara vid aktivt läge | `run_this_before_play_begins` |
| AirPlay hittar inte Pi:n | Telefonens Tailscale med exit node | Undanta hemma-WiFi i VPN On Demand, eller Allow local network access |
| Safari ger 400-fel med konstiga tecken | Safari försöker https | Skriv `http://` |
| Appen laddade långsamt | Varje anrop frågade NAD:en, servern var entådig | Bakgrundsavläsning, svar från minnet |
| T737 HDMI ger inget ljud från Pi:n | T737:ans HDMI för bara bild | Optiskt via UCA202 |
| OSD-menyn syns inte på HDMI | Menyn kommer bara på analog monitorutgång | Omvandlare till TV:ns HDMI 2 |

Använd inte ser2net eller HA:s NAD-integration. De går förbi låset och krockar med automatiken.

## Vanliga kommandon

Allt körs via SSH (`ssh <användare>@airplay2streamer.local`).

```bash
# Hälsa
systemctl is-active nqptp shairport-sync nad-web nad-cec tailscaled
vcgencmd get_throttled            # 0x0 = strömmen räcker
cec-ctl -d /dev/cec0 | grep Physical   # ska vara 3.0.0.0
cat /run/nad-tv-state.json

# Loggar
journalctl -u nad-cec -f
journalctl -u nad-web -n 20 --no-pager
journalctl -u shairport-sync -n 20 --no-pager

# NAD direkt
sudo /usr/local/bin/nad.py status
curl -s localhost:8080/api/status
curl -s localhost:8080/api/nowplaying   # låten som spelas via AirPlay
curl -s localhost:8080/api/metadata-codes   # vilka metadatakoder iPhonen skickar

# Uppdatera från repot
cd ~/airplay2rpi && git pull
sudo cp scripts/nad.py /usr/local/bin/nad.py
sudo cp web/app.py web/cec_watch.py web/nadlib.py web/metadata.py /opt/nad-web/
sudo cp web/dsp.py /opt/nad-web/
sudo cp web/static/* /opt/nad-web/static/
sudo systemctl restart nad-web nad-cec shairport-sync

# Ljudprofiler (CamillaDSP)
./scripts/dsp-preset.sh varm            # byt profil från skalet (eller i appen)
readlink /etc/camilladsp/active.yml     # vilken profil är aktiv
./scripts/switch-output.sh optical      # tillbaka till bitperfekt
./scripts/switch-output.sh dsp          # DSP på igen
journalctl -u camilladsp -n 20 --no-pager

# Stäng av säkert innan strömmen dras
sudo shutdown -h now
```

## Öppna punkter

- [x] Officiell Pi-adapter behövs inte: IKEA-laddarens USB-C-utgång ensam ger 0x0 i `vcgencmd get_throttled`.
- [x] Större högtalare: Audio Pro Stage 5 på plats (16 december 2026).
- [x] Fronterna står på Large och Subwoofer på Off (kontrollerat 17 december 2026).
- [ ] Rummets akustik. Läget 22 december: liksidig triangel, inåtvinkling ca 30°, polhattarna på ena högtalaren flyttade enligt en bild från Rehifi (batteritest av polariteten återstår). En glasvägg till höger om höger högtalare ger en stark reflex som suddar ut instrumenten. I tur och ordning: vinkla in båda högtalarna mer (mot en punkt strax framför lyssnaren), flytta uppställningen bort från glaset, sätt en gardin vid reflexpunkten (hitta den med en spegel) och sänk höger kanal 0,5–1 dB bara som sista utväg. Prova också att ta bort eller täcka glasbordet, Tone defeat på och exakt symmetri.
- [x] DSP och ljudprofiler (22 december 2026): CamillaDSP i drift med profilen Varm efter lyssningstest (Norah Jones, Tracy Chapman, Diana Krall, Pink Floyd, Dire Straits, Eagles). Byte av profil i appen. HA-YAML för `select.airplay_ljudprofil` finns i README men är inte inlagd (fjärrkontrollens iframe i HA visar ändå knapparna). Se `docs/camilladsp.md`.
- [ ] Rumskorrigering efter mätning (valfritt): Boya BY-CIP fungerar inte med YPAO-mikrofonen (2-polig TS-kontakt). Behövs ett USB-ljudkort med separat mikrofoningång eller en USB-mätmikrofon (UMIK-1/2).
- [ ] Justera `airplay_volume` med de nya högtalarna. Med UCA202 ligger lyssningsnivån ofta runt −10 dB.
- [ ] Grammofon på en ledig källa (3–5). Gammal skivspelare, så ett MM-phono-steg behövs troligen.
- [x] Home Assistant: ATV- och Airplay-status på dashboarden via REST-API:t.
- [x] Låtinformation (17 dec 2026): Shairport Sync byggd med metadata; HA-sensorn `sensor.airplay_spelas_nu` (REST mot `http://<pi-ip>:8080/api/nowplaying` varje sekund, undantagen från historiken) visas i rutan Spelas nu på Media-sidan, med omslag och tid. Fjärrkontrollen ligger som iframe mot `http://airplay2streamer:8080`.

Kod: [github.com/lindgatan03-tech/airplay2rpi](https://github.com/lindgatan03-tech/airplay2rpi)
