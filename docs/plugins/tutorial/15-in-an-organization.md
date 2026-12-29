# 15. In an organization

## Remove a plugin

**Use disposable data.** This exercise permanently removes two test installations. Start with a writable administrator tab in the current view of your test organization. Leave Follow and close any comparison. Check that the installer and Events are running.

You need Notes and the private [Projects example](../../../packages/maxitor/maxitor-core/tests/events_host/fixtures/reference_projects/src/reference_projects/maxitor-plugin.yaml) enabled in that organization. Projects requires Notes. Use an empty Projects installation with no links and keep the same Notes release available in the marketplace. The [packaged exercise](13-tests.md#test-organization-removal) provides these fixtures in an automated run if your marketplace lacks Projects.

### Reproduce a refusal

1. In Notes, create an item named **Trial**. Publish a note, then save an unpublished edit in **Draft**. Keep the address of the published item for the final check.
2. Open **Settings → Plugins → Installed**. On the Projects row choose **Disable** and confirm. Its data stays in the organization.
3. On the Notes row choose **Details → Review removal**. Expect **Cannot remove Notes**. Projects is listed as disabled and still requires Notes. Close the review. Open **Trial** again and verify both the publication and your edit.

### Resolve the dependency

Open **Details → Review removal** on the disabled **Projects** row. Check the organization and release. **Only proceed if this test installation can be erased.** Type the exact name shown, including any suffix on a private build, and choose **Remove permanently**. Wait for Projects to appear under **Removed** on the Installed tab. A dependent still blocks removal while it is installing or being removed.

Notes stays enabled. To see what disabling preserves, disable Notes and then enable it again. Return to **Trial** with the same account. Your draft and published revision should both be there. You can also review removal directly from a disabled installation.

### Confirm once

Open a fresh Notes review. Check the organization, version, pages and connections that will disappear. Maxitor erases this installation’s items, private drafts, publications and history across all its managed versions. Other organizations keep their data. Backups stay untouched. The plugin owner handles any records held in external systems.

Try typing `Notes`. The button stays disabled. Type `notes` exactly and check for **Name matches**. Choose **Cancel** once. Reopen the review and check that the field is empty. When ready, type `notes` and choose **Remove permanently**.

Acceptance ends access immediately. You cannot cancel or reinstall during cleanup. If the reply is lost, check **Installed** before doing anything else. The installer picks up unfinished work on restart and checks again every minute. **Resumed** marks a takeover. **Progress unavailable** means the count is unknown. At zero records, wait for verification.

### Verify a new installation

Under **Removed**, find one entry for the original installation with the requester and completion date. Choose **Open the marketplace**, select the same Notes release and confirm **Install Notes**. Complete any approvals that the marketplace requires. Open Notes from the current navigation. The item list should be empty, the old address must not open **Trial**, and the earlier removal entry should still be there.

### If the review shows another blocker

| Review message | Next step |
| --- | --- |
| Required by another plugin | Check every named installation. Keep Notes if any dependent must stay. Never remove another plugin without a separate decision. |
| A protected link is still in use | Remove the link in the plugin that uses the note. Disabling either plugin preserves the link. |
| Waiting for confirmation | Let the consumer finish releasing the link. Use **Inspect operations** if it stays pending. |
| Pending deliveries | Open **Review delivery**. Let the subscriber finish and acknowledge its work. See the [two-delivery example](../../../packages/maxitor-plugin-template/README.md#remove-notes-with-a-subscriber). |
| Storage ownership unclear or a check is unavailable | Ask the operator to verify the affected releases and service availability. Leave the data in place. |

Choose **Check again** after the issue clears, or open a new review. Resolving a blocker never confirms removal.

Continue to [17. Depending on another plugin](17-depending-on-another-plugin.md).
