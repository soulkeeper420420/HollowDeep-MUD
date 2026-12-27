# Native Game Files (Admin Release Studio)

Review-only validation of room records (rNNNNN), monster table files (mNN), item tables (oNN), ZIP packages containing rooms/, objmon/ and an optional world-review.json, plus planning-only world JSON.

The installed ABI is probed using only the two native headers, by an unprivileged user in a disposable, network-isolated mount namespace with live MUD and website paths masked. PHP never compiles uploaded content. The validator is bounded to 15 MB input, a 30-second processing timeout and 25 MB total expanded ZIP contents, with member and nesting limits.

Results distinguish errors from warnings. References to omitted records or declared external IDs are not proof that those records exist in production; the live catalog is not consulted. A successful validation means the reviewed format and bounded checks passed, not that a record is safe to publish or balanced for play. Native records cannot enter the publishing queue. Only the separately approved, allowlisted REPORT help pilot remains publishable.

Run synthetic parser and isolated PHP controller tests:
```sh
cd deploy/release-studio
python3 -m unittest test_native_validator test_controller test_release test_report_pilot
```
