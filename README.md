<p align="center"><img src="assets/banner.png" alt="Sonoff R5 for Home Assistant"></p>

# Sonoff R5 for Home Assistant

[![Release](https://img.shields.io/github/v/release/roabiss/ha-sonoff-r5?style=for-the-badge)](https://github.com/roabiss/ha-sonoff-r5/releases)
[![License](https://img.shields.io/github/license/roabiss/ha-sonoff-r5?style=for-the-badge)](LICENSE)
[![HACS](https://img.shields.io/badge/HACS-Default-41BDF5?style=for-the-badge)](https://hacs.xyz)
[![Checks](https://img.shields.io/github/actions/workflow/status/roabiss/ha-sonoff-r5/validate.yml?branch=main&style=for-the-badge&label=checks)](https://github.com/roabiss/ha-sonoff-r5/actions/workflows/validate.yml)
[![Home Assistant](https://img.shields.io/badge/Home%20Assistant-2026.8%2B-18BCF2?style=for-the-badge)](https://www.home-assistant.io)

*Unofficial integration. Not affiliated with SONOFF or eWeLink. [Română mai jos](#sonoff-r5-pentru-home-assistant).*

[![Open this repository in HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=roabiss&repository=ha-sonoff-r5&category=integration)
[![Add the integration](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=sonoff_r5)

**What you get**

- Sonoff R5 scene remotes in Home Assistant over Bluetooth, through the adapters and ESPHome proxies you already have
- No MQTT, no eWeLink gateway, no code on the ESP, no YAML
- A visual editor: click a button on the picture of the remote and choose what it does
- Short, double and long press on each of the 6 buttons: 18 actions per remote
- Toggle, turn on, turn off, scenes and scripts, brightness up and down (10% per press, continuous in 5% steps while you hold the button), blinds up, down and stop
- Several proxies and several remotes at once; each press is handled once
- Event entities and device triggers for your own automations
- Signal strength and last-seen sensors, to check that a proxy hears each remote well
- Discovery: press a button and Home Assistant offers to add the remote
- A diagnostics download and a Repairs message when no adapter can decode the remotes
- English and Romanian

Custom integration for the Sonoff **R5** (6 buttons) and **S-MATE2** (3 buttons)
Bluetooth remotes, which use the *eWeLink-Remote* protocol.

Button presses are received through the Bluetooth adapters and proxies that
Home Assistant already has (for example ESPHome Bluetooth proxies). No code on
the ESP, no MQTT, no eWeLink gateway.

> Status: tested on real R5 remotes with ESPHome proxies and Home Assistant 2026.12.
> S-MATE2 is supported and covered by simulated tests, but has not been tried on a
> real device.

## Requirements

- Home Assistant 2026.8 or newer (developed and tested on 2026.12), with the
  Bluetooth integration set up.
- At least one Bluetooth proxy in range that forwards raw advertisements
  (ESPHome proxies do).

## Installation

On Home Assistant 2026.11 and newer the Marketplace is built in (Settings →
Marketplace); on older versions use HACS, with the *Open this repository in
HACS* button above or by hand:

1. Settings → Marketplace (or HACS): search for **Sonoff R5**.
2. Install it and restart Home Assistant.

The integration is in the default HACS list. If the search does not find it
yet, add `https://github.com/roabiss/ha-sonoff-r5` under **Custom
repositories**, type **Integration**.

**Manual:** copy `custom_components/sonoff_r5` into the `custom_components`
folder of your Home Assistant configuration, then restart.

## Setup

1. Press any button on a remote. Under Settings → Devices & services the
   remote appears as discovered: choose **Add** and give it a name. (Or add
   the integration by hand: Add integration → **Sonoff R5**.)
2. For every further remote: on the integration page press **Add remote**,
   then press any button on it. Give it a name.

Discovery only offers the first remote, while the integration is not set up
yet; all remotes share one Bluetooth address, so Home Assistant sees them as
one device.

## Setting what the buttons do, without YAML

<p align="center"><img src="assets/editor.png" width="760" alt="Visual button editor"></p>

The integration has a visual editor: a picture of the remote where you click
a button and choose what it does on a short, double and long press (toggle,
turn on, turn off) and what it controls (lights, switches, scenes, scripts…).
Press a button on the real remote and it lights up in the picture, so you can
see which one it is. Changes are saved immediately.

The editor does not appear in the sidebar. Open it from:

- the integration page: **Sonoff R5 settings**, or the gear icon ⚙ on the row
  of the remote → *Open the visual editor*;
- the device page of the remote: **Visit**.

The same settings are also available as a plain list in the gear dialog, and
right after adding a remote.

If something a button controls is deleted, the editor marks it as *missing*;
if it only gets another entity ID, the button follows it. Garage doors, gates
and doors are not offered for the blinds actions (see the last point of the
[disclaimer](#credits-license-disclaimer)).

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
(`PRESS` / `DUPLICATE` / `HOLD-REPEAT`, remote id, button, action, proxy,
RSSI). `HOLD-REPEAT` is a further packet of a button that is still held.

For a bug report, also attach the diagnostics: on the integration page, the
three-dot menu → **Download diagnostics**. The file lists your remotes and
proxies, counters (received, duplicates, not decodable…) and the last 20
presses, each with the number of copies received and the proxies that heard
it. Remote IDs are shortened in it, because whoever knows the full ID of a
remote can imitate it.

If a remote is only heard by a Bluetooth adapter that does not provide raw
advertisements, its presses cannot be decoded. As long as no adapter or proxy
has delivered a raw advertisement, Home Assistant shows this under
**Repairs**; the message disappears when the first press is decoded.

## Credits, license, disclaimer

- The eWeLink-Remote protocol (field layout and decryption) was documented by
  [Flobul/Tasmota-eWeLinkRemote](https://github.com/Flobul/Tasmota-eWeLinkRemote);
  background on the packet structure came from
  [ESPHome Devices: Sonoff BLE](https://devices.esphome.io/devices/sonoff-ble/).
  The decoder here is an independent implementation. Full list of sources and
  their licenses: [NOTICE.md](NOTICE.md).
- The code was written with the help of an AI coding assistant (Claude) and
  tested by the author on real R5 remotes with ESPHome Bluetooth proxies.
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

**Ce primești**

- Telecomenzile de scene Sonoff R5 în Home Assistant prin Bluetooth, prin adaptoarele și proxy-urile ESPHome pe care le ai deja
- Fără MQTT, fără gateway eWeLink, fără cod pe ESP, fără YAML
- Editor vizual: apeși un buton pe desenul telecomenzii și alegi ce face
- Apăsare scurtă, dublă și lungă pe fiecare dintre cele 6 butoane: 18 acțiuni pe telecomandă
- Comută, pornește, oprește, scene și scripturi, luminozitate în sus și în jos (10% la o apăsare, continuu în pași de 5% cât ții butonul), jaluzele sus, jos și stop
- Mai multe proxy-uri și mai multe telecomenzi simultan; fiecare apăsare e tratată o singură dată
- Entități eveniment și declanșatoare de dispozitiv pentru automatizările tale
- Senzori de semnal și de ultimă recepție, ca să verifici că un proxy aude bine fiecare telecomandă
- Descoperire: apeși un buton și Home Assistant îți propune să adaugi telecomanda
- Descărcare de diagnostic și mesaj în Reparații când niciun adaptor nu poate decoda telecomenzile
- Română și engleză

> Stadiu: testată pe telecomenzi R5 reale, cu proxy-uri ESPHome și Home Assistant 2026.12.
> S-MATE2 este suportat și acoperit de teste simulate, dar nu a fost încercat pe un
> dispozitiv real.

## Cerințe

- Home Assistant 2026.8 sau mai nou (dezvoltat și testat pe 2026.12), cu
  integrarea Bluetooth configurată.
- Cel puțin un proxy Bluetooth în raza telecomenzii, care transmite reclamele
  brute (proxy-urile ESPHome o fac).

## Instalare

De la Home Assistant 2026.11, Marketplace este inclus (Setări → Marketplace);
pe versiuni mai vechi se folosește HACS.

1. Setări → Marketplace (sau HACS): caută **Sonoff R5**.
2. Instalează integrarea și repornește Home Assistant.

Integrarea este în lista implicită HACS. Dacă nu apare încă la căutare, adaugă
`https://github.com/roabiss/ha-sonoff-r5` la **Custom repositories**, tip
**Integration**.

**Manual:** copiază `custom_components/sonoff_r5` în folderul
`custom_components` din configurația Home Assistant, apoi repornește.

## Configurare

1. Apasă orice buton de pe o telecomandă. În Setări → Dispozitive și servicii
   telecomanda apare la „Descoperite”: alege **Adaugă** și dă-i un nume. (Sau
   adaugă integrarea de mână: Adaugă integrare → **Sonoff R5**.)
2. Pentru fiecare telecomandă următoare: în pagina integrării apasă **Adaugă
   telecomandă**, apoi apasă orice buton de pe ea. Dă-i un nume.

Descoperirea propune doar prima telecomandă, cât timp integrarea nu este încă
adăugată; toate telecomenzile au aceeași adresă Bluetooth, așa că Home
Assistant le vede ca pe un singur dispozitiv.

## Ce fac butoanele, fără YAML

Integrarea are un editor vizual: desenul telecomenzii, pe care apeși un buton
și alegi ce face la apăsare scurtă, dublă și lungă (comută, pornește, oprește)
și ce controlează (lumini, prize, scene, scripturi…). Dacă apeși un buton pe
telecomanda reală, el se aprinde în desen, ca să vezi care este. Modificările
se salvează imediat.

Editorul nu apare în bara laterală. Îl deschizi din:

- pagina integrării: butonul de setări al integrării (**Sonoff R5 settings**),
  sau rotița ⚙ de pe rândul telecomenzii → *Deschide editorul vizual*;
- pagina dispozitivului (telecomanda): **Vizitează**.

Aceleași setări există și ca listă simplă în dialogul rotiței și imediat după
adăugarea unei telecomenzi.

Dacă ceva controlat de un buton este șters, editorul îl marchează cu
*lipsește*; dacă doar își schimbă identificatorul de entitate, butonul îl
urmează. Ușile de garaj, porțile și ușile nu sunt oferite la acțiunile de
jaluzele (vezi ultimul punct din [limitări](#surse-licență-limitări)).

## Pentru automatizări

Fiecare telecomandă devine un dispozitiv cu câte o entitate eveniment pe buton
(`event.<nume>_button_1` …, tipuri `short`, `double`, `hold`) și cu
declanșatoare de dispozitiv („Butonul 4 apăsat dublu”) în editorul de
automatizări.

O apăsare lungă produce un singur `hold`, oricât ții butonul apăsat.

## Depanare

În pagina integrării alege **Activează jurnalizarea de depanare**, apasă câteva
butoane, apoi dezactiveaz-o; jurnalul descărcat conține câte o linie pentru
fiecare pachet primit (`PRESS` / `DUPLICATE` / `HOLD-REPEAT`, identificator,
buton, acțiune, proxy, RSSI). `HOLD-REPEAT` este încă un pachet al unui buton
ținut apăsat.

La un raport de eroare atașează și diagnosticul: în pagina integrării, meniul
cu trei puncte → **Descarcă diagnosticele**. Fișierul conține telecomenzile și
proxy-urile tale, contoare (primite, duplicate, nedecodabile…) și ultimele 20
de apăsări, fiecare cu numărul de copii primite și proxy-urile care au auzit-o. Identificatorii telecomenzilor apar prescurtat, pentru că cine
știe identificatorul complet al unei telecomenzi o poate imita.

Dacă o telecomandă este auzită doar de un adaptor Bluetooth care nu furnizează
pachetele brute, apăsările ei nu pot fi decodate. Cât timp niciun adaptor sau
proxy nu a livrat un pachet brut, Home Assistant arată asta la **Reparații**;
mesajul dispare la prima apăsare decodată.

## Surse, licență, limitări

- Protocolul eWeLink-Remote (structura pachetului și decriptarea) a fost
  documentat de
  [Flobul/Tasmota-eWeLinkRemote](https://github.com/Flobul/Tasmota-eWeLinkRemote);
  informații despre structura pachetului provin și de pe
  [ESPHome Devices: Sonoff BLE](https://devices.esphome.io/devices/sonoff-ble/).
  Decodorul de aici este o implementare independentă. Lista completă a
  surselor și licențelor: [NOTICE.md](NOTICE.md).
- Codul a fost scris cu ajutorul unui asistent de programare AI (Claude) și
  testat de autor pe telecomenzi R5 reale, cu proxy-uri Bluetooth ESPHome.
- Licență: [MIT](LICENSE). Software oferit ca atare, fără nicio garanție.
- SONOFF și eWeLink sunt mărci ale proprietarilor lor. Proiectul este
  independent și neoficial.
- Protocolul telecomenzilor nu are autentificare. Nu folosi integrarea pentru
  încuietori, alarme, uși de garaj sau orice situație în care o apăsare
  pierdută sau falsificată poate produce pagube.
