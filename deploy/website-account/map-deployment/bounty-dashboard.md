# Linked Hunter's Guild progress — staged candidate

The next read-only dashboard section displays the character's saved Guild rank,
reputation, claimed contracts and active contract title/progress/status. It does
not accept, abandon, claim, issue rewards or modify native player saves. The
last recorded timestamp is explicit; the in-game bounty board remains the
authority for eligibility and current claims.

## Data and trust boundary

* The native account-map adapter checks its authenticated player body and
  generation. The native bounty projection independently checks the player
  body, alias status, and the committed and validated bounty receipt. It
  obtains the active contract title, required target count and rank from
  the actual native catalog, not from the website. An absent/invalid ledger
  read never fabricates progress.
* Under `HD_CHARACTER_BOUNTIES`, the existing 30-second profile recording hook
  writes a separate, private generation-keyed `HDBOUNTY1` snapshot using a
  same-directory temporary file, fsync and atomic rename, checking identity
  again before publication. An unsuccessful publication leaves the previous
  recorded timestamp; a missing record is not equivalent to zero claims.
  A new generation never reads an old generation's snapshot.
* A successful broker request v3 requires the same distinct website UID,
  generation checks before and after the file read, bounded strict decoder
  and private native-owned regular file. Existing map v1 and profile v2
  stay unchanged. The website uses the server-side linked identity, not
  browser-supplied names or keys. No raw save, private ledger receipt,
  account credentials, hidden room data, contract cycle or player action is
  exported. No extra website database fields are needed.
* Launching the website with `--bounty-dashboard` additionally requires
  `--profile-dashboard` and the confined broker socket. A missing/invalid
  bounty summary is shown separately without turning the character profile
  into zeroes. Retired link denies the entire page. The page is no-store.

## Private activation gates

1. Verify the exact current private account-map, bounty and player-save
   ownership adapters, native catalog, and authenticated save/recreation,
   rename, remort and disconnect lifecycle. Compile the real native
   account adapter and bounty implementation together with
   `HD_CHARACTER_PROFILE` and `HD_CHARACTER_BOUNTIES`; retain the existing
   private Void reader if applicable. Include the new account_bounty.inc in
   the native dependency list (including the projection header/include for the bounty object). Verify the observation hook runs outside the native player-writer lock; the existing committed bounty reader acquires that lock. Check actual committed player receipts before
   enabling the projection. Never allow name-only legacy sidecar data to be
   inferred as ownership after recreation.
2. In a disposable real native realm, accept a contract, record a qualifying
   kill, claim, abandon, reconnect and repeat an already claimed contract.
   Confirm only committed progress changes; no second reward or mutation
   occurs on website refresh. Test same-name recreation after retirement,
   invalid receipts, denied alias and second player isolation. Include
   native profile/atlas replay and saved character migration compatibility.
3. Replay the real distinct-UID broker protocols v1/v2/v3, rejected socket
   peers, stale generations, interrupted publication, missing/unsafe
   snapshots and desktop/mobile HTTPS, then enable the optional site flag.
4. Back up native sources/binary and website/broker code/configuration,
   rehearse exact rollback, verify an empty fenced realm and install only
   after passing tests and user authorization. Restore previous code and
   flags if necessary; leave current player saves, account store and map
   snapshots untouched. Previous native/profile versions ignore the new
   separate bounty files. Do not publish until verified live.

The public native projection fixture links the real bounty projection and
catalog against synthetic authenticated bodies and controlled ledger results,
not private player saves. Python tests exercise strict decoder, C writer,
kernel peer checks, generation retirement and real HTTP authorization; the
existing CI Chromium replay also exercises this card. These source/fixture
tests do not substitute for the private activation gates above.

Chronicle and bestiary files in the reviewed public source are name-keyed.
Do not export them to a new character generation until their actual lifecycle
and ownership are verified. Profession progression now has a separate gated ledger candidate; see
[profession dashboard](profession-dashboard.md). Do not invent progress from
old provision-only records.
