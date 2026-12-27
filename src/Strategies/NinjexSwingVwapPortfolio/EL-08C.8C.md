# EL-08C.8C · Select a saved EdgeLab study in NinjaTrader

The same [NinjaScript file](NinjexSwingVwapPortfolio.cs) supports built-in V6 Control, exported Control and exported Custom studies. Install the updated strategy once. Changing studies only requires copying a file and selecting it while the instance is disabled.

## First run

1. Let any active replay finish. With the simulator flat, no working orders, copying off and strategies disabled, back up the current source outside NinjaScript. Replace the single strategy source and compile in NT8.
2. In EdgeLab open **Trade simulator → Saved studies → View → Create blueprint**. Review the enabled models, delay and brackets. Choose **Download blueprint**. The ordinary JSON export is a different format.
3. Copy the downloaded `.elblueprint` without editing it to **NinjexData\EdgeLab\Blueprints** inside NinjaTrader's user data directory. The typical location is `Documents\NinjaTrader 8\NinjexData\EdgeLab\Blueprints`. Create the folder if needed. Keep the original for recovery.
4. Reopen strategy properties. Under **EdgeLab blueprint → Blueprint**, select the ID, revision and study name. The full checksum at the end of the selection travels with the template. Built-in V6 Control remains the default for older templates. No particular filename is required.
5. For the five-pair test use one **NinjexSwingVwapPortfolioAnnual** on **MNQ 03-26, 5 Minute Last**, following the [annual setup](EL-08C.md#automatic-annual-playback). Use Playback101 for account and mode, enable only its order permission and use a **fresh annual replay ID** such as `BP200Test01`. Leave existing studies and their state files intact. Pause before 07:00 Eastern on the first paired session.
6. Save and reload the template. Before pressing Play, verify the ID, revision, SHA-256, source study, enabled models and delay in NinjaScript Output against the EdgeLab preview. Look for **EL-08C.8C** and **Playback101 simulated orders**. If the instance reports Observe only or an error, check the reason before continuing.

## What the file can change

- The five approved models H, COpen, CMid, D and E can be toggled. Each uses a swing stop with minimum and pivot buffer or a fixed stop, plus an R multiple rounded up to ticks or a fixed target. Entry delay is 5 or 10 seconds. An exported Control can disable models or use a 5-second delay. Built-in Control always uses all five with 10 seconds.
- The account, execution permission, market pair, quantity, sizing rules, losses, emergency stop, recovery and order handling remain in the strategy. A changed stop distance can affect sizing or cause a budget rejection.
- External research files work on Playback101 or for observation without orders. The automatic annual run requires Playback101. Built-in Control retains the existing Sim101 and read-only modes. This build has no live order route.
- Each external segment writes an **ELBP1-** CSV under the existing V6E log folder. Keep the original logs and Trades exports. The Control comparison tools expect **V6E2-** files. Do not rename blueprint logs for import.

## Troubleshooting and recovery

The dropdown scans the top level of the local folder, up to 256 files. Invalid files and conflicting revisions are excluded. Identical copies count once. If only built-in Control appears, check folder access, extension, file count and the export. Keep linked files and temporary downloads outside this folder. Restore a clean export if a text editor changed line endings or added a BOM. If two different files claim the same ID and revision, move the conflict outside the folder and use **Revise blueprint** in EdgeLab to create a distinct revision. A checksum detects content changes and cannot authenticate the author.

A saved selection must match exactly. The instance freezes its settings at load and verifies the selection before arming, at entry decisions and at flat annual checkpoints. A missing, changed or ambiguous selection blocks startup or halts further processing at the next check. The protection and exit paths use the existing order state without reading files. There is no hot reload. Restore the exact file and check the simulator, outstanding orders and recovery markers before resuming.

The annual run folder binds a new replay ID to its selection in `blueprint.pin` under the existing study lock. External checkpoints carry the same ID, revision and full digest. Previous Control checkpoints remain readable as built-in Control only. Use a new annual ID for any switch, even between built-in and exported Control. Never remove state, locks or pending markers to force a resume.

## Verification

Run `pwsh -NoProfile -File tests/SwingVwap/Test-Playback.ps1` from the repository root. The [two sample files](../../../tests/SwingVwap/Blueprints) are byte-for-byte dashboard reference vectors with synthetic study IDs. BP-0001 is Control. BP-0002 uses 200 minimum ticks and 12 buffer ticks with targets of 1.50R, 1.70R, 1.60R, 1.10R and 2.50R in model order.

The suite uses NT API doubles. For EL-08C.8D, verify the native dropdown and template round-trip, compare built-in Control against BP-0001 over identical ticks and different IDs, then check BP-0002 against its own rules. Verify fills, protection, disable and re-enable while flat, loss recovery and rollover before relying on unattended runs. Keep copying disabled.
