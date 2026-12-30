# Frame

[Design system](README.md) · [Open Frame in the catalog](http://localhost:3000/design-system#frame) · [Review](review.md)

The core keeps the frame around the open page. Its top row holds the organization and path, people on the page, the [moment](time.md) and the account menu. Below it, the tree selects a page and the panel hosts it. Give the frame a navigation declaration, page title and history. Put the page’s own tools in its [page controls](page-controls.md).

Try **Default** (`default`) first where available. **Timeline** (`scale`) opens the history picker and **Side by side** (`side`) starts a comparison. These states belong to the surrounding frame. Close an open dialog to reach the page beneath it. The catalog uses local people and pages. It sends no invitations, changes no accounts and starts no shared session.

Use Tab and Shift+Tab to reach links and buttons, Enter to follow a link, and Enter or Space to activate a button. At 520 px and below the path and organization give the time control more room. Open the tree from the top left and the account menu from the top right.

## Before entering a workspace

### [Choose an organization](http://localhost:3000/design-system#frame/chooser) · `core.chooser`

After sign-in, `/w` shows waiting invitations and any decline notice before the membership list. Otherwise it restores an accessible last place at **Now**, falling back to the organization if the page has gone. With no saved destination, zero memberships lead to `/new`, one opens directly and several offer a choice. Try **Payments** in the sample. The list fills the phone width below the account header.

Example states · `default`

Source · [Chooser page](../../packages/maxitor/maxitor-core/web/app/(core)/w/page.tsx) · [AccountHeader.tsx](../../packages/maxitor/maxitor-core/web/components/frame/AccountHeader.tsx) · [place.ts](../../packages/maxitor/maxitor-core/web/lib/place.ts) · [globals.css](../../packages/maxitor/maxitor-core/web/app/globals.css) · `maxitor-core-web`

### [Invitation](http://localhost:3000/design-system#frame/invitation-choice) · `core.invitation-choice`

Check the sender, organization, offered role and expiry. On a phone **Accept** and **Decline** share a row below the details. In the workspace both actions wait for a result. Acceptance opens the organization, a decline returns to `/w` with a notice and an invalid invitation shows a problem. In the sample either action dismisses the invitation.

Example states · `default`

Source · [InvitationChoice.tsx](../../packages/maxitor/maxitor-core/web/components/InvitationChoice.tsx) · [globals.css](../../packages/maxitor/maxitor-core/web/app/globals.css) · `maxitor-core-web`

### [Register an organization](http://localhost:3000/design-system#frame/registration) · `core.registration`

Type `Orchard Lab` to see the suggested address `orchard-lab`. Edit the address, then change the name again. The address stays as chosen. The account page checks availability, offers alternatives when taken and enables **Register and enter** for a valid name and free address. The sample leaves checks and submission off. The phone form starts below the account header.

Example states · `default`

Source · [Registration page](../../packages/maxitor/maxitor-core/web/app/(core)/new/page.tsx) · [AccountHeader.tsx](../../packages/maxitor/maxitor-core/web/components/frame/AccountHeader.tsx) · [NewOrganization.tsx](../../packages/maxitor/maxitor-core/web/components/NewOrganization.tsx) · [globals.css](../../packages/maxitor/maxitor-core/web/app/globals.css) · `maxitor-core-web`

## Workspace and account

### [Organization workspace](http://localhost:3000/design-system#frame/workspace) · `core.workspace`

At `/w/{code}`, switch between pages and check that the frame remains in place. In the sample, move from **Published** to **Draft**. In the workspace, a new access check can temporarily replace the view with **Checking access…**. An unknown or inaccessible organization offers a route back to an available organization or registration.

Example states · `default`, `scale`, `side`

Source · [Workspace layout](../../packages/maxitor/maxitor-core/web/app/(core)/w/[code]/layout.tsx) · [Frame.tsx](../../packages/maxitor/maxitor-core/web/components/frame/Frame.tsx) · [frame.css](../../packages/maxitor/maxitor-core/web/components/frame/frame.css) · [TopRowView.tsx](../../packages/maxitor/maxitor-core/web/components/frame/TopRowView.tsx) · `maxitor-core-web`

### [Organization switch](http://localhost:3000/design-system#frame/organization) · `core.organization`

In a workspace, the organization name opens its root. With several memberships, **Your organizations** offers the current page address in another organization. A tick marks the current organization and other rows show their addresses. The sample opens a local list. Choose **Payments** and check the new name. On a phone use the avatar’s organization list.

Example states · `default`, `scale`, `side`

Source · [TopRow.tsx](../../packages/maxitor/maxitor-core/web/components/frame/TopRow.tsx) · [TopRowView.tsx](../../packages/maxitor/maxitor-core/web/components/frame/TopRowView.tsx) · [Frame.tsx](../../packages/maxitor/maxitor-core/web/components/frame/Frame.tsx) · [frame.css](../../packages/maxitor/maxitor-core/web/components/frame/frame.css) · [colors.ts](../../packages/maxitor/maxitor-core/web/lib/colors.ts) · `maxitor-core-web`

### [Path](http://localhost:3000/design-system#frame/path) · `core.path`

Show the sections someone entered, in order. A list instance can show its key until its title arrives. In a workspace, choose a crumb to return to its level. A level with a page changes the address too. The sample shows the path as labels. On a phone use **Back** in the tree.

Example states · `default`, `scale`, `side`

Source · [TopRow.tsx](../../packages/maxitor/maxitor-core/web/components/frame/TopRow.tsx) · [Frame.tsx](../../packages/maxitor/maxitor-core/web/components/frame/Frame.tsx) · [levels.ts](../../packages/maxitor/maxitor-core/web/lib/levels.ts) · [frame.css](../../packages/maxitor/maxitor-core/web/components/frame/frame.css) · [TopRowView.tsx](../../packages/maxitor/maxitor-core/web/components/frame/TopRowView.tsx) · `maxitor-core-web`

### [Account menu](http://localhost:3000/design-system#frame/avatar) · `core.avatar`

Open **Design system** from the avatar before choosing an organization or inside a workspace. Press Escape to dismiss the menu and return focus to the avatar. In **Many organizations**, scroll the list and reach the commands below it. Compare **Member** with **Administrator** for the invitation command. A shared preview hides private details and other organizations. The sample disables sign-out and sign-in changes.

Example states · `member`, `admin`, `many`, `choose`, `new`

Source · [AccountHeader.tsx](../../packages/maxitor/maxitor-core/web/components/frame/AccountHeader.tsx) · [TopRowView.tsx](../../packages/maxitor/maxitor-core/web/components/frame/TopRowView.tsx) · [TopRow.tsx](../../packages/maxitor/maxitor-core/web/components/frame/TopRow.tsx) · [frame.css](../../packages/maxitor/maxitor-core/web/components/frame/frame.css) · [colors.ts](../../packages/maxitor/maxitor-core/web/lib/colors.ts) · [marks.tsx](../../packages/maxitor/maxitor-core/web/components/marks.tsx) · [Events page](../../packages/maxitor/maxitor-core/web/app/(core)/events/page.tsx) · [account.css](../../packages/maxitor/maxitor-core/web/components/frame/account.css) · `maxitor-core-web`

### [Invite a person](http://localhost:3000/design-system#frame/invite) · `core.invite`

Try the email and optional job title, then choose **Cancel**. The dialog becomes a bottom sheet on a phone. In a workspace, users with permission can send invitations and only administrators can offer the administrator role. Check **Sent by you** for the result. A pending invitation offers **Send again**. The sample keeps sending disabled.

Example states · `default`, `scale`, `side`

Source · [InviteDialog.tsx](../../packages/maxitor/maxitor-core/web/components/InviteDialog.tsx) · [AdminDialog.tsx](../../packages/maxitor/maxitor-core/web/components/administration/AdminDialog.tsx) · [TopRow.tsx](../../packages/maxitor/maxitor-core/web/components/frame/TopRow.tsx) · [globals.css](../../packages/maxitor/maxitor-core/web/app/globals.css) · `maxitor-core-web`

### [Sign-in methods](http://localhost:3000/design-system#frame/sign-in-methods) · `core.sign-in-methods`

Open the account’s linked methods and check the disabled **Unlink** button for the last method. The available providers depend on region. Linking an email in a real account uses a password and a six-digit code. A shared preview shows a notice in place of the private list. Use **Done** to dismiss the sample.

Example states · `default`, `scale`, `side`

Source · [SignInMethods.tsx](../../packages/maxitor/maxitor-core/web/components/SignInMethods.tsx) · [marks.tsx](../../packages/maxitor/maxitor-core/web/components/marks.tsx) · [TopRow.tsx](../../packages/maxitor/maxitor-core/web/components/frame/TopRow.tsx) · [globals.css](../../packages/maxitor/maxitor-core/web/app/globals.css) · `maxitor-core-web`

## Tree and drawer

### [Navigation tree](http://localhost:3000/design-system#frame/tree) · `core.tree`

Declare sections and children in `navigation.yaml`. At the root, plugin sections occupy the scrolling area. Entering a section moves its title to the head and shows that level’s children. A parent with neither a page nor visible children disappears. An empty level says **Nothing here yet.**

Example states · `default`, `scale`, `side`

Source · [Tree.tsx](../../packages/maxitor/maxitor-core/web/components/frame/Tree.tsx) · [tree.ts](../../packages/maxitor/maxitor-core/web/lib/tree.ts) · [frame.css](../../packages/maxitor/maxitor-core/web/components/frame/frame.css) · `maxitor-core-web`

### [Tree head](http://localhost:3000/design-system#frame/tree-head) · `core.tree-head`

Try **Collapse sidebar**, then **Expand sidebar** on desktop. A new visit starts expanded. **Back** appears below the root and leaves the deepest entered level, keeping the expanded branches from this visit. A phone drawer keeps **Back** and omits the collapse button.

Example states · `default`, `scale`, `side`

Source · [TreeHead.tsx](../../packages/maxitor/maxitor-core/web/components/frame/TreeHead.tsx) · [Frame.tsx](../../packages/maxitor/maxitor-core/web/components/frame/Frame.tsx) · [levels.ts](../../packages/maxitor/maxitor-core/web/lib/levels.ts) · [frame.css](../../packages/maxitor/maxitor-core/web/components/frame/frame.css) · `maxitor-core-web`

### [Tree row](http://localhost:3000/design-system#frame/tree-row) · `core.tree-row`

Use a page link to open content, a branch to show children in place or the `enter` option to make a new level. In the sample, click the fold beside **Notes** and check that **Published** stays open. Expand **Notes** again, then tab to **Draft** and press Enter to change pages.

Example states · `default`, `scale`, `side`

Source · [Tree.tsx](../../packages/maxitor/maxitor-core/web/components/frame/Tree.tsx) · [useBranchView.ts](../../packages/maxitor/maxitor-core/web/components/frame/useBranchView.ts) · [frame.css](../../packages/maxitor/maxitor-core/web/components/frame/frame.css) · `maxitor-core-web`

### [List branch](http://localhost:3000/design-system#frame/tree-list) · `core.tree-list`

In **Error**, choose **Try again**. The first 50 reviews appear. **More…** adds two and **Review 52** opens a local page. Move to a past moment to see three reviews. **Loading** keeps the branch pending and **Empty** shows its empty result. A failure stays within that branch. Changing level or moment reads the list again.

Example states · `default`, `loading`, `empty`, `error`, `scale`, `side`

Source · [Tree.tsx](../../packages/maxitor/maxitor-core/web/components/frame/Tree.tsx) · [frame.css](../../packages/maxitor/maxitor-core/web/components/frame/frame.css) · `maxitor-core-web`

### [Settings](http://localhost:3000/design-system#frame/tree-foot) · `core.tree-foot`

Keep **Settings** at the foot of the root tree, separate from the scrolling plugin rows. In an administrator’s workspace it opens a level with **Organization**, **Users** and **Plugins**. The foot disappears inside that level or when no core entry is available. The sample opens a local table.

Example states · `default`, `scale`, `side`

Source · [Tree.tsx](../../packages/maxitor/maxitor-core/web/components/frame/Tree.tsx) · [frame.css](../../packages/maxitor/maxitor-core/web/components/frame/frame.css) · [navigation.yaml](../../packages/maxitor/maxitor-core/maxitor/core/navigation.yaml) · `maxitor-core-web`

### [Tree marks](http://localhost:3000/design-system#frame/tree-marks) · `core.tree-marks`

Use `TreeMark` for the head, rows and entered level. Compare the fold before and after collapsing **Notes**. A branch with children leaves its icon slot empty. The `puzzle` name resolves to the plugins mark and an unknown name uses the page mark. Check the icon column again after **Back**.

Example states · `default`, `scale`, `side`

Source · [treeMarks.tsx](../../packages/maxitor/maxitor-core/web/components/frame/treeMarks.tsx) · [Tree.tsx](../../packages/maxitor/maxitor-core/web/components/frame/Tree.tsx) · [frame.css](../../packages/maxitor/maxitor-core/web/components/frame/frame.css) · `maxitor-core-web`

### [Phone drawer](http://localhost:3000/design-system#frame/drawer) · `core.drawer`

Choose **Drawer** at phone width. The tree opens below the top row. Unfolding a branch or entering a level without a page leaves it open. Choosing a page closes it. Tap the scrim or press Escape to dismiss it and focus **The organization’s tree**. During Follow, blocked navigation closes the drawer and explains the choice.

Example states · `default`, `drawer`

Source · [Frame.tsx](../../packages/maxitor/maxitor-core/web/components/frame/Frame.tsx) · [TopRow.tsx](../../packages/maxitor/maxitor-core/web/components/frame/TopRow.tsx) · [Tree.tsx](../../packages/maxitor/maxitor-core/web/components/frame/Tree.tsx) · [frame.css](../../packages/maxitor/maxitor-core/web/components/frame/frame.css) · `maxitor-core-web`

## People on this page

### [People on this page](http://localhost:3000/design-system#frame/presence) · `core.presence`

Open Olivia King’s initials to see two followers. With four people, desktop shows three and **+1**, while a phone shows one and **+3**. Open **More people on this page** and choose Jules Reyes to see **Reconnecting…**. Escape dismisses the card. An empty presence slot takes no space.

Example states · `default`, `scale`, `side`

Source · [PresenceView.tsx](../../packages/maxitor/maxitor-core/web/components/frame/PresenceView.tsx) · [TopRow.tsx](../../packages/maxitor/maxitor-core/web/components/frame/TopRow.tsx) · [frame.css](../../packages/maxitor/maxitor-core/web/components/frame/frame.css) · [colors.ts](../../packages/maxitor/maxitor-core/web/lib/colors.ts) · `maxitor-core-web`

### [Follow a person](http://localhost:3000/design-system#frame/follow-offer) · `core.follow-offer`

Choose **Follow** on Olivia’s card to see her name in the **Following** control. In a workspace the offer depends on the connection, the person and the page’s support for Follow. Unsaved edits prompt **Save and follow**, **Discard and follow** or **Cancel**. A failed save keeps the editor open.

Example states · `default`, `scale`, `side`

Source · [PresenceView.tsx](../../packages/maxitor/maxitor-core/web/components/frame/PresenceView.tsx) · [TopRow.tsx](../../packages/maxitor/maxitor-core/web/components/frame/TopRow.tsx) · [PageFrame.tsx](../../packages/maxitor/maxitor-core/web/components/frame/PageFrame.tsx) · `maxitor-core-web`

### [Following](http://localhost:3000/design-system#frame/following) · `core.following`

Choose **Stop**, then **Keep following** or **Stop following**. At 760 px and below, open **Following** to reach the actions. In a workspace, Escape with no higher dialog or menu requests confirmation. Navigation explains how to leave Follow. When available, **Take lead** can show a countdown of up to three seconds.

Example states · `default`, `scale`, `side`

Source · [PresenceView.tsx](../../packages/maxitor/maxitor-core/web/components/frame/PresenceView.tsx) · [TopRow.tsx](../../packages/maxitor/maxitor-core/web/components/frame/TopRow.tsx) · [frame.css](../../packages/maxitor/maxitor-core/web/components/frame/frame.css) · [Frame.tsx](../../packages/maxitor/maxitor-core/web/components/frame/Frame.tsx) · [WorkspaceCamera.ts](../../packages/maxitor/maxitor-core/web/components/frame/WorkspaceCamera.ts) · `maxitor-core-web`

### [Notifications](http://localhost:3000/design-system#frame/notifications) · `core.notifications`

Dismiss the sample **Notes** message. The stack disappears when empty. New notices appear first, duplicate messages stay single and long stacks scroll outside the canvas. A phone raises the stack and enlarges the dismissal buttons. A signed-in tab can restore Follow notices. Page messages live in memory.

Example states · `default`, `scale`, `side`

Source · [NotificationStack.tsx](../../packages/maxitor/maxitor-core/web/components/frame/NotificationStack.tsx) · [notifications.css](../../packages/maxitor/maxitor-core/web/components/frame/notifications.css) · [notifications.ts](../../packages/maxitor/maxitor-core/web/lib/notifications.ts) · `maxitor-core-web`

## Page hosting

### [Panel](http://localhost:3000/design-system#frame/panel) · `core.panel`

The organization root asks for a section. Core pages scroll in the panel and an installed plugin supplies a page document. In a workspace, check **Back to the organization** after a missing or denied address, **Retry** after a temporary failure and **Show now** for a malformed or future moment.

Example states · `default`, `scale`, `side`

Source · [Panel.tsx](../../packages/maxitor/maxitor-core/web/components/frame/Panel.tsx) · [Organization home](../../packages/maxitor/maxitor-core/web/app/(core)/w/[code]/page.tsx) · [frame.css](../../packages/maxitor/maxitor-core/web/components/frame/frame.css) · `maxitor-core-web`

### [Page document](http://localhost:3000/design-system#frame/page-frame) · `core.page-frame`

Each visible region hosts its page in an iframe. The frame waits for `panel.ready` before showing the document. After 15 seconds of silence **Try again** mounts a fresh one. At **Now** the page receives updates as the watermark advances. A chosen past moment stays fixed. Use **Side by side** to check two independent documents.

Example states · `default`, `scale`, `side`

Source · [PageFrame.tsx](../../packages/maxitor/maxitor-core/web/components/frame/PageFrame.tsx) · [frame.css](../../packages/maxitor/maxitor-core/web/components/frame/frame.css) · `maxitor-core-web`

### [Panel test](http://localhost:3000/design-system#frame/panel-test) · `core.panel-test`

For a workspace check, an administrator can visit `/w/{code}/core/panel-test` to try fixture history through the normal page protocol. Compare bars, milestones and their combination. Only core targets are available. Other users see **No such page**. The public catalog opens its own local example independently of that route.

Example states · `default`, `scale`, `side`

Source · [Panel test route](../../packages/maxitor/maxitor-core/web/app/(core)/w/[code]/core/panel-test/[[...path]]/page.tsx) · [TestFrame.tsx](../../packages/maxitor/maxitor-core/web/components/frame/TestFrame.tsx) · [fixtures.ts](../../packages/maxitor/maxitor-core/web/components/scale/fixtures.ts) · `maxitor-core-web`
