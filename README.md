<p align="center"><img src="assets/banner.png" alt="Sonoff R5 for Home Assistant"></p>

# Sonoff R5 for Home Assistant

*Unofficial integration. Not affiliated with SONOFF or eWeLink. [Română mai jos](#sonoff-r5-pentru-home-assistant).*

Custom integration for the Sonoff **R5** (6 buttons) and **S-MATE2** (3 buttons)
Bluetooth remotes, which use the *eWeLink-Remote* protocol.

Button presses are received through the Bluetooth adapters and proxies that
Home Assistant already has (for example ESPHome Bluetooth proxies). No code on
the ESP, no MQTT, no eWeLink gateway.

> Status: **0.4.0, test version.** Remotes, button mapping from the UI, event
> entities and device triggers work.
> S-MATE2 is supported by the protocol but has not been tested on real hardware.

## Requirements

- A recent Home Assistant with the Bluetooth integration set up.
- At least one Bluetooth proxy in range that forwards raw advertisements
  (ESPHome proxies do).

## Installation

**HACS:** HACS → menu → Custom repositories → add
`https://github.com/roabiss/ha-sonoff-r5` as *Integration* → install
“Sonoff R5” → restart Home Assistant.

**Manual:** copy `custom_components/sonoff_r5` into the `custom_components`
folder of your Home Assistant configuration, then restart.

## Setup

1. Settings → Devices & services → Add integration → **Sonoff R5**.
2. On the integration page press **Add remote**, then press any button on the
   remote. Give it a name.
3. Repeat step 2 for each remote.

## Setting what the buttons do, without YAML

<p align="center"><img src="assets/editor.png" width="760" alt="Visual button editor"></p>

The integration has a visual editor: a picture of the remote where you click
a button and choose what it does on a short, double and long press (toggle,
turn on, turn off) and what it controls (lights, switches, scenes, scripts…).
Press a button on the real remote and it lights up in the picture, so you can
see which one it is. Changes are saved immediately.

The editor does not appear in the sidebar. Open it from:

- the integration page: **Configure**, or the gear icon ⚙ on the row of the
  remote → *Open the visual editor*;
- the device page of the remote: **Visit**.

The same settings are also available as a plain list in the gear dialog, and
right after adding a remote.

## For automations

Each remote becomes a device with one event entity per button
(`event.<name>_button_1` …, event types `short`, `double`, `hold`) and device
triggers (“Button 4 double pressed”) in the automation editor.

A long press fires `hold` once, however long the button is held.

Example with the event entity:

```yaml
triggers:
  - trigger: state
    entity_id: event.r5_2_button_4
conditions:
  - condition: state
    entity_id: event.r5_2_button_4
    attribute: event_type
    state: short
```

## Troubleshooting

On the integration page choose **Enable debug logging**, press a few buttons,
then disable it; the downloaded log contains one line per received packet
(`PRESS` / `DUPLICATE`, remote id, button, action, proxy, RSSI).

## Credits, license, disclaimer

- The eWeLink-Remote protocol (field layout and decryption) was documented by
  [Flobul/Tasmota-eWeLinkRemote](https://github.com/Flobul/Tasmota-eWeLinkRemote);
  background on the packet structure came from
  [ESPHome Devices: Sonoff BLE](https://devices.esphome.io/devices/sonoff-ble/).
  The decoder here is an independent implementation. Full list of sources and
  their licenses: [NOTICE.md](NOTICE.md).
- License: [MIT](LICENSE). Provided as is, without warranty.
- SONOFF and eWeLink are trademarks of their owners. This project is
  independent and unofficial.
- The remotes' protocol has no authentication. Do not use this integration
  for locks, alarms, garage doors or anything where a missed or forged press
  could cause harm.

---

# Sonoff R5 pentru Home Assistant

Integrare proprie pentru telecomenzile Bluetooth Sonoff **R5** (6 butoane) și
**S-MATE2** (3 butoane), care folosesc protocolul *eWeLink-Remote*.

Apăsările sunt recepționate prin adaptoarele și proxy-urile Bluetooth pe care
Home Assistant le are deja (de exemplu proxy-uri ESPHome). Fără cod pe ESP,
fără MQTT, fără gateway eWeLink.

> Stadiu: **0.4.0, versiune de test.** Funcționează telecomenzile, maparea
> butoanelor din interfață, entitățile eveniment și declanșatoarele de dispozitiv.
> S-MATE2 este suportat de protocol, dar nu a fost testat pe un dispozitiv real.

## Instalare

**HACS:** HACS → meniu → Custom repositories → adaugă
`https://github.com/roabiss/ha-sonoff-r5` ca *Integration* → instalează
„Sonoff R5” → repornește Home Assistant.

**Manual:** copiază `custom_components/sonoff_r5` în folderul
`custom_components` din configurația Home Assistant, apoi repornește.

## Configurare

1. Setări → Dispozitive și servicii → Adaugă integrare → **Sonoff R5**.
2. În pagina integrării apasă **Adaugă telecomandă**, apoi apasă orice buton
   de pe telecomandă. Dă-i un nume.
3. Repetă pasul 2 pentru fiecare telecomandă.

## Ce fac butoanele, fără YAML

Integrarea are un editor vizual: desenul telecomenzii, pe care apeși un buton
și alegi ce face la apăsare scurtă, dublă și lungă (comută, pornește, oprește)
și ce controlează (lumini, prize, scene, scripturi…). Dacă apeși un buton pe
telecomanda reală, el se aprinde în desen, ca să vezi care este. Modificările
se salvează imediat.

Editorul nu apare în bara laterală. Îl deschizi din:

- pagina integrării: **Configurează**, sau rotița ⚙ de pe rândul telecomenzii
  → *Deschide editorul vizual*;
- pagina dispozitivului (telecomanda): **Vizitează**.

Aceleași setări există și ca listă simplă în dialogul rotiței și imediat după
adăugarea unei telecomenzi.

## Pentru automatizări

Fiecare telecomandă devine un dispozitiv cu câte o entitate eveniment pe buton
(`event.<nume>_button_1` …, tipuri `short`, `double`, `hold`) și cu
declanșatoare de dispozitiv („Butonul 4 apăsat dublu”) în editorul de
automatizări.

O apăsare lungă produce un singur `hold`, oricât ții butonul apăsat.

## Depanare

În pagina integrării alege **Activează jurnalizarea de depanare**, apasă câteva
butoane, apoi dezactiveaz-o; jurnalul descărcat conține câte o linie pentru
fiecare pachet primit (`PRESS` / `DUPLICATE`, identificator, buton, acțiune,
proxy, RSSI).

## Surse, licență, limitări

- Protocolul eWeLink-Remote (structura pachetului și decriptarea) a fost
  documentat de
  [Flobul/Tasmota-eWeLinkRemote](https://github.com/Flobul/Tasmota-eWeLinkRemote);
  informații despre structura pachetului provin și de pe
  [ESPHome Devices: Sonoff BLE](https://devices.esphome.io/devices/sonoff-ble/).
  Decodorul de aici este o implementare independentă. Lista completă a
  surselor și licențelor: [NOTICE.md](NOTICE.md).
- Licență: [MIT](LICENSE). Software oferit ca atare, fără nicio garanție.
- SONOFF și eWeLink sunt mărci ale proprietarilor lor. Proiectul este
  independent și neoficial.
- Protocolul telecomenzilor nu are autentificare. Nu folosi integrarea pentru
  încuietori, alarme, uși de garaj sau orice situație în care o apăsare
  pierdută sau falsificată poate produce pagube.
