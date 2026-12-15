# airplay2rpi

AirPlay 2-mottagare på en Raspberry Pi 2 Model B V1.1 för NAD T737 (HDMI) eller Geneva (analog 3,5 mm).

## Status

- Raspberry Pi OS Lite 32-bit (Trixie), kärna 6.18
- NQPTP och Shairport Sync 5.6.3 med AirPlay 2, byggda från källkod
- Syns som **airplay2rpi** i AirPlay. Volymen styrs på receivern/högtalaren.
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
   ./scripts/install.sh hdmi      # eller: analog
   sudo reboot                    # krävs första gången i HDMI-läge
   ```

## RS232-styrning av NAD T737

UGREEN-kabelns DB9-hane går rakt i T737:ans DB9-hona (ingen adapter, ingen nollmodem) och dyker upp som `/dev/ttyUSB0`. Protokollet är NAD:s ASCII-kommandon, 115200 8N1, t.ex. `Main.Power=On` och `Main.Source=2`. T737 svarar inte på `Main.Volume=<värde>`, så volymen stegas med `Main.Volume+` och `Main.Volume-` (läses med `Main.Volume?`).

```bash
./scripts/setup-nad-control.sh   # installerar nad.py och aktiverar HDMI-läget med automatik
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

## TV-automatik via HDMI-CEC

```bash
./scripts/setup-nad-cec.sh
```

Pi:n frågar TV:n om strömläget var femte sekund via CEC. När TV:n slås på, oavsett om det sker med Apple TV-fjärren eller TV:ns egen, slås NAD:en på och `tv_source` (standard källa 1) väljs. När TV:n stängs av stängs NAD:en av, men bara om `tv_source` fortfarande är vald. Logg: `journalctl -u nad-cec -f`.

Kräver att Pi:n sitter **direkt** i TV:n (inte via T737, som varken skickar EDID eller CEC vidare), att Anynet+ är påslaget på Samsung-TV:n och att `cmdline.txt` inte har `video=…D` eller `drm.edid_firmware`, så att Pi:n läser TV:ns riktiga EDID och får rätt CEC-adress.

Samsungen svarar ofta inte alls i djup standby, så två uteblivna svar i rad räknas som avstängd. Efter påslag skickas `Main.Source` om och om igen tills NAD:en bekräftar, eftersom T737 ibland ignorerar källbytet direkt efter uppstart.

**Källan måste vara aktiverad i NAD:en.** En avstängd källa hoppas över: `Main.Source=1` landar då på nästa aktiva källa. Källorna ställs in i NAD:ens Source Setup, som bara syns via NAD:ens HDMI-monitorutgång. RS232 kan inte läsa eller ändra dem.

| Källa | Analog | Digital | Används till |
| --- | --- | --- | --- |
| 1 (ATV) | Av | Optical 1 | Apple TV → ljudextraktor (2CH, ARC på) → optiskt |
| 2 | Audio 2 | Optical 2 | AirPlay från Pi:n via Behringer UCA202 (optiskt) |

En källa med Digital Audio inställd lyssnar bara på den digitala ingången och blir tyst utan optisk signal. Källa 2 står på Opt 2 sedan UCA202 kopplades in (`output_device = "hw:CARD=CODEC"`, PCM 100 %).

## Byta ljudutgång

```bash
./scripts/switch-output.sh hdmi     # NAD T737
./scripts/switch-output.sh analog   # Geneva
```

## HDMI-ljud och EDID

NAD T737 (2008) skickar ingen EDID. Utan EDID behandlar Pi:n utgången som DVI och vägrar HDMI-ljud
(`Playback open error: -524`). `firmware/edid-nad.bin` är en egen EDID (720p, HDMI, LPCM stereo
32/44,1/48 kHz). Installationsskriptet lägger den i `/lib/firmware/` och lägger till i
`/boot/firmware/cmdline.txt`:

```
video=HDMI-A-1:1280x720@60D drm.edid_firmware=HDMI-A-1:edid-nad.bin
```

Kontroll efter omstart: `wc -c /sys/class/drm/card0-HDMI-A-1/edid` ska visa 256.

## Filer

| Fil | Innehåll |
| --- | --- |
| `config/shairport-sync.hdmi.conf` | Konfiguration för NAD T737 via HDMI |
| `config/shairport-sync.analog.conf` | Konfiguration för Geneva via 3,5 mm |
| `firmware/edid-nad.bin` | Egen EDID med HDMI-ljudstöd |
| `scripts/install.sh` | Installerar allt från ett nytt kort |
| `scripts/switch-output.sh` | Byter mellan HDMI och analog utgång |
| `scripts/nad.py` | Styr T737 via RS232: on, off, status |
| `scripts/setup-nad-control.sh` | Installerar RS232-styrningen och automatiken |
| `scripts/setup-nad-web.sh` | Installerar webbstyrningen (port 8080) |
| `scripts/setup-nad-cec.sh` | Installerar TV-automatiken via HDMI-CEC |
| `web/` | Webbserver (Flask), sida och `config.json` |
