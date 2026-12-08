# Built-in virtual eSIM card

## Goal

Make the app testable without hardware by shipping a virtual eSIM that answers the same read APDUs as a real card.

## Behaviour

- Interface **`virtual`**: always available, no options
- Interface **`simulated`** with empty/`virtual` source: same built-in card
- Fixed test credentials (VERIFY only): PIN1=`1234`, PIN2=`5678`, ADM=`0123456789ABCDEF` (ref `0x0A`)
- PIN1-gated `ADF.USIM/6F08`, ADM-gated `ADF.ISIM/6F07`
- Secrets never logged or exported; card writes remain unimplemented

## Surfaces

CLI (`--interface virtual`), desktop GUI, browser GUI (first interface in the list)
