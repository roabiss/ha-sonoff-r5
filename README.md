# Sonoff R5 for Home Assistant

Custom integration for the Sonoff **R5** (6 buttons) and **S-MATE2** (3 buttons)
Bluetooth remotes, which use the *eWeLink-Remote* protocol.

Button presses are received through the Bluetooth adapters and proxies that
Home Assistant already has (for example ESPHome Bluetooth proxies). No code on
the ESP, no MQTT, no eWeLink gateway.

> Status: **0.1.0, early test version.** It adds remotes and exposes button
> presses as event entities. Mapping buttons to actions from the UI comes next.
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

Each remote becomes a device with one event entity per button
(`event.<name>_button_1` …). Event types: `short`, `double`, `hold`.

Example automation trigger:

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

## Credits

The decryption algorithm comes from
[Flobul/Tasmota-eWeLinkRemote](https://github.com/Flobul/Tasmota-eWeLinkRemote).

---

# Sonoff R5 pentru Home Assistant

Integrare proprie pentru telecomenzile Bluetooth Sonoff **R5** (6 butoane) și
**S-MATE2** (3 butoane), care folosesc protocolul *eWeLink-Remote*.

Apăsările sunt recepționate prin adaptoarele și proxy-urile Bluetooth pe care
Home Assistant le are deja (de exemplu proxy-uri ESPHome). Fără cod pe ESP,
fără MQTT, fără gateway eWeLink.

> Stadiu: **0.1.0, versiune de test.** Adaugă telecomenzile și expune apăsările
> ca entități de tip eveniment. Urmează maparea butoanelor din interfață.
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

Fiecare telecomandă devine un dispozitiv cu câte o entitate eveniment pe buton
(`event.<nume>_button_1` …). Tipuri de eveniment: `short`, `double`, `hold`.

## Depanare

În pagina integrării alege **Activează jurnalizarea de depanare**, apasă câteva
butoane, apoi dezactiveaz-o; jurnalul descărcat conține câte o linie pentru
fiecare pachet primit (`PRESS` / `DUPLICATE`, identificator, buton, acțiune,
proxy, RSSI).
