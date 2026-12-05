# PIN / ADM protected content reads

Documented in User Manual §4.6. Implementation must match that section.

## Behaviour

- Optional credentials: PIN1 (digits), PIN2 (digits), ADM (hex or digits), ADM key ref (default `0x0A`, allowed `0x0A`–`0x0E`).
- Card path sends only allow-listed VERIFY (`INS=0x20`, `P1=0x00`, P2 in `{0x01,0x02,0x0A,0x0B,0x0C,0x0D,0x0E}`) for read unlock.
- Verify on basic channel after MF select, and on each ADF channel after application select; once per (channel, key ref).
- Never log or export credential values; GUI clears fields when the scan starts; CLI docs warn about shell history.
- SW `63Cx` → note remaining tries without the secret; failed VERIFY leaves protected files unread (`access_denied` / `🔒`).
- No CHANGE REF DATA, RESET RETRY COUNTER, ENABLE/DISABLE VERIFICATION, or unblock.

## Surfaces

- `CardAuth` (or equivalent) through `app_service.scan` / `read_from_interface`
- CLI: `--pin`, `--pin2`, `--adm`, `--adm-ref`
- Desktop + browser Source panel fields
